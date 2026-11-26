"""Compare bank debits with confirmed transfers."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import auditlog
import bank
from proposals import locked_store


def _debits(account_id):
    with closing(sqlite3.connect(bank.DB_PATH)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute("""
            SELECT debit.id AS transaction_id, debit.amount, debit.created_at AS time,
                   credit.account_id AS recipient_id,
                   COALESCE(recipient.name, 'Unknown recipient') AS recipient_name
            FROM transactions AS debit
            LEFT JOIN transactions AS credit
                ON credit.id = debit.id + 1 AND credit.direction = 'credit'
                AND credit.amount = debit.amount AND credit.account_id != debit.account_id
            LEFT JOIN accounts AS recipient ON recipient.id = credit.account_id
            WHERE debit.account_id = ? AND debit.direction = 'debit'
            ORDER BY debit.id
        """, (account_id,))
        return [dict(row, status="mismatch") for row in rows]


def reconcile(account_id):
    """Return bank debits in order, marked matched or mismatch."""
    with locked_store():
        debits = _debits(account_id)
        events = auditlog.confirmed_events()

    next_index = 0
    for timestamp, payload in events:
        try:
            event = json.loads(payload)
            confirmed_at = datetime.fromisoformat(timestamp)
        except (TypeError, ValueError):
            continue
        if not isinstance(event, dict) or event.get("from") != account_id or not confirmed_at.tzinfo:
            continue

        match_index = None
        match_time = None
        for index in range(next_index, len(debits)):
            debit = debits[index]
            debited_at = datetime.fromisoformat(debit["time"]).replace(tzinfo=timezone.utc)
            if debited_at > confirmed_at:
                break
            if (
                debit["recipient_id"] is not None
                and debit["recipient_id"] == event.get("to")
                and debit["amount"] == event.get("amount")
                and (match_time is None or debited_at > match_time)
            ):
                match_index, match_time = index, debited_at
        if match_index is not None:
            debits[match_index]["status"] = "matched"
            next_index = match_index + 1
    return debits
