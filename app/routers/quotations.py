from typing import Optional

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.store import (
    create_quotation,
    get_quotation_by_id,
    list_quotations,
    update_quotation_assignee,
)

router = APIRouter(prefix="/api/quotations", tags=["quotations"])


# --- Read endpoints -------------------------------------------------
# Minimal stand-ins so the UI has something to call during development.
# The teammate owning the rest of the backend logic may replace/extend
# these (e.g. once quotations are generated from parsed price sheets).


@router.get("")
def get_quotations():
    return list_quotations()


@router.get("/{quotation_id}")
def get_quotation(quotation_id: str):
    quotation = get_quotation_by_id(quotation_id)
    if quotation is None:
        raise HTTPException(status_code=404, detail="Quotation not found")
    return quotation


# --- Owned endpoints --------------------------------------------------


class GenerateQuotationRequest(BaseModel):
    """Optional payload for programmatic generation (e.g. the Oscar RFQ pipeline).
    Every field is optional so an empty POST still yields a blank draft — keeping
    the frontend "Generate" button working unchanged. `from` is aliased because
    it is a Python keyword."""
    model_config = ConfigDict(populate_by_name=True)

    from_: Optional[dict] = Field(default=None, alias="from")
    to: Optional[dict] = None
    items: Optional[list] = None
    summary: Optional[dict] = None
    termsAndConditions: Optional[list] = None
    remarks: Optional[str] = None
    currency: Optional[str] = None


@router.post("/generate", status_code=201)
def generate_quotation(body: Optional[GenerateQuotationRequest] = Body(default=None)):
    """Generate Quotation: creates a new quotation, defaulting the assignee
    to "SuperAdmin" until it's reassigned via the endpoint below. An optional
    body populates the quotation (used by the Oscar RFQ pipeline); no body →
    a blank draft as before."""
    data = body.model_dump(by_alias=True, exclude_none=True) if body else None
    return create_quotation(data)


class UpdateAssigneeRequest(BaseModel):
    assigneeName: str = Field(min_length=1)


@router.patch("/{quotation_id}/assignee")
def update_assignee(quotation_id: str, body: UpdateAssigneeRequest):
    """Update Quotation Assignee: sets the assignee name on an existing quotation."""
    quotation = update_quotation_assignee(quotation_id, body.assigneeName.strip())
    if quotation is None:
        raise HTTPException(status_code=404, detail="Quotation not found")
    return quotation
