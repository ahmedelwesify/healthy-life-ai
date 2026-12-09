"""SQLite food, water and weight log.

One file, standard library only, so the team can inspect it with any SQLite tool.
The service is stateless apart from this file, which keeps deployment simple and
makes the demo reproducible.

Every row belongs to a caller: the user id that arrived in the ``X-User-Id``
header. A caller that sends none lands in one shared anonymous bucket, kept
separate from every named user, so a request without an id can never read or
change a real user's log.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL DEFAULT '',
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
CREATE INDEX IF NOT EXISTS idx_meals_user_day ON meals(user_id, day);

CREATE TABLE IF NOT EXISTS water (
    user_id TEXT NOT NULL DEFAULT '',
    day TEXT NOT NULL,
    ml REAL NOT NULL,
    PRIMARY KEY (user_id, day)
);

CREATE TABLE IF NOT EXISTS weights (
    user_id TEXT NOT NULL DEFAULT '',
    day TEXT NOT NULL,
    kg REAL NOT NULL,
    ts TEXT NOT NULL,
    PRIMARY KEY (user_id, day)
);
"""


def _columns(conn: sqlite3.Connection, table: str) -> list[sqlite3.Row]:
    return list(conn.execute(f"PRAGMA table_info({table})"))


def _primary_key(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row["name"] for row in _columns(conn, table) if row["pk"]]


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            self._migrate(conn)
            conn.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _migrate(self, conn: sqlite3.Connection) -> None:
        """Adds the user column to a database written before it existed.

        An old file keeps its rows: they land in the anonymous bucket, which is
        where a caller that sends no user id reads. Runs once and is a no-op
        afterwards.
        """

        existing = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "meals" in existing and "user_id" not in {row["name"] for row in _columns(conn, "meals")}:
            conn.execute("ALTER TABLE meals ADD COLUMN user_id TEXT NOT NULL DEFAULT ''")

        # water and weights key on (user_id, day), and SQLite cannot change a
        # primary key in place, so those two are rebuilt and their rows copied.
        for table, extra in (("water", "ml REAL NOT NULL"), ("weights", "kg REAL NOT NULL, ts TEXT NOT NULL")):
            if table not in existing:
                continue
            if _primary_key(conn, table) == ["user_id", "day"]:
                continue
            values = "ml" if table == "water" else "kg, ts"
            conn.executescript(
                f"""
                ALTER TABLE {table} RENAME TO {table}_before_user_column;
                CREATE TABLE {table} (
                    user_id TEXT NOT NULL DEFAULT '',
                    day TEXT NOT NULL,
                    {extra},
                    PRIMARY KEY (user_id, day)
                );
                INSERT INTO {table} (user_id, day, {values})
                    SELECT '', day, {values} FROM {table}_before_user_column;
                DROP TABLE {table}_before_user_column;
                """
            )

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
        user_id: str = "",
    ) -> dict:
        day = day or date.today().isoformat()
        ts = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            cursor = conn.execute(
                """INSERT INTO meals (user_id, day, ts, dish_id, name_en, grams, kcal, protein_g, carbs_g, fat_g,
                       fiber_g, sugar_g, sodium_mg, source, confidence)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    user_id,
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

    def day_meals(self, day: str, user_id: str = "") -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM meals WHERE user_id = ? AND day = ? ORDER BY ts", (user_id, day)
            ).fetchall()
        return [dict(row) for row in rows]

    def day_summary(self, day: str | None = None, user_id: str = "") -> dict:
        day = day or date.today().isoformat()
        meals = self.day_meals(day, user_id=user_id)
        keys = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "sugar_g", "sodium_mg")
        totals = {key: round(sum(meal[key] for meal in meals), 1) for key in keys}
        totals["day"] = day
        totals["meals"] = len(meals)
        totals["water_ml"] = self.get_water(day, user_id=user_id)
        return totals

    def daily_totals(self, days: int = 7, end: str | None = None, user_id: str = "") -> list[dict]:
        end_day = date.fromisoformat(end) if end else date.today()
        start_day = end_day - timedelta(days=days - 1)
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT day, SUM(kcal) AS kcal, SUM(protein_g) AS protein_g, SUM(carbs_g) AS carbs_g,
                          SUM(fat_g) AS fat_g, SUM(fiber_g) AS fiber_g, SUM(sugar_g) AS sugar_g,
                          SUM(sodium_mg) AS sodium_mg, COUNT(*) AS meals
                   FROM meals WHERE user_id = ? AND day BETWEEN ? AND ?
                   GROUP BY day ORDER BY day""",
                (user_id, start_day.isoformat(), end_day.isoformat()),
            ).fetchall()
        return [dict(row) for row in rows]

    def top_dishes(self, days: int = 30, user_id: str = "") -> list[dict]:
        since = (date.today() - timedelta(days=days)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT dish_id, name_en, COUNT(*) AS times, SUM(grams) AS grams, SUM(kcal) AS kcal
                   FROM meals WHERE user_id = ? AND day >= ?
                   GROUP BY dish_id ORDER BY times DESC LIMIT 10""",
                (user_id, since),
            ).fetchall()
        return [dict(row) for row in rows]

    # -- water -----------------------------------------------------------
    def add_water(self, ml: float, day: str | None = None, user_id: str = "") -> float:
        day = day or date.today().isoformat()
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO water (user_id, day, ml) VALUES (?,?,?)
                   ON CONFLICT(user_id, day) DO UPDATE SET ml = ml + excluded.ml""",
                (user_id, day, ml),
            )
            total = conn.execute(
                "SELECT ml FROM water WHERE user_id = ? AND day = ?", (user_id, day)
            ).fetchone()["ml"]
        return float(total)

    def get_water(self, day: str | None = None, user_id: str = "") -> float:
        day = day or date.today().isoformat()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT ml FROM water WHERE user_id = ? AND day = ?", (user_id, day)
            ).fetchone()
        return float(row["ml"]) if row else 0.0

    def water_average(self, days: int = 7, user_id: str = "") -> float | None:
        since = (date.today() - timedelta(days=days)).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT AVG(ml) AS avg_ml FROM water WHERE user_id = ? AND day >= ?", (user_id, since)
            ).fetchone()
        return None if row["avg_ml"] is None else float(row["avg_ml"])

    # -- weight ----------------------------------------------------------
    def add_weight(self, kg: float, day: str | None = None, user_id: str = "") -> dict:
        day = day or date.today().isoformat()
        ts = datetime.now().isoformat(timespec="seconds")
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO weights (user_id, day, kg, ts) VALUES (?,?,?,?)
                   ON CONFLICT(user_id, day) DO UPDATE SET kg = excluded.kg, ts = excluded.ts""",
                (user_id, day, kg, ts),
            )
        return {"day": day, "kg": kg}

    def weights(self, limit: int = 120, user_id: str = "") -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT day, kg FROM weights WHERE user_id = ? ORDER BY day DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]
