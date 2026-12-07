# Security Policy and Compliance

## 1. Purpose and scope

This policy sets out how AWXCEND Gym Access protects the personal data of gym members and the staff who use the system. It covers the Flet desktop app, the Python service layer, the SQLite database, the backups and the secret keys. It is written against the Philippine Data Privacy Act of 2012 (Republic Act 10173) and the National Privacy Commission (NPC) breach rules. It is a student project policy, not a legal certification.

## 2. Roles and responsibilities

| Who | Responsibility |
|---|---|
| **Backend owner (Renz)** | Holds the backend and the server. Receives every incident report, leads the breach response and decides when to notify the NPC and members. |
| **People who run the app on the machine** | They hold the three secret keys and the backups. This is separate from the in-app Administrator role, which cannot read the keys. |
| **Administrator (in-app role)** | Creates and deactivates accounts, assigns roles and approves refunds. Cannot read the audit log. |
| **Front Desk** | Signs members up, records payments and updates member details. |
| **Coach** | Reads member health notes to plan safe workouts and manages workout plans. |
| **Member** | Sees their own plan and payments only. |
| **Auditor** | Reviews the audit log every month. Read-only. |

The full permission matrix and the reason for each permission are in [`security_design.md`](./security_design.md).

## 3. Data Privacy Act compliance

The Act allows personal data to be processed only if the processing follows three principles: transparency, legitimate purpose and proportionality.

| Principle or right | What it means | How the gym and the app meet it |
|---|---|---|
| **Transparency** | Members know what is collected, why and how it is used. | Members are told to read the privacy notice and terms of use at sign-up, which explain why the data is collected. The app itself does not show the notice or record consent (see section 10). |
| **Legitimate purpose** | Data is collected only for a declared, lawful purpose. | Contact number: to reach the member if anything happens. Health notes: to check whether the member has health issues before training. Payments: to keep track of the member's monthly payment. |
| **Proportionality** | Only the data that is needed is collected. | The app stores only name, membership type, contact number, health notes and payment records. Nothing else about the member is collected. |
| **Confidentiality and security** | Data is protected from unauthorised access. | Contact numbers and health notes are Fernet-encrypted and masked from roles without `member:read_sensitive`. Access is role-based and checked in the service layer. |
| **Right to be informed** | Members can learn how their data is used. | Privacy notice at sign-up. |
| **Right to access and correct** | Members can see and correct their data. | Members ask the front desk, which can view and update member records. |
| **Right to erasure or blocking** | Members can have their data removed. | The contact number and health notes of members who leave are cleared within 7 days. Payment records are kept for accounting (section 7). |
| **Rights to object, data portability, damages and to complain to the NPC** | Other rights under the Act. | Handled by request to the backend owner. Not automated in the app. |

Health notes are sensitive personal information under the Act, so they get the strongest protection and any breach involving them must be notified (section 9).

## 4. Data classification

| Level | Data | Handling |
|---|---|---|
| **Restricted** | `health_notes`, `contact_number` (Fernet-encrypted); password hashes; JWT, audit and Fernet keys | Encrypted or kept outside the database. Readable only by roles with `member:read_sensitive`. Keys never in source code, logs or chat. |
| **Confidential** | Names, usernames, membership type, payments, plans | Role-based access only. |
| **Internal** | IDs, status flags, timestamps, role and permission tables | Not shown to members. The role tables are integrity-critical. |
| **Integrity-critical** | Audit log and audit checkpoint | Append-only, HMAC-chained. Read only by the Auditor. |

Every field is classified in [`security_design.md`](./security_design.md).

## 5. Access control

- Authorisation is enforced in the service layer. Hiding a button or screen is not authorisation.
- Every service call needs a valid token and the right permission. The default is deny.
- Accounts are created by an Administrator only. There is no self-signup.
- An account that is no longer suitable is deactivated. It loses access on its next request.
- Sample demo accounts are for a local test environment only.

