"""Independent input/config checks; framework checks skip explicitly if unavailable."""

import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pydantic import SecretStr, ValidationError

from backend.analysis import analyze_input
from backend.config import Settings, load_settings
from backend.schemas import SnapshotAnalysisInput
from scripts.demo_request import demo_request


API_AVAILABLE = all(importlib.util.find_spec(name) is not None for name in ("fastapi", "sqlalchemy", "psycopg", "httpx"))


class BackendInputTests(unittest.TestCase):
    def test_gemini_env_is_explicit_masked_validated_and_process_env_takes_priority(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / '.env'
            path.write_text("GEMINI_API_KEY='synthetic-gemini-key'\nGEMINI_MODEL=gemini-4-hydrogen\n", encoding='utf-8')
            settings = load_settings(path)
            self.assertTrue(settings.presence()['gemini_api_key_present'])
            self.assertTrue(settings.presence()['gemini_model_present'])
            self.assertEqual(settings.gemini_model, 'gemini-4-hydrogen')
            for output in (repr(settings), settings.model_dump_json(), json.dumps(settings.presence())):
                self.assertNotIn('synthetic-gemini-key', output)
            os.environ['GEMINI_API_KEY'] = 'synthetic-process-gemini'
            os.environ['GEMINI_MODEL'] = 'gemini-configured-model'
            overridden = load_settings(path)
            self.assertEqual(overridden.gemini_api_key.get_secret_value(), 'synthetic-process-gemini')
            self.assertEqual(overridden.gemini_model, 'gemini-configured-model')
            os.environ['GEMINI_MODEL'] = 'synthetic-secret-in-wrong-field'
            with self.assertRaises(ValueError) as caught:
                load_settings(path)
            self.assertNotIn('synthetic-secret-in-wrong-field', str(caught.exception))

    def test_google_key_alias_and_process_priority_over_file_canonical_key(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / '.env'
            path.write_text('GOOGLE_API_KEY=synthetic-google-alias\nGEMINI_MODEL=gemini-4-hydrogen\n',encoding='utf-8')
            self.assertEqual(load_settings(path).gemini_api_key.get_secret_value(),'synthetic-google-alias')
            path.write_text('GEMINI_API_KEY=synthetic-file-canonical\n',encoding='utf-8')
            os.environ['GOOGLE_API_KEY']='synthetic-process-alias'
            self.assertEqual(load_settings(path).gemini_api_key.get_secret_value(),'synthetic-process-alias')
            os.environ['GEMINI_API_KEY']='synthetic-process-canonical'
            self.assertEqual(load_settings(path).gemini_api_key.get_secret_value(),'synthetic-process-canonical')

    def test_openrouter_env_is_explicit_masked_and_process_env_takes_priority(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / '.env'
            path.write_text("OPENROUTER_API_KEY='synthetic-router-key'\n",encoding='utf-8')
            settings = load_settings(path)
            self.assertTrue(settings.presence()['openrouter_api_key_present'])
            self.assertNotIn('synthetic-router-key',repr(settings))
            self.assertNotIn('synthetic-router-key',settings.model_dump_json())
            os.environ['OPENROUTER_API_KEY']='synthetic-process-key'
            self.assertEqual(load_settings(path).openrouter_api_key.get_secret_value(),'synthetic-process-key')

    def test_second_openrouter_key_and_model_overrides_are_explicit_and_masked(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / '.env'
            path.write_text("OPENROUTER_API_KEY=synthetic-router-one\nOPENROUTER_API_KEY_2=synthetic-router-two\n"
                            "OPENROUTER_MODEL=nvidia/other-model:free\nOPENROUTER_MODEL_2=nvidia/ultra-model:free\n", encoding='utf-8')
            settings = load_settings(path)
            self.assertTrue(settings.presence()['openrouter_api_key_2_present'])
            self.assertEqual(settings.openrouter_api_key_2.get_secret_value(), 'synthetic-router-two')
            self.assertEqual((settings.openrouter_model, settings.openrouter_model_2), ('nvidia/other-model:free', 'nvidia/ultra-model:free'))
            for output in (repr(settings), settings.model_dump_json(), json.dumps(settings.presence())):
                self.assertNotIn('synthetic-router-two', output)
            path.write_text("OPENROUTER_MODEL_2=synthetic secret in wrong field\n", encoding='utf-8')
            with self.assertRaises(ValueError) as caught:
                load_settings(path)
            self.assertNotIn('synthetic', str(caught.exception))

    def test_calculation_tags_are_rejected_before_queueing_in_every_scope(self):
        valid = demo_request().model_dump(mode="json", by_alias=True)
        invalid_tags = ({}, [None], [{"value": True}],
                        [{"key": "error", "type": "string", "value": "true"}],
                        [{"key": "error", "type": "bool", "value": 1}],
                        [{"key": "otel.status_code", "type": "string", "value": "error"}],
                        [{"key": "otel.status_code", "type": "bool", "value": True}])
        for timestamp in (valid["window"][0], valid["baseline"][0], valid["window"][1]):
            for tags in invalid_tags:
                wire = json.loads(json.dumps(valid))
                span = wire["snapshot"]["data"][0]["spans"][0]
                span.update(startTime=timestamp, tags=tags)
                with self.subTest(timestamp=timestamp, tags=tags), self.assertRaises(ValidationError):
                    SnapshotAnalysisInput.model_validate(wire)

    def test_supported_calculation_tags_and_unrelated_tags_roundtrip_and_analyze(self):
        for tags in (None, [], [{"key": "error", "type": "bool", "value": False}],
                     [{"key": "error", "type": "bool", "value": True}],
                     *([{ "key": "otel.status_code", "type": "string", "value": status}]
                       for status in ("UNSET", "OK", "ERROR")),
                     [{"key": "custom", "type": "vendor", "value": {"nested": [1, True]}}]):
            wire = demo_request().model_dump(mode="json", by_alias=True)
            wire["snapshot"]["data"][0]["spans"][0]["tags"] = tags
            with self.subTest(tags=tags):
                payload = SnapshotAnalysisInput.model_validate(wire)
                self.assertEqual(payload.snapshot.data[0].spans[0].model_extra["tags"], tags)
                self.assertIn("b1", analyze_input(payload))

    def test_validated_api_payload_runs_real_b1_without_config_or_cloud(self):
        payload = demo_request()
        wire = payload.model_dump(mode="json", by_alias=True)
        result = analyze_input(SnapshotAnalysisInput.model_validate(wire))
        self.assertEqual(result["data_origin"], "synthetic")
        self.assertFalse(result["llm_used"])
        self.assertFalse(result["origin_independently_verified"])
        self.assertIn("b1", result)
        self.assertNotIn("GROQ_API_KEY", json.dumps(result))
        self.assertNotIn("database_url", result)

    def test_api_input_rejects_file_paths_duplicate_ids_and_invalid_windows(self):
        valid = demo_request().model_dump(mode="json", by_alias=True)
        for change in ("file_path", "duplicate", "overlap", "missing_origin", "nonfinite_extra"):
            value = json.loads(json.dumps(valid))
            if change == "file_path":
                value["path"] = "../.env"
            elif change == "duplicate":
                value["logs"].append(value["logs"][0])
            elif change == "overlap":
                value["baseline"] = value["window"]
            elif change == "missing_origin":
                del value["data_origin"]
            else:
                value["snapshot"]["extra"] = float("nan")
            with self.subTest(change=change), self.assertRaises(ValidationError):
                SnapshotAnalysisInput.model_validate(value)

    def test_explicit_parent_env_file_keeps_secrets_out_of_repr_and_status(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / ".env"
            path.write_text("# synthetic config only\nGROQ_API_KEY='synthetic-private-key'\nDATABASE_URL='postgresql+psycopg://demo:synthetic-db-pass@127.0.0.1:55432/demo'\n", encoding="utf-8")
            settings = load_settings(path)
            self.assertEqual(settings.presence(), {"database_url_present": True, "groq_api_key_present": True, "openrouter_api_key_present": False, "openrouter_api_key_2_present": False, "gemini_api_key_present": False, "gemini_model_present": False})
            for output in (repr(settings), settings.model_dump_json(), json.dumps(settings.presence())):
                self.assertNotIn("synthetic-private-key", output)
                self.assertNotIn("synthetic-db-pass", output)
            self.assertEqual(os.environ, {})
            self.assertEqual(load_settings().presence(), {"database_url_present": False, "groq_api_key_present": False, "openrouter_api_key_present": False, "openrouter_api_key_2_present": False, "gemini_api_key_present": False, "gemini_model_present": False})
            os.environ["CLOUDRCA_ENV_FILE"] = str(path)
            os.environ["GROQ_API_KEY"] = "process-priority"
            self.assertEqual(load_settings().groq_api_key.get_secret_value(), "process-priority")

    def test_bad_config_and_nonlocal_database_fail_without_values(self):
        for contents in ("DATABASE_URL='postgresql://demo:synthetic-secret@example.com/db'",
                         "DATABASE_URL='sqlite:///fake.db'", "GROQ_API_KEY='unterminated",
                         "GROQ_API_KEY=x\nGROQ_API_KEY=y", "DATABASE_URL='postgresql://u:p@localhost/db?host=remote'"):
            with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
                path = Path(directory) / ".env"
                path.write_text(contents, encoding="utf-8")
                with self.assertRaises(ValueError) as caught:
                    load_settings(path)
                self.assertNotIn("synthetic-secret", str(caught.exception))


@unittest.skipUnless(API_AVAILABLE, "FastAPI/SQLAlchemy/psycopg/httpx are unavailable; no mock database substitute")
class ApiWithoutDatabaseTests(unittest.TestCase):
    def test_health_and_validation_are_safe_and_database_is_explicitly_unavailable(self):
        from fastapi.testclient import TestClient
        from backend.app import create_app
        with TestClient(create_app(Settings(groq_api_key=SecretStr("synthetic-private-key"), require_auth=False))) as client:
            response = client.get("/api/health")
            self.assertEqual(response.json()["status"], "degraded")
            self.assertNotIn("synthetic-private-key", response.text)
            response = client.post("/api/incidents", json={"description": {"synthetic-private": True}})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("synthetic-private", response.text)
            response = client.post("/api/incidents", json={"description": "synthetic incident"})
            self.assertEqual(response.status_code, 503)
            response = client.post("/api/incidents", content='{"description":"a","description":"b"}', headers={"content-type": "application/json"})
            self.assertEqual(response.status_code, 422)

    def test_invalid_calculation_tags_return_422_before_database_access(self):
        from fastapi.testclient import TestClient
        from backend.app import create_app
        from uuid import uuid4
        wire = demo_request().model_dump(mode="json", by_alias=True)
        wire["snapshot"]["data"][0]["spans"][0]["tags"] = [
            {"key": "error", "type": "string", "value": "true"}]
        with TestClient(create_app(Settings(require_auth=False))) as client:
            response = client.post(f"/api/incidents/{uuid4()}/investigations", json=wire)
            self.assertEqual(response.status_code, 422)

    def test_foreign_origin_rejected_unless_configured(self):
        from fastapi.testclient import TestClient
        from backend.app import create_app
        public = "https://demo.example.test"
        with patch.dict(os.environ, {"CLOUDRCA_ALLOWED_ORIGINS": ""}):
            with TestClient(create_app(Settings(require_auth=False))) as client:
                self.assertEqual(client.post("/api/auth/logout", headers={"origin": public}).status_code, 403)
        with patch.dict(os.environ, {"CLOUDRCA_ALLOWED_ORIGINS": public + "/"}):
            with TestClient(create_app(Settings(require_auth=False))) as client:
                self.assertNotEqual(client.post("/api/auth/logout", headers={"origin": public}).status_code, 403)
                self.assertEqual(client.post("/api/auth/logout", headers={"origin": "https://evil.test"}).status_code, 403)


@unittest.skipUnless(API_AVAILABLE and os.environ.get("CLOUDRCA_TEST_DATABASE_URL"),
                     "Real API/PostgreSQL roundtrip needs dependencies and an explicit dedicated local test database")
class ApiPostgresIntegrationTests(unittest.TestCase):
    def test_evidence_content_persistence_api_retrieval_and_investigation_isolation(self):
        from scripts.smoke_postgres import _api_roundtrip
        with patch.dict(os.environ, {"DATABASE_URL": os.environ["CLOUDRCA_TEST_DATABASE_URL"]}, clear=True):
            settings = load_settings()
        _api_roundtrip(settings.database_url.get_secret_value())


if __name__ == "__main__":
    unittest.main()
