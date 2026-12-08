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
# Second OpenRouter account: a larger reasoning model without JSON mode (response_format unsupported).
OPENROUTER_MODEL_2 = "nvidia/nemotron-3-ultra-550b-a55b:free"
# Quota fallback: the same open-weight model as Groq, served free by OpenRouter (checked 08/12/2026).
OPENROUTER_OSS_MODEL = "openai/gpt-oss-120b:free"
QUOTA_FALLBACK_CHAIN = ("openrouter_oss", "gemini")
OPENROUTER_2_TIMEOUT_S = 90.0
OPENROUTER_2_REASONING_TOKENS = 4000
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


def _extract_json(text):
    """The JSON object in a free-text reply (code fence or surrounding prose allowed); None if absent."""
    if not isinstance(text, str):
        return None
    candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = candidate.find("{"), candidate.rfind("}")
    for chunk in (candidate, candidate[start:end + 1] if 0 <= start < end else ""):
        try:
            value = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(value, dict):
            return json.dumps(value, ensure_ascii=False)
    return None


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


# Session caps. 30 tools / 90 kB fit the coordinator re-plan (two verification rounds, ~16 tools and
# ~60 kB measured on dev) plus synthesis; 12 LLM calls unchanged (ruling 08/12, docs/PROGRESS.md).
LLM_CALL_CAP, INPUT_BYTES_CAP, TOOL_CALL_CAP = 12, 90_000, 30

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


def _daily_limit(headers):
    try:
        return float(headers.get("retry-after", "")) > GROQ_429_MAX_WAIT_S
    except ValueError:
        return False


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
    openrouter_2_calls: int = 0
    fallbacks: list = field(default_factory=list)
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
        if self.llm_calls >= LLM_CALL_CAP or self.input_bytes + size > INPUT_BYTES_CAP:
            raise BudgetExceeded("llm_or_input_budget_exhausted")
        if provider in {"openrouter", "openrouter_2"}:
            counter = "openrouter_calls" if provider == "openrouter" else "openrouter_2_calls"
            if getattr(self, counter) >= 2:
                raise BudgetExceeded(provider + "_session_budget_exhausted")
            setattr(self, counter, getattr(self, counter) + 1)
        self.llm_calls += 1
        self.input_bytes += size

    def reserve_tool(self):
        self.check()
        if self.tool_calls >= TOOL_CALL_CAP:
            raise BudgetExceeded("tool_budget_exhausted")
        self.tool_calls += 1


# D-03 as amended 08/12/2026: demo_mixed retries a failed Gemini/OpenRouter role once on Groq.
# Security rejections and session-wide budget limits never fall back; single_groq never does.
_NO_FALLBACK = {"credential_in_input_rejected", "label_in_outbound_identity_rejected",
                "llm_or_input_budget_exhausted", "time_budget_exhausted", "tool_budget_exhausted",
                "replay_request_mismatch", "replay_cassette_exhausted", "cassette_provider_unsupported"}


