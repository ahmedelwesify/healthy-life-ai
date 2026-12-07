# Evaluation

Two kinds of numbers matter for this project: does the food model actually recognise
dishes, and does the rest of the service behave correctly. This page records both, plus
what was *not* measured, because a report that only quotes the good numbers is a
liability in a viva.

Everything below was produced by the code in this repo. Rerun with:

```bash
HLAI_FOOD_BACKEND=clip python scripts/evaluate_food.py \
  --images data/eval_images --labels data/eval_labels.csv
pytest
```

---

## 1. Food recognition - zero-shot CLIP

Set: 10 images pulled from Wikimedia Commons, 8 real dishes (2 koshari, 2 ful medames,
molokhia, kunafa, pizza, hamburger) and 2 non-food photos (a cat, a classroom).
Not a benchmark: a sanity set to prove the pipeline works end to end and to find the
failure modes early. `data/eval_report.json` holds the per-image detail.

| metric | value |
|---|---|
| images | 10 |
| top-1 accuracy | **90%** (9/10) |
| top-3 accuracy | 90% |
| mean confidence on correct answers | 0.71 |
| expected calibration error (5 bins) | 0.35 |

Per class: koshari 2/2, ful medames 2/2, molokhia 1/1, kunafa 1/1, pizza 1/1,
hamburger 1/1, non-food 1/2 at the raw argmax.

What this says honestly:

- **Dish recognition works with no training data.** Seven of eight dish photos were
  named correctly on the first try by a model that has never seen an Egyptian dish
  label.
- **Confidence is not calibrated.** ECE 0.35 is poor. The softmax over prompt
  embeddings is systematically low on some classes (koshari scored 0.19 on one photo)
  and high on others. That is exactly why the service thresholds confidence and asks
  the user instead of trusting the top label.
- **Rejection needs the rule, not the argmax.** The cat photo's top dish label scored
  0.244; a classroom scored as "empty plate". Through the API both come back
  `status: unsure` / `needs_confirmation: true` because of the confidence threshold -
  verified in the smoke test below - but the raw argmax only rejects one of the two.
  With real photos this is what `HLAI_FOOD_MIN_CONFIDENCE` needs re-tuning on.

**What would make this defensible at scale:** 30-50 photos per dish from the team,
`scripts/evaluate_food.py` run on them, thresholds re-tuned on that set, then fine-tune
with `scripts/train_food_classifier.py` and compare top-1 before and after. That is the
experiment to put in the report.

### End-to-end smoke test (through the HTTP API, CLIP backend)

| image | status | dish | confidence | kcal | protein |
|---|---|---|---|---|---|
| koshari1.jpg | unsure | Koshari | 0.19 | 555 | 22 |
| ful1.jpg | ok | Ful medames | 0.83 | 458 | 23 |
| pizza1.jpg | ok | Pizza | 0.65 | 665 | 28 |
| kunafa1.jpg | ok | Kunafa | 0.71 | 532 | 9 |
| nonfood_cat.jpg | unsure | - | 0.24 | - | - |

The koshari photo landing on `unsure` at 0.19 is the system working as designed: the
top label is right, the confidence is low, so the app asks instead of asserting.

---

## 2. Water model

No ground truth exists for "correct target" without a lab, so the checks are behavioural
and are all automated in `tests/test_water.py`:

- typical adult male 70 kg -> 2.5 L total, 2.0 L drinking (matches EFSA);
- 90 minutes of vigorous exercise at 38 C with 80% humidity adds more than 0.8 L and
  every component is listed;
- 110 kg gets a higher target than 60 kg (the 30 ml/kg floor fires);
- kidney disease returns `consult_clinician` and no inflated target;
- extreme combinations cap at 4 L/day and the 1 L/hour guidance is always attached;
- a user averaging 0.8 L/day gets a paced week target of 1.3 L, not an instant jump to 3 L;
- every response carries four published references.

## 3. Service behaviour

`pytest` - **33 tests, all passing, about 1 second, no model download** (the stub backend
stands in for CLIP):

- food: catalog maths, user correction, low-confidence flagging, plate scaling, unknown
  dish rejection, explainable health score;
- chat: Arabic/English detection, grounded water and dish answers, medical referral,
  eating-disorder block, no invention when retrieval misses;
- planning: calorie floor, 5% tolerance across a week, vegetarian excludes meat,
  Ramadan slots, determinism by seed;
- API: health, both food routes including the legacy contract, water routes, catalog,
  chat, log, insights, forecast, plan, swaps;
- tracking: forecast refuses fewer than four weigh-ins and reports a negative rate when
  the trend is down.

## 4. Voice logging (Arabic)

Two separate things are measured: does the speech-to-text work on real Arabic audio, and
does the parser turn a transcript into the right log entry.

### Speech to text, real audio

`faster-whisper` with the `base` model, two Arabic clips from Wikimedia Commons:

| clip | duration | transcript | correct |
|---|---|---|---|
| `2021 FIFA Arab Cup-ar.ogg` | 4.2 s | كأس العرب الفين وواحد وعشرون | yes |
| `Ar-Aalam.oga` | 1.1 s | حالم | yes |

The pipeline (upload -> temp file -> transcription -> parse -> log) works end to end on
real human Arabic audio. `base` is the smallest usable model; `small` is the floor for
Egyptian colloquial speech, set with `HLAI_ASR_MODEL`.

### Parser, 34 utterances written the way Whisper outputs them

No diacritics, hamza often dropped, alef maqsura for final ya, no punctuation - the shape
the text arrives in after transcription.

**33/34 = 97%** correct action and dish.

| utterance | result |
|---|---|
| اكلت طبق كشري / اكلت نص طبق كشري / اكلت طبقين كشري | koshari, 500 / 250 / 900 g |
| كلت ساندوتش فول | ful_medames, 210 g |
| اكلت فول وطعمية | ful_medames (the dish named first wins) |
| اكلت مكرونة بشاميل | macarona_bechamel, not plain pasta |
| شربت نص لتر / شربت لتر مية / شربت كوبايتين / شربت ٥٠٠ مل | 500 / 1000 / 500 / 500 ml |
| شربت قزازة / شربت كوباية مية | 600 / 250 ml |
| كأس العرب الفين وواحد وعشرون / حالم / النهاردة يوم جميل | unknown, asks again - does not invent a meal |

The one miss: **اكلت سلطة** lands on fruit salad instead of green salad. A bare "سلطة" is
genuinely ambiguous and the catalog has both. This is what `dry_run` is for: the app shows
what it heard and the user corrects it in one tap.

### What this does not prove

No Egyptian-Arabic recordings of food sentences were available here (no Arabic
text-to-speech in this environment, and the team has no audio dataset yet). The numbers
above are parser accuracy on realistic transcripts, not end-to-end accuracy on Egyptian
speech. That needs 20-30 recorded utterances from the team, each through
`POST /v1/log/voice?dry_run=true`, compared against what was said. Until then, do not
quote an end-to-end voice accuracy in the report.

## 5. Not measured (and why)

- **Absolute calorie accuracy.** The catalog is reference values; there is no
  bomb-calorimetry ground truth for an Egyptian plate. The honest claim is "consistent
  with published references", not "accurate to 5%".
- **Portion grams from a photo.** Not possible from one image without a depth or scale
  reference. The service says so and asks for grams.
- **Chatbot answer quality.** No human rating study yet. The grounded answers are
  deterministic and sourced; an LLM path would need a review pass before the team quotes
  quality numbers.
- **Adherence and weight outcomes.** Nothing in this repo has been tested on real users,
  so no claim about behaviour change belongs in the report.
