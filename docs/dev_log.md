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

## Week 18, Entry 1 (written by: Gelorenz)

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

## Week 18, Entry 2 (written by: Gelorenz)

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

## Week 18, Entry 3 (written by: Gelorenz)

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

## Week 18, Entry 4 (written by: Renz Angelo S. Priela)

**Built:** For M1, I inspected the existing schema, Flet screens, preview service, and backend
guide, then created the backend implementation branch and mapped the service functions to the UI
contract.

**Problem:** The repository had the schema and screens, but the production backend modules and a
dependency manifest were missing. The preview module was not allowed to become the production
service.

**Fix:** I preserved the teammate-owned schema and UI, kept `tests.fake_services` separate, and
planned the implementation around `app.services`, SQLite, and the existing role and permission
names.

**Security decision:** I treated the service layer as the security boundary. UI button visibility
would only be a convenience; every protected operation would authenticate and authorize again on
the server side.

**Learned:** The database column names and return dictionaries had to match the existing screens
exactly.

**Next:** Implement the database connection and backup functions before adding authentication.

## Week 18, Entry 5 (written by: Renz Angelo S. Priela)

**Built:** For M2, I implemented `app/db.py` with `sqlite3.Row`, foreign-key enforcement, schema
initialization, and SQLite online backup and restore helpers.

**Problem:** The RBAC and service code needed named access such as `row["owner_id"]`, and an ordinary
file copy would not be a safe backup of an active SQLite database.

**Fix:** I enabled `PRAGMA foreign_keys = ON` for every connection, applied the existing schema
without renaming tables, and used SQLite's `backup()` API. I added tests for named-column access,
foreign keys, and backup restoration.

**Security decision:** I used parameterized SQL for application values and kept backup and restore
operations inside the database engine so a partial live-file copy would not be treated as a valid
recovery point.

**Learned:** Database initialization must be idempotent because both the application and demo seed
script may open a fresh database.

**Next:** Add password hashing, lockout, and token validation.

## Week 18, Entry 6 (written by: Renz Angelo S. Priela)

**Built:** For M2, I added bcrypt password hashing, the 12-character password rule, five-failure
lockout, generic login errors, short-lived PyJWT tokens, logout revocation, and active-account
checks.

**Problem:** The base environment did not have the required `bcrypt`, `PyJWT`, Flet, or pytest
packages, and the project instructions warned about passlib and bcrypt compatibility.

**Fix:** I created `requirements.txt`, installed an isolated virtual environment, and used the
bcrypt package directly instead of passlib. I added tests for successful login, unknown and
incorrect credentials, lockout, invalid tokens, expired sessions, and deactivated users.

**Security decision:** Login failures return the same message regardless of the cause, and JWTs
contain only the user ID and time/session claims. The role is always loaded from the database rather
than trusted from the token.

**Learned:** Authentication is not complete when a token is issued; every later request must re-check
that the account still exists and is active.

**Next:** Protect confidential member fields and audit events.

## Week 18, Entry 7 (written by: Renz Angelo S. Priela)

**Built:** For M3, I implemented Fernet encryption for member contact numbers and health notes,
environment secret loading, HMAC-SHA256 helpers, and the append-only audit chain with canonical data.

**Problem:** Sensitive member values would have been stored as readable SQLite text if the service
wrote them directly. The audit schema also restricts `outcome` to exactly `OK` or `FAIL`.

**Fix:** I encrypted sensitive values before insertion and decrypted them only for callers with
`member:read_sensitive`; other authorized viewers receive masks. Audit entries include the previous
hash, use the exact schema outcomes, and are checked by `verify_chain()`.

**Security decision:** Fernet and HMAC use separate environment variables because confidentiality
and integrity are different controls. Passwords, JWTs, keys, and unnecessary personal data are never
included in audit details.

**Learned:** A tamper-evident log detects changes only when the canonical representation and previous
hash are stable.

**Next:** Connect the protected service operations to RBAC.

## Week 18, Entry 8 (written by: Renz Angelo S. Priela)

**Built:** For M3, I integrated the service layer for users, members, payments, plans, refunds, and
audit queries, including ownership checks, separation of duties, account safeguards, and masked
output.

**Problem:** One backend test initially failed with `PermissionDenied: member:read` when a Member
tried to list members. The checked-in schema grants Members `plan:read` and `payment:read`, but not
`member:read`.

