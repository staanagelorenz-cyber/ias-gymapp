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


def _checkpoint_payload(last_entry_id: int, last_entry_hash: str) -> str:
    return canonical_json(
        {"last_entry_id": last_entry_id, "last_entry_hash": last_entry_hash}
    )


def _write_checkpoint(connection, last_entry_id: int, last_entry_hash: str) -> None:
    signature = hmac_sha256(_checkpoint_payload(last_entry_id, last_entry_hash))
    connection.execute(
        """INSERT INTO audit_checkpoint
           (id, last_entry_id, last_entry_hash, signature)
           VALUES (1, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET
               last_entry_id = excluded.last_entry_id,
               last_entry_hash = excluded.last_entry_hash,
               signature = excluded.signature""",
        (last_entry_id, last_entry_hash, signature),
    )


def _verify_rows(rows) -> tuple[bool, int | None]:
    expected_id = 1
    previous_hash = GENESIS
    for row in rows:
        if row["id"] != expected_id:
            return False, expected_id
        if row["prev_hash"] != previous_hash or not verify_hmac(_payload(row), row["entry_hash"]):
            return False, row["id"]
        previous_hash = row["entry_hash"]
        expected_id += 1
    return True, None


def log_event(
    connection,
    actor_id: int | None,
    action: str,
    target: str,
    outcome: str,
    details: str | None = None,
) -> int:
    """Append one event and atomically update its signed head checkpoint."""

    if outcome not in {"OK", "FAIL"}:
        raise ValueError("Audit outcome must be OK or FAIL.")

    connection.execute("BEGIN IMMEDIATE")
    try:
        intact, first_bad_id = verify_chain(connection)
        if not intact:
            raise RuntimeError(f"Audit chain integrity check failed at entry {first_bad_id}.")

        checkpoint = connection.execute(
            "SELECT last_entry_id, last_entry_hash FROM audit_checkpoint WHERE id = 1"
        ).fetchone()
        prev_hash = checkpoint["last_entry_hash"]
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
        entry_id = int(cursor.lastrowid)
        if entry_id != checkpoint["last_entry_id"] + 1:
            raise RuntimeError("Audit log sequence does not match its signed checkpoint.")
        _write_checkpoint(connection, entry_id, entry_hash)
        connection.commit()
        return entry_id
    except Exception:
        connection.rollback()
        raise


def verify_chain(connection) -> tuple[bool, int | None]:
    """Return ``(intact, first_bad_id)`` for rows and the signed chain head."""

    rows = connection.execute(
        "SELECT id, stamp, actor_id, action, target, outcome, details, prev_hash, entry_hash "
        "FROM audit_log ORDER BY id"
    ).fetchall()
    intact, first_bad_id = _verify_rows(rows)
    if not intact:
        return False, first_bad_id

    checkpoint = connection.execute(
        "SELECT last_entry_id, last_entry_hash, signature "
        "FROM audit_checkpoint WHERE id = 1"
    ).fetchone()
    if checkpoint is None:
        last_entry_id = rows[-1]["id"] if rows else 0
        last_entry_hash = rows[-1]["entry_hash"] if rows else GENESIS
        _write_checkpoint(connection, last_entry_id, last_entry_hash)
        return True, None

    checkpoint_payload = _checkpoint_payload(
        checkpoint["last_entry_id"], checkpoint["last_entry_hash"]
    )
    if not verify_hmac(checkpoint_payload, checkpoint["signature"]):
        return False, max(1, checkpoint["last_entry_id"])

    if checkpoint["last_entry_id"] == 0:
        return (True, None) if not rows and checkpoint["last_entry_hash"] == GENESIS else (False, 1)

    if not rows:
        return False, 1

    last_row = rows[-1]
    if last_row["id"] != checkpoint["last_entry_id"]:
        return False, min(last_row["id"], checkpoint["last_entry_id"]) + 1
    if last_row["entry_hash"] != checkpoint["last_entry_hash"]:
        return False, last_row["id"]

    return True, None


def list_events(connection) -> list[dict]:
    rows = connection.execute(
        "SELECT id, stamp, actor_id, action, target, outcome FROM audit_log ORDER BY id DESC"
    ).fetchall()
    return [dict(row) for row in rows]
