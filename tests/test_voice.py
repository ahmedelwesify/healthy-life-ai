import pytest

from app.data.catalog import get_dish
from app.voice.parse import parse


@pytest.mark.parametrize(
    "text,dish,grams",
    [
        ("أكلت طبق كشري", "koshari", 500),
        ("اكلت نص طبق كشري", "koshari", 250),
        ("كلت ساندوتش فول", "ful_medames", 210),
        ("اكلت طبقين كشري", "koshari", 900),
    ],
)
def test_meal_parsing(text, dish, grams):
    result = parse(text)
    assert result.action == "meal"
    assert result.dish_id == dish
    assert result.grams == grams


@pytest.mark.parametrize(
    "text,ml",
    [
        ("شربت نص لتر", 500),
        ("شربت كوبايتين", 500),
        ("شربت ٥٠٠ مل", 500),
        ("شربت لتر مية", 1000),
        ("I drank 500 ml", 500),
    ],
)
def test_water_parsing(text, ml):
    result = parse(text)
    assert result.action == "water"
    assert result.ml == ml


def test_both_in_one_sentence_keeps_the_meal_and_says_so():
    result = parse("أكلت حواوشي وشربت لتر مية")
    assert result.action == "meal"
    assert result.needs_clarification is True


def test_vague_water_gets_one_glass_flagged():
    result = parse("شربت مية")
    assert result.action == "water"
    assert result.ml == 250
    assert result.quantity_source == "default"


def test_unknown_speech_asks_instead_of_guessing():
    result = parse("عملت حاجة كده")
    assert result.action == "unknown"
    assert result.needs_clarification is True
    assert "قولي" in result.message_ar


def test_voice_endpoint_without_asr_is_explicit(client, monkeypatch):
    monkeypatch.setenv("HLAI_ASR_BACKEND", "none")
    response = client.post("/v1/log/voice", files={"audio": ("a.wav", b"RIFF0000", "audio/wav")})
    assert response.status_code == 503
    assert "HLAI_ASR_BACKEND" in response.json()["detail"]


def test_parse_endpoint_and_status(client):
    assert client.post("/v1/voice/parse", json={"text": "أكلت نص طبق كشري"}).json()["dish_id"] == "koshari"
    assert "available" in client.get("/v1/voice/status").json()


def test_parse_returns_nutrition_for_the_portion(client):
    parsed = client.post("/v1/voice/parse", json={"text": "أكلت نص طبق كشري"}).json()
    dish = get_dish(parsed["dish_id"])

    assert parsed["nutrition"] is not None
    assert parsed["nutrition"]["grams"] == float(parsed["grams"])
    assert parsed["nutrition"]["kcal"] == dish.nutrition(parsed["grams"])["kcal"]
    assert parsed["nutrition"]["kcal"] > 0
    assert set(parsed["nutrition"]) == {
        "grams", "kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "sugar_g", "sodium_mg",
    }


def test_parse_leaves_nutrition_empty_for_water_and_unknown(client):
    water = client.post("/v1/voice/parse", json={"text": "شربت نص لتر مية"}).json()
    unknown = client.post("/v1/voice/parse", json={"text": "كلام مش مفهوم"}).json()

    assert water["action"] == "water" and water["nutrition"] is None
    assert unknown["action"] == "unknown" and unknown["nutrition"] is None
