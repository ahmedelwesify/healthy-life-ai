# API reference

Base URL locally: `http://127.0.0.1:8000`. Interactive docs at `/docs`.

**Calling the service.** Every route except `/health` and `/docs` needs the shared key
in an `X-API-Key` header when `HLAI_API_KEY` is set. With no key configured the service
answers only in a local environment (`HLAI_ENV=local`); anywhere else it answers 503
rather than run open. Requests are limited to 120 per minute per client address in a
deployment (429 with `Retry-After` when exceeded).

### Whose rows are these

The log endpoints (`/v1/log/*`, `/v1/water/log`, `/v1/water/today`, `/v1/log/voice`,
`/v1/progress/forecast`, `/v1/chat`) store and read rows for one user, named in an
`X-User-Id` header. Every row in the database is keyed by that value, so two callers
cannot see each other's food, water or weight.

What to send:

* the user's stable id from the backend's token: the `sub` claim, which ASP.NET Core
  exposes as `ClaimTypes.NameIdentifier`. Not the email (it can change), not a device id,
  not a random value per session, or the user's log would split in two.
* the same value on every call. The backend sends it when it proxies the AI service; if
  the Angular app calls the service directly, it sends the same claim from its own token.

```
curl -H "X-API-Key: $KEY" -H "X-User-Id: 8f14e45f-ceea-467a-9d0b-1a2b3c4d5e6f" \
     "https://<ai-host>/v1/log/day?day=2026-12-09"
```

Rules:

* 1 to 128 characters, letters, digits and `. _ : @ -`. Anything else is a 400: the
  service refuses a malformed id instead of cleaning it up, because a rewritten id could
  land rows in someone else's bucket.
* No header means the **anonymous bucket**: one shared bucket for every caller that sends
  nothing. It is separate from every named user, so it cannot read or change a real user's
  data, and it is fine for a local demo. It is not fine for real users, because all of them
  would share it.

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
 "include_log_context": true,
 "history": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}
```

Returns `reply`, `lang`, `intent` (`water`, `dish_calories`, `dish_info`, `plan`,
`swap`, `progress`, `general`, `greeting`, `safety_referral`), `engine`
(`grounded`, `safety`, `llm:<model>`), `sources`, `grounding`, `cautions`,
`disclaimers`, `blocked`.

`profile` is optional but a water question needs it to return a personal number.

When an LLM is configured but the call fails, the answer still comes back from the
grounded engine and `grounding.llm` says why: `{"configured": true, "used": false,
"error": "HTTP 400: ...", "status": 400, "url": "..."}`. `GET /health` reports the
same under `chat_llm_detail` (model, base URL, the exact endpoint it will call, and
the last error). The API key is never included.

The coach answers ordinary questions, not only nutrition ones: sleep, focus, a bad
day, general wellbeing. Nutrition numbers still come only from the service, and the
answer never talks about context, notes or a knowledge base - if it cannot help, it
says so in one sentence. A medical question, a medicine question and a disordered
eating question never reach the model: they come back with `engine: "safety"` and a
short, human answer that points at a doctor, a pharmacist or a psychologist.

`history` is optional. Send the last few turns and a follow-up like "ساعدني" is read
next to the question before it. Without `history`, the service remembers the last six
turns for the caller's `X-User-Id` for thirty minutes, in memory only; callers that
send no user id get no memory, because they share one anonymous bucket.

`intent` is `training` for an exercise question. The knowledge base has no workout
plan, so the answer says so plainly and points at the two things it does cover
(hydration during exercise, protein) instead of returning a nutrition note that
merely mentions exercise.

A bare topic word (`habits`, `عادات`, `myths`, `weight`) returns that topic's notes
as a numbered list of their questions, with `grounding.topic` and
`grounding.documents` naming them; ask about one to get its answer.

`grounding` also carries `knowledge.coverage`, the share of the question's
meaningful words the chosen note contains. A question whose words no note covers
gets the "not in the knowledge base" answer rather than a loose match: short
colloquial questions ("الرز بينفع في الدايت؟", "المية بتاعتي كام", "عايز أخس
بسرعة") are understood, and an unrelated one ("ما هو افضل بنك في مصر") is not.

### `POST /v1/chat/welcome`

```json
{"name": "أحمد", "lang": null}
```

Returns `greeting` (the name is only used when the caller sends one, never guessed),
`suggestions` (three questions a student can tap), `lang`, and `name`. Arabic by
default, English when `lang` is `en`. Templated, so it is instant and identical every
time, and costs no model call.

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
             "quantity_source": "spoken", "quantity_basis": "قال: نص طبق",
             "quantity_is_estimate": false, "confidence": 0.85,
             "needs_clarification": false, "message_ar": "...", "message_en": "...",
             "nutrition": {"grams": 250.0, "kcal": 277.5, "protein_g": 11.3,
                           "carbs_g": 47.5, "fat_g": 5.5, "fiber_g": 6.3,
                           "sugar_g": 5.0, "sodium_mg": 650.0},
             "items": [{"dish_id": "koshari", "dish_name": "Koshari", "grams": 250,
                        "quantity_source": "spoken", "quantity_basis": "قال: نص طبق",
                        "quantity_is_estimate": false, "nutrition": {"...": "..."}}],
             "totals": {"grams": 250.0, "kcal": 277.5, "protein_g": 11.3}},
  "logged": {"type": "meal", "entry": {"...": "..."}, "entries": [{"...": "..."}],
             "day_totals": {"...": "..."}}
}
```

