from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt

import bank
from auditlog import append_event
from auth_routes import demo_sender_id as _demo_sender_id
from auth_routes import redact_credential_errors, router as auth_router
from confirmations import ConfirmRequest, confirm_transfer
from ledger_routes import demo_router, router as ledger_router
from observer import router as observer_router
from proposals import create_proposal
from resolver import resolve_intent
from validator import validate_transfer

SPOKEN_WARNINGS = {
    "large amount": "This is a large amount.",
    "new recipient": "This is a new recipient.",
}


@asynccontextmanager
async def lifespan(app):
    bank.seed_demo_data()
    yield


app = FastAPI(lifespan=lifespan)
for router in (auth_router, ledger_router, observer_router, demo_router):
    app.include_router(router)
app.add_exception_handler(RequestValidationError, redact_credential_errors)
app.mount("/app", StaticFiles(directory=Path(__file__).with_name("static"), html=True))


class IntentRequest(BaseModel):
    text: str


class ProposalRequest(BaseModel):
    amount: StrictInt
    to_id: StrictInt = Field(ge=-(2**63), le=2**63 - 1)


@app.get("/")
def home(request: Request):
    return RedirectResponse("/app/?demo=1" if request.query_params.get("demo") == "1" else "/app/")


@app.post("/intent")
def intent(request: IntentRequest):
    result = resolve_intent(request.text)
    if not result["ok"]:
        return result

    sender_id = _demo_sender_id()
    if sender_id is None:
        return {"ok": False, "message": "Could not identify a single Demo User account."}
    return {**result, "sender_id": sender_id}


@app.get("/accounts")
def accounts():
    return bank.list_accounts()


class ProposalAccepted(BaseModel):
    ok: Literal[True]
    proposal_id: str
    proposal_hash: str
    flags: list[str]
    readback_text: str
    readback_speech: str


class ProposalRejected(BaseModel):
    ok: Literal[False]
    reasons: list[str]
    readback_speech: str


@app.post("/propose", response_model=ProposalAccepted | ProposalRejected)
def propose(
    request: ProposalRequest = Body(openapi_examples={
        "demo": {"summary": "Send 5,000 naira to Tunde", "value": {"amount": 5000, "to_id": 2}},
    }),
):
    sender_id = _demo_sender_id()
    details = {"from_id": sender_id, "to_id": request.to_id, "amount": request.amount}
    if sender_id is None:
        validation = {"ok": False, "reasons": ["Could not identify a single Demo User account."]}
    else:
        validation = validate_transfer(sender_id, request.to_id, request.amount)

    if not validation["ok"]:
        reasons = validation["reasons"]
        append_event("proposal_rejected", {**details, "reasons": reasons})
        return {
            "ok": False,
            "reasons": reasons,
            "readback_speech": "I can't propose this transfer. " + " ".join(reasons),
        }

    proposal = create_proposal(sender_id, request.to_id, request.amount, validation)
    proposal_id = proposal["proposal_id"]
    proposal_hash = proposal["proposal_hash"]
    flags = proposal["flags"]
    append_event("proposal_created", {
        **details, "proposal_id": proposal_id, "proposal_hash": proposal_hash, "flags": flags,
    })

    name = proposal["recipient_name"]
    given_names, separator, last_name = name.rpartition(" ")
    display_name = f"{last_name} {given_names}".strip().upper() if separator else name.upper()
    recipient_bank = proposal["recipient_bank"]
    amount = f"{proposal['amount']:,}"
    speech = f"Send {amount} naira to {name} at {recipient_bank}."
    warnings = [SPOKEN_WARNINGS[flag] for flag in flags]
    return {
        "ok": True,
        "proposal_id": proposal_id,
        "proposal_hash": proposal_hash,
        "flags": flags,
        "readback_text": f"Send \u20a6{amount} to {display_name}, {recipient_bank}. Confirm?",
        "readback_speech": " ".join([speech, *warnings, "Confirm?"]),
    }


@app.post("/confirm", response_model=dict)
def confirm(
    request: ConfirmRequest = Body(openapi_examples={
        "demo": {
            "summary": "Copy the proposal ID and hash from POST /propose",
            "value": {
                "proposal_id": "paste-proposal-id-here",
                "approval": {"type": "simulated", "proposal_hash": "paste-proposal-hash-here"},
            },
        },
    }),
):
    return confirm_transfer(request)
