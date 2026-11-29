"""Public exception types shared by authentication, RBAC and services."""


class AuthError(Exception):
    """The caller is not authenticated, or the login credentials were rejected."""


class PermissionDenied(Exception):
    """The authenticated caller does not have the requested permission."""
