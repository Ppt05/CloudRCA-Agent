"""Single active PostgreSQL worker, with crash recovery and optional LangGraph RCA."""

import argparse
import json
import re
import time

from backend.analysis import analyze_input
from backend.config import load_settings
from backend.database import Database
from backend.database import AnalysisCancelled
from backend.llm import BudgetExceeded, ProviderUnavailable
from backend.schemas import LiveAnalysisInput, SnapshotAnalysisInput


def _error_code(error):
    # Internal codes only (e.g. replay_snapshot_mismatch); never raw exception text.
    code = str(error)
    return code if re.fullmatch(r"[a-z0-9_]{1,80}", code) else "analysis_failed"


def capture_live(settings, window, baseline):
    """Read-only capture from the stores named in the capture config file (never from the request)."""
    import subprocess

    import httpx

    from shared.capture import capture, load_capture_config
    if not settings.capture_config_path:
        raise ProviderUnavailable("capture_not_configured")
    try:
        config = load_capture_config(settings.capture_config_path)
    except (OSError, ValueError):
        raise ProviderUnavailable("capture_config_invalid") from None

    def kubectl(args):
        return subprocess.run(["kubectl", *args], check=True, capture_output=True, text=True, encoding="utf-8", timeout=30).stdout
    with httpx.Client() as client:
        return capture(config, tuple(window), tuple(baseline) if baseline else None, client=client, kubectl=kubectl)


def _resolve_case(database, settings, job):
    """Turn an experiment_case request into the case's frozen SnapshotAnalysisInput dict (loaded server-side)."""
    from backend.cases import load_case_input
    from backend.schemas import ExperimentCaseInput
    request = ExperimentCaseInput.model_validate(job["input_snapshot"])
    if request.mode == "replay":
        frozen = database.input_of(request.replay_of)
        if not frozen or "source" in frozen:
            raise ProviderUnavailable("replay_snapshot_mismatch")
        frozen = {key: value for key, value in frozen.items() if key not in {"mode", "replay_of"}}
        return {**frozen, "mode": "replay", "replay_of": request.replay_of}
    loaded = load_case_input(settings or load_settings(), request.case)
    if loaded is None:
        raise ProviderUnavailable("experiment_case_not_found")
    database.event(job["id"], "capture", f"Loaded frozen experiment snapshot {request.case}")
    return {**loaded, "mode": request.mode, "method": request.method}


def _resolve_live(database, settings, job):
    """Turn a gke_live request into a frozen SnapshotAnalysisInput dict; returns (input, capture gaps)."""
    live = LiveAnalysisInput.model_validate(job["input_snapshot"])
    if live.mode == "replay":
        frozen = database.input_of(live.replay_of)
        if not frozen or frozen.get("data_origin") != "gke_capture":
            raise ProviderUnavailable("replay_snapshot_mismatch")
        frozen = {key: value for key, value in frozen.items() if key not in {"mode", "replay_of"}}
        return {**frozen, "mode": "replay", "replay_of": live.replay_of}, []
    database.event(job["id"], "capture", "Capturing W/B telemetry from GKE stores")
    captured = capture_live(settings or load_settings(), live.window, live.baseline)
    return {**captured["payload"], "mode": live.mode, "method": live.method}, captured["gaps"]


def _run_llm(database, settings, owner, job, payload, result):
    from contextlib import contextmanager
    from sqlalchemy import text
    from backend.agents import SnapshotTools, investigate
    from backend.llm import Budget, ModelCalls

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
    # A cassette only replays under the method it was recorded with.
    method = (database.input_of(payload.replay_of) or {}).get("method", "full") if payload.mode == "replay" else payload.method
    result["_report"] = investigate(payload, result, calls, tools, event, routed=method == "full_routed")
    result["_report"]["method"] = method
    stored_calls = database.calls(job["id"])
    result["llm_used"] = any(call["response"] is not None for call in stored_calls)
    result["mode"] = payload.mode
    result["_report"].update(mode=payload.mode, data_origin=payload.data_origin, llm_used=result["llm_used"])
    result["_report"]["usage"] = {key: sum(call["usage"].get(key, 0) for call in stored_calls)
                                  for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    # Informational gaps (unmatched logs, absent edge statistics) are reported but do not
    # by themselves make a report partial; missing conclusions or removed claims do.
    report = result["_report"]
    incomplete = (report["root_cause"] is None or report.get("incomplete_reason")
                  or report["validation"].get("claims_removed"))
    result["status"] = "partial" if incomplete else "ok"


def run_once(database: Database, settings=None):
    with database.worker_lock() as owner:
        if owner is None:
            return None
        database.recover_running()
        job = database.claim_next()
        if job is None:
            return None
        try:
            raw, capture_gaps = job["input_snapshot"], []
            if isinstance(raw, dict) and raw.get("source") == "gke_live":
                raw, capture_gaps = _resolve_live(database, settings, job)
                payload = SnapshotAnalysisInput.model_validate(raw)
                database.replace_input(job["id"], raw)
            elif isinstance(raw, dict) and raw.get("source") == "experiment_case":
                raw = _resolve_case(database, settings or load_settings(), job)
                payload = SnapshotAnalysisInput.model_validate(raw)
                database.replace_input(job["id"], raw)
            else:
                payload = SnapshotAnalysisInput.model_validate(raw)
            result = analyze_input(payload)
            # A store that could not be read makes the run partial; sampling/truncation notes are informational.
            lost_source = any(gap.startswith("source_unavailable:") for gap in capture_gaps)
            if capture_gaps:
                result["gaps"] = result["gaps"] + [{"reason": gap, "stage": "capture"} for gap in capture_gaps]
            if lost_source:
                result["status"] = "partial"
            if payload.mode != "snapshot":
                _run_llm(database, settings, owner, job, payload, result)
                if lost_source:
                    result["status"] = "partial"
        except AnalysisCancelled:
            return "cancelled"
        except (ProviderUnavailable, BudgetExceeded) as error:
            return database.finish(job["id"], None, _error_code(error))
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
