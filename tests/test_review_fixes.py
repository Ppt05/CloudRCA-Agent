"""Regression tests for the 07/12/2026 review fixes; synthetic fixtures only."""

from contextlib import nullcontext
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from pydantic import SecretStr

from backend.agents import SnapshotTools, investigate, validate_report
from backend.analysis import analyze_input
from backend.auth import DUMMY_HASH, verify_password
from backend.config import Settings, load_settings
from backend.llm import Budget, ModelCalls, ProviderUnavailable
from scripts.demo_request import demo_request


class LlmResponseTests(unittest.TestCase):
    def calls(self, settings=None):
        saved = []
        settings = settings or Settings(groq_api_key=SecretStr("synthetic-groq-key"))
        return ModelCalls(settings, Budget(), nullcontext, lambda *args: saved.append(args)), saved

    def test_malformed_success_body_is_recorded_and_raises_provider_unavailable(self):
        for body in ({"choices": []}, {"choices": [{"message": None}]}, {"no_choices": True}):
            calls, saved = self.calls()
            with self.subTest(body=body), patch("backend.llm._request", return_value=httpx.Response(200, json=body)):
                with self.assertRaises(ProviderUnavailable) as raised:
                    calls.ask("trace", [{"role": "user", "content": "synthetic"}])
                self.assertEqual(str(raised.exception), "groq_malformed_response")
                self.assertEqual(saved[-1][4], "groq_malformed_response")

    def test_non_string_content_yields_partial_report_not_failed_session(self):
        payload = demo_request()
        correlation = analyze_input(payload)
        calls, _ = self.calls(Settings(groq_api_key=SecretStr("synthetic-groq-key"), llm_profile="single_groq"))
        tools = SnapshotTools(correlation, payload, calls.budget, nullcontext, lambda *args: None)
        body = {"choices": [{"message": {"role": "assistant", "content": ["not", "a", "string"]}}]}
        with patch("backend.llm._request", return_value=httpx.Response(200, json=body)):
            report = investigate(payload, correlation, calls, tools, lambda *args: None)
        self.assertIsNone(report["root_cause"])
        self.assertEqual(report["incomplete_reason"], "agent_output_invalid")

    def test_single_groq_profile_routes_every_role_to_groq(self):
        settings = Settings(groq_api_key=SecretStr("synthetic-groq-key"), llm_profile="single_groq")
        calls, saved = self.calls(settings)
        ok = {"choices": [{"message": {"role": "assistant", "content": "{}"}}]}
        with patch("backend.llm._request", return_value=httpx.Response(200, json=ok)) as network:
            for role in ("coordinator", "trace", "synthesizer"):
                calls.ask(role, [{"role": "user", "content": "synthetic"}])
        self.assertEqual({call[5] for call in saved}, {"groq"})
        self.assertTrue(all("api.groq.com" in call.args[0] for call in network.call_args_list))


class ValidatorAndToolTests(unittest.TestCase):
    def setUp(self):
        self.payload = demo_request()
        self.correlation = analyze_input(self.payload)
        self.registry = self.correlation["evidence"]
        self.tools = SnapshotTools(self.correlation, self.payload, Budget(), nullcontext, lambda *args: None)

    def draft(self, eid, service="payment"):
        return {"summary": {"text": "Observed", "evidence_ids": [eid]},
                "root_cause": {"text": "Hypothesis", "evidence_ids": [eid], "service": service,
                               "mechanism": "unknown", "confidence": "high"},
                "propagation": [], "alternatives": [], "gaps": [], "next_steps": []}

    def test_single_source_root_cause_is_a_warning_not_a_repair_problem(self):
        eid = next(k for k, v in self.registry.items() if v.get("scope") == "W" and v["source"] == "jaeger_snapshot")
        report, problems = validate_report(self.draft(eid), self.registry, self.tools.services)
        self.assertEqual(problems, [])
        self.assertEqual(report["root_cause"]["confidence"], "low")
        self.assertIn("Fewer than two telemetry source types support the root-cause hypothesis", report["gaps"])

    def test_root_cause_supported_only_by_baseline_evidence_is_removed(self):
        eid = next(k for k, v in self.registry.items() if v.get("scope") == "B" and v["source"] == "jaeger_snapshot")
        report, problems = validate_report(self.draft(eid), self.registry, self.tools.services)
        self.assertIsNone(report["root_cause"])
        self.assertTrue(problems)

    def test_find_traces_lists_error_traces_first(self):
        result = self.tools.call("find_traces", {}, ("find_traces",))
        counts = [item["error_span_count"] for item in result["items"]]
        self.assertEqual(counts, sorted(counts, reverse=True))
        self.assertGreater(counts[0], 0)


class ConfigAndAuthTests(unittest.TestCase):
    def load(self, contents):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / ".env"
            path.write_text(contents, encoding="utf-8")
            return load_settings(path)

    def test_cluster_database_host_requires_explicit_allowlist(self):
        url = "DATABASE_URL='postgresql://u:synthetic@cloudrca-postgres.cloudrca-app.svc.cluster.local:5432/db'\n"
        with self.assertRaises(ValueError) as raised:
            self.load(url)
        self.assertNotIn("synthetic", str(raised.exception))
        settings = self.load(url + "CLOUDRCA_DATABASE_HOSTS=cloudrca-postgres.cloudrca-app.svc.cluster.local\n")
        self.assertIsNotNone(settings.database_url)
        for bad in ("CLOUDRCA_DATABASE_HOSTS='evil host'\n", "CLOUDRCA_LLM_PROFILE=paid\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.load(bad)
        self.assertEqual(self.load("CLOUDRCA_LLM_PROFILE=single_groq\n").llm_profile, "single_groq")
        self.assertEqual(self.load("").llm_profile, "demo_mixed")

    def test_dummy_hash_never_verifies(self):
        self.assertFalse(verify_password("nonexistent-user-password", DUMMY_HASH))

    def test_failed_logins_for_one_account_do_not_lock_out_others(self):
        from fastapi.testclient import TestClient
        from backend import app as app_module

        class FakeDatabase:
            def __init__(self, settings):
                self.engine = type("Engine", (), {"dispose": lambda self: None})()

            def login(self, email, password):
                return "synthetic-token" if email == "good@localhost" else None

        settings = Settings(database_url=SecretStr("postgresql://u:p@127.0.0.1/db"), require_auth=False)
        with patch.object(app_module, "Database", FakeDatabase), TestClient(app_module.create_app(settings)) as client:
            for _ in range(5):
                self.assertEqual(client.post("/api/auth/login", json={"email": "victim@localhost", "password": "x" * 12}).status_code, 401)
            self.assertEqual(client.post("/api/auth/login", json={"email": "victim@localhost", "password": "x" * 12}).status_code, 429)
            self.assertEqual(client.post("/api/auth/login", json={"email": "good@localhost", "password": "x" * 12}).status_code, 200)

    def test_declared_oversized_body_is_rejected_before_reading(self):
        from fastapi.testclient import TestClient
        from backend.app import create_app
        with TestClient(create_app(Settings(require_auth=False))) as client:
            response = client.post("/api/incidents", content=b"{}",
                                    headers={"content-type": "application/json", "content-length": "20000000"})
        self.assertEqual(response.status_code, 413)


if __name__ == "__main__":
    unittest.main()
