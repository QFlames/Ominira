"""Parse transfer requests using a fixed vocabulary and number grammar."""

import re

SMALL = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen".split(),
    range(20),
))
TENS = dict(zip(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(),
    range(20, 100, 10),
))
SCALES = {"million": 1_000_000, "thousand": 1_000}
DIGITS = re.compile(r"n?([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(k?)")
VERBS = {"send", "transfer", "pay", "give"}


def _under_thousand(words):
    value = 0
    if len(words) >= 2 and words[1] == "hundred":
        lead = SMALL.get(words[0], 0)
        if not 1 <= lead <= 9:
            raise ValueError
        value = lead * 100
        words = words[2:]
        if not words:
            return value
        if words[0] == "and":
            words = words[1:]
    if len(words) == 1 and words[0] in SMALL:
        if value and SMALL[words[0]] == 0:
            raise ValueError
        return value + SMALL[words[0]]
    if words and words[0] in TENS:
        value += TENS[words[0]]
        if len(words) == 1:
            return value
        if len(words) == 2 and 1 <= SMALL.get(words[1], 0) <= 9:
            return value + SMALL[words[1]]
    raise ValueError


def _parse_amount(text):
    text = " ".join(re.sub(r"\bnaira\b", " ", text).split())
    numeric = DIGITS.fullmatch(text)
    if numeric:
        digits, suffix = numeric.groups()
        return int(digits.replace(",", "")) * (1_000 if suffix else 1)

    words = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", text).split()
    total = 0
    for scale, multiplier in SCALES.items():
        if scale in words:
            index = words.index(scale)
            group = _under_thousand(words[:index])
            if group == 0:
                raise ValueError
            total += group * multiplier
            words = words[index + 1:]
    if total and words and words[0] == "and":
        words = words[1:]
        if not words:
            raise ValueError
    return total + _under_thousand(words) if words or not total else total


def parse_intent(text):
    """Return a positive whole-naira amount and a recipient query, or an error."""
    parts = text.casefold().strip().rstrip(".!?").split(maxsplit=1)
    if not parts or parts[0] not in VERBS:
        return {"ok": False, "message": "Start with send, transfer, pay, or give."}

    request = parts[1].strip() if len(parts) == 2 else ""
    fields = re.split(r"\bto\b", request, maxsplit=1)
    amount_text, recipient = (part.strip() for part in (fields + [""])[:2])

    if len(fields) == 1 and parts[0] in {"pay", "give"}:
        tokens = request.split()
        for index, token in enumerate(tokens[1:], start=1):
            if token in SMALL or token in TENS or DIGITS.fullmatch(token):
                recipient = " ".join(tokens[:index])
                amount_text = " ".join(tokens[index:])
                break

    if not amount_text:
        return {"ok": False, "message": "Say how much you want to send."}
    if not recipient:
        return {"ok": False, "message": "Say who you want to send money to."}
    try:
        amount = _parse_amount(amount_text)
    except ValueError:
        return {"ok": False, "message": "Say the amount as a whole number of naira."}
    if amount <= 0:
        return {"ok": False, "message": "The amount must be greater than zero."}
    return {"ok": True, "amount": amount, "recipient_query": recipient}
