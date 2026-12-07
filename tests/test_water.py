from app.water.model import compute, progress


def test_baseline_matches_efsa_for_typical_adults():
    male = compute(weight_kg=70, age_years=25, sex="male")
    female = compute(weight_kg=55, age_years=25, sex="female")
    assert male.total_water_l == 2.5
    assert female.total_water_l == 2.0
    assert abs(male.drinking_water_l - 2.0) < 0.01


def test_activity_and_heat_increase_the_target():
    base = compute(weight_kg=80, age_years=25, sex="male")
    active = compute(
        weight_kg=80, age_years=25, sex="male", activity_minutes=90,
        activity_intensity="vigorous", temperature_c=38, humidity_pct=80,
    )
    assert active.drinking_water_l > base.drinking_water_l + 0.8
    names = {component.name for component in active.components}
    assert {"exercise_sweat", "heat", "humidity"} <= names


def test_heavy_body_raises_floor():
    assert compute(weight_kg=110, age_years=30, sex="male").total_water_l > compute(
        weight_kg=60, age_years=30, sex="male"
    ).total_water_l


def test_kidney_disease_blocks_the_target():
    target = compute(weight_kg=80, age_years=50, sex="female", kidney_disease=True)
    assert target.status == "consult_clinician"
    assert any("doctor" in caution.lower() for caution in target.cautions)
    assert target.total_water_l <= 2.0


def test_cap_and_rate_guidance_are_reported():
    payload = compute(
        weight_kg=120, age_years=30, sex="male", activity_minutes=300,
        activity_intensity="very_vigorous", temperature_c=45,
    ).as_dict()
    assert payload["total_water_l"] <= 4.0
    assert any("L per hour" in assumption for assumption in payload["assumptions"])


def test_history_paces_the_increase():
    adherence = compute(weight_kg=85, age_years=28, sex="male", recent_intake_l_per_day=0.8).as_dict()["adherence"]
    assert adherence["advice"] == "ramp_up"
    assert adherence["this_week_target_l"] <= adherence["recent_average_l"] + 0.51


def test_references_are_attached():
    payload = compute(weight_kg=70, age_years=25, sex="male").as_dict()
    assert payload["references"] and all("url" in r for r in payload["references"])


def test_progress_states():
    target = compute(weight_kg=70, age_years=25, sex="male")
    assert progress(0, target)["state"] == "low"
    assert progress(2000, target)["state"] == "done"
    assert progress(1000, target)["remaining_ml"] > 0
