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
RESOURCE_CASES = {"adHighCpu": "cpu", "emailMemoryLeak": "memory"}
# Error check first; when the root shows too few errors, a raised metric counts instead.
ERRORS_OR_RESOURCE_CASES = {"recommendationCacheFailure": "memory"}
# Slowness faults: the root service's p95 span duration in W must reach MIN_LATENCY_RATIO times its B p95.
LATENCY_CASES = {"productCatalogLockContention", "cartCpuThrottle", "adManualGc", "productCatalogCpuThrottle",
                 "checkoutCpuThrottle", "frontendCpuThrottle"}  # test4 added 12/12/2026
# Unavailability faults (10/12/2026): the root service's spans in W fall to at most MAX_ABSENT_SHARE of its B
# spans (B needs >= MIN_LATENCY_SPANS spans). Event cases may pass instead on >= 1 Warning event of the root in W.
ABSENT_CASES = {"adScaleZero", "recommendationScaleZero", "cartScaleZero", "adNetworkDeny"}  # test4 added 12/12/2026
EVENT_OR_ABSENT_CASES = {"recommendationOOM", "failedReadinessProbe"}
MAX_ABSENT_SHARE = 0.1
MIN_LATENCY_RATIO = 2.0
# Fewer root spans than this in W or B is too little data for a p95.
MIN_LATENCY_SPANS = 20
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


def _p95_duration(payload: dict, bounds, service: str) -> float | None:
    durations = sorted(span.get("duration", 0) for name, span in _spans(payload, bounds) if name == service)
    if len(durations) < MIN_LATENCY_SPANS:
        return None
    return durations[min(len(durations) - 1, int(0.95 * len(durations)))]


def _absent(payload: dict, root_service: str) -> bool:
    baseline = payload.get("baseline")
    if not baseline:
        return False
    w = sum(1 for name, _ in _spans(payload, payload["window"]) if name == root_service)
    b = sum(1 for name, _ in _spans(payload, baseline) if name == root_service)
    return b >= MIN_LATENCY_SPANS and w <= MAX_ABSENT_SHARE * b


def _warning_events(payload: dict, root_service: str) -> int:
    window = payload["window"]
    events = ((payload.get("signals") or {}).get("events")) or []
    return sum(1 for e in events if e.get("service") == root_service and e.get("event_type") == "Warning"
               and window[0] <= e["timestamp_us"] < window[1])


def _resource_raised(payload: dict, root_service: str, resource: str) -> bool:
    baseline = payload.get("baseline")
    w = _mean_metric(payload, payload["window"], root_service, resource)
    b = _mean_metric(payload, baseline, root_service, resource) if baseline else None
    return w is not None and b is not None and w >= MIN_RESOURCE_RATIO * b and w > b


def fault_observed(payload: dict, root_service: str, resource: str | None = None, *,
                   fallback_resource: str | None = None, latency: bool = False, absent: bool = False,
                   events: bool = False) -> bool:
    """True when W shows the injected fault at the root service, so a flag that never took effect is caught."""
    baseline = payload.get("baseline")
    if events:
        return _warning_events(payload, root_service) >= 1 or _absent(payload, root_service)
    if absent:
        return _absent(payload, root_service)
    if latency:
        w = _p95_duration(payload, payload["window"], root_service)
        b = _p95_duration(payload, baseline, root_service) if baseline else None
        return w is not None and b is not None and w >= MIN_LATENCY_RATIO * b and w > b
    if resource:
        return _resource_raised(payload, root_service, resource)
    w_errors = _root_errors(payload, payload["window"], root_service)
    b_errors = _root_errors(payload, baseline, root_service) if baseline else 0
    if w_errors >= MIN_FAULT_ERRORS and w_errors > b_errors:
        return True
    return bool(fallback_resource) and _resource_raised(payload, root_service, fallback_resource)


def fault_check(case: str) -> dict:
    """The predefined check for one case, as keyword arguments to validate_capture."""
    return {"resource": RESOURCE_CASES.get(case), "fallback_resource": ERRORS_OR_RESOURCE_CASES.get(case),
            "latency": case in LATENCY_CASES, "absent": case in ABSENT_CASES, "events": case in EVENT_OR_ABSENT_CASES}


def validate_capture(payload: dict, root_service: str | None, resource: str | None = None, *,
                     fallback_resource: str | None = None, latency: bool = False, absent: bool = False,
                     events: bool = False) -> tuple[bool, list[str]]:
    if not any(True for _ in _spans(payload, payload["window"])):
        return False, ["no_spans_in_W"]
    if root_service and not fault_observed(payload, root_service, resource,
                                           fallback_resource=fallback_resource, latency=latency,
                                           absent=absent, events=events):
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
    valid, reasons = validate_capture(payload, CASES[args.case].root_service, **fault_check(args.case))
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
