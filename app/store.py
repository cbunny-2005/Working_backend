"""
Quotation store.

Persistence:
  • DATABASE_URL set + reachable -> Postgres (survives sleep/redeploy). Use this
    in deployment so quotation links never break.
  • otherwise (or DB unreachable) -> local JSON file (dev / safe fallback).

Postgres is used instead of MongoDB Atlas because Atlas's free-tier TLS is
rejected by Render's network (TLSV1_ALERT_INTERNAL_ERROR). Postgres works
reliably on Render. Each quotation is stored as a JSONB document.

Init/connection is wrapped so a DB problem NEVER crashes the backend — it just
falls back to JSON and logs why.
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

# ── Choose backend (Postgres if reachable, else JSON) ───────────────────────
_USE_PG = False
_DATABASE_URL = os.getenv("DATABASE_URL")

if _DATABASE_URL:
    try:
        import psycopg2
        from psycopg2.extras import Json

        def _conn():
            return psycopg2.connect(_DATABASE_URL, sslmode="require",
                                    connect_timeout=10)

        # Create the table + seed once.
        with _conn() as _c, _c.cursor() as _cur:
            _cur.execute(
                "CREATE TABLE IF NOT EXISTS quotations ("
                "seq SERIAL PRIMARY KEY, quotation_id TEXT UNIQUE, data JSONB)")
            _cur.execute("SELECT COUNT(*) FROM quotations")
            if _cur.fetchone()[0] == 0:
                _cur.execute(
                    "INSERT INTO quotations (quotation_id, data) VALUES (%s, %s)",
                    (seed_quotation["quotationId"], Json(seed_quotation)))
            _c.commit()
        _USE_PG = True
        print("[store] persistence: Postgres")
    except Exception as e:  # never let a DB problem take the service down
        print(f"[store] Postgres unavailable ({e}); falling back to JSON")
        _USE_PG = False

# JSON fallback state (only used when Postgres is off)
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


_quotations = None if _USE_PG else _load_json()
if not _USE_PG:
    print("[store] persistence: JSON file")


def _save_json() -> None:
    os.makedirs(os.path.dirname(_STORE_PATH), exist_ok=True)
    with open(_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(_quotations, f, indent=2)


# ── Backend-agnostic helpers ────────────────────────────────────────────────
def _count() -> int:
    if _USE_PG:
        with _conn() as c, c.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM quotations")
            return cur.fetchone()[0]
    return len(_quotations)


def _next_quotation_number() -> str:
    return f"QT-{date.today().year}-{str(_count() + 1).zfill(6)}"


def list_quotations() -> list[dict]:
    if _USE_PG:
        with _conn() as c, c.cursor() as cur:
            cur.execute("SELECT data FROM quotations ORDER BY seq")
            return [row[0] for row in cur.fetchall()]
    return _quotations


def get_quotation_by_id(quotation_id: str) -> dict | None:
    if _USE_PG:
        with _conn() as c, c.cursor() as cur:
            cur.execute("SELECT data FROM quotations WHERE quotation_id = %s",
                        (quotation_id,))
            row = cur.fetchone()
            return row[0] if row else None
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

    if _USE_PG:
        from psycopg2.extras import Json
        with _conn() as c, c.cursor() as cur:
            cur.execute(
                "INSERT INTO quotations (quotation_id, data) VALUES (%s, %s)",
                (quotation["quotationId"], Json(quotation)))
            c.commit()
    else:
        _quotations.append(quotation)
        _save_json()
    return quotation


def update_quotation_assignee(quotation_id: str, assignee_name: str) -> dict | None:
    if _USE_PG:
        q = get_quotation_by_id(quotation_id)
        if q is None:
            return None
        q["assignee"] = {"name": assignee_name}
        from psycopg2.extras import Json
        with _conn() as c, c.cursor() as cur:
            cur.execute("UPDATE quotations SET data = %s WHERE quotation_id = %s",
                        (Json(q), quotation_id))
            c.commit()
        return q
    q = get_quotation_by_id(quotation_id)
    if q is None:
        return None
    q["assignee"] = {"name": assignee_name}
    _save_json()
    return q
