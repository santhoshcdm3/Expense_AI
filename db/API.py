from datetime import datetime
import logging
import os
import re
import traceback
from typing import Union

from curl_cffi import requests as httprequest
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from pymongo import ASCENDING, MongoClient

app = FastAPI(title="Oracle MongoDB Expense API")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)


def debug(message):
    logger.info("[DEBUG] %s", message)


def error(message):
    logger.error("[ERROR] %s", message)


# =====================================================
# STEP 2: ORACLE API URLS
# =====================================================

ORACLE_EXPENSE_URL = os.getenv(
    "ORACLE_EXPENSE_URL",
    "https://oracleapex.com/ords/app_exp/api/EXPENSE_DAY3",
)

ORACLE_SPLIT_URL = os.getenv(
    "ORACLE_SPLIT_URL",
    "https://oracleapex.com/ords/app_exp/api/EXPSPT_DAY3",
)

ORACLE_POST_URL = os.getenv(
    "ORACLE_POST_URL",
    "https://oracleapex.com/ords/app_exp/add_exp/newexp",
)


# =====================================================
# STEP 3: MONGODB CONNECTION
# =====================================================

MONGODB_URL = os.getenv("MONGODB_URL")

DATABASE_NAME = "expense_app"

EXPENSE_COLLECTION_NAME = "db.expense_collection"
SPLIT_COLLECTION_NAME = "db.expense_split_collection"

client = None
db = None
collection1 = None
collection2 = None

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


def parse_person_ids_api(persons_val) -> list[int]:
    if isinstance(persons_val, int):
        raw_items = [persons_val]
    elif isinstance(persons_val, (list, tuple, set)):
        raw_items = list(persons_val)
    else:
        text = str(persons_val or "").strip()
        raw_items = [
            part.strip()
            for part in re.split(r",|\s+and\s+|\s*&\s*", text, flags=re.IGNORECASE)
            if part.strip()
        ]

    ids = []
    for item in raw_items:
        if isinstance(item, int):
            pid = item
        else:
            low = str(item).strip().lower()
            if low.isdigit():
                pid = int(low)
            else:
                canon = PERSON_ALIASES.get(low, low)
                pid = PERSON_ID_MAP.get(canon)
        if pid is not None and pid > 0 and pid not in ids:
            ids.append(pid)

    return ids


# =====================================================
# STEP 4: UNIQUE INDEX CREATION
# =====================================================

def ensure_unique_index(
    collection,
    fields,
    index_name,
    partial_filter,
):
    required_keys = [(field, ASCENDING) for field in fields]
    existing_indexes = collection.index_information()

    for existing_name, index_info in existing_indexes.items():
        existing_keys = index_info.get("key", [])
        if existing_name == "_id_":
            continue

        if existing_name == index_name or existing_keys == required_keys:
            is_unique = index_info.get("unique", False)
            existing_partial = index_info.get("partialFilterExpression")

            if (
                existing_keys == required_keys
                and is_unique
                and existing_partial == partial_filter
            ):
                debug(f"Required index already exists: {existing_name}")
                return

            debug(f"Dropping incompatible index: {existing_name}")
            collection.drop_index(existing_name)

    debug(f"Creating unique index: {index_name}")
    collection.create_index(
        required_keys,
        unique=True,
        name=index_name,
        partialFilterExpression=partial_filter,
    )
    debug(f"Unique index created: {index_name}")


# =====================================================
# STEP 5: CONNECT TO MONGODB
# =====================================================

