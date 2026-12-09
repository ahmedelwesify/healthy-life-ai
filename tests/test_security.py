"""The gate in front of the service: caller key, rate limit, upload limits."""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image


@pytest.fixture()
def make_client(monkeypatch):
    """Builds an app with the given environment, then puts the cache back."""

    def _build(**env: str) -> TestClient:
        for key, value in env.items():
            monkeypatch.setenv(key, value)

        from app.main import create_app
        from app.settings import get_settings

        get_settings.cache_clear()
        return TestClient(create_app())

    yield _build

    from app.settings import get_settings

    get_settings.cache_clear()


def test_key_is_required_once_it_is_configured(make_client):
    client = make_client(HLAI_API_KEY="test-key", HLAI_ENV="production")

    assert client.get("/v1/catalog/dishes").status_code == 401
    assert client.get("/v1/catalog/dishes", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/v1/catalog/dishes", headers={"X-API-Key": "test-key"}).status_code == 200


def test_health_stays_open_for_the_container_healthcheck(make_client):
    client = make_client(HLAI_API_KEY="test-key", HLAI_ENV="production")

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_a_deployment_without_a_key_refuses_to_answer(make_client):
    client = make_client(HLAI_ENV="production")

    response = client.get("/v1/catalog/dishes")

    assert response.status_code == 503
    assert "HLAI_API_KEY" in response.json()["detail"]


def test_local_runs_need_no_key(make_client):
    client = make_client(HLAI_ENV="local")

    assert client.get("/v1/catalog/dishes").status_code == 200


def test_the_rate_limit_answers_429(make_client):
    client = make_client(HLAI_RATE_LIMIT_PER_MIN="2")

    assert client.get("/v1/catalog/dishes").status_code == 200
    assert client.get("/v1/catalog/dishes").status_code == 200
    assert client.get("/v1/catalog/dishes").status_code == 429


def test_a_photo_with_too_many_pixels_is_refused(client, image_bytes, monkeypatch):
    from app import http_utils

    monkeypatch.setattr(http_utils, "MAX_IMAGE_PIXELS", 10_000)

    response = client.post("/v1/food/recognize", files={"image": ("plate.jpg", image_bytes(size=(400, 400)), "image/jpeg")})

    assert response.status_code == 413
    assert "pixels" in response.json()["detail"]


def test_only_jpg_png_and_webp_are_decoded(client):
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (10, 200, 10)).save(buffer, format="GIF")

    response = client.post("/v1/food/recognize", files={"image": ("plate.gif", buffer.getvalue(), "image/gif")})

    assert response.status_code == 400
    assert "JPG, PNG or WebP" in response.json()["detail"]


def test_a_401_still_carries_the_cors_headers_the_browser_needs(make_client):
    """The key check runs inside CORS, so the app can read the 401 instead of a CORS error."""

    client = make_client(HLAI_API_KEY="test-key", HLAI_ENV="production")
    origin = "https://healthylifefe2026.z1.web.core.windows.net"

    response = client.get("/v1/catalog/dishes", headers={"Origin": origin})

    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == origin

    preflight = client.options(
        "/v1/catalog/dishes",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-api-key",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
