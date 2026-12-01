# Backend architecture

`app.main` imports `app.services`, which opens the configured SQLite database and applies the
checked-in schema idempotently. Every service operation authenticates a short-lived JWT and then
queries the schema-backed RBAC tables through `app.rbac`. The UI only uses `can()` to decide what
to display; service authorization is the security boundary.

Passwords are bcrypt hashes. New and reset passwords must be at least 12 characters, must not match
the common-password blocklist, and must be no more than 72 UTF-8 bytes because bcrypt has that input
limit. JWTs contain only the user ID (`sub`) plus standard time/session claims. The user is loaded
again for every protected operation, so deactivation invalidates existing tokens. `FERNET_KEY`
encrypts member contact numbers and health notes. `AUDIT_KEY` signs a canonical, append-only HMAC
chain; `verify_audit()` checks both each entry and its predecessor.

## Local configuration

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Set real local secrets in `.env` (do not commit it). `FERNET_KEY` can be generated with
`.venv/bin/python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'`.
The database defaults to `data/gymapp.db`; `GYMAPP_DB_PATH` can point tests at a temporary file.

## Run

```sh
set -a; source .env; set +a
.venv/bin/python -m data.seed_demo
.venv/bin/python -m app.main
.venv/bin/python -m tests.preview
```

Run tests with `.venv/bin/pytest -q`. Database backups and restores use SQLite's online backup API
through `app.db.backup_database()` and `app.db.restore_database()`.
