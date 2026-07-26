"""
Quotation store.

Two backends, chosen automatically:
  • MONGODB_URI set  -> MongoDB (persistent — survives sleep/redeploy). Use this
    in deployment so quotation links never break.
  • otherwise        -> local JSON file (fine for local dev; NOT durable on a
    free-tier host, which is why deployment should set MONGODB_URI).

A quotation is a JSON document, so it maps 1:1 to a MongoDB document.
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

_MONGODB_URI = os.getenv("MONGODB_URI")
_USE_MONGO = bool(_MONGODB_URI)

# ── MongoDB backend ─────────────────────────────────────────────────────────
if _USE_MONGO:
    import certifi
    from pymongo import MongoClient

    _client = MongoClient(_MONGODB_URI, tlsCAFile=certifi.where(),
                          serverSelectionTimeoutMS=8000)
    _col = _client[os.getenv("MONGODB_DB", "quotations")]["quotations"]
    # Seed once so the list/detail views have something before the first generate.
    if _col.count_documents({}) == 0:
        _col.insert_one(deepcopy(seed_quotation))

    def _next_quotation_number() -> str:
        return f"QT-{date.today().year}-{str(_col.count_documents({}) + 1).zfill(6)}"

    def list_quotations() -> list[dict]:
        return list(_col.find({}, {"_id": 0}))

    def get_quotation_by_id(quotation_id: str) -> dict | None:
        return _col.find_one({"quotationId": quotation_id}, {"_id": 0})

    def _persist_new(quotation: dict) -> dict:
        _col.insert_one(dict(quotation))          # copy so _id isn't added to ours
        return quotation

    def _persist_assignee(quotation_id: str, assignee_name: str) -> dict | None:
        _col.update_one({"quotationId": quotation_id},
                        {"$set": {"assignee": {"name": assignee_name}}})
        return get_quotation_by_id(quotation_id)

# ── JSON-file backend (local dev) ───────────────────────────────────────────
else:
    _STORE_PATH = os.path.join(os.path.dirname(__file__), "data", "quotations_store.json")

    def _load() -> list:
        try:
            with open(_STORE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and data:
                    return data
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        return [deepcopy(seed_quotation)]

    quotations = _load()

    def _save() -> None:
        os.makedirs(os.path.dirname(_STORE_PATH), exist_ok=True)
        with open(_STORE_PATH, "w", encoding="utf-8") as f:
            json.dump(quotations, f, indent=2)

    def _next_quotation_number() -> str:
        return f"QT-{date.today().year}-{str(len(quotations) + 1).zfill(6)}"

    def list_quotations() -> list[dict]:
        return quotations

    def get_quotation_by_id(quotation_id: str) -> dict | None:
        return next((q for q in quotations if q["quotationId"] == quotation_id), None)

    def _persist_new(quotation: dict) -> dict:
        quotations.append(quotation)
        _save()
        return quotation

    def _persist_assignee(quotation_id: str, assignee_name: str) -> dict | None:
        q = get_quotation_by_id(quotation_id)
        if q is None:
            return None
        q["assignee"] = {"name": assignee_name}
        _save()
        return q


# ── Public API (identical for both backends) ────────────────────────────────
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
        "assignee": {"name": "SuperAdmin"},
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
    return _persist_new(quotation)


def update_quotation_assignee(quotation_id: str, assignee_name: str) -> dict | None:
    return _persist_assignee(quotation_id, assignee_name)
