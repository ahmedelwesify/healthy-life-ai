# Model cards

Five models sit behind this service. Each card states what it does, what data it was
built on, how it was measured, and where it fails. None of them is a medical device.

---

## 1. Food recogniser (`food`, backend `clip`)

**Task.** Name the dish in one photo and hand back a nutrition estimate.

**Method.** Zero-shot image-text matching. 39 catalog dishes x 13 prompts each
(English and Arabic, several templates) are embedded once at first request; the photo
is embedded and compared by cosine similarity; a softmax over dishes plus 12 negative
prompts produces probabilities. No fine-tuning, because no labelled photos exist yet.

**Data.** The prompts are generated from `app/data/dishes.csv` (names, Arabic names,
ingredient descriptions). Weights: `openai/clip-vit-base-patch32` (MIT, trained on
public image-text pairs).

**Output.** Top-k dishes with calibrated-ish confidence, a rejection decision, and the
nutrition of the chosen dish for the estimated portion.

**Limits.**
- 39 dishes. Egyptian street food and home cooking are covered; anything else is
  rejected or offered as a low-confidence guess.
- Mixed plates ("koshari and hawawshi") give one label, not a segmentation.
- Confidence is a softmax over a prompt set, not a trained posterior. Thresholds
  (`HLAI_FOOD_MIN_CONFIDENCE` 0.35, `HLAI_FOOD_MIN_MARGIN` 0.10) were set on a small
  sanity set and should be re-tuned on the team's photos with `scripts/evaluate_food.py`.
- No detection: the largest dish in frame wins.

**Measured.** See `docs/EVALUATION.md` - 10-image sanity set, top-1 8/10, both
non-food images correctly not confirmed.

**Upgrade path.** Collect photos per dish, run `scripts/train_food_classifier.py`,
export `.tflite`, set `HLAI_FOOD_BACKEND=tflite`. The API does not change.

---

## 2. Hydration model (`water`)

**Task.** Give a drinking-water target for a person, today.

**Method.** Additive, auditable:

```
total   = AI(age, sex)  or  30 ml/kg, whichever is higher for adults
        + sweat rate x duration        (0.4 + 0.6 x intensity + 0.03 x (T - 22) L/h)
        + heat, humidity, altitude
        + 0.3 L pregnancy / +0.7 L lactation
        + 0.2 L high protein, +0.2 L high fiber
drinks  = total x 0.8                  (food supplies ~20%)
then caps, urine-colour top-up, and drinking-history pacing
```

**Data.** EFSA 2010 adequate intakes, IOM 2004, ACSM 2007 sweat rates, NAM urine-colour
guidance. All four are returned in the response as `references`.

**Limits.**
- Population-level references plus approximations, not a measured sweat test. A real
  sweat-rate test (weigh before/after a session) would beat it and is worth adding.
- Kidney disease and heart failure return `consult_clinician` and no target.
- Does not model fever, vomiting, diarrhoea or medication effects.

**Why not the earlier approach.** The previous model regressed self-reported plain
water intake from NHANES (MAE 0.755 L, R² 0.095). That predicts habit, not need, and
its own README said not to use it for advice.

---

## 3. Nutrition chatbot (`chat`)

**Task.** Answer food and diet questions in Arabic or English, grounded in this
project's own numbers.

**Method.** Two stages. Intent detection (regex/keyword, Arabic-normalised) routes
questions about a dish, water, a plan, swaps or progress into the same Python functions
the endpoints use, so the number in chat equals the number in the API. Everything else
uses BM25 over 26 curated answers with sources. If `HLAI_LLM_*` is configured, an
OpenAI-compatible model rewrites the grounded context; otherwise the deterministic
answer is returned. A safety layer runs before both.

**Limits.**
- The knowledge base is 26 answers. It is not a general nutrition assistant, and it
  says so when retrieval finds nothing above threshold.
- Arabic dialect coverage is Egyptian colloquial plus MSA keywords; Gulf and Maghrebi
  phrasing may miss.
- The LLM path inherits the model's errors; the grounding block and the safety layer
  are the guard rails, not a guarantee.

---

## 4. Meal planner (`planning`)

**Task.** A week of Egyptian meals hitting a calorie and protein target.

**Method.** Greedy construction per meal slot (protein anchor + carbohydrate or
vegetable), portion sizing to the slot's energy share, then a rebalance pass for
calories and protein. Constraints: vegetarian, no fried, no dairy, dislikes, budget,
Ramadan pattern (suhoor / iftar / snack).

**Limits.**
- Optimises calories, protein and slot composition. It does not optimise micronutrients
  or cost, and the "budget" flag is a crude tag filter.
- Variety comes from a seeded random choice within allowed pools, so it is
  reproducible but not globally optimal.
- All portions are catalog estimates.

---

## 5. Progress forecaster (`tracking`)

**Task.** Where is the weight trend going, and how confident is that.

**Method.** EWMA (alpha 0.25) over weigh-ins to strip daily water noise, least-squares
slope on the smoothed series, 95% band from the residual standard deviation, plus an
independent energy-balance scenario `(intake - TDEE) x 7 / 7700`. When the two disagree
by more than 0.35 kg/week the response says logging or TDEE is off.

**Limits.**
- Fewer than 4 weigh-ins returns `insufficient_data` rather than a number.
- Linear extrapolation: it cannot know about a change in behaviour, illness or travel.
- A forecast is not a promise, and the wording in the API says so.
