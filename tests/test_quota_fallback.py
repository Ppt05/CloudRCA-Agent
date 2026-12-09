"""Groq quota exhausted -> OpenRouter free gpt-oss-120b, then Gemini; every call records provider and model."""

import json
import os
import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import patch

import httpx
from pydantic import SecretStr

from backend.config import Settings, load_settings
from backend.llm import OPENROUTER_OSS_MODEL, Budget, ModelCalls, ProviderUnavailable

OK = httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": '{"ok": true}'}}]})
QUOTA = httpx.Response(429, headers={"retry-after": "3600"})  # daily window: longer than the session
MESSAGES = [{"role": "user", "content": "check"}]


def settings(**extra):
    return Settings(groq_api_key=SecretStr("synthetic-groq"), openrouter_api_key=SecretStr("synthetic-router"),
                    gemini_api_key=SecretStr("synthetic-gemini"), gemini_model="gemini-4-hydrogen",
                    llm_profile="single_groq", **extra)


class QuotaFallbackTests(unittest.TestCase):
    def setUp(self):
        self.saved, self.urls = [], []

    def save(self, role, digest, response, usage, error, provider, model):
        self.saved.append({"role": role, "request_hash": digest, "response": response, "usage": usage,
                           "error_code": error, "provider": provider, "model": model})

    def calls(self, config):
        return ModelCalls(config, Budget(limit_s=30), nullcontext, self.save)

    def post(self, answers):
        def send(url, **kwargs):
            self.urls.append((url, kwargs["json"]["model"]))
            host = "groq" if "groq.com" in url else "openrouter" if "openrouter" in url else "gemini"
            return answers[host].pop(0) if isinstance(answers[host], list) else answers[host]
        return send

    def test_single_groq_keeps_one_provider_by_default(self):
        with patch("backend.llm._request", side_effect=self.post({"groq": QUOTA})), patch("backend.llm.time.sleep"):
            with self.assertRaises(ProviderUnavailable):
                self.calls(settings()).ask("trace", MESSAGES)
        self.assertTrue(all("groq.com" in url for url, _ in self.urls))

    def test_quota_moves_to_openrouter_gpt_oss_and_records_it(self):
        calls = self.calls(settings(quota_fallback=True))
        with patch("backend.llm._request", side_effect=self.post({"groq": QUOTA, "openrouter": OK})), \
                patch("backend.llm.time.sleep"):
            self.assertEqual(json.loads(calls.ask("trace", MESSAGES)["content"]), {"ok": True})
        self.assertEqual(self.urls[-1], ("https://openrouter.ai/api/v1/chat/completions", OPENROUTER_OSS_MODEL))
        answered = self.saved[-1]
        self.assertEqual((answered["provider"], answered["model"]), ("openrouter_oss", OPENROUTER_OSS_MODEL))
        self.assertEqual(answered["usage"]["fallback_from"], "groq")
        self.assertEqual(calls.budget.fallbacks[-1], {"role": "trace", "from": "groq", "to": "openrouter_oss",
                                                       "reason": "quota_exhausted"})

    def test_later_roles_skip_groq_once_it_is_exhausted(self):
        calls = self.calls(settings(quota_fallback=True))
        with patch("backend.llm._request", side_effect=self.post({"groq": QUOTA, "openrouter": OK})), \
                patch("backend.llm.time.sleep"):
            calls.ask("trace", MESSAGES)
            before = len(self.urls)
            calls.ask("synthesizer", MESSAGES)
        self.assertEqual(len(self.urls), before + 1)
        self.assertIn("openrouter", self.urls[-1][0])

    def test_gemini_when_openrouter_also_fails(self):
        calls = self.calls(settings(quota_fallback=True))
        answers = {"groq": QUOTA, "openrouter": httpx.Response(429), "gemini": OK}
        with patch("backend.llm._request", side_effect=self.post(answers)), patch("backend.llm.time.sleep"):
            calls.ask("trace", MESSAGES)
        self.assertEqual(self.saved[-1]["provider"], "gemini")
        self.assertEqual([item["to"] for item in calls.budget.fallbacks], ["openrouter_oss", "gemini"])

    def test_without_fallback_keys_the_quota_error_stands(self):
        config = Settings(groq_api_key=SecretStr("synthetic-groq"), quota_fallback=True)
        with patch("backend.llm._request", side_effect=self.post({"groq": QUOTA})), patch("backend.llm.time.sleep"):
            with self.assertRaisesRegex(ProviderUnavailable, "quota_exhausted"):
                self.calls(config).ask("trace", MESSAGES)

    def test_replay_follows_the_recorded_providers_without_network(self):
        with patch("backend.llm._request", side_effect=self.post({"groq": QUOTA, "openrouter": OK})), \
                patch("backend.llm.time.sleep"):
            first = self.calls(settings(quota_fallback=True)).ask("trace", MESSAGES)
        recorded = list(self.saved)
        with patch("backend.llm._request", side_effect=AssertionError("replay must not call the network")):
            replay = ModelCalls(Settings(llm_profile="single_groq", quota_fallback=True), Budget(), nullcontext,
                                lambda *args: None, recorded)
            self.assertEqual(replay.ask("trace", MESSAGES), first)


class QuotaFallbackSettingTests(unittest.TestCase):
    def load(self, value):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, ".env")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(f"CLOUDRCA_QUOTA_FALLBACK={value}\n" if value is not None else "")
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("CLOUDRCA_QUOTA_FALLBACK", None)
                return load_settings(path)

    def test_values(self):
        self.assertIsNone(self.load(None).quota_fallback)
        self.assertTrue(self.load("1").quota_fallback)
        self.assertFalse(self.load("0").quota_fallback)
        with self.assertRaises(ValueError):
            self.load("yes")

    def test_demo_mixed_defaults_on_single_groq_off(self):
        on = ModelCalls(Settings(), Budget(), nullcontext, lambda *a: None)
        off = ModelCalls(Settings(llm_profile="single_groq"), Budget(), nullcontext, lambda *a: None)
        self.assertTrue(on._quota_fallback_on())
        self.assertFalse(off._quota_fallback_on())


if __name__ == "__main__":
    unittest.main()


class DailyLimitTests(unittest.TestCase):
    def test_daily_reset_does_not_wait(self):
        calls = ModelCalls(Settings(groq_api_key=SecretStr("synthetic-groq"), llm_profile="single_groq"),
                           Budget(limit_s=900), nullcontext, lambda *a: None)
        with patch("backend.llm._request", return_value=QUOTA) as network, patch("backend.llm.time.sleep") as sleep:
            with self.assertRaisesRegex(ProviderUnavailable, "quota_exhausted"):
                calls.ask("trace", MESSAGES)
        sleep.assert_not_called()
        self.assertEqual(network.call_count, 1)

    def test_per_minute_reset_still_waits(self):
        calls = ModelCalls(Settings(groq_api_key=SecretStr("synthetic-groq"), llm_profile="single_groq"),
                           Budget(limit_s=900), nullcontext, lambda *a: None)
        with patch("backend.llm._request", side_effect=[httpx.Response(429, headers={"retry-after": "5"}), OK]), \
                patch("backend.llm.time.sleep") as sleep:
            calls.ask("trace", MESSAGES)
        sleep.assert_called_once()
