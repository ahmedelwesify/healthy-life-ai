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
        # Every row is sold without a prescription; a self-care row is not a medicine at all.
        assert option["otc"] is not option["self_care"]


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


# --- The wider catalogue -----------------------------------------------------


def test_the_catalogue_is_wide_and_every_need_is_complete():
    assert len(NEEDS) >= 40
    assert sum(len(need.options) for need in NEEDS) >= 180
    ids = [need.id for need in NEEDS]
    assert len(ids) == len(set(ids))
    for need in NEEDS:
        assert len(need.options) >= 3, need.id
        assert need.doctor_if_en and need.doctor_if_ar, need.id
        assert len(need.doctor_if_en) == len(need.doctor_if_ar), need.id
        assert need.category, need.id
        for option in need.options:
            assert option.cautions_en and option.cautions_ar, (need.id, option.generic_en)
            assert option.uses_en and option.uses_ar, (need.id, option.generic_en)


def test_a_cold_now_has_a_full_list(client):
    body = client.post("/v1/medicines/guide", json={"query": "عندي برد", "lang": "ar"}).json()
    cold = next(item for item in body["needs"] if item["id"] == "cold")
    assert len(cold["options"]) >= 7


@pytest.mark.parametrize("lang_key", ["title_en", "title_ar"])
def test_every_need_is_found_by_its_own_title(client, lang_key):
    for need in NEEDS:
        title = getattr(need, lang_key)
        body = client.post("/v1/medicines/guide", json={"query": title, "lang": "ar"}).json()
        assert body["status"] == "ok", (need.id, title, body["status"])
        assert need.id in [item["id"] for item in body["needs"]], (need.id, title)


@pytest.mark.parametrize(
    "query,need",
    [
        ("صداع", "headache"),
        ("وجع ضرس", "toothache"),
        ("انتفاخ وغازات", "bloating_gas"),
        ("بواسير", "hemorrhoids"),
        ("كحة ببلغم", "chesty_cough"),
        ("حب الشباب", "acne"),
        ("قشرة", "dandruff"),
        ("حروق الشمس", "sunburn"),
        ("my eyes are dry from screens", "dry_eyes"),
        ("mosquito bite itching", "insect_bites"),
        ("twisted ankle", "sprain_bruise"),
        ("cold sore on my lip", "cold_sore"),
        ("دوار السفر", "motion_sickness"),
        ("diaper rash", "diaper_rash"),
    ],
)
def test_everyday_queries_land_on_the_right_need(client, query, need):
    body = client.post("/v1/medicines/guide", json={"query": query, "lang": "ar"}).json()
    assert body["status"] == "ok", query
    assert need in [item["id"] for item in body["needs"]], (query, body.get("matched"))


def test_a_short_arabic_word_does_not_match_inside_a_longer_one(client):
    body = client.post("/v1/medicines/guide", json={"query": "حرارة عالية", "lang": "ar"}).json()
    assert "dehydration" not in body.get("matched", [])
    assert "fever_pain" in body["matched"]


def test_a_misspelt_query_still_lands_on_the_closest_need(client):
    body = client.post("/v1/medicines/guide", json={"query": "headach", "lang": "en"}).json()
    assert body["status"] == "ok"
    assert body["match"] == "closest"
    assert "headache" in body["matched"]
    assert body["match_note_ar"] and body["match_note_en"]


def test_a_query_with_no_match_gets_a_browsable_list_of_every_need(client):
    body = client.post("/v1/medicines/guide", json={"query": "qwxzv", "lang": "en"}).json()
    assert body["status"] == "no_match"
    listed = {item["id"] for group in body["groups"] for item in group["needs"]}
    assert listed == {need.id for need in NEEDS}
    assert body["suggestions"]


@pytest.mark.parametrize(
    "query",
    [
        "ألم في الصدر",
        "chest pain",
        "مش قادر اتنفس",
        "دوا الضغط",
        "blood pressure tablets",
        "دوا السكر",
        "بخاخ الربو",
        "تسمم",
        "عايز اقتل نفسي",
    ],
)
def test_emergencies_and_chronic_prescriptions_are_referred_not_matched(client, query):
    body = client.post("/v1/medicines/guide", json={"query": query, "lang": "ar"}).json()
    assert body["status"] == "referral", query
    assert body["needs"] == []


def test_no_prescription_only_medicine_is_listed():
    banned = (
        "amoxicillin", "augmentin", "azithromycin", "ciprofloxacin", "cephalexin", "prednisone", "prednisolone",
        "dexamethasone", "hydrocortisone", "tramadol", "codeine", "morphine", "metformin", "insulin", "alprazolam",
        "diazepam", "isotretinoin", "tretinoin", "fluconazole", "mupirocin", "fusidic", "betamethasone",
        "clobetasol", "sildenafil", "atorvastatin", "amlodipine", "salbutamol", "levothyroxine", "warfarin",
    )
    for need in NEEDS:
        for option in need.options:
            blob = json.dumps(option.__dict__, ensure_ascii=False).lower()
            for name in banned:
                assert name not in blob, (need.id, option.generic_en, name)


def test_needs_endpoint_carries_categories(client):
    body = client.get("/v1/medicines/needs").json()
    assert body["categories"]
    assert all(item["category"] for item in body["needs"])
