import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

import auditlog
import bank
import proposals
from main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(bank, "DB_PATH", tmp_path / "bank.db")
    monkeypatch.setattr(auditlog, "DB_PATH", tmp_path / "audit.db")
    monkeypatch.setattr(proposals, "_proposals", {})
    with TestClient(app) as test_client:
        yield test_client


def proposal_request(client, to_id=2, amount=5_000):
    response = client.post("/propose", json={"to_id": to_id, "amount": amount})
    assert response.status_code == 200
    proposal = response.json()
    assert proposal["ok"] is True
    return {
        "proposal_id": proposal["proposal_id"],
        "approval": {"type": "simulated", "proposal_hash": proposal["proposal_hash"]},
    }


def events():
    with closing(sqlite3.connect(auditlog.DB_PATH)) as connection:
        return [
            (event, json.loads(details))
            for event, details in connection.execute(
                "SELECT event_type, details_json FROM audit_log ORDER BY id"
            )
        ]


def assert_rejected(client, request, message, balance=100_000):
    response = client.post("/confirm", json=request)
    assert response.status_code == 200
    result = response.json()
    assert result["ok"] is False
    assert message in result["message"]
    assert bank.get_balance(1) == balance
    assert events()[-1] == ("confirm_rejected", {
        "proposal_id": request["proposal_id"], "reason": result["message"],
    })


def test_full_confirmation_and_audit_chain(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert all(path in paths for path in ("/intent", "/propose", "/confirm"))
    intent = client.post("/intent", json={"text": "send five thousand to Tunde"}).json()
    request = proposal_request(client, intent["recipient_id"], intent["amount"])
    response = client.post("/confirm", json=request)
    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "approval_mode": "SIMULATED",
        "new_balance": 95_000,
        "readback_speech": (
            "Done. 5,000 naira sent to Adebayo Tunde. Your new balance is 95,000 naira."
        ),
    }
    assert bank.get_balance(2) == 5_000
    assert client.get("/accounts").json()[0]["balance"] == 95_000
    assert events()[-1] == ("transfer_confirmed", {
        "proposal_id": request["proposal_id"],
        "proposal_hash": request["approval"]["proposal_hash"],
        "from": 1, "to": 2, "amount": 5_000,
    })
    assert auditlog.verify_chain() is True


@pytest.mark.parametrize(("field", "value", "message"), [
    ("proposal_hash", "wrong", "does not match"),
    ("type", "webauthn", "only accepts simulated"),
])
def test_invalid_approval(client, field, value, message):
    request = proposal_request(client)
    request["approval"][field] = value
    assert_rejected(client, request, message)


def test_missing_proposal(client):
    request = {"proposal_id": "missing", "approval": {"type": "simulated", "proposal_hash": "x"}}
    assert_rejected(client, request, "does not exist")


def test_expired_proposal(client, monkeypatch):
    now = 100
    monkeypatch.setattr(proposals, "time", lambda: now)
    request = proposal_request(client)
    now = 220
    proposal_request(client)
    assert_rejected(client, request, "expired")


def test_replay_is_rejected(client):
    request = proposal_request(client)
    assert client.post("/confirm", json=request).json()["ok"] is True
    assert_rejected(client, request, "already used", balance=95_000)
    assert len(bank.get_transactions(1)) == 1
    assert auditlog.verify_chain() is True


def test_concurrent_replay_can_only_spend_once(client):
    request = proposal_request(client)
    with ThreadPoolExecutor(max_workers=2) as workers:
        first, second = [
            workers.submit(client.post, "/confirm", json=request) for _ in range(2)
        ]
        results = [first.result().json(), second.result().json()]
    assert sorted(result["ok"] for result in results) == [False, True]
    assert bank.get_balance(1) == 95_000


def test_balance_drained_after_proposal(client):
    request = proposal_request(client)
    bank.transfer(1, 3, 100_000)
    assert_rejected(client, request, "insufficient funds", balance=0)
    assert bank.get_balance(2) == 0


def test_changed_recipient_details_require_new_proposal(client):
    request = proposal_request(client)
    with closing(sqlite3.connect(bank.DB_PATH)) as connection, connection:
        connection.execute("UPDATE accounts SET bank_name = 'Demo Bank' WHERE id = 2")
    assert_rejected(client, request, "recipient details changed")
