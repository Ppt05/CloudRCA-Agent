"""Local demo passwords and opaque, database-backed sessions."""

from hashlib import pbkdf2_hmac, sha256
import hmac
import secrets

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    email: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(min_length=12, max_length=256)


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()
    return salt + ":" + digest


def verify_password(password: str, encoded: str) -> bool:
    salt, _ = encoded.split(":", 1)
    return hmac.compare_digest(password_hash(password, salt), encoded)


# Precomputed once: unknown emails cost one PBKDF2, like known ones.
DUMMY_HASH = password_hash(secrets.token_urlsafe(24))


def token_hash(token: str) -> str:
    return sha256(token.encode()).hexdigest()
