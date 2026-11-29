"""Role and record-scope authorization tests."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app import db, rbac
from app.errors import PermissionDenied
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


def _user_id(connection, username: str) -> int:
    return connection.execute(
        "SELECT id FROM users WHERE username = ?", (username,)
    ).fetchone()["id"]


def _plan_id(connection, title: str) -> int:
    return connection.execute(
        "SELECT id FROM plans WHERE title = ?", (title,)
    ).fetchone()["id"]


def _pending_refund(connection, recorded_by: int) -> int:
    member_id = connection.execute(
        "SELECT id FROM members WHERE full_name = 'Alex Santos'"
    ).fetchone()["id"]
    cursor = connection.execute(
        "INSERT INTO payments (member_id, amount, kind, recorded_by, status) "
        "VALUES (?, 100, 'refund', ?, 'pending')",
        (member_id, recorded_by),
    )
    return int(cursor.lastrowid)


MATRIX = [
    ("admin.ana", "user:manage", True),
    ("admin.ana", "plan:read", False),
    ("desk.ben", "payment:read", True),
    ("desk.ben", "plan:read", False),
    ("coach.cris", "plan:update", True),
    ("coach.cris", "plan:update_any", False),
    ("member.dana", "plan:read", True),
    ("member.dana", "no:such:permission", False),
    ("audit.eli", "plan:read", True),
    (None, "plan:read", False),
]


@pytest.mark.parametrize("username, permission, expected", MATRIX)
def test_permission_matrix(connection, username, permission, expected):
    user_id = _user_id(connection, username) if username else 999
    assert rbac.has_permission(connection, user_id, permission) is expected


def test_deactivated_user_loses_all_permissions(connection):
    member_id = _user_id(connection, "member.dana")
    connection.execute("UPDATE users SET active = 0 WHERE id = ?", (member_id,))
    assert rbac.has_permission(connection, member_id, "plan:read") is False


def test_coach_can_read_a_plan(connection):
    coach_id = _user_id(connection, "coach.cris")
    another_coachs_plan = _plan_id(connection, "Mobility foundation")
    assert rbac.can_read_plan(connection, coach_id, another_coachs_plan) is True


def test_auditor_can_read_a_plan(connection):
    auditor_id = _user_id(connection, "audit.eli")
    plan_id = _plan_id(connection, "Beginner strength")
    assert rbac.can_read_plan(connection, auditor_id, plan_id) is True


def test_member_can_read_their_own_plan(connection):
    member_id = _user_id(connection, "member.dana")
    plan_id = _plan_id(connection, "Beginner strength")
    assert rbac.can_read_plan(connection, member_id, plan_id) is True


def test_member_cannot_read_someone_elses_plan(connection):
    member_id = _user_id(connection, "member.dana")
    plan_id = _plan_id(connection, "Mobility foundation")
    assert rbac.can_read_plan(connection, member_id, plan_id) is False


def test_front_desk_cannot_read_a_plan(connection):
    desk_id = _user_id(connection, "desk.ben")
    plan_id = _plan_id(connection, "Beginner strength")
    assert rbac.can_read_plan(connection, desk_id, plan_id) is False


def test_missing_plan_cannot_be_read(connection):
    auditor_id = _user_id(connection, "audit.eli")
    assert rbac.can_read_plan(connection, auditor_id, 999999) is False


def test_coach_can_edit_their_own_plan(connection):
    coach_id = _user_id(connection, "coach.cris")
    plan_id = _plan_id(connection, "Beginner strength")
    assert rbac.can_edit_plan(connection, coach_id, plan_id) is True


def test_coach_cannot_edit_another_coachs_plan(connection):
    coach_id = _user_id(connection, "coach.cris")
    plan_id = _plan_id(connection, "Mobility foundation")
    assert rbac.can_edit_plan(connection, coach_id, plan_id) is False


@pytest.mark.parametrize("username", ["member.dana", "admin.ana"])
def test_member_and_admin_cannot_edit_a_plan(connection, username):
    user_id = _user_id(connection, username)
    plan_id = _plan_id(connection, "Beginner strength")
    assert rbac.can_edit_plan(connection, user_id, plan_id) is False


def test_admin_can_approve_desks_pending_refund(connection):
    admin_id = _user_id(connection, "admin.ana")
    desk_id = _user_id(connection, "desk.ben")
    refund_id = connection.execute(
        "SELECT id FROM payments "
        "WHERE kind = 'refund' AND status = 'pending' AND recorded_by = ?",
        (desk_id,),
    ).fetchone()["id"]
    assert rbac.can_approve_refund(connection, admin_id, refund_id) is True


def test_user_cannot_approve_a_refund_they_recorded(connection):
    admin_id = _user_id(connection, "admin.ana")
    refund_id = _pending_refund(connection, admin_id)
    assert rbac.can_approve_refund(connection, admin_id, refund_id) is False


def test_front_desk_cannot_approve_a_refund(connection):
    desk_id = _user_id(connection, "desk.ben")
    refund_id = _pending_refund(connection, _user_id(connection, "admin.ana"))
    assert rbac.can_approve_refund(connection, desk_id, refund_id) is False


def test_normal_payment_cannot_be_approved_as_a_refund(connection):
    admin_id = _user_id(connection, "admin.ana")
    payment_id = connection.execute(
        "SELECT id FROM payments WHERE kind = 'payment' LIMIT 1"
    ).fetchone()["id"]
    assert rbac.can_approve_refund(connection, admin_id, payment_id) is False


def test_approved_refund_cannot_be_approved_again(connection):
    admin_id = _user_id(connection, "admin.ana")
    desk_id = _user_id(connection, "desk.ben")
    member_id = connection.execute(
        "SELECT id FROM members WHERE full_name = 'Alex Santos'"
    ).fetchone()["id"]
    cursor = connection.execute(
        "INSERT INTO payments (member_id, amount, kind, recorded_by, status) "
        "VALUES (?, 100, 'refund', ?, 'approved')",
        (member_id, desk_id),
    )
    assert rbac.can_approve_refund(connection, admin_id, int(cursor.lastrowid)) is False


def test_require_raises_for_missing_permission(connection):
    member_id = _user_id(connection, "member.dana")
    with pytest.raises(PermissionDenied):
        rbac.require(connection, member_id, "plan:update")
