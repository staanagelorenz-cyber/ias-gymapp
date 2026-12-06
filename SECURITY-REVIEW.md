# Security Review Summary

**Scope:** Local GymApp service layer and Flet UI helpers. Testing used a disposable SQLite
database, fictional demo users, and test-only secrets. No production data or external target was
accessed.

## Remaining findings after December 7 remediation

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | `app/audit.py` | checkpoint verification | A removed checkpoint on a populated log now fails closed. The checkpoint and log still share a database, so restoring an older complete copy of both can bypass rollback detection. | 9/10 |
| 2 | ⚪ LOW | `app/auth.py` | login lockout | Per-account lockout and audit logging do not stop a password spray distributed across many usernames. A global block could deny legitimate users after an attacker-triggered burst. | 10/10 |

## Remediation and validation

- Added an HMAC-signed audit-head checkpoint, updated atomically with appended audit entries. Tail and full-log deletion are detected while the checkpoint is intact.
- Added service-layer validation for malformed record payloads and non-text field values.
- Retained per-account login lockout and failed-attempt auditing. Cross-account spraying remains a documented limitation.
- PT09 remains limited by the checkpoint sharing a database with the audit log; a separately protected or external checkpoint is required against an attacker who can alter both.
- PT02 remains partial for cross-account password spraying; the local Flet service does not provide a trustworthy client IP for source-scoped throttling.
- PT10 oversized-input regression cases pass. The full test suite passed: **142 tests** in both the existing and fresh pinned environments on December 7.

See [test_and_pentest_report.md](./test_and_pentest_report.md) for case-by-case evidence and test scope.
