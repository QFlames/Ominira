"""Turn a parsed recipient name into a single bank account."""

from bank import find_accounts_by_name
from parser import parse_intent


def resolve_intent(text):
    """Return one matched recipient or explain why the request needs clarification."""
    intent = parse_intent(text)
    if not intent["ok"]:
        return intent

    accounts = find_accounts_by_name(intent["recipient_query"])
    if not accounts:
        return {"ok": False, "message": "No account matches that recipient name."}
    if len(accounts) > 1:
        return {
            "ok": False,
            "message": "Several accounts match. Say the recipient's full name.",
            "candidates": accounts,
        }

    recipient = accounts[0]
    return {
        "ok": True,
        "amount": intent["amount"],
        "recipient_id": recipient["id"],
        "recipient_name": recipient["name"],
        "recipient_bank": recipient["bank_name"],
        "match_type": recipient["match_type"],
    }
