"""Store and verify a SHA-256 chain of audit events."""

import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).with_name("audit.db")
FIRST_PREV_HASH = "0" * 64


@contextmanager
def _database():
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY,
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                details_json TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                hash TEXT NOT NULL
            )
        """)
        yield connection


def _event_hash(prev_hash, timestamp, event_type, details_json):
    payload = prev_hash + timestamp + event_type + details_json
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_event(event_type, details):
    """Save an event linked to the last saved event."""
    details_json = json.dumps(details, sort_keys=True, allow_nan=False)
    with _database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        latest = connection.execute(
            "SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1"
        ).fetchone()
        prev_hash = latest[0] if latest else FIRST_PREV_HASH
        timestamp = datetime.now(timezone.utc).isoformat()
        event_hash = _event_hash(prev_hash, timestamp, event_type, details_json)
        connection.execute(
            """
            INSERT INTO audit_log (timestamp, event_type, details_json, prev_hash, hash)
            VALUES (?, ?, ?, ?, ?)
            """,
            (timestamp, event_type, details_json, prev_hash, event_hash),
        )


def verify_chain():
    """Return whether each stored event matches its hash and predecessor."""
    with _database() as connection:
        previous = FIRST_PREV_HASH
        rows = connection.execute(
            "SELECT timestamp, event_type, details_json, prev_hash, hash "
            "FROM audit_log ORDER BY id"
        )
        for timestamp, event_type, details_json, prev_hash, saved_hash in rows:
            fields = (timestamp, event_type, details_json, prev_hash, saved_hash)
            if any(not isinstance(field, str) for field in fields):
                return False
            if prev_hash != previous:
                return False
            if saved_hash != _event_hash(previous, timestamp, event_type, details_json):
                return False
            previous = saved_hash
    return True



def initialize():
    """Ensure the audit table exists before a demo reset."""
    with _database():
        pass


def confirmed_events():
    """Return confirmation timestamps and payloads in audit order."""
    with _database() as connection:
        return connection.execute(
            "SELECT timestamp, details_json FROM audit_log "
            "WHERE event_type = 'transfer_confirmed' ORDER BY id"
        ).fetchall()
