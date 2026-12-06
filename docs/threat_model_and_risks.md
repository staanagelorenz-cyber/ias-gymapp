# Threat Model and Risk Register

## Scope and assumptions

The scope covers the Flet desktop app, the Python service layer, and SQLite database. Together, these handle user accounts, password hashes, gym member records, payments, workout/training plans, and private member info (like contact numbers and health notes), alongside an HMAC-chained audit log. There is no self-signup—only an Administrator (with the `user:manage` permission via `create_user`) can create new accounts. The main risks are unauthorized people getting into the system or registered users misusing their access.

This also assumes someone could get physical access to the machine or the SQLite file. Right now, the app runs locally as a desktop program and isn't exposed over the web, so TLS isn't set up for remote traffic. Don't host or share the app or database over a network unless transport security is properly reviewed and added first.

The controls listed here come directly from checking the codebase. This is a code-level security review, not a formal certification or a live production audit.

## Assets

This breakdown maps out the core data and keys handled by the gym application, where each item resides, and which security properties—confidentiality (**C**), integrity (**I**), or availability (**A**)—matter most for it. Protecting each asset depends on both application-level enforcement and host environment controls.

| Asset | Where it lives | What matters |
| --- | --- | --- |
| Password hashes (bcrypt) | `users` | C, I |
| Contact numbers, health notes (Fernet) | `members` | **C** (most sensitive) |
| Names, membership type | `members` | C, I |
| Payments and refunds | `payments` | I (refunds need a second person to approve) |
| Workout plans | `plans` | I |
| Audit log and checkpoint | `audit_log`, `audit_checkpoint` | **I** |
| `JWT_SECRET`, `AUDIT_KEY`, `FERNET_KEY` | environment (`.env`) | C, A |
| The SQLite file and its backups | `data/gymapp.db` | A |

## Data flow

Requests and data move from the desktop interface through backend service logic into SQLite, while secret keys are loaded from the local environment. Trust boundaries mark the points where data crosses between components with different privilege or trust levels, with **TB2** serving as the enforcement gate ahead of data access.

```mermaid
flowchart LR
  U["Users (5 roles)"] -->|"TB1: login, requests"| UI["Flet UI (display only)"]
  UI -->|"TB2: token + request"| S["services.py: JWT, RBAC, validation"]
  S -->|"TB3: parameterised SQL"| DB[("SQLite: users, members, payments, plans, audit_log, audit_checkpoint")]
  S -->|"log every action"| DB
  ENV[".env: JWT, AUDIT, FERNET keys"] -->|"TB4"| S
```

Trust boundaries: **TB1** user ↔ UI, **TB2** UI ↔ services (the real security boundary), **TB3** services ↔ database file, **TB4** app ↔ environment keys.

## STRIDE review

| STRIDE category | Threat considered | Current controls and evidence | Residual concern |
|---|---|---|---|
| Spoofing | Credential guessing and forged or replayed tokens | bcrypt password hashing, generic login error messages, per-account lockout, and short-lived HS256 JWTs. See [`app/auth.py`](../app/auth.py) and [`docs/test_and_pentest_report.md`](./test_and_pentest_report.md). | No global or IP-based rate limiting to stop multi-account attacks (PT02). |
| Tampering | Unauthorized changes to app data, roles, or audit logs | Parameterized SQL queries, RBAC checks, and an HMAC-chained audit trail with a signed audit checkpoint (head of the chain). See [`app/services.py`](../app/services.py), [`app/rbac.py`](../app/rbac.py), and [`app/audit.py`](../app/audit.py). | Editing the log or checkpoint without `AUDIT_KEY` gets caught, but an attacker with `AUDIT_KEY` or host access could forge entries or swap in an older full copy of the DB (PT09). |
| Repudiation | Denying actions or disputing the audit trail | Events are linked using HMAC-SHA256, and the audit view verifies the chain and signed checkpoint. | The signed checkpoint lives in the same SQLite database as the audit log rather than an external append-only store. |
| Information disclosure | Leaking member contacts, health notes, passwords, or tokens | `contact_number` and `health_notes` are encrypted with Fernet and masked for unauthorized roles. Passwords use bcrypt. See [`app/crypto.py`](../app/crypto.py). | The SQLite file itself isn't encrypted at rest, so anyone with host/file access could read unencrypted columns or grab secrets from the environment. |
| Denial of service | Brute-force login floods or oversized text inputs | Per-account login lockout and input type/structure validation. | No cross-account or IP-based rate limiting (PT02), and no max character length enforced on text fields (PT10). Anyone who knows a username can also deliberately lock that account by failing 5 logins (15 minutes). |
| Elevation of privilege | Accessing other members' data or running admin-only actions | Backend RBAC (`rbac.require`), active-user checks, plan ownership checks, payment/financial checks, and role-transition validation. See [`app/rbac.py`](../app/rbac.py). | Physical or OS-level access to the host machine and database bypasses UI and app-level authorization. |

## STRIDE per boundary

