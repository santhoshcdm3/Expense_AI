from datetime import datetime, timedelta
from pathlib import Path
import re
from pydantic import BaseModel, Field
import spacy

_NLP = None
DEFAULT_MODEL_PATH = str(Path(__file__).resolve().parent / "expense_custom_model")

KNOWN_PEOPLE = [
    "ramya",
    "family",
    "manikandan rd",
    "santhosh",
    "mohamed",
    "gowtham",
    "vinoth",
    "priya",
    "subasri",
    "manikandan rtr",
    "eswari",
    "kanu priya",
]

KNOWN_BANKS = ["hdfc", "sbi", "icici", "axis", "scapia"]
KNOWN_MODES = ["upi", "card", "cash"]
KNOWN_DATES = [
    "day before yesterday",
    "yesterday",
    "today",
    "last week",
    "this morning",
    "last night",
]

KNOWN_DESCRIPTIONS = [
    "lunch",
    "dinner",
    "shopping",
    "movie tickets",
    "groceries",
    "fuel",
    "snacks",
    "coffee",
    "rent",
    "electricity bill",
    "tea",
    "hunger box",
    "hb",
    "food",
    "hotel",
    "petrol",
    "rentpay",
    "rentpay subsari",
    "amazon",
    "flipkart",
    "online order",
    "swiggy order",
    "swiggy",
    "zomato order",
    "zomato",
    "bus",
    "zepto",
    "paani poori",
    "juice",
    "dress",
    "biryani",
    "parking",
    "rent pay",
    "train ticket",
    "biriyani",
    "soap",
    "apartment current bill",
    "rice",
    "tablet",
    "wifi",
    "coke",
    "grocery",
    "hair cut",
    "jio recharge",
    "milk",
    "poratta",
    "tea & snacks",
    "chips",
    "current bill",
    "egg",
    "grill",
    "home wifi",
    "soup",
    "water",
    "amma phn recharge",
    "bus ticket",
    "cake",
    "eve snacks",
    "flikart",
    "irctc wallet - appa",
    "medicine",
    "appa phn recharge",
    "bike insurance",
    "biscuit",
    "chicken rice",
    "chocolate",
    "corn",
    "home wifi recharge",
    "house hold",
    "ice cream",
    "icecream",
    "mobile emi",
    "others",
    "pant",
    "pizza",
    "rent pay 1",
    "self phn recharge",
    "speaker",
    "train",
    "water wash",
    "wifi recharge",
    "amazon order",
    "amzon",
    "appa irctc wallet",
    "bike service",
    "flipkart grocery",
    "fod",
    "fried rice",
    "fruits",
    "haircut",
    "hathway",
    "headphone",
    "headphones",
    "home current bill",
    "idly",
    "irctc wallet appa",
    "maggie",
    "meesho",
    "mobile",
    "movie",
    "order 1",
    "paani",
    "party",
    "phn recharge - amma",
    "phone case",
    "podi",
    "power bank",
    "recharge",
    "santhiya dress",
    "shoe",
    "sis phn recharge",
    "slipper",
    "snacks + dinner",
    "subsari food",
    "sweet",
    "t shirt",
    "vada",
    "water can",
    "zomoto",
]

RELATIVE_DATE_MAP = {
    "today": 0,
    "this morning": 0,
    "yesterday": -1,
    "last night": -1,
    "day before yesterday": -2,
    "last week": -7,
}


class ExpensePayload(BaseModel):
    P2_FOR_PERSONS: str
    P2_EXPENSE_DATE: str
    P2_DESCRIPTION: str
    P2_AMOUNT: float | None = Field(default=None, gt=0)
    P2_PAID_BY: str = "santhosh"
    P2_EXPENSE_TYPE: str
    P2_SUB_TYPE: str
    P2_CREATED_BY: str = "santhosh"


def get_model(model_path: str = DEFAULT_MODEL_PATH):
    """Load and cache the trained spaCy model."""
    global _NLP
    if _NLP is None:
        _NLP = spacy.load(model_path)
    return _NLP


def _normalize_date(raw_date: str | None, reference_date: datetime | None = None) -> str:
    ref = reference_date or datetime.now()
    if not raw_date:
        return ref.strftime("%d/%m/%Y")

    cleaned = re.sub(r"^\s*on\s+", "", raw_date.strip().lower())
    if cleaned in RELATIVE_DATE_MAP:
        return (ref + timedelta(days=RELATIVE_DATE_MAP[cleaned])).strftime("%d/%m/%Y")

    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return ref.strftime("%d/%m/%Y")


def extract_expense_entities(
    text: str, model_path: str = DEFAULT_MODEL_PATH
) -> dict[str, list[str]]:
    """Extract entities from expense text grouped by label."""
    nlp = get_model(model_path)
    doc = nlp(text)

    entities: dict[str, list[str]] = {}
    for ent in doc.ents:
        entities.setdefault(ent.label_, []).append(ent.text)

    return entities


