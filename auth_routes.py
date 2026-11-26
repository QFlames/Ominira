"""Expose enrollment and status for the demo sender."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StrictInt

import bank
import chords

router = APIRouter()


class Enrollment(BaseModel):
    chords: list[StrictInt]


def demo_sender_id():
    senders = [
        account for account in bank.find_accounts_by_name("Demo User")
        if account["match_type"] == "exact" and account["name"].casefold() == "demo user"
    ]
    return senders[0]["id"] if len(senders) == 1 else None


@router.post("/auth/chord/enroll")
def enroll(request: Enrollment):
    user_id = demo_sender_id()
    if user_id is None:
        raise HTTPException(404, "Could not identify a single Demo User account.")
    try:
        chords.enroll(user_id, request.chords)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except chords.AlreadyEnrolled:
        raise HTTPException(409, "A PassChord is already enrolled.") from None
    return {"enrolled": True}


@router.get("/auth/chord/status")
def status():
    user_id = demo_sender_id()
    return {"enrolled": user_id is not None and chords.is_enrolled(user_id)}


async def redact_credential_errors(request: Request, error: RequestValidationError):
    if request.url.path in {
        "/auth/chord/enroll", "/confirm", "/observer/settings", "/observer/revoke",
    }:
        return JSONResponse(status_code=422, content={"detail": "Check the request format."})
    return await request_validation_exception_handler(request, error)
