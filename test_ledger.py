import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

import auditlog
import bank
import chords
import observer
import proposals
from ledger import reconcile
from main import app

CHORD = [1, 2, 3, 4, 1, 2]


@pytest.fixture
def client(tmp_path, monkeypatch):
    for module in (bank, auditlog, chords, observer):
        monkeypatch.setattr(module, "DB_PATH", tmp_path / module.DB_PATH.name)
    monkeypatch.setattr(proposals, "_proposals", {})
    monkeypatch.setenv("DEMO_ALLOW_SIMULATED", "1")
    monkeypatch.setenv("DEMO_MODE", "1")
    with TestClient(app) as test_client:
        yield test_client


def confirm(client, to_id=2, amount=5_000):
    proposal = client.post("/propose", json={"to_id": to_id, "amount": amount}).json()
    assert proposal["ok"]
    request = {
        "proposal_id": proposal["proposal_id"],
        "approval": {"type": "simulated", "proposal_hash": proposal["proposal_hash"]},
    }
    assert client.post("/confirm", json=request).json()["ok"]
    return request


def share(client, level):
    response = client.post("/observer/settings", json={"level": level, "chords": CHORD})
    assert response.status_code == 200
    return response.json()["token"]


def view(client, token):
    return client.get("/observer/view", params={"token": token})


@pytest.fixture
def enrolled(client):
    assert client.post("/auth/chord/enroll", json={"chords": CHORD}).status_code == 200
    return client


def test_reconciliation_counts_each_confirmation_once(client):
    confirm(client, to_id=4, amount=20_000)
    assert client.post("/demo/fraud", json={"amount": 20_000}).status_code == 200
    confirm(client)
    rows = reconcile(1)
    assert [(row["recipient_id"], row["status"]) for row in rows] == [
        (4, "matched"), (4, "mismatch"), (2, "matched"),
    ]
    alert, = client.get("/ledger/alerts").json()["alerts"]
    assert alert["transaction_id"] == rows[1]["transaction_id"]
    assert "20,000 naira to Musa Ibrahim" in alert["readback_speech"]


def test_observer_realtime_masks_every_item_and_reports_integrity(enrolled):
    confirm(enrolled)
    assert enrolled.post("/demo/fraud", json={"amount": 20_000}).status_code == 200
    token = share(enrolled, "realtime")
    response = view(enrolled, token)
    data = response.json()
    assert data["status"] == "attention" and data["log_integrity"] is True
    assert "Tunde" not in response.text and "Musa" not in response.text
    assert "Adebayo" not in response.text and "Ibrahim" not in response.text
    for row in data["items"]:
        assert set(row) == {"amount_band", "recipient_initials", "status", "time"}
    assert [(row["recipient_initials"], row["amount_band"]) for row in data["items"]] == [
        ("A.T.", "5,000 to 20,000"), ("I.M.", "20,000 to 100,000"),
    ]
    with closing(sqlite3.connect(auditlog.DB_PATH)) as connection, connection:
        connection.execute("UPDATE audit_log SET event_type = 'changed' WHERE id = 1")
    assert view(enrolled, token).json()["log_integrity"] is False


def test_observer_none_and_alerts_only(enrolled):
    confirm(enrolled)
    assert enrolled.get("/observer/settings").json() == {"level": "none", "revoked": False}
    token = share(enrolled, "none")
    assert view(enrolled, token).json() == {
        "visible": False, "message": "Access is turned off by the account owner.",
        "log_integrity": True,
    }
    assert share(enrolled, "alerts_only") == token
    assert view(enrolled, token).json()["items"] == []
    assert enrolled.post("/demo/fraud", json={"amount": 20_000}).status_code == 200
    items = view(enrolled, token).json()["items"]
    assert [item["status"] for item in items] == ["mismatch"]


def test_observer_revoke_and_access_log(enrolled):
    token = share(enrolled, "none")
    assert view(enrolled, token).status_code == 200
    assert view(enrolled, "invalid").status_code == 403
    assert enrolled.post("/observer/revoke", json={"chords": CHORD}).status_code == 200
    assert view(enrolled, token).status_code == 403
    entries = enrolled.get("/observer/access-log").json()["entries"]
    assert len(entries) == 1 and set(entries[0]) == {"timestamp"}
    assert share(enrolled, "realtime") != token
    assert view(enrolled, token).status_code == 403


def test_wrong_chord_cannot_change_settings_or_revoke(enrolled):
    token = share(enrolled, "alerts_only")
    wrong = {"chords": [4] * 6}
    assert enrolled.post("/observer/settings", json={"level": "realtime", **wrong}).status_code == 403
    assert enrolled.post("/observer/revoke", json=wrong).status_code == 403
    assert enrolled.get("/observer/settings").json() == {"level": "alerts_only", "revoked": False}
    assert view(enrolled, token).status_code == 200


def test_demo_routes_are_off_by_default(client, monkeypatch):
    monkeypatch.delenv("DEMO_MODE")
    assert client.post("/demo/fraud", content="{", headers={"Content-Type": "application/json"}).status_code == 404
    assert client.post("/demo/reset").status_code == 404
    assert bank.get_balance(1) == 100_000


def test_demo_reset_keeps_chord_and_clears_transfers(enrolled):
    request = confirm(enrolled)
    assert enrolled.post("/demo/fraud", json={"amount": 20_000}).status_code == 200
    assert enrolled.post("/demo/reset").status_code == 200
    assert bank.get_balance(1) == 100_000
    assert reconcile(1) == []
    assert auditlog.confirmed_events() == []
    assert auditlog.verify_chain()
    assert chords.verify(1, CHORD)
    assert proposals.get_proposal(request["proposal_id"]) is None



def test_old_debit_does_not_take_a_later_confirmation(client):
    assert client.post("/demo/fraud", json={"amount": 20_000}).status_code == 200
    with closing(sqlite3.connect(bank.DB_PATH)) as connection, connection:
        connection.execute("UPDATE transactions SET created_at = '2000-01-01 00:00:00'")
    confirm(client, to_id=4, amount=20_000)
    assert [row["status"] for row in reconcile(1)] == ["mismatch", "matched"]
