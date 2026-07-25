# Quotations API — owned endpoints

These two endpoints are owned by [your name]. Everything else (`GET /api/quotations`,
`GET /api/quotations/{id}`) is a temporary dev-only stand-in in `app/routers/quotations.py`
— replace/extend those as needed for the price-sheet parsing / Gmail-trigger logic.

Base URL (local dev): `http://localhost:4000`

Interactive docs (while the server is running): `http://localhost:4000/docs`
Raw OpenAPI schema: `http://localhost:4000/openapi.json`

---

## POST /api/quotations/generate

Creates a new quotation. `assignee.name` defaults to `"SuperAdmin"` until reassigned.

**Request:** no body.

**Response `201`:**

```json
{
  "quotationId": "qt_5522b414-8fb8-4966-9eee-e0cefc0a51ec",
  "quotationNumber": "QT-2026-000002",
  "quotationDate": "2026-07-25",
  "status": "draft",
  "assignee": { "name": "SuperAdmin" },
  "from": null,
  "to": null,
  "items": [],
  "summary": {
    "totalQuantity": 0,
    "subTotal": 0,
    "discountPercentage": 0,
    "discountAmount": 0,
    "total": 0
  },
  "termsAndConditions": [
    "Prices are exclusive of GST.",
    "Payment Terms: 100% Advance.",
    "Quotation Validity: 30 Days."
  ],
  "remarks": "",
  "editable": true,
  "currency": "INR"
}
```

```bash
curl -X POST http://localhost:4000/api/quotations/generate
```

---

## PATCH /api/quotations/{quotationId}/assignee

Updates the assignee name on an existing quotation.

**Request body:**

```json
{ "assigneeName": "Priya Rao" }
```

**Response `200`:** the full, updated quotation object (same shape as above).

**Errors:**

| Status | Cause                                  | Body                                                                                     |
| ------ | --------------------------------------- | ----------------------------------------------------------------------------------------- |
| `404`  | `quotationId` doesn't exist             | `{"detail": "Quotation not found"}`                                                       |
| `422`  | `assigneeName` missing/empty            | `{"detail": [{"type": "string_too_short", "loc": ["body", "assigneeName"], ...}]}`        |

```bash
curl -X PATCH http://localhost:4000/api/quotations/qt_12345/assignee \
  -H "Content-Type: application/json" \
  -d '{"assigneeName":"Priya Rao"}'
```

---

## Shared data model

Both endpoints read/write the same in-memory list in `app/store.py` (`quotations`). If your
logic (price-sheet parsing, quotation generation from Gmail) needs to create or modify
quotations directly, use the helpers already there (`create_quotation`,
`get_quotation_by_id`, `list_quotations`) rather than a separate store, so both halves of the
API stay consistent. The full quotation shape is defined in `app/data/seed_quotation.py`.
