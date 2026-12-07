# RBAC and Security Gate Check (G1–G8)

Evidence of and testing for implementation is included. However, gates are not used as a general deployment and/or readiness indicator.

Gate | Requirement | Implementation evidence | Test / outcome | Outcome
--- | --- | --- | --- | ---
G1 | Password | Passwords use bcrypt hashing, and `validate_password` throws a `ValueError` if a password is under 12 characters, over 72 UTF-8 bytes (the bcrypt limit), or on the common-password list. | Tests cover the 72-byte and common-password checks in [`test_password_policy_blocks_common_passwords_and_bcrypt_overflow`](../tests/test_backend.py), login and lockout in [`test_login_lockout_and_generic_failures`](../tests/test_backend.py), and UI form/dialog handling on rejected new users in [`test_a_rejected_new_user_keeps_the_dialog_and_what_was_typed`](../tests/test_ui_screens.py). | Pass
G2 | Secure login and defence against spray | Generic login errors, 5-failure per-account lockout for 15 minutes, and failed-attempt audit logging. | [`test_login_lockout_and_generic_failures`](../tests/test_backend.py) and [`test_cross_account_failures_do_not_block_valid_logins`](../tests/test_security_controls.py). | Limited: one guess per known account can still bypass the per-account lockout.
G3 | Token and session | Tokens (JWTs) last 15 minutes by default. On every protected call the server reloads the user and rejects the request if the account is no longer active, and permissions are re-checked each time. On logout the token goes into an in-memory revoked list. | [`test_jwt_and_deactivation_invalidate_session`](../tests/test_backend.py); [`test_tampered_none_and_expired_tokens_are_rejected`](../tests/test_security_controls.py); and [`test_removing_a_role_denies_existing_token`](../tests/test_security_controls.py). | Pass. Logout revocations are lost when the app restarts (accepted limitation, see R05 in the risk register).
G4 | Data based role and permission model | Tables are provided for roles, permissions, user_roles and role_permissions. There are five roles and eighteen permissions. | `test_permission_matrix` in [`tests/test_rbac.py`](../tests/test_rbac.py) checks one demo user per role against every permission in the seeded database; each row is an expected allow or deny. | Pass
G5 | Back-end authorisation | `app/services.py::_authorized` checks authorization first and then runs `rbac.require`, while the UI's `can()` method is only for showing/hiding UI elements and doesn't enforce permissions. | [`test_front_desk_cannot_call_administrator_service`](../tests/test_security_controls.py) confirms this and logs that direct calls to admin services by non-admins are blocked. | Pass
G6 | Admin protection | Sensitive admin actions (changing roles, activating or deactivating users, resetting passwords) require the Administrator to re-enter their own password. The last active Administrator cannot be deactivated or lose the Administrator role, and nobody can change their own roles. | [`test_refund_workflow_separation_of_duties`](../tests/test_backend.py) also asserts the last-Administrator and own-role rules. | Pass
G7 | Audit and traceability | Each audit entry is signed with HMAC-SHA256 and includes the hash of the previous entry, so editing or removing a row breaks the chain. A signed checkpoint stores the last entry's id and hash, and it is updated in the same database transaction as each new entry. | [`test_audit_tampering_and_missing_entry_detection`](../tests/test_backend.py) and [`test_audit_checkpoint_detects_tail_and_full_log_deletion`](../tests/test_security_controls.py). | Pass. Edits, tail truncation and full-log deletion are detected. Limitation: the checkpoint is in the same database, so a stolen `AUDIT_KEY` or an older full copy of the database would bypass it (R07).
G8 | Auto-test | Each of the 18 permissions is checked against each of the 5 roles (90 cases), including negative grants. | [`tests/test_rbac.py`](../tests/test_rbac.py) contains the matrix and record-scope scenarios. The full suite passed: 142 tests; see [`pytest_output.txt`](./pytest_output.txt). | Pass

## Additional scan evidence

- Bandit command and disposition of seven B608 and one B110 findings:
  [`test_and_pentest_report.md`](./test_and_pentest_report.md) and
  [`../security/bandit_report.txt`](../security/bandit_report.txt).
- Dependency audit found no known vulnerabilities after the pinned upgrades:
  [`../security/pip_audit.txt`](../security/pip_audit.txt).
- Residual PT02 and PT09 risks are listed in
  [`threat_model_and_risks.md`](./threat_model_and_risks.md).
