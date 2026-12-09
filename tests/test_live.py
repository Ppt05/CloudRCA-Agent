"""Live GKE mode: frozen capture, replay without capture, per-source health; results API."""

import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from pydantic import SecretStr, ValidationError

from backend.config import Settings
from scripts.demo_request import demo_request

W = [1_800_000_000_000_000, 1_800_000_600_000_000]
B = [1_799_998_800_000_000, 1_799_999_400_000_000]


def demo_capture(gaps=()):
    payload = demo_request().model_dump(by_alias=True, exclude_none=True)
    payload.update(data_origin="gke_capture")
    payload.pop("mode", None)
    return {"payload": payload, "manifest": {}, "gaps": list(gaps)}


class FakeDatabase:
    def __init__(self, job, inputs=None):
        self.job, self.inputs, self.replaced, self.finished, self.events = job, dict(inputs or {}), [], None, []

    @contextmanager
    def worker_lock(self):
        yield object()

    def recover_running(self):
        pass

    def claim_next(self):
        job, self.job = self.job, None
        return job

    def replace_input(self, investigation_id, payload):
        self.replaced.append((investigation_id, payload))

    def input_of(self, investigation_id):
        return self.inputs.get(str(investigation_id))

    def event(self, investigation_id, action, summary):
        self.events.append((action, summary))

    def finish(self, investigation_id, result, error_code=None):
        self.finished = (result, error_code)
        return "completed" if result else "failed"


def live_job(**overrides):
    body = {"source": "gke_live", "window": W, "baseline": B, "mode": "snapshot", **overrides}
    return {"id": uuid4(), "incident_id": uuid4(), "input_snapshot": body, "mode": body["mode"],
            "replay_of": body.get("replay_of")}


class LiveInputTest(unittest.TestCase):
    def test_live_input_rejects_snapshot_fields(self):
        from backend.schemas import LiveAnalysisInput
        with self.assertRaises(ValidationError):
            LiveAnalysisInput.model_validate({"source": "gke_live", "window": W, "baseline": B,
                                              "snapshot": {"data": []}})

    def test_live_input_rejects_window_over_two_hours(self):
        from backend.schemas import LiveAnalysisInput
        with self.assertRaises(ValidationError):
            LiveAnalysisInput.model_validate({"source": "gke_live", "window": [W[0], W[0] + 7_200_000_001],
                                              "baseline": None})


class LiveWorkerTest(unittest.TestCase):
    def test_worker_live_capture_freezes_input(self):
        from backend import worker
        database = FakeDatabase(live_job())
        with patch.object(worker, "capture_live", return_value=demo_capture()) as captured:
            worker.run_once(database, Settings())
        captured.assert_called_once()
        self.assertEqual(len(database.replaced), 1)
        self.assertEqual(database.replaced[0][1]["data_origin"], "gke_capture")
        result, error = database.finished
        self.assertIsNone(error)
        self.assertTrue(result["b1"]["ranking"])
        self.assertIn("capture", [action for action, _ in database.events])

    def test_worker_live_replay_does_not_capture(self):
        from backend import worker
        original = str(uuid4())
        frozen = {**demo_capture()["payload"], "mode": "record"}
        database = FakeDatabase(live_job(mode="replay", replay_of=original), {original: frozen})
        with patch.object(worker, "capture_live", side_effect=AssertionError("must not capture")), \
                patch.object(worker, "_run_llm", return_value=None) as llm:
            worker.run_once(database, Settings())
        replaced = database.replaced[0][1]
        self.assertEqual((replaced["mode"], replaced["replay_of"]), ("replay", original))
        self.assertEqual(replaced["snapshot"], frozen["snapshot"])
        llm.assert_called_once()

    def test_worker_live_replay_of_non_capture_is_rejected(self):
        from backend import worker
        original = str(uuid4())
        database = FakeDatabase(live_job(mode="replay", replay_of=original),
                                {original: {**demo_capture()["payload"], "data_origin": "synthetic"}})
        with patch.object(worker, "capture_live", side_effect=AssertionError("must not capture")):
            worker.run_once(database, Settings())
        self.assertEqual(database.finished, (None, "replay_snapshot_mismatch"))

    def test_worker_live_source_down_partial(self):
        from backend import worker
        captured = demo_capture(["source_unavailable:opensearch"])
        captured["payload"]["logs"] = None
        database = FakeDatabase(live_job())
        with patch.object(worker, "capture_live", return_value=captured):
            worker.run_once(database, Settings())
        result, error = database.finished
        self.assertIsNone(error)
        self.assertIn("source_unavailable:opensearch", [gap["reason"] for gap in result["gaps"]])
        self.assertEqual(result["status"], "partial")

    def test_informational_capture_gaps_do_not_force_partial(self):
        from backend import worker
        database = FakeDatabase(live_job())
        with patch.object(worker, "capture_live", return_value=demo_capture(["traces_sampled:W"])), \
                patch.object(worker, "analyze_input", side_effect=lambda p: {"gaps": [], "status": "ok", "evidence": {}}):
            worker.run_once(database, Settings())
        result, _ = database.finished
        self.assertEqual(result["status"], "ok")
        self.assertIn("traces_sampled:W", [gap["reason"] for gap in result["gaps"]])

    def test_worker_live_without_config_fails_with_code(self):
        from backend import worker
        database = FakeDatabase(live_job())
        worker.run_once(database, Settings())
        self.assertEqual(database.finished, (None, "capture_not_configured"))