Mapping threats across each trust boundary shows where specific attack vectors apply given the current desktop architecture, controls, and test coverage. Rather than repeating every category everywhere, each row highlights the exposures relevant to that boundary.

| Boundary | Threats |
| --- | --- |
| **TB1** user ↔ UI | **S:** guessed or stolen credentials. **D:** oversized input. |
| **TB2** UI ↔ services | **S:** forged, replayed or `alg=none` token. **T:** wrong-type or tampered fields. **R:** someone denies an action. **I:** error messages leaking details. **D:** deliberately locking someone's account. **E:** a low role calling admin services, or reading another member's plan. |
| **TB3** services ↔ DB | **T:** editing rows or audit entries. **R:** deleting audit entries. **I:** reading the unencrypted file. **D:** deleting or corrupting the DB. |
| **TB4** app ↔ keys | **I:** a leaked key. **T:** a stolen `AUDIT_KEY` lets someone forge entries, and a stolen `JWT_SECRET` lets them forge tokens. **D:** a lost `FERNET_KEY` makes member data unreadable. |

## Risk register

| ID | Threat / scenario | STRIDE | Existing controls | Treatment | Evidence / review trigger |
|---|---|---|---|---|---|
| R01 / PT01 | SQL injection in login or record inputs | Tampering, Elevation of privilege | All queries use parameterized SQL, and field/column names are validated against strict allowlists. | Mitigated across tested flows. | [`test_sql_injection_inputs_are_rejected_or_stored_literally`](../tests/test_security_controls.py). Make sure no raw string-concatenated SQL is ever added. |
| R02 / PT02 | Password spraying and cross-account brute-force attacks | Spoofing, Denial of service | Per-account lockout triggers for 15 minutes after 5 failed login attempts, and all failed logins are recorded in the audit log. | **Accepted risk**: Per-account lockout is active, so global and IP-based rate limiting are missing. A global limiter was tested earlier but removed because attackers could intentionally trigger it to lock out real users, and a local Flet desktop app doesn't have reliable client IPs anyway. | [`test_login_lockout_and_generic_failures`](../tests/test_backend.py), [`test_cross_account_failures_do_not_block_valid_logins`](../tests/test_security_controls.py). Revisit if the app is ever moved to a network/web setup. |
| R03 / PT03 | User viewing or editing another member's plan | Elevation of privilege, Information disclosure | Members can only view their own plans. Coaches can edit their own plans. `plan:update_any` would let a user edit anyone's plan, but no default role has it. | Mitigated for current roles. | [`tests/test_rbac.py`](../tests/test_rbac.py) and [`test_member_scope_and_coach_plan_ownership`](../tests/test_backend.py). Re-check ownership rules whenever new plan endpoints are added. |
| R04 / PT04–PT05 | Unauthenticated or low-privilege user calling restricted backend functions | Elevation of privilege | Every restricted service function verifies authentication and enforces `rbac.require` on the backend—security doesn't rely on hiding UI buttons. | Mitigated across tested services. | [`test_front_desk_cannot_call_administrator_service`](../tests/test_security_controls.py), [`test_unauthenticated_service_calls_are_rejected`](../tests/test_security_controls.py). |
| R05 / PT06–PT07 | Forged, `alg=none`, expired, or deactivated user JWTs still working | Spoofing, Elevation of privilege | Token verification strictly enforces `algorithms=["HS256"]` (which rejects `alg=none` and any other algorithm), checks expiration, re-fetches active user status on protected calls, and revokes tokens on logout. | Mitigated with a minor limitation: token revocations are stored in memory, so they clear on app restart (mitigated by short token expiry). | [`test_tampered_none_and_expired_tokens_are_rejected`](../tests/test_security_controls.py), [`test_jwt_and_deactivation_invalidate_session`](../tests/test_backend.py). Consider persistent revocation storage if long-lived tokens are ever used. |
| R06 / PT08 | Exposure of member PII, passwords, tokens, or secret keys | Information disclosure | Sensitive member fields (`contact_number`, `health_notes`) use Fernet encryption, passwords use bcrypt, secrets are loaded from environment variables, and raw tokens/keys are never written to the DB or audit log. | Partially mitigated. The SQLite DB isn't encrypted at rest, and the app relies on OS permissions to protect local files and env vars. | [`test_member_secrets_are_not_plaintext_in_database_or_audit_log`](../tests/test_security_controls.py). Lock down host file permissions and use a proper secret manager in production. |
| R07 / PT09 | Attacker tampering with or deleting audit log records | Tampering, Repudiation | Each audit row is chained with HMAC-SHA256 and backed by a signed audit checkpoint (head of the chain), catching row edits, tail truncation, and full log wipes. | Partially mitigated. Modifying the log or checkpoint without `AUDIT_KEY` gets detected, but because both live in the same SQLite DB, an attacker who obtains `AUDIT_KEY` or swaps in an older complete copy of the DB file can bypass detection. | [`test_audit_checkpoint_detects_tail_and_full_log_deletion`](../tests/test_security_controls.py). Move the checkpoint or log replica to an external append-only store for stronger guarantees. |
| R08 / PT10 | Oversized, malformed, or script-like inputs crashing the app | Denial of service, Tampering | Service layers validate input types and payloads cleanly, and long strings or script markup are safely stored without executing or crashing the Flet UI. | **Accepted risk**: There is no hard max character limit enforced on text inputs yet. | [`test_record_services_reject_wrong_input_types`](../tests/test_security_controls.py), [`test_long_text_and_script_markup_are_stored_without_crashing`](../tests/test_security_controls.py). Add explicit length caps if resource usage or requirements call for them. |
| R09 | Secret key leakage or permanent loss of keys | Information disclosure, Availability | `JWT_SECRET`, `AUDIT_KEY`, and `FERNET_KEY` are kept separate, and the app raises an error if one is missing when it is needed. `.env` is gitignored, with only placeholders in `.env.example`. | Ongoing operational risk. Losing `FERNET_KEY` makes encrypted member fields unrecoverable; losing or changing `AUDIT_KEY` breaks verification of existing audit chains. | [`app/crypto.py`](../app/crypto.py) and [`.env.example`](../.env.example). Set up secure key backup and rotation procedures before production use. |
| R10 | Network interception or unsafe database backup/restore | Information disclosure, Availability | Designed for local desktop execution; `app/db.py` includes safe online SQLite backup and restore helpers. | Risk remains if deployed outside a single desktop. No TLS is configured, and backup/restore file security depends on the host environment. | Never expose over a network without TLS and auth review. See [`app/db.py`](../app/db.py). |