def _extract_amount(text: str, ner_amounts: list[str]) -> float | None:
    for candidate in ner_amounts:
        m = re.search(r"\b\d+(?:,\d{3})*(?:\.\d+)?\b", candidate)
        if m:
            val = float(m.group(0).replace(",", ""))
            if val > 0:
                return val

    text_without_dates = re.sub(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{2}/\d{2}/\d{4}\b", " ", text)
    m = re.search(
        r"(?:rs\.?|inr|₹)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)", text_without_dates, re.IGNORECASE
    )
    if m:
        val = float(m.group(1).replace(",", ""))
        if val > 0:
            return val

    return None


def _extract_persons(
    lower: str, ner_persons: list[str], active_user: str
) -> tuple[str, bool]:
    """Return (for_persons, is_missing)."""
    persons_list: list[str] = []
    for item in ner_persons:
        for part in item.split(","):
            name = part.strip().lower()
            if name in KNOWN_PEOPLE and name not in persons_list:
                persons_list.append(name)

    if not persons_list:
        for person in sorted(KNOWN_PEOPLE, key=len, reverse=True):
            if re.search(r"(?<!\w)" + re.escape(person) + r"(?!\w)", lower):
                if person not in persons_list:
                    persons_list.append(person)

    if persons_list:
        return ",".join(persons_list), False
    return active_user, True


def _extract_date(lower: str, ner_dates: list[str]) -> tuple[str, bool]:
    """Return (formatted_date, is_missing)."""
    raw_date = ner_dates[0].strip() if ner_dates else None
    found = raw_date is not None

    if not raw_date:
        m_date = re.search(
            r"\b(?:\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}|day before yesterday|yesterday|today|last week|this morning|last night)\b",
            lower,
        )
        if m_date:
            raw_date = m_date.group(0)
            found = True

    return _normalize_date(raw_date), not found


def _extract_description(text: str, ner_descriptions: list[str]) -> tuple[str, bool]:
    """Return (description, is_missing)."""
    lower = text.lower()
    excluded_words = set(KNOWN_PEOPLE) | set(KNOWN_BANKS) | set(KNOWN_MODES) | set(KNOWN_DATES)

    for candidate in ner_descriptions:
        cleaned = candidate.strip().lower()
        if cleaned and cleaned not in excluded_words and not re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
            return cleaned, False

    matched = [
        d
        for d in KNOWN_DESCRIPTIONS
        if re.search(r"(?<!\w)" + re.escape(d.lower()) + r"(?!\w)", lower)
    ]
    if matched:
        return max(matched, key=len).lower(), False

    m_desc = re.search(
        r"\bfor\s+([a-zA-Z0-9\s_+-]+?)(?:\s+(?:with|in|using|on|paid)\b|$)", lower
    )
    if m_desc:
        candidate = m_desc.group(1).strip()
        if candidate not in excluded_words:
            return candidate, False

    return "general", True


def _extract_expense_type(lower: str, ner_types: list[str]) -> tuple[str, bool]:
    """Return (expense_type, is_missing)."""
    bank_match = next(
        (b for b in KNOWN_BANKS if re.search(r"\b" + re.escape(b) + r"\b", lower)), None
    )
    if bank_match:
        return bank_match, False

    for b in ner_types:
        b_clean = b.strip().lower()
        if b_clean in KNOWN_BANKS:
            return b_clean, False

    return "general", True


def _extract_sub_type(lower: str, ner_sub_types: list[str]) -> tuple[str, bool]:
    """Return (sub_type, is_missing)."""
    mode_match = next(
        (m for m in KNOWN_MODES if re.search(r"\b" + re.escape(m) + r"\b", lower)), None
    )
    if mode_match:
        return mode_match, False

    for m in ner_sub_types:
        m_clean = m.strip().lower()
        if m_clean in KNOWN_MODES:
            return m_clean, False

    return "cash", True


def parse_expense_spacy(
    text: str,
    model_path: str = DEFAULT_MODEL_PATH,
    session_user: str = "santhosh",
) -> tuple[ExpensePayload, list[str]]:
    """Convert extracted spaCy NER entities into ExpensePayload and list any missing fields."""
    raw = extract_expense_entities(text, model_path=model_path)
    lower = text.lower()
    active_user = session_user.strip().lower() or "santhosh"
    missing_fields: list[str] = []

    for_persons, persons_missing = _extract_persons(lower, raw.get("P2_FOR_PERSONS", []), active_user)
    if persons_missing:
        missing_fields.append("P2_FOR_PERSONS")

    exp_date, date_missing = _extract_date(lower, raw.get("P2_EXPENSE_DATE", []))
    if date_missing:
        missing_fields.append("P2_EXPENSE_DATE")

    description, desc_missing = _extract_description(text, raw.get("P2_DESCRIPTION", []))
    if desc_missing:
        missing_fields.append("P2_DESCRIPTION")

    amount = _extract_amount(text, raw.get("P2_AMOUNT", []))
    if amount is None:
        missing_fields.append("P2_AMOUNT")

    expense_type, type_missing = _extract_expense_type(lower, raw.get("P2_EXPENSE_TYPE", []))
    if type_missing:
        missing_fields.append("P2_EXPENSE_TYPE")

    sub_type, sub_type_missing = _extract_sub_type(lower, raw.get("P2_SUB_TYPE", []))
    if sub_type_missing:
        missing_fields.append("P2_SUB_TYPE")

    # P2_PAID_BY and P2_CREATED_BY are fixed to "santhosh"
    paid_by = "santhosh"
    created_by = "santhosh"

    payload = ExpensePayload(
        P2_FOR_PERSONS=for_persons,
        P2_EXPENSE_DATE=exp_date,
        P2_DESCRIPTION=description,
        P2_AMOUNT=amount,
        P2_PAID_BY=paid_by,
        P2_EXPENSE_TYPE=expense_type,
        P2_SUB_TYPE=sub_type,
        P2_CREATED_BY=created_by,
    )
    return payload, missing_fields


def get_expense_payload(
    text: str,
    model_path: str = DEFAULT_MODEL_PATH,
    session_user: str = "santhosh",
) -> dict:
    """Return payload dictionary plus a 'missing_fields' list for any absent data."""
    payload, missing_fields = parse_expense_spacy(
        text,
        model_path=model_path,
        session_user=session_user,
    )
    data = payload.model_dump()
    data["missing_fields"] = missing_fields
    return data


if __name__ == "__main__":
    sample = "paid 30000 rs kanu priya"
    print("Entities:", extract_expense_entities(sample))
    print("Payload:", get_expense_payload(sample))