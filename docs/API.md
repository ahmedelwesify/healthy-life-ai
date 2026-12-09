# API reference

Base URL locally: `http://127.0.0.1:8000`. Interactive docs at `/docs`.

All `/v1/...` routes are the current contract. Two legacy routes (`POST /food/predict`,
`POST /water/predict`) keep the field names the existing app already calls, so the
frontend does not break when it is pointed here.

Every nutrition response carries `provenance` (basis + source) and every water response
carries `references` (title + URL). Nothing is presented without its source.

---

## Food

### `POST /v1/food/analyze` (multipart)

| field | type | notes |
|---|---|---|
| `image` | file | JPG/PNG/WebP, max 12 MB, EXIF rotation handled |
| `dish_id` | string | user correction from a previous top-3 |
| `grams` | float | weighed portion; beats every visual estimate |
| `portion_multiplier` | float | 0.25-4.0, used when `grams` is absent |
| `plate_diameter_cm` | float | 10-60, enables the coarse plate-scale estimate |
| `top_k` | int | 1-5 candidates, default 3 |

Response (abridged):

```json
{
  "status": "ok | unsure | ambiguous | not_food | corrected",
  "needs_confirmation": false,
  "dish": {"dish_id": "koshari", "name_en": "Koshari", "name_ar": "كشري"},
  "confidence": 0.83,
  "margin": 0.71,
  "portion": {"grams": 500, "method": "user_supplied", "confidence": "high", "note": "..."},
  "nutrition": {"grams": 500, "kcal": 555, "protein_g": 22.5, "carbs_g": 95, "fat_g": 11,
                "fiber_g": 12.5, "sugar_g": 10, "sodium_mg": 1300},
  "health": {"score": 61, "label": "good", "parts": [...]},
  "warnings": ["High salt: 1300 mg sodium in this portion."],
  "swaps": [{"to_dish": "ful_medames", "reason": "...", "kcal_saved_per_100g": 20}],
  "candidates": [{"dish_id": "...", "name_en": "...", "confidence": 0.06}],
  "provenance": {"nutrition_basis": "dextra", "source_name": "DEXTRA ...", "source_url": "..."},
  "model": {"backend": "clip", "model_id": "openai/clip-vit-base-patch32"},
  "disclaimer": "..."
}
```

`status` is the part the app should branch on: `unsure` / `ambiguous` / `not_food` all
mean "ask the user to pick or retake", and come with `confirmation_ar` /
`confirmation_en`.

### `POST /v1/food/recognize` (multipart)
`image`, `top_k`. Candidates only, no nutrition. For the live camera screen.

### `POST /v1/food/portion` (multipart)
`dish_id` (required), `grams`, `portion_multiplier`, `plate_diameter_cm`. Returns grams,
method, confidence and nutrition.

### `POST /food/predict` (multipart, legacy)
`image`, `portion_multiplier`, `dish_id_override`. Returns the old field names
(`predicted_dish`, `selected_dish`, `estimated_calories_kcal`, `top_suggestions`, ...)
plus `nutrition`, `health`, `warnings`, `swaps`, `status`.

### `GET /v1/catalog/dishes?q=&limit=`
### `GET /v1/catalog/dishes/{dish_id}?grams=`

---

## Water

### `POST /v1/water/target`

```json
{"weight_kg": 82, "age_years": 22, "sex": "male", "height_cm": 178,
 "activity_minutes": 60, "activity_intensity": "moderate", "steps": 9000,
 "temperature_c": 34, "humidity_pct": 60, "altitude_m": 0,
 "pregnant": false, "lactating": false, "high_protein": false, "high_fiber": false,
 "kidney_disease": false, "heart_failure": false,
 "recent_intake_l_per_day": 1.4, "urine_color": 4}
```

Only `weight_kg` and `age_years` are required. Returns `drinking_water_l`,
`total_water_l`, `range_l`, `components[]` (each with its basis), `assumptions`,
`cautions`, `adherence`, `references`, `status` (`ok` or `consult_clinician`).

### `POST /v1/water/log` - `{"ml": 500, "day": "2026-12-07"}`
### `GET /v1/water/today?day=` - consumed, recent average, target, progress
### `POST /water/predict` (legacy) - keeps `predicted_plain_water_intake_liters_day`

---

## Chat

### `POST /v1/chat`

```json
{"message": "الكشري كام سعرة؟", "lang": null,
 "profile": {"weight_kg": 82, "age_years": 22, "sex": "male"},
 "include_log_context": true}
```

Returns `reply`, `lang`, `intent` (`water`, `dish_calories`, `dish_info`, `plan`,
`swap`, `progress`, `general`, `greeting`, `safety_referral`), `engine`
(`grounded`, `safety`, `llm:<model>`), `sources`, `grounding`, `cautions`,
`disclaimers`, `blocked`.

`profile` is optional but a water question needs it to return a personal number.

### `GET /v1/chat/topics`

---

## Planning

### `POST /v1/plan/targets`
`weight_kg`, `height_cm`, `age_years`, `sex`, `activity_level`
(`sedentary|light|moderate|active|very_active`), `goal` (`lose|maintain|gain`).