One sentence can name more than one food ("اكلت طعمية وعيش وفول"): `parsed.items` lists
every food named, in the order spoken, and every one of them is written to the log
(`logged.entries`). `parsed.dish_id`, `grams` and `nutrition` repeat the first item so a
client that reads one dish keeps working, and `parsed.totals` adds them up.

A quantity is never presented as the user's unless the sentence gave one.
`quantity_source` is `spoken` when it did (a portion word, a number, a dual form) and
`estimate` when it did not; then `grams` is the catalog's typical portion,
`quantity_basis` says so, and `quantity_is_estimate` is true. The message says
"تقديري" next to every estimated weight. For water, `quantity_source` is `spoken`
or `default` (one glass) as before.

`dry_run=true` returns `logged: null`, so the app can show "I heard ... - confirm?" before
writing. With no speech-to-text configured the route returns 503 and names the variable.

### `POST /v1/voice/parse` - `{"text": "شربت نص لتر"}`
The parser alone; same output as `parsed` above.

`parsed.nutrition` carries the catalog's numbers for the portion that was parsed, in the
same shape `/food/predict` returns, so a client can log a typed meal without calling
another route. It is `null` for water and for anything the parser could not name.
`parsed.items` and `parsed.totals` are filled the same way as above when the text names
several foods.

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

---

## Lab results

### `POST /v1/labs/read` (multipart)

| field | type | notes |
|---|---|---|
| `file` | file | PDF, JPG, PNG or WebP, max 12 MB |
| `text` | string | the report's lines typed in; used when there is no file, and as the fallback when a photo cannot be read |
| `lang` | string | `ar` (default) or `en` |
| `sex` | string | `male` or `female`, picks the reference range for the sex-specific markers |

### `POST /v1/labs/read-text` (JSON)

`{"text": "...", "lang": "ar", "sex": "male"}`. Same body as above, no upload.

Where the numbers come from: a PDF's text layer (`pypdf`), a photo through a
configured vision model (`HLAI_LLM_*`), or typed text. The value, unit and range
are parsed by `app/labs/parser.py`; a language model is never asked for a number.
31 markers are known (CBC, glucose, HbA1c, kidney, liver, lipids, thyroid,
vitamin D and B12, ferritin, uric acid, CRP, ESR and more). The report's own
printed range wins over the built-in one, and an alternate unit (mmol/L glucose,
µmol/L creatinine) is converted before comparing.

Response (abridged):

