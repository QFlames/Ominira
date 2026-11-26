import sqlite3
from contextlib import closing

import pytest

import bank


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "bank.db"
    monkeypatch.setattr(bank, "DB_PATH", path)
    bank.seed_demo_data()
    return path


def balances(database):
    with closing(sqlite3.connect(database)) as connection:
        return dict(connection.execute("SELECT id, balance FROM accounts"))


def test_successful_transfer(database):
    assert bank.get_account_name(2) == "Tunde Adebayo"
    bank.transfer(1, 2, 2_500)
    bank.seed_demo_data()

    assert balances(database) == {1: 97_500, 2: 2_500, 3: 0, 4: 0}
    debit, = bank.get_transactions(1)
    credit, = bank.get_transactions(2)
    assert (debit["direction"], debit["amount"]) == ("debit", 2_500)
    assert (credit["direction"], credit["amount"]) == ("credit", 2_500)


def test_insufficient_funds(database):
    initial_balances = balances(database)
    with pytest.raises(ValueError, match="Insufficient funds"):
        bank.transfer(1, 2, 100_001)

    assert balances(database) == initial_balances
    assert bank.get_transactions(1) == bank.get_transactions(2) == []


@pytest.mark.parametrize(("from_id", "to_id"), [(1, 999), (999, 1)])
def test_unknown_account(database, from_id, to_id):
    initial_balances = balances(database)
    with pytest.raises(ValueError, match="Unknown account"):
        bank.transfer(from_id, to_id, 100)

    assert balances(database) == initial_balances
    assert bank.get_account_name(999) is None
    assert bank.get_transactions(1) == bank.get_transactions(999) == []


def test_find_accounts_by_name(database):
    exact = {"id": 2, "name": "Tunde Adebayo", "bank_name": "GTBank", "match_type": "exact"}
    assert bank.find_accounts_by_name("TUNDE") == [exact]
    assert bank.find_accounts_by_name("Tunde Adebayo") == [exact]
    assert bank.find_accounts_by_name("Tundee") == [{**exact, "match_type": "close"}]
    assert bank.find_accounts_by_name("Tund") == [{**exact, "match_type": "close"}]
    assert bank.find_accounts_by_name("Chidi") == []



def test_get_balance(database):
    assert bank.get_balance(1) == 100_000
    assert bank.get_balance(2) == 0
    assert bank.get_balance(999) is None
    bank.transfer(1, 2, 500)
    assert bank.get_balance(1) == 99_500