### `POST /v1/plan/weekly`
Same fields plus `days` (1-14), `pattern` (`standard|ramadan`), `vegetarian`,
`avoid_fried`, `no_dairy`, `dislikes[]`, `budget`, `seed`.

Returns `days[].meals[].items[]` with grams and macros per item, `days[].totals`,
`summary`, `grocery_list`, `constraints`, `notes`.

### `POST /v1/swaps` - `{"dish_id": "taameya"}` or `{"query": "طعمية"}`

---

## Log and progress

### `POST /v1/log/meal` - `{"dish_id": "koshari", "grams": 450, "day": null, "source": "photo"}`
### `GET /v1/log/day?day=`
### `POST /v1/log/weight` - `{"kg": 83.2, "day": "2026-12-07"}`
### `POST /v1/log/insights` - targets fields + `days`; returns averages, flags (AR/EN), top dishes
### `POST /v1/progress/forecast` - `{"tdee_kcal": 2800, "avg_intake_kcal": 2300, "goal_weight_kg": 78, "horizon_weeks": 4}`

The forecast needs at least 4 weigh-ins and returns `insufficient_data` before that,
on purpose.

---

## Voice logging

### `GET /v1/voice/status`
`{"backend": "none|faster_whisper|transformers", "model": "...", "available": bool, "hint": "..."}`

### `POST /v1/log/voice` (multipart)
`audio` (wav/mp3/ogg/webm, max 10 MB), `day`, `dry_run`.

```json
{
  "transcription": {"text": "اكلت نص طبق كشري", "backend": "faster_whisper", "model": "small", "language": "ar"},
  "parsed": {"action": "meal", "dish_id": "koshari", "grams": 250, "ml": null,
             "quantity_source": "spoken", "confidence": 0.85,
             "needs_clarification": false, "message_ar": "...", "message_en": "...",
             "nutrition": {"grams": 250.0, "kcal": 277.5, "protein_g": 11.3,
                           "carbs_g": 47.5, "fat_g": 5.5, "fiber_g": 6.3,
                           "sugar_g": 5.0, "sodium_mg": 650.0}},
  "logged": {"type": "meal", "entry": {"...": "..."}, "day_totals": {"...": "..."}}
}
```

`dry_run=true` returns `logged: null`, so the app can show "I heard ... - confirm?" before
writing. With no speech-to-text configured the route returns 503 and names the variable.

### `POST /v1/voice/parse` - `{"text": "شربت نص لتر"}`
The parser alone; same output as `parsed` above.

`parsed.nutrition` carries the catalog's numbers for the portion that was parsed, in the
same shape `/food/predict` returns, so a client can log a typed meal without calling
another route. It is `null` for water and for anything the parser could not name.

### `POST /v1/daily-plan`
What is left today and one dish that closes the gap.

```json
POST /v1/daily-plan
{"weight_kg": 82, "height_cm": 178, "age_years": 22, "sex": "male",
 "activity_level": "moderate", "goal": "lose", "water_target_ml": 3000,
 "logged": {"kcal": 900, "protein_g": 40, "carbs_g": 90, "fat_g": 30, "water_ml": 500, "meals": 2}}
```

Targets come from the same Mifflin-St Jeor arithmetic `/v1/plan/targets` uses, so
the two never disagree. `logged` is the app's own log for the day; without it the
service falls back to its own store. The reply carries `has_log`, `targets`,
`remaining`, one `suggestion` from the dish catalog (or null), and a sentence in
both languages. With nothing logged, `remaining` and `suggestion` are null and the
message says the log is empty rather than inventing a gap.

## Meta

`GET /health` - status, food backend availability, catalog size, database path.
`GET /v1/meta/models` - active models, references, catalog size, disclaimer.

## Barcode lookup

A packaged product is identified exactly, so there is no confidence guess, but the label
comes from Open Food Facts (volunteer-maintained) and may be missing fields.

```
POST /v1/barcode/lookup        {"barcode": "5449000000996", "grams": 330}
GET  /v1/barcode/{barcode}?grams=330
```

Response fields mirror `/v1/food/analyze` where it makes sense: `status`, `product`,
`portion`, `nutrition`, `health`, `percent_of_2000_kcal`, `warnings`, `provenance`,
`latency_ms`, `disclaimer`.

`status` values:

| status | meaning | HTTP |
| --- | --- | --- |
| `ok` | label complete, nutrition computed | 200 |
| `incomplete` | product found but energy or macros missing; `nutrition.missing` names them | 200 |
| `not_found` | barcode is valid but not in the database | 200 |
| invalid barcode (checksum) | the digits are wrong; scan again | 422 |
| upstream failure | Open Food Facts unreachable, 5xx or rate-limiting | 502 |

`portion.basis` is `weighed` when the caller sent grams, `serving_size` when the product
declares one, otherwise `assumed_100g`. Missing macros are scored as zero and named in
`warnings`; they are never filled in from a similar product. Successful lookups are cached
for 30 days (`HLAI_BARCODE_CACHE`, `HLAI_BARCODE_CACHE_TTL_DAYS`).
