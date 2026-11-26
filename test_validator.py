import sqlite3
from contextlib import closing

import pytest

import bank
from validator import validate_transfer


@pytest.fixture(autouse=True)
def demo_bank(tmp_path, monkeypatch):
    monkeypatch.setattr(bank, "DB_PATH", tmp_path / "bank.db")
    bank.seed_demo_data()


def test_accepts_normal_transfer():
    assert validate_transfer(1, 2, 2_500) == {
        "ok": True,
        "reasons": [],
        "flags": ["new recipient"],
        "recipient_name": "Tunde Adebayo",
        "recipient_bank": "GTBank",
    }
    assert bank.get_transactions(1) == []


@pytest.mark.parametrize(
    ("from_id", "to_id", "amount", "reason"),
    [
        (1, 2, 100_001, "The sender has insufficient funds."),
        (1, 999, 500, "The recipient account does not exist."),
        (999, 2, 500, "The sender account does not exist."),
        (1, 2, -500, "Enter a positive whole number of naira."),
        (1, 2, 0, "Enter a positive whole number of naira."),
        (1, 2, 500.5, "Enter a positive whole number of naira."),
        (1, 2, 500_001, "The amount cannot exceed 500,000 naira."),
        (1, 1, 500, "The sender and recipient must be different accounts."),
    ],
)
def test_rejects_invalid_transfer(from_id, to_id, amount, reason):
    result = validate_transfer(from_id, to_id, amount)
    assert result["ok"] is False
    assert reason in result["reasons"]


def test_flags_large_amount_at_threshold():
    result = validate_transfer(1, 2, 50_000)

    assert result["ok"] is True
    assert result["flags"] == ["large amount", "new recipient"]


def test_accepts_maximum_amount_with_sufficient_funds():
    with closing(sqlite3.connect(bank.DB_PATH)) as connection, connection:
        connection.execute("UPDATE accounts SET balance = 500000 WHERE id = 1")

    assert validate_transfer(1, 2, 500_000)["ok"] is True


def test_previous_transfer_distinguishes_accounts_with_same_name():
    with closing(sqlite3.connect(bank.DB_PATH)) as connection, connection:
        connection.execute("UPDATE accounts SET name = 'Tunde Adebayo' WHERE id = 3")
    bank.transfer(1, 2, 500)
    bank.transfer(2, 3, 500)

    assert validate_transfer(1, 2, 500)["flags"] == []
    assert validate_transfer(1, 3, 500)["flags"] == ["new recipient"]
    assert validate_transfer(3, 2, 500)["flags"] == ["new recipient"]
