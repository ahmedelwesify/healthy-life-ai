"""Healthy Life AI service.

Run with:  uvicorn app.main:app --reload --port 8000
Docs:      http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.routers import (
    barcode,
    chat,
    daily_plan,
    food,
    labs,
    log,
    medicines,
    meta,
    plan,
    vitals,
    voice,
    water,
)
from app.security import ApiKeyMiddleware, RateLimitMiddleware
from app.settings import get_settings
from app.tracking.store import Store

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(levelname)s %(name)s: %(message)s")
    app.state.settings = settings
    # The store is built once in create_app(), so a plain TestClient that never
    # runs lifespan events still gets one. Reuse it here instead of opening a
    # second connection to the same SQLite file.
    logger.info("healthy-life-ai %s ready (food backend=%s)", __version__, settings.food_backend)

    if settings.preload_food_model:
        # Loading CLIP takes ~20 s on CPU. Do it here so the first user photo is fast,
        # and never let a failure take the service down: the endpoint reports 503 itself.
        import anyio

        from app.food.backends import get_backend

        try:
            def _load():
                backend = get_backend(settings)
                warmup = getattr(backend, "warmup", None)
                if callable(warmup):
                    warmup()
                return backend

            await anyio.to_thread.run_sync(_load)
            logger.info("food backend preloaded and warmed")
        except Exception as error:  # pragma: no cover - depends on the host
            logger.warning("food backend preload failed; photo endpoints will report 503: %s", error)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Healthy Life AI",
        version=__version__,
        description=(
            "Food recognition with macros and portion estimates, a hydration model with published references, "
            "a bilingual nutrition chatbot, a weekly meal planner, healthier swaps and progress forecasting, "
            "plus a lab-result reader, a vitals trend read and an over-the-counter medicine guide. "
            "Egyptian dish catalog, Arabic and English."
        ),
        lifespan=lifespan,
    )
    # Added first, so the CORS middleware below ends up outermost and a 401 or a
    # 429 still carries the headers a browser needs to read the answer.
    app.add_middleware(RateLimitMiddleware, per_minute=settings.effective_rate_limit)
    app.add_middleware(ApiKeyMiddleware, api_key=settings.api_key, env=settings.env)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    for module in (meta, food, barcode, water, chat, plan, daily_plan, log, voice, labs, vitals, medicines):
        app.include_router(module.router)
    # Also set state here, not only in lifespan, so the app works under a plain
    # TestClient(app) and any ASGI host that does not run lifespan events.
    app.state.settings = settings
    app.state.store = Store(settings.db_path)
    return app


app = create_app()
