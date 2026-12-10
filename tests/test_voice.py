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


def test_suffix_comes_from_the_bytes_when_the_declared_type_is_wrong():
    from app.routers.voice import suffix_for

    assert suffix_for(b"RIFF....WAVEfmt ", "application/octet-stream") == ".wav"
    assert suffix_for(b"\x1aE\xdf\xa3....", None) == ".webm"
    assert suffix_for(b"OggS....", "audio/wav") == ".ogg"
    assert suffix_for(b"\x00\x00\x00\x18ftypM4A ", "") == ".m4a"
    assert suffix_for(b"ID3\x04....", None) == ".mp3"


def test_suffix_falls_back_to_the_declared_type_then_wav():
    from app.routers.voice import suffix_for

    assert suffix_for(b"\x00\x01\x02\x03", "audio/ogg; codecs=opus") == ".ogg"
    assert suffix_for(b"\x00\x01\x02\x03", None) == ".wav"


def test_every_food_in_one_sentence_is_parsed():
    result = parse("اكلت طعمية وعيش وفول")
    ids = [item.dish_id for item in result.items]
    assert ids == ["taameya", "baladi_bread", "ful_medames"]
    assert result.dish_id == "taameya"  # the first stays at the top level
    assert result.totals["kcal"] == sum(item.nutrition["kcal"] for item in result.items)


def test_no_quantity_means_a_flagged_estimate():
    result = parse("اكلت طعمية وعيش وفول")
    for item in result.items:
        assert item.quantity_source == "estimate"
        assert item.is_estimate is True
        assert "الكتالوج" in item.quantity_basis
        # the catalog's typical portion, not a number the user said
        assert item.grams == get_dish(item.dish_id).typical_portion_g
    assert result.quantity_is_estimate is True
    assert "تقديري" in result.message_ar


def test_a_spoken_quantity_is_used_and_not_marked_as_an_estimate():
    result = parse("اكلت نص طبق كشري وطعمية")
    koshari, taameya = result.items
    assert koshari.dish_id == "koshari"
    assert koshari.grams == 250
    assert koshari.quantity_source == "spoken"
    assert koshari.is_estimate is False
    # the half plate belongs to the koshari, not to the taameya after it
    assert taameya.dish_id == "taameya"
    assert taameya.is_estimate is True


def test_voice_parse_returns_every_food(client):
    response = client.post("/v1/voice/parse", json={"text": "اكلت طعمية وعيش وفول"}).json()
    assert len(response["items"]) == 3
    assert response["totals"]["grams"] == sum(item["grams"] for item in response["items"])
    assert all(item["quantity_is_estimate"] for item in response["items"])