def connect_mongodb():
    global client, db, collection1, collection2

    try:
        debug("=" * 60)
        debug("MONGODB CONNECTION STARTED")

        if not MONGODB_URL:
            raise ValueError("MONGODB_URL environment variable is missing")

        client = MongoClient(MONGODB_URL, serverSelectionTimeoutMS=15000)
        result = client.admin.command("ping")
        debug(f"MongoDB ping successful: {result}")

        db = client[DATABASE_NAME]
        collection1 = db[EXPENSE_COLLECTION_NAME]
        collection2 = db[SPLIT_COLLECTION_NAME]

        debug(f"Database selected: {DATABASE_NAME}")
        debug(f"Expense collection: {EXPENSE_COLLECTION_NAME}")
        debug(f"Split collection: {SPLIT_COLLECTION_NAME}")

        expense_filter = {
            "$or": [
                {"expense_id": {"$type": "number"}},
                {"expense_id": {"$type": "string"}},
            ]
        }

        ensure_unique_index(
            collection=collection1,
            fields=["expense_id"],
            index_name="unique_expense_id",
            partial_filter=expense_filter,
        )

        split_filter = {
            "$and": [
                {
                    "$or": [
                        {"expense_id": {"$type": "number"}},
                        {"expense_id": {"$type": "string"}},
                    ]
                },
                {
                    "$or": [
                        {"person_id": {"$type": "number"}},
                        {"person_id": {"$type": "string"}},
                    ]
                },
            ]
        }

        ensure_unique_index(
            collection=collection2,
            fields=["expense_id", "person_id"],
            index_name="unique_expense_person",
            partial_filter=split_filter,
        )

        debug("MONGODB INITIALIZATION COMPLETED")
        debug("=" * 60)

    except Exception as e:
        error(f"MongoDB initialization failed: {e}")
        error(traceback.format_exc())

        if client:
            client.close()

        client = None
        db = None
        collection1 = None
        collection2 = None

        raise


connect_mongodb()


# =====================================================
# STEP 6: ORACLE API REQUEST FUNCTION
# =====================================================

def call_api(url, method="GET", payload=None):
    try:
        debug("=" * 60)
        debug(f"ORACLE API REQUEST: {method}")
        debug(f"URL: {url}")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if method.upper() == "GET":
            response = httprequest.get(
                url,
                headers=headers,
                impersonate="chrome",
                timeout=60,
            )
        elif method.upper() == "POST":
            debug(f"POST PAYLOAD: {payload}")
            response = httprequest.post(
                url,
                headers=headers,
                json=payload,
                impersonate="chrome",
                timeout=60,
            )
        else:
            raise ValueError(f"Unsupported HTTP method: {method}")

        debug(f"HTTP STATUS: {response.status_code}")
        response.raise_for_status()
        try:
            result = response.json()
        except ValueError:
            result = {"response_text": response.text}
        debug("ORACLE API RESPONSE RECEIVED")
        return result

    except Exception as e:
        error(f"Oracle API request failed: {e}")
        error(traceback.format_exc())
        raise


# =====================================================
# STEP 7: EXTRACT ORACLE RECORDS
# =====================================================

def extract_records(response):
    if isinstance(response, list):
        return response

    if not isinstance(response, dict):
        return []

    records = response.get("items")
    if records is None:
        records = response.get("data")
    if records is None:
        records = response.get("rows")

    if isinstance(records, list):
        return records

    return []


# =====================================================
# STEP 8: NORMALIZE RECORDS
# =====================================================

def normalize_record(record):
    normalized = {}
    for key, value in record.items():
        normalized_key = str(key).strip().lower()
        normalized[normalized_key] = value

    normalized.pop("_id", None)
    return normalized


# =====================================================
# STEP 9: CHECK MONGODB CONNECTION
# =====================================================

def check_mongodb():
    if client is None or collection1 is None or collection2 is None:
        raise HTTPException(
            status_code=503,
            detail="MongoDB is not initialized",
        )


# =====================================================
# STEP 10: FETCH EXPENSE DATA FROM ORACLE
# =====================================================

