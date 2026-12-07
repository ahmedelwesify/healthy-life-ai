def test_health(client):
    payload = client.get("/health").json()
    assert payload["status"] == "ok"
    assert payload["catalog_size"] >= 30
    assert payload["food"]["backend"] == "stub"


def test_food_analyze_and_compat(client, image_bytes):
    response = client.post("/v1/food/analyze", files={"image": ("meal.jpg", image_bytes(), "image/jpeg")}, data={"grams": "400"})
    assert response.status_code == 200
    body = response.json()
    assert body["dish"]["dish_id"] == "koshari"
    assert body["nutrition"]["kcal"] > 0

    legacy = client.post("/food/predict", files={"image": ("meal.jpg", image_bytes(), "image/jpeg")}, data={"portion_multiplier": "1.0"})
    assert legacy.status_code == 200
    legacy_body = legacy.json()
    assert legacy_body["estimated_calories_kcal"] > 0
    assert "top_suggestions" in legacy_body and "nutrition" in legacy_body


def test_bad_image_is_rejected(client):
    assert client.post("/v1/food/analyze", files={"image": ("x.jpg", b"not-an-image", "image/jpeg")}).status_code == 400


def test_water_endpoints(client):
    payload = {"weight_kg": 82, "age_years": 22, "sex": "male", "activity_minutes": 60, "temperature_c": 34}
    target = client.post("/v1/water/target", json=payload).json()
    assert target["drinking_water_l"] > 2.0 and target["references"]

    legacy = client.post("/water/predict", json={"weight_kg": 82, "age_years": 22, "sex": "male"}).json()
    assert legacy["predicted_plain_water_intake_liters_day"] > 1.5

    assert client.post("/v1/water/log", json={"ml": 500}).json()["total_ml"] >= 500


def test_chat_and_catalog(client):
    reply = client.post("/v1/chat", json={"message": "how much protein do I need?"}).json()
    assert reply["reply"] and reply["lang"] == "en"
    assert client.get("/v1/catalog/dishes", params={"q": "كشري"}).json()["count"] == 1
    assert client.get("/v1/catalog/dishes/koshari").json()["per_100g"]["kcal"] > 0


def test_log_insights_and_forecast(client):
    for day, kg in (("2026-12-01", 85.0), ("2026-12-04", 84.2), ("2026-12-08", 83.6), ("2026-12-12", 83.0)):
        assert client.post("/v1/log/weight", json={"kg": kg, "day": day}).status_code == 200
    assert client.post("/v1/log/meal", json={"dish_id": "koshari", "grams": 450}).status_code == 200
    insights = client.post("/v1/log/insights", json={"weight_kg": 83, "height_cm": 178, "age_years": 22, "days": 7}).json()
    assert insights["days_logged"] >= 1
    forecast = client.post("/v1/progress/forecast", json={"tdee_kcal": 2800, "avg_intake_kcal": 2300, "goal_weight_kg": 78}).json()
    assert forecast["status"] == "ok" and forecast["rate_kg_per_week"] < 0 and forecast["scenarios"]


def test_plan_endpoints(client):
    plan = client.post("/v1/plan/weekly", json={"weight_kg": 82, "height_cm": 178, "age_years": 22, "days": 3}).json()
    assert len(plan["days"]) == 3
    assert client.post("/v1/swaps", json={"dish_id": "taameya"}).json()["count"] >= 1