```json
{
  "status": "ok | needs_text | empty",
  "source": "pdf | image | text",
  "read_count": 7,
  "out_of_range_count": 3,
  "out_of_range": ["hemoglobin", "glucose_fasting", "vitamin_d"],
  "values": [{
    "id": "hemoglobin", "name_en": "Hemoglobin", "name_ar": "الهيموجلوبين",
    "value": 11.2, "unit": "g/dL", "range_text": "13 - 17",
    "status": "low", "label_en": "below the usual range", "label_ar": "أقل من المدى",
    "explanation_en": "...", "explanation_ar": "...", "range_from_report": true
  }],
  "summary_ar": "قرينا 7 قيم من التحليل. ...",
  "summary_en": "We read 7 values from the report. ...",
  "not_medical_advice": true,
  "disclaimer_ar": "...", "disclaimer_en": "...",
  "next_steps_ar": "...", "next_steps_en": "..."
}
```

`needs_text` means the upload had no readable text (a photo with no OCR
configured): the app then shows the box to type the values, and the typed values
go through the same parser.

## Vitals

### `POST /v1/vitals/analyze` (JSON)

```json
{
  "lang": "ar",
  "height_cm": 178,
  "goal": "lose",
  "readings": [
    {"kind": "blood_pressure", "date": "2026-11-01", "systolic": 146, "diastolic": 92},
    {"kind": "blood_sugar", "date": "2026-11-10", "value": 112, "context": "fasting"},
    {"kind": "weight", "date": "2026-11-01", "value": 86.4}
  ]
}
```

`context` for blood sugar is `fasting`, `after_meal` or `random`. Up to 400
readings; invalid rows are counted in `skipped`, never guessed at.

The read is arithmetic, not a model: a least-squares slope per week (1.5 mmHg,
2 mg/dL and 0.15 kg per week are the movement thresholds), the usual category
bands, and a plain sentence per metric. Response (abridged):

```json
{
  "status": "ok | empty",
  "headline_ar": "...", "headline_en": "...",
  "metrics": [{
    "kind": "blood_pressure", "title_ar": "ضغط الدم", "count": 3,
    "latest": {"systolic": 131, "diastolic": 84, "date": "2026-11-29"},
    "direction": "improving | stable | worsening | no_trend | up | down",
    "slope_per_week": -7.5,
    "category": {"key": "stage1", "label_ar": "مرتفع (المرحلة الأولى)", "severity": "high"},
    "summary_ar": "...", "points": [{"date": "2026-11-01", "systolic": 146, "diastolic": 92}]
  }],
  "attention_ar": ["..."], "attention_en": ["..."],
  "needs_doctor_now": false,
  "not_medical_advice": true,
  "disclaimer_ar": "...", "disclaimer_en": "..."
}
```

`needs_doctor_now` is true for a crisis blood pressure (180/120 or more) or a
very low sugar reading.

## Medicine guide

### `POST /v1/medicines/guide` (JSON)

`{"query": "عندي برد ورشح", "lang": "ar"}`. A symptom or a need, in Arabic or
English, matched against 20 common needs and 39 over-the-counter options.

```json
{
  "status": "ok | referral | no_match",
  "needs": [{
    "id": "cold", "title_ar": "البرد والرشح والعطس",
    "options": [{
      "generic_en": "Chlorpheniramine", "generic_ar": "كلورفينيرامين",
      "brands": ["Allergyl", "Histazine"], "form_en": "Tablet or syrup",
      "uses_ar": "...", "cautions_ar": "...", "otc": true
    }],
    "doctor_if_ar": ["..."], "note_ar": "..."
  }],
  "safety_ar": "...", "pharmacist_note_ar": "...",
  "not_prescriptive": true, "no_doses": true
}
```

There is no dose anywhere in the catalog, by design, and a test enforces it.
A query that needs a prescription (antibiotic, steroid, insulin, psychiatric or
sleeping medicine, opioid, hormonal medicine, weight-loss injection, anything
given by injection) answers `referral` with a doctor line and no options.

### `GET /v1/medicines/needs`

The needs the guide covers, for the app's example chips.
