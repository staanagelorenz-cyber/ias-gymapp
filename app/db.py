"""SQLite connection, schema initialization, and online backup helpers."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = PROJECT_ROOT / "data" / "schema.sql"


def database_path(path: str | os.PathLike[str] | None = None) -> Path | str:
    """Return the configured database path without reading it at import time."""

    configured = path if path is not None else os.getenv("GYMAPP_DB_PATH", "data/gymapp.db")
    if str(configured) == ":memory:":
        return ":memory:"
    result = Path(configured)
    if not result.is_absolute():
        result = PROJECT_ROOT / result
    return result


def connect(path: str | os.PathLike[str] | None = None) -> sqlite3.Connection:
    """Open a named-column SQLite connection with foreign keys enforced."""

    resolved = database_path(path)
    if resolved != ":memory:":
        Path(resolved).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(resolved, timeout=30, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(connection: sqlite3.Connection | None = None, path=None) -> sqlite3.Connection:
    """Apply the repository schema idempotently and return an open connection."""

    # Support the convenient ``initialize(path)`` spelling as well as the
    # internal ``initialize(connection)`` spelling.
    if connection is not None and not isinstance(connection, sqlite3.Connection) and path is None:
        path, connection = connection, None
    owns_connection = connection is None
    connection = connection or connect(path)
    with SCHEMA_PATH.open("r", encoding="utf-8") as schema_file:
        connection.executescript(schema_file.read())
    # A missing checkpoint on an existing log is evidence of tampering.
    if not connection.execute("SELECT 1 FROM audit_checkpoint WHERE id = 1").fetchone():
        if not connection.execute("SELECT 1 FROM audit_log LIMIT 1").fetchone():
            from app.audit import GENESIS, _write_checkpoint

            _write_checkpoint(connection, 0, GENESIS)
    if owns_connection:
        return connection
    return connection


@contextmanager
def managed(path=None, initialize_schema: bool = True) -> Iterator[sqlite3.Connection]:
    """Yield a connection and always close it, rolling back on an exception."""

    connection = connect(path)
    try:
        if initialize_schema:
            initialize(connection)
        yield connection
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def backup_database(source, destination) -> None:
    """Create a consistent SQLite backup using the supported backup API."""

    destination_path = database_path(destination)
    if destination_path != ":memory:":
        Path(destination_path).parent.mkdir(parents=True, exist_ok=True)
    source_connection = connect(source)
    destination_connection = connect(destination)
    try:
        source_connection.backup(destination_connection)
    finally:
        destination_connection.close()
        source_connection.close()


def restore_database(backup, destination=None) -> None:
    """Restore a database through SQLite's backup API rather than copying a live file."""

    backup_connection = connect(backup)
    destination_connection = connect(destination)
    try:
        backup_connection.backup(destination_connection)
    finally:
        destination_connection.close()
        backup_connection.close()


# Friendly aliases for callers that prefer verb-style names.
get_connection = connect
init_db = initialize
