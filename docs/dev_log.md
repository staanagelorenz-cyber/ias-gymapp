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

# Section 11.4 Dated Development Diary

## 2026-11-29, M1, Entry 1 (written by: Renz Angelo S. Priela)

Built: I inspected the existing schema, Flet screens, preview service, and backend guide, then
created the backend implementation branch and mapped the service functions to the UI contract.

Problem: The repository had the schema and screens, but the production backend modules and a
dependency manifest were missing. The preview module was not allowed to become the production
service.

Fix: I preserved the teammate-owned schema and UI, kept `tests.fake_services` separate, and planned
the real implementation around `app.services`, SQLite, and the existing role and permission names.

Security decision: I treated the service layer as the security boundary. UI button visibility would
only be a convenience; every protected operation would authenticate and authorize again on the
server side.

Learned: The database column names and return dictionaries had to match the existing screens exactly.
Next: Implement the database connection and backup functions before adding authentication.

## 2026-11-29, M2, Entry 2 (written by: Renz Angelo S. Priela)

Built: I implemented `app/db.py` with `sqlite3.Row`, foreign-key enforcement, schema initialization,
and SQLite online backup and restore helpers.

Problem: The RBAC and service code needed named access such as `row["owner_id"]`, and an ordinary
file copy would not be a safe backup of an active SQLite database.

Fix: I enabled `PRAGMA foreign_keys = ON` for every connection, applied the existing schema without
renaming tables, and used SQLite's `backup()` API. I added tests for named-column access, foreign
keys, and backup restoration.

Security decision: I used parameterized SQL for application values and kept backup and restore
operations inside the database engine so a partial live-file copy would not be treated as a valid
recovery point.

Learned: Database initialization must be idempotent because both the application and demo seed
script may open a fresh database. Next: add password hashing, lockout, and token validation.

## 2026-11-29, M2, Entry 3 (written by: Renz Angelo S. Priela)

Built: I added bcrypt password hashing, the 12-character password rule, five-failure lockout,
generic login errors, short-lived PyJWT tokens, logout revocation, and active-account checks.

Problem: The base environment did not have the required `bcrypt`, `PyJWT`, Flet, or pytest packages,
and the project instructions warned about passlib and bcrypt compatibility.

Fix: I created `requirements.txt`, installed an isolated virtual environment, and used the bcrypt
package directly instead of passlib. I added tests for successful login, unknown and incorrect
credentials, lockout, invalid tokens, expired sessions, and deactivated users.

Security decision: Login failures return the same message regardless of the cause, and JWTs contain
only the user ID and time/session claims. The role is always loaded from the database rather than
trusted from the token.

Learned: Authentication is not complete when a token is issued; every later request must re-check
that the account still exists and is active. Next: protect confidential member fields and audit
events.

## 2026-11-29, M3, Entry 4 (written by: Renz Angelo S. Priela)

Built: I implemented Fernet encryption for member contact numbers and health notes, environment
secret loading, HMAC-SHA256 helpers, and the append-only audit chain with canonical data.

Problem: Sensitive member values would have been stored as readable SQLite text if the service wrote
them directly. The audit schema also restricts `outcome` to exactly `OK` or `FAIL`.

Fix: I encrypted sensitive values before insertion and decrypted them only for callers with
`member:read_sensitive`; other authorized viewers receive masks. Audit entries include the previous
hash, use the exact schema outcomes, and are checked by `verify_chain()`.

Security decision: Fernet and HMAC use separate environment variables because confidentiality and
integrity are different controls. Passwords, JWTs, keys, and unnecessary personal data are never
included in audit details.

Learned: A tamper-evident log detects changes only when the canonical representation and previous
hash are stable. Next: connect the protected service operations to RBAC.

## 2026-11-29, M3, Entry 5 (written by: Renz Angelo S. Priela)

Built: I integrated the service layer for users, members, payments, plans, refunds, and audit
queries, including ownership checks, separation of duties, account safeguards, and masked output.

Problem: One backend test initially failed with `PermissionDenied: member:read` when a Member tried
to list members. The checked-in schema intentionally grants Members `plan:read` and `payment:read`,
but not `member:read`.

Fix: I corrected the test and followed the actual schema grants instead of adding an unapproved
permission. Member queries are scoped to the linked member record, while Coaches and other
authorized roles receive only the fields their permissions allow.

Security decision: I did not expand a role's privileges merely to make the UI test convenient.
Authorization follows the database permission matrix and fails closed when a permission is absent.

Learned: The schema is the authority for least privilege, so tests must verify the intended grants
instead of assuming every role can read every resource. Next: review the shared RBAC ownership rules.

## 2026-11-29, M3, Entry 6 (written by: Renz Angelo S. Priela)

Built: I reviewed the plan-access helpers with my pair and fixed the inactive-user and nonexistent-
permission problems in the RBAC design.

Problem: The plan-access path could become an inactive-user bypass if it relied on plan ownership
without first checking the user's active account state. An early helper also referred to
`plan:read_any`, but that permission did not exist in `data/schema.sql`.

Fix: The shared permission check now requires an active user before plan access is considered, and
plan scope is enforced through the linked member or the permitted ownership rule. I removed the
unsupported `plan:read_any` assumption and used only permissions declared in the schema.

Security decision: Permission names are data, not ad hoc strings invented by a helper. An inactive
account must fail even when the user ID owns a record, and an ownership shortcut must never bypass
the central active-account check.

Learned: Authorization helpers need both permission and object-scope tests; testing only the happy
path can leave an inactive-user or horizontal-access bypass. Next: make the service call the shared
plan and refund helpers instead of duplicating their rules.

## 2026-11-29, M4, Entry 7 (written by: Renz Angelo S. Priela)

Built: I integrated my pair's `app/rbac.py` as the authoritative RBAC module and changed
`services.py` to call `can_edit_plan()` and `can_approve_refund()`.

Problem: Both branches contained RBAC work. Git showed the local branch ahead and behind the remote,
and the two implementations could have left duplicate ownership and refund rules in different
files.

Fix: I compared the branch histories, kept the pair's schema-backed helpers, removed the duplicate
inline service decisions, merged the remote RBAC test changes, and recorded the integration in a
focused commit.

Security decision: Ownership and separation-of-duties decisions belong in one shared RBAC module so
future service functions cannot silently implement weaker versions of those rules.

Learned: Branch synchronization is part of secure integration: a clean-looking local test is not
enough if it omits a teammate's authorization tests. Next: run the combined suite and confirm the
branch is synchronized.

## 2026-11-30, M4, Entry 8 (written by: Renz Angelo S. Priela)

Built: I ran the combined backend and UI tests after the RBAC merge and verified the branch and
remote status.

Problem: Before the merge, the local and remote `rbac` branches each had one unique commit, so a
direct sync could not fast-forward either side.

Fix: I merged the remote commit without discarding either change, ran the full pytest suite, and
pushed the resulting merge commit. The final run completed with 18 passing tests.

Security decision: I only synchronized after testing the combined code, and I kept the branch
history intact rather than resetting or force-pushing over a teammate's work.

Learned: The final evidence must include both positive and negative authorization tests and the
actual Git state. Next: add my pair's signed diary entries and complete the remaining IAS documents
and scan reports before submission.
