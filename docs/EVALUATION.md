# Evaluation

Honest numbers only. Where a result is weak, the text says so.

## 1. Dish recognition, zero-shot CLIP (the shipped default)

CLIP ViT-B/32 with prompt ensembling, no training data at all. Tested on 10 web photos
one per dish, hand-checked:

- top-1 90%, top-3 90%, ECE 0.347 (over-confident).
- Raw file: `data/eval_report.json`.

That set is small and the photos are clean, so treat 90% as an upper bound on
well-lit web images, not as the app's real accuracy on phone photos of half-eaten plates.
The service compensates with the `unsure` / `ambiguous` / `not_food` statuses and a
confidence threshold (0.35) so a weak guess is shown as a question, not as an answer.

## 2. Trained classifier (first pass, weak, not the default)

`scripts/train_food_classifier.py` fine-tunes MobileNetV3-Small on photos collected by
`scripts/fetch_photos.py` from Wikimedia Commons (licence and source page recorded per
file in `data/food_photos/manifest.csv`).

- 303 photos, 39 dish classes, **mean 7.8 photos per class** (range 4-10).
- Split: 243 train / 60 validation, seed 7.
- 10 epochs, 160 px, class-weighted sampling, checkpoint `models/food/food_model.pt` (6 MB).
- Validation: **top-1 33.3%, top-3 43.3%**, ECE 0.176.
- 16 of 39 classes had zero recall on validation; most of those had 1-2 validation images.

33% top-1 is far below what a usable app needs, and the number is slightly optimistic
because the checkpoint was selected on the same split it is reported on. The cause is the
dataset, not the architecture: 4-10 web photos per class cannot teach a 39-way classifier.
The checkpoint is committed so the team can reproduce the run and so a real dataset can
replace it without changing code. It is **not** wired in as the default backend.

### Per-dish counts and validation recall

| dish | photos | recall |
| --- | --- | --- |
| baladi_bread | 8 | None |
| bamia | 10 | 0.5 |
| banana | 8 | 0.0 |
| basbousa | 10 | 0.0 |
| besara | 4 | None |
| burger | 8 | 0.0 |
| dates | 8 | 0.25 |
| eggs | 6 | 0.0 |
| fattah | 6 | None |
| feteer | 8 | 1.0 |
| fries | 8 | 0.667 |
| fruit_salad | 8 | 0.333 |
| ful_medames | 10 | 0.0 |
| green_salad | 8 | 0.0 |
| grilled_chicken | 4 | 0.0 |
| grilled_fish | 8 | 0.0 |
| hawawshi | 10 | 0.25 |
| kebda | 5 | None |
| kofta | 4 | 0.0 |
| koshari | 10 | 0.0 |
| kunafa | 10 | None |
| lentil_soup | 4 | None |
| macarona_bechamel | 4 | None |
| mahalabia | 8 | 0.667 |
| mahshi_kousa | 10 | 0.0 |
| molokhia | 10 | 0.75 |
| nuts | 8 | 0.5 |
| pasta | 8 | 0.5 |
| pizza | 8 | 1.0 |
| shakshuka | 10 | 0.5 |
| shawarma | 8 | 0.0 |
| soft_drink | 8 | None |
| taameya | 10 | 0.0 |
| tea_sugar | 8 | 1.0 |
| umm_ali | 10 | 0.0 |
| waraq_enab | 8 | 0.0 |
| white_cheese | 8 | None |
| white_rice | 4 | None |
| yogurt | 8 | 0.0 |

## 3. What would actually move the number

1. 40-60 real photos per dish taken on the phones the app runs on (angle, lighting, plate).
2. Freeze the first block of the network and train only the head for the first rounds.
3. Report on a per-dish holdout that never enters model selection.
4. Re-check CLIP against the same holdout, so the two approaches are compared fairly.

## 4. Barcode lookup (Open Food Facts)

Live probe while building this (December 2026):

- International brands sold in Egypt are present and complete: Coca-Cola 330 ml (44 kcal/100 ml),
  Nutella (539), Prince biscuits (467).
- Every 622-prefix (Egypt) barcode tried was absent. Egyptian own-brands and local
  products are the known gap in Open Food Facts.
- The product endpoint needs no API key. The **search** endpoint now answers with a
  login page, so only direct barcode lookups are used.
- The service reports `not_found` with a "type the numbers from the pack" message rather
  than guessing, and caches successful lookups for 30 days.

Real coverage has to be measured against packs the team owns: scan 20 products from a
local supermarket and count the misses. That number belongs in this file, and it is not
invented here.
