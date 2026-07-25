import json
import os
from copy import deepcopy
from datetime import date
from uuid import uuid4

from app.data.seed_quotation import seed_quotation

# JSON-file-backed store so quotations SURVIVE a backend restart (the old
# in-memory list was wiped on every restart, breaking already-issued links).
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


def _save() -> None:
    os.makedirs(os.path.dirname(_STORE_PATH), exist_ok=True)
    with open(_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(quotations, f, indent=2)


quotations = _load()

DEFAULT_TERMS = [
    "Prices are exclusive of GST.",
    "Payment Terms: 100% Advance.",
    "Quotation Validity: 30 Days.",
]


def _next_quotation_number() -> str:
    year = date.today().year
    sequence = str(len(quotations) + 1).zfill(6)
    return f"QT-{year}-{sequence}"


def list_quotations() -> list[dict]:
    return quotations


def get_quotation_by_id(quotation_id: str) -> dict | None:
    return next((q for q in quotations if q["quotationId"] == quotation_id), None)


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
    quotations.append(quotation)
    _save()
    return quotation


def update_quotation_assignee(quotation_id: str, assignee_name: str) -> dict | None:
    quotation = get_quotation_by_id(quotation_id)
    if quotation is None:
        return None
    quotation["assignee"] = {"name": assignee_name}
    _save()
    return quotation
