"""SQLite food, water and weight log.

One file, standard library only, so the team can inspect it with any SQLite tool.
The service is stateless apart from this file, which keeps deployment simple and
makes the demo reproducible.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    ts TEXT NOT NULL,
    dish_id TEXT NOT NULL,
    name_en TEXT,
    grams REAL NOT NULL,
    kcal REAL NOT NULL,
    protein_g REAL NOT NULL,
    carbs_g REAL NOT NULL,
    fat_g REAL NOT NULL,
    fiber_g REAL NOT NULL,
    sugar_g REAL NOT NULL,
    sodium_mg REAL NOT NULL,
    source TEXT,
    confidence REAL
);
CREATE INDEX IF NOT EXISTS idx_meals_day ON meals(day);

CREATE TABLE IF NOT EXISTS water (
    day TEXT PRIMARY KEY,
    ml REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS weights (
    day TEXT PRIMARY KEY,
    kg REAL NOT NULL,
    ts TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    # -- meals -----------------------------------------------------------
    def add_meal(
        self,
        *,
        dish_id: str,
        name_en: str,
        grams: float,
        nutrition: dict[str, float],
        day: str | None = None,
        source: str = "manual",
        confidence: float | None = None,
    ) -> dict:
        day = day or date.today().isoformat()
        ts = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cursor = conn.execute(
                """INSERT INTO meals (day, ts, dish_id, name_en, grams, kcal, protein_g, carbs_g, fat_g,
                       fiber_g, sugar_g, sodium_mg, source, confidence)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    day,
                    ts,
                    dish_id,
                    name_en,
                    grams,
                    nutrition["kcal"],
                    nutrition["protein_g"],
                    nutrition["carbs_g"],
                    nutrition["fat_g"],
                    nutrition["fiber_g"],
                    nutrition["sugar_g"],
                    nutrition["sodium_mg"],
                    source,
                    confidence,
                ),
            )
            meal_id = cursor.lastrowid
        return {"id": meal_id, "day": day, "ts": ts, "dish_id": dish_id, "grams": grams, **nutrition}

    def day_meals(self, day: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM meals WHERE day = ? ORDER BY ts", (day,)).fetchall()
        return [dict(row) for row in rows]

    def day_summary(self, day: str | None = None) -> dict:
        day = day or date.today().isoformat()
        meals = self.day_meals(day)
        keys = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "sugar_g", "sodium_mg")
        totals = {key: round(sum(meal[key] for meal in meals), 1) for key in keys}
        totals["day"] = day
        totals["meals"] = len(meals)
        totals["water_ml"] = self.get_water(day)
        return totals

    def daily_totals(self, days: int = 7, end: str | None = None) -> list[dict]:
        end_day = date.fromisoformat(end) if end else date.today()
        start_day = end_day - timedelta(days=days - 1)
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT day, SUM(kcal) AS kcal, SUM(protein_g) AS protein_g, SUM(carbs_g) AS carbs_g,
                          SUM(fat_g) AS fat_g, SUM(fiber_g) AS fiber_g, SUM(sugar_g) AS sugar_g,
                          SUM(sodium_mg) AS sodium_mg, COUNT(*) AS meals
                   FROM meals WHERE day BETWEEN ? AND ? GROUP BY day ORDER BY day""",
                (start_day.isoformat(), end_day.isoformat()),
            ).fetchall()
        return [dict(row) for row in rows]

    def top_dishes(self, days: int = 30) -> list[dict]:
        since = (date.today() - timedelta(days=days)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT dish_id, name_en, COUNT(*) AS times, SUM(grams) AS grams, SUM(kcal) AS kcal
                   FROM meals WHERE day >= ? GROUP BY dish_id ORDER BY times DESC LIMIT 10""",
                (since,),
            ).fetchall()
        return [dict(row) for row in rows]

    # -- water -----------------------------------------------------------
    def add_water(self, ml: float, day: str | None = None) -> float:
        day = day or date.today().isoformat()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO water (day, ml) VALUES (?, ?)
                   ON CONFLICT(day) DO UPDATE SET ml = ml + excluded.ml""",
                (day, ml),
            )
            total = conn.execute("SELECT ml FROM water WHERE day = ?", (day,)).fetchone()["ml"]
        return float(total)

    def get_water(self, day: str | None = None) -> float:
        day = day or date.today().isoformat()
        with self._connect() as conn:
            row = conn.execute("SELECT ml FROM water WHERE day = ?", (day,)).fetchone()
        return float(row["ml"]) if row else 0.0

    def water_average(self, days: int = 7) -> float | None:
        since = (date.today() - timedelta(days=days)).isoformat()
        with self._connect() as conn:
            row = conn.execute("SELECT AVG(ml) AS avg_ml FROM water WHERE day >= ?", (since,)).fetchone()
        return None if row["avg_ml"] is None else float(row["avg_ml"])

    # -- weight ----------------------------------------------------------
    def add_weight(self, kg: float, day: str | None = None) -> dict:
        day = day or date.today().isoformat()
        ts = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO weights (day, kg, ts) VALUES (?,?,?)
                   ON CONFLICT(day) DO UPDATE SET kg = excluded.kg, ts = excluded.ts""",
                (day, kg, ts),
            )
        return {"day": day, "kg": kg}

    def weights(self, limit: int = 120) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT day, kg FROM weights ORDER BY day DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in reversed(rows)]
