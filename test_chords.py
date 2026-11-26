import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

import auditlog
import bank
import chords
import proposals
from main import app

CORRECT = [1, 4, 2, 3, 4, 1]
WRONG = [4, 4, 3, 2, 1, 1]


@pytest.fixture
def client(tmp_path, monkeypatch):
    for module, name in [(bank, "bank.db"), (auditlog, "audit.db"), (chords, "auth.db")]:
        monkeypatch.setattr(module, "DB_PATH", tmp_path / name)
    monkeypatch.setattr(proposals, "_proposals", {})
    monkeypatch.delenv("DEMO_ALLOW_SIMULATED", raising=False)
    with TestClient(app) as test_client:
        yield test_client


def enroll(client):
    assert client.get("/auth/chord/status").json() == {"enrolled": False}
    assert client.post("/auth/chord/enroll", json={"chords": CORRECT}).json() == {
        "enrolled": True,
    }
    assert client.get("/auth/chord/status").json() == {"enrolled": True}


def propose(client):
    proposal = client.post("/propose", json={"amount": 5000, "to_id": 2}).json()
    assert proposal["ok"]
    return {
        "proposal_id": proposal["proposal_id"],
        "approval": {"type": "passchord", "proposal_hash": proposal["proposal_hash"]},
    }


def confirm(client, request, values):
    data = {**request, "approval": {**request["approval"], "chords": values}}
    return client.post("/confirm", json=data).json()


def test_passchord_confirmation_and_storage(client):
    enroll(client)
    request = propose(client)
    assert confirm(client, request, WRONG) == {"ok": False, "message": "That chord was not right."}
    assert not proposals.get_proposal(request["proposal_id"])["used"]
    receipt = confirm(client, request, CORRECT)
    assert receipt["approval_mode"] == "PASSCHORD"
    assert receipt["new_balance"] == 95_000
    with closing(sqlite3.connect(chords.DB_PATH)) as connection:
        user_id, salt, digest, failures, locked_until = connection.execute(
            "SELECT * FROM passchords"
        ).fetchone()
    assert (user_id, failures, locked_until) == (1, 0, 0)
    assert isinstance(salt, bytes) and len(salt) == 16
    assert isinstance(digest, bytes) and len(digest) == 64
    auth_bytes = chords.DB_PATH.read_bytes()
    for values in (CORRECT, WRONG):
        assert bytes(values) not in auth_bytes
        assert json.dumps(values).encode() not in auth_bytes
    with closing(sqlite3.connect(auditlog.DB_PATH)) as connection:
        events = [(kind, json.loads(data)) for kind, data in connection.execute(
            "SELECT event_type, details_json FROM audit_log ORDER BY id"
        )]
    assert [kind for kind, _ in events] == [
        "proposal_created", "confirm_rejected", "transfer_confirmed",
    ]
    assert events[1][1] == {"proposal_id": request["proposal_id"], "reason": "bad_chord"}
    assert all("chords" not in details for _, details in events)
    assert auditlog.verify_chain()


def test_lockout_persists_across_proposals(client, monkeypatch):
    now = 100
    monkeypatch.setattr(chords, "time", lambda: now)
    enroll(client)
    request = propose(client)
    for _ in range(3):
        assert confirm(client, request, WRONG)["message"] == "That chord was not right."
    now = 159
    other_request = propose(client)
    assert confirm(client, other_request, CORRECT)["message"] == (
        "Too many tries. Please wait a minute."
    )
    assert bank.get_balance(1) == 100_000
    now = 160
    assert confirm(client, other_request, CORRECT)["ok"] is True


def test_hash_must_also_match(client):
    enroll(client)
    request = propose(client)
    request["approval"]["proposal_hash"] = "wrong"
    assert "hash does not match" in confirm(client, request, CORRECT)["message"]
    assert bank.get_balance(1) == 100_000


def test_simulation_requires_enabled_setting(client, monkeypatch):
    request = propose(client)
    request["approval"]["type"] = "simulated"
    monkeypatch.setenv("DEMO_ALLOW_SIMULATED", "0")
    assert "disabled" in client.post("/confirm", json=request).json()["message"]
    assert bank.get_balance(1) == 100_000
    monkeypatch.setenv("DEMO_ALLOW_SIMULATED", "1")
    assert client.post("/confirm", json=request).json()["approval_mode"] == "SIMULATED"


def test_invalid_inputs_do_not_echo_credentials(client):
    malformed = ["private-value"] * 6
    enrollment = client.post("/auth/chord/enroll", json={"chords": malformed})
    confirmation = client.post("/confirm", json={
        "approval": {"type": "passchord", "chords": malformed},
    })
    for response in (enrollment, confirmation):
        assert response.status_code == 422
        assert "private-value" not in response.text


def test_enrollment_cannot_replace_an_existing_chord(client):
    enroll(client)
    rejected = client.post("/auth/chord/enroll", json={"chords": WRONG})
    assert rejected.status_code == 409
    assert confirm(client, propose(client), CORRECT)["ok"] is True
