"""Schema-backed role-based access control helpers."""

from __future__ import annotations

from app.errors import PermissionDenied


def roles_for_user(connection, user_id: int) -> list[str]:
    rows = connection.execute(
        "SELECT r.name FROM roles r "
        "JOIN user_roles ur ON ur.role_id = r.id "
        "WHERE ur.user_id = ? ORDER BY r.name",
        (user_id,),
    ).fetchall()
    return [row["name"] for row in rows]


def has_permission(connection, user_id: int, permission: str) -> bool:
    """Check whether an active user has a role granting the permission."""
    row = connection.execute(
        """SELECT 1
           FROM users u
           JOIN user_roles ur ON ur.user_id = u.id
           JOIN role_permissions rp ON rp.role_id = ur.role_id
           JOIN permissions p ON p.id = rp.permission_id
           WHERE u.id = ?
           AND u.active = 1
           AND p.name = ?
           LIMIT 1""",
        (user_id, permission),
    ).fetchone()
    return row is not None


def require(connection, user_id: int, permission: str) -> None:
    """Raise PermissionDenied unless the user has the requested permission."""
    if not has_permission(connection, user_id, permission):
        raise PermissionDenied(permission)


def identity(connection, user_id: int) -> dict:
    """Return a user's public identity and assigned roles."""
    row = connection.execute(
        "SELECT id, username FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        raise PermissionDenied("user")
    return {
        "id": row["id"],
        "username": row["username"],
        "roles": roles_for_user(connection, user_id),
    }


def can_read_plan(connection, user_id: int, plan_id: int) -> bool:
    """Check plan-read permission, keeping Member access limited to their plans."""
    if not has_permission(connection, user_id, "plan:read"):
        return False

    row = connection.execute(
        """SELECT m.user_id
           FROM plans p
           JOIN members m ON m.id = p.member_id
           WHERE p.id = ?""",
        (plan_id,),
    ).fetchone()
    if row is None:
        return False

    return "Member" not in roles_for_user(connection, user_id) or row["user_id"] == user_id


def can_edit_plan(connection, user_id: int, plan_id: int) -> bool:
    """Check whether a user can edit a specific plan."""
    if not has_permission(connection, user_id, "plan:update"):
        return False

    row = connection.execute(
        """SELECT owner_id
           FROM plans
           WHERE id = ?""",
        (plan_id,),
    ).fetchone()
    if row is None:
        return False

    return (
        has_permission(connection, user_id, "plan:update_any")
        or row["owner_id"] == user_id
    )


def can_approve_refund(connection, user_id: int, payment_id: int) -> bool:
    """Check refund approval permission and separation of duties."""
    if not has_permission(connection, user_id, "payment:approve_refund"):
        return False

    row = connection.execute(
        """SELECT recorded_by, kind, status
           FROM payments
           WHERE id = ?""",
        (payment_id,),
    ).fetchone()
    if row is None or row["kind"] != "refund" or row["status"] != "pending":
        return False

    return row["recorded_by"] != user_id
