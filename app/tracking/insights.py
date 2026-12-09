"""Turn the log into something a person can act on.

Every flag is a rule with a threshold, so the advice is reproducible and can be
explained. Messages come in Arabic and English because the app is bilingual.
"""

from __future__ import annotations

from statistics import mean

from app.planning.energy import Targets
from app.tracking.store import Store

KCAL_TOLERANCE = 0.12
PROTEIN_SHORTFALL = 0.8
FIBER_TARGET_SHARE = 0.8
SODIUM_LIMIT_MG = 2000.0
SUGAR_LIMIT_G = 50.0


def summarize(store: Store, targets: Targets | None, days: int = 7, user_id: str = "") -> dict:
    rows = store.daily_totals(days=days, user_id=user_id)
    top = store.top_dishes(days=max(days, 14), user_id=user_id)
    flags: list[dict] = []

    if not rows:
        return {
            "days_logged": 0,
            "message_en": "No meals logged yet. Log one meal and the insights start working.",
            "message_ar": "لسه مسجلتش أي وجبة. سجل وجبة واحدة والتحليل يبدأ يشتغل.",
            "flags": [],
            "top_dishes": [],
        }

    kcal_values = [row["kcal"] for row in rows]
    protein_values = [row["protein_g"] for row in rows]
    fiber_values = [row["fiber_g"] for row in rows]
    sodium_values = [row["sodium_mg"] for row in rows]
    sugar_values = [row["sugar_g"] for row in rows]

    averages = {
        "kcal": round(mean(kcal_values)),
        "protein_g": round(mean(protein_values)),
        "fiber_g": round(mean(fiber_values), 1),
        "sodium_mg": round(mean(sodium_values)),
        "sugar_g": round(mean(sugar_values), 1),
    }

    if targets:
        if averages["kcal"] > targets.target_kcal * (1 + KCAL_TOLERANCE):
            flags.append(
                {
                    "code": "kcal_high",
                    "en": f"Average {averages['kcal']} kcal is above your {round(targets.target_kcal)} kcal target.",
                    "ar": f"متوسط {averages['kcal']} سعرة أعلى من هدفك {round(targets.target_kcal)} سعرة.",
                }
            )
        elif averages["kcal"] < targets.target_kcal * (1 - KCAL_TOLERANCE):
            flags.append(
                {
                    "code": "kcal_low",
                    "en": f"Average {averages['kcal']} kcal is below target; very low intake makes protein and micronutrients hard to hit.",
                    "ar": f"متوسط {averages['kcal']} سعرة أقل من الهدف، والمدخول القليل جداً بيصعّب تغطية البروتين والفيتامينات.",
                }
            )
        if averages["protein_g"] < targets.protein_g * PROTEIN_SHORTFALL:
            flags.append(
                {
                    "code": "protein_low",
                    "en": f"Protein averages {averages['protein_g']} g against a {round(targets.protein_g)} g target. Add ful, eggs, yogurt or chicken.",
                    "ar": f"البروتين {averages['protein_g']} جرام مقابل هدف {round(targets.protein_g)} جرام. زود فول أو بيض أو زبادي أو فراخ.",
                }
            )
        if averages["fiber_g"] < targets.fiber_g * FIBER_TARGET_SHARE:
            flags.append(
                {
                    "code": "fiber_low",
                    "en": f"Fiber averages {averages['fiber_g']} g against a {round(targets.fiber_g)} g target. Lentils, baladi bread and vegetables close the gap.",
                    "ar": f"الألياف {averages['fiber_g']} جرام مقابل هدف {round(targets.fiber_g)} جرام. العدس والعيش البلدي والخضار بيسدوا الفرق.",
                }
            )

    if averages["sodium_mg"] > SODIUM_LIMIT_MG:
        flags.append(
            {
                "code": "sodium_high",
                "en": f"Sodium averages {averages['sodium_mg']} mg, above the 2000 mg guideline. White cheese, pickles and salty snacks are the usual cause.",
                "ar": f"الصوديوم {averages['sodium_mg']} ملجم، أعلى من الحد الموصى به 2000 ملجم. الجبنة والمخلل والمكسرات المملحة غالباً السبب.",
            }
        )
    if averages["sugar_g"] > SUGAR_LIMIT_G:
        flags.append(
            {
                "code": "sugar_high",
                "en": f"Sugar averages {averages['sugar_g']} g a day, above the 50 g guideline.",
                "ar": f"السكر {averages['sugar_g']} جرام في اليوم، أعلى من الحد الموصى به 50 جرام.",
            }
        )

    consistency = len(rows) / days
    if consistency < 0.5:
        flags.append(
            {
                "code": "logging_sparse",
                "en": f"Only {len(rows)} of the last {days} days have meals logged, so these averages are thin.",
                "ar": f"سجلت أكل في {len(rows)} يوم من آخر {days}، فالمتوسطات مش دقيقة.",
            }
        )

    return {
        "days_logged": len(rows),
        "window_days": days,
        "averages": averages,
        "daily": rows,
        "consistency_pct": round(consistency * 100),
        "flags": flags,
        "top_dishes": top[:5],
        "message_en": "Here is what your log says." if flags else "Your log looks balanced against the targets.",
        "message_ar": "ده اللي بيقوله سجلك." if flags else "سجلك متوازن بالنسبة للأهداف.",
    }
