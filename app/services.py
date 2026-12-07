"""The production service layer used by ``python -m app.main``.

All public operations authenticate the token, authorize against the schema's
RBAC tables, validate inputs, and write a safe audit event.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal, InvalidOperation

from app import audit, db, rbac
from app.auth import (
    GENERIC_LOGIN_ERROR,
    AuthError,
    authenticate,
    hash_password,
    login as authenticate_login,
    logout as revoke_token,
    validate_password,
    verify_password,
)
from app.crypto import decrypt, encrypt
from app.errors import PermissionDenied


_PERMISSIONS = {"members": "member", "payments": "payment", "plans": "plan"}
_SENSITIVE_MEMBER_FIELDS = {"contact_number", "health_notes"}
_MAX_TEXT_LENGTHS = {
    "full_name": 120,
    "contact_number": 32,
    "health_notes": 2000,
    "membership_type": 40,
    "title": 120,
    "details": 4000,
}


def _connection():
    connection = db.connect()
    db.initialize(connection)
    return connection


def _log(connection, actor_id, action, target, outcome, details=None) -> None:
    audit.log_event(connection, actor_id, action, target, outcome, details)


def _actor(connection, token):
    return authenticate(connection, token)


def _authorized(connection, token, permission: str):
    actor = _actor(connection, token)
    try:
        rbac.require(connection, actor["id"], permission)
    except PermissionDenied:
        _log(connection, actor["id"], "DENY", permission, "FAIL")
        raise
    return actor


def _identity(connection, actor):
    return {
        "id": actor["id"],
        "username": actor["username"],
        "roles": rbac.roles_for_user(connection, actor["id"]),
    }


def _roles(connection, user_id: int) -> list[str]:
    return rbac.roles_for_user(connection, user_id)


def _has_role(connection, user_id: int, role: str) -> bool:
    return role in _roles(connection, user_id)


def _admin_count(connection) -> int:
    return int(
        connection.execute(
            "SELECT COUNT(*) FROM users u JOIN user_roles ur ON ur.user_id = u.id "
            "JOIN roles r ON r.id = ur.role_id "
            "WHERE u.active = 1 AND r.name = 'Administrator'"
        ).fetchone()[0]
    )


def _confirm_current_password(connection, actor, password: str) -> None:
    row = connection.execute("SELECT password_hash FROM users WHERE id = ?", (actor["id"],)).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        raise ValueError("Current password is incorrect.")


def _record_id(kind: str, record_id: int) -> str:
    return f"{kind}:{record_id}"


def _mask_contact(value: str | None) -> str | None:
    if value is None:
        return None
    if len(value) <= 4:
        return "*" * len(value)
    return f"{value[:4]}***{value[-2:]}"


def _member_output(row, sensitive: bool) -> dict:
    result = dict(row)
    for field in _SENSITIVE_MEMBER_FIELDS:
        raw = result.get(field)
        if sensitive:
            result[field] = decrypt(raw) if raw else raw
        elif field == "contact_number":
            result[field] = _mask_contact(decrypt(raw) if raw else raw)
        else:
            result[field] = "•••••" if raw else raw
    result.pop("user_id", None)
    result.pop("active", None)
    result.pop("created_at", None)
    result.pop("updated_at", None)
    return result


def _member_scope(connection, actor_id: int, roles: list[str]) -> tuple[str, tuple]:
    if "Member" in roles:
        return " AND m.user_id = ?", (actor_id,)
    return "", ()


def _validate_kind(kind: str) -> str:
    if not isinstance(kind, str) or kind not in _PERMISSIONS:
        raise ValueError("Unknown record type.")
    return _PERMISSIONS[kind]


def _validate_fields(fields: dict) -> dict:
    if not isinstance(fields, dict):
        raise ValueError("Record fields must be an object.")
    return fields


def _text_value(value, field: str, *, optional: bool = False, strip: bool = True):
    if value is None:
        if optional:
            return None
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")
    value = value.strip() if strip else value
    max_length = _MAX_TEXT_LENGTHS.get(field, 4000)
    if len(value) > max_length:
        raise ValueError(f"{field} must be at most {max_length} characters.")
    return value


def _record_id_value(record_id) -> int:
    if isinstance(record_id, bool):
        raise ValueError("Record ID must be an integer.")
    try:
        return int(record_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("Record ID must be an integer.") from exc


def _amount_value(value) -> float:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Amount must be a positive number.") from exc
    if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999.99"):
        raise ValueError("Amount must be a positive number below one billion.")
    return float(amount)


def login(username: str, password: str) -> str:
    """Log in and return a JWT, using one generic error for all failures."""

    username = (username or "").strip() if isinstance(username, str) else ""
    connection = _connection()
    try:
        if len(username) > 80 or not isinstance(password, str) or len(password) > 4096:
            _log(connection, None, "LOGIN", username[:80], "FAIL")
            raise AuthError(GENERIC_LOGIN_ERROR)
        try:
            token = authenticate_login(connection, username, password)
        except AuthError:
            _log(connection, None, "LOGIN", username[:80], "FAIL")
            raise AuthError(GENERIC_LOGIN_ERROR)
        actor = _actor(connection, token)
        _log(connection, actor["id"], "LOGIN", username[:80], "OK")
        return token
    finally:
        connection.close()


def logout(token: str) -> None:
    connection = _connection()
    try:
        try:
            actor = _actor(connection, token)
        except AuthError:
            revoke_token(token)
            return
        revoke_token(token)
        _log(connection, actor["id"], "LOGOUT", "session", "OK")
    finally:
        connection.close()


def whoami(token: str) -> dict:
    connection = _connection()
    try:
        return _identity(connection, _actor(connection, token))
    finally:
        connection.close()


def can(token: str, permission: str) -> bool:
    connection = _connection()
    try:
        actor = _actor(connection, token)
        return rbac.has_permission(connection, actor["id"], permission)
    finally:
        connection.close()


def list_users(token: str) -> list[dict]:
    connection = _connection()
    try:
        _authorized(connection, token, "user:manage")
        rows = connection.execute(
            "SELECT id, username, active FROM users ORDER BY username"
        ).fetchall()
        return [
            {"id": row["id"], "username": row["username"], "active": bool(row["active"]), "roles": _roles(connection, row["id"])}
            for row in rows
        ]
    finally:
        connection.close()


def list_roles(token: str) -> list[str]:
    connection = _connection()
    try:
        _authorized(connection, token, "user:manage")
        rows = connection.execute("SELECT name FROM roles ORDER BY id").fetchall()
        return [row["name"] for row in rows]
    finally:
        connection.close()


def create_user(token: str, username: str, password: str, role: str):
    connection = _connection()
    try:
        actor = _authorized(connection, token, "user:manage")
        if not isinstance(role, str):
            raise ValueError("Choose a valid role.")
        username = (username or "").strip()
        if not username or len(username) > 80:
            raise ValueError("Username is required and must be at most 80 characters.")
        validate_password(password)
        role_row = connection.execute("SELECT id FROM roles WHERE name = ?", (role,)).fetchone()
        if not role_row:
            raise ValueError("Choose a valid role.")
        try:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, hash_password(password)),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("That username is already in use.") from exc
        user_id = int(cursor.lastrowid)
        connection.execute(
            "INSERT INTO user_roles (user_id, role_id) VALUES (?, ?)", (user_id, role_row["id"])
        )
        _log(connection, actor["id"], "CREATE_USER", f"user:{user_id}", "OK")
        return user_id
    finally:
        connection.close()


def set_user_active(token: str, user_id: int, active: bool, confirm_password: str):
    connection = _connection()
    try:
        actor = _authorized(connection, token, "user:manage")
        _confirm_current_password(connection, actor, confirm_password)
        target = connection.execute("SELECT id, active FROM users WHERE id = ?", (user_id,)).fetchone()
        if not target:
            raise ValueError("User not found.")
        if not active and target["active"] and _has_role(connection, user_id, "Administrator") and _admin_count(connection) <= 1:
            raise ValueError("The last Administrator cannot be deactivated.")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("UPDATE users SET active = ? WHERE id = ?", (int(bool(active)), user_id))
        _log(connection, actor["id"], "ACTIVATE" if active else "DEACTIVATE", f"user:{user_id}", "OK")
    finally:
        connection.close()


def set_user_role(token: str, user_id: int, role: str, grant: bool, confirm_password: str):
    connection = _connection()
    try:
        actor = _authorized(connection, token, "role:assign")
        _confirm_current_password(connection, actor, confirm_password)
        if int(user_id) == int(actor["id"]):
            raise ValueError("You can't change your own roles.")
        role_row = connection.execute("SELECT id FROM roles WHERE name = ?", (role,)).fetchone()
        target = connection.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        if not role_row or not target:
            raise ValueError("User or role not found.")
        has = connection.execute(
            "SELECT 1 FROM user_roles WHERE user_id = ? AND role_id = ?", (user_id, role_row["id"])
        ).fetchone()
        connection.execute("BEGIN IMMEDIATE")
        if grant and not has:
            connection.execute("INSERT INTO user_roles (user_id, role_id) VALUES (?, ?)", (user_id, role_row["id"]))
        elif not grant and has:
            if role == "Administrator" and _admin_count(connection) <= 1:
                raise ValueError("The last Administrator role cannot be removed.")
            connection.execute("DELETE FROM user_roles WHERE user_id = ? AND role_id = ?", (user_id, role_row["id"]))
        _log(connection, actor["id"], "GRANT" if grant else "REVOKE", f"user:{user_id}:{role}", "OK")
    finally:
        connection.close()


def reset_password(token: str, user_id: int, new_password: str, confirm_password: str):
    connection = _connection()
    try:
        actor = _authorized(connection, token, "user:manage")
        _confirm_current_password(connection, actor, confirm_password)
        if not connection.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            raise ValueError("User not found.")
        validate_password(new_password)
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "UPDATE users SET password_hash = ?, failed = 0, locked_until = NULL WHERE id = ?",
            (hash_password(new_password), user_id),
        )
        _log(connection, actor["id"], "RESET_PASSWORD", f"user:{user_id}", "OK")
    finally:
        connection.close()


def list_records(token: str, kind: str) -> list[dict]:
    base = _validate_kind(kind)
    connection = _connection()
    try:
        actor = _authorized(connection, token, f"{base}:read")
        roles = _roles(connection, actor["id"])
        if kind == "members":
            sensitive = rbac.has_permission(connection, actor["id"], "member:read_sensitive")
            clause, params = _member_scope(connection, actor["id"], roles)
            rows = connection.execute(
                "SELECT id, user_id, full_name, contact_number, health_notes, membership_type, active, created_at, updated_at "
                f"FROM members m WHERE 1=1{clause} ORDER BY id",
                params,
            ).fetchall()
            result = [_member_output(row, sensitive) for row in rows]
            if sensitive:
                _log(connection, actor["id"], "READ_SENSITIVE", "members", "OK")
            return result
        if kind == "payments":
            clause, params = _member_scope(connection, actor["id"], roles)
            rows = connection.execute(
                "SELECT p.id, p.member_id, p.amount, p.kind, p.status, p.recorded_by "
                f"FROM payments p JOIN members m ON m.id = p.member_id WHERE 1=1{clause} ORDER BY p.id",
                params,
            ).fetchall()
            return [
                {
                    "id": row["id"], "member_id": row["member_id"],
                    "amount": f"{Decimal(str(row['amount'])):.2f}",
                    "kind": row["kind"], "status": row["status"],
                    "editable": row["recorded_by"] == actor["id"]
                    and row["kind"] == "refund" and row["status"] == "pending",
                }
                for row in rows
            ]
        clause, params = _member_scope(connection, actor["id"], roles)
        rows = connection.execute(
            "SELECT p.id, p.member_id, p.title, p.details "
            f"FROM plans p JOIN members m ON m.id = p.member_id WHERE 1=1{clause} ORDER BY p.id",
            params,
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def _member_exists(connection, member_id: int) -> bool:
    return connection.execute("SELECT 1 FROM members WHERE id = ?", (member_id,)).fetchone() is not None


def create_record(token: str, kind: str, fields: dict):
    base = _validate_kind(kind)
    connection = _connection()
    try:
        actor = _authorized(connection, token, f"{base}:create")
        fields = _validate_fields(fields)
        connection.execute("BEGIN IMMEDIATE")
        if kind == "members":
            full_name = _text_value(fields.get("full_name"), "full_name")
            membership_type = _text_value(fields.get("membership_type"), "membership_type")
            contact_number = _text_value(
                fields.get("contact_number"), "contact_number", optional=True, strip=False
            )
            health_notes = _text_value(
                fields.get("health_notes"), "health_notes", optional=True, strip=False
            )
            if not full_name or not membership_type:
                raise ValueError("Name and membership type are required.")
            cursor = connection.execute(
                "INSERT INTO members (full_name, contact_number, health_notes, membership_type) VALUES (?, ?, ?, ?)",
                (full_name, encrypt(contact_number or None), encrypt(health_notes or None), membership_type),
            )
        elif kind == "payments":
            try:
                member_id = int(fields.get("member_id"))
                amount = _amount_value(fields.get("amount"))
            except (TypeError, ValueError, InvalidOperation) as exc:
                raise ValueError("Payment member and amount are required.") from exc
            payment_kind = fields.get("kind")
            if not isinstance(payment_kind, str):
                raise ValueError("payment type must be text.")
            payment_kind = _text_value(payment_kind, "kind")
            if not _member_exists(connection, member_id) or payment_kind not in {"payment", "refund"}:
                raise ValueError("Enter a valid member, positive amount, and payment type.")
            status = "pending" if payment_kind == "refund" else "recorded"
            cursor = connection.execute(
                "INSERT INTO payments (member_id, amount, kind, recorded_by, status) VALUES (?, ?, ?, ?, ?)",
                (member_id, amount, payment_kind, actor["id"], status),
            )
        else:
            try:
                member_id = int(fields.get("member_id"))
            except (TypeError, ValueError) as exc:
                raise ValueError("A valid member is required.") from exc
            title = _text_value(fields.get("title"), "title")
            details = _text_value(fields.get("details"), "details")
            if not _member_exists(connection, member_id) or not title:
                raise ValueError("Plan member and title are required.")
            cursor = connection.execute(
                "INSERT INTO plans (member_id, owner_id, title, details) VALUES (?, ?, ?, ?)",
                (member_id, actor["id"], title, details),
            )
        record_id = int(cursor.lastrowid)
        _log(connection, actor["id"], "CREATE", _record_id(kind, record_id), "OK")
        return record_id
    finally:
        connection.close()


def _plan_for_update(connection, actor, record_id):
    if not connection.execute("SELECT 1 FROM plans WHERE id = ?", (record_id,)).fetchone():
        raise ValueError("Plan not found.")
    if not rbac.can_edit_plan(connection, actor["id"], record_id):
        _log(connection, actor["id"], "DENY", _record_id("plans", record_id), "FAIL")
        raise PermissionDenied("plan ownership")


def update_record(token: str, kind: str, record_id: int, fields: dict):
    base = _validate_kind(kind)
    record_id = _record_id_value(record_id)
    connection = _connection()
    try:
        actor = _authorized(connection, token, f"{base}:update")
        fields = _validate_fields(fields)
        if kind == "members":
            allowed = {"full_name", "contact_number", "health_notes", "membership_type"}
            values = {key: fields[key] for key in allowed if key in fields}
            if not values:
                raise ValueError("No member changes were supplied.")
            for key, value in values.items():
                if key in _SENSITIVE_MEMBER_FIELDS:
                    values[key] = _text_value(value, key, optional=True, strip=False)
                else:
                    values[key] = _text_value(value, key)
            for key in _SENSITIVE_MEMBER_FIELDS & values.keys():
                values[key] = encrypt(values[key] or None)
            if not connection.execute("SELECT 1 FROM members WHERE id = ?", (record_id,)).fetchone():
                raise ValueError("Member not found.")
            assignments = ", ".join(f"{key} = ?" for key in values)
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                f"UPDATE members SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (*values.values(), record_id),
            )
        elif kind == "payments":
            row = connection.execute(
                "SELECT amount, kind, status, recorded_by FROM payments WHERE id = ?", (record_id,)
            ).fetchone()
            if not row:
                raise ValueError("Payment not found.")
            if row["recorded_by"] != actor["id"] or row["kind"] != "refund" or row["status"] != "pending":
                _log(connection, actor["id"], "DENY", _record_id(kind, record_id), "FAIL")
                raise PermissionDenied("Only your pending refunds can be changed.")
            values = {}
            if "amount" in fields:
                values["amount"] = _amount_value(fields["amount"])
            if "kind" in fields:
                kind_value = _text_value(fields["kind"], "kind")
                if kind_value not in {"payment", "refund"}:
                    raise ValueError("Payment type must be payment or refund.")
                values["kind"] = kind_value
            if not values:
                raise ValueError("No payment changes were supplied.")
            new_kind = values.get("kind", row["kind"])
            if new_kind != "refund":
                raise ValueError("Pending refunds cannot become payments.")
            assignments = ", ".join(f"{key} = ?" for key in values)
            params = [*values.values()]
            if new_kind != row["kind"]:
                assignments += ", status = ?"
                params.append("pending" if new_kind == "refund" else "recorded")
            params.append(record_id)
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                f"UPDATE payments SET {assignments} WHERE id = ?", params
            )
        else:
            _plan_for_update(connection, actor, record_id)
            values = {
                key: _text_value(fields[key], key)
                for key in ("title", "details")
                if key in fields
            }
            if not values or ("title" in values and not values["title"]):
                raise ValueError("Plan title is required.")
            assignments = ", ".join(f"{key} = ?" for key in values)
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                f"UPDATE plans SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (*values.values(), record_id),
            )
        _log(connection, actor["id"], "UPDATE", _record_id(kind, record_id), "OK")
    finally:
        connection.close()


def delete_record(token: str, kind: str, record_id: int):
    base = _validate_kind(kind)
    record_id = _record_id_value(record_id)
    connection = _connection()
    try:
        actor = _authorized(connection, token, f"{base}:delete")
        if kind == "plans":
            _plan_for_update(connection, actor, record_id)
        elif kind == "members":
            if not connection.execute("SELECT 1 FROM members WHERE id = ?", (record_id,)).fetchone():
                raise ValueError("Member not found.")
            if connection.execute("SELECT 1 FROM payments WHERE member_id = ?", (record_id,)).fetchone():
                raise ValueError("A member with payment history cannot be deleted.")
        else:
            payment = connection.execute(
                "SELECT recorded_by, kind, status FROM payments WHERE id = ?", (record_id,)
            ).fetchone()
            if not payment:
                raise ValueError("Payment not found.")
            if (
                payment["recorded_by"] != actor["id"]
                or payment["kind"] != "refund"
                or payment["status"] != "pending"
            ):
                _log(connection, actor["id"], "DENY", _record_id(kind, record_id), "FAIL")
                raise PermissionDenied("Only your pending refunds can be deleted.")
        connection.execute("BEGIN IMMEDIATE")
        cursor = connection.execute(f"DELETE FROM {kind} WHERE id = ?", (record_id,))
        if cursor.rowcount == 0:
            raise ValueError("Record not found.")
        _log(connection, actor["id"], "DELETE", _record_id(kind, record_id), "OK")
    finally:
        connection.close()


def approve_refund(token: str, payment_id: int):
    payment_id = _record_id_value(payment_id)
    connection = _connection()
    try:
        actor = _authorized(connection, token, "payment:approve_refund")
        if not rbac.can_approve_refund(connection, actor["id"], payment_id):
            raise ValueError("Only a pending refund recorded by another user can be approved.")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("UPDATE payments SET status = 'approved' WHERE id = ?", (payment_id,))
        _log(connection, actor["id"], "APPROVE_REFUND", _record_id("payments", payment_id), "OK")
    finally:
        connection.close()


def list_audit(token: str) -> list[dict]:
    connection = _connection()
    try:
        _authorized(connection, token, "audit:read")
        return audit.list_events(connection)
    finally:
        connection.close()


def verify_audit(token: str) -> tuple[bool, int | None]:
    connection = _connection()
    try:
        _authorized(connection, token, "audit:read")
        return audit.verify_chain(connection)
    finally:
        connection.close()


# The UI accesses exception classes through its service object/module.
AuthError = AuthError
PermissionDenied = PermissionDenied
