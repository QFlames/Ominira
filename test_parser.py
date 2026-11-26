from contextlib import closing

import sqlite3

import pytest
from fastapi.testclient import TestClient

import bank
from main import app
from parser import parse_intent
from resolver import resolve_intent


@pytest.mark.parametrize(
    ("text", "amount", "recipient"),
    [
        ("send five thousand to Tunde", 5_000, "tunde"),
        ("send 5,000 to tunde", 5_000, "tunde"),
        ("send 5k to Tunde", 5_000, "tunde"),
        ("send two hundred and fifty thousand naira to Ngozi", 250_000, "ngozi"),
        ("transfer N5000 to Tunde", 5_000, "tunde"),
        ("pay 5000 to Tunde", 5_000, "tunde"),
        ("give Tunde five thousand", 5_000, "tunde"),
        ("pay Ngozi two million three hundred thousand and twenty-one", 2_300_021, "ngozi"),
    ],
)
def test_parses_amount_and_recipient(text, amount, recipient):
    assert parse_intent(text) == {
        "ok": True, "amount": amount, "recipient_query": recipient,
    }


@pytest.mark.parametrize(
    ("text", "message_part"),
    [
        ("send to Tunde", "how much"),
        ("send five thousand", "who"),
        ("send 5,00 to Tunde", "whole number"),
        ("send one hundred and to Tunde", "whole number"),
        ("send -5000 to Tunde", "whole number"),
    ],
)
def test_rejects_invalid_requests(text, message_part):
    result = parse_intent(text)
    assert result["ok"] is False
    assert message_part in result["message"]


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "bank.db"
    monkeypatch.setattr(bank, "DB_PATH", path)
    return path


def test_unknown_recipient(database):
    bank.seed_demo_data()
    result = resolve_intent("send five thousand to Chidi")
    assert result["ok"] is False
    assert "No account" in result["message"]


def test_ambiguous_recipient(database):
    bank.seed_demo_data()
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("INSERT INTO accounts VALUES (5, 'Tunde Bello', 'Zenith', 0)")
    result = resolve_intent("send five thousand to Tunde")
    assert result["ok"] is False
    assert [row["name"] for row in result["candidates"]] == ["Tunde Adebayo", "Tunde Bello"]


def test_close_recipient_is_labeled(database):
    bank.seed_demo_data()
    result = resolve_intent("send five thousand to Tundee")
    assert result["recipient_name"] == "Tunde Adebayo"
    assert result["match_type"] == "close"


def test_intent_and_accounts_endpoints(database):
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/").status_code == 200
        response = client.post("/intent", json={"text": "send five thousand to Tunde"})
        assert response.status_code == 200
        assert response.json() == {
            "ok": True,
            "amount": 5_000,
            "recipient_id": 2,
            "recipient_name": "Tunde Adebayo",
            "recipient_bank": "GTBank",
            "match_type": "exact",
            "sender_id": 1,
        }
        accounts = client.get("/accounts").json()
        assert accounts[0] == {
            "id": 1, "name": "Demo User", "bank": "Demo Bank", "balance": 100_000,
        }
        assert len(accounts) == 4
        assert bank.get_transactions(1) == []


def test_startup_keeps_existing_accounts_and_looks_up_sender_by_name(database):
    with TestClient(app):
        pass
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE accounts SET id = 42, balance = 123 WHERE id = 1")
    with TestClient(app) as client:
        result = client.post("/intent", json={"text": "send 5 to Tunde"}).json()
        accounts = client.get("/accounts").json()

    assert result["sender_id"] == 42
    assert len(accounts) == 4
    assert accounts[-1]["balance"] == 123
