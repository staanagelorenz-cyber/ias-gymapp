# Business Impact Analysis and Recovery

## Purpose and scope

This document defines the recovery priorities for the Secure Access Control System Prototype and
documents the tested SQLite backup and restore procedure. The system is a small gym management
prototype using fictional data. The targets below are operational goals for this academic project,
not a claim that a production service already has automated failover.

The database contains account identities, role assignments, member records, payments, training
plans, and the tamper-evident audit log. Member contact numbers and health notes are encrypted in
the database, while passwords, JWTs, Fernet keys, and HMAC keys are kept outside the database.

## Critical functions and impact

| Critical function | Business impact if unavailable or corrupted | Maximum tolerable downtime | Target RTO | Target RPO | Main dependencies |
| --- | --- | ---: | ---: | ---: | --- |
| Authentication, account administration, and RBAC | Users cannot sign in or administrators cannot safely manage access. A corrupted role assignment could grant or deny access incorrectly. | 4 hours | 1 hour | 24 hours | `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `JWT_SECRET` |
| Member, payment, and training-plan operations | Staff cannot serve members, record payments/refunds, or maintain plans. Lost payment records can cause reconciliation work. | 8 hours | 2 hours | 24 hours | `members`, `payments`, `plans`, Fernet key, application code |
| Audit evidence and integrity verification | The team cannot demonstrate who performed security-sensitive actions or prove whether records were tampered with. | 4 hours | 1 hour | 24 hours | `audit_log`, `AUDIT_KEY`, application code |

### Definitions

- **Maximum tolerable downtime (MTD):** the longest period a function may be unavailable before
  the impact becomes unacceptable for this prototype.
- **Recovery time objective (RTO):** the target time to restore the function after recovery work
  begins.
- **Recovery point objective (RPO):** the maximum acceptable amount of recent data that may be lost.

The 24-hour RPO is a deliberately conservative prototype target because this repository provides an
online backup function but does not include an automatic scheduler or remote backup service. A
production deployment should reduce the RPO for payments and audit evidence after measuring the
transaction rate and adding protected off-host backup storage.

## Backup method and schedule

`app.db.backup_database(source, destination)` uses SQLite's supported online `backup()` API. It
does not blindly copy the live database file. The destination directory is created when needed,
and both connections are closed in `finally` blocks.

The operational schedule for this prototype is:

1. Create a backup after the final daily transaction, recommended at 23:00 Asia/Manila.
2. Create an additional backup immediately before schema changes, restores, or other maintenance.
3. Keep at least seven daily backups and one weekly backup outside the active database directory.
4. Restrict backup-file access to the recovery operator. A backup contains password hashes and
   encrypted member values even though it does not contain the encryption or HMAC keys.
5. Test one recent backup by restoring it to a separate file at least once per week during project
   maintenance. Do not test by overwriting the live database.

This schedule is a documented operator procedure; no cron job or background scheduler is claimed as
part of the application. The database and `.env` files remain ignored by Git, and real secrets must
be transferred through the protected local environment rather than committed with a backup.

Example backup call from the repository root:

```sh
set -a; source .env; set +a
.venv/bin/python -c 'from app.db import backup_database; backup_database("data/gymapp.db", "backups/gymapp-latest.db")'
```

## Recovery procedure

1. Stop application access and preserve the current database file. If it may contain corruption,
   do not overwrite it.
2. Identify the newest backup that is before the suspected corruption or accidental change. Record
   the backup filename, timestamp, and reason for recovery.
3. Copy or restore into a separate destination first, using
   `app.db.restore_database(backup, destination)`. For example:

   ```sh
   .venv/bin/python -c 'from app.db import restore_database; restore_database("backups/gymapp-latest.db", "data/gymapp.restored.db")'
   ```

4. Validate the restored database before making it active: open it with `app.db.connect()`, confirm
   `PRAGMA foreign_keys` is enabled, compare expected table row counts, run the application tests,
   and run the audit-chain verification with the protected `AUDIT_KEY`.
5. Confirm that the matching `FERNET_KEY`, `JWT_SECRET`, and `AUDIT_KEY` are available from the
   protected environment. Restoring the database without the original Fernet key would leave the
   encrypted member fields unavailable, and restoring without the original audit key would prevent
   HMAC verification.
6. After validation, place the restored database at the configured `GYMAPP_DB_PATH` during a
   maintenance window, restart the application, and perform a sign-in and read-only smoke test.
7. Record the incident, selected backup, validation results, data-loss estimate, and any actions
   needed to reconcile transactions created after the backup. Keep the original file until the
   recovery has been accepted.

## Restore test evidence

On December 2, 2026, I tested the procedure against the local fictional demo database. The source
was backed up with `backup_database()` and restored to a separate temporary SQLite file with
`restore_database()`. The validation digest was a SHA-256 hash of canonical JSON rows from the nine
application tables, ordered by `rowid`; it is a content comparison, not a raw SQLite file hash.

| Table | Source rows | Restored rows |
| --- | ---: | ---: |
| `users` | 6 | 6 |
| `roles` | 5 | 5 |
| `permissions` | 16 | 16 |
| `user_roles` | 6 | 6 |
| `role_permissions` | 21 | 21 |
| `members` | 3 | 3 |
| `payments` | 2 | 2 |
| `plans` | 3 | 3 |
| `audit_log` | 2 | 2 |

```text
source_hash   = 2f8555f7d7039ad3f9aeedcf32164d25c738bd37c31d32cc693a8ac0120721c5
restored_hash = 2f8555f7d7039ad3f9aeedcf32164d25c738bd37c31d32cc693a8ac0120721c5
match         = True
```

The focused automated check also passed:

```text
tests/test_backend.py -k online_backup: 1 passed, 7 deselected
```

The test demonstrates that the backup and restore preserve the current data. It does not prove
that a future backup is uncorrupted, that an external disk is available, or that the stated RTO/RPO
will be achieved without an operational scheduler and protected backup storage.

## Recovery limitations and next steps

- Backups are local files unless an operator moves them to protected separate storage; local disk
  loss is therefore outside the tested recovery scenario.
- There is no automatic backup scheduler, backup encryption wrapper, retention job, or alerting in
  this prototype.
- The database backup does not include `.env` secrets. Secret rotation, escrow, and access review
  must be handled separately and securely.
- A production deployment should perform timed restore drills, use off-host encrypted backups,
  monitor backup freshness, and set a shorter RPO for payments and audit records.
