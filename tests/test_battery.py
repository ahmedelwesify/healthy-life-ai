"""The fixed battery, run in-process: the coach must answer what was asked."""

from __future__ import annotations

from app.chat.engine import answer
from scripts.coach_battery import CASES, app_message, check


def test_the_coach_answers_the_question_it_was_asked(offline):
    failures = []
    for case in CASES:
        result = answer(
            app_message(case["q"]),
            settings=offline,
            profile=case.get("profile"),
            lang=case.get("lang"),
        )
        ok, why = check(result, case)
        if not ok:
            failures.append((case["q"], why, result.get("intent"), (result.get("reply") or "")[:120]))
    assert not failures, failures
