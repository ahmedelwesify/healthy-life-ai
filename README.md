# Healthy Life AI

The AI half of the Healthy Life graduation project: food recognition from a photo,
a hydration model, a bilingual nutrition chatbot, a weekly Egyptian meal planner,
healthier swaps, and weight-trend forecasting.

It is a standalone FastAPI service. It does not touch the ASP.NET backend, and it
does not assume any endpoint there exists. Wire it in when the team decides to.

Arabic and English throughout: dish names, chatbot answers, water messages, plan days.

---

## What it does

| Capability | Endpoint | How it works |
|---|---|---|
| Food recognition + calories + macros | `POST /v1/food/analyze` | Zero-shot CLIP over a 39-dish Egyptian catalog. No training data needed. |
| Dish candidates while framing | `POST /v1/food/recognize` | Same model, top-k only. |
| Portion estimate | `POST /v1/food/portion` | Weighed grams, or plate-diameter scaling, or catalog portion. Says which. |
| Water target | `POST /v1/water/target` | EFSA/IOM adequate intake + weight, exercise, heat, humidity, altitude, pregnancy, drinking history. Published references returned with every answer. |
| Nutrition chatbot | `POST /v1/chat` | Intent routing into the service's own models + BM25 retrieval over 26 sourced answers. Optional LLM, works with no key. |
| Energy/macro targets | `POST /v1/plan/targets` | Mifflin-St Jeor, activity factor, goal delta, protein floor, calorie floor. |
| Weekly meal plan | `POST /v1/plan/weekly` | Constraint optimiser over the catalog; standard or Ramadan pattern, vegetarian, no-fried, budget, dislikes. Includes a grocery list. |
| Healthier swaps | `POST /v1/swaps` | Rule table for real Egyptian swaps + catalog search by nutrition score. |
| Food log | `POST /v1/log/meal`, `GET /v1/log/day` | SQLite, per-portion macros. |
| Insights | `POST /v1/log/insights` | Averages vs targets, rule-based flags in AR and EN, top dishes, logging consistency. |
| Progress forecast | `POST /v1/progress/forecast` | EWMA trend + least-squares slope with a 95% band, plus an energy-balance scenario. |
| Lab result reading | `POST /v1/labs/read`, `POST /v1/labs/read-text` | Reads the numbers off a PDF, a photo (vision model when configured) or typed lines, compares them with adult reference ranges (31 markers, the report's own range wins, alternate units converted) and explains each one in Arabic or English with a not-a-diagnosis line. |
| Vitals trend read | `POST /v1/vitals/analyze` | Least-squares slope per week and the usual category bands for blood pressure, blood sugar and weight, with the direction in plain words. Arithmetic, not a model. |
| Medicine guide | `POST /v1/medicines/guide` | 20 common needs, 39 over-the-counter options by generic name with what each is used for and its cautions. No doses anywhere, and anything needing a prescription is referred to a doctor. |
| Voice logging (Arabic) | `POST /v1/log/voice` | Speech to text (optional Whisper), then an Egyptian-Arabic parser that turns "اكلت نص طبق كشري" into a logged meal and "شربت نص لتر" into logged water. |

Full request/response reference: [`docs/API.md`](docs/API.md).
Model cards and limits: [`docs/MODEL_CARDS.md`](docs/MODEL_CARDS.md).
Measured numbers: [`docs/EVALUATION.md`](docs/EVALUATION.md).

---

## Who may call it

The service has no user accounts of its own. Set `HLAI_API_KEY` and every route except
`/health` and `/docs` requires it in an `X-API-Key` header; a deployment with no key
answers 503 instead of running open. Requests are rate limited per client address
(120/minute by default in a deployment, off locally). Photos are limited to 12 MB,
40 megapixels, and the JPG/PNG/WebP formats; audio to 10 MB; lab files to 12 MB.

The key keeps strangers out and can be rotated, but a browser app cannot hold a secret:
if the Angular app ever calls this service directly, the key travels with it. Put the
service behind the backend, or issue per-user tokens, before it needs real
per-user authorisation.

---

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt                        # core, ~30 s
pip install -r requirements-ai.txt --extra-index-url https://download.pytorch.org/whl/cpu   # CLIP + torch
uvicorn app.main:app --reload --port 8000
```

Open <http://127.0.0.1:8000/docs> for interactive docs.

First food request downloads the CLIP weights (~600 MB) once, then answers in about
200 ms on CPU. If torch is not installed the rest of the service still runs and the
food endpoints return a clear 503 instead of crashing.

```bash
curl -X POST http://127.0.0.1:8000/v1/food/analyze -F "image=@meal.jpg" -F "grams=450"

curl -X POST http://127.0.0.1:8000/v1/water/target \
  -H 'Content-Type: application/json' \
  -d '{"weight_kg":82,"age_years":22,"sex":"male","activity_minutes":60,"temperature_c":34}'

curl -X POST http://127.0.0.1:8000/v1/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"الكشري كام سعرة؟"}'
```

### Docker

```bash
docker compose up --build
```

### Tests

```bash
pip install -r requirements-dev.txt
pytest            # 33 tests, no model download, runs in about a second
```

---

## How the models work, and where they stop

**Food recognition.** The team has no labelled photos, so training a classifier now
would mean training on nothing. Instead each catalog dish becomes a set of text
prompts in English and Arabic, CLIP embeds the photo and the prompts, and the closest
prompt wins. A dozen negative prompts ("an empty plate", "a table", "a person") let
the model answer "this is not a dish" instead of forcing a guess. If the top score is
below the confidence threshold, or the top two are close, the response says
`needs_confirmation` and returns the top three for the user to tap.

When the team does collect photos, `scripts/train_food_classifier.py` fine-tunes a
MobileNetV3 head on a folder-per-class dataset and exports a `.tflite`; set
`HLAI_FOOD_BACKEND=tflite` and the same API serves the trained model. The existing
`final_model.tflite` from the earlier repo drops in this way too.

**Portion size.** A single photo cannot give grams. Rather than fake precision, the
service takes a weighed number when it has one, scales by plate diameter when the app
sends it (about 30% error, labelled as such), and otherwise uses the catalog's typical
Egyptian portion with a multiplier the user controls. `portion.method` and
`portion.confidence` are always returned.

**Water.** The earlier model regressed how much water people *reported drinking*
(R² 0.095) - that is mostly habit, not need. This one estimates a need and shows the
arithmetic: EFSA adequate intake for age and sex, a 30 ml/kg floor for larger bodies,
ACSM sweat rates for exercise, heat and humidity adjustments, pregnancy and lactation,
minus the ~20% of water that comes from food. It caps at 4 L/day, warns above 1 L/hour,
paces increases against the user's recent intake, and refuses to give a number at all
for kidney disease or heart failure.

**Chatbot.** Intent detection routes to the service's own models, so a question about
koshari returns the same number the food endpoint would. Everything else comes from a
curated knowledge base with sources. A safety layer runs first: medical conditions,
pregnancy, eating-disorder signals and crash diets get a referral or a caution, and a
model's answer cannot override that. With `HLAI_LLM_*` set, an OpenAI-compatible model
rephrases the same grounded context; without it, the offline engine answers.

---

## Layout

```
app/
  main.py            FastAPI app, CORS, lifespan
  settings.py        env config with working defaults
  data/              dish catalog (CSV), knowledge base (JSONL), tflite label map
  food/              backends (clip / tflite / stub), portion, scoring, swaps, pipeline
  water/             references, needs model, progress
  chat/              engine, BM25 retrieval, providers, safety
  planning/          energy targets, meal planner
  tracking/          SQLite store, insights, forecast
  routers/           one router per area, all endpoints
scripts/             evaluate_food.py, train_food_classifier.py
tests/               33 tests, stub backend, no downloads
docs/                API, model cards, evaluation, Arabic demo walkthrough
data/eval_images/    small sanity image set used for the numbers in docs
```

---

## Honest limits

- Nutrition values are reference-table estimates, not lab measurements. 13 of 39 rows
  are recipe-composition estimates (`basis` says which).
- The food model covers 39 dishes. Anything outside that gets rejected or offered as a
  low-confidence guess, never silently mapped to the nearest dish.
- Portion size from an image is coarse by construction.
- Nothing here is medical advice, and the service says so in its own responses.

## Demo

`docs/DEMO_AR.md` is a five-minute Arabic walkthrough for a live presentation: the order
to run things, what to say for each step, and what to do when a step fails in front of an
audience.

## Voice logging setup

Off by default, so the service runs with no audio dependencies:

```bash
pip install faster-whisper            # or use transformers (already needed for CLIP)
export HLAI_ASR_BACKEND=faster_whisper
export HLAI_ASR_MODEL=small           # tiny proves the pipeline, small is the usable floor for Arabic
```

`GET /v1/voice/status` reports whether it is ready, and `POST /v1/log/voice` returns a 503
naming the variable when it is not. `POST /v1/voice/parse` runs the same parser on text,
which is both the test surface and the app's typed fallback.

## Credits

Egyptian dish calorie references from [DEXTRA](https://dexterity.fitness), USDA
FoodData Central, the COST recipe book, and the team's earlier
`Models-for-food-and-water-AI` catalog. Water references: EFSA 2010, IOM 2004,
ACSM 2007. CLIP: `openai/clip-vit-base-patch32`.

## Barcode lookup

Scan a packaged product instead of photographing a plate:

```
curl -X POST localhost:8000/v1/barcode/lookup -H 'content-type: application/json' \
  -d '{"barcode": "5449000000996", "grams": 330}'
```

Same nutrition shape as the photo endpoint, from Open Food Facts, no API key. Egyptian
(622-prefix) products are mostly missing from that database, so the service says
"not found, type it from the pack" instead of guessing. See `docs/API.md` and
`docs/EVALUATION.md`.

## Deploying the container

The image is built and published to GitHub Container Registry by
`.github/workflows/docker-publish.yml` on every push to `main` (tags `latest` and
`sha-<short>`), using the built-in `GITHUB_TOKEN` - no extra secret needed:

```
ghcr.io/ahmedelwesify/healthy-life-ai:latest
```

Run it locally:

```
docker build -t healthy-life-ai .
docker run -p 8000:8000 \
  -e HLAI_CORS_ORIGINS=https://healthylifefe2026.z1.web.core.windows.net,http://localhost:4200 \
  healthy-life-ai
```

What the image already does for you: CLIP weights are baked in (no 580 MB download on
the first request), the model is preloaded and warmed at startup (`HLAI_PRELOAD_FOOD_MODEL=1`,
about 25 s of startup in exchange for a 0.2 s first photo), it runs as a non-root user, and
it listens on `$PORT` (default 8000).

Environment the host must set:

| variable | value |
| --- | --- |
| `HLAI_CORS_ORIGINS` | exact origins, comma separated, no trailing slash: `https://healthylifefe2026.z1.web.core.windows.net,http://localhost:4200` |
| `HLAI_DB_PATH` | optional; point at `/tmp/...` if the host has no persistent disk |
| `PORT` | optional; the platform's port, defaults to 8000 |

`allow_credentials` is on, so `*` is not a valid origin value - list the origins.
The photo dataset (`data/food_photos`) is not in the image; the service never reads it.
