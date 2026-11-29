"""Regression tests for the penetration-test findings."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app import audit, db, services
from app.errors import AuthError
from data.seed_demo import seed_demo


@pytest.fixture
def connection(tmp_path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-that-is-not-committed")
    monkeypatch.setenv("AUDIT_KEY", "test-audit-key-that-is-not-committed")
    monkeypatch.setenv("FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("GYMAPP_DB_PATH", str(tmp_path / "gymapp.db"))
    seed_demo()
    connection = db.connect()
    try:
        yield connection
    finally:
        connection.close()


def test_audit_checkpoint_detects_tail_and_full_log_deletion(connection):
    audit.log_event(connection, 1, "TEST", "first", "OK")
    audit.log_event(connection, 1, "TEST", "second", "OK")
    assert audit.verify_chain(connection) == (True, None)

    last_id = connection.execute("SELECT MAX(id) FROM audit_log").fetchone()[0]
    connection.execute("DELETE FROM audit_log WHERE id = ?", (last_id,))
    assert audit.verify_chain(connection) == (False, last_id)

    connection.execute("DELETE FROM audit_log")
    assert audit.verify_chain(connection) == (False, 1)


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
