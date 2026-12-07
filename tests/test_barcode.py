"""Barcode path: exact identification, unreliable upstream, honest gaps.

The upstream is mocked here on purpose - a test suite must not depend on a volunteer
API staying up, and the interesting cases are the ones the live API rarely produces
on demand (missing macros, 429, not in the database).
"""

from __future__ import annotations

import dataclasses

import pytest

from app.barcode.codes import is_valid_barcode
from app.barcode.off import Product, UpstreamError
from app.barcode.service import InvalidBarcode, lookup


def _product(**overrides) -> Product:
    base = dict(
        barcode="6221039100019",
        name="Juhayna Full Cream Milk",
        name_ar="جهينة حليب كامل الدسم",
        brands="Juhayna",
        quantity="1 L",
        serving_size="250 ml",
        serving_quantity_g=250.0,
        kcal_100g=64.0,
        protein_100g=3.3,
        carbs_100g=4.7,
        fat_100g=3.6,
        fiber_100g=0.0,
        sugar_100g=4.7,
        sodium_mg_100g=44.0,
        nutriscore="b",
        nova_group=1,
        categories=["dairies", "milks"],
        image_url=None,
        source_url="https://world.openfoodfacts.org/product/6221039100019",
    )
    base.update(overrides)
    return Product(**base)


@pytest.fixture()
def settings(tmp_path):
    from app.settings import Settings

    return Settings(barcode_cache_path=str(tmp_path / "cache.sqlite3"))


def test_checksum_accepts_real_codes_and_rejects_typos():
    assert is_valid_barcode("6221039100019")
    assert is_valid_barcode("4006381333931")
    assert not is_valid_barcode("6221039100018")  # last digit changed
    assert not is_valid_barcode("12345")
    assert not is_valid_barcode("abcdefghij")


def test_lookup_scales_the_label_to_the_serving(settings, monkeypatch):
    monkeypatch.setattr("app.barcode.service.fetch_product", lambda *a, **k: _product())
    result = lookup("6221039100019", settings)
    assert result["status"] == "ok"
    assert result["portion"] == {"grams": 250.0, "basis": "serving_size", "unit": "g"}
    assert result["nutrition"]["kcal"] == 160.0  # 64 kcal/100 g x 2.5
    assert result["nutrition"]["protein_g"] == 8.2
    assert result["health"]["score"] >= 0
    assert result["provenance"]["cached"] is False


def test_weighed_portion_beats_the_serving_size(settings, monkeypatch):
    monkeypatch.setattr("app.barcode.service.fetch_product", lambda *a, **k: _product())
    result = lookup("6221039100019", settings, grams=100)
    assert result["portion"]["basis"] == "weighed"
    assert result["nutrition"]["kcal"] == 64.0


def test_missing_macros_are_reported_not_invented(settings, monkeypatch):
    monkeypatch.setattr(
        "app.barcode.service.fetch_product",
        lambda *a, **k: _product(protein_100g=None, fiber_100g=None, sodium_mg_100g=None),
    )
    result = lookup("6221039100019", settings)
    assert result["status"] == "incomplete"
    assert set(result["nutrition"]["missing"]) == {"protein", "fiber", "sodium"}
    assert any("Label is incomplete" in note for note in result["warnings"])


def test_product_without_energy_returns_no_nutrition(settings, monkeypatch):
    monkeypatch.setattr("app.barcode.service.fetch_product", lambda *a, **k: _product(kcal_100g=None))
    result = lookup("6221039100019", settings)
    assert result["status"] == "incomplete"
    assert result["nutrition"] is None
    assert result["health"] is None
    assert result["needs_confirmation"] is True


def test_unknown_barcode_is_not_an_error(settings, monkeypatch):
    monkeypatch.setattr("app.barcode.service.fetch_product", lambda *a, **k: None)
    result = lookup("6221039100019", settings)
    assert result["status"] == "not_found"
    assert result["product"] is None
    assert "not in Open Food Facts" in result["warnings"][0]


def test_upstream_failure_surfaces_as_upstream_error(settings, monkeypatch):
    def boom(*args, **kwargs):
        raise UpstreamError("Open Food Facts returned 503.")

    monkeypatch.setattr("app.barcode.service.fetch_product", boom)
    with pytest.raises(UpstreamError):
        lookup("6221039100019", settings)


def test_second_lookup_comes_from_cache(settings, monkeypatch):
    calls = {"n": 0}

    def counting(*args, **kwargs):
        calls["n"] += 1
        return _product()

    monkeypatch.setattr("app.barcode.service.fetch_product", counting)
    first = lookup("6221039100019", settings)
    second = lookup("6221039100019", settings)
    assert calls["n"] == 1
    assert first["provenance"]["cached"] is False
    assert second["provenance"]["cached"] is True
    assert second["nutrition"] == first["nutrition"]


def test_invalid_barcode_raises(settings):
    with pytest.raises(InvalidBarcode):
        lookup("6221039100018", settings)


def test_api_returns_502_when_the_database_is_down(client, monkeypatch):
    def boom(*args, **kwargs):
        raise UpstreamError("Open Food Facts is rate-limiting requests; try again shortly.")

    monkeypatch.setattr("app.barcode.service.fetch_product", boom)
    response = client.post("/v1/barcode/lookup", json={"barcode": "6221039100019"})
    assert response.status_code == 502
    assert "unavailable" in response.json()["detail"]


def test_api_returns_422_for_a_bad_checksum(client):
    response = client.post("/v1/barcode/lookup", json={"barcode": "6221039100018"})
    assert response.status_code == 422


def test_api_happy_path_and_get_route(client, monkeypatch):
    monkeypatch.setattr("app.barcode.service.fetch_product", lambda *a, **k: _product())
    response = client.get("/v1/barcode/6221039100019")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["product"]["brands"] == "Juhayna"
    assert body["nutrition"]["kcal"] == 160.0
