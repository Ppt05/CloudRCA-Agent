"""Emit an API request built only from handwritten synthetic fixtures."""

import json
from pathlib import Path

from backend.schemas import SnapshotAnalysisInput
from shared.logs import load_log_snapshot
from shared.signals import load_signal_snapshot
from shared.snapshot import load_jaeger_snapshot


def demo_request() -> SnapshotAnalysisInput:
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    return SnapshotAnalysisInput(
        data_origin="synthetic", window=[10000000, 11000000], baseline=[1000000, 2000000],
        snapshot=load_jaeger_snapshot(fixtures / "synthetic_correlation.json"),
        logs=load_log_snapshot(fixtures / "synthetic_logs.ndjson"),
        signals=load_signal_snapshot(fixtures / "synthetic_signals.json"),
    )


if __name__ == "__main__":
    payload = demo_request()
    assert payload.data_origin == "synthetic"
    print(json.dumps(payload.model_dump(mode="json", by_alias=True), ensure_ascii=True, allow_nan=False))
