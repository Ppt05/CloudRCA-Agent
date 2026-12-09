"""The UI can re-run a frozen experiment snapshot; the worker loads it server-side, labels never enter the input."""

import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from backend.cases import available_cases, load_case_input
from backend.config import Settings
from tests.test_live import FakeDatabase, demo_capture


def case_job(**overrides):
    body = {"source": "experiment_case", "case": "paymentFailure", "mode": "snapshot", **overrides}
    return {"id": uuid4(), "incident_id": uuid4(), "input_snapshot": body, "mode": body["mode"],
            "replay_of": body.get("replay_of")}


class CaseSourceTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        (root / "paymentFailure").mkdir()
        (root / "paymentFailure" / "request.json").write_text(json.dumps(demo_capture()["payload"]), encoding="utf-8")
        (root / "paymentFailure_invalid_x").mkdir()
        (root / "paymentFailure_invalid_x" / "request.json").write_text("{}", encoding="utf-8")
        self.settings = Settings(snapshots_path=str(root))

    def tearDown(self):
        self.folder.cleanup()

    def test_only_catalog_cases_with_a_snapshot_are_listed(self):
        listed = available_cases(self.settings)
        self.assertEqual([item["case"] for item in listed], ["paymentFailure"])
        self.assertEqual(listed[0]["root_service"], "payment")
        self.assertIsNone(load_case_input(self.settings, "paymentFailure_invalid_x"))
        self.assertIsNone(load_case_input(self.settings, "../paymentFailure"))

    def test_case_is_found_from_the_frozen_window(self):
        from backend.cases import case_for_window
        root = Path(self.settings.snapshots_path)
        (root / "paymentFailure" / "manifest.json").write_text(json.dumps({"window": [1, 2]}), encoding="utf-8")
        self.assertEqual(case_for_window(self.settings, [1, 2])["root_service"], "payment")
        self.assertIsNone(case_for_window(self.settings, [3, 4]))

    def test_request_schema(self):
        from backend.schemas import ExperimentCaseInput
        ExperimentCaseInput.model_validate({"source": "experiment_case", "case": "adHighCpu", "method": "full_routed"})
        for bad in ({"case": "../etc"}, {"case": "x", "snapshot": {}}, {"case": "x", "mode": "replay"}):
            with self.assertRaises(ValidationError):
                ExperimentCaseInput.model_validate({"source": "experiment_case", **bad})

    def test_worker_loads_the_frozen_snapshot_and_freezes_it_as_input(self):
        from backend import worker
        database = FakeDatabase(case_job(method="full_routed"))
        worker.run_once(database, self.settings)
        frozen = database.replaced[0][1]
        self.assertEqual((frozen["data_origin"], frozen["mode"], frozen["method"]), ("gke_capture", "snapshot", "full_routed"))
        self.assertNotIn("source", frozen)
        result, error = database.finished
        self.assertIsNone(error)
        self.assertTrue(result["b1"]["ranking"])

    def test_unknown_case_fails_with_code(self):
        from backend import worker
        database = FakeDatabase(case_job(case="cartFailure"))
        worker.run_once(database, self.settings)
        self.assertEqual(database.finished, (None, "experiment_case_not_found"))

    def test_replay_reuses_the_recorded_input(self):
        from unittest.mock import patch
        from backend import worker
        original = str(uuid4())
        frozen = {**demo_capture()["payload"], "mode": "record", "method": "full_routed"}
        database = FakeDatabase(case_job(mode="replay", replay_of=original), {original: frozen})
        with patch.object(worker, "_run_llm", return_value=None):
            worker.run_once(database, self.settings)
        replaced = database.replaced[0][1]
        self.assertEqual((replaced["mode"], replaced["replay_of"], replaced["method"]), ("replay", original, "full_routed"))


if __name__ == "__main__":
    unittest.main()
