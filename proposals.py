"""Keep transfer proposals in memory for two minutes."""

import hashlib
import json
from threading import Lock
from time import time
from uuid import uuid4

_proposals = {}
_lock = Lock()


def _copy(proposal):
    return {**proposal, "flags": proposal["flags"].copy()}


def create_proposal(from_id, to_id, amount, validation):
    """Store the verified transfer details and return a copy of the proposal."""
    transfer = {
        "from_id": from_id,
        "to_id": to_id,
        "amount": amount,
        "recipient_name": validation["recipient_name"],
        "recipient_bank": validation["recipient_bank"],
    }
    canonical = json.dumps(transfer, sort_keys=True, separators=(",", ":"))
    with _lock:
        now = time()
        expired = [key for key, value in _proposals.items() if value["expires_at"] <= now]
        for key in expired:
            del _proposals[key]

        proposal_id = str(uuid4())
        proposal = {
            **transfer,
            "proposal_id": proposal_id,
            "proposal_hash": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            "flags": list(validation["flags"]),
            "expires_at": now + 120,
            "used": False,
        }
        _proposals[proposal_id] = proposal
        return _copy(proposal)


def get_proposal(proposal_id):
    """Return a copy of a live proposal, or None if it is missing or expired."""
    with _lock:
        proposal = _proposals.get(proposal_id)
        if proposal is None:
            return None
        if proposal["expires_at"] <= time():
            del _proposals[proposal_id]
            return None
        return _copy(proposal)
