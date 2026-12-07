"""Chatbot endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.chat.engine import answer, topics

router = APIRouter(tags=["chat"])


class Profile(BaseModel):
    weight_kg: float | None = None
    height_cm: float | None = None
    age_years: float | None = None
    sex: str | None = None
    activity_minutes: float | None = None
    activity_intensity: str | None = None
    steps: float | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    pregnant: bool | None = None
    lactating: bool | None = None
    kidney_disease: bool | None = None
    heart_failure: bool | None = None
    recent_intake_l_per_day: float | None = None
    urine_color: int | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    lang: str | None = Field(None, description="ar or en; detected when omitted")
    profile: Profile | None = None
    include_log_context: bool = True


@router.post("/v1/chat")
def chat(payload: ChatRequest, request: Request):
    store = request.app.state.store
    today = store.day_summary() if payload.include_log_context else None
    profile = payload.profile.model_dump(exclude_none=True) if payload.profile else None
    if profile:
        request.app.state.last_profile = {
            key: value
            for key, value in profile.items()
            if key
            in {
                "weight_kg",
                "age_years",
                "sex",
                "height_cm",
                "activity_minutes",
                "activity_intensity",
                "steps",
                "temperature_c",
                "humidity_pct",
                "pregnant",
                "lactating",
                "kidney_disease",
                "heart_failure",
                "recent_intake_l_per_day",
                "urine_color",
            }
        }
    return answer(
        payload.message,
        settings=request.app.state.settings,
        lang=payload.lang,
        profile=profile,
        today=today,
    )


@router.get("/v1/chat/topics")
def chat_topics():
    return {"topics": topics()}
