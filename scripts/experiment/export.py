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


def validate_capture(payload: dict, root_service: str | None) -> tuple[bool, list[str]]:
    if not any(True for _ in _spans(payload, payload["window"])):
        return False, ["no_spans_in_W"]
    reasons = []
    if payload.get("baseline") and root_service and any(
            service == root_service and span_tags_have_error(span.get("tags"))
            for service, span in _spans(payload, payload["baseline"])):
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
    valid, reasons = validate_capture(payload, CASES[args.case].root_service)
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
