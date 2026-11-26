"""Store and verify demo PassChords with a per-user lockout."""

import hashlib
import hmac
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from secrets import token_bytes
from time import time

DB_PATH = Path(__file__).with_name("auth.db")


class ChordLocked(Exception):
    """The user must wait before their next verification attempt."""


class AlreadyEnrolled(Exception):
    """An existing credential cannot be replaced through enrollment."""


@contextmanager
def _database():
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS passchords (
                user_id INTEGER PRIMARY KEY,
                salt BLOB NOT NULL,
                chord_hash BLOB NOT NULL,
                failures INTEGER NOT NULL DEFAULT 0,
                locked_until REAL NOT NULL DEFAULT 0
            )
        """)
        yield connection


def _valid(chords):
    return (
        isinstance(chords, list)
        and len(chords) == 6
        and all(type(chord) is int and 1 <= chord <= 4 for chord in chords)
    )


def _hash(chords, salt):
    return hashlib.scrypt(bytes(chords), salt=salt, n=2**15, r=8, p=3, maxmem=64 * 1024**2)


def enroll(user_id, chords):
    """Create a credential once, storing only the salted hash and retry state."""
    if not _valid(chords):
        raise ValueError("Enter exactly six chords, each an integer from 1 to 4.")
    salt = token_bytes(16)
    digest = _hash(chords, salt)
    with _database() as connection:
        result = connection.execute(
            "INSERT INTO passchords (user_id, salt, chord_hash) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO NOTHING",
            (user_id, salt, digest),
        )
        if result.rowcount == 0:
            raise AlreadyEnrolled


def is_enrolled(user_id):
    with _database() as connection:
        return connection.execute(
            "SELECT 1 FROM passchords WHERE user_id = ?", (user_id,)
        ).fetchone() is not None


def verify(user_id, chords):
    """Return whether the credential matches, or raise ChordLocked during lockout."""
    with _database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT salt, chord_hash, failures, locked_until FROM passchords WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return False

        salt, digest, failures, locked_until = row
        now = time()
        if now < locked_until:
            raise ChordLocked
        if locked_until:
            failures = 0

        matched = _valid(chords) and hmac.compare_digest(_hash(chords, salt), digest)
        failures = 0 if matched else failures + 1
        lock_until = time() + 60 if failures >= 3 else 0
        connection.execute(
            "UPDATE passchords SET failures = ?, locked_until = ? WHERE user_id = ?",
            (failures, lock_until, user_id),
        )
        return matched
