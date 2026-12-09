"""The medicine guide guides and never prescribes."""

from __future__ import annotations

import json
import re

import pytest

from app.data.medicines import NEEDS


@pytest.mark.parametrize(
    "query,need",
    [
        ("عندي برد ورشح", "cold"),
        ("back pain after the gym", "back_pain"),
        ("محتاج مرهم لشد العضل", "muscle_pain"),
        ("تنميل في إيديا", "nerve_pain"),
        ("فيتامين ب", "vitamin_b"),
        ("فيتامين سي", "vitamin_c"),
    ],
)
def test_each_named_need_is_found(client, query, need):
    body = client.post("/v1/medicines/guide", json={"query": query, "lang": "ar"}).json()
    assert body["status"] == "ok"
    assert need in [item["id"] for item in body["needs"]]


def test_options_carry_a_generic_name_uses_and_cautions(client):
    body = client.post("/v1/medicines/guide", json={"query": "cold", "lang": "en"}).json()
    options = body["needs"][0]["options"]
    assert options
    for option in options:
        assert option["generic_en"] and option["generic_ar"]
        assert option["uses_en"] and option["uses_ar"]
        assert option["cautions_en"] and option["cautions_ar"]
        assert option["otc"] is True


def test_prescription_questions_are_referred_not_answered(client):
    for query in ("عايز مضاد حيوي", "antibiotic for a sore throat", "حبوب منع الحمل", "ترامادول"):
        body = client.post("/v1/medicines/guide", json={"query": query, "lang": "ar"}).json()
        assert body["status"] == "referral", query
        assert body["needs"] == []
        assert body["referral_ar"]


def test_unknown_need_points_at_the_pharmacist(client):
    body = client.post("/v1/medicines/guide", json={"query": "حاجة غريبة خالص", "lang": "ar"}).json()
    assert body["status"] == "no_match"
    assert body["suggestions"]
    assert "الصيدلي" in body["message_ar"]


def test_the_guide_always_carries_its_safety_lines(client):
    body = client.post("/v1/medicines/guide", json={"query": "صداع", "lang": "ar"}).json()
    assert body["not_prescriptive"] is True
    assert body["no_doses"] is True
    assert "الصيدلي" in body["pharmacist_note_ar"]
    assert "مش بيوصفلك" in body["safety_ar"]
    assert "pharmacist" in body["pharmacist_note_en"]


def test_no_dose_anywhere_in_the_catalog(client):
    """A dose in the data would turn a guide into a prescription."""
    pattern = re.compile(r"\d+\s*(mg|mcg|ml|g\b|مجم|ملجم|مل|جرام|قرص|كبسولة)", re.I)
    for need in NEEDS:
        for option in need.options:
            blob = json.dumps(option.__dict__, ensure_ascii=False)
            assert not pattern.search(blob), (need.id, option.generic_en)


def test_needs_endpoint_lists_the_catalog(client):
    body = client.get("/v1/medicines/needs").json()
    assert len(body["needs"]) == len(NEEDS)
    assert {"id", "title_ar", "title_en"} <= set(body["needs"][0])