**Fix:** I corrected the test and followed the actual schema grants instead of adding an unapproved
permission. Member queries are scoped to the linked member record, while other authorized roles
receive only the fields their permissions allow.

**Security decision:** I did not expand a role's privileges merely to make the UI test convenient.
Authorization follows the database permission matrix and fails closed when a permission is absent.

**Learned:** The schema is the authority for least privilege, so tests must verify intended grants
instead of assuming every role can read every resource.

**Next:** Review the shared RBAC ownership rules.

## Week 18, Entry 9 (written by: Renz Angelo S. Priela)

**Built:** For M3, I reviewed the plan-access helpers with my pair and fixed the inactive-user and
nonexistent-permission problems in the RBAC design.

**Problem:** The plan-access path could become an inactive-user bypass if it relied on plan ownership
without first checking the user's active account state. An early helper also referred to
`plan:read_any`, but that permission did not exist in `data/schema.sql`.

**Fix:** The shared permission check now requires an active user before plan access is considered,
and plan scope is enforced through the linked member or the permitted ownership rule. I removed the
unsupported `plan:read_any` assumption and used only permissions declared in the schema.

**Security decision:** Permission names are data, not ad hoc strings invented by a helper. An inactive
account must fail even when the user ID owns a record, and an ownership shortcut must never bypass
the central active-account check.

**Learned:** Authorization helpers need both permission and object-scope tests; testing only the
happy path can leave an inactive-user or horizontal-access bypass.

**Next:** Make the service call the shared plan and refund helpers instead of duplicating their rules.

## Week 18, Entry 10 (written by: Renz Angelo S. Priela)

**Built:** For M4, I integrated my pair's `app/rbac.py` as the authoritative RBAC module and changed
`services.py` to call `can_edit_plan()` and `can_approve_refund()`.

**Problem:** Both branches contained RBAC work. Git showed the local branch ahead and behind the
remote, and the two implementations could have left duplicate ownership and refund rules in
different files.

**Fix:** I compared the branch histories, kept the pair's schema-backed helpers, removed the
duplicate inline service decisions, merged the remote RBAC test changes, and recorded the
integration in a focused commit.

**Security decision:** Ownership and separation-of-duties decisions belong in one shared RBAC module
so future service functions cannot silently implement weaker versions of those rules.

**Learned:** Branch synchronization is part of secure integration: a clean-looking local test is
not enough if it omits a teammate's authorization tests.

**Next:** Run the combined suite and confirm the branch is synchronized.

## Week 18, Entry 11 (written by: Renz Angelo S. Priela)

**Built:** For M4, I ran the combined backend and UI tests after the RBAC merge and verified the
branch and remote status.

**Problem:** Before the merge, the local and remote `rbac` branches each had one unique commit, so
a direct sync could not fast-forward either side.

**Fix:** I merged the remote commit without discarding either change, ran the full pytest suite, and
pushed the resulting merge commit. The final run completed with 18 passing tests.

**Security decision:** I only synchronized after testing the combined code, and I kept the branch
history intact rather than resetting or force-pushing over a teammate's work.

**Learned:** The final evidence must include both positive and negative authorization tests and the
actual Git state.

**Next:** Complete the remaining IAS documents and scan reports before submission.

## Week 18, Entry 12 (written by: Renz Angelo S. Priela)

**Built:** On December 2, I completed the G1 password policy by adding a common-password
blocklist and an explicit 72-byte UTF-8 limit before bcrypt hashing.

**Problem:** The original `validate_password()` checked only the 12-character minimum. That met
part of S2, but it did not satisfy the project requirement for blocking common passwords or
protecting bcrypt's 72-byte input limit.

**Fix:** I added case-insensitive blocklist checks, measured the encoded UTF-8 byte length rather
than the Python character count, and added regression tests for a blocked password, a 73-byte
password, and a valid 72-byte password.

**Security decision:** Rejecting overlong passwords avoids bcrypt compatibility errors and makes the
effective password policy explicit. The blocklist reduces predictable choices without logging or
echoing the submitted password.

**Learned:** A character-count rule is not enough for a byte-limited password algorithm, especially
when users can enter multibyte Unicode characters. The full test suite now passes 46 tests.

