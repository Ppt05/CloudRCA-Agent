"""Explicit env-file loading; credentials are secret fields and never report data."""

import argparse
import json
import os
import re
from pathlib import Path
import shlex
from urllib.parse import urlsplit

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr


LOCAL_DATABASE_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_HOST = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*"


class Settings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    database_url: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    # Second free OpenRouter account (synthesis lane in demo_mixed); models overridable, IDs only.
    openrouter_api_key_2: SecretStr | None = None
    openrouter_model: str | None = Field(default=None, pattern=r"^[a-z0-9-]+/[a-z0-9._-]+(:free)?$")
    openrouter_model_2: str | None = Field(default=None, pattern=r"^[a-z0-9-]+/[a-z0-9._-]+(:free)?$")
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = Field(default=None, pattern=r"^gemini-[a-z0-9][a-z0-9.-]{0,80}$")
    require_auth: bool = True
    # D-02 (docs/PLAN.md): demo_mixed = Gemini/Groq/OpenRouter by role (local demo);
    # single_groq = every role on Groq openai/gpt-oss-120b, required for experiments.
    llm_profile: Literal["demo_mixed", "single_groq"] = "demo_mixed"
    # When Groq's quota is exhausted: retry the role on OpenRouter's free gpt-oss-120b (same model), then Gemini.
    # None = on for demo_mixed, off for single_groq (experiments keep one provider unless CLOUDRCA_QUOTA_FALLBACK=1).
    quota_fallback: bool | None = None
    # Live GKE capture config (store URLs/queries) and experiment results file; paths only, no secrets.
    capture_config_path: str | None = None
    results_path: str = "datasets/results/results.json"
    snapshots_path: str = "datasets/snapshots"  # frozen experiment cases the UI can re-run

    def presence(self) -> dict[str, bool]:
        return {"database_url_present": self.database_url is not None,
                "groq_api_key_present": self.groq_api_key is not None,
                "openrouter_api_key_present": self.openrouter_api_key is not None,
                "openrouter_api_key_2_present": self.openrouter_api_key_2 is not None,
                "gemini_api_key_present": self.gemini_api_key is not None,
                "gemini_model_present": self.gemini_model is not None}


def load_settings(env_file: str | Path | None = None) -> Settings:
    path = env_file if env_file is not None else os.environ.get("CLOUDRCA_ENV_FILE")
    values = {}
    if path is not None:
        try:
            for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[7:].lstrip()
                key, separator, value = line.partition("=")
                key = key.strip()
                if key not in {"DATABASE_URL", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_API_KEY_2", "OPENROUTER_MODEL", "OPENROUTER_MODEL_2", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL",
                               "CLOUDRCA_LLM_PROFILE", "CLOUDRCA_DATABASE_HOSTS", "CLOUDRCA_CAPTURE_CONFIG",
                               "CLOUDRCA_RESULTS_PATH", "CLOUDRCA_QUOTA_FALLBACK", "CLOUDRCA_SNAPSHOTS_PATH"}:
                    continue
                if not separator or key in values:
                    raise ValueError
                tokens = shlex.split(value, comments=True, posix=True)
                if len(tokens) > 1:
                    raise ValueError
                values[key] = tokens[0] if tokens else ""
        except (OSError, UnicodeError, ValueError):
            raise ValueError("Could not load the explicit configuration file") from None
    if "GEMINI_API_KEY" not in values and "GOOGLE_API_KEY" in values:
        values["GEMINI_API_KEY"] = values["GOOGLE_API_KEY"]
    if "GOOGLE_API_KEY" in os.environ and "GEMINI_API_KEY" not in os.environ:
        values["GEMINI_API_KEY"] = os.environ["GOOGLE_API_KEY"]
    for key in ("DATABASE_URL", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_API_KEY_2", "OPENROUTER_MODEL", "OPENROUTER_MODEL_2", "GEMINI_API_KEY", "GEMINI_MODEL",
                "CLOUDRCA_LLM_PROFILE", "CLOUDRCA_DATABASE_HOSTS", "CLOUDRCA_CAPTURE_CONFIG", "CLOUDRCA_RESULTS_PATH",
                "CLOUDRCA_QUOTA_FALLBACK", "CLOUDRCA_SNAPSHOTS_PATH"):
        if key in os.environ:
            values[key] = os.environ[key]
    # Loopback is always allowed. A deployment names extra hosts explicitly, e.g. the in-cluster
    # Service "cloudrca-postgres.cloudrca-app.svc.cluster.local"; arbitrary hosts stay rejected.
    extra_hosts = {host.strip().lower() for host in values.get("CLOUDRCA_DATABASE_HOSTS", "").split(",") if host.strip()}
    if any(re.fullmatch(_HOST, host) is None for host in extra_hosts):
        raise ValueError("CLOUDRCA_DATABASE_HOSTS must be a comma-separated list of DNS host names")
    database_url = values.get("DATABASE_URL", "").strip()
    if database_url:
        try:
            url = urlsplit(database_url)
            if (url.scheme not in {"postgresql", "postgresql+psycopg"}
                    or (url.hostname or "").lower() not in LOCAL_DATABASE_HOSTS | extra_hosts
                    or url.query or url.fragment):
                raise ValueError
        except ValueError:
            raise ValueError("DATABASE_URL must identify loopback or a CLOUDRCA_DATABASE_HOSTS PostgreSQL host without query overrides") from None
    profile = values.get("CLOUDRCA_LLM_PROFILE", "").strip() or "demo_mixed"
    if profile not in {"demo_mixed", "single_groq"}:
        raise ValueError("CLOUDRCA_LLM_PROFILE must be demo_mixed or single_groq")
    fallback = values.get("CLOUDRCA_QUOTA_FALLBACK", "").strip()
    if fallback not in {"", "0", "1"}:
        raise ValueError("CLOUDRCA_QUOTA_FALLBACK must be 0 or 1")
    return Settings(database_url=SecretStr(database_url) if database_url else None,
                    groq_api_key=SecretStr(values["GROQ_API_KEY"]) if values.get("GROQ_API_KEY", "").strip() else None,
                    openrouter_api_key=SecretStr(values["OPENROUTER_API_KEY"]) if values.get("OPENROUTER_API_KEY", "").strip() else None,
                    openrouter_api_key_2=SecretStr(values["OPENROUTER_API_KEY_2"]) if values.get("OPENROUTER_API_KEY_2", "").strip() else None,
                    openrouter_model=values.get("OPENROUTER_MODEL", "").strip() or None,
                    openrouter_model_2=values.get("OPENROUTER_MODEL_2", "").strip() or None,
                    gemini_api_key=SecretStr(values["GEMINI_API_KEY"]) if values.get("GEMINI_API_KEY", "").strip() else None,
                    gemini_model=values.get("GEMINI_MODEL", "").strip() or None,
                    llm_profile=profile,
                    quota_fallback=None if not fallback else fallback == "1",
                    capture_config_path=values.get("CLOUDRCA_CAPTURE_CONFIG", "").strip() or None,
                    results_path=values.get("CLOUDRCA_RESULTS_PATH", "").strip() or "datasets/results/results.json",
                    snapshots_path=values.get("CLOUDRCA_SNAPSHOTS_PATH", "").strip() or "datasets/snapshots")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(load_settings(args.env_file).presence()))
    except ValueError:
        parser.error("Configuration unavailable or invalid; no credentials were printed")


if __name__ == "__main__":
    main()
