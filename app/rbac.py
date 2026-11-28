
import functools


class PermissionDenied(Exception):
    """Raised when a user lacks the required permission."""


def has_permission(db, user_id, permission):
    """Check whether an active user has a role granting the permission."""
    row = db.execute(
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


def require(permission):
    """Decorator that checks whether a user has the required permission."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(db, actor_id, *args, **kwargs):
            if not has_permission(db, actor_id, permission):
                # TODO: log the denial once app.audit exists
                raise PermissionDenied(permission)

            return func(db, actor_id, *args, **kwargs)

        return wrapper
    return decorator


def can_read_plan(db, user_id, plan_id):
    """Check whether a user can view a specific plan."""
    if not has_permission(db, user_id, "plan:read"):
        return False

    row = db.execute(
        """SELECT m.user_id
           FROM plans p
           JOIN members m ON m.id = p.member_id
           WHERE p.id = ?""",
        (plan_id,),
    ).fetchone()

    if row is None:
        return False

    return has_permission(db, user_id, "plan:read_any") or row["user_id"] == user_id


def can_edit_plan(db, user_id, plan_id):
    """Check whether a user can edit a specific plan."""
    if not has_permission(db, user_id, "plan:update"):
        return False

    row = db.execute(
        """SELECT owner_id
           FROM plans
           WHERE id = ?""",
        (plan_id,),
    ).fetchone()

    if row is None:
        return False

    return (
        has_permission(db, user_id, "plan:update_any")
        or row["owner_id"] == user_id
    )


def can_approve_refund(db, user_id, payment_id):
    """Check refund approval permission and separation of duties."""
    if not has_permission(db, user_id, "payment:approve_refund"):
        return False

    row = db.execute(
        """SELECT recorded_by, kind, status
           FROM payments
           WHERE id = ?""",
        (payment_id,),
    ).fetchone()

    if row is None:
        return False

    if row["kind"] != "refund" or row["status"] != "pending":
        return False

    return row["recorded_by"] != user_id
