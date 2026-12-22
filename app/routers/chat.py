"""Chatbot endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.chat import memory
from app.chat.engine import answer, split_appended_context, topics, welcome
from app.security import CurrentUser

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


class Turn(BaseModel):
    role: str = Field(description="user or assistant")
    content: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    lang: str | None = Field(None, description="ar or en; detected when omitted")
    profile: Profile | None = None
    include_log_context: bool = True
    history: list[Turn] | None = Field(
        None,
        max_length=20,
        description="Earlier turns, if the caller keeps them. The service remembers the last few itself.",
    )


@router.post("/v1/chat")
def chat(payload: ChatRequest, request: Request, user_id: str = CurrentUser):
    store = request.app.state.store
    today = store.day_summary(user_id=user_id) if payload.include_log_context else None
    profile = payload.profile.model_dump(exclude_none=True) if payload.profile else None
    # A follow-up like "ساعدني" is only meaningful next to the turn before it. With
    # no user id every caller shares one anonymous bucket, so remembering there
    # would hand one person's question to the next; those callers must send their
    # own history instead.
    if payload.history:
        history = [turn.model_dump() for turn in payload.history]
    else:
        history = memory.history(user_id) if user_id else []
    result = answer(
        payload.message,
        settings=request.app.state.settings,
        lang=payload.lang,
        profile=profile,
        today=today,
        history=history,
    )
    if user_id:
        memory.remember(user_id, split_appended_context(payload.message)[0], result["reply"])
    return result


class WelcomeRequest(BaseModel):
    name: str | None = Field(None, max_length=80, description="Display name, if the app knows it")
    lang: str | None = Field(None, description="ar or en; Arabic when omitted")


@router.post("/v1/chat/welcome")
def chat_welcome(payload: WelcomeRequest | None = None):
    payload = payload or WelcomeRequest()
    return welcome(name=payload.name, lang=payload.lang)


@router.get("/v1/chat/topics")
def chat_topics():
    return {"topics": topics()}
