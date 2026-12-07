"""Real PostgreSQL/session/process-restart smoke; --llm records and replays Gemini/Groq/OpenRouter calls."""

import argparse
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text

from backend.app import create_app
from backend.config import load_settings
from backend.database import Database
from scripts.demo import ROOT, PG_BIN, demo_environment, private_database, stop_child
from scripts.demo_request import demo_request
from scripts.smoke_postgres import _run


def worker(env):
    result = _run([sys.executable, "-m", "backend.worker", "--once"], env=env, timeout=340)
    if result.returncode:
        raise RuntimeError("worker_process_failed")


def waiting_worker(env, root):
    marker, release = root / "claimed", root / "release"
    marker.unlink(missing_ok=True)
    release.unlink(missing_ok=True)
    code = '''
import pathlib, sys, time
import backend.worker as worker
from backend.config import load_settings
from backend.database import Database
original = worker.analyze_input
def wait(payload):
    pathlib.Path(sys.argv[1]).write_text('claimed')
    until = time.monotonic()+40
    while not pathlib.Path(sys.argv[2]).exists():
        if time.monotonic()>until: raise RuntimeError('test barrier timed out')
        time.sleep(.05)
    return original(payload)
worker.analyze_input=wait
settings=load_settings()
worker.run_once(Database(settings), settings)
'''
    process = subprocess.Popen([sys.executable, "-c", code, str(marker), str(release)], cwd=ROOT, env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    until = time.monotonic() + 25
    while not marker.exists():
        if process.poll() is not None or time.monotonic() > until:
            stop_child(process)
            raise RuntimeError("worker_test_barrier_failed")
        time.sleep(.1)
    return process, release


def check_demo(url, root, groq):
    base = load_settings(ROOT / ".env") if groq else load_settings(env_file=None)
    settings = base.model_copy(update={"database_url": SecretStr(url), "require_auth": True})
    database = Database(settings)
    database.initialize()
    email, password = "smoke@localhost", secrets.token_urlsafe(24)
    database.create_user(email, password)
    env = demo_environment(url)
    payload = demo_request().model_dump(mode="json", by_alias=True)
    try:
        with TestClient(create_app(settings)) as client:
            assert client.get("/api/incidents").status_code == 401
            assert client.post("/api/auth/login", json={"email": email, "password": password}, headers={"origin":"https://untrusted.invalid"}).status_code == 403
            signed_in = client.post("/api/auth/login", json={"email": email, "password": password})
            assert signed_in.status_code == 200
            assert "httponly" in signed_in.headers["set-cookie"].lower()
            assert "samesite=strict" in signed_in.headers["set-cookie"].lower()
            assert client.get("/api/auth/me").json()["email"] == email
            incident = client.post("/api/incidents", json={"description":"Synthetic demo smoke"}).json()["id"]

            def enqueue(value):
                response = client.post(f"/api/incidents/{incident}/investigations", json=value)
                assert response.status_code == 202, "enqueue_failed"
                return response.json()["id"]

            def state(job):
                return client.get(f"/api/investigations/{job}").json()["status"]

            crashed = enqueue(payload)
            process, _ = waiting_worker(env, root)
            try:
                worker(env)
                assert state(crashed) == "running", "second_worker_interrupted_live_owner"
            finally:
                stop_child(process)
            worker(env)
            assert state(crashed) == "interrupted", "crashed_worker_not_recovered"
            assert database.result(crashed) is None
            retry = enqueue(payload)
            worker(env)
            assert state(retry) in {"completed", "partial"}
            previous = database.result(retry)
            assert database.finish(retry, previous) == state(retry)
            assert database.result(retry) == previous
            print(json.dumps({"F09_process_restart": "verified", "live_owner_protected": True, "duplicate_final_result": False}), flush=True)

            cancelled = enqueue({**payload, "mode":"record"})
            process, release = waiting_worker(env, root)
            try:
                assert client.post(f"/api/investigations/{cancelled}/cancel", json={}).json()["status"] == "cancelled"
                release.write_text("continue", encoding="utf-8")
                process.wait(timeout=25)
                assert process.returncode == 0
                assert not database.calls(cancelled), "new_llm_call_after_cancellation"
                assert database.report(cancelled) is None
                assert state(cancelled) == "cancelled"
            finally:
                stop_child(process)
            print(json.dumps({"F08_running_cancellation": "verified", "calls_after_ack": 0}), flush=True)

            if groq:
                record = enqueue({**payload, "mode":"record"})
                worker(env)
                report = database.report(record)
                if not report or not report["llm_used"]:
                    print(json.dumps({"groq_record": "incomplete", "gaps": report["gaps"] if report else ["no_report"]}), flush=True)
                    raise RuntimeError("groq_record_incomplete")
                roles = {event["summary"] for event in database.events(record) if event["action"] == "agent"}
                assert {"coordinator", "trace", "logs_context", "synthesizer"} <= roles
                stored = database.calls(record)
                assert all(call['provider'] == ('gemini' if call['role']=='coordinator' else 'openrouter' if call['role'] in {'synthesizer','synthesizer_repair'} else 'groq') for call in stored)
                assert any(call['provider']=='gemini' and call['response'] is not None for call in stored)
                assert any(call['provider']=='openrouter' and call['response'] is not None for call in stored)
                assert not any(gap in {'quota_exhausted','payment_required','report_schema_invalid','agent_output_invalid','agent_findings_invalid','openrouter_session_budget_exhausted'}
                               or gap.startswith(('openrouter_','gemini_','groq_')) for gap in report['gaps']), 'llm_incomplete'
                replay = enqueue({**payload, "mode":"replay", "replay_of":record})
                replay_env = {key:value for key,value in env.items() if key not in {"GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL", "CLOUDRCA_ENV_FILE"}}
                worker(replay_env)
                replayed = database.report(replay)
                assert replayed is not None
                assert {k:v for k,v in report.items() if k not in {'mode','usage'}} == {k:v for k,v in replayed.items() if k not in {'mode','usage'}}, "record_replay_report_mismatch"
                assert replayed['usage']['total_tokens'] == 0
                assert all(call["usage"].get("replayed") for call in database.calls(replay))
                usage = {key:sum(call["usage"].get(key,0) for call in database.calls(record)) for key in ("prompt_tokens","completion_tokens","total_tokens")}
                by_provider = {provider:{'requests':sum(call['provider']==provider for call in stored),
                                         'total_tokens':sum(call['usage'].get('total_tokens',0) for call in stored if call['provider']==provider)}
                               for provider in ('gemini','groq','openrouter')}
                print(json.dumps({"groq_record": "verified", "report_has_root_hypothesis": report["root_cause"] is not None,
                                  "replay": "verified", "replay_network_calls": 0, "usage": usage,
                                  "providers":by_provider,
                                  "record_id": record, "replay_id": replay}), flush=True)

            assert client.post("/api/auth/logout", json={}).status_code == 200
            assert client.get("/api/incidents").status_code == 401
            print(json.dumps({"session_login_logout": "verified"}), flush=True)
    finally:
        database.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llm", "--groq", dest="groq", action="store_true", help="Call Gemini coordinator, Groq specialists and OpenRouter synthesis, then replay without keys")
    parser.add_argument("--pg-bin", type=Path, default=PG_BIN)
    args = parser.parse_args()
    root = ROOT / ".local/demo-smoke" / uuid4().hex
    try:
        with private_database(root, args.pg_bin) as url:
            check_demo(url, root, args.groq)
        print(json.dumps({"demo_smoke": "verified", "private_postgresql_stop": "verified"}), flush=True)
    except Exception as error:
        print(json.dumps({"demo_smoke": "failed", "reason": str(error) if isinstance(error, RuntimeError) else type(error).__name__,
                          "credentials_withheld": True}), flush=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
