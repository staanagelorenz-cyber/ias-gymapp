# Security Review Summary

**Scope:** Local GymApp service layer and Flet UI helpers. Testing used a disposable SQLite
database, fictional demo users, and test-only secrets. No production data or external target was
accessed.

## Remaining findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | `app/audit.py` | 126-131 | If the audit checkpoint is missing, verification bootstraps it from the current log. The checkpoint and log share a database, so deleting or altering both can bypass truncation detection. | 9/10 |
| 2 | ⚪ LOW | `app/auth.py` | 71-97 | Per-account lockout and audit logging do not stop a password spray distributed across many usernames. The attempted global throttle was removed because it could block valid users after a burst. | 10/10 |

## Remediation and validation

- Added an HMAC-signed audit-head checkpoint, updated atomically with appended audit entries. Tail and full-log deletion are detected while the checkpoint is intact.
- Added service-layer validation for malformed record payloads and non-text field values.
- Retained per-account login lockout and failed-attempt auditing without applying an app-wide login block.
- PT09 remains limited by the checkpoint sharing a database with the audit log; a separately protected or external checkpoint is required against an attacker who can alter both.
- PT02 remains partial for cross-account password spraying; the local Flet service does not provide a trustworthy client IP for source-scoped throttling.
- PT10 malformed-input regression cases pass. The full test suite passed: **48 passed**.

See [test_and_pentest_report.md](./test_and_pentest_report.md) for case-by-case evidence and test scope.