@app.get("/fetch-exp-day3")
def fetch_exp_day3():
    try:
        debug("FETCHING EXPENSE DATA FROM ORACLE")
        response = call_api(ORACLE_EXPENSE_URL, method="GET")
        records = extract_records(response)
        debug(f"EXPENSE RECORD COUNT: {len(records)}")
        return {
            "status": "success",
            "count": len(records),
            "data": records,
        }
    except Exception as e:
        error(f"Expense fetch failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# =====================================================
# STEP 11: FETCH SPLIT DATA FROM ORACLE
# =====================================================

@app.get("/fetch-expspt-day3")
def fetch_expspt_day3():
    try:
        debug("FETCHING SPLIT DATA FROM ORACLE")
        response = call_api(ORACLE_SPLIT_URL, method="GET")
        records = extract_records(response)
        debug(f"SPLIT RECORD COUNT: {len(records)}")
        return {
            "status": "success",
            "count": len(records),
            "data": records,
        }
    except Exception as e:
        error(f"Split fetch failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# =====================================================
# STEP 12: SYNCHRONIZE ORACLE DATA WITH MONGODB
# =====================================================

def sync_data():
    check_mongodb()
    debug("=" * 60)
    debug("ORACLE TO MONGODB SYNC STARTED")
    try:
        expense_response = call_api(ORACLE_EXPENSE_URL, method="GET")
        expense_records = extract_records(expense_response)
        debug(f"ORACLE EXPENSE RECORDS: {len(expense_records)}")

        split_response = call_api(ORACLE_SPLIT_URL, method="GET")
        split_records = extract_records(split_response)
        debug(f"ORACLE SPLIT RECORDS: {len(split_records)}")

        expense_stats = {
            "total": len(expense_records),
            "inserted": 0,
            "updated": 0,
            "unchanged": 0,
            "skipped": 0,
            "failed": 0,
        }

        split_stats = {
            "total": len(split_records),
            "inserted": 0,
            "updated": 0,
            "unchanged": 0,
            "skipped": 0,
            "failed": 0,
        }

        # =================================================
        # STEP 12A: EXPENSE COLLECTION SYNC
        # =================================================
        debug("EXPENSE COLLECTION SYNC STARTED")
        for raw_record in expense_records:
            try:
                record = normalize_record(raw_record)
                expense_id = record.get("expense_id")

                if expense_id is None:
                    debug("Skipping expense record: expense_id is missing")
                    expense_stats["skipped"] += 1
                    continue

                result = collection1.update_one(
                    {"expense_id": expense_id},
                    {"$set": record},
                    upsert=True,
                )

                if result.upserted_id is not None:
                    expense_stats["inserted"] += 1
                    debug(f"EXPENSE INSERTED: {expense_id}")
                elif result.modified_count > 0:
                    expense_stats["updated"] += 1
                    debug(f"EXPENSE UPDATED: {expense_id}")
                else:
                    expense_stats["unchanged"] += 1
                    debug(f"EXPENSE UNCHANGED: {expense_id}")

            except Exception as e:
                expense_stats["failed"] += 1
                error(f"Expense sync failed: {e}")

        # =================================================
        # STEP 12B: SPLIT COLLECTION SYNC
        # =================================================
        debug("SPLIT COLLECTION SYNC STARTED")
        for raw_record in split_records:
            try:
                record = normalize_record(raw_record)
                expense_id = record.get("expense_id")
                person_id = record.get("person_id")

                if expense_id is None or person_id is None:
                    debug("Skipping split record: expense_id or person_id missing")
                    split_stats["skipped"] += 1
                    continue

                result = collection2.update_one(
                    {"expense_id": expense_id, "person_id": person_id},
                    {"$set": record},
                    upsert=True,
                )

                if result.upserted_id is not None:
                    split_stats["inserted"] += 1
                    debug(f"SPLIT INSERTED: expense_id={expense_id}, person_id={person_id}")
                elif result.modified_count > 0:
                    split_stats["updated"] += 1
                    debug(f"SPLIT UPDATED: expense_id={expense_id}, person_id={person_id}")
                else:
                    split_stats["unchanged"] += 1
                    debug(f"SPLIT UNCHANGED: expense_id={expense_id}, person_id={person_id}")

            except Exception as e:
                split_stats["failed"] += 1
                error(f"Split sync failed: {e}")

        debug("ORACLE TO MONGODB SYNC COMPLETED")
        debug(f"EXPENSE STATS: {expense_stats}")
        debug(f"SPLIT STATS: {split_stats}")
        debug("=" * 60)

        return {
            "status": "success",
            "message": "Oracle to MongoDB synchronization completed",
            "expense": expense_stats,
            "split": split_stats,
            "sync_time": datetime.now().isoformat(),
        }

    except Exception as e:
        error(f"SYNC FAILED: {e}")
        error(traceback.format_exc())
        raise


# =====================================================
# STEP 13: MANUAL SYNC API
# =====================================================

@app.post("/sync-oracle-mongodb")
def sync_oracle_mongodb():
    try:
        return sync_data()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =====================================================
# STEP 14: ADD EXPENSE REQUEST MODEL
# =====================================================

class AddExpense(BaseModel):
    P2_FOR_PERSONS: Union[int, list[int], str]
    P2_EXPENSE_DATE: str
    P2_DESCRIPTION: str
    P2_AMOUNT: float = Field(..., gt=0)
    P2_PAID_BY: int
    P2_EXPENSE_TYPE: int
    P2_SUB_TYPE: str
    P2_CREATED_BY: str


# =====================================================
# STEP 15: POST EXPENSE TO ORACLE APEX
# =====================================================

@app.post("/add-exp")
def add_expense(expense: AddExpense):
    try:
        debug("=" * 60)
        debug("ADD EXPENSE REQUEST STARTED")

        base_payload = expense.model_dump()
        person_ids = parse_person_ids_api(base_payload["P2_FOR_PERSONS"])

        if not person_ids:
            raise HTTPException(
                status_code=422,
                detail=f"Could not resolve valid person ID(s) from: {base_payload['P2_FOR_PERSONS']}",
            )

        oracle_payload = dict(base_payload)
        oracle_payload["P2_FOR_PERSONS"] = ",".join(str(pid) for pid in person_ids)

        debug(f"EXPENSE PAYLOAD FOR ORACLE: {oracle_payload}")
        oracle_response = call_api(
            ORACLE_POST_URL,
            method="POST",
            payload=oracle_payload,
        )

        debug("EXPENSE POSTED TO ORACLE")
        sync_result = sync_data()
        debug("ADD EXPENSE REQUEST COMPLETED")

        return {
            "status": "success",
            "message": f"Expense submitted for {len(person_ids)} person(s) and synced",
            "split_count": len(person_ids),
            "person_ids": person_ids,
            "oracle_response": oracle_response,
            "mongodb_sync": sync_result,
        }

    except HTTPException:
        raise
    except Exception as e:
        error(f"ADD EXPENSE FAILED: {e}")
        error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=str(e))


# =====================================================
# STEP 16: ROOT API
# =====================================================

@app.get("/")
def home():
    return {
        "message": "Oracle MongoDB Expense API is running",
        "endpoints": {
            "fetch_expenses": "/fetch-exp-day3",
            "fetch_splits": "/fetch-expspt-day3",
            "sync": "/sync-oracle-mongodb",
            "add_expense": "/add-exp",
            "docs": "/docs",
        },
    }


# =====================================================
# STEP 17: HEALTH CHECK
# =====================================================

@app.get("/health")
def health():
    try:
        check_mongodb()
        client.admin.command("ping")
        return {
            "status": "healthy",
            "mongodb": "connected",
            "database": DATABASE_NAME,
            "expense_collection": EXPENSE_COLLECTION_NAME,
            "split_collection": SPLIT_COLLECTION_NAME,
        }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Health check failed: {str(e)}",
        )