import io
import os
import tempfile

# Must be set before app modules import settings.
os.environ.setdefault("HLAI_FOOD_BACKEND", "stub")
os.environ["HLAI_DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="hlai-test-"), "test.sqlite3")
os.environ["HLAI_BARCODE_CACHE"] = os.path.join(tempfile.mkdtemp(prefix="hlai-barcode-"), "cache.sqlite3")
os.environ["HLAI_LLM_BASE_URL"] = ""
os.environ["HLAI_LLM_MODEL"] = ""

import pytest  # noqa: E402
from PIL import Image  # noqa: E402


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.main import create_app

    return TestClient(create_app())


@pytest.fixture()
def image_bytes():
    def _make(color=(200, 120, 60), size=(320, 240)):
        buffer = io.BytesIO()
        Image.new("RGB", size, color).save(buffer, format="JPEG")
        return buffer.getvalue()

    return _make


@pytest.fixture()
def offline():
    from app.settings import Settings

    return Settings(llm_base_url="", llm_model="")
