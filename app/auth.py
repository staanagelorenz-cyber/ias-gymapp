"""Password hashing, account lockout, and short-lived JWT sessions."""

from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.errors import AuthError


GENERIC_LOGIN_ERROR = "Invalid username or password."
MIN_PASSWORD_LENGTH = 12
MAX_BCRYPT_PASSWORD_BYTES = 72
LOCKOUT_AFTER = 5

# This is intentionally small and explicit for the prototype. Comparison is
# case-insensitive, while the actual password remains case-sensitive.
COMMON_PASSWORDS = frozenset(
    {
        "password1234",
        "password12345",
        "123456789012",
        "qwerty123456",
        "qwertyuiop12",
        "letmein1234",
        "welcome1234",
        "admin123456",
        "iloveyou1234",
    }
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def validate_password(password: str) -> None:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be {MIN_PASSWORD_LENGTH} characters or more.")
    if len(password.encode("utf-8")) > MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError(
            f"Password must be {MAX_BCRYPT_PASSWORD_BYTES} UTF-8 bytes or fewer for bcrypt."
        )
    if password.casefold() in COMMON_PASSWORDS:
        raise ValueError("Password is too common. Choose a less predictable password.")


def hash_password(password: str) -> str:
    validate_password(password)
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    if not isinstance(password, str) or not isinstance(password_hash, str):
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def _jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured")
    return secret


def _token_ttl() -> timedelta:
    try:
        minutes = int(os.getenv("JWT_TTL_MINUTES", "15"))
    except ValueError:
        minutes = 15
    return timedelta(minutes=max(1, min(minutes, 60)))


_revoked_tokens: set[str] = set()


def login(connection, username: str, password: str) -> str:
    """Authenticate an account while returning one generic failure for every cause."""

    username = username if isinstance(username, str) else ""
    row = connection.execute(
        "SELECT id, username, password_hash, active, failed, locked_until "
        "FROM users WHERE username = ? COLLATE NOCASE",
        (username,),
    ).fetchone()
    now = _now()
    locked_until = _parse_timestamp(row["locked_until"]) if row else None
    locked = bool(locked_until and locked_until > now)
    valid = bool(row and row["active"] and not locked)
    valid = valid and verify_password(password, row["password_hash"]) if row else False
    if not valid:
        if row and row["active"] and not locked:
            failures = (0 if locked_until else int(row["failed"] or 0)) + 1
            lock = now + timedelta(minutes=15) if failures >= LOCKOUT_AFTER else None
            connection.execute(
                "UPDATE users SET failed = ?, locked_until = ? WHERE id = ?",
                (failures, _timestamp(lock) if lock else None, row["id"]),
            )
        connection.commit()
        raise AuthError(GENERIC_LOGIN_ERROR)

    connection.execute(
        "UPDATE users SET failed = 0, locked_until = NULL WHERE id = ?", (row["id"],)
    )
    connection.commit()
    issued = _now()
    payload = {
        "sub": str(row["id"]),
        "iat": issued,
        "exp": issued + _token_ttl(),
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")


def authenticate(connection, token: str):
    """Decode a token and re-check the current database account state."""

    if not token or token in _revoked_tokens:
        raise AuthError("Please sign in again.")
    try:
        payload = jwt.decode(token, _jwt_secret(), algorithms=["HS256"])
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise AuthError("Please sign in again.") from exc
    row = connection.execute(
        "SELECT id, username, active, failed, locked_until FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if not row or not row["active"]:
        raise AuthError("Please sign in again.")
    return row


def logout(token: str | None) -> None:
    if token:
        _revoked_tokens.add(token)
