# Development log
## Week 16-17, Entry 1 (written by: renz)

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

## Week 17, Entry 1 (written by: Gelorenz)

**Built:** On November 28, I created the `rbac` branch and added `app/rbac.py`. The initial
implementation defined `PermissionDenied`, checked permissions through the users, user_roles,
role_permissions, and permissions tables, and added plan and refund authorization helpers. The
permission query required the account to be active.

**Problem:** A Member whose account had been deactivated could still pass the original
plan-access check when requesting their own plan. That check only compared the member's linked
user ID.

**Fix:** I made plan access check the user's permission first, then separated reading plans from
editing them so the two actions could use their own rules.

**Security decision:** Inactive users must not retain permissions, even when they own or are linked
to the requested record.

**Learned:** I understood that record ownership alone is not enough for authorization. The account
must also be active and have permission for the requested action.

**Next:** Test the separate read and edit rules against the roles and grants in `schema.sql`.

## Week 17, Entry 2 (written by: Gelorenz)

**Built:** On November 28, I tested plan access for Members, Coaches, and Auditors and refined the
rules based on the actual permission grants in `schema.sql`.

**Problem:** An Auditor with `plan:read` was denied because the read check was using the edit rule.
The tests reached 15/17 passing, but Coach and Auditor reads still failed when the code checked
`plan:read_any`, a permission that does not exist in the schema. I also encountered a `TypeError`
when code accessed SQLite results by column name without a configured row factory.

**Fix:** I kept reading and editing as separate checks. Plan reads require `plan:read`; only users
with the Member role are limited to plans linked to their own account. The row-factory error was
resolved after merging the backend, because the teammate's `db.py` configures `sqlite3.Row`.

**Security decision:** Members can read only their own plans. Coaches can edit only plans they own
unless they have `plan:update_any`. A user who recorded a refund cannot approve that same refund.

**Learned:** I learned to verify permission names against the schema instead of assuming a
`*_any` permission exists. I also learned that row access by column name depends on the connection's
`row_factory`.

**Next:** Merge the RBAC implementation with the backend work and test the integration.

## Week 17, Entry 3 (written by: Gelorenz)

**Built:** On November 29, I merged `main` into `rbac`. Both branches had added `app/rbac.py`, so
Git reported an add/add conflict. The merge commit is `d881258`; the resolved module imports
`PermissionDenied` from `app.errors` and exposes `roles_for_user`, `identity`, and a plain
`require(connection, user_id, permission)`. The later service integration delegates plan and
refund authorization to the RBAC helpers (`0940367`).

**Problem:** The unresolved conflict markers caused a `SyntaxError` when pytest tried to load
`app/rbac.py`.

**Fix:** I resolved the conflict by keeping the project RBAC implementation and adapting it to the
service layer's connection-based API. Commit `cd04b3a` adds focused tests for the RBAC helpers; the
backend and UI test suite passes with 18 tests.

**Security decision:** Keep authorization rules in the shared RBAC module and use the schema-backed
permissions and ownership rules, rather than duplicating or inventing permission names in services.

**Learned:** I understood that merging files with the same new path requires reconciling both
implementations, not just removing conflict markers. I also learned to run the full suite after
resolving the integration.

**Next:** Continue validating the service layer against the schema and run the test suite after
future authorization changes.
