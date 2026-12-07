"""Explicit env-file loading; credentials are secret fields and never report data."""

import argparse
import json
import os
from pathlib import Path
import shlex
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class Settings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    database_url: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = Field(default=None, pattern=r"^gemini-[a-z0-9][a-z0-9.-]{0,80}$")
    require_auth: bool = True

    def presence(self) -> dict[str, bool]:
        return {"database_url_present": self.database_url is not None,
                "groq_api_key_present": self.groq_api_key is not None,
                "openrouter_api_key_present": self.openrouter_api_key is not None,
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
                if key not in {"DATABASE_URL", "GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL"}:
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
    for key in ("DATABASE_URL", "GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "GEMINI_MODEL"):
        if key in os.environ:
            values[key] = os.environ[key]
    database_url = values.get("DATABASE_URL", "").strip()
    if database_url:
        try:
            url = urlsplit(database_url)
            if (url.scheme not in {"postgresql", "postgresql+psycopg"}
                    or url.hostname not in {"localhost", "127.0.0.1", "::1"} or url.query or url.fragment):
                raise ValueError
        except ValueError:
            raise ValueError("DATABASE_URL must identify a local PostgreSQL database without query overrides") from None
    return Settings(database_url=SecretStr(database_url) if database_url else None,
                    groq_api_key=SecretStr(values["GROQ_API_KEY"]) if values.get("GROQ_API_KEY", "").strip() else None,
                    openrouter_api_key=SecretStr(values["OPENROUTER_API_KEY"]) if values.get("OPENROUTER_API_KEY", "").strip() else None,
                    gemini_api_key=SecretStr(values["GEMINI_API_KEY"]) if values.get("GEMINI_API_KEY", "").strip() else None,
                    gemini_model=values.get("GEMINI_MODEL", "").strip() or None)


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
