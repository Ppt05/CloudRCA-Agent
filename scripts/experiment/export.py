"""Capture one injected case into a frozen snapshot request plus manifest.

    .\\.venv\\Scripts\\python.exe -B -m scripts.experiment.export --case cartFailure

Writes datasets/snapshots/<case>/request.json (a SnapshotAnalysisInput) and
manifest.json. The label is read only to get t_on/t_off and to check the
capture; nothing from it is written into request.json.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import httpx

from backend.schemas import SnapshotAnalysisInput
from eval.cases import CASES
from shared.capture import capture, load_capture_config
from shared.telemetry import span_tags_have_error

ROOT = Path(__file__).parents[2]
WINDOW_US = 600_000_000
BASELINE_GAP_US = 1_200_000_000


def windows_for(t_on: int) -> tuple[tuple[int, int], tuple[int, int]]:
    return (t_on, t_on + WINDOW_US), (t_on - BASELINE_GAP_US, t_on - BASELINE_GAP_US + WINDOW_US)


def _spans(payload: dict, bounds: list[int]):
    for trace in payload["snapshot"]["data"]:
        for span in trace["spans"]:
            if bounds[0] <= span["startTime"] < bounds[1]:
                yield trace["processes"][span["processID"]]["serviceName"], span


# Cases whose fault is resource pressure rather than errors: checked on this metric instead.
RESOURCE_CASES = {"adHighCpu": "cpu"}
# An error fault must show at least this many root-service error spans in W (and more than in B).
MIN_FAULT_ERRORS = 3
# A resource fault must raise the root container's mean W metric to this multiple of its B mean.
MIN_RESOURCE_RATIO = 1.5


def _root_errors(payload: dict, bounds, root_service: str) -> int:
    return sum(service == root_service and span_tags_have_error(span.get("tags"))
               for service, span in _spans(payload, bounds))


def _mean_metric(payload: dict, bounds, service: str, resource: str) -> float | None:
    metrics = ((payload.get("signals") or {}).get("metrics")) or []
    values = [m["value"] for m in metrics if m.get("service") == service and m.get("resource") == resource
              and bounds[0] <= m["timestamp_us"] < bounds[1]]
    return sum(values) / len(values) if values else None


def fault_observed(payload: dict, root_service: str, resource: str | None = None) -> bool:
    """True when W shows the injected fault at the root service, so a flag that never took effect is caught."""
    baseline = payload.get("baseline")
    if resource:
        w = _mean_metric(payload, payload["window"], root_service, resource)
        b = _mean_metric(payload, baseline, root_service, resource) if baseline else None
        return w is not None and b is not None and w >= MIN_RESOURCE_RATIO * b and w > b
    w_errors = _root_errors(payload, payload["window"], root_service)
    b_errors = _root_errors(payload, baseline, root_service) if baseline else 0
    return w_errors >= MIN_FAULT_ERRORS and w_errors > b_errors


def validate_capture(payload: dict, root_service: str | None, resource: str | None = None) -> tuple[bool, list[str]]:
    if not any(True for _ in _spans(payload, payload["window"])):
        return False, ["no_spans_in_W"]
    if root_service and not fault_observed(payload, root_service, resource):
        return False, ["no_fault_signal_in_W"]
    reasons = []
    if payload.get("baseline") and root_service and _root_errors(payload, payload["baseline"], root_service):
        reasons.append("baseline_contains_errors")
    return True, reasons


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True,
                              text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def kubectl(args: list[str]) -> str:
    return subprocess.run(["kubectl", *args], check=True, capture_output=True, text=True, encoding="utf-8", timeout=60).stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case", required=True, choices=sorted(CASES))
    parser.add_argument("--config", default=str(ROOT / "datasets" / "experiment-config.json"))
    args = parser.parse_args()

    label = json.loads((ROOT / "datasets" / "labels" / f"{args.case}.json").read_text(encoding="utf-8"))
    if not label.get("t_on") or not label.get("t_off"):
        raise SystemExit("Label has no t_on/t_off yet: run inject --on, wait 10 minutes, then inject --off.")
    window, baseline = windows_for(label["t_on"])
    if label["t_off"] < window[1]:
        print("Warning: the flag was turned off before W ended; W includes recovery time.")
    config = load_capture_config(args.config)
    with httpx.Client() as client:
        result = capture(config, window, baseline, client=client, kubectl=kubectl)
    payload = result["payload"]
    SnapshotAnalysisInput.model_validate(payload)
    valid, reasons = validate_capture(payload, CASES[args.case].root_service, RESOURCE_CASES.get(args.case))
    text = json.dumps(payload, separators=(",", ":"))
    out = ROOT / "datasets" / "snapshots" / args.case
    out.mkdir(parents=True, exist_ok=True)
    (out / "request.json").write_text(text, encoding="utf-8")
    manifest = {"case": args.case, "t_on": label["t_on"], **result["manifest"],
                "sha256": hashlib.sha256(text.encode()).hexdigest(), "git_commit": git_commit(),
                "valid": valid, "invalid_reasons": reasons}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("counts", "sampling", "gaps", "valid", "invalid_reasons")}, indent=2))


if __name__ == "__main__":
    main()
