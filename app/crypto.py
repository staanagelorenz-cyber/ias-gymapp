"""Application cryptographic primitives.

Fernet protects confidential member fields. HMAC-SHA256 protects audit-chain
integrity. Their keys are intentionally separate environment variables.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from collections.abc import Mapping

from cryptography.fernet import Fernet, InvalidToken


class SecretConfigurationError(RuntimeError):
    """A required application secret is absent or malformed."""


def _secret(name: str) -> bytes:
    value = os.getenv(name)
    if not value:
        raise SecretConfigurationError(f"{name} is not configured")
    return value.encode("utf-8")


def fernet_key() -> bytes:
    key = _secret("FERNET_KEY")
    try:
        Fernet(key)
    except (ValueError, TypeError) as exc:
        raise SecretConfigurationError("FERNET_KEY is invalid") from exc
    return key


def encrypt(value: str | None) -> str | None:
    """Encrypt an optional UTF-8 value, returning a token suitable for SQLite TEXT."""

    if value is None:
        return None
    return Fernet(fernet_key()).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(value: str | None) -> str | None:
    """Decrypt an optional value; invalid ciphertext is reported safely."""

    if value is None:
        return None
    try:
        return Fernet(fernet_key()).decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError, ValueError, TypeError) as exc:
        raise ValueError("Encrypted value could not be decrypted.") from exc


def audit_key() -> bytes:
    return _secret("AUDIT_KEY")


def canonical_json(value: Mapping[str, object]) -> str:
    """Serialize audit fields deterministically for signing and verification."""

    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def hmac_sha256(payload: str | bytes) -> str:
    data = payload.encode("utf-8") if isinstance(payload, str) else payload
    return hmac.new(audit_key(), data, hashlib.sha256).hexdigest()


def verify_hmac(payload: str | bytes, expected: str) -> bool:
    """Verify an HMAC using constant-time comparison."""

    return hmac.compare_digest(hmac_sha256(payload), expected)


generate_fernet_key = Fernet.generate_key
