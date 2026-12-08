import pytest
from PIL import Image

from app.data.catalog import get_dish
from app.food.service import analyze
from app.settings import Settings


def test_analysis_math_matches_catalog():
    result = analyze(Image.new("RGB", (64, 64)), Settings(food_backend="stub"), grams=500)
    dish = get_dish("koshari")
    assert result["dish"]["dish_id"] == "koshari"
    assert result["nutrition"]["kcal"] == round(dish.kcal_100g * 5, 1)
    assert result["portion"]["method"] == "user_supplied"
    assert result["status"] == "ok"
    assert result["needs_confirmation"] is False


def test_user_correction_is_respected():
    result = analyze(Image.new("RGB", (64, 64)), Settings(food_backend="stub"), dish_id_override="taameya")
    assert result["status"] == "corrected"
    assert result["dish"]["dish_id"] == "taameya"


def test_low_confidence_is_flagged_not_hidden():
    result = analyze(Image.new("RGB", (64, 64)), Settings(food_backend="stub", food_min_confidence=0.95))
    assert result["status"] == "unsure"
    assert result["needs_confirmation"] is True
    assert result["confirmation_ar"] and result["confirmation_en"]
    assert len(result["candidates"]) >= 2


def test_plate_scale_portion():
    result = analyze(Image.new("RGB", (64, 64)), Settings(food_backend="stub"), plate_diameter_cm=32)
    assert result["portion"]["method"] == "plate_scale"
    assert result["portion"]["confidence"] == "low"


def test_legacy_dish_id_resolves_to_the_catalog_dish():
    # The Angular app still sends the earlier service's id for this dish.
    assert get_dish("fattah_beef") is get_dish("fattah")
    result = analyze(Image.new("RGB", (64, 64)), Settings(food_backend="stub"), dish_id_override="fattah_beef")
    assert result["status"] == "corrected"
    assert result["dish"]["dish_id"] == "fattah"


def test_unknown_dish_raises():
    with pytest.raises(KeyError):
        analyze(Image.new("RGB", (64, 64)), Settings(food_backend="stub"), dish_id_override="nope")


def test_health_score_is_explainable():
    result = analyze(Image.new("RGB", (64, 64)), Settings(food_backend="stub"), grams=300)
    parts = {part["name"] for part in result["health"]["parts"]}
    assert {"protein", "fiber", "sugar_penalty", "sodium_penalty"} <= parts
    assert 0 <= result["health"]["score"] <= 100
