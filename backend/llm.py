"""Role-specific Gemini/Groq/OpenRouter calls and database cassettes; no stored credentials."""

from dataclasses import dataclass, field
import asyncio
from hashlib import sha256
import json
import os
import re
import time

import httpx

from shared.redaction import redact_content


MODEL = "openai/gpt-oss-120b"
OPENROUTER_MODEL = "nvidia/nemotron-3.5-super-vl:free"
_LABEL = re.compile(r"feature_flag[\w.]*|ground_truth|scenario_name|scenario_id|flagd|paymentFailure|adHighCpu|paymentUnreachable|"
                    r"productCatalogFailure|cartFailure|adFailure|recommendationCacheFailure|"
                    r"kafkaQueueProblems|failedReadinessProbe|loadGeneratorFloodHomepage", re.I)
_LABEL_ASSIGNMENT = re.compile(r'''\b(?:feature_flag[\w.]*|ground_truth|scenario_name|scenario_id)\s*[:=]\s*(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;]+)''', re.I)


def safe_content(value):
    if isinstance(value, str):
        if value.lstrip().startswith(("{", "[")):
            try:
                return json.dumps(safe_content(json.loads(value)), ensure_ascii=False)
            except ValueError:
                pass
        return _LABEL.sub("[REDACTED_LABEL]", _LABEL_ASSIGNMENT.sub("[REDACTED_LABEL]", redact_content(value)))
    if isinstance(value, list):
        return [safe_content(item) for item in value]
    if isinstance(value, dict):
        if isinstance(value.get("key"), str) and "value" in value:
            value = {**value, "key": "[REDACTED_LABEL]", "value": "[REDACTED_LABEL]"} if _LABEL.search(value["key"]) else redact_content(value)
        protected = {"evidence_ids", "evidence_id", "lineage", "trace_id", "span_id", "parent_span_id",
                     "child_evidence_ids", "span_evidence_ids", "log_evidence_id"}
        return {key: item if key in protected else "[REDACTED]" if redact_content({key: "placeholder"})[key] == "[REDACTED]"
                else safe_content(item) for key, item in value.items() if not _LABEL.search(str(key))}
    return value


class BudgetExceeded(Exception):
    pass


class ProviderUnavailable(Exception):
    pass


def _request(url, *, headers, json, timeout):
    async def send():
        async with asyncio.timeout(timeout):
            async with httpx.AsyncClient(timeout=timeout) as client:
                return await client.post(url, headers=headers, json=json)
    return asyncio.run(send())


GROQ_429_WAITS = 4  # rate-limit waits allowed per call
GROQ_429_MAX_WAIT_S = 60.0


def _duration_s(text):
    """Groq reset headers such as '5.1s', '1m2.3s' or '450ms' to seconds; None if unreadable."""
    match = re.fullmatch(r"(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?", (text or "").strip())
    if not match or not any(match.groups()):
        return None
    minutes, seconds, millis = (float(group or 0) for group in match.groups())
    return minutes * 60 + seconds + millis / 1000


def _rate_limit_delay(headers, waits):
    try:
        retry_after = float(headers.get("retry-after", ""))
    except ValueError:
        retry_after = None
    reset = retry_after if retry_after is not None else _duration_s(headers.get("x-ratelimit-reset-tokens"))
    return min(GROQ_429_MAX_WAIT_S, max(1.0, reset if reset is not None else 2.0 ** (waits + 1)))


def _session_seconds():
    try:
        return float(os.environ.get("CLOUDRCA_SESSION_SECONDS", "") or 300)
    except ValueError:
        return 300.0


@dataclass
class Budget:
    llm_calls: int = 0
    tool_calls: int = 0
    input_bytes: int = 0
    openrouter_calls: int = 0
    rate_limit_waits: int = 0
    # Wall-clock cap for one session; CLOUDRCA_SESSION_SECONDS overrides the 300 s default.
    limit_s: float = field(default_factory=_session_seconds)
    started: float = field(default_factory=time.monotonic)

    def check(self):
        if time.monotonic() - self.started >= self.limit_s:
            raise BudgetExceeded("time_budget_exhausted")

    def release_llm(self, request):
        """Undo reserve_llm for a groq request the provider rejected with 429 before doing any work."""
        self.llm_calls -= 1
        self.input_bytes -= len(json.dumps(request, ensure_ascii=False).encode())

    def reserve_llm(self, request, provider="groq"):
        self.check()
        size = len(json.dumps(request, ensure_ascii=False).encode())
        # UTF-8 bytes conservatively bound input tokens, including tools and retry prompts.
        if self.llm_calls >= 12 or self.input_bytes + size > 60_000:
            raise BudgetExceeded("llm_or_input_budget_exhausted")
        if provider == "openrouter":
            if self.openrouter_calls >= 2:
                raise BudgetExceeded("openrouter_session_budget_exhausted")
            self.openrouter_calls += 1
        self.llm_calls += 1
        self.input_bytes += size

    def reserve_tool(self):
        self.check()
        if self.tool_calls >= 20:
            raise BudgetExceeded("tool_budget_exhausted")
        self.tool_calls += 1


