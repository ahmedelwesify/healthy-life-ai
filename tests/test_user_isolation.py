"""Two callers must never see each other's log."""

from __future__ import annotations

import sqlite3

from app.tracking.store import Store

# The database file is shared by the whole suite, so each test uses its own ids.
def users(name: str) -> tuple[dict, dict]:
    return (
        {"X-User-Id": f"alice-{name}"},
        {"X-User-Id": f"bob-{name}"},
    )


def _log_meal(client, headers, name="koshari"):
    response = client.post(
        "/v1/log/meal",
        json={"dish_id": "koshari", "grams": 300, "source": "manual"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_a_meal_logged_by_one_user_is_invisible_to_another(client):
    ALICE, BOB = users("invisible")
    # The anonymous bucket is shared by every caller that sends no id, and other
    # tests write to it, so this counts the change rather than the total.
    anonymous_before = client.get("/v1/log/day").json()["summary"]["meals"]

    _log_meal(client, ALICE)

    assert client.get("/v1/log/day", headers=ALICE).json()["summary"]["meals"] == 1
    assert client.get("/v1/log/day", headers=BOB).json()["summary"]["meals"] == 0
    assert client.get("/v1/log/day").json()["summary"]["meals"] == anonymous_before


def test_water_and_weight_are_separated_too(client):
    ALICE, BOB = users("water")
    assert client.post("/v1/water/log", json={"ml": 500}, headers=ALICE).status_code == 200
    assert client.post("/v1/log/weight", json={"kg": 80}, headers=ALICE).status_code == 200

    assert client.get("/v1/water/today", headers=ALICE).json()["consumed_ml"] == 500
    assert client.get("/v1/water/today", headers=BOB).json()["consumed_ml"] == 0

    alice_forecast = client.post("/v1/progress/forecast", json={}, headers=ALICE).json()
    bob_forecast = client.post("/v1/progress/forecast", json={}, headers=BOB).json()
    assert alice_forecast != bob_forecast


def test_the_daily_summary_counts_only_the_caller(client):
    ALICE, BOB = users("summary")
    _log_meal(client, ALICE)
    _log_meal(client, BOB)
    _log_meal(client, BOB)

    assert client.get("/v1/log/day", headers=ALICE).json()["summary"]["meals"] == 1
    assert client.get("/v1/log/day", headers=BOB).json()["summary"]["meals"] == 2


def test_an_id_that_is_not_a_plain_identifier_is_refused(client):
    response = client.get("/v1/log/day", headers={"X-User-Id": "alice' OR 1=1 --"})

    assert response.status_code == 400
    assert "X-User-Id" in response.json()["detail"]


def test_a_database_written_before_the_user_column_still_opens(tmp_path):
    """Old rows land in the anonymous bucket instead of disappearing."""

    path = tmp_path / "old.sqlite3"
    old_schema = """
    CREATE TABLE meals (
        id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, ts TEXT NOT NULL, dish_id TEXT NOT NULL,
        name_en TEXT, grams REAL NOT NULL, kcal REAL NOT NULL, protein_g REAL NOT NULL, carbs_g REAL NOT NULL,
        fat_g REAL NOT NULL, fiber_g REAL NOT NULL, sugar_g REAL NOT NULL, sodium_mg REAL NOT NULL,
        source TEXT, confidence REAL);
    CREATE TABLE water (day TEXT PRIMARY KEY, ml REAL NOT NULL);
    CREATE TABLE weights (day TEXT PRIMARY KEY, kg REAL NOT NULL, ts TEXT NOT NULL);
    INSERT INTO meals (day, ts, dish_id, name_en, grams, kcal, protein_g, carbs_g, fat_g, fiber_g, sugar_g,
                       sodium_mg, source, confidence)
        VALUES ('2026-12-01', '2026-12-01T10:00:00', 'koshari', 'Koshari', 300, 480, 18, 82, 9, 8, 4, 700, 'manual', NULL);
    INSERT INTO water (day, ml) VALUES ('2026-12-01', 750);
    INSERT INTO weights (day, kg, ts) VALUES ('2026-12-01', 82.5, '2026-12-01T07:00:00');
    """
    conn = sqlite3.connect(path)
    conn.executescript(old_schema)
    conn.commit()
    conn.close()

    store = Store(path)

    assert len(store.day_meals("2026-12-01")) == 1
    assert store.get_water("2026-12-01") == 750
    assert store.weights() == [{"day": "2026-12-01", "kg": 82.5}]
    # And nothing leaked into a named user's bucket.
    assert store.day_meals("2026-12-01", user_id="alice-1111") == []
    assert store.get_water("2026-12-01", user_id="alice-1111") == 0.0
    assert store.weights(user_id="alice-1111") == []
