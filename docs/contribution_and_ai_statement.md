# Contribution and AI Statement

Team **batag**: Gelorenz D. Sta. Ana and Renz Angelo S. Priela. Project: AWXCEND Gym Access (Track B2). The final commit of the submitted documents is the one tagged `ias-final`.

## 1. Team contributions

### Gelorenz D. Sta. Ana

I built the Flet interface and the RBAC layer, wrote the RBAC tests (`tests/test_rbac.py`), ran the scans and the penetration test, and edited and finalised the security documents. AI drafted or helped draft some documents and Copilot co-authored one commit (`415310b`); both are declared in section 2. Teammate-owned backend and recovery work is not claimed here.

#### Flet interface work — November 13

- Built the sign-in and signed-in navigation screens in `app/ui/login.py` and
  `app/ui/shell.py`.
- Added member, payment, and training-plan screens in `app/ui/records.py`, user administration in
  `app/ui/users.py`, and audit viewing/verification in `app/ui/audit.py`.
- Added shared UI behavior in `app/ui/common.py`: service errors become short user-facing messages,
  permissions determine which sections are shown, and sensitive account actions ask for the current
  password again.
- The UI permission helper controls visibility only; authorization is enforced again in the
  service/RBAC layer.
- Logout continues locally even if the session token is already dead. This is the behavior reviewed
  for Bandit B110.

Commits: `51b1355` (Flet screens), `8c4c1f8` (session, dialog and error handling fixes).

#### RBAC implementation and integration — November 28–29

- Added schema-backed permission checking in `app/rbac.py`, including active-user enforcement,
  `roles_for_user`, `identity`, and a plain `require(connection, user_id, permission)`.
- Added explicit plan read/edit and refund-approval checks.
- Fixed the inactive-user ownership bypass, separated plan read permission from edit permission,
  removed the nonexistent `plan:read_any` check, and resolved the add/add merge conflict with the
  teammate's adapter.
- The resulting rules require Members to read only their own plans; allow Coaches to edit only
  plans they own unless granted `plan:update_any`; and prevent a refund's recorder from approving
  it. Only pending refunds can be approved.
- Tests cover the role matrix and each special rule in [`tests/test_rbac.py`](../tests/test_rbac.py).

Commits: `cd04b3a`, `ed2f557` (RBAC checks, ownership rule and refund separation of duties), `587d5f4` (RBAC tests), `204a431` (dev log).

#### Security testing and documentation — November 30

- Added or extended direct service-layer security regression tests for injection-shaped inputs,
  unauthenticated service calls, token tampering, role changes, sensitive data at rest, audit
  truncation, cross-account login failures, and malformed/oversized inputs.
- Ran the Bandit scan and reviewed six B608 reports as fixed-column/parameterized SQL and B110 as
  necessary logout cleanup behavior.
- Updated the pinned `cryptography` and `pytest` dependencies after pip-audit findings; the fresh
  scan reported no known vulnerabilities.
- Recorded the PT01–PT10 outcomes, the partial PT02 result, and the PT09 same-database checkpoint
  limitation in [`test_and_pentest_report.md`](./test_and_pentest_report.md).
- Edited and finalised separate project documents for security design, G1–G8 evidence, STRIDE/risk analysis, and
  policy/compliance notes, with AI drafting help as declared in section 2. PT02 password spraying and PT10 text length are documented as accepted
  risks for this local build.

Commits: `415310b` (audit checkpoint, input validation, `tests/test_security_controls.py`, `SECURITY-REVIEW.md` and the first pen test report; **co-authored by Copilot, see section 2**), `0f9bd47` (bandit and pip-audit reports, pinned dependencies), `93f832e` and `27dad2a` (pen test report and threat model).

#### Verification

- `tests/test_rbac.py`: the complete 80-case role-permission matrix plus 18 focused cases.
- Full pytest suite: 126 passed; saved output is [`pytest_output.txt`](./pytest_output.txt).
- Latest pip-audit result: no known vulnerabilities.
- Evidence and current limitations are cross-referenced from the
  [pentest report](./test_and_pentest_report.md).

