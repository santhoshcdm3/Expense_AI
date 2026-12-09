from datetime import datetime, timedelta
import os
import requests
import streamlit as st

from nlp_engine.router import (
    FASTAPI_BASE_URL,
    PERSON_ID_MAP,
    PERSON_ALIASES,
    EXPENSE_TYPE_MAP,
    EXPENSE_TYPE_ALIASES,
    find_API,
)

# =====================================================
# AUTH CONFIG
# =====================================================
AUTH_USERNAME = os.getenv("APP_AUTH_USERNAME", "santhosh")
AUTH_PASSWORD = os.getenv("APP_AUTH_PASSWORD", "123")
API_AUTH_KEY = os.getenv("API_AUTH_KEY", "")

st.set_page_config(
    page_title="Chatty · Expense AI",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# =====================================================
# LAZY LOAD HEAVY NLP MODULES (ONLY WHEN USER SENDS)
# =====================================================
@st.cache_resource(show_spinner="Loading NLP models...")
def load_nlp_pipeline():
    from entity_extraction.entity_extract_prg import get_expense_payload
    from nlp_engine.intent_finder import find_intent
    from nlp_engine.text_preprocess import process_nlp

    return process_nlp, find_intent, get_expense_payload


@st.cache_data(ttl=15, show_spinner=False)
def check_api_health_fast() -> tuple[bool, str]:
    try:
        resp = requests.get(f"{FASTAPI_BASE_URL}/health", timeout=0.8)
        if resp.status_code == 200:
            return True, "Online"
        return False, f"HTTP {resp.status_code}"
    except requests.RequestException:
        return False, "Offline"


# =====================================================
# LIGHTWEIGHT CSS (CHATTY DARK + CREAM MOBILE & LAPTOP)
# =====================================================
st.markdown(
    """
    <style>
        .stApp {
            background-color: #121210;
            color: #f4f1ea;
        }
        .block-container {
            max-width: 860px !important;
            padding-top: 1rem !important;
            padding-bottom: 3rem !important;
        }
        @media (max-width: 768px) {
            .block-container {
                max-width: 100% !important;
                padding-left: 0.75rem !important;
                padding-right: 0.75rem !important;
            }
        }
        .chatty-header {
            background: #1c1b18;
            border: 1px solid #2e2c26;
            border-radius: 20px;
            padding: 14px 18px;
            margin-bottom: 12px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 10px;
        }
        .chatty-brand {
            display: flex;
            align-items: center;
            gap: 12px;
        }
        .chatty-icon {
            width: 40px;
            height: 40px;
            border-radius: 12px;
            background: #ebd39e;
            color: #141412;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.2rem;
            font-weight: 800;
        }
        .chatty-title {
            font-size: 1.12rem;
            font-weight: 700;
            color: #ebd39e;
            margin: 0;
        }
        .chatty-sub {
            font-size: 0.78rem;
            color: #a8a296;
            margin: 2px 0 0 0;
        }
        .pill-cream {
            background: #ebd39e;
            color: #141412;
            padding: 4px 10px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 700;
        }
        .pill-dark {
            background: #272520;
            color: #e5dfd3;
            border: 1px solid #3c3930;
            padding: 4px 10px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
        }
        .cream-spotlight {
            background: #ebd39e;
            color: #141412;
            border-radius: 18px;
            padding: 14px 16px;
            margin-bottom: 12px;
        }
        .cream-spotlight h4 {
            margin: 0 0 6px 0;
            color: #141412;
            font-size: 1rem;
            font-weight: 800;
        }
        .cream-note {
            background: #f6e7c3;
            color: #1c1b18;
            border-radius: 12px;
            padding: 8px 12px;
            font-size: 0.85rem;
        }
        div[data-testid="stChatMessage"] {
            border-radius: 16px;
            padding: 10px 14px;
            margin-bottom: 8px;
        }
        div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarAssistant"]) {
            background: #1c1b18;
            border: 1px solid #2e2c26;
            color: #f4f1ea;
        }
        div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarUser"]) {
            background: #ebd39e;
            color: #141412;
        }
        div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarUser"]) p,
        div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarUser"]) code {
            color: #141412 !important;
        }
        .tg-card {
            background: #1c1b18;
            border: 1px solid #ebd39e;
            border-radius: 14px;
            padding: 10px 12px;
            margin-bottom: 10px;
        }
        .slot-banner {
            background: #242119;
            border: 1px solid #ebd39e;
            color: #ebd39e;
            padding: 8px 12px;
            border-radius: 12px;
            font-size: 0.85rem;
            margin-bottom: 10px;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

FIELD_PROMPTS = {
    "P2_AMOUNT": "Enter amount (e.g., `40` or `500`):",
    "P2_DESCRIPTION": "Enter description (e.g., `paani poori`, `biryani`, `lunch`):",
    "P2_FOR_PERSONS": "Select or type people (e.g., `santhosh, ramya, subasri`):",
    "P2_EXPENSE_DATE": "Enter date (`DD/MM/YYYY`, `today`, `yesterday`):",
    "P2_EXPENSE_TYPE": "Enter card/bank (`hdfc`, `tata neu`, `axis`, `sbi`, `icici`, `scapia`, `boi`):",
    "P2_SUB_TYPE": "Enter payment mode (`upi`, `card`, `cash`):",
}

RELATIVE_DATES = {
    "today": 0,
    "this morning": 0,
    "yesterday": -1,
    "last night": -1,
    "day before yesterday": -2,
    "last week": -7,
}

QUICK_CHIPS = [
    ("40 rs paani poori", "i have paid 40 rs paani poori for santhosh with hdfc card on today"),
    ("Split 600 rs dinner (3)", "paid 600 rs dinner for santhosh, ramya and subasri with hdfc card on today"),
    ("All expenses", "show all expenses"),
    ("Split expenses", "show split expenses"),
]

ID_TO_PERSON = {v: k.title() for k, v in PERSON_ID_MAP.items()}
ID_TO_CARD = {v: k.title() for k, v in EXPENSE_TYPE_MAP.items()}


def init_state():
    defaults = {
        "authenticated": False,
        "auth_user": None,
        "show_login_panel": False,
        "messages": [
            {
                "role": "assistant",
                "content": "Hi, I can help you log expenses, split bills, and check records.",
                "records": None,
                "audio_bytes": None,
            }
        ],
        "pending_intent": None,
        "pending_payload": None,
        "missing_queue": [],
        "queued_prompt": None,
        "debug_logs": [],
        "last_audio_hash": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def reset_conversation():
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Fresh chat ready. Type or record your expense below.",
            "records": None,
            "audio_bytes": None,
        }
    ]
    st.session_state.pending_intent = None
    st.session_state.pending_payload = None
    st.session_state.missing_queue = []
    st.session_state.queued_prompt = None
    st.session_state.debug_logs = []
    st.session_state.last_audio_hash = None


def attempt_login(username: str, password: str) -> tuple[bool, str]:
    if username.strip() == AUTH_USERNAME and password == AUTH_PASSWORD:
        st.session_state.authenticated = True
        st.session_state.auth_user = username.strip()
        st.session_state.show_login_panel = False
        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": f"Signed in as **{st.session_state.auth_user}**. `GET` & `POST` unlocked.",
                "records": None,
                "audio_bytes": None,
            }
        )
        return True, "Signed in."
    return False, "Invalid username or password."


def logout():
    st.session_state.authenticated = False
    st.session_state.auth_user = None
    st.session_state.show_login_panel = False
    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": "Logged out. Sign in to unlock `GET` and `POST` calls.",
            "records": None,
            "audio_bytes": None,
        }
    )


def get_auth_headers() -> dict:
    headers = {"X-Auth-User": st.session_state.auth_user or AUTH_USERNAME}
    if API_AUTH_KEY:
        headers["X-API-Key"] = API_AUTH_KEY
    return headers


def resolve_person_label(raw_val) -> str:
    if isinstance(raw_val, list):
        return ", ".join(resolve_person_label(item) for item in raw_val)
    if isinstance(raw_val, int):
        return f"{ID_TO_PERSON.get(raw_val, 'Person')} (`{raw_val}`)"
    text = str(raw_val or "").strip().lower()
    if text.isdigit():
        pid = int(text)
        return f"{ID_TO_PERSON.get(pid, 'Person')} (`{pid}`)"
    canon = PERSON_ALIASES.get(text, text)
    if canon in PERSON_ID_MAP:
        pid = PERSON_ID_MAP[canon]
        return f"{canon.title()} (`{pid}`)"
    return str(raw_val)


def resolve_card_label(raw_val) -> str:
    if isinstance(raw_val, int):
        return f"{ID_TO_CARD.get(raw_val, 'Card/Bank')} (`{raw_val}`)"
    text = str(raw_val or "").strip().lower()
    if text.isdigit():
        cid = int(text)
        return f"{ID_TO_CARD.get(cid, 'Card/Bank')} (`{cid}`)"
    canon = EXPENSE_TYPE_ALIASES.get(text, text)
    if canon in EXPENSE_TYPE_MAP:
        cid = EXPENSE_TYPE_MAP[canon]
        return f"{canon.title()} (`{cid}`)"
    return str(raw_val)


def parse_slot_value(field: str, raw_val: str):
    val = (raw_val or "").strip()
    if not val:
        return False, None, "Value cannot be empty."

    if field == "P2_AMOUNT":
        cleaned = val.lower().replace("rs", "").replace("₹", "").replace(",", "").strip()
        try:
            num = float(cleaned)
            if num > 0:
                return True, num, None
        except ValueError:
            pass
        return False, None, "Enter a valid positive number."

    if field == "P2_EXPENSE_DATE":
        low = val.lower()
        if low in RELATIVE_DATES:
            return True, (datetime.now() + timedelta(days=RELATIVE_DATES[low])).strftime("%d/%m/%Y"), None
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                return True, datetime.strptime(val, fmt).strftime("%d/%m/%Y"), None
            except ValueError:
                continue
        return False, None, "Enter date as `DD/MM/YYYY`, `today`, or `yesterday`."

    return True, val.lower(), None


def execute_route(route_info: dict) -> dict:
    if not st.session_state.authenticated:
        raise PermissionError("Authentication required. Please log in first.")

    method = route_info["method"]
    url = route_info["url"]
    payload = route_info["payload"]
    headers = get_auth_headers()

    if method == "POST":
        resp = requests.post(url, json=payload, headers=headers, timeout=30)
    elif method == "GET":
        resp = requests.get(url, params=payload, headers=headers, timeout=30)
    else:
        raise ValueError(f"Unsupported method: {method}")

    resp.raise_for_status()
    return resp.json()


def format_success_reply(intent: str, route_info: dict, api_result: dict):
    payload = route_info.get("payload", {})
    if intent == "ADD_EXPENSE":
        desc = str(payload.get("P2_DESCRIPTION", "expense")).title()
        amt = payload.get("P2_AMOUNT", "")
        person_lbl = resolve_person_label(payload.get("P2_FOR_PERSONS"))
        card_lbl = resolve_card_label(payload.get("P2_EXPENSE_TYPE"))
        sub_type = str(payload.get("P2_SUB_TYPE", "")).upper()
        exp_date = payload.get("P2_EXPENSE_DATE", "")
        split_count = api_result.get("split_count", 1)
        split_note = f" *(for {split_count} people)*" if split_count > 1 else ""

        msg = (
            f"**Oracle success** — expense saved.\n\n"
            f"- **Item:** {desc}\n"
            f"- **Amount:** ₹{amt}{split_note}\n"
            f"- **Person(s):** {person_lbl}\n"
            f"- **Card/Bank:** {card_lbl}\n"
            f"- **Mode & Date:** {sub_type or 'N/A'} · `{exp_date}`"
        )
        return msg, None

    records = api_result.get("data") or []
    count = api_result.get("count", len(records))
    return f"**Oracle success** — fetched **{count}** record(s).", records if isinstance(records, list) and records else None


def finalize_and_call_api(intent: str, payload: dict):
    clean_payload = dict(payload or {})
    clean_payload.pop("missing_fields", None)

    route_info = find_API(intent, clean_payload)
    st.session_state.debug_logs.append(f"Router: {route_info}")

    if not route_info:
        return f"No route configured for `{intent}`.", None

    if not st.session_state.authenticated:
        st.session_state.show_login_panel = True
        return (
            f"**Login required** before sending `{route_info.get('method')}` to `{route_info.get('endpoint')}`. "
            f"Use **🔐 Login** (`santhosh` / `123`).",
            None,
        )

    try:
        api_result = execute_route(route_info)
        st.session_state.debug_logs.append(f"API response: {api_result}")
        return format_success_reply(intent, route_info, api_result)
    except Exception as e:
        return f"**API Error:** {e}", None


def process_user_message(user_text: str, audio_bytes: bytes = None):
    clean_text = (user_text or "").strip()
    if not clean_text and not audio_bytes:
        return

    st.session_state.messages.append(
        {
            "role": "user",
            "content": clean_text if clean_text else "🎙️ Audio note recorded",
            "records": None,
            "audio_bytes": audio_bytes,
        }
    )

    if not clean_text and audio_bytes:
        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": "Audio recorded. Type the expense command below and click **➤ Send**.",
                "records": None,
                "audio_bytes": None,
            }
        )
        return

    if st.session_state.missing_queue and clean_text.lower() in {"cancel", "reset", "abort"}:
        st.session_state.pending_intent = None
        st.session_state.pending_payload = None
        st.session_state.missing_queue = []
        st.session_state.messages.append(
            {"role": "assistant", "content": "Cancelled entry.", "records": None, "audio_bytes": None}
        )
        return

    if st.session_state.missing_queue and st.session_state.pending_payload is not None:
        current_field = st.session_state.missing_queue[0]
        prompt_text = FIELD_PROMPTS.get(current_field, f"Enter `{current_field}`:")
        ok, parsed_val, err_msg = parse_slot_value(current_field, clean_text)
        if not ok:
            st.session_state.messages.append(
                {"role": "assistant", "content": f"{err_msg} {prompt_text}", "records": None, "audio_bytes": None}
            )
            return

        st.session_state.pending_payload[current_field] = parsed_val
        st.session_state.missing_queue.pop(0)

        if st.session_state.missing_queue:
            next_field = st.session_state.missing_queue[0]
            st.session_state.messages.append(
                {
                    "role": "assistant",
                    "content": f"Saved `{current_field}`. Next (`{next_field}`): {FIELD_PROMPTS.get(next_field, '')}",
                    "records": None,
                    "audio_bytes": None,
                }
            )
        else:
            reply_msg, records = finalize_and_call_api(
                st.session_state.pending_intent,
                st.session_state.pending_payload,
            )
            st.session_state.pending_intent = None
            st.session_state.pending_payload = None
            st.session_state.messages.append(
                {"role": "assistant", "content": reply_msg, "records": records, "audio_bytes": None}
            )
        return

    # Lazy-load NLP models only on first actual prompt
    process_nlp, find_intent, get_expense_payload = load_nlp_pipeline()
    st.session_state.debug_logs = []

    t1 = process_nlp(clean_text)
    t2 = find_intent(clean_text) if t1 else None
    if not t2:
        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": "Couldn't detect an intent. Try logging an expense or asking to show expenses.",
                "records": None,
                "audio_bytes": None,
            }
        )
        return

    t3 = get_expense_payload(t1)
    missing = list((t3 or {}).get("missing_fields") or [])
    if missing:
        st.session_state.pending_intent = t2
        st.session_state.pending_payload = dict(t3)
        st.session_state.missing_queue = missing
        first_field = missing[0]
        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": f"Missing **`{first_field}`**: {FIELD_PROMPTS.get(first_field, '')}",
                "records": None,
                "audio_bytes": None,
            }
        )
    else:
        reply_msg, records = finalize_and_call_api(t2, t3)
        st.session_state.messages.append(
            {"role": "assistant", "content": reply_msg, "records": records, "audio_bytes": None}
        )


# =====================================================
# RENDER UI
# =====================================================
init_state()

healthy, api_status = check_api_health_fast()
auth_status = f"🔓 {st.session_state.auth_user}" if st.session_state.authenticated else "🔒 Locked"

st.markdown(
    f"""
    <div class="chatty-header">
        <div class="chatty-brand">
            <div class="chatty-icon">🤖</div>
            <div>
                <p class="chatty-title">Chatty · Expense AI</p>
                <p class="chatty-sub">Mobile &amp; Laptop · FastAPI + Oracle + MongoDB</p>
            </div>
        </div>
        <div class="chatty-badges">
            <span class="pill-cream">● {api_status}</span>
            <span class="pill-dark">{auth_status}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Top Login & Reset Row
c_login, c_reset = st.columns([1, 1])
with c_login:
    if st.session_state.authenticated:
        if st.button(f"Logout ({st.session_state.auth_user})", use_container_width=True):
            logout()
            st.rerun()
    else:
        if st.button("🔐 Login", use_container_width=True):
            st.session_state.show_login_panel = not st.session_state.show_login_panel
            st.rerun()
with c_reset:
    if st.button("🔄 Reset Chat", use_container_width=True):
        reset_conversation()
        st.rerun()

if st.session_state.show_login_panel and not st.session_state.authenticated:
    with st.container(border=True):
        with st.form("quick_login_form"):
            u_in = st.text_input("Username", placeholder="santhosh")
            p_in = st.text_input("Password", type="password", placeholder="123")
            b1, b2 = st.columns(2)
            if b1.form_submit_button("Sign in", use_container_width=True):
                ok, err = attempt_login(u_in, p_in)
                if ok:
                    st.rerun()
                else:
                    st.error(err)
            if b2.form_submit_button("Close", use_container_width=True):
                st.session_state.show_login_panel = False
                st.rerun()

# Sidebar Control Center (Telegram Style)
with st.sidebar:
    st.markdown("### ⚡ Control Center")
    if st.session_state.authenticated:
        st.markdown(
            f'<div class="tg-card"><strong>✈️ {st.session_state.auth_user}</strong><br><small>GET &amp; POST unlocked</small></div>',
            unsafe_allow_html=True,
        )
        if st.button("🔒 Log Out", key="sb_out", use_container_width=True):
            logout()
            st.rerun()
    else:
        st.markdown(
            '<div class="tg-card"><strong>✈️ Bot Passcode Lock</strong><br><small>Sign in to call FastAPI</small></div>',
            unsafe_allow_html=True,
        )
        with st.form("sb_login"):
            s_u = st.text_input("Username", placeholder="santhosh")
            s_p = st.text_input("Passcode", type="password", placeholder="123")
            if st.form_submit_button("Unlock Session", use_container_width=True):
                ok, err = attempt_login(s_u, s_p)
                if ok:
                    st.rerun()
                else:
                    st.error(err)
    show_debug = st.toggle("Show Debug Trace", value=False)

# Cream Spotlight Card + Quick Chips
st.markdown(
    """
    <div class="cream-spotlight">
        <h4>Tap to chat or record voice →</h4>
        <div class="cream-note">
            Try: <strong>paid 600 rs dinner for santhosh, ramya and subasri with hdfc card on today</strong>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

chip_cols = st.columns(2)
for idx, (label, prompt) in enumerate(QUICK_CHIPS):
    with chip_cols[idx % 2]:
        if st.button(label, key=f"chip_{idx}", use_container_width=True):
            st.session_state.queued_prompt = prompt
            st.rerun()

if st.session_state.missing_queue:
    st.markdown(
        f'<div class="slot-banner">⏳ Waiting for <strong>{st.session_state.missing_queue[0]}</strong> (or type <strong>cancel</strong>)</div>',
        unsafe_allow_html=True,
    )

# Chat History
for msg in st.session_state.messages:
    avatar = "🤖" if msg["role"] == "assistant" else "🧑"
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])
        if msg.get("audio_bytes"):
            st.audio(msg["audio_bytes"], format="audio/wav")
        if msg.get("records"):
            st.dataframe(msg["records"], use_container_width=True, hide_index=True)

if st.session_state.queued_prompt:
    q = st.session_state.queued_prompt
    st.session_state.queued_prompt = None
    process_user_message(q)
    st.rerun()

# Multi-person picker if P2_FOR_PERSONS is missing
if st.session_state.missing_queue and st.session_state.missing_queue[0] == "P2_FOR_PERSONS":
    with st.container(border=True):
        picked = st.multiselect(
            "Select people to split with:",
            options=[name.title() for name in PERSON_ID_MAP.keys()],
        )
        if st.button("Confirm People", use_container_width=True) and picked:
            process_user_message(", ".join(picked))
            st.rerun()

# Composer: Audio Recorder + Message Input + Send Button
with st.container(border=True):
    col_mic, col_msg, col_send = st.columns([2, 4, 1.3], vertical_alignment="bottom")
    with col_mic:
        if hasattr(st, "audio_input"):
            audio_val = st.audio_input("Voice", label_visibility="collapsed")
            if audio_val is not None:
                raw_audio = audio_val.getvalue()
                h = hash(raw_audio)
                if h != st.session_state.last_audio_hash:
                    st.session_state.last_audio_hash = h
                    process_user_message("", audio_bytes=raw_audio)
                    st.rerun()
        else:
            st.button("🎙️ Mic", disabled=True, use_container_width=True)

    with col_msg:
        msg_text = st.text_input(
            "Message",
            placeholder="Message...",
            label_visibility="collapsed",
            key="chatty_msg_box",
        )

    with col_send:
        if st.button("➤ Send", use_container_width=True):
            if msg_text and msg_text.strip():
                process_user_message(msg_text.strip())
                st.rerun()

if show_debug:
    with st.expander("Debug Trace", expanded=True):
        st.json(st.session_state.debug_logs)