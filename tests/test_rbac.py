"""Role and record-scope authorization tests."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app import db, rbac
from app.errors import PermissionDenied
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
    # Administrator
    ("admin.ana", "user:manage", True),
    ("admin.ana", "role:assign", True),
    ("admin.ana", "member:create", False),
    ("admin.ana", "member:read", True),
    ("admin.ana", "member:update", False),
    ("admin.ana", "member:delete", False),
    ("admin.ana", "member:read_sensitive", False),
    ("admin.ana", "payment:create", False),
    ("admin.ana", "payment:read", True),
    ("admin.ana", "payment:approve_refund", True),
    ("admin.ana", "payment:update", False),
    ("admin.ana", "payment:delete", False),
    ("admin.ana", "plan:create", False),
    ("admin.ana", "plan:read", False),
    ("admin.ana", "plan:update", False),
    ("admin.ana", "plan:update_any", False),
    ("admin.ana", "plan:delete", False),
    ("admin.ana", "audit:read", False),
    # Front Desk
    ("desk.ben", "user:manage", False),
    ("desk.ben", "role:assign", False),
    ("desk.ben", "member:create", True),
    ("desk.ben", "member:read", True),
    ("desk.ben", "member:update", True),
    ("desk.ben", "member:delete", False),
    ("desk.ben", "member:read_sensitive", False),
    ("desk.ben", "payment:create", True),
    ("desk.ben", "payment:read", True),
    ("desk.ben", "payment:approve_refund", False),
    ("desk.ben", "payment:update", True),
    ("desk.ben", "payment:delete", True),
    ("desk.ben", "plan:create", False),
    ("desk.ben", "plan:read", False),
    ("desk.ben", "plan:update", False),
    ("desk.ben", "plan:update_any", False),
    ("desk.ben", "plan:delete", False),
    ("desk.ben", "audit:read", False),
    # Coach
    ("coach.cris", "user:manage", False),
    ("coach.cris", "role:assign", False),
    ("coach.cris", "member:create", False),
    ("coach.cris", "member:read", True),
    ("coach.cris", "member:update", False),
    ("coach.cris", "member:delete", False),
    ("coach.cris", "member:read_sensitive", True),
    ("coach.cris", "payment:create", False),
    ("coach.cris", "payment:read", False),
    ("coach.cris", "payment:approve_refund", False),
    ("coach.cris", "payment:update", False),
    ("coach.cris", "payment:delete", False),
    ("coach.cris", "plan:create", True),
    ("coach.cris", "plan:read", True),
    ("coach.cris", "plan:update", True),
    ("coach.cris", "plan:update_any", False),
    ("coach.cris", "plan:delete", True),
    ("coach.cris", "audit:read", False),
    # Member
    ("member.dana", "user:manage", False),
    ("member.dana", "role:assign", False),
    ("member.dana", "member:create", False),
    ("member.dana", "member:read", False),
    ("member.dana", "member:update", False),
    ("member.dana", "member:delete", False),
    ("member.dana", "member:read_sensitive", False),
    ("member.dana", "payment:create", False),
    ("member.dana", "payment:read", True),
    ("member.dana", "payment:approve_refund", False),
    ("member.dana", "payment:update", False),
    ("member.dana", "payment:delete", False),
    ("member.dana", "plan:create", False),
    ("member.dana", "plan:read", True),
    ("member.dana", "plan:update", False),
    ("member.dana", "plan:update_any", False),
    ("member.dana", "plan:delete", False),
    ("member.dana", "audit:read", False),
    # Auditor
    ("audit.eli", "user:manage", False),
    ("audit.eli", "role:assign", False),
    ("audit.eli", "member:create", False),
    ("audit.eli", "member:read", True),
    ("audit.eli", "member:update", False),
    ("audit.eli", "member:delete", False),
    ("audit.eli", "member:read_sensitive", False),
    ("audit.eli", "payment:create", False),
    ("audit.eli", "payment:read", True),
    ("audit.eli", "payment:approve_refund", False),
    ("audit.eli", "payment:update", False),
    ("audit.eli", "payment:delete", False),
    ("audit.eli", "plan:create", False),
    ("audit.eli", "plan:read", True),
    ("audit.eli", "plan:update", False),
    ("audit.eli", "plan:update_any", False),
    ("audit.eli", "plan:delete", False),
    ("audit.eli", "audit:read", True),
]


@pytest.mark.parametrize("username, permission, expected", MATRIX)
def test_permission_matrix(connection, username, permission, expected):
    user_id = _user_id(connection, username)
    assert rbac.has_permission(connection, user_id, permission) is expected


def test_unknown_user_has_no_permissions(connection):
    assert rbac.has_permission(connection, 999, "plan:read") is False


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
