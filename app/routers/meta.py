"""Health and model information."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app import __version__
from app.data.catalog import all_dishes
from app.chat import providers
from app.food.backends import BackendUnavailable, get_backend
from app.water.references import REFERENCES

router = APIRouter(tags=["meta"])


@router.get("/health")
def health(request: Request):
    settings = request.app.state.settings
    food = {"backend": settings.food_backend, "available": False}
    try:
        info = get_backend(settings).info()
        food.update(info)
        food["available"] = True
    except BackendUnavailable as error:
        food["error"] = str(error)
    return {
        "status": "ok",
        "version": __version__,
        "food": food,
        "catalog_size": len(all_dishes()),
        "chat_llm": "configured" if settings.llm_enabled else "offline engine",
        # Which endpoint is configured, and why the last call failed. The key is
        # never part of this; the base URL is, so a doubled path is visible.
        "chat_llm_detail": {
            "model": settings.llm_model or None,
            "base_url": settings.llm_base_url or None,
            "endpoint": providers.endpoint(settings.llm_base_url) if settings.llm_enabled else None,
            "last_error": providers.last_error(),
        },
    }


@router.get("/v1/meta/models")
def models(request: Request):
    settings = request.app.state.settings
    food = {"backend": settings.food_backend}
    try:
        food.update(get_backend(settings).info())
    except BackendUnavailable as error:
        food["error"] = str(error)
    return {
        "version": __version__,
        "food": food,
        "chat": {
            "engine": "llm + grounded context" if settings.llm_enabled else "grounded retrieval",
            "knowledge_base_docs": __import__("app.chat.retrieval", fromlist=["documents"]).documents().__len__(),
        },
        "water": {"model": "hydration_needs_model", "references": REFERENCES},
        "catalog": {"dishes": len(all_dishes()), "language": ["ar", "en"]},
        "disclaimer": "Educational estimates. Not medical advice.",
    }
