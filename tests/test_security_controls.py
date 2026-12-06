"""Regression tests for the penetration-test findings."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from cryptography.fernet import Fernet

from app import audit, db, services
from app.errors import AuthError, PermissionDenied
from data.seed_demo import seed_demo
from tests.demo_passwords import DEMO_PASSWORDS


@pytest.fixture
def connection(tmp_path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-that-is-not-committed")
    monkeypatch.setenv("AUDIT_KEY", "test-audit-key-that-is-not-committed")
    monkeypatch.setenv("FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("GYMAPP_DB_PATH", str(tmp_path / "gymapp.db"))
    seed_demo(passwords=DEMO_PASSWORDS)
    connection = db.connect()
    try:
        yield connection
    finally:
        connection.close()


def test_sql_injection_inputs_are_rejected_or_stored_literally(connection):
    with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
        services.login("' OR '1'='1", "'; DROP TABLE users;--")

    token = services.login("desk.ben", "FrontDeskPassword!2026")
    user_count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    with pytest.raises(ValueError, match="Unknown record type"):
        services.list_records(token, "members' OR 1=1--")

    injection_text = "'; DROP TABLE users;--"
    services.create_record(
        token,
        "members",
        {"full_name": injection_text, "membership_type": "Monthly"},
    )
    assert connection.execute(
        "SELECT full_name FROM members WHERE full_name = ?", (injection_text,)
    ).fetchone()["full_name"] == injection_text
    assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == user_count


def test_unauthenticated_service_calls_are_rejected(connection):
    with pytest.raises(AuthError):
        services.list_records(None, "members")
    with pytest.raises(AuthError):
        services.list_audit(None)


def test_tampered_none_and_expired_tokens_are_rejected(connection):
    valid_token = services.login("admin.ana", "AdminPassword!2026")
    header, payload, signature = valid_token.split(".")
    changed_signature = ("A" if signature[0] != "A" else "B") + signature[1:]
    tampered_token = f"{header}.{payload}.{changed_signature}"

    now = datetime.now(timezone.utc)
    expired_token = jwt.encode(
        {
            "sub": "1",
            "iat": int((now - timedelta(minutes=2)).timestamp()),
            "exp": int((now - timedelta(minutes=1)).timestamp()),
        },
        "test-jwt-secret-that-is-not-committed",
        algorithm="HS256",
    )
    none_token = jwt.encode({"sub": "1"}, key="", algorithm="none")

    for token in (tampered_token, none_token, expired_token):
        with pytest.raises(AuthError):
            services.whoami(token)


def test_front_desk_cannot_call_administrator_service(connection):
    token = services.login("desk.ben", "FrontDeskPassword!2026")
    with pytest.raises(PermissionDenied):
        services.list_users(token)
    assert connection.execute(
        "SELECT 1 FROM audit_log "
        "WHERE action = 'DENY' AND target = 'user:manage' AND outcome = 'FAIL'"
    ).fetchone()


def test_removing_a_role_denies_existing_token(connection):
    desk_token = services.login("desk.ben", "FrontDeskPassword!2026")
    admin_token = services.login("admin.ana", "AdminPassword!2026")
    desk_id = connection.execute(
        "SELECT id FROM users WHERE username = 'desk.ben'"
    ).fetchone()["id"]

    services.set_user_role(
        admin_token, desk_id, "Front Desk", False, "AdminPassword!2026"
    )

    with pytest.raises(PermissionDenied):
        services.list_records(desk_token, "payments")


def test_member_secrets_are_not_plaintext_in_database_or_audit_log(connection):
    contact = "09876543210"
    health_notes = "PT08-unique-health-secret"
    password = "FrontDeskPassword!2026"
    token = services.login("desk.ben", password)
    services.create_record(
        token,
        "members",
        {
            "full_name": "PT08 Evidence Member",
            "contact_number": contact,
            "health_notes": health_notes,
            "membership_type": "Monthly",
        },
    )

    database_file = connection.execute("PRAGMA database_list").fetchone()["file"]
    database_bytes = Path(database_file).read_bytes()
    for value in (
        contact,
        health_notes,
        password,
        token,
        "test-jwt-secret-that-is-not-committed",
        "test-audit-key-that-is-not-committed",
    ):
        assert value.encode() not in database_bytes

    audit_bytes = repr(audit.list_events(connection)).encode()
    for value in (contact, health_notes, password, token):
        assert value.encode() not in audit_bytes


def test_audit_checkpoint_detects_tail_and_full_log_deletion(connection):
    audit.log_event(connection, 1, "TEST", "first", "OK")
    audit.log_event(connection, 1, "TEST", "second", "OK")
    assert audit.verify_chain(connection) == (True, None)

    last_id = connection.execute("SELECT MAX(id) FROM audit_log").fetchone()[0]
    connection.execute("DELETE FROM audit_log WHERE id = ?", (last_id,))
    assert audit.verify_chain(connection) == (False, last_id)

    connection.execute("DELETE FROM audit_log")
    assert audit.verify_chain(connection) == (False, 1)


def test_audit_checkpoint_deletion_fails_closed(connection):
    audit.log_event(connection, 1, "TEST", "first", "OK")
    connection.execute("DELETE FROM audit_checkpoint")
    assert audit.verify_chain(connection)[0] is False
    with pytest.raises(RuntimeError, match="Audit chain integrity"):
        audit.log_event(connection, 1, "TEST", "second", "OK")


def test_failed_audit_write_rolls_back_business_change(connection):
    token = services.login("desk.ben", "FrontDeskPassword!2026")
    original = connection.execute(
        "SELECT membership_type FROM members WHERE id = 1"
    ).fetchone()[0]
    connection.execute("DELETE FROM audit_checkpoint")
    with pytest.raises(RuntimeError, match="Audit chain integrity"):
        services.update_record(token, "members", 1, {"membership_type": "Annual"})
    assert connection.execute(
        "SELECT membership_type FROM members WHERE id = 1"
    ).fetchone()[0] == original


def test_cross_account_failures_do_not_block_valid_logins(connection):
    password = "AdminPassword!2026"
    services.login("admin.ana", password)

    for attempt in range(20):
        with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
            services.login(f"spray.{attempt}", "same-wrong-password")

    services.login("admin.ana", password)

    logged_attempts = connection.execute(
        "SELECT COUNT(*) FROM audit_log "
        "WHERE action = 'LOGIN' AND outcome = 'FAIL' AND target LIKE 'spray.%'"
    ).fetchone()[0]
    assert logged_attempts == 20


def test_record_services_reject_wrong_input_types(connection):
    token = services.login("desk.ben", "FrontDeskPassword!2026")

    with pytest.raises(ValueError, match="Record fields must be an object"):
        services.create_record(token, "members", ["not", "a", "mapping"])
    with pytest.raises(ValueError, match="full_name must be text"):
        services.create_record(
            token,
            "members",
            {"full_name": 123, "membership_type": "Monthly"},
        )
    with pytest.raises(ValueError, match="payment type must be text"):
        services.create_record(
            token,
            "payments",
            {"member_id": 1, "amount": "10", "kind": []},
        )
    with pytest.raises(ValueError, match="Record fields must be an object"):
        services.update_record(token, "members", 1, "not a mapping")
    with pytest.raises(ValueError, match="Payment member and amount"):
        services.create_record(
            token, "payments", {"member_id": 1, "amount": "NaN", "kind": "payment"}
        )
    with pytest.raises(ValueError, match="Payment member and amount"):
        services.create_record(
            token, "payments", {"member_id": 1, "amount": "1e1000000", "kind": "payment"}
        )


def test_long_text_is_rejected_and_script_markup_is_stored_without_crashing(connection):
    token = services.login("desk.ben", "FrontDeskPassword!2026")
    long_name = "N" * 100_000
    script_text = "<script>alert('x')</script>"

    with pytest.raises(ValueError, match="full_name must be at most 120 characters"):
        services.create_record(
            token,
            "members",
            {"full_name": long_name, "membership_type": "Monthly"},
        )
    services.create_record(
        token,
        "members",
        {"full_name": script_text, "membership_type": "Monthly"},
    )

    assert connection.execute(
        "SELECT full_name FROM members WHERE full_name = ?", (long_name,)
    ).fetchone() is None
    assert connection.execute(
        "SELECT full_name FROM members WHERE full_name = ?", (script_text,)
    ).fetchone()["full_name"] == script_text

    for username, password in (("N" * 100_000, "bad"), ("desk.ben", "P" * 100_000)):
        with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
            services.login(username, password)
