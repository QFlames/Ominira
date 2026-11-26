"""Share masked ledger entries through a revocable observer token."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from secrets import token_urlsafe
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

import auditlog
import chords
from auth_routes import demo_sender_id
from ledger import reconcile

DB_PATH = Path(__file__).with_name("observer.db")
router = APIRouter()


class ChordRequest(BaseModel):
    chords: Any = None


class SettingsRequest(ChordRequest):
    level: Literal["none", "alerts_only", "realtime"]


@contextmanager
def _database():
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("""
            CREATE TABLE IF NOT EXISTS observer_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                level TEXT NOT NULL CHECK (level IN ('none', 'alerts_only', 'realtime')),
                token TEXT NOT NULL,
                revoked INTEGER NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS observer_access_log (
                id INTEGER PRIMARY KEY,
                timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("SELECT 1 FROM observer_settings").fetchone() is None:
            connection.execute(
                "INSERT INTO observer_settings VALUES (1, 'none', ?, 0)", (token_urlsafe(32),)
            )
        yield connection


def _require_chord(values):
    user_id = demo_sender_id()
    try:
        if user_id is not None and chords.verify(user_id, values):
            return
    except chords.ChordLocked:
        raise HTTPException(429, "Too many tries. Please wait a minute.") from None
    raise HTTPException(403, "That chord was not right.")


@router.get("/observer/settings")
def settings():
    with _database() as connection:
        row = connection.execute("SELECT level, revoked FROM observer_settings").fetchone()
        return {"level": row["level"], "revoked": bool(row["revoked"])}


@router.post("/observer/settings")
def update_settings(request: SettingsRequest, response: Response):
    _require_chord(request.chords)
    response.headers["Cache-Control"] = "no-store"
    with _database() as connection:
        row = connection.execute("SELECT token, revoked FROM observer_settings").fetchone()
        token = token_urlsafe(32) if row["revoked"] else row["token"]
        connection.execute(
            "UPDATE observer_settings SET level = ?, token = ?, revoked = 0",
            (request.level, token),
        )
    return {"level": request.level, "token": token, "revoked": False}


@router.post("/observer/revoke")
def revoke(request: ChordRequest):
    _require_chord(request.chords)
    with _database() as connection:
        connection.execute("UPDATE observer_settings SET level = 'none', revoked = 1")
    return {"level": "none", "revoked": True}


@router.get("/observer/access-log")
def access_log():
    with _database() as connection:
        rows = connection.execute("SELECT timestamp FROM observer_access_log ORDER BY id DESC")
        return {"entries": [dict(row) for row in rows]}


def _mask(item):
    amount = item["amount"]
    if amount < 5_000:
        band = "under 5,000"
    elif amount < 20_000:
        band = "5,000 to 20,000"
    elif amount <= 100_000:
        band = "20,000 to 100,000"
    else:
        band = "over 100,000"
    names = item["recipient_name"].split()
    initials = "".join(name[0].upper() + "." for name in names[-1:] + names[:-1])
    return {
        "amount_band": band, "recipient_initials": initials,
        "status": item["status"], "time": item["time"],
    }


@router.get("/observer/view")
def view(response: Response, token: str = ""):
    response.headers["Cache-Control"] = "no-store"
    with _database() as connection:
        row = connection.execute(
            "SELECT level FROM observer_settings WHERE token = ? AND revoked = 0", (token,)
        ).fetchone()
        if row is None:
            raise HTTPException(403, "This observer link is invalid or has been revoked.")
        connection.execute("INSERT INTO observer_access_log DEFAULT VALUES")
    integrity = auditlog.verify_chain()
    if row["level"] == "none":
        return {
            "visible": False,
            "message": "Access is turned off by the account owner.",
            "log_integrity": integrity,
        }
    items = reconcile(demo_sender_id())
    attention = any(item["status"] == "mismatch" for item in items)
    return {
        "visible": True,
        "status": "attention" if attention else "all clear",
        "items": [
            _mask(item) for item in items
            if row["level"] == "realtime" or item["status"] == "mismatch"
        ],
        "log_integrity": integrity,
    }
