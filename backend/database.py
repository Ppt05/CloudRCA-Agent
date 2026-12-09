"""PostgreSQL transactions for incidents, durable queue, results and scoped evidence."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from backend.config import Settings, load_settings
from shared.redaction import redact_evidence


class AnalysisCancelled(Exception):
    pass


def _graph_span_ids(graph):
    """Evidence ids of the spans behind the service graph's edges (the only evidence the graph view needs)."""
    edges = graph.get("edges", []) if isinstance(graph, dict) else []
    return {f"ev:span:{ref['trace_id']}/{ref['span_id']}" for edge in edges for ref in edge.get("evidence", [])
            if isinstance(ref, dict) and "trace_id" in ref and "span_id" in ref}


class Database:
    def __init__(self, settings: Settings):
        if settings.database_url is None:
            raise ValueError("DATABASE_URL is not configured")
        url = settings.database_url.get_secret_value()
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        self.engine = create_engine(url, echo=False, hide_parameters=True,
                                    connect_args={"connect_timeout": 3})

    def initialize(self):
        # Apply only migrations newer than schema_version, under a lock so two processes starting
        # together cannot run DDL twice. Files stay idempotent for databases created earlier.
        with self.engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(637281010)"))
            exists = connection.execute(text("SELECT to_regclass('schema_version') IS NOT NULL")).scalar_one()
            applied = set(connection.execute(text("SELECT version FROM schema_version")).scalars()) if exists else set()
            for path in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
                if int(path.name.split("_", 1)[0]) not in applied:
                    connection.exec_driver_sql(path.read_text(encoding="utf-8"))

    def healthy(self):
        with self.engine.connect() as connection:
            return connection.execute(text("SELECT 1")).scalar_one() == 1

    def create_incident(self, description, service):
        incident_id = uuid4()
        with self.engine.begin() as connection:
            row = connection.execute(text("""
                INSERT INTO incident(id, description, service, status) VALUES (:id,:description,:service,'queued')
                RETURNING id,description,service,status,created_at
            """), {"id": incident_id, "description": description, "service": service}).mappings().one()
        return dict(row)

    def list_incidents(self):
        with self.engine.connect() as connection:
            return [dict(row) for row in connection.execute(text(
                "SELECT id,description,service,status,created_at FROM incident ORDER BY created_at DESC,id LIMIT 100"
            )).mappings()]

    def enqueue(self, incident_id, payload):
        try:
            return self._enqueue(incident_id, payload)
        except IntegrityError:
            # Lost the race to a concurrent request; the partial unique index kept one active run.
            raise ValueError("Incident already has an active investigation") from None

    def _enqueue(self, incident_id, payload):
        investigation_id = uuid4()
        with self.engine.begin() as connection:
            exists = connection.execute(text("SELECT id FROM incident WHERE id=:id FOR UPDATE"), {"id": incident_id}).first()
            if exists is None:
                return None
            active = connection.execute(text("SELECT id FROM investigation WHERE incident_id=:id AND status IN ('queued','running')"), {"id": incident_id}).first()
            if active is not None:
                raise ValueError("Incident already has an active investigation")
            connection.execute(text("""
                INSERT INTO investigation(id,incident_id,status,input_snapshot,mode,replay_of)
                VALUES (:id,:incident,'queued',CAST(:payload AS jsonb),:mode,:replay)
            """), {"id": investigation_id, "incident": incident_id, "payload": json.dumps(payload, allow_nan=False),
                    "mode": payload.get("mode", "snapshot"), "replay": payload.get("replay_of")})
            connection.execute(text("UPDATE incident SET status='queued' WHERE id=:id"), {"id": incident_id})
            connection.execute(text("INSERT INTO investigation_event(investigation_id,action,summary) VALUES (:id,'queued','Snapshot analysis queued')"), {"id": investigation_id})
        return {"id": investigation_id, "incident_id": incident_id, "status": "queued"}

    def claim_next(self):
        with self.engine.begin() as connection:
            row = connection.execute(text("""
                SELECT id,incident_id,input_snapshot,mode,replay_of FROM investigation WHERE status='queued'
                ORDER BY created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
            """)).mappings().first()
            if row is None:
                return None
            connection.execute(text("UPDATE investigation SET status='running',updated_at=now() WHERE id=:id"), {"id": row["id"]})
            connection.execute(text("UPDATE incident SET status='running' WHERE id=:id"), {"id": row["incident_id"]})
            connection.execute(text("INSERT INTO investigation_event(investigation_id,action,summary) VALUES (:id,'running','B1 snapshot analysis started')"), {"id": row["id"]})
            return dict(row)

    def finish(self, investigation_id, result, error_code=None):
        status = "completed" if result is not None and result["status"] == "ok" else "partial" if result is not None else "failed"
        with self.engine.begin() as connection:
            row = connection.execute(text("SELECT incident_id,status FROM investigation WHERE id=:id FOR UPDATE"), {"id": investigation_id}).mappings().one()
            if row["status"] != "running":
                return row["status"]
            if result is not None:
                payload = {key: value for key, value in result.items() if key not in {"evidence", "_report"}}
                connection.execute(text("INSERT INTO correlation_result(investigation_id,payload) VALUES (:id,CAST(:payload AS jsonb))"),
                                   {"id": investigation_id, "payload": json.dumps(payload, allow_nan=False)})
                for eid, snapshot in result["evidence"].items():
                    connection.execute(text("""INSERT INTO evidence(investigation_id,evidence_id,source,snapshot)
                        VALUES (:id,:eid,:source,CAST(:snapshot AS jsonb))"""),
                                       {"id": investigation_id, "eid": eid, "source": snapshot["source"],
                                        "snapshot": json.dumps(redact_evidence(snapshot), allow_nan=False)})
                if result.get("_report") is not None:
                    connection.execute(text("INSERT INTO rca_report(investigation_id,payload) VALUES (:id,CAST(:payload AS jsonb))"),
                                       {"id": investigation_id, "payload": json.dumps(result["_report"], allow_nan=False)})
            connection.execute(text("UPDATE investigation SET status=:status,error_code=:error,updated_at=now() WHERE id=:id"),
                               {"id": investigation_id, "status": status, "error": (error_code or "analysis_failed") if result is None else None})
            connection.execute(text("UPDATE incident SET status=:status WHERE id=:id"), {"id": row["incident_id"], "status": status})
            connection.execute(text("INSERT INTO investigation_event(investigation_id,action,summary) VALUES (:id,:status,:summary)"),
                               {"id": investigation_id, "status": status, "summary": "Snapshot analysis finished" if result is not None else
                                ("Analysis failed: " + error_code) if error_code else "Analysis failed; raw exception withheld"})
        return status

    def replace_input(self, investigation_id, payload):
        """Freeze a live capture as this run's input; only while the run is still running."""
        with self.engine.begin() as connection:
            updated = connection.execute(text("UPDATE investigation SET input_snapshot=CAST(:payload AS jsonb),updated_at=now() "
                                              "WHERE id=:id AND status='running'"),
                                         {"id": investigation_id, "payload": json.dumps(payload, allow_nan=False)}).rowcount
        if updated != 1:
            raise AnalysisCancelled()

    def input_of(self, investigation_id):
        with self.engine.connect() as connection:
            return connection.execute(text("SELECT input_snapshot FROM investigation WHERE id=:id"),
                                      {"id": investigation_id}).scalar_one_or_none()

    def investigation(self, investigation_id):
        with self.engine.connect() as connection:
            row = connection.execute(text("SELECT id,incident_id,status,mode,error_code,created_at,updated_at FROM investigation WHERE id=:id"), {"id": investigation_id}).mappings().first()
            return dict(row) if row is not None else None

    def events(self, investigation_id):
        with self.engine.connect() as connection:
            return [dict(row) for row in connection.execute(text("SELECT id,action,summary,created_at FROM investigation_event WHERE investigation_id=:id ORDER BY id"), {"id": investigation_id}).mappings()]

    def result(self, investigation_id, full=True):
        """The stored correlation result. full=True (worker, replay check) attaches the whole evidence registry.
        full=False (the web UI) attaches only error flags for the spans the service graph draws: a real snapshot holds
        ~14k evidence items, about 17 MB per request, and the UI loads any cited item on click via /api/evidence/{id}."""
        with self.engine.connect() as connection:
            payload = connection.execute(text("SELECT payload FROM correlation_result WHERE investigation_id=:id"), {"id": investigation_id}).scalar_one_or_none()
            if payload is None:
                return None
            if full:
                registry = {row["evidence_id"]: redact_evidence(row["snapshot"]) for row in connection.execute(text("SELECT evidence_id,snapshot FROM evidence WHERE investigation_id=:id ORDER BY evidence_id"), {"id": investigation_id}).mappings()}
                return {**payload, "evidence": registry}
            ids = sorted(_graph_span_ids(payload.get("graph")))
            marked = connection.execute(text("SELECT evidence_id FROM evidence WHERE investigation_id=:id AND evidence_id = ANY(:ids) "
                                             "AND snapshot->>'error_marked' = 'true'"), {"id": investigation_id, "ids": ids}).scalars().all() if ids else []
            return {**payload, "evidence": {eid: {"error_marked": True} for eid in marked}}

    def evidence(self, investigation_id, evidence_id):
        with self.engine.connect() as connection:
            snapshot = connection.execute(text("SELECT snapshot FROM evidence WHERE investigation_id=:id AND evidence_id=:eid"), {"id": investigation_id, "eid": evidence_id}).scalar_one_or_none()
            return redact_evidence(snapshot) if snapshot is not None else None

    @contextmanager
    def worker_lock(self):
        # PLAN runs one worker at a time; a session lock is released by PostgreSQL on process death.
        with self.engine.connect() as connection:
            acquired = connection.execute(text("SELECT pg_try_advisory_lock(637281009)")).scalar_one()
            try:
                yield connection if acquired else None
            finally:
                if acquired:
                    connection.execute(text("SELECT pg_advisory_unlock(637281009)"))

    def recover_running(self):
        with self.engine.begin() as connection:
            rows = connection.execute(text("UPDATE investigation SET status='interrupted',error_code='worker_restarted',updated_at=now() WHERE status='running' RETURNING id,incident_id")).mappings()
            for row in rows:
                connection.execute(text("UPDATE incident SET status='interrupted' WHERE id=:id"), {"id": row["incident_id"]})
                connection.execute(text("INSERT INTO investigation_event(investigation_id,action,summary) VALUES (:id,'interrupted','Worker stopped; start a new investigation to retry')"), {"id": row["id"]})

    @contextmanager
    def action(self, investigation_id):
        # Cancellation takes the same gate: after it is acknowledged no new tool/LLM call can start.
        with self.engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id,0))"), {"id": str(investigation_id)})
            status = connection.execute(text("SELECT status FROM investigation WHERE id=:id"), {"id": investigation_id}).scalar_one_or_none()
            if status != "running":
                raise AnalysisCancelled()
            yield

    def cancel(self, investigation_id):
        with self.engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id,0))"), {"id": str(investigation_id)})
            row = connection.execute(text("UPDATE investigation SET status='cancelled',updated_at=now() WHERE id=:id AND status IN ('queued','running') RETURNING incident_id"), {"id": investigation_id}).mappings().first()
            if row:
                connection.execute(text("UPDATE incident SET status='cancelled' WHERE id=:id"), {"id": row["incident_id"]})
                connection.execute(text("INSERT INTO investigation_event(investigation_id,action,summary) VALUES (:id,'cancelled','Cancellation acknowledged; no new calls will start')"), {"id": investigation_id})
        return self.investigation(investigation_id)

    def event(self, investigation_id, action, summary):
        with self.engine.begin() as connection:
            connection.execute(text("INSERT INTO investigation_event(investigation_id,action,summary) VALUES (:id,:action,:summary)"),
                               {"id": investigation_id, "action": action, "summary": summary})

    def report(self, investigation_id):
        with self.engine.connect() as connection:
            payload = connection.execute(text("SELECT payload FROM rca_report WHERE investigation_id=:id"), {"id": investigation_id}).scalar_one_or_none()
            if payload is not None:
                payload["models"] = [dict(row) for row in connection.execute(text("SELECT DISTINCT role,provider,model FROM llm_call WHERE investigation_id=:id ORDER BY role,provider,model"), {"id": investigation_id}).mappings()]
            return payload

    def incident_investigations(self, incident_id):
        with self.engine.connect() as connection:
            return [dict(row) for row in connection.execute(text("SELECT id,status,mode,error_code,created_at FROM investigation WHERE incident_id=:id ORDER BY created_at DESC"), {"id": incident_id}).mappings()]

    def save_call(self, investigation_id, role, request_hash, response, usage, error=None, provider="groq", model="openai/gpt-oss-120b"):
        with self.engine.begin() as connection:
            connection.execute(text("INSERT INTO llm_call(investigation_id,role,request_hash,response,usage,error_code,provider,model) VALUES (:id,:role,:hash,CAST(:response AS jsonb),CAST(:usage AS jsonb),:error,:provider,:model)"),
                               {"id": investigation_id, "role": role, "hash": request_hash, "response": json.dumps(response), "usage": json.dumps(usage), "error": error, "provider": provider, "model": model})

    def calls(self, investigation_id):
        with self.engine.connect() as connection:
            return [dict(row) for row in connection.execute(text("SELECT role,request_hash,response,usage,error_code,provider,model FROM llm_call WHERE investigation_id=:id ORDER BY id"), {"id": investigation_id}).mappings()]

    def create_user(self, email, password):
        from backend.auth import password_hash
        with self.engine.begin() as connection:
            connection.execute(text("INSERT INTO app_user(email,password_hash) VALUES (:email,:hash) ON CONFLICT (email) DO NOTHING"), {"email": email, "hash": password_hash(password)})

    def login(self, email, password):
        import secrets
        from backend.auth import DUMMY_HASH, token_hash, verify_password
        with self.engine.begin() as connection:
            stored = connection.execute(text("SELECT password_hash FROM app_user WHERE email=:email"), {"email": email}).scalar_one_or_none()
            # One PBKDF2 either way, so response time does not reveal whether the email exists.
            if not verify_password(password, stored or DUMMY_HASH) or stored is None:
                return None
            token = secrets.token_urlsafe(32)
            connection.execute(text("DELETE FROM app_session WHERE expires_at<=now()"))
            connection.execute(text("INSERT INTO app_session(token_hash,email) VALUES (:hash,:email)"), {"hash": token_hash(token), "email": email})
            return token

    def session_user(self, token):
        from backend.auth import token_hash
        with self.engine.connect() as connection:
            return connection.execute(text("SELECT email FROM app_session WHERE token_hash=:hash AND expires_at>now()"), {"hash": token_hash(token)}).scalar_one_or_none()

    def logout(self, token):
        from backend.auth import token_hash
        with self.engine.begin() as connection:
            connection.execute(text("DELETE FROM app_session WHERE token_hash=:hash"), {"hash": token_hash(token)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init"])
    args = parser.parse_args()
    try:
        database = Database(load_settings())
        database.initialize()
        print(json.dumps({"schema_initialized": True}))
    except Exception:
        parser.exit(1, "PostgreSQL initialization failed; verify local configuration/dependencies. Credentials withheld.\n")


if __name__ == "__main__":
    main()
