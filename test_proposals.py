import hashlib
import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

import auditlog
import bank
import proposals
from main import app


VALIDATION = {
    "recipient_name": "Tunde Adebayo",
    "recipient_bank": "GTBank",
    "flags": ["new recipient"],
}


@pytest.fixture(autouse=True)
def isolated_store(monkeypatch):
    monkeypatch.setattr(proposals, "_proposals", {})


def test_same_details_have_the_same_hash_and_different_ids():
    first = proposals.create_proposal(1, 2, 5_000, VALIDATION)
    second = proposals.create_proposal(1, 2, 5_000, VALIDATION)
    canonical = json.dumps(
        {"from_id": 1, "to_id": 2, "amount": 5_000,
         "recipient_name": "Tunde Adebayo", "recipient_bank": "GTBank"},
        sort_keys=True, separators=(",", ":"),
    )
    assert first["proposal_hash"] == hashlib.sha256(canonical.encode()).hexdigest()
    assert first["proposal_hash"] == second["proposal_hash"]
    assert first["proposal_id"] != second["proposal_id"]
    assert first["used"] is False


@pytest.mark.parametrize(("to_id", "amount"), [(3, 5_000), (2, 6_000)])
def test_changed_recipient_or_amount_changes_hash(to_id, amount):
    original = proposals.create_proposal(1, 2, 5_000, VALIDATION)
    changed = proposals.create_proposal(1, to_id, amount, VALIDATION)
    assert original["proposal_hash"] != changed["proposal_hash"]


def test_proposal_expires_at_two_minutes(monkeypatch):
    now = 100
    monkeypatch.setattr(proposals, "time", lambda: now)
    record = proposals.create_proposal(1, 2, 5_000, VALIDATION)
    now = 219
    assert proposals.get_proposal(record["proposal_id"]) == record
    now = 220
    assert proposals.get_proposal(record["proposal_id"]) is None


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(bank, "DB_PATH", tmp_path / "bank.db")
    monkeypatch.setattr(auditlog, "DB_PATH", tmp_path / "audit.db")
    with TestClient(app) as test_client:
        yield test_client


def audit_events():
    with closing(sqlite3.connect(auditlog.DB_PATH)) as connection:
        return [
            (kind, json.loads(details))
            for kind, details in connection.execute(
                "SELECT event_type, details_json FROM audit_log ORDER BY id"
            )
        ]


def test_propose_creates_readback_and_audit_event(client):
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/propose"]["post"]
    request_content = operation["requestBody"]["content"]["application/json"]
    example = request_content["examples"]["demo"]["value"]
    assert example == {"amount": 5_000, "to_id": 2}
    response_content = operation["responses"]["200"]["content"]["application/json"]
    assert response_content["schema"]["anyOf"] == [
        {"$ref": "#/components/schemas/ProposalAccepted"},
        {"$ref": "#/components/schemas/ProposalRejected"},
    ]
    with closing(sqlite3.connect(bank.DB_PATH)) as connection, connection:
        connection.execute("UPDATE accounts SET id = 42 WHERE name = 'Demo User'")
    response = client.post("/propose", json=example)
    assert response.status_code == 200
    result = response.json()
    assert result["ok"] is True
    assert result["readback_text"] == "Send \u20a65,000 to ADEBAYO TUNDE, GTBank. Confirm?"
    assert result["readback_speech"] == (
        "Send 5,000 naira to Tunde Adebayo at GTBank. This is a new recipient. Confirm?"
    )
    assert result["flags"] == ["new recipient"]
    stored = proposals.get_proposal(result["proposal_id"])
    assert stored["from_id"] == 42
    assert stored["proposal_hash"] == result["proposal_hash"]
    assert bank.get_transactions(42) == []
    assert audit_events() == [("proposal_created", {
        "from_id": 42, "to_id": 2, "amount": 5_000, "flags": ["new recipient"],
        "proposal_id": result["proposal_id"], "proposal_hash": result["proposal_hash"],
    })]


def test_propose_rejects_and_audits_invalid_transfer(client):
    response = client.post("/propose", json={"amount": 100_001, "to_id": 2})
    assert response.status_code == 200
    result = response.json()
    assert result["ok"] is False
    assert result["reasons"] == ["The sender has insufficient funds."]
    assert result["reasons"][0] in result["readback_speech"]
    assert not proposals._proposals
    assert audit_events() == [("proposal_rejected", {
        "from_id": 1, "to_id": 2, "amount": 100_001, "reasons": result["reasons"],
    })]


def test_propose_speaks_every_flag(client):
    result = client.post("/propose", json={"amount": 50_000, "to_id": 2}).json()
    assert result["ok"] is True
    assert result["flags"] == ["large amount", "new recipient"]
    assert "This is a large amount." in result["readback_speech"]
    assert "This is a new recipient." in result["readback_speech"]