class ModelCalls:
    def __init__(self, settings, budget, gate, save, replay=None):
        self.settings, self.budget, self.gate = settings, budget, gate
        self.replay = None if replay is None else list(replay)
        self._fallback_from = None

        def recorded(role, digest, message, usage, error, provider, model):
            if self._fallback_from:
                usage = {**(usage or {}), "fallback_from": self._fallback_from}
            save(role, digest, message, usage, error, provider, model)
        self.save = recorded

    def _quota_fallback_on(self):
        value = getattr(self.settings, "quota_fallback", None)
        return value if value is not None else getattr(self.settings, "llm_profile", "demo_mixed") != "single_groq"

    def _quota_targets(self):
        keys = {"openrouter_oss": getattr(self.settings, "openrouter_api_key", None),
                "gemini": getattr(self.settings, "gemini_api_key", None) and getattr(self.settings, "gemini_model", None)}
        return [name for name in QUOTA_FALLBACK_CHAIN if self.replay or keys[name]]

    def _after_groq_quota(self, role, messages, limit, error):
        """Groq's quota is spent: retry this role on the next provider in QUOTA_FALLBACK_CHAIN that answers.
        Later groq-routed roles of the session skip Groq. Every call keeps its own provider and model."""
        self.groq_exhausted = True
        for target in self._quota_targets():
            self.budget.fallbacks.append({"role": role, "from": "groq", "to": target, "reason": str(error)})
            self._fallback_from = "groq"
            try:
                return self._ask(role, messages, limit=limit, provider=target)
            except (ProviderUnavailable, BudgetExceeded) as failure:
                if str(failure) in _NO_FALLBACK:
                    raise
            finally:
                self._fallback_from = None
        raise error

    def ask(self, role, messages, *, limit=1000):
        single = getattr(self.settings, "llm_profile", "demo_mixed") == "single_groq"
        if getattr(self, "groq_exhausted", False) and self._route(role) == "groq" and self._quota_fallback_on():
            return self._after_groq_quota(role, messages, limit, ProviderUnavailable("quota_exhausted"))
        try:
            return self._ask(role, messages, limit=limit)
        except (ProviderUnavailable, BudgetExceeded) as error:
            provider = getattr(error, "provider", None)
            reason = str(error)
            if provider == "groq" and reason == "quota_exhausted" and self._quota_fallback_on():
                return self._after_groq_quota(role, messages, limit, error)
            if (single or provider in (None, "groq") or reason in _NO_FALLBACK
                    or getattr(self.settings, "groq_api_key", None) is None and not self.replay):
                raise
            self.budget.fallbacks.append({"role": role, "from": provider, "reason": reason})
            self._fallback_from = provider
            try:
                return self._ask(role, messages, limit=limit, provider="groq")
            finally:
                self._fallback_from = None

    def _ask(self, role, messages, *, limit=1000, provider=None):
        try:
            return self._call(role, messages, limit=limit, provider=provider)
        except (ProviderUnavailable, BudgetExceeded) as error:
            if not hasattr(error, "provider"):
                error.provider = self._last_provider
            raise

    def _route(self, role):
        if getattr(self.settings, "llm_profile", "demo_mixed") == "single_groq":
            return "groq"  # D-02: one model for every role and every compared method.
        # demo_mixed: Gemini proposes, Groq checks traces, OpenRouter account 1 checks logs/context,
        # OpenRouter account 2 (largest free reasoning model) synthesizes, repairs and runs B2.
        return {"coordinator": "gemini", "trace": "groq", "logs_context": "openrouter"}.get(
            role, "openrouter_2" if role in {"synthesizer", "synthesizer_repair", "b2"} else "groq")

    def _call(self, role, messages, *, limit=1000, provider=None):
        messages = safe_content(messages)
        self._last_provider = None
        if provider is None:
            provider = self._route(role)
        if self.replay:
            provider = self.replay[0].get("provider", "groq")
        if provider not in {"groq", "openrouter", "openrouter_2", "openrouter_oss", "gemini"}:
            raise ProviderUnavailable("cassette_provider_unsupported")
        self._last_provider = provider
        model = {"gemini": self.settings.gemini_model,
                 "openrouter": getattr(self.settings, "openrouter_model", None) or OPENROUTER_MODEL,
                 "openrouter_2": getattr(self.settings, "openrouter_model_2", None) or OPENROUTER_MODEL_2,
                 "openrouter_oss": OPENROUTER_OSS_MODEL}.get(provider, MODEL)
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
        elif provider == "openrouter_oss":
            # Same gpt-oss-120b weights as Groq, low reasoning effort as on Groq; free endpoints only.
            request.update(max_tokens=limit + 1000, reasoning={"effort": "low"},
                           provider={"max_price": {"prompt": 0, "completion": 0}, "require_parameters": True})
            secret = self.settings.openrouter_api_key
            url = "https://openrouter.ai/api/v1/chat/completions"
        elif provider == "openrouter_2":
            # No JSON mode on this model: the reply's JSON object is extracted below; reasoning tokens
            # share max_tokens, so the cap adds headroom for them.
            del request["response_format"]
            request.update(max_tokens=limit + OPENROUTER_2_REASONING_TOKENS, reasoning={"enabled": True, "effort": "low"},
                           provider={"max_price": {"prompt": 0, "completion": 0}, "allow_fallbacks": False,
                                     "require_parameters": True})
            secret = getattr(self.settings, "openrouter_api_key_2", None)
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
        used = {"openrouter": self.budget.openrouter_calls, "openrouter_2": self.budget.openrouter_2_calls}.get(provider)
        attempts = 3 if used is None else min(3, 2 - used)
        if attempts <= 0:
            raise BudgetExceeded(provider + "_session_budget_exhausted")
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
                    if (not retry or attempt == attempts - 1 or not self.replay
                            or self.replay[0].get("provider", "groq") != provider):
                        raise ProviderUnavailable(saved["error_code"])
        if secret is None:
            raise ProviderUnavailable(provider + "_key_not_configured")
        key = secret.get_secret_value()
        wire = json.dumps(request)
        if any(value is not None and value.get_secret_value() in wire
               for value in (self.settings.groq_api_key, self.settings.openrouter_api_key,
                             getattr(self.settings, "openrouter_api_key_2", None), self.settings.gemini_api_key)):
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
                                          timeout=min(OPENROUTER_2_TIMEOUT_S if provider == "openrouter_2" else 30, remaining))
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
                        if provider == "openrouter_2":
                            extracted = _extract_json(message.get("content"))
                            if extracted is None:
                                error = "openrouter_2_json_unparseable"
                                self.save(role, digest, None, {**(data.get("usage") or {})}, error, provider, model)
                                raise ProviderUnavailable(error)
                            message["content"] = extracted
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
                    # A reset beyond the longest wait is the daily token limit: stop at once (the quota
                    # fallback, when on, takes over) instead of four hopeless one-minute waits.
                    if code == 429 and provider == "groq" and waits < GROQ_429_WAITS and not _daily_limit(response.headers):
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