## 6. Passwords, sessions and keys

- Passwords are hashed with bcrypt. They must be at least 12 characters, no more than 72 UTF-8 bytes and not on the common-password list.
- After 5 failed logins an account is locked for 15 minutes. Login errors are generic.
- Sessions are JWTs that last 15 minutes. Logout revocations are kept in memory and are lost on restart.
- The three keys (JWT, audit and Fernet) are separate environment variables, held by the people who run the app on the machine and kept on the server side only.
- Database backups are kept on a physical USB drive. Key backups must be stored separately from the database backups, because a restored database cannot be decrypted without the matching Fernet key.

## 7. Data retention and deletion

Member data is kept while the member is active. When a member leaves, their contact number and health notes are removed within 7 days. Payment records are kept because the gym needs them for accounting, and the app does not allow a member with payment history to be deleted.

The removal is manual and is not automated. The member's contact number and health notes are cleared through the member update screen, which the audit log records, and the backend owner checks that it was done. No role holds `member:delete`.

## 8. Logging and monitoring

- Every service action is written to the audit log with who did it, what, to which record and whether it succeeded. Failed logins are included.
- Each entry is HMAC-signed and chained to the previous one, and a signed checkpoint records the last entry, so edits, tail truncation and full deletion are detected.
- **The Auditor reviews the audit log every month**, using the audit screen, which verifies the chain and checkpoint. The review looks at failed logins, role changes, refund approvals and deletions.
- Limitations: nobody watches the log in real time and there are no automatic alerts. The checkpoint lives in the same database, so a stolen `AUDIT_KEY` or an older full copy of the database would bypass the check (see R07 in [`threat_model_and_risks.md`](./threat_model_and_risks.md)).

## 9. Breach and incident procedure

Under the Data Privacy Act and NPC Circular 16-03, the NPC and the affected members must be notified within **72 hours** of knowing, or reasonably believing, that a breach requiring notification has occurred. Notification is required when sensitive personal information, or information that could enable identity fraud, is involved. Health notes and login data are both that kind of data.

1. **Report.** Anyone who suspects a breach tells the backend owner immediately.
2. **Contain.** The backend owner takes the app offline, disables affected accounts and changes any key that may be exposed.
3. **Assess.** Check whether the database was tampered with by running the audit verification and comparing against the USB backup. Work out which members and which data are affected.
4. **Notify.** Within 72 hours, notify the NPC and notify the members whose data was in the database. The report states what happened, the effects and the remedial action taken. Notification is made on the information available, even if the full extent is not yet known.
5. **Recover.** Restore from a validated backup, with the matching keys. See [`bia_and_recovery.md`](./bia_and_recovery.md).
6. **Review.** Write up the incident, update the risk register and fix the cause.

## 10. Known gaps and accepted risks

- Per-account lockout exists, but cross-account password spraying remains possible (PT02). Input length limits are enforced in the service layer (PT10).
- The audit checkpoint is in the same database as the log (PT09, R07).
- The database file is not encrypted at rest, so host access controls matter (R06).
- Keys have no automated rotation or backup process (R09).
- The privacy notice and consent are handled outside the app. The app does not display the notice or record consent.
- Clearing a leaving member's contact number and health notes is manual, and their name and payment records are kept for accounting (section 7).
- No TLS. The app must not be exposed to a network without a security review (R10).

Details and scores are in [`threat_model_and_risks.md`](./threat_model_and_risks.md). Review this policy before any network deployment and after major changes to data or authentication.

## 11. Sources

- Republic Act No. 10173, Data Privacy Act of 2012: https://www.privacy.gov.ph/data-privacy-act/
- Implementing Rules and Regulations of RA 10173: https://privacy.gov.ph/wp-content/uploads/2023/06/IRR_RA-10173-as-amended.pdf
- NPC Circular 16-03, Personal Data Breach Management: https://privacy.gov.ph/?p=553
