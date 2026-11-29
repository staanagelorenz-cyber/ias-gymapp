"""Append-only HMAC-chained audit log operations."""

from __future__ import annotations

from collections.abc import Mapping

from app.crypto import canonical_json, hmac_sha256, verify_hmac


GENESIS = "GENESIS"


def _payload(row: Mapping[str, object]) -> str:
    return canonical_json(
        {
            "stamp": row["stamp"],
            "actor_id": row["actor_id"],
            "action": row["action"],
            "target": row["target"],
            "outcome": row["outcome"],
            "details": row["details"],
            "prev_hash": row["prev_hash"],
        }
    )


def log_event(
    connection,
    actor_id: int | None,
    action: str,
    target: str,
    outcome: str,
    details: str | None = None,
) -> int:
    """Append one event; the caller supplies only safe, non-secret details."""

    if outcome not in {"OK", "FAIL"}:
        raise ValueError("Audit outcome must be OK or FAIL.")
    previous = connection.execute(
        "SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1"
    ).fetchone()
    prev_hash = previous["entry_hash"] if previous else GENESIS
    stamp = connection.execute("SELECT CURRENT_TIMESTAMP").fetchone()[0]
    row = {
        "stamp": stamp,
        "actor_id": actor_id,
        "action": action,
        "target": target,
        "outcome": outcome,
        "details": details,
        "prev_hash": prev_hash,
    }
    entry_hash = hmac_sha256(_payload(row))
    cursor = connection.execute(
        "INSERT INTO audit_log "
        "(stamp, actor_id, action, target, outcome, details, prev_hash, entry_hash) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (stamp, actor_id, action, target, outcome, details, prev_hash, entry_hash),
    )
    connection.commit()
    return int(cursor.lastrowid)


def verify_chain(connection) -> tuple[bool, int | None]:
    """Return ``(intact, first_bad_id)`` for the ordered chain."""

    rows = connection.execute(
        "SELECT id, stamp, actor_id, action, target, outcome, details, prev_hash, entry_hash "
        "FROM audit_log ORDER BY id"
    ).fetchall()
    expected_id = 1 if rows else None
    previous_hash = GENESIS
    for row in rows:
        if expected_id is not None and row["id"] != expected_id:
            return False, expected_id
        if row["prev_hash"] != previous_hash or not verify_hmac(_payload(row), row["entry_hash"]):
            return False, row["id"]
        previous_hash = row["entry_hash"]
        expected_id = row["id"] + 1
    return True, None


def list_events(connection) -> list[dict]:
    rows = connection.execute(
        "SELECT id, stamp, actor_id, action, target, outcome FROM audit_log ORDER BY id DESC"
    ).fetchall()
    return [dict(row) for row in rows]