class ModelCalls:
    def __init__(self, settings, budget, gate, save, replay=None):
        self.settings, self.budget, self.gate, self.save = settings, budget, gate, save
        self.replay = None if replay is None else list(replay)

    def ask(self, role, messages, *, limit=1000):
        messages = safe_content(messages)
        if getattr(self.settings, "llm_profile", "demo_mixed") == "single_groq":
            provider = "groq"  # D-02: one model for every role and every compared method.
        else:
            provider = "gemini" if role == "coordinator" else "openrouter" if role in {"synthesizer", "synthesizer_repair", "b2"} else "groq"
        if self.replay:
            provider = self.replay[0].get("provider", "groq")
        if provider not in {"groq", "openrouter", "gemini"}:
            raise ProviderUnavailable("cassette_provider_unsupported")
        model = self.settings.gemini_model if provider == "gemini" else OPENROUTER_MODEL if provider == "openrouter" else MODEL
        if self.replay and provider == "gemini":
            model = self.replay[0].get("model")
        if not model:
            raise ProviderUnavailable("gemini_model_not_configured")
        request = {"model": model, "messages": messages, "temperature": 0,
                   "response_format": {"type": "json_object"}}
        if provider == "openrouter":
            request.update(max_tokens=limit, reasoning={"enabled": False},
                           provider={"max_price": {"prompt": 0, "completion": 0}, "allow_fallbacks": False,
                                     "require_parameters": True})
            secret = self.settings.openrouter_api_key
            url = "https://openrouter.ai/api/v1/chat/completions"
        elif provider == "gemini":
            # Gemini's cap includes mandatory thinking; retain the original cap for old cassettes.
            output_cap = self.replay[0]["usage"].get("request_max_tokens", limit) if self.replay else max(limit, 4096)
            request.update(reasoning_effort="low", max_tokens=output_cap)
            secret = self.settings.gemini_api_key
            url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
        else:
            request.update(reasoning_effort="low", max_completion_tokens=limit)
            secret = self.settings.groq_api_key
            url = "https://api.groq.com/openai/v1/chat/completions"
        digest = sha256(json.dumps(request, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if (self.replay and provider == "gemini" and "request_max_tokens" not in self.replay[0]["usage"]
                and digest != self.replay[0]["request_hash"]):
            # Early Gemini error cassettes omitted the cap; the hash still authenticates it.
            request["max_tokens"] = max(limit, 4096)
            digest = sha256(json.dumps(request, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        attempts = min(3, 2 - self.budget.openrouter_calls) if provider == "openrouter" else 3
        if attempts <= 0:
            raise BudgetExceeded("openrouter_session_budget_exhausted")
        if self.replay is not None:
            for attempt in range(attempts):
                with self.gate():
                    self.budget.reserve_llm(request, provider)
                    if not self.replay:
                        raise ProviderUnavailable("replay_cassette_exhausted")
                    saved = self.replay.pop(0)
                    if saved["request_hash"] != digest or saved["role"] != role or saved.get("model", MODEL) != model:
                        raise ProviderUnavailable("replay_request_mismatch")
                    self.save(role, digest, saved["response"], {"replayed": True, "original_usage": saved["usage"]}, saved["error_code"], provider, model)
                    if not saved["error_code"]:
                        return saved["response"]
                    retry = saved["error_code"] in {"quota_exhausted", provider + "_connection_or_timeout", "groq_http_400_json_validate_failed"} or saved["error_code"].startswith(provider + "_http_5")
                    if not retry or attempt == attempts - 1 or not self.replay:
                        raise ProviderUnavailable(saved["error_code"])
        if secret is None:
            raise ProviderUnavailable(provider + "_key_not_configured")
        key = secret.get_secret_value()
        wire = json.dumps(request)
        if any(value is not None and value.get_secret_value() in wire
               for value in (self.settings.groq_api_key, self.settings.openrouter_api_key, self.settings.gemini_api_key)):
            raise ProviderUnavailable("credential_in_input_rejected")
        if _LABEL.search(wire):
            raise ProviderUnavailable("label_in_outbound_identity_rejected")
        attempt, waits = 0, 0
        while attempt < attempts:
            rate_wait = None
            with self.gate():
                self.budget.reserve_llm(request, provider)
                remaining = max(0.1, self.budget.limit_s - (time.monotonic() - self.budget.started))
                try:
                    response = _request(url,
                                          headers={"Authorization": "Bearer " + key}, json=request,
                                          timeout=min(30, remaining))
                    code = response.status_code
                    if response.is_success:
                        try:
                            data = response.json()
                            choice = data["choices"][0]
                            original = choice["message"]
                            if not isinstance(original, dict):
                                raise TypeError
                        except (ValueError, KeyError, IndexError, TypeError):
                            # A 2xx body without a usable message is a provider fault: record it and
                            # stop this role with a partial report instead of failing the session.
                            error = provider + "_malformed_response"
                            self.save(role, digest, None, {}, error, provider, model)
                            raise ProviderUnavailable(error) from None
                        message = {k: v for k, v in original.items() if k in {"role", "content", "tool_calls"} and v is not None}
                        message = safe_content(message)
                        usage = {**(data.get("usage") or {}), "response_model": data.get("model", model),
                                 "upstream_provider": data.get("provider", provider)}
                        error = None
                        if provider == "gemini":
                            usage.update(request_max_tokens=request["max_tokens"], finish_reason=choice.get("finish_reason"))
                            if usage["finish_reason"] == "length":
                                error = "gemini_output_truncated"
                        self.save(role, digest, message, usage, error, provider, model)
                        if error:
                            raise ProviderUnavailable(error)
                        self.budget.check()
                        return message
                    error = "quota_exhausted" if code == 429 else "payment_required" if code == 402 else provider + "_authentication_failed" if code in (401, 403) else provider + "_http_" + str(code)
                    if code == 400:
                        try:
                            provider_code = response.json().get("error", {}).get("code", "")
                            if isinstance(provider_code, str) and re.fullmatch(r"[a-z_0-9]{1,80}", provider_code):
                                error += "_" + provider_code
                        except ValueError:
                            pass
                    # Groq's free tier allows ~8k tokens/minute, so one Full session hits 429 between
                    # roles. Wait for the window it reports (bounded) instead of ending the session; the
                    # rejected request is released from the call/byte budget. Other providers and 402 stop.
                    if code == 429 and provider == "groq" and waits < GROQ_429_WAITS:
                        rate_wait = _rate_limit_delay(response.headers, waits)
                        self.budget.release_llm(request)
                        waits += 1
                        self.budget.rate_limit_waits += 1
                    # Stop live calls on quota/payment errors; legacy replay may retain old retries.
                    retry = code >= 500
                    retry = retry or error == "groq_http_400_json_validate_failed"
                    try:
                        delay = max(2 ** attempt, float(response.headers.get("retry-after", 0)))
                    except ValueError:
                        delay = 2 ** attempt
                except (httpx.HTTPError, TimeoutError):
                    error, retry = provider + "_connection_or_timeout", True
                    delay = 2 ** attempt
                if rate_wait is None:
                    usage = {"request_max_tokens": request["max_tokens"]} if provider == "gemini" else {}
                    self.save(role, digest, None, usage, error, provider, model)
            if rate_wait is not None:
                if rate_wait > self.budget.limit_s - (time.monotonic() - self.budget.started):
                    self.save(role, digest, None, {}, "quota_exhausted", provider, model)
                    raise ProviderUnavailable("quota_exhausted")
                time.sleep(rate_wait)
                continue  # same attempt: a rate-limit wait is not a failed try
            if not retry or attempt == attempts - 1:
                raise ProviderUnavailable(error)
            if delay > self.budget.limit_s - (time.monotonic() - self.budget.started):
                raise ProviderUnavailable(error)
            time.sleep(delay)
            attempt += 1
        raise ProviderUnavailable(provider + "_unavailable")
