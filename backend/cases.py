"""Frozen experiment cases the UI can re-run. Snapshots are label-redacted at export; the answer (root service)
is returned to the UI only for the human to compare after the run and never enters the agent input."""

import json
from pathlib import Path

from eval.cases import CASES

MAX_SNAPSHOT_BYTES = 60_000_000


def _request_path(settings, case: str) -> Path | None:
    if case not in CASES:
        return None
    path = Path(settings.snapshots_path) / case / "request.json"
    return path if path.is_file() else None


def available_cases(settings) -> list[dict]:
    return [{"case": name, "description": spec.description, "split": spec.split, "difficulty": spec.difficulty,
             "root_service": spec.root_service, "mechanism": spec.mechanism}
            for name, spec in CASES.items() if _request_path(settings, name) is not None]


def load_case_input(settings, case: str) -> dict | None:
    """The frozen SnapshotAnalysisInput dict of one case, or None when the case or its snapshot is unknown."""
    path = _request_path(settings, case)
    if path is None or path.stat().st_size > MAX_SNAPSHOT_BYTES:
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def case_for_window(settings, window) -> dict | None:
    """Which listed case a frozen input came from, matched by its incident window (manifest.json, a small file)."""
    if not isinstance(window, list):
        return None
    for item in available_cases(settings):
        try:
            manifest = json.loads((Path(settings.snapshots_path) / item["case"] / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if manifest.get("window") == window:
            return item
    return None
