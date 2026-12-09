from datetime import datetime, timedelta
import requests

from entity_extraction.entity_extract_prg import get_expense_payload
from nlp_engine.intent_finder import find_intent
from nlp_engine.text_preprocess import process_nlp
from nlp_engine.router import find_API

FIELD_PROMPTS = {
    "P2_AMOUNT": "Missing [P2_AMOUNT]: Enter amount (e.g., 500): ",
    "P2_DESCRIPTION": "Missing [P2_DESCRIPTION]: Enter description (e.g., mobile, lunch): ",
    "P2_FOR_PERSONS": "Missing [P2_FOR_PERSONS]: Enter person(s) (e.g., santhosh, ramya, subasri): ",
    "P2_EXPENSE_DATE": "Missing [P2_EXPENSE_DATE]: Enter date (DD/MM/YYYY, today, yesterday): ",
    "P2_EXPENSE_TYPE": "Missing [P2_EXPENSE_TYPE]: Enter bank/card (hdfc, tata neu, axis, sbi, icici, scapia, boi, indian bank): ",
    "P2_SUB_TYPE": "Missing [P2_SUB_TYPE]: Enter payment mode (upi, card, cash): ",
}

RELATIVE_DATES = {
    "today": 0,
    "this morning": 0,
    "yesterday": -1,
    "last night": -1,
    "day before yesterday": -2,
    "last week": -7,
}


def ask_missing_fields(payload: dict) -> dict:
    missing = list(payload.get("missing_fields") or [])
    for field in missing:
        prompt = FIELD_PROMPTS.get(field, f"Missing [{field}]: Enter value: ")
        while True:
            val = input(prompt).strip()
            if field == "P2_AMOUNT":
                try:
                    num = float(val.replace(",", ""))
                    if num > 0:
                        payload[field] = num
                        break
                except ValueError:
                    pass
                print("Please enter a valid positive number.")
            elif field == "P2_EXPENSE_DATE":
                low = val.lower()
                if low in RELATIVE_DATES:
                    payload[field] = (
                        datetime.now() + timedelta(days=RELATIVE_DATES[low])
                    ).strftime("%d/%m/%Y")
                    break
                parsed_ok = False
                for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
                    try:
                        payload[field] = datetime.strptime(val, fmt).strftime("%d/%m/%Y")
                        parsed_ok = True
                        break
                    except ValueError:
                        continue
                if parsed_ok:
                    break
                print("Enter date as DD/MM/YYYY or today/yesterday.")
            else:
                if val:
                    payload[field] = val.lower()
                    break
                print("Input cannot be empty. Please try again.")

    payload.pop("missing_fields", None)
    return payload


def execute_route(route_info: dict):
    method = route_info["method"]
    url = route_info["url"]
    payload = route_info["payload"]

    if method == "POST":
        response = requests.post(url, json=payload, timeout=30)
    elif method == "GET":
        response = requests.get(url, params=payload, timeout=30)
    else:
        raise ValueError(f"Unsupported HTTP method: {method}")

    response.raise_for_status()
    return response.json()


user_prompt = "i have paid 40 rs paani poori for santhosh with hdfc card on today"

if user_prompt:
    t1 = process_nlp(user_prompt)
    print("after the process NLP --> After ")
    print(t1)
    if t1:
        t2 = find_intent(user_prompt)
        print("after the process of intent-->")
        print("results after nlp & intent: -->", t1, t2)
        if t2:
            t3 = get_expense_payload(t1)
            if t3.get("missing_fields"):
                print("Missing fields:", t3["missing_fields"])
                t3 = ask_missing_fields(t3)

            route_info = find_API(t2, t3)
            print("router output-->", route_info)

            if route_info:
                try:
                    api_result = execute_route(route_info)
                    print("API response-->", api_result)
                except requests.HTTPError as e:
                    print("HTTP error from API-->", e, "| Body:", e.response.text)
                except Exception as e:
                    print("Execution error-->", e)
            else:
                print(f"No route configured for intent: {t2}")
        else:
            print("having issue with nlp & intent")
    else:
        print("having issue on intent dections")
else:
    print("user prompt is missing..!")