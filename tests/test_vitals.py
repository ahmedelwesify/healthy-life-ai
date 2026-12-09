"""Vitals read: direction, category and the safety lines, from the readings alone."""

from __future__ import annotations


def _readings():
    return [
        {"kind": "blood_pressure", "date": "2026-11-01", "systolic": 146, "diastolic": 92},
        {"kind": "blood_pressure", "date": "2026-11-15", "systolic": 138, "diastolic": 88},
        {"kind": "blood_pressure", "date": "2026-11-29", "systolic": 131, "diastolic": 84},
        {"kind": "blood_sugar", "date": "2026-11-10", "value": 112, "context": "fasting"},
        {"kind": "blood_sugar", "date": "2026-11-24", "value": 105, "context": "fasting"},
        {"kind": "weight", "date": "2026-11-01", "value": 86.4},
        {"kind": "weight", "date": "2026-11-29", "value": 84.9},
    ]


def test_blood_pressure_trend_and_category(client):
    body = client.post(
        "/v1/vitals/analyze", json={"readings": _readings(), "lang": "ar", "height_cm": 178, "goal": "lose"}
    ).json()
    assert body["status"] == "ok"
    bp = next(metric for metric in body["metrics"] if metric["kind"] == "blood_pressure")
    assert bp["direction"] == "improving"
    assert bp["category"]["key"] == "stage1"
    assert bp["latest"]["systolic"] == 131
    assert bp["count"] == 3


def test_sugar_fasting_band_and_trend(client):
    body = client.post("/v1/vitals/analyze", json={"readings": _readings(), "lang": "ar"}).json()
    sugar = next(metric for metric in body["metrics"] if metric["kind"] == "blood_sugar")
    assert sugar["category"]["key"] == "prediabetes"
    assert sugar["direction"] == "improving"


def test_weight_with_goal(client):
    body = client.post("/v1/vitals/analyze", json={"readings": _readings(), "lang": "ar", "goal": "lose"}).json()
    weight = next(metric for metric in body["metrics"] if metric["kind"] == "weight")
    assert weight["direction"] == "improving"
    assert weight["change"] == -1.5


def test_crisis_reading_asks_for_a_doctor_now(client):
    body = client.post(
        "/v1/vitals/analyze",
        json={
            "readings": [
                {"kind": "blood_pressure", "date": "2026-12-01", "systolic": 186, "diastolic": 122},
            ],
            "lang": "ar",
        },
    ).json()
    assert body["needs_doctor_now"] is True
    assert body["headline_ar"].startswith("في قراية محتاجة طبيب قريب.")


def test_single_reading_says_it_cannot_call_a_direction(client):
    body = client.post(
        "/v1/vitals/analyze",
        json={"readings": [{"kind": "weight", "date": "2026-12-01", "value": 80}], "lang": "en"},
    ).json()
    weight = body["metrics"][0]
    assert weight["direction"] == "stable"
    assert "steady" in body["headline_en"]


def test_empty_and_invalid_readings(client):
    body = client.post("/v1/vitals/analyze", json={"readings": [], "lang": "ar"}).json()
    assert body["status"] == "empty"
    assert body["metrics"] == []

    body = client.post(
        "/v1/vitals/analyze",
        json={"readings": [{"kind": "temperature", "date": "2026-12-01", "value": 37}], "lang": "ar"},
    ).json()
    assert body["status"] == "empty"
    assert body["skipped"] == 1


def test_disclaimer_is_always_present(client):
    body = client.post("/v1/vitals/analyze", json={"readings": _readings(), "lang": "en"}).json()
    assert body["not_medical_advice"] is True
    assert "not a diagnosis" in body["disclaimer_en"]
    assert "Never change a medicine" in body["disclaimer_en"]
