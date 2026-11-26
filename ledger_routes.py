"""Expose owner ledger alerts and demo-bank controls."""

import sqlite3
from contextlib import closing
from os import getenv

from fastapi import APIRouter, HTTPException
from fastapi.routing import APIRoute
from pydantic import BaseModel, StrictInt

import auditlog
import bank
from auth_routes import demo_sender_id
from ledger import reconcile
from proposals import locked_store

router = APIRouter()


class DemoRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def guarded(request):
            if getenv("DEMO_MODE") != "1":
                raise HTTPException(404, "Not found.")
            return await handler(request)

        return guarded


demo_router = APIRouter(prefix="/demo", route_class=DemoRoute)


class FraudRequest(BaseModel):
    amount: StrictInt


@router.get("/ledger/alerts")
def alerts():
    mismatches = []
    for item in reconcile(demo_sender_id()):
        if item["status"] == "mismatch":
            mismatches.append({
                **item,
                "readback_speech": (
                    f"The bank shows a payment of {item['amount']:,} naira to "
                    f"{item['recipient_name']} that this app did not approve."
                ),
            })
    return {"alerts": mismatches}


@demo_router.post("/fraud")
def fraud(request: FraudRequest):
    with locked_store():
        sender_id = demo_sender_id()
        recipients = [
            item["id"] for item in bank.find_accounts_by_name("Musa Ibrahim")
            if item["name"].casefold() == "musa ibrahim"
        ]
        if sender_id is None or len(recipients) != 1:
            raise HTTPException(409, "Could not identify the demo accounts.")
        try:
            bank.transfer(sender_id, recipients[0], request.amount)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
    return {"ok": True}


@demo_router.post("/reset")
def reset():
    with locked_store() as proposals:
        auditlog.initialize()
        owner_id = demo_sender_id()
        accounts = bank.DEMO_ACCOUNTS
        if owner_id is not None and owner_id != accounts[0][0]:
            original_id = accounts[0][0]
            id_swap = {original_id: owner_id, owner_id: original_id}
            accounts = [(id_swap.get(row[0], row[0]), *row[1:]) for row in accounts]
        with closing(sqlite3.connect(bank.DB_PATH)) as connection, connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("ATTACH DATABASE ? AS audit", (str(auditlog.DB_PATH),))
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM transactions")
            connection.execute("DELETE FROM accounts")
            connection.executemany("INSERT INTO accounts VALUES (?, ?, ?, ?)", accounts)
            connection.execute("DELETE FROM audit.audit_log")
        proposals.clear()
    return {"ok": True}
