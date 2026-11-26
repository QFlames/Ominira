"""SQLite-backed mock bank. Balances and amounts use whole currency units."""

import re
import sqlite3
from contextlib import closing, contextmanager
from difflib import get_close_matches
from pathlib import Path

DB_PATH = Path(__file__).with_name("bank.db")


@contextmanager
def _database():
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def seed_demo_data():
    """Create the tables and add the four demo accounts once."""
    with _database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                bank_name TEXT NOT NULL,
                balance INTEGER NOT NULL CHECK (balance >= 0)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                amount INTEGER NOT NULL CHECK (amount > 0),
                direction TEXT NOT NULL CHECK (direction IN ('debit', 'credit')),
                note TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        if connection.execute("SELECT 1 FROM accounts LIMIT 1").fetchone():
            return
        connection.executemany(
            """
            INSERT INTO accounts (id, name, bank_name, balance) VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
            """,
            [
                (1, "Demo User", "Demo Bank", 100_000),
                (2, "Tunde Adebayo", "GTBank", 0),
                (3, "Ngozi Okafor", "Access Bank", 0),
                (4, "Musa Ibrahim", "Zenith", 0),
            ],
        )


def get_account_name(account_id):
    """Return the account holder's name, or None if the ID is unknown."""
    with _database() as connection:
        row = connection.execute("SELECT name FROM accounts WHERE id = ?", (account_id,))
        return next((account["name"] for account in row), None)


def get_balance(account_id):
    """Return the balance, or None for an unknown account."""
    with _database() as connection:
        row = connection.execute("SELECT balance FROM accounts WHERE id = ?", (account_id,))
        return next((account["balance"] for account in row), None)


def transfer(from_id, to_id, amount):
    """Move funds and record both sides, or raise ValueError for a rejected transfer."""
    if type(amount) is not int or amount <= 0:
        raise ValueError("Amount must be a positive whole number")
    if from_id == to_id:
        raise ValueError("Sender and recipient must be different accounts")

    with _database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        sender = connection.execute(
            "SELECT name, balance FROM accounts WHERE id = ?", (from_id,)
        ).fetchone()
        recipient = connection.execute(
            "SELECT name FROM accounts WHERE id = ?", (to_id,)
        ).fetchone()
        if sender is None or recipient is None:
            raise ValueError("Unknown account")
        if sender["balance"] < amount:
            raise ValueError("Insufficient funds")

        connection.execute(
            "UPDATE accounts SET balance = balance - ? WHERE id = ?", (amount, from_id)
        )
        connection.execute(
            "UPDATE accounts SET balance = balance + ? WHERE id = ?", (amount, to_id)
        )
        connection.executemany(
            "INSERT INTO transactions (account_id, amount, direction, note) VALUES (?, ?, ?, ?)",
            [
                (from_id, amount, "debit", f'Transfer to {recipient["name"]}'),
                (to_id, amount, "credit", f'Transfer from {sender["name"]}'),
            ],
        )


def get_transactions(account_id):
    """Return the account's transaction records as dictionaries, newest first."""
    with _database() as connection:
        rows = connection.execute(
            "SELECT * FROM transactions WHERE account_id = ? ORDER BY id DESC",
            (account_id,),
        )
        return [dict(row) for row in rows]


def list_accounts():
    """Return the accounts and their balances for the demo API."""
    with _database() as connection:
        query = "SELECT id, name, bank_name AS bank, balance FROM accounts ORDER BY id"
        return [dict(row) for row in connection.execute(query)]


def find_accounts_by_name(query):
    """Find whole-word name matches, falling back to approximate matches."""
    words = tuple(re.findall(r"[^\W_]+", query.casefold()))
    if not words:
        return []
    with _database() as connection:
        accounts = list(connection.execute(
            "SELECT id, name, bank_name FROM accounts ORDER BY id"
        ))

    names = [tuple(re.findall(r"[^\W_]+", row["name"].casefold())) for row in accounts]
    exact = [
        row for row, name in zip(accounts, names)
        if any(name[i:i + len(words)] == words for i in range(len(name)))
    ]
    if exact:
        return [dict(row, match_type="exact") for row in exact]

    options = {" ".join(name[i:i + len(words)]) for name in names for i in range(len(name))}
    close = get_close_matches(" ".join(words), sorted(options), cutoff=0.7)
    return [
        dict(row, match_type="close")
        for row, name in zip(accounts, names)
        if any(" ".join(name[i:i + len(words)]) in close for i in range(len(name)))
    ]