**Next:** Re-run the security scans and update the G1 gate-check evidence with the new test name.

## Week 18, Entry 13 (written by: Gelorenz)

**Date:** November 28–29

**Built:**
- Implemented RBAC permissions and a `require` check.
- Added rules for accessing plans and processing refunds.
- Expanded the tests to cover different roles, permissions, and access scenarios.

**Problem:**
- The initial test cases were not enough to cover all possible permission scenarios.
- Some situations where users should be denied access were not properly tested.
- We needed to make sure the system wouldn't accidentally allow actions that users weren't authorized to perform.

**Fix:**
- Fixed the permission checks by checking authorization first and separating reading permissions from editing permissions.
- Limited Members to accessing their own plans.
- Added more test scenarios to check both allowed and denied actions.

**Security decision:**
- We decided that the system should deny actions unless the user has the required permission. This helps prevent users from gaining access just because a particular restriction was missed.

**Learned:**
- I learned that working code doesn't always mean secure code. A feature can work normally but still have weaknesses in situations you didn't initially consider. Testing what the system should reject is just as important as testing what it should allow.

**Next:**
- After expanding and checking the RBAC tests, the next step was to run security scans and check for other possible vulnerabilities.

## Week 18, Entry 14 (written by: Gelorenz)

**Date:** November 30

**Built:**
- Ran Bandit to scan the Python code for possible security issues.
- Ran pip-audit to check project dependencies for known vulnerabilities.
- Reviewed the first penetration test report and its findings.
- Upgraded `cryptography` and `pytest` to address identified dependency vulnerabilities.

**Problem:**
- Bandit reported 7 findings, including 6 B608 findings that were reviewed and identified as false positives.
- pip-audit found vulnerabilities in `cryptography` and `pytest` that needed attention.
- I also accidentally committed Copilot changes because I forgot to add the necessary rules before executing the command.

**Fix:**
- Reviewed the scan results instead of assuming every warning was an actual security problem.
- Upgraded `cryptography` and `pytest` to address the reported dependency issues.
- Reviewed the committed checkpoint code.

**Security decision:**
- We decided not to ignore dependency vulnerabilities because outdated or vulnerable packages can affect the security of the entire application. I also chose to declare the accidental Copilot contribution openly so the team's use of AI remained transparent.

**Learned:**
- I learned that security tools are useful, but their findings still need to be understood and verified. Not every warning means there's an actual vulnerability. I also learned that being transparent about mistakes and AI contributions is important when working with a team.

**Next:**
- After reviewing the scans and fixing the dependency issues, the next step was to finalize the security documents and make sure they matched the actual application.

## Week 18, Entry 15 (written by: Gelorenz)

**Date:** December 1–6

**Built:**
- Extended the test matrix to 80 scenarios, with 126 tests passing.
- Started the threat model and other security documents.
- Updated the password policy with a 72-byte limit and common-password checking (done by Renz).
- Rewrote the threat model, security design, gate check, policy, and README after finding incorrect information in the drafts.
- Updated OWASP references to the 2021 list.
- Added policy decisions covering 7-day deletion, privacy notices, NPC's 72-hour notification period, and key holders.
- Wrote the contribution and AI statement, including the Copilot declaration.
- Checked that the application runs using a fresh database.

**Problem:**
- Some of the initial security documents contained incorrect or outdated information.
- The project needed clearer security policies that matched the actual implementation.
- We also needed to make sure the application could run properly from a clean database.

**Fix:**
- Reviewed and rewrote the documents based on what the application actually does.
- Updated the security references and password requirements.
- Declared the Copilot contribution and documented the team's contributions and use of AI tools.
- Tested the application using a fresh database to check its setup and functionality.

**Security decision:**
- We decided that our documentation and security policies must reflect the actual implementation instead of simply assuming that a security feature already exists. This helps avoid claiming that the application has protections that it doesn't actually have.

**Learned:**
- I learned that documentation needs to match what the system actually does. Even if the code works, incorrect documentation can cause confusion and lead to wrong security decisions. Security isn't just about writing code; it also involves clear policies, proper testing, protecting user information, and making sure the application works from a fresh setup.

**Next:**
- The remaining work is to finish the development log, commit and push the changes, complete Renz's AI declaration, prepare the PR, and record the project demo.
