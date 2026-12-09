"""Medicine guide endpoint: a symptom in, common over-the-counter options out."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.data.medicines import CATEGORIES, all_needs
from app.medicines.guide import guide

router = APIRouter(tags=["medicines"])


class GuideRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=300, description="A symptom or a need, in Arabic or English")
    lang: str = Field("ar", description="ar or en")


@router.post("/v1/medicines/guide")
def medicine_guide(payload: GuideRequest):
    return guide(payload.query, lang=payload.lang)


@router.get("/v1/medicines/needs")
def medicine_needs():
    """The needs the guide covers, for the app's example chips."""
    return {
        "needs": [
            {"id": need.id, "title_en": need.title_en, "title_ar": need.title_ar, "category": need.category}
            for need in all_needs()
        ],
        "categories": [{"id": key, "title_en": en, "title_ar": ar} for key, en, ar in CATEGORIES],
    }
