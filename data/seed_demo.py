"""Create repeatable fictional demo data without deleting existing data.

Run from the repository root after exporting the three real local secrets:
``python -m data.seed_demo``. The generated SQLite file is ignored by Git.
"""

from __future__ import annotations

import os
import sys
from getpass import getpass
from pathlib import Path

from app import audit, db
from app.auth import hash_password
from app.crypto import encrypt


DEMO_USERS = [
    ("admin.ana", "Administrator"),
    ("desk.ben", "Front Desk"),
    ("coach.cris", "Coach"),
    ("coach.faye", "Coach"),
    ("member.dana", "Member"),
    ("audit.eli", "Auditor"),
]


def _user(connection, username: str, password: str, role: str) -> int:
    row = connection.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if row:
        user_id = row["id"]
    else:
        cursor = connection.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, hash_password(password)),
        )
        user_id = int(cursor.lastrowid)
    role_id = connection.execute("SELECT id FROM roles WHERE name = ?", (role,)).fetchone()["id"]
    connection.execute(
        "INSERT OR IGNORE INTO user_roles (user_id, role_id) VALUES (?, ?)", (user_id, role_id)
    )
    return user_id


def _member(connection, user_id, full_name, contact, health, membership):
    row = connection.execute("SELECT id FROM members WHERE full_name = ?", (full_name,)).fetchone()
    if row:
        return row["id"]
    cursor = connection.execute(
        "INSERT INTO members (user_id, full_name, contact_number, health_notes, membership_type) "
        "VALUES (?, ?, ?, ?, ?)",
        (user_id, full_name, encrypt(contact), encrypt(health), membership),
    )
    return int(cursor.lastrowid)


def seed_demo(path=None, *, passwords: dict[str, str] | None = None) -> dict[str, int]:
    """Seed only missing demo rows and return the main IDs."""

    if passwords is None:
        password = os.getenv("GYMAPP_DEMO_PASSWORD")
        if not password:
            raise ValueError("Set GYMAPP_DEMO_PASSWORD or use the interactive seed command.")
        passwords = {username: password for username, _ in DEMO_USERS}
    if set(passwords) != {username for username, _ in DEMO_USERS}:
        raise ValueError("A password is required for each fictional demo user.")

    connection = db.connect(path)
    try:
        db.initialize(connection)
        users = {username: _user(connection, username, passwords[username], role) for username, role in DEMO_USERS}
        dana = _member(connection, users["member.dana"], "Dana Reyes", "09171234567", "Asthma noted", "Monthly")
        alex = _member(connection, None, "Alex Santos", "09179876543", "No known conditions", "Quarterly")
        bea = _member(connection, None, "Bea Cruz", "09175551234", "Knee sensitivity", "Annual")
        if not connection.execute("SELECT 1 FROM payments WHERE member_id = ? AND kind = 'payment'", (dana,)).fetchone():
            connection.execute(
                "INSERT INTO payments (member_id, amount, kind, recorded_by, status) VALUES (?, ?, 'payment', ?, 'recorded')",
                (dana, 1500.00, users["desk.ben"]),
            )
        if not connection.execute("SELECT 1 FROM payments WHERE member_id = ? AND kind = 'refund'", (alex,)).fetchone():
            connection.execute(
                "INSERT INTO payments (member_id, amount, kind, recorded_by, status) VALUES (?, ?, 'refund', ?, 'pending')",
                (alex, 500.00, users["desk.ben"]),
            )
        plans = [
            (dana, users["coach.cris"], "Beginner strength", "Three sessions per week"),
            (alex, users["coach.faye"], "Mobility foundation", "Warm-up and mobility focus"),
            (bea, users["coach.cris"], "Conditioning plan", "Low-impact conditioning"),
        ]
        for member_id, owner_id, title, details in plans:
            if not connection.execute(
                "SELECT 1 FROM plans WHERE member_id = ? AND owner_id = ? AND title = ?",
                (member_id, owner_id, title),
            ).fetchone():
                connection.execute(
                    "INSERT INTO plans (member_id, owner_id, title, details) VALUES (?, ?, ?, ?)",
                    (member_id, owner_id, title, details),
                )
        connection.commit()
        if not connection.execute("SELECT 1 FROM audit_log LIMIT 1").fetchone():
            audit.log_event(connection, users["admin.ana"], "SEED", "demo-data", "OK", "fictional demo records")
        return {"admin_id": users["admin.ana"], "member_id": dana}
    finally:
        connection.close()


def main() -> int:
    if not all(os.getenv(name) for name in ("JWT_SECRET", "AUDIT_KEY", "FERNET_KEY")):
        print("Set JWT_SECRET, AUDIT_KEY, and FERNET_KEY before seeding.", file=sys.stderr)
        return 2
    if not os.getenv("GYMAPP_DEMO_PASSWORD"):
        if not sys.stdin.isatty():
            print("Set GYMAPP_DEMO_PASSWORD for non-interactive seeding.", file=sys.stderr)
            return 2
        os.environ["GYMAPP_DEMO_PASSWORD"] = getpass("Password for fictional demo accounts: ")
    print(seed_demo())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
