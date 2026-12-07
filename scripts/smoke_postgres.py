"""Verify a private local PostgreSQL cluster; optional real FastAPI/worker roundtrip."""

import argparse
import base64
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
from tempfile import TemporaryFile
from urllib.parse import quote
from uuid import uuid4

from backend.analysis import analyze_input
from scripts.demo_request import demo_request


def _run(command, *, env, timeout=40):
    # Windows descendants can keep pipes open after pg_ctl exits, even during timeout cleanup.
    with (TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as stdout,
          TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as stderr):
        result = subprocess.run(command, env=env, stdout=stdout, stderr=stderr,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=timeout)
        stdout.seek(0)
        stderr.seek(0)
        result.stdout, result.stderr = stdout.read(), stderr.read()
        return result


def _json_sql(value):
    encoded = base64.b64encode(json.dumps(value, allow_nan=False).encode("utf-8")).decode("ascii")
    return f"convert_from(decode('{encoded}','base64'),'UTF8')::jsonb"


def _api_roundtrip(url):
    from fastapi.testclient import TestClient
    from pydantic import SecretStr
    from backend.app import create_app
    from backend.config import Settings
    from backend.database import Database
    from backend.worker import run_once

    settings = Settings(database_url=SecretStr(url), require_auth=False)
    database = Database(settings)
    database.initialize()
    try:
        with TestClient(create_app(settings)) as client:
            incident = client.post("/api/incidents", json={"description": "Synthetic B1 API smoke"})
            assert incident.status_code == 201
            incident_id = incident.json()["id"]
            payload = demo_request()
            payload.logs[0].body = "first cart timeout peer=10.20.30.40 password=synthetic-log-secret"
            span = payload.snapshot.data[0].spans[1]
            span.operation_name = "POST /cart?token=synthetic-operation-secret"
            span.model_extra["tags"].append({"key": "http.request.header.authorization", "type": "string",
                                              "value": "Bearer synthetic-auth-secret"})
            invalid = payload.model_dump(mode="json", by_alias=True)
            invalid["snapshot"]["data"][0]["spans"][0]["tags"] = [
                {"key": "error", "type": "string", "value": "true"}]
            assert client.post(f"/api/incidents/{incident_id}/investigations", json=invalid).status_code == 422
            queued = client.post(f"/api/incidents/{incident_id}/investigations", json=payload.model_dump(mode="json", by_alias=True))
            assert queued.status_code == 202
            investigation_id = queued.json()["id"]
            duplicate = client.post(f"/api/incidents/{incident_id}/investigations", json=demo_request().model_dump(mode="json", by_alias=True))
            assert duplicate.status_code == 409
            assert run_once(database) in ("completed", "partial")
            detail = client.get(f"/api/investigations/{investigation_id}")
            assert detail.json()["status"] in ("completed", "partial")
            result = client.get(f"/api/investigations/{investigation_id}/correlation")
            assert result.status_code == 200 and "b1" in result.json()
            assert result.json() == analyze_input(payload)
            evidence_id = payload.logs[0].evidence_id
            for eid, snapshot in result.json()["evidence"].items():
                opened = client.get("/api/evidence/" + quote(eid, safe=""), params={"investigation_id": investigation_id})
                assert opened.status_code == 200 and opened.json() == snapshot
            saved_log = result.json()["evidence"][evidence_id]
            saved_span = result.json()["evidence"][f"ev:span:{span.trace_id}/{span.span_id}"]
            assert saved_log["body"] == "first cart timeout peer=[REDACTED] password=[REDACTED]"
            assert saved_log["timestamp_us"] == payload.logs[0].timestamp_us and saved_log["scope"] == "W"
            assert saved_span["operation_name"] == "POST /cart?token=[REDACTED]"
            assert saved_span["tags"][0]["value"] is True
            assert saved_span["tags"][-1]["value"] == "[REDACTED]"
            assert saved_span["start_time_us"] == span.start_time
            assert "synthetic-log-secret" not in result.text and "synthetic-auth-secret" not in result.text
            assert "10.20.30.40" not in result.text
            assert client.get("/api/evidence/" + quote(evidence_id, safe=""), params={"investigation_id": str(uuid4())}).status_code == 404
            assert [event["action"] for event in client.get(f"/api/investigations/{investigation_id}/events").json()] == ["queued", "running", detail.json()["status"]]
            # Reuse actual source IDs in a second investigation to catch unscoped reads/upserts.
            second_payload = demo_request()
            second_payload.logs[0].body = "second investigation: cart refused connection"
            second_payload.logs = [second_payload.logs[0]]
            second = client.post(f"/api/incidents/{incident_id}/investigations",
                                 json=second_payload.model_dump(mode="json", by_alias=True))
            assert second.status_code == 202
            second_id = second.json()["id"]
            assert run_once(database) in ("completed", "partial")
            opened_second = client.get("/api/evidence/" + quote(evidence_id, safe=""), params={"investigation_id": second_id})
            assert opened_second.status_code == 200 and opened_second.json()["body"] == second_payload.logs[0].body
            assert client.get("/api/evidence/" + quote(evidence_id, safe=""), params={"investigation_id": investigation_id}).json() == saved_log
            assert client.get("/api/evidence/" + quote(payload.logs[1].evidence_id, safe=""), params={"investigation_id": second_id}).status_code == 404
        with TestClient(create_app(settings)) as restarted:
            persisted = restarted.get(f"/api/investigations/{investigation_id}/correlation")
            assert persisted.status_code == 200 and persisted.json() == result.json()
            assert restarted.get("/api/evidence/" + quote(evidence_id, safe=""), params={"investigation_id": investigation_id}).json() == saved_log
            assert restarted.get("/api/evidence/" + quote(evidence_id, safe=""), params={"investigation_id": second_id}).json() == opened_second.json()
    finally:
        database.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", required=True, type=Path)
    parser.add_argument("--api", action="store_true", help="Also require real FastAPI/SQLAlchemy/worker execution")
    args = parser.parse_args()
    workspace = Path(__file__).resolve().parents[1]
    root = (workspace / ".local/pg-smoke" / uuid4().hex).resolve()
    assert root.is_relative_to(workspace / ".local/pg-smoke")
    root.mkdir(parents=True)
    password = secrets.token_urlsafe(32)
    password_file = root / "password"
    password_file.write_text(password, encoding="utf-8")
    data = root / "data"
    env = {key: value for key, value in os.environ.items() if not key.startswith("PG") and key not in {"GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"}}
    env["PGPASSWORD"] = password
    with socket.socket() as port_probe:
        port_probe.bind(("127.0.0.1", 0))
        port = port_probe.getsockname()[1]

    def execute(name, arguments):
        result = _run([str(args.pg_bin / (name + (".exe" if os.name == "nt" else ""))), *map(str, arguments)], env=env)
        if result.returncode:
            if "could not create restricted token" in result.stderr.lower():
                raise RuntimeError("postgres_restricted_token_error")
            raise RuntimeError("Local PostgreSQL command failed; raw output withheld")
        return result.stdout.strip()

    stage = "initialize_private_cluster"
    ok = False
    try:
        print(json.dumps({"stage": stage}), flush=True)
        execute("initdb", ["-D", data, "--username=cloudrca", "--auth=scram-sha-256", "--pwfile", password_file,
                           "--encoding=UTF8", "--locale=C"])
        stage = "start_private_cluster"
        print(json.dumps({"stage": stage}), flush=True)
        execute("pg_ctl", ["-D", data, "-l", root / "postgres.log", "-o", f"-h 127.0.0.1 -p {port}", "-w", "-t", "20", "start"])
        psql = ["-X", "-h", "127.0.0.1", "-p", str(port), "-U", "cloudrca", "-d", "postgres", "-w", "-v", "ON_ERROR_STOP=1", "-Atq"]
        stage = "schema_migration"
        print(json.dumps({"stage": stage}), flush=True)
        migration = workspace / "backend/migrations/0001_snapshot.sql"
        execute("psql", [*psql, "--single-transaction", "-f", migration])
        execute("psql", [*psql, "--single-transaction", "-f", migration])
        stage = "native_persistence_roundtrip"
        print(json.dumps({"stage": stage}), flush=True)
        incident_id, investigation_id = uuid4(), uuid4()
        payload = demo_request()
        report = analyze_input(payload)
        registry = report["evidence"]
        result = {key: value for key, value in report.items() if key != "evidence"}
        statements = [f"INSERT INTO incident(id,description,status) VALUES ('{incident_id}','Synthetic native SQL smoke','queued');",
                      f"INSERT INTO investigation(id,incident_id,status,input_snapshot) VALUES ('{investigation_id}','{incident_id}','queued',{_json_sql(payload.model_dump(mode='json', by_alias=True))});",
                      f"UPDATE investigation SET status='running' WHERE id='{investigation_id}';",
                      f"INSERT INTO correlation_result VALUES ('{investigation_id}',{_json_sql(result)});"]
        for eid, snapshot in registry.items():
            statements.append(f"INSERT INTO evidence VALUES ('{investigation_id}',convert_from(decode('{base64.b64encode(eid.encode()).decode()}','base64'),'UTF8'),'{snapshot['source']}',{_json_sql(snapshot)});")
        statements.extend([f"UPDATE investigation SET status='partial' WHERE id='{investigation_id}';",
                           f"UPDATE incident SET status='partial' WHERE id='{incident_id}';"])
        sql_path = root / "synthetic-roundtrip.sql"
        sql_path.write_text("\n".join(statements), encoding="utf-8")
        execute("psql", [*psql, "--single-transaction", "-f", sql_path])
        # Separate psql connections prove committed data, not an in-memory substitute.
        assert execute("psql", [*psql, "-c", f"SELECT status FROM investigation WHERE id='{investigation_id}'"]) == "partial"
        assert int(execute("psql", [*psql, "-c", f"SELECT count(*) FROM evidence WHERE investigation_id='{investigation_id}'"])) == len(registry)
        stored = execute("psql", [*psql, "-c", f"SELECT payload::text FROM correlation_result WHERE investigation_id='{investigation_id}'"])
        assert json.loads(stored) == result
        stored_evidence = execute("psql", [*psql, "-c", f"SELECT jsonb_object_agg(evidence_id,snapshot)::text FROM evidence WHERE investigation_id='{investigation_id}'"])
        assert json.loads(stored_evidence) == registry
        if args.api:
            stage = "fastapi_sqlalchemy_worker_roundtrip"
            print(json.dumps({"stage": stage}), flush=True)
            _api_roundtrip(f"postgresql+psycopg://cloudrca:{quote(password, safe='')}@127.0.0.1:{port}/postgres")
        ok = True
    except Exception as error:
        print(json.dumps({"verification": "failed", "stage": stage, "credentials_withheld": True,
                          "reason": "command_timeout" if isinstance(error, subprocess.TimeoutExpired) else
                          "restricted_token" if str(error) == "postgres_restricted_token_error" else "local_execution_or_dependency_error"}), flush=True)
    finally:
        if (data / "PG_VERSION").exists():
            print(json.dumps({"stage": "stop_private_cluster"}), flush=True)
            try:
                status = _run([str(args.pg_bin / ("pg_ctl.exe" if os.name == "nt" else "pg_ctl")), "-D", str(data), "status"],
                              env=env, timeout=15)
                if status.returncode == 0:
                    execute("pg_ctl", ["-D", data, "-m", "fast", "-w", "-t", "15", "stop"])
                elif "no server running" not in (status.stdout + status.stderr).lower():
                    raise RuntimeError("Private server status unknown")
                print(json.dumps({"private_postgresql_stop": "verified"}), flush=True)
            except Exception:
                ok = False
                print(json.dumps({"private_postgresql_stop": "unverified", "data_directory": str(data)}), flush=True)
    if ok:
        print(json.dumps({"native_postgresql_persistence": "verified", "evidence_count": len(registry),
                          "api_worker_roundtrip": "verified" if args.api else "not_run", "data_origin": "synthetic", "llm_used": False}), flush=True)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
