# Development log

## Built

- Created `feature/ias-backend-implementation` from the synchronized `main` branch.
- Added SQLite connection/schema initialization, named-row access, online backup/restore, and
  environment-driven database selection.
- Added bcrypt password handling, five-attempt lockout, short-lived JWT sessions, current-account
  revalidation, Fernet member-field encryption, HMAC audit chaining, schema-backed RBAC, and the
  complete service contract used by the Flet screens.
- Added repeatable fictional demo data, dependency declarations, `.env.example`, backend docs, and
  focused backend security tests.

## Problem

- The repository contained the UI contract and schema, but no production backend modules or
  dependency manifest.

## Fix

- Implemented the database, authentication, cryptography, audit, RBAC adapter, service, and demo
  seed modules without modifying the teammate-owned UI or schema. The RBAC adapter is intentionally
  limited to querying the existing role/permission tables because `app/rbac.py` was absent at the
  start of this branch.

## Security decision

- Kept secrets outside the repository, used bcrypt and short-lived JWTs, revalidated account state
  on every request, encrypted sensitive member fields, and chained audit entries with HMAC-SHA256.

## Learned

- The UI expects module-level service functions and reads `sqlite3.Row`-style dictionaries, while
  the preview service is intentionally a separate in-memory implementation.
- The checked-in grants intentionally do not give Administrator `payment:read` or `audit:read`, and
  do not give Member `member:read`; service tests follow those exact schema grants.
- Backend and UI tests pass together: 17 passed.

## RBAC integration follow-up

- The pair's schema-backed `app/rbac.py` became the authoritative module after the branches were
  merged. `services.py` now delegates plan ownership/editability to `can_edit_plan()` and refund
  eligibility/separation of duties to `can_approve_refund()`.
- The service layer still performs record existence checks and safe error handling, but no longer
  duplicates those authorization rules.

## Next

- Perform the final tracked-file, secret, branch, and working-tree review after the RBAC integration
  commit.
