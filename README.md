# AWXCEND Gym Access

AWXCEND Gym Access is a desktop app for running a gym: it manages members, payments and workout plans, with role-based access control, encrypted member data and a tamper-evident audit log. It is written in Python with a Flet interface and a SQLite database.

## Track

**Track B2: a new, dedicated access control app built for IAS.**

## Problem and SDG

**Problem.** A gym holds members' contact numbers, health notes and payment records, but small gyms often have no access control, no record of who did what, and no way to tell if records were changed. Staff can see more than their job needs, and one person can record and approve their own refund.

**SDG 16: Peace, Justice and Strong Institutions.** Accountable, auditable access to personal data builds trust in an institution. In this app every action is tied to a person and written to an audit log that shows when it has been altered, so members can trust the gym with their data and misuse can be proven.

## Features

- Five roles with their own menus: Administrator, Front Desk, Coach, Member and Auditor.
- Default-deny permission checks in the service layer, backed by role and permission tables.
- bcrypt password hashing, account lockout, visible sign-in cooldown feedback, and short-lived HS256 session tokens.
- Member contact numbers and health notes encrypted with Fernet and masked from roles that do not need them.
- Refunds that must be approved by a different person from the one who recorded them.
- An HMAC-chained audit log with a signed checkpoint that detects edits and deletions.
- SQLite database with fictional demo data.

## Roles

| Role | What they can do |
|---|---|
| **Administrator** | Create and deactivate users, assign roles, view members and payments, approve refunds |
| **Front Desk** | Create, view and update members; record and view payments; correct or withdraw their own pending refunds |
| **Coach** | View members including health notes; create and manage their own workout plans |
| **Member** | View their own plan and payments |
| **Auditor** | Read-only view of members, payments, plans and the audit log |

The full permission matrix and the reason for each permission are in [`docs/security_design.md`](docs/security_design.md).

## Requirements

Tested on Python 3.14.

Windows PowerShell, macOS or Linux.

Install the pinned libraries in `requirements.txt`.

## Run locally (Windows PowerShell)

From the repository root, create a virtual environment and install dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
```

Set secrets in the current PowerShell session and run the app from that same window. Generate independent values and keep them private:

```powershell
$env:JWT_SECRET = py -c "import secrets; print(secrets.token_urlsafe(32))"
$env:AUDIT_KEY = py -c "import secrets; print(secrets.token_urlsafe(32))"
$env:FERNET_KEY = py -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
$env:GYMAPP_DB_PATH = "data\gymapp.db"
```

Environment variables are used to retrieve confidential data. The `.env.example` file is an example only and is not loaded automatically. Never save or display real secrets.

The database file and its schema are created automatically the first time the app or the seed script runs. Create fictional demo records, then start the application:

```powershell
py -m data.seed_demo
py -m app.main
```

The seed command asks for a password for the fictional demo accounts. For unattended local setup, set `GYMAPP_DEMO_PASSWORD` temporarily in the process environment before running it. Do not commit or print that value. New keys cannot decrypt data created with old keys; preserve the keys used with a database backup.

To preview the interface with in-memory fake services instead of the real backend:

```powershell
py -m tests.preview
```

## Run locally (macOS Terminal)

Open Terminal in the repository root. Check that `python3` is Python 3.14, the version tested for this project. If your Python 3.14 command is `python3.14`, use that name in the virtual-environment command:

```sh
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

In the same Terminal window, generate three independent secrets and set the database path. The commands assign the secrets without printing them:

```sh
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export AUDIT_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export FERNET_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
export GYMAPP_DB_PATH="data/gymapp.db"
```

Seed fictional demo data, then start the desktop app. Enter a shared demo-account password when prompted:

```sh
python -m data.seed_demo
python -m app.main
```

For a UI preview using fake services, run `python -m tests.preview` instead of starting the real app. Keep the same three secret values for later runs with this database; generating new keys will prevent decryption and audit verification. The `.env.example` file is only a template and is not loaded automatically.

## If an existing demo database rejects sign-in

