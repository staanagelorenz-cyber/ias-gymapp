"""Minimal schema-backed RBAC adapter used by the service layer.

The role and permission data remain owned by ``data/schema.sql``. This module
only queries those tables and exposes the documented ``require`` contract.
"""

from __future__ import annotations

from app.errors import PermissionDenied


def roles_for_user(connection, user_id: int) -> list[str]:
    rows = connection.execute(
        "SELECT r.name FROM roles r JOIN user_roles ur ON ur.role_id = r.id "
        "WHERE ur.user_id = ? ORDER BY r.name",
        (user_id,),
    ).fetchall()
    return [row["name"] for row in rows]


def has_permission(connection, user_id: int, permission: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM user_roles ur "
        "JOIN role_permissions rp ON rp.role_id = ur.role_id "
        "JOIN permissions p ON p.id = rp.permission_id "
        "WHERE ur.user_id = ? AND p.name = ? LIMIT 1",
        (user_id, permission),
    ).fetchone()
    return row is not None


def require(connection, user_id: int, permission: str) -> None:
    if not has_permission(connection, user_id, permission):
        raise PermissionDenied(permission)


def identity(connection, user_id: int) -> dict:
    row = connection.execute("SELECT id, username, active FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise PermissionDenied("user")
    return {"id": row["id"], "username": row["username"], "roles": roles_for_user(connection, user_id)}
