import os
import re

FASTAPI_BASE_URL = os.getenv("FASTAPI_BASE_URL", "http://localhost:8000").rstrip("/")

PERSON_ID_MAP = {
    "santhosh": 100,
    "mohamed": 101,
    "gowtham": 102,
    "vinoth": 103,
    "ramya": 104,
    "subasri": 105,
    "manikandan rs": 106,
    "manikandan rtr": 107,
    "family": 108,
    "eswari": 109,
    "priya": 111,
}

PERSON_ALIASES = {
    "subsari": "subasri",
    "subashri": "subasri",
    "mani rs": "manikandan rs",
    "manikandan": "manikandan rs",
    "mani rtr": "manikandan rtr",
    "mani": "manikandan rs",
}

EXPENSE_TYPE_MAP = {
    "bank of india": 1,
    "axis bank": 2,
    "test 1": 4,
    "indian bank": 21,
    "tata neu": 500,
    "axis indian oil": 501,
    "icic": 502,
    "sbi cash back": 503,
    "federal scapia": 504,
    "boi_acc": 505,
}

EXPENSE_TYPE_ALIASES = {
    "hdfc": "tata neu",
    "hdfc tata neu": "tata neu",
    "neu": "tata neu",
    "axis": "axis indian oil",
    "axis card": "axis indian oil",
    "indian oil": "axis indian oil",
    "icici": "icic",
    "icici card": "icic",
    "sbi": "sbi cash back",
    "sbi card": "sbi cash back",
    "sbi cashback": "sbi cash back",
    "scapia": "federal scapia",
    "federal": "federal scapia",
    "federal card": "federal scapia",
    "boi": "boi_acc",
    "boi acc": "boi_acc",
    "indian": "indian bank",
    "test": "test 1",
    "general": "test 1",
}

DEFAULT_PAID_BY = 100
DEFAULT_CREATED_BY = "santhosh"

INTENT_ROUTES = {
    "ADD_EXPENSE": {
        "method": "POST",
        "endpoint": "/add-exp",
        "url": f"{FASTAPI_BASE_URL}/add-exp",
    },
    "GET_EXPENSE": {
        "method": "GET",
        "endpoint": "/fetch-exp-day3",
        "url": f"{FASTAPI_BASE_URL}/fetch-exp-day3",
    },
    "GET_CARD_EXPENSE": {
        "method": "GET",
        "endpoint": "/fetch-exp-day3",
        "url": f"{FASTAPI_BASE_URL}/fetch-exp-day3",
    },
    "GET_DATE_RANGE": {
        "method": "GET",
        "endpoint": "/fetch-exp-day3",
        "url": f"{FASTAPI_BASE_URL}/fetch-exp-day3",
    },
    "GET_PERSON_EXPENSE": {
        "method": "GET",
        "endpoint": "/fetch-expspt-day3",
        "url": f"{FASTAPI_BASE_URL}/fetch-expspt-day3",
    },
}


def resolve_person_ids(value):
    if isinstance(value, int):
        return [value]

    if isinstance(value, (list, tuple, set)):
        raw_items = list(value)
    else:
        text = str(value or "").strip()
        if not text:
            return []
        raw_items = [
            part.strip()
            for part in re.split(r",|\s+and\s+|\s*&\s*", text, flags=re.IGNORECASE)
            if part.strip()
        ]

    resolved = []
    for item in raw_items:
        if isinstance(item, int):
            pid = item
        else:
            low = str(item).strip().lower()
            if low.isdigit():
                pid = int(low)
            else:
                canonical = PERSON_ALIASES.get(low, low)
                pid = PERSON_ID_MAP.get(canonical, item)
        if pid not in resolved:
            resolved.append(pid)

    return resolved


def resolve_expense_type_id(value):
    if isinstance(value, int):
        return value
    text = str(value or "").strip().lower()
    if not text:
        return value
    if text.isdigit():
        return int(text)
    canonical = EXPENSE_TYPE_ALIASES.get(text, text)
    return EXPENSE_TYPE_MAP.get(canonical, value)


def prepare_payload(intent: str, payload: dict) -> dict:
    data = dict(payload or {})
    data.pop("missing_fields", None)

    if "P2_FOR_PERSONS" in data:
        person_list = resolve_person_ids(data["P2_FOR_PERSONS"])
        if person_list:
            data["P2_FOR_PERSONS"] = (
                person_list[0] if len(person_list) == 1 else person_list
            )

    if intent == "ADD_EXPENSE":
        if "P2_PAID_BY" in data:
            paid_list = resolve_person_ids(data["P2_PAID_BY"])
            int_ids = [x for x in paid_list if isinstance(x, int)]
            data["P2_PAID_BY"] = int_ids[0] if int_ids else DEFAULT_PAID_BY

        if "P2_EXPENSE_TYPE" in data:
            data["P2_EXPENSE_TYPE"] = resolve_expense_type_id(data["P2_EXPENSE_TYPE"])

        data.setdefault("P2_PAID_BY", DEFAULT_PAID_BY)
        data.setdefault("P2_CREATED_BY", DEFAULT_CREATED_BY)

    return data


def find_API(intents: str, payload: dict):
    route = INTENT_ROUTES.get(intents)
    if not route:
        return None

    return {
        "intent": intents,
        "method": route["method"],
        "endpoint": route["endpoint"],
        "url": route["url"],
        "payload": prepare_payload(intents, payload),
    }