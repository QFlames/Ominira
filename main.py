from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

import bank
from resolver import resolve_intent


@asynccontextmanager
async def lifespan(app):
    bank.seed_demo_data()
    yield


app = FastAPI(lifespan=lifespan)


class IntentRequest(BaseModel):
    text: str


@app.get("/")
def home():
    return {"message": "Blind-Safe Banking Layer is running"}


@app.post("/intent")
def intent(request: IntentRequest):
    result = resolve_intent(request.text)
    if not result["ok"]:
        return result

    senders = [
        account for account in bank.find_accounts_by_name("Demo User")
        if account["match_type"] == "exact" and account["name"].casefold() == "demo user"
    ]
    if len(senders) != 1:
        return {"ok": False, "message": "Could not identify a single Demo User account."}
    return {**result, "sender_id": senders[0]["id"]}


@app.get("/accounts")
def accounts():
    return bank.list_accounts()
