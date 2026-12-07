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
                "HLAI_CORS_ORIGINS", "http://localhost:3000,http://localhost:5173"
            ).split(",")
            if item.strip()
        )
    )

    # Food recognition
    food_backend: str = field(default_factory=lambda: _str("HLAI_FOOD_BACKEND", "clip").lower())
    clip_model: str = field(default_factory=lambda: _str("HLAI_CLIP_MODEL", "openai/clip-vit-base-patch32"))
    tflite_model: str = field(default_factory=lambda: _str("HLAI_TFLITE_MODEL", ""))
    tflite_labels: str = field(default_factory=lambda: _str("HLAI_TFLITE_LABELS", ""))
    food_min_confidence: float = field(default_factory=lambda: _float("HLAI_FOOD_MIN_CONFIDENCE", 0.35))
    food_min_margin: float = field(default_factory=lambda: _float("HLAI_FOOD_MIN_MARGIN", 0.10))

    # Chatbot (optional LLM; the offline engine works without it)
    llm_base_url: str = field(default_factory=lambda: _str("HLAI_LLM_BASE_URL", ""))
    llm_api_key: str = field(default_factory=lambda: _str("HLAI_LLM_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: _str("HLAI_LLM_MODEL", ""))

    # Storage
    db_path: str = field(default_factory=lambda: _str("HLAI_DB_PATH", str(BASE_DIR / "data" / "user_data" / "healthylife.sqlite3")))

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url and self.llm_model)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
