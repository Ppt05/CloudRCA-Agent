"""Deterministic snapshot work shared by the queue worker and local checks."""

from backend.schemas import SnapshotAnalysisInput
from shared.b1 import analyze_b1


def analyze_input(payload: SnapshotAnalysisInput):
    result = analyze_b1(payload.snapshot, tuple(payload.window),
                        tuple(payload.baseline) if payload.baseline is not None else None,
                        payload.logs, payload.signals)
    return {**result, "data_origin": payload.data_origin, "origin_independently_verified": False, "llm_used": False}