## Likelihood, impact, and score

Residual risk ratings are evaluated after accounting for existing application controls and test results under a local desktop deployment model. Likelihood uses a `1–3` scale (unlikely, possible, likely) and impact uses `1–3` (low, medium, high), multiplied to give `L × I` scores across Low (`1–2`), Medium (`3–4`), and High (`6–9`).

| Risk | L | I | Score | Reasoning |
| --- | --- | --- | --- | --- |
| R01 SQL injection | 1 | 3 | 3 Medium | Parameterized queries and type/allowlist checks blocked injection test cases, keeping occurrence low, though a query flaw would impact sensitive records heavily. |
| R02 spray | 2 | 2 | 4 Medium | Five failed attempts trigger a 15-minute account lock without blocking other accounts, while global/IP rate limiting is intentionally omitted to avoid lockouts and reflect desktop execution. |
| R03 IDOR | 1 | 2 | 2 Low | Role scoping and coach plan ownership checks passed test verification, limiting cross-user access to moderate impact if a future endpoint omits ownership validation. |
| R04 low role calls admin | 1 | 3 | 3 Medium | Backend authorization guards rejected unauthenticated and front-desk calls in testing, while any unguarded admin operation would carry high impact. |
| R05 JWT | 2 | 2 | 4 Medium | `HS256`-only verification, expiry checks, active-user lookups, and logout revocation passed tests, leaving only in-memory revocation resets on restart. |
| R06 data exposure | 2 | 3 | **6 High** | Fernet and bcrypt protect targeted fields and passwords, but the SQLite database file is unencrypted at rest and host file/environment access is outside app control. |
| R07 audit tampering | 1 | 3 | 3 Medium | Test checks confirmed the HMAC chain and signed checkpoint catch edits, tail truncation, and log deletion without `AUDIT_KEY`, leaving key compromise or full-DB rollback as the bypass paths. |
| R08 big input | 2 | 1 | 2 Low | Type validation rejects invalid inputs and oversized or markup-heavy strings did not crash the UI in testing, with no explicit length cap enforced yet. |
| R09 key loss or leak | 2 | 3 | **6 High** | Separate environment keys and an untracked `.env` reduce accidental exposure, but losing `FERNET_KEY` or `AUDIT_KEY` without isolated backups/rotation impairs decryption or chain checks. |
| R10 network or backup | 1 | 2 | 2 Low | Local desktop deployment avoids network exposure today, while SQLite backup and restore safety relies on host permissions and external recovery procedures. |

PT02 and PT10 are formally accepted risks given the current desktop threat model. For PT09, single-row edits, tail truncation, and log wipes without `AUDIT_KEY` are reliably caught in testing, with full-DB rollback or key compromise remaining the boundary conditions.

## Key handling notes

- Never commit real keys to Git, include them in screenshots, log them in audit trails, or expose them in error messages.
- Keep separate, high-entropy keys for `JWT_SECRET`, `AUDIT_KEY`, and `FERNET_KEY`.
- Restrict OS/file-level read access to `.env` or wherever environment variables are stored.
- Back up `FERNET_KEY` and `AUDIT_KEY` separately from the SQLite database—if you restore a DB backup without the matching keys, encrypted member records can't be decrypted and the audit chain can't be verified.
- Test key rotation and recovery steps on dummy data before running them against live member records.