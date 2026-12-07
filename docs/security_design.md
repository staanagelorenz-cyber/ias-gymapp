# Security Design

## Design overview

Flet handles the UI for displaying and collecting input, while the Python service layer checks session validity and cross-references the required permission against the roles and permissions stored in SQLite. Menu visibility in the UI is just for convenience and isn't treated as a security boundary.

The schema and role-permission mappings live in `data/schema.sql`, RBAC enforcement is in `app/rbac.py`, and service-level authorization checks are in `app/services.py`.

## Roles and permission matrix

There are 5 roles and 18 permissions defined. A checkmark means that role is granted that permission.

| Permission | Administrator | Front Desk | Coach | Member | Auditor |
|---|:---:|:---:|:---:|:---:|:---:|
| `user:manage` | ✓ |  |  |  |  |
| `role:assign` | ✓ |  |  |  |  |
| `member:create` |  | ✓ |  |  |  |
| `member:read` | ✓ | ✓ | ✓ |  | ✓ |
| `member:update` |  | ✓ |  |  |  |
| `member:delete` |  |  |  |  |  |
| `member:read_sensitive` |  |  | ✓ |  |  |
| `payment:create` |  | ✓ |  |  |  |
| `payment:read` | ✓ | ✓ |  | ✓ | ✓ |
| `payment:update` |  | ✓ |  |  |  |
| `payment:delete` |  | ✓ |  |  |  |
| `payment:approve_refund` | ✓ |  |  |  |  |
| `plan:create` |  |  | ✓ |  |  |
| `plan:read` |  |  | ✓ | ✓ | ✓ |
| `plan:update` |  |  | ✓ |  |  |
| `plan:update_any` |  |  |  |  |  |
| `plan:delete` |  |  | ✓ |  |  |
| `audit:read` |  |  |  |  | ✓ |

Blank cells are intentional. For example, the Administrator can view payments to approve pending refunds, but cannot record payments, read the audit log, delete members, or edit plans. You can't guess permissions from a role's name—always check the matrix and test against it.

## Requirements, CIA, and OWASP mapping

This table ties each security requirement to the CIA property it protects, the matching OWASP Top 10 (2021) risk, named in full, and the code controls and test evidence behind it.

| Requirement | CIA | OWASP | Control and evidence |
| --- | --- | --- | --- |
| Only authorised people log in and guessing is slowed | C | A07 Identification and Authentication Failures | bcrypt password hashing, 12+ character check, 5-fail lockout for 15 minutes, and generic login error responses. Verified in `test_login_lockout_and_generic_failures`. |
| Every action needs the right permission, default deny | C, I | A01 Broken Access Control | `rbac.require` enforced on backend service calls by default. Verified in `test_front_desk_cannot_call_administrator_service`. |
| Members see only their own data; coaches edit only their own plans | C, I | A01 Broken Access Control | Record-level ownership and scope checks enforced in backend logic. Verified in `test_member_cannot_read_someone_elses_plan`. |
| Sessions are short and end on logout or deactivation | C | A07 Identification and Authentication Failures | 15-minute HS256 JWTs with active-user re-checks on protected calls. Verified in `test_tampered_none_and_expired_tokens_are_rejected`. |
| Input can't change queries | I | A03 Injection | Parameterized SQL queries paired with a strict column allowlist. Verified in `test_sql_injection_inputs_are_rejected_or_stored_literally`. |
| Contact and health data protected at rest | C | A02 Cryptographic Failures | Fernet encryption on sensitive member columns plus role-based masking. Verified in `test_member_secrets_are_not_plaintext_in_database_or_audit_log`. |
| A refund needs a second person | I | A04 Insecure Design | Separation of duties requiring a different user to approve than the one who recorded the refund. Verified in `test_refund_workflow_separation_of_duties`. |
| Actions are traceable and tampering is visible | I | A09 Security Logging and Monitoring Failures | HMAC-chained audit log with a signed audit checkpoint. Verified in `test_audit_checkpoint_detects_tail_and_full_log_deletion`. |
| Bad input doesn't crash the app or leak details | A | A03 Injection | Input type validation and short, non-leaking error messages. Verified in `test_record_services_reject_wrong_input_types`. |
| Dependencies and secrets are managed | C, I | A05 Security Misconfiguration, A06 Vulnerable and Outdated Components | Pinned `requirements.txt`, `pip-audit`, `bandit` checks, and `.env` excluded via `.gitignore`. |

## Data classification

Every field and secret across the schema and environment is classified below. Where integrity matters most, it is flagged alongside the sensitivity level.

| Table | Fields | Level |
| --- | --- | --- |
| `users` | `password_hash` | Restricted |
| `users` | `username` | Confidential |
| `users` | `id`, `active`, `failed`, `locked_until`, `created_at` | Internal |
| `members` | `contact_number`, `health_notes` | Restricted (Fernet-encrypted) |
| `members` | `full_name`, `membership_type` | Confidential |
| `members` | `id`, `user_id`, `active`, `created_at`, `updated_at` | Internal |
| `payments` | all fields | Confidential |
| `plans` | all fields | Confidential |
| `roles`, `permissions`, `user_roles`, `role_permissions` | all fields | Internal (integrity-critical: changing them changes who can do what) |
| `audit_log`, `audit_checkpoint` | all fields | Integrity-critical |
| Environment | the three keys | Restricted (kept outside the DB) |

## Role permissions and intentional gaps

This section shows what each role gets, why those permissions fit the workflow, and what is deliberately left out to enforce separation of duties and least privilege.

| Role | Has | Why | Deliberately lacks |
| --- | --- | --- | --- |
| Administrator | `user:manage`, `role:assign`, `member:read`, `payment:read`, `payment:approve_refund` | Handles user accounts and views pending refunds before approving them | Can't create payments, so it can't record and approve its own refund. Can't read the audit log, so the person managing accounts doesn't review their own trail. No health notes. |
| Front Desk | `member:create`, `member:read`, `member:update`, `payment:create`, `payment:read`, `payment:update`, `payment:delete` | Covers sign-ups and payments; may correct or withdraw only their own pending refunds | No health notes, no refund approval, no plans, and no account management. |
| Coach | `member:read`, `member:read_sensitive`, `plan:create`, `plan:read`, `plan:update`, `plan:delete` | Needs health notes to build safe workouts and manages plans | No payments. Can only update their own plans via ownership checks. |
| Member | `plan:read`, `payment:read` | Lets members view their own plan and payment history | Everything else. Scoped strictly to rows where `members.user_id` matches the member. |
| Auditor | `member:read`, `payment:read`, `plan:read`, `audit:read` | Provides independent read-only review | No write permissions anywhere. |

Two permissions are left unassigned to any role on purpose:

* `member:delete`: `payments` references `members` with `ON DELETE RESTRICT`, and deleting a member would cascade-delete their plans, so nobody can wipe history.
* `plan:update_any`: kept unassigned so no role can edit another user's plan.

## Authorization and ownership rules

1. **Default deny**
   `rbac.require(connection, user_id, permission)` raises `PermissionDenied` unless the user is active and holds a role with that specific permission.
2. **Active users only**
   Permissions are only honored when the user's account is active (`active = 1`). Once an Administrator deactivates an account, that user loses access on their very next service call.
3. **Member plan read**
   Users need `plan:read`, and members can only view plans where `members.user_id` matches their own ID. Non-existent plans return no read access.
4. **Coach plan update**
   Users need `plan:update` to edit their own plans. Updating someone else's plan requires `plan:update_any`, which isn't granted to any role in the current schema.
5. **Refund segregation of duties**
   Approving a refund requires `payment:approve_refund` on an existing, pending refund record, and the approver cannot be the same user who originally recorded the payment.
6. **Administration controls**
   Users cannot change their own roles. When an Administrator performs sensitive admin actions (such as changing roles or deactivating accounts), they must re-enter their own current password to confirm. On top of that, the last active Administrator cannot be deactivated or stripped of the Administrator role, which prevents locking the system out of all administrative access.
7. **UI vs. service enforcement**
   `app/ui/shell.py` checks permissions to decide which menu items to display, while every backend service method independently verifies authentication and authorization. Hiding a button or screen in the UI is never relied on for security.

## Authentication and sensitive data

Passwords are hashed with bcrypt and enforced by validation rules requiring at least 12 characters, no more than 72 UTF-8 bytes (bcrypt's input limit), and rejection of passwords on the common-password blocklist. Login failures return generic backend errors and get logged, and 5 failed attempts lock that account for 15 minutes. The lock deadline stays fixed during the cooldown, and a failed attempt after expiry starts a new count. The sign-in screen shows attempts made in the current window and a 15-minute local pause after five failures for the same entered username, including unknown usernames. This gives feedback without revealing whether an account exists; attempts made in earlier windows are not visible there. Spraying one guess per known account remains possible; the local Flet app has no trustworthy client IP for source-based throttling.

Text input limits are enforced in the service layer: names and plan titles 120 characters, contact numbers 32, membership types 40, health notes 2,000, and plan details 4,000. The browser-free desktop UI treats script markup as ordinary text.

Sessions use HS256 JWTs with a 15-minute default expiry carrying the user ID and session timestamps, and each authenticated request re-checks that the account is still active. Token revocations on logout are kept in memory, meaning they reset if the app restarts.

Only `contact_number` and `health_notes` are encrypted with Fernet; other columns and the SQLite file itself are not encrypted at rest. `JWT_SECRET`, `AUDIT_KEY`, and `FERNET_KEY` are loaded separately from environment variables and kept out of source code, with `FERNET_KEY` needing careful backup so encrypted member fields remain recoverable.

Audit entries are linked with an HMAC chain and anchored by a signed audit checkpoint (head of the chain). Any tampering or deletion done without `AUDIT_KEY` gets detected when verifying the chain, though because both the log and checkpoint live in the same SQLite database, an attacker who steals `AUDIT_KEY` or swaps in an older full copy of the database file could bypass detection.

## Verification

Role grants and record-ownership rules are verified in [`tests/test_rbac.py`](../tests/test_rbac.py) and [`tests/test_backend.py`](../tests/test_backend.py). Broader authorization gate results are in [`rbac_gate_check.md`](./rbac_gate_check.md), and pen-test findings and known limitations are covered in [`test_and_pentest_report.md`](./test_and_pentest_report.md).
