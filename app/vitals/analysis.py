"""Reads a run of blood pressure, blood sugar and weight readings.

The read is arithmetic, not a language model: a least-squares slope over the
readings the app sends, the usual category bands for each measurement, and a
plain sentence saying which way the numbers are going. Nothing here diagnoses,
and nothing here changes a medicine.

Direction thresholds are stated once, here, so they can be argued with:

* blood pressure: 1.5 mmHg of systolic per week or more counts as movement,
* blood sugar: 2 mg/dL per week or more,
* weight: 0.15 kg per week or more; anything smaller is "stable".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

DISCLAIMER_AR = (
    "القراية دي محسوبة من الأرقام اللي سجلتها، ومش تشخيص ولا بديل عن قياس الطبيب. "
    "متغيّرش أي دوا أو جرعة من نفسك؛ أي تغيير يتكلم فيه الطبيب."
)
DISCLAIMER_EN = (
    "This read is arithmetic on the readings you logged. It is not a diagnosis and not a substitute for a "
    "doctor's measurement. Never change a medicine or a dose on your own; a doctor decides that."
)

BP_MOVE = 1.5
SUGAR_MOVE = 2.0
WEIGHT_MOVE = 0.15

KINDS = ("blood_pressure", "blood_sugar", "weight")


@dataclass
class Reading:
    kind: str
    day: date
    systolic: float | None = None
    diastolic: float | None = None
    value: float | None = None
    context: str | None = None


def _parse_day(raw: str | None) -> date | None:
    if not raw:
        return None
    text = str(raw).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        pass
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _slope_per_week(points: list[tuple[date, float]]) -> float | None:
    """Least-squares slope in units per week; None with fewer than two days."""
    if len(points) < 2:
        return None
    base = min(day for day, _ in points)
    xs = [(day - base).days / 7.0 for day, _ in points]
    ys = [value for _, value in points]
    count = len(xs)
    mean_x = sum(xs) / count
    mean_y = sum(ys) / count
    denominator = sum((x - mean_x) ** 2 for x in xs)
    if denominator == 0:
        return None
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    return numerator / denominator


def _direction(slope: float | None, move: float, lower_is_better: bool) -> str:
    if slope is None:
        return "no_trend"
    if abs(slope) < move:
        return "stable"
    going_down = slope < 0
    if lower_is_better:
        return "improving" if going_down else "worsening"
    return "worsening" if going_down else "improving"


def _bp_category(systolic: float, diastolic: float) -> tuple[str, str, str, str]:
    """(key, label_ar, label_en, severity) for one blood-pressure reading."""
    if systolic >= 180 or diastolic >= 120:
        return "crisis", "مرتفع جدًا", "very high", "high"
    if systolic >= 140 or diastolic >= 90:
        return "stage2", "مرتفع (المرحلة الثانية)", "high (stage 2)", "high"
    if systolic >= 130 or diastolic >= 80:
        return "stage1", "مرتفع (المرحلة الأولى)", "high (stage 1)", "high"
    if systolic >= 120:
        return "elevated", "مرتفع قليلًا", "slightly raised", "high"
    if systolic < 90 or diastolic < 60:
        return "low", "منخفض", "low", "low"
    return "normal", "في المدى الطبيعي", "in the usual range", "normal"


def _sugar_category(value: float, context: str | None) -> tuple[str, str, str, str]:
    if value < 54:
        return "very_low", "منخفض جدًا", "very low", "low"
    if value < 70:
        return "low", "منخفض", "low", "low"
    if context == "fasting":
        if value <= 99:
            return "normal", "في المدى الطبيعي", "in the usual range", "normal"
        if value <= 125:
            return "prediabetes", "في نطاق ما قبل السكري", "in the pre-diabetes range", "high"
        return "diabetes_range", "مرتفع (نطاق السكري)", "high (in the diabetes range)", "high"
    if value < 140:
        return "normal", "في المدى الطبيعي", "in the usual range", "normal"
    if value < 200:
        return "high", "مرتفع", "high", "high"
    return "very_high", "مرتفع جدًا", "very high", "high"


def _fmt(number: float) -> str:
    """One decimal only when it carries something."""
    return f"{number:.1f}".rstrip("0").rstrip(".") if abs(number) < 100 else f"{number:.0f}"


def _bp_block(readings: list[Reading], lang: str) -> dict:
    ordered = sorted(readings, key=lambda item: item.day)
    latest = ordered[-1]
    systolic = latest.systolic or 0.0
    diastolic = latest.diastolic or 0.0
    key, label_ar, label_en, severity = _bp_category(systolic, diastolic)
    slope = _slope_per_week([(item.day, item.systolic or 0.0) for item in ordered])
    direction = _direction(slope, BP_MOVE, lower_is_better=True)
    average_sys = sum((item.systolic or 0.0) for item in ordered) / len(ordered)
    average_dia = sum((item.diastolic or 0.0) for item in ordered) / len(ordered)

    if direction == "improving":
        trend_ar = "الضغط بينزل مع الوقت"
        trend_en = "your blood pressure is coming down"
    elif direction == "worsening":
        trend_ar = "الضغط بيزيد مع الوقت"
        trend_en = "your blood pressure is going up"
    elif direction == "stable":
        trend_ar = "الضغط ثابت تقريبًا"
        trend_en = "your blood pressure is steady"
    else:
        trend_ar = "محتاجين قرايتين على الأقل عشان نقول الاتجاه"
        trend_en = "two readings or more are needed to call a direction"

    summary_ar = f"آخر قراية {_fmt(systolic)}/{_fmt(diastolic)}، وده {label_ar}، و{trend_ar}."
    summary_en = f"Latest reading {_fmt(systolic)}/{_fmt(diastolic)}, {label_en}, and {trend_en}."
    return {
        "kind": "blood_pressure",
        "title_ar": "ضغط الدم",
        "title_en": "Blood pressure",
        "unit": "mmHg",
        "count": len(ordered),
        "latest": {"systolic": systolic, "diastolic": diastolic, "date": latest.day.isoformat()},
        "average": {"systolic": round(average_sys, 1), "diastolic": round(average_dia, 1)},
        "slope_per_week": None if slope is None else round(slope, 2),
        "direction": direction,
        "category": {"key": key, "label_ar": label_ar, "label_en": label_en, "severity": severity},
        "summary_ar": summary_ar,
        "summary_en": summary_en,
        "points": [
            {
                "date": item.day.isoformat(),
                "systolic": item.systolic,
                "diastolic": item.diastolic,
            }
            for item in ordered
        ],
        "urgent": key == "crisis",
    }


def _sugar_block(readings: list[Reading], lang: str) -> dict:
    ordered = sorted(readings, key=lambda item: item.day)
    latest = ordered[-1]
    value = latest.value or 0.0
    key, label_ar, label_en, severity = _sugar_category(value, latest.context)
    slope = _slope_per_week([(item.day, item.value or 0.0) for item in ordered])
    direction = _direction(slope, SUGAR_MOVE, lower_is_better=True)
    context_ar = {"fasting": "صايم", "after_meal": "بعد الأكل", "random": "عشوائي"}.get(latest.context or "", "")
    context_en = {"fasting": "fasting", "after_meal": "after a meal", "random": "random"}.get(latest.context or "", "")

    if direction == "improving":
        trend_ar = "والسكر بينزل مع الوقت"
        trend_en = "and your sugar is coming down"
    elif direction == "worsening":
        trend_ar = "والسكر بيزيد مع الوقت"
        trend_en = "and your sugar is going up"
    elif direction == "stable":
        trend_ar = "والسكر ثابت تقريبًا"
        trend_en = "and your sugar is steady"
    else:
        trend_ar = ""
        trend_en = ""

    summary_ar = f"آخر قراية {_fmt(value)} مجم/دل"
    summary_ar += f" ({context_ar})" if context_ar else ""
    summary_ar += f"، وده {label_ar}"
    summary_ar += f"، و{trend_ar}." if trend_ar else "."
    summary_en = f"Latest reading {_fmt(value)} mg/dL"
    summary_en += f" ({context_en})" if context_en else ""
    summary_en += f", {label_en}"
    summary_en += f", and {trend_en}." if trend_en else "."

    return {
        "kind": "blood_sugar",
        "title_ar": "سكر الدم",
        "title_en": "Blood sugar",
        "unit": "mg/dL",
        "count": len(ordered),
        "latest": {"value": value, "context": latest.context, "date": latest.day.isoformat()},
        "average": {"value": round(sum((item.value or 0.0) for item in ordered) / len(ordered), 1)},
        "slope_per_week": None if slope is None else round(slope, 2),
        "direction": direction,
        "category": {"key": key, "label_ar": label_ar, "label_en": label_en, "severity": severity},
        "summary_ar": summary_ar,
        "summary_en": summary_en,
        "points": [
            {"date": item.day.isoformat(), "value": item.value, "context": item.context} for item in ordered
        ],
        "urgent": key == "very_low",
    }


def _weight_block(readings: list[Reading], height_cm: float | None, goal: str | None) -> dict:
    ordered = sorted(readings, key=lambda item: item.day)
    latest = ordered[-1]
    value = latest.value or 0.0
    first = ordered[0]
    change = value - (first.value or value)
    slope = _slope_per_week([(item.day, item.value or 0.0) for item in ordered])

    if slope is None or abs(slope) < WEIGHT_MOVE:
        direction = "stable"
        trend_ar, trend_en = "الوزن ثابت تقريبًا", "your weight is steady"
    elif slope < 0:
        direction = "improving" if goal == "lose" else "down"
        trend_ar, trend_en = "الوزن بينزل", "your weight is going down"
    else:
        direction = "improving" if goal == "gain" else "up"
        trend_ar, trend_en = "الوزن بيزيد", "your weight is going up"

    bmi = None
    if height_cm and height_cm > 0:
        bmi = round(value / ((height_cm / 100) ** 2), 1)

    summary_ar = f"آخر وزن {_fmt(value)} كجم، و{trend_ar}"
    summary_ar += f" ({_fmt(abs(change))} كجم فرق عن أول قراية)." if abs(change) >= 0.1 else "."
    summary_en = f"Latest weight {_fmt(value)} kg, and {trend_en}"
    summary_en += f" ({_fmt(abs(change))} kg from the first reading)." if abs(change) >= 0.1 else "."

    return {
        "kind": "weight",
        "title_ar": "الوزن",
        "title_en": "Weight",
        "unit": "kg",
        "count": len(ordered),
        "latest": {"value": value, "date": latest.day.isoformat()},
        "first": {"value": first.value, "date": first.day.isoformat()},
        "change": round(change, 1),
        "slope_per_week": None if slope is None else round(slope, 2),
        "direction": direction,
        "bmi": bmi,
        "category": {"key": "none", "label_ar": "", "label_en": "", "severity": "normal"},
        "summary_ar": summary_ar,
        "summary_en": summary_en,
        "points": [{"date": item.day.isoformat(), "value": item.value} for item in ordered],
        "urgent": False,
    }


def analyze(
    raw_readings: list[dict],
    *,
    lang: str = "ar",
    height_cm: float | None = None,
    goal: str | None = None,
) -> dict:
    """The response body for POST /v1/vitals/analyze."""
    readings: list[Reading] = []
    skipped = 0
    for raw in raw_readings or []:
        kind = str(raw.get("kind") or "").strip()
        day = _parse_day(raw.get("date"))
        if kind not in KINDS or day is None:
            skipped += 1
            continue
        if kind == "blood_pressure":
            systolic = raw.get("systolic")
            diastolic = raw.get("diastolic")
            if systolic is None or diastolic is None:
                skipped += 1
                continue
            readings.append(Reading(kind=kind, day=day, systolic=float(systolic), diastolic=float(diastolic)))
        else:
            value = raw.get("value")
            if value is None:
                skipped += 1
                continue
            context = str(raw.get("context") or "").strip() or None
            readings.append(Reading(kind=kind, day=day, value=float(value), context=context))

    if not readings:
        return {
            "status": "empty",
            "metrics": [],
            "headline_ar": "لسه مفيش قرايات مسجلة كفاية. سجل قرايتين على الأقل عشان نقول الاتجاه.",
            "headline_en": "No readings to read yet. Log at least two so a direction can be seen.",
            "attention_ar": [],
            "attention_en": [],
            "needs_doctor_now": False,
            "not_medical_advice": True,
            "disclaimer_ar": DISCLAIMER_AR,
            "disclaimer_en": DISCLAIMER_EN,
            "skipped": skipped,
        }

    metrics: list[dict] = []
    bp = [item for item in readings if item.kind == "blood_pressure"]
    sugar = [item for item in readings if item.kind == "blood_sugar"]
    weight = [item for item in readings if item.kind == "weight"]
    if bp:
        metrics.append(_bp_block(bp, lang))
    if sugar:
        metrics.append(_sugar_block(sugar, lang))
    if weight:
        metrics.append(_weight_block(weight, height_cm, goal))

    attention_ar: list[str] = []
    attention_en: list[str] = []
    for metric in metrics:
        if metric["kind"] == "blood_pressure" and metric["category"]["severity"] == "high":
            attention_ar.append("الضغط محتاج يتراجع مع الطبيب، خصوصًا لو القراية عالية أكتر من مرة.")
            attention_en.append("Your blood pressure is worth checking with a doctor, especially if it reads high more than once.")
        if metric["kind"] == "blood_sugar" and metric["category"]["severity"] == "high":
            attention_ar.append("السكر محتاج متابعة مع الطبيب، ومعاه تحليل تراكمي لو ما عملتوش.")
            attention_en.append("Your blood sugar is worth following with a doctor, with an HbA1c test if you have not had one.")
        if metric["kind"] == "blood_sugar" and metric["category"]["severity"] == "low":
            attention_ar.append("قراية السكر واطية؛ لو معاها رعشة أو عرق أو دوخة، كل حاجة سكرية واتكلم مع طبيب.")
            attention_en.append("That sugar reading is low; with shakiness, sweating or dizziness, eat something sweet and speak to a doctor.")
        if metric["kind"] == "weight" and metric.get("bmi") and metric["bmi"] >= 30:
            attention_ar.append("مؤشر كتلة الجسم فوق ٣٠؛ الطبيب يقدر يساعدك في خطة مناسبة.")
            attention_en.append("BMI is above 30; a doctor can help you set a plan that fits.")

    needs_doctor_now = any(metric.get("urgent") for metric in metrics)

    headline_ar = " ".join(metric["summary_ar"] for metric in metrics)
    headline_en = " ".join(metric["summary_en"] for metric in metrics)
    if needs_doctor_now:
        headline_ar = "في قراية محتاجة طبيب قريب. " + headline_ar
        headline_en = "One reading needs a doctor soon. " + headline_en

    return {
        "status": "ok",
        "metrics": metrics,
        "headline_ar": headline_ar,
        "headline_en": headline_en,
        "attention_ar": attention_ar,
        "attention_en": attention_en,
        "needs_doctor_now": needs_doctor_now,
        "not_medical_advice": True,
        "disclaimer_ar": DISCLAIMER_AR,
        "disclaimer_en": DISCLAIMER_EN,
        "skipped": skipped,
    }