The seed command keeps existing users and does not reset their passwords. An older database may also have audit entries but no signed checkpoint; the current app refuses to append login events in that state. Keep the old database for inspection. To start a fresh fictional demo, stop the app, choose a database filename that does not already exist, and run the seed and app again in the same terminal with the three secret variables set.

On macOS Terminal:

```sh
export GYMAPP_DB_PATH="data/gymapp-fresh.db"
python -m data.seed_demo
python -m app.main
```

On Windows PowerShell:

```powershell
$env:GYMAPP_DB_PATH = "data\gymapp-fresh.db"
py -m data.seed_demo
py -m app.main
```

## Demo accounts

These accounts are created by `data/seed_demo.py` for local testing only. The seed command asks for their shared password; no usable demo password is stored in application source.

| Username | Role |
|---|---|
| `admin.ana` | Administrator |
| `desk.ben` | Front Desk |
| `coach.cris` | Coach |
| `coach.faye` | Coach |
| `member.dana` | Member |
| `audit.eli` | Auditor |

## Tests and security evidence

Run the test suite (the full run takes several minutes):

```powershell
py -m pytest -q
```

On macOS, with the virtual environment active, run `python -m pytest -q`.

Run the security scans (install them first with `py -m pip install bandit pip-audit`):

```powershell
bandit -r . -x .\tests,.\.venv -f txt -o security\bandit_report.txt
pip-audit -r requirements.txt
```

The security and authorization reports and supporting evidence are in:

- [Penetration test report](docs/test_and_pentest_report.md)
- [Security design](docs/security_design.md)
- [RBAC gate check](docs/rbac_gate_check.md)
- [Threat model and risk register](docs/threat_model_and_risks.md)
- [Security policy and compliance](docs/policy_and_compliance.md)
- [Business impact and recovery](docs/bia_and_recovery.md)
- [Development log](docs/dev_log.md)
- [Contribution and AI statement](docs/contribution_and_ai_statement.md)
- [Final requirements audit](docs/final_requirements_audit.md)

## Demo Video

Unlisted YouTube demonstration video: [https://youtu.be/HePwFcNrdHE](https://youtu.be/HePwFcNrdHE)

## Known limitations

- No TLS. It is a local desktop app and must not be exposed to a network without a security review.
- Known accounts have per-account lockout. Password spraying across many usernames remains possible (PT02).
- The sign-in screen counts failures in the current window; earlier attempts on the account may already have triggered a lock.
- The audit checkpoint is stored in the same database as the log, so a stolen `AUDIT_KEY` or an older full copy of the database would bypass tamper detection (PT09).
- The SQLite file is not encrypted at rest. Only contact numbers and health notes are.
- Logout revocations are kept in memory and are lost when the app restarts.
- The app does not show a privacy notice or record consent.
- Member deletion is not available in the app. Clearing a leaving member's personal details is done manually.
- The peer penetration test evidence still needs to be supplied by the team.

See [`docs/threat_model_and_risks.md`](docs/threat_model_and_risks.md) for the full risk register.

## Sources

What we used from each source:

- Republic Act No. 10173, Data Privacy Act of 2012 (https://www.privacy.gov.ph/data-privacy-act/): the three principles and the data subject rights used in the policy.
- NPC Circular 16-03, Personal Data Breach Management (https://privacy.gov.ph/?p=553): the 72-hour breach notification rule used in the breach procedure.
- OWASP Top 10:2021 (https://owasp.org/Top10/2021/): the risk names used in the security design mapping.
- bcrypt (https://pypi.org/project/bcrypt/): password hashing.
- cryptography, Fernet (https://cryptography.io/en/latest/fernet/): encryption of contact numbers and health notes.
- PyJWT (https://pyjwt.readthedocs.io/): session tokens.
- Flet (https://flet.dev/): the desktop interface.
- Bandit and pip-audit: the static code scan and dependency scan reported in the pen test report.
- AI tools used on this project are described in [`docs/contribution_and_ai_statement.md`](docs/contribution_and_ai_statement.md).
