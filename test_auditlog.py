import hashlib
import sqlite3
from contextlib import closing

import pytest

import auditlog


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "audit.db"
    monkeypatch.setattr(auditlog, "DB_PATH", path)
    return path


def test_untouched_chain_verifies(database):
    assert auditlog.verify_chain() is True
    auditlog.append_event("transfer_checked", {"amount": 500})
    auditlog.append_event("transfer_completed", {"amount": 500})

    assert auditlog.verify_chain() is True
    with closing(sqlite3.connect(database)) as connection:
        first, second = connection.execute(
            "SELECT prev_hash, timestamp, event_type, details_json, hash "
            "FROM audit_log ORDER BY id"
        ).fetchall()
    assert first[-1] == hashlib.sha256("".join(first[:-1]).encode("utf-8")).hexdigest()
    assert second[0] == first[-1]


@pytest.mark.parametrize(
    "edit",
    [
        "UPDATE audit_log SET details_json = '{}' WHERE id = 1",
        "UPDATE audit_log SET prev_hash = hash WHERE id = 2",
    ],
)
def test_direct_database_edit_breaks_chain(database, edit):
    auditlog.append_event("transfer_checked", {"amount": 500})
    auditlog.append_event("transfer_completed", {"amount": 500})
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(edit)

    assert auditlog.verify_chain() is False
