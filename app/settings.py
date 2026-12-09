"""Runtime configuration, read from environment variables.

Every setting has a working default so the service starts with no configuration
at all. The AI extras (torch/transformers) are optional: if they are missing the
food endpoints report a clear 503 instead of crashing at import time.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"


def _str(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: _str("HLAI_ENV", "local"))
    log_level: str = field(default_factory=lambda: _str("HLAI_LOG_LEVEL", "INFO").upper())
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            item.strip()
            for item in _str(
                "HLAI_CORS_ORIGINS",
                # The deployed Angular site first, then the local dev ports, so the
                # browser is allowed out of the box in both places.
                "https://healthylifefe2026.z1.web.core.windows.net,"
                "http://localhost:3000,http://localhost:4200,http://localhost:5173",
            ).split(",")
            if item.strip()
        )
    )

    # Food recognition
    food_backend: str = field(default_factory=lambda: _str("HLAI_FOOD_BACKEND", "clip").lower())
    clip_model: str = field(default_factory=lambda: _str("HLAI_CLIP_MODEL", "openai/clip-vit-base-patch32"))
    tflite_model: str = field(default_factory=lambda: _str("HLAI_TFLITE_MODEL", ""))
    tflite_labels: str = field(default_factory=lambda: _str("HLAI_TFLITE_LABELS", ""))
    # Load CLIP during startup instead of on the first photo. Worth it in a container
    # (turns a 20 s first request into ~0.2 s) and pointless in tests.
    preload_food_model: bool = field(default_factory=lambda: _bool("HLAI_PRELOAD_FOOD_MODEL", False))
    food_min_confidence: float = field(default_factory=lambda: _float("HLAI_FOOD_MIN_CONFIDENCE", 0.35))
    food_min_margin: float = field(default_factory=lambda: _float("HLAI_FOOD_MIN_MARGIN", 0.10))

    # Chatbot (optional LLM; the offline engine works without it)
    llm_base_url: str = field(default_factory=lambda: _str("HLAI_LLM_BASE_URL", ""))
    llm_api_key: str = field(default_factory=lambda: _str("HLAI_LLM_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: _str("HLAI_LLM_MODEL", ""))

    # Barcode lookup (Open Food Facts, no key needed)
    off_base_url: str = field(default_factory=lambda: _str("HLAI_OFF_BASE_URL", "https://world.openfoodfacts.org"))
    barcode_timeout: float = field(default_factory=lambda: _float("HLAI_BARCODE_TIMEOUT", 6.0))
    barcode_cache_path: str = field(
        default_factory=lambda: _str("HLAI_BARCODE_CACHE", str(BASE_DIR / "data" / "user_data" / "barcode_cache.sqlite3"))
    )
    barcode_cache_ttl_days: float = field(default_factory=lambda: _float("HLAI_BARCODE_CACHE_TTL_DAYS", 30.0))

    # Caller authentication and rate limiting (see app/security.py)
    api_key: str = field(default_factory=lambda: _str("HLAI_API_KEY", ""))
    rate_limit_per_min: int = field(default_factory=lambda: _int("HLAI_RATE_LIMIT_PER_MIN", -1))

    # Storage
    db_path: str = field(default_factory=lambda: _str("HLAI_DB_PATH", str(BASE_DIR / "data" / "user_data" / "healthylife.sqlite3")))

    @property
    def effective_rate_limit(self) -> int:
        """Requests per minute per address: 120 in a deployment, off locally.

        Local runs and the test suite are not rate limited (a suite is hundreds of
        requests from one address in a few seconds); a deployment is, unless
        HLAI_RATE_LIMIT_PER_MIN says otherwise.
        """

        if self.rate_limit_per_min >= 0:
            return self.rate_limit_per_min
        return 0 if self.env == "local" else 120

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url and self.llm_model)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
