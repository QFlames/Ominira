"""Validate and execute an approval for a stored proposal."""

from os import getenv
from typing import Any

import bank
import chords
from auditlog import append_event
from proposals import edit_proposal, is_expired
from pydantic import BaseModel
from validator import validate_transfer


class Approval(BaseModel):
    type: str
    proposal_hash: str
    chords: Any = None


class ConfirmRequest(BaseModel):
    proposal_id: str
    approval: Approval


def _reject(proposal_id, message, *, reason=None):
    append_event("confirm_rejected", {"proposal_id": proposal_id, "reason": reason or message})
    return {"ok": False, "message": message}


def confirm_transfer(request):
    proposal_id = request.proposal_id
    with edit_proposal(proposal_id) as proposal:
        if proposal is None:
            return _reject(proposal_id, "That proposal does not exist.")
        if proposal["used"]:
            return _reject(proposal_id, "That proposal was already used.")
        if is_expired(proposal):
            return _reject(proposal_id, "That proposal expired. Create a new proposal.")
        mode = request.approval.type
        if mode not in {"simulated", "passchord"}:
            return _reject(proposal_id, "This demo only accepts simulated approval or PassChord.")
        if mode == "simulated" and getenv("DEMO_ALLOW_SIMULATED", "1") != "1":
            return _reject(proposal_id, "Simulated approval is disabled.")
        if request.approval.proposal_hash != proposal["proposal_hash"]:
            return _reject(proposal_id, "The approval hash does not match this proposal.")

        from_id, to_id, amount = proposal["from_id"], proposal["to_id"], proposal["amount"]
        if mode == "passchord":
            try:
                matched = chords.verify(from_id, request.approval.chords)
            except chords.ChordLocked:
                return _reject(proposal_id, "Too many tries. Please wait a minute.", reason="bad_chord")
            if not matched:
                return _reject(proposal_id, "That chord was not right.", reason="bad_chord")

        validation = validate_transfer(from_id, to_id, amount)
        if not validation["ok"]:
            return _reject(proposal_id, " ".join(validation["reasons"]))
        if any(
            validation[field] != proposal[field]
            for field in ("recipient_name", "recipient_bank")
        ):
            return _reject(proposal_id, "The recipient details changed. Create a new proposal.")
        if is_expired(proposal):
            return _reject(proposal_id, "That proposal expired. Create a new proposal.")

        try:
            bank.transfer(from_id, to_id, amount)
        except ValueError as error:
            return _reject(proposal_id, f"The transfer could not be completed. {error}.")

        proposal["used"] = True
        append_event("transfer_confirmed", {
            "proposal_id": proposal_id,
            "proposal_hash": proposal["proposal_hash"],
            "from": from_id,
            "to": to_id,
            "amount": amount,
        })
        balance = bank.get_balance(from_id)
        given_names, _, last_name = proposal["recipient_name"].rpartition(" ")
        name = f"{last_name} {given_names}".strip()
        return {
            "ok": True,
            "approval_mode": mode.upper(),
            "new_balance": balance,
            "readback_speech": (
                f"Done. {amount:,} naira sent to {name}. "
                f"Your new balance is {balance:,} naira."
            ),
        }