class LiveApiTest(unittest.TestCase):
    def _client(self, settings):
        from fastapi.testclient import TestClient
        from backend import app as app_module
        return TestClient(app_module.create_app(settings))

    def test_health_reports_sources_not_configured(self):
        with self._client(Settings(require_auth=False)) as client:
            body = client.get("/api/health", params={"probe_sources": "true"}).json()
        self.assertEqual(body["sources"], {name: "not_configured" for name in
                                           ("jaeger", "opensearch", "prometheus", "kubernetes")})

    def test_malformed_snapshot_error_does_not_mention_live_model(self):
        with self._client(Settings(require_auth=False)) as client:
            response = client.post(f"/api/incidents/{uuid4()}/investigations",
                                   json={"data_origin": "synthetic", "window": W, "snapshot": {"data": "bad"}})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("LiveAnalysisInput", response.text)
        self.assertNotIn("source", response.text)

    def test_live_enqueue_refused_without_capture_config(self):
        with self._client(Settings(require_auth=False)) as client:
            response = client.post(f"/api/incidents/{uuid4()}/investigations",
                                   json={"source": "gke_live", "window": W, "baseline": B})
        self.assertEqual(response.status_code, 409)


class ResultsApiTest(unittest.TestCase):
    def _client(self, **settings):
        from fastapi.testclient import TestClient
        from backend import app as app_module
        return TestClient(app_module.create_app(Settings(**settings)))

    def test_results_endpoint_requires_auth(self):
        with self._client(require_auth=True) as client:
            self.assertIn(client.get("/api/experiments/results").status_code, {401, 503})

    def test_results_endpoint_404_when_missing(self):
        with self._client(require_auth=False, results_path="/nonexistent/results.json") as client:
            response = client.get("/api/experiments/results")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Chưa có kết quả thực nghiệm")

    def test_results_endpoint_returns_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.json"
            path.write_text(json.dumps({"rows": [], "summary": {"note": "x"}}), encoding="utf-8")
            with self._client(require_auth=False, results_path=str(path)) as client:
                body = client.get("/api/experiments/results").json()
        self.assertEqual(body["summary"]["note"], "x")


class SettingsTest(unittest.TestCase):
    def test_env_paths_load(self):
        from backend.config import load_settings
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text("CLOUDRCA_CAPTURE_CONFIG=datasets/experiment-config.json\n"
                           "CLOUDRCA_RESULTS_PATH=datasets/results/results.json\n", encoding="utf-8")
            with patch.dict("os.environ", {}, clear=True):
                settings = load_settings(env)
        self.assertEqual(settings.capture_config_path, "datasets/experiment-config.json")
        self.assertEqual(settings.results_path, "datasets/results/results.json")

    def test_snapshots_path_from_env_file_and_environment(self):
        from backend.config import load_settings
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text("CLOUDRCA_SNAPSHOTS_PATH=/data/snapshots\n", encoding="utf-8")
            with patch.dict("os.environ", {}, clear=True):
                self.assertEqual(load_settings(env).snapshots_path, "/data/snapshots")
            with patch.dict("os.environ", {"CLOUDRCA_SNAPSHOTS_PATH": "/mnt/snap"}, clear=True):
                self.assertEqual(load_settings(env).snapshots_path, "/mnt/snap")



@unittest.skipUnless(__import__("os").environ.get("CLOUDRCA_TEST_DATABASE_URL"),
                     "needs an explicit dedicated local test database")
class LivePostgresTest(unittest.TestCase):
    def test_replace_input_freezes_capture_and_input_of_reads_it(self):
        import os
        from backend.database import AnalysisCancelled, Database
        from backend.config import load_settings
        with patch.dict(os.environ, {"DATABASE_URL": os.environ["CLOUDRCA_TEST_DATABASE_URL"]}, clear=True):
            database = Database(load_settings())
        database.initialize()
        incident = database.create_incident("live test", None)
        queued = database.enqueue(incident["id"], {"source": "gke_live", "window": W, "baseline": B, "mode": "snapshot"})
        frozen = demo_capture()["payload"]
        with self.assertRaises(AnalysisCancelled):
            database.replace_input(queued["id"], frozen)  # still queued, not running
        job = database.claim_next()
        while job["id"] != queued["id"]:
            database.finish(job["id"], None)
            job = database.claim_next()
        database.replace_input(job["id"], frozen)
        self.assertEqual(database.input_of(job["id"])["data_origin"], "gke_capture")
        database.finish(job["id"], None, "test_done")


if __name__ == "__main__":
    unittest.main()
