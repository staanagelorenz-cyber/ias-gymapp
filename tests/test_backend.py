"""Security and integration tests for the production service layer."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet

from app import auth, db, rbac, services
from app.auth import hash_password, validate_password
from app.errors import AuthError, PermissionDenied
from data.seed_demo import seed_demo
from tests.demo_passwords import DEMO_PASSWORDS


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-that-is-not-committed")
    monkeypatch.setenv("AUDIT_KEY", "test-audit-key-that-is-not-committed")
    monkeypatch.setenv("FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("GYMAPP_DB_PATH", str(tmp_path / "gymapp.db"))
    seed_demo(passwords=DEMO_PASSWORDS)
    return DEMO_PASSWORDS


def test_login_lockout_and_generic_failures(demo):
    admin = services.login("admin.ana", demo["admin.ana"])
    services.create_user(admin, "brute.test", "BruteForcePassword!2026", "Front Desk")
    for _ in range(5):
        with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
            services.login("brute.test", "wrong-password")
    with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
        services.login("brute.test", "BruteForcePassword!2026")
    with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
        services.login("does-not-exist", "wrong-password")


def test_lockout_expires_without_repeated_attempts_extending_it(demo, monkeypatch):
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(auth, "_now", lambda: now)
    for _ in range(5):
        with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
            services.login("desk.ben", "wrong-password")

    connection = db.connect()
    try:
        first = connection.execute(
            "SELECT failed, locked_until FROM users WHERE username = 'desk.ben'"
        ).fetchone()
        assert first["failed"] == 5 and first["locked_until"] is not None

        with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
            services.login("desk.ben", "wrong-password")
        during_lock = connection.execute(
            "SELECT failed, locked_until FROM users WHERE username = 'desk.ben'"
        ).fetchone()
        assert dict(during_lock) == dict(first)

        monkeypatch.setattr(auth, "_now", lambda: now + timedelta(minutes=15, seconds=1))
        with pytest.raises(AuthError, match="^Invalid username or password\\.$"):
            services.login("desk.ben", "wrong-password")
        after_lock = connection.execute(
            "SELECT failed, locked_until FROM users WHERE username = 'desk.ben'"
        ).fetchone()
        assert after_lock["failed"] == 1 and after_lock["locked_until"] is None
    finally:
        connection.close()


def test_password_policy_blocks_common_passwords_and_bcrypt_overflow():
    with pytest.raises(ValueError, match="too common"):
        validate_password("Password1234")
    with pytest.raises(ValueError, match="72 UTF-8 bytes"):
        validate_password("a" * 73)
    assert hash_password("a" * 72)


def test_demo_seed_requires_a_supplied_password(tmp_path, monkeypatch):
    monkeypatch.delenv("GYMAPP_DEMO_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="GYMAPP_DEMO_PASSWORD"):
        seed_demo(path=tmp_path / "unseeded.db")
    assert not (tmp_path / "unseeded.db").exists()


def test_jwt_and_deactivation_invalidate_session(demo):
    desk = services.login("desk.ben", demo["desk.ben"])
    assert services.whoami(desk)["username"] == "desk.ben"
    admin = services.login("admin.ana", demo["admin.ana"])
    services.set_user_active(admin, 2, False, demo["admin.ana"])
    with pytest.raises(AuthError):
        services.whoami(desk)
    with pytest.raises(AuthError):
        services.whoami("not-a-jwt")


def test_sensitive_member_fields_are_encrypted_and_masked(demo):
    direct = db.connect()
    try:
        row = direct.execute("SELECT contact_number, health_notes FROM members WHERE full_name = 'Dana Reyes'").fetchone()
        assert "09171234567" not in row["contact_number"]
        assert "Asthma noted" not in row["health_notes"]
    finally:
        direct.close()
    desk_rows = services.list_records(services.login("desk.ben", demo["desk.ben"]), "members")
    assert desk_rows[0]["contact_number"] == "0917***67"
    assert desk_rows[0]["health_notes"] == "•••••"
    coach_rows = services.list_records(services.login("coach.cris", demo["coach.cris"]), "members")
    assert coach_rows[0]["contact_number"] == "09171234567"
    assert coach_rows[0]["health_notes"] == "Asthma noted"


def test_member_scope_and_coach_plan_ownership(demo):
    member = services.login("member.dana", demo["member.dana"])
    assert {row["member_id"] for row in services.list_records(member, "plans")} == {1}
    assert {row["member_id"] for row in services.list_records(member, "payments")} == {1}
    coach = services.login("coach.cris", demo["coach.cris"])
    direct = db.connect()
    try:
        other_plan = direct.execute("SELECT id FROM plans WHERE owner_id = 4 LIMIT 1").fetchone()["id"]
    finally:
        direct.close()
    with pytest.raises(PermissionDenied):
        services.update_record(coach, "plans", other_plan, {"title": "IDOR attempt"})


def test_rbac_identity_require_and_plan_read_scope(demo):
    direct = db.connect()
    try:
        member_id = direct.execute(
            "SELECT id FROM users WHERE username = 'member.dana'"
        ).fetchone()["id"]
        own_plan_id, other_plan_id = [
            row["id"]
            for row in direct.execute(
                "SELECT id FROM plans ORDER BY id LIMIT 2"
            ).fetchall()
        ]

        assert rbac.roles_for_user(direct, member_id) == ["Member"]
        assert rbac.identity(direct, member_id) == {
            "id": member_id,
            "username": "member.dana",
            "roles": ["Member"],
        }
        rbac.require(direct, member_id, "plan:read")
        with pytest.raises(PermissionDenied, match="plan:update"):
            rbac.require(direct, member_id, "plan:update")

        assert rbac.can_read_plan(direct, member_id, own_plan_id)
        assert not rbac.can_read_plan(direct, member_id, other_plan_id)
        coach_id = direct.execute(
            "SELECT id FROM users WHERE username = 'coach.cris'"
        ).fetchone()["id"]
        assert rbac.can_read_plan(direct, coach_id, other_plan_id)
    finally:
        direct.close()


def test_refund_workflow_separation_of_duties(demo):
    desk = services.login("desk.ben", demo["desk.ben"])
    payment_id = services.create_record(
        desk, "payments", {"member_id": 1, "amount": "250", "kind": "refund"}
    )
    rows = services.list_records(desk, "payments")
    assert next(row for row in rows if row["id"] == payment_id)["status"] == "pending"
    admin = services.login("admin.ana", demo["admin.ana"])
    services.approve_refund(admin, payment_id)
    rows = services.list_records(admin, "payments")
    assert next(row for row in rows if row["id"] == payment_id)["status"] == "approved"
    with pytest.raises(ValueError, match="last Administrator"):
        services.set_user_active(admin, 1, False, demo["admin.ana"])
    with pytest.raises(ValueError, match="own roles"):
        services.set_user_role(admin, 1, "Auditor", True, demo["admin.ana"])


def test_front_desk_can_update_and_delete_own_pending_refund(demo):
    desk = services.login("desk.ben", demo["desk.ben"])
    payment_id = services.create_record(
        desk, "payments", {"member_id": 1, "amount": "250", "kind": "refund"}
    )
    services.update_record(desk, "payments", payment_id, {"amount": "275"})
    payment = next(
        row for row in services.list_records(desk, "payments") if row["id"] == payment_id
    )
    assert payment["amount"] == "275.00"
    assert payment["editable"] is True
    services.delete_record(desk, "payments", payment_id)
    assert all(row["id"] != payment_id for row in services.list_records(desk, "payments"))


def test_payment_changes_reject_settled_and_other_users_refunds(demo):
    desk = services.login("desk.ben", demo["desk.ben"])
    admin = services.login("admin.ana", demo["admin.ana"])
    refund_id = services.create_record(
        desk, "payments", {"member_id": 1, "amount": "250", "kind": "refund"}
    )
    other = services.create_user(admin, "desk.other", "OtherDeskPassword!2026", "Front Desk")
    other_token = services.login("desk.other", "OtherDeskPassword!2026")
    with pytest.raises(PermissionDenied):
        services.update_record(other_token, "payments", refund_id, {"amount": "1"})
    with pytest.raises(PermissionDenied):
        services.delete_record(other_token, "payments", refund_id)
    with pytest.raises(ValueError, match="cannot become payments"):
        services.update_record(desk, "payments", refund_id, {"kind": "payment"})
    services.approve_refund(admin, refund_id)
    with pytest.raises(PermissionDenied):
        services.update_record(desk, "payments", refund_id, {"amount": "1"})
    with pytest.raises(PermissionDenied):
        services.delete_record(desk, "payments", refund_id)
    assert other > 0


def test_audit_tampering_and_missing_entry_detection(demo):
    auditor = services.login("audit.eli", demo["audit.eli"])
    assert services.verify_audit(auditor) == (True, None)
    direct = db.connect()
    try:
        direct.execute("UPDATE audit_log SET details = 'tampered' WHERE id = 1")
        direct.commit()
    finally:
        direct.close()
    assert services.verify_audit(auditor) == (False, 1)
    direct = db.connect()
    try:
        direct.execute("DELETE FROM audit_log WHERE id = 1")
        direct.commit()
    finally:
        direct.close()
    assert services.verify_audit(auditor) == (False, 1)


def test_sqlite_rows_foreign_keys_and_online_backup(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIT_KEY", "test-audit-key-that-is-not-committed")
    source = tmp_path / "source.db"
    backup = tmp_path / "backup.db"
    monkeypatch.setenv("GYMAPP_DB_PATH", str(source))
    connection = db.initialize(path=source)
    connection.execute("INSERT INTO users (username, password_hash) VALUES ('row.test', 'hash')")
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert connection.execute("SELECT username FROM users WHERE id = 1").fetchone()["username"] == "row.test"
    connection.close()
    db.backup_database(source, backup)
    restored = db.connect(backup)
    assert restored.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
    restored.close()