### Renz Angelo S. Priela

Renz built the backend: the database schema, the database and backup utilities, authentication and encryption, audit logging, the service layer, the demo data and the backend tests. He also wrote the recovery document and the password policy fix. His name also appears as "Renz Angelo Priela" on merge commits.

- Schema and database: `c2018ff`, `1dfe61e`, `38573be`.
- Authentication and encryption: `b492bf9`, `9f89cea` (bcrypt password policy).
- Audit logging and RBAC adapter: `43b9c95`.
- Service layer: `fc17817`, `0940367`.
- Demo data and backend tests: `1428563`, `d2a6e70`.
- Documentation and recovery: `0c64d69`, `43e243a`, `918b01f`, and the dev log entries `45cce6a`, `e92cc19`, `7bffca1`.
- Dependency fix: `e1d461b`.

Commits made as `gelobizzy` are merge commits of pull requests.

## 2. AI use statement

### Gelorenz D. Sta. Ana

I used four AI tools. I am responsible for the content I submit.

| Tool | What it did | Where |
|---|---|---|
| **Claude Code** (in VS Code) | Explained concepts and error messages, reviewed my code and documents and pointed out mistakes, suggested test cases, wrote the recording script, and gave me checklists and timelines of what I had done, which I used when writing my dev log entries. | Throughout the project |
| **GitHub Copilot** | Co-authored commit `415310b`. While I was only asking for help with debugging and advice, i forgot to put rules and I committed them by mistake. The commit contains the signed audit checkpoint in `app/audit.py`, the input-type checks in `app/services.py`, the `audit_checkpoint` table in `data/schema.sql`, `tests/test_security_controls.py`, `SECURITY-REVIEW.md` and the first version of the pen test report. Neither of us reviewed it when it was committed. I have since studied the checkpoint code and can explain it. | `415310b` |
| **Claude (separate chat)** | Used for brainstorming. It also helped draft some documents from my answers and the code, fact-checked documents against the code and tests, and explained concepts. It looked up the Data Privacy Act, the NPC breach rules and the OWASP risk names. | See the list below |
| **Gemini** | Rephrased text and fixed my grammar in a more formal style. It also introduced some wrong wording and facts, which I found and corrected, and I restored links it removed. | Several documents |

Documents that AI drafted or helped draft (I then edited and corrected them, and I use AI to review and advise on the rest of my work):

- `docs/threat_model_and_risks.md`: assets table, data flow diagram, STRIDE per boundary, and the likelihood, impact and score table.
- `docs/security_design.md`: the requirements, CIA and OWASP table, the data classification, and the reasons for each role's permissions.
- `docs/rbac_gate_check.md`: the G1, G3 and G5 to G8 wording.
- `docs/policy_and_compliance.md`: drafted from my answers about our gym's purposes, retention, breach steps and key handling.
- `README.md`: drafted, with the track and problem confirmed by me.
- `docs/test_and_pentest_report.md`: the structure of the PT results and the peer results table.

What AI did not produce: the test results, the bandit and pip-audit outputs and the pen test evidence come from running the tests and tools (`docs/pytest_output.txt`, `security/`). The decisions in the policy, such as the 7-day removal of contact numbers and health notes and the keys being held by the people who run the app, are ours.



### Renz Angelo S. Priela

I used two AI tools. I am responsible for the code and content I submit.

| Tool | What it did | Where |
|---|---|---|
| **ChatGPT** | Explained token handling, record ownership, separation of duties, the HMAC audit chain, and encryption so I could understand the security concepts and decisions used in the backend. | Backend design and implementation discussions |
| **Codex** | Reviewed backend code I had written, pointed out possible weaknesses, explained why they mattered, and suggested fixes for me to consider and apply. I reviewed and tested the resulting changes. | Backend code review and security fixes |
| **Codex** | Helped generate the fictional demo seed-data implementation for test users and gym records. I reviewed the data and seeding behavior to keep it fictional and repeatable. | `data/seed_demo.py` |
