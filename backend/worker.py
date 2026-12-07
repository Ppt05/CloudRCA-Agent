"""Single active PostgreSQL worker, with crash recovery and optional LangGraph RCA."""

import argparse
import json
import time

from backend.analysis import analyze_input
from backend.config import load_settings
from backend.database import Database
from backend.database import AnalysisCancelled
from backend.schemas import SnapshotAnalysisInput

def run_once(database: Database, settings=None):
    with database.worker_lock() as owner:
        if owner is None:
            return None
        database.recover_running()
        job = database.claim_next()
        if job is None:
            return None
        try:
            payload = SnapshotAnalysisInput.model_validate(job["input_snapshot"])
            result = analyze_input(payload)
            if payload.mode != "snapshot":
                from contextlib import contextmanager
                from sqlalchemy import text
                from backend.agents import SnapshotTools, investigate
                from backend.llm import Budget, ModelCalls, ProviderUnavailable

                @contextmanager
                def gate():
                    owner.execute(text("SELECT 1"))
                    with database.action(job["id"]):
                        yield

                replay = database.calls(payload.replay_of) if payload.mode == "replay" else None
                if payload.mode == "replay":
                    original = database.result(payload.replay_of)
                    if not original or original.get("mode") != "record" or not replay:
                        raise ProviderUnavailable("recorded_investigation_not_found")
                    if original.get("evidence") != result["evidence"]:
                        raise ProviderUnavailable("replay_snapshot_mismatch")
                budget = Budget()
                event = lambda action, summary: database.event(job["id"], action, summary)
                calls = ModelCalls(settings or load_settings(), budget, gate,
                                  lambda role, digest, message, usage, error, provider, model: database.save_call(job["id"], role, digest, message, usage, error, provider, model), replay)
                tools = SnapshotTools(result, payload, budget, gate, event)
                result["_report"] = investigate(payload, result, calls, tools, event)
                stored_calls = database.calls(job["id"])
                result["llm_used"] = any(call["response"] is not None for call in stored_calls)
                result["mode"] = payload.mode
                result["_report"].update(mode=payload.mode, data_origin=payload.data_origin, llm_used=result["llm_used"])
                result["_report"]["usage"] = {key: sum(call["usage"].get(key, 0) for call in stored_calls)
                                              for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
                if result["_report"]["gaps"] or result["_report"]["root_cause"] is None:
                    result["status"] = "partial"
        except AnalysisCancelled:
            return "cancelled"
        except Exception:
            return database.finish(job["id"], None)
        return database.finish(job["id"], result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    try:
        settings = load_settings()
        database = Database(settings)
        while True:
            status = run_once(database, settings)
            if status is not None:
                print(json.dumps({"analysis_status": status}), flush=True)
            if args.once:
                raise SystemExit(1 if status == "failed" else 0)
            if status is None:
                time.sleep(1)
    except Exception:
        parser.exit(1, "Worker unavailable; check local database/dependencies. Raw exceptions withheld.\n")


if __name__ == "__main__":
    main()
