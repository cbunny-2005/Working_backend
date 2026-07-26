"""
Quotation store.

Persistence:
  • MONGODB_URI set + reachable -> MongoDB (survives sleep/redeploy).
  • otherwise (or Mongo unreachable) -> local JSON file (dev / safe fallback).

MongoDB init is wrapped so a connection problem NEVER crashes the backend — it
just falls back to the JSON store and logs why. A quotation is a JSON document,
so it maps 1:1 to a MongoDB document.
"""

import json
import os
from copy import deepcopy
from datetime import date
from uuid import uuid4

from app.data.seed_quotation import seed_quotation

DEFAULT_TERMS = [
    "Prices are exclusive of GST.",
    "Payment Terms: 100% Advance.",
    "Quotation Validity: 30 Days.",
]

# ── Choose backend (Mongo if reachable, else JSON) ──────────────────────────
_col = None
_MONGODB_URI = os.getenv("MONGODB_URI")
if _MONGODB_URI:
    try:
        import certifi
        from pymongo import MongoClient

        _client = MongoClient(_MONGODB_URI, tlsCAFile=certifi.where(),
                              serverSelectionTimeoutMS=8000)
        _client.admin.command("ping")  # force a real connection now
        _col = _client[os.getenv("MONGODB_DB", "quotations")]["quotations"]
        if _col.count_documents({}) == 0:
            _col.insert_one(deepcopy(seed_quotation))
        print("[store] persistence: MongoDB")
    except Exception as e:  # never let a DB problem take the service down
        print(f"[store] MongoDB unavailable ({e}); falling back to JSON")
        _col = None

# JSON fallback state (only used when _col is None)
_STORE_PATH = os.path.join(os.path.dirname(__file__), "data", "quotations_store.json")


def _load_json() -> list:
    try:
        with open(_STORE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list) and data:
                return data
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return [deepcopy(seed_quotation)]


_quotations = None if _col is not None else _load_json()
if _col is None:
    print("[store] persistence: JSON file")


def _save_json() -> None:
    os.makedirs(os.path.dirname(_STORE_PATH), exist_ok=True)
    with open(_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(_quotations, f, indent=2)


# ── Backend-agnostic helpers ────────────────────────────────────────────────
def _count() -> int:
    return _col.count_documents({}) if _col is not None else len(_quotations)


def _next_quotation_number() -> str:
    return f"QT-{date.today().year}-{str(_count() + 1).zfill(6)}"


def list_quotations() -> list[dict]:
    if _col is not None:
        return list(_col.find({}, {"_id": 0}))
    return _quotations


def get_quotation_by_id(quotation_id: str) -> dict | None:
    if _col is not None:
        return _col.find_one({"quotationId": quotation_id}, {"_id": 0})
    return next((q for q in _quotations if q["quotationId"] == quotation_id), None)


# ── Public API ──────────────────────────────────────────────────────────────
def create_quotation(data: dict | None = None) -> dict:
    """Create a quotation. With no data, returns a blank draft (the frontend
    "Generate" button). With data (e.g. from the Oscar RFQ pipeline), the
    populated fields override the blanks — server-owned fields (id, number,
    date, status) are always assigned here and cannot be spoofed by the caller."""
    quotation = {
        "quotationId": f"qt_{uuid4()}",
        "quotationNumber": _next_quotation_number(),
        "quotationDate": date.today().isoformat(),
        "status": "draft",
        "assignee": {"name": "Oscar AI"},
        "from": None,
        "to": None,
        "items": [],
        "summary": {
            "totalQuantity": 0,
            "subTotal": 0,
            "discountPercentage": 0,
            "discountAmount": 0,
            "total": 0,
        },
        "termsAndConditions": DEFAULT_TERMS,
        "remarks": "",
        "editable": True,
        "currency": "INR",
    }
    if data:
        for key in ("from", "to", "items", "summary",
                    "termsAndConditions", "remarks", "currency"):
            if data.get(key) is not None:
                quotation[key] = data[key]

    if _col is not None:
        _col.insert_one(dict(quotation))   # copy so _id isn't added to ours
    else:
        _quotations.append(quotation)
        _save_json()
    return quotation


def update_quotation_assignee(quotation_id: str, assignee_name: str) -> dict | None:
    if _col is not None:
        _col.update_one({"quotationId": quotation_id},
                        {"$set": {"assignee": {"name": assignee_name}}})
        return get_quotation_by_id(quotation_id)
    q = get_quotation_by_id(quotation_id)
    if q is None:
        return None
    q["assignee"] = {"name": assignee_name}
    _save_json()
    return q
