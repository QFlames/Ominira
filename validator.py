"""Check a proposed transfer without moving money."""

import sqlite3
from contextlib import closing

import bank


def _has_sent_to(from_id, to_id):
    # The bank inserts a debit and its matching credit consecutively.
    debits = {
        row["id"]: row
        for row in bank.get_transactions(from_id)
        if row["direction"] == "debit"
    }
    for credit in bank.get_transactions(to_id):
        debit = debits.get(credit["id"] - 1)
        if (
            debit
            and credit["direction"] == "credit"
            and credit["amount"] == debit["amount"]
        ):
            return True
    return False


def validate_transfer(from_id, to_id, amount):
    """Return the problems, warnings and verified recipient details for a transfer."""
    reasons = []
    flags = []
    recipient_name = bank.get_account_name(to_id)
    with closing(sqlite3.connect(bank.DB_PATH)) as connection:
        sender = connection.execute(
            "SELECT id, balance FROM accounts WHERE id = ?", (from_id,)
        ).fetchone()
        recipient = connection.execute(
            "SELECT id, bank_name FROM accounts WHERE id = ?", (to_id,)
        ).fetchone()

    valid_amount = type(amount) is int and amount > 0
    if not valid_amount:
        reasons.append("Enter a positive whole number of naira.")
    elif amount > 500_000:
        reasons.append("The amount cannot exceed 500,000 naira.")
    if recipient is None:
        reasons.append("The recipient account does not exist.")
    if sender is None:
        reasons.append("The sender account does not exist.")
    elif valid_amount and amount > sender[1]:
        reasons.append("The sender has insufficient funds.")

    if sender is not None and recipient is not None and sender[0] == recipient[0]:
        reasons.append("The sender and recipient must be different accounts.")

    if valid_amount and amount >= 50_000:
        flags.append("large amount")
    if sender is not None and recipient is not None and sender[0] != recipient[0]:
        if not _has_sent_to(from_id, to_id):
            flags.append("new recipient")

    return {
        "ok": not reasons,
        "reasons": reasons,
        "flags": flags,
        "recipient_name": recipient_name,
        "recipient_bank": recipient[1] if recipient is not None else None,
    }
