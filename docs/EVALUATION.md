# Evaluation

Honest numbers only. Where a result is weak, the text says so.

## 1. Dish recognition, zero-shot CLIP (the shipped default)

CLIP ViT-B/32 with prompt ensembling, no training data at all. Tested on 10 web photos
one per dish, hand-checked:

- top-1 90%, top-3 100%, ECE 0.211.
- Raw file: `data/eval_report.json`.

The text side of the matching is English-only. Earlier the label vector for each dish
was the average of English and Arabic prompts; CLIP's text encoder is English-trained,
so the Arabic prompts sat near the middle of the space and pulled every dish toward it.
That flattened the scores: a clear koshari plate scored 0.19 instead of 0.86, and
calibration error was 0.347. Removing the Arabic prompts (the Arabic names remain in the
catalog for display) roughly doubled confidence on correct answers and cut ECE to 0.211.
The one miss left is `koshari1.jpg`, an atypical plate (foil tray, pasta ring, chickpeas,
no visible rice); it now ranks below a dessert, so the service asks instead of guessing.
Re-weighting the Arabic prompts at 0.25 recovered that image but let a non-food photo
through, which is the worse error, so it was not kept.

That set is small and the photos are clean, so treat 90% as an upper bound on well-lit web
images, not as the app's real accuracy on phone photos of half-eaten plates. The service
compensates with the `unsure` / `ambiguous` / `not_food` statuses and a confidence
threshold (0.35) so a weak guess is shown as a question, not as an answer.

## 2. Trained classifier (weak, not the default)

`scripts/train_food_classifier.py` fine-tunes MobileNetV3-Small on photos collected by
`scripts/fetch_photos.py` from Wikimedia Commons; licence, artist and source page are
recorded per file in `data/food_photos/manifest.csv`.

- 303 photos, 39 dish classes, **mean 7.8 photos per class** (range 4-10).
- Split: 213 train / 45 validation / **45 held-out test**, seed 7. Validation picks the
  checkpoint; the test split is scored once and never used for selection.
- Checkpoint `models/food/food_model.pt` (6 MB) is committed so the team can reproduce the
  run. It is **not** wired in as the default backend.

### Does phone-photo augmentation help?

The question that matters: real Egyptian photos are a plate on a table, warm indoor light,
off-centre, half-eaten. The augmentation added for that (`--augment`) does brightness,
contrast, saturation and hue jitter, a warm/cool channel shift, random rotation, shear,
translation, perspective, Gaussian and directional motion blur, aggressive random crops,
and a "plate small and off-centre in frame" transform.

Same split for every run, 160 px, batch 32. Test set = 45 images, so **one image is 2.2
points** and every difference below is a handful of images.

| run | top-1 | top-3 | ECE |
| --- | --- | --- | --- |
| baseline, 10 epochs, seed 7 | 0.178 | 0.400 | 0.043 |
| baseline, 30 epochs, seed 7 | 0.267 | 0.422 | 0.090 |
| baseline, 30 epochs, seed 11 | 0.222 | 0.422 | 0.175 |
| augmented, 10 epochs, seed 7 | 0.111 | 0.267 | 0.020 |
| augmented, 30 epochs, seed 7 | 0.311 | 0.467 | 0.075 |
| augmented, 30 epochs, seed 11 | 0.178 | 0.467 | 0.186 |

Readings:

- Augmentation is not free. At 10 epochs it underfits badly (0.111) because each epoch now
  shows a harder, more varied image. It needs roughly 3x the epochs to reach the baseline.
- At equal epochs (30) augmentation does **not** beat the baseline on top-1: mean 0.245 for
  both (0.311/0.178 augmented vs 0.267/0.222 baseline across two seeds). The seed-to-seed
  spread (0.178 to 0.311) is larger than the difference between the two methods.
- The one consistent signal: **top-3 improves with augmentation in both seeds**, 0.467 vs
  0.422. That is the number the product actually uses, because the app shows three
  candidates and asks the user to confirm when it is unsure. It is still only two images.

Verdict: augmentation is worth keeping in the pipeline as the default training mode - it
costs only epochs and it makes the top-3 list better - but it does not turn this dataset
into a usable model. Nothing here is shippable as the primary recogniser, and the honest
answer is that the gap closes with real photos, not with more transforms.

### Per-dish counts (photos per class, all used across the splits)

| dish | photos |
| --- | --- |
| baladi_bread | 8 |
| bamia | 10 |
| banana | 8 |
| basbousa | 10 |
| besara | 4 |
| burger | 8 |
| dates | 8 |
| eggs | 6 |
| fattah | 6 |
| feteer | 8 |
| fries | 8 |
| fruit_salad | 8 |
| ful_medames | 10 |
| green_salad | 8 |
| grilled_chicken | 4 |
| grilled_fish | 8 |
| hawawshi | 10 |
| kebda | 5 |
| kofta | 4 |
| koshari | 10 |
| kunafa | 10 |
| lentil_soup | 4 |
| macarona_bechamel | 4 |
| mahalabia | 8 |
| mahshi_kousa | 10 |
| molokhia | 10 |
| nuts | 8 |
| pasta | 8 |
| pizza | 8 |
| shakshuka | 10 |
| shawarma | 8 |
| soft_drink | 8 |
| taameya | 10 |
| tea_sugar | 8 |
| umm_ali | 10 |
| waraq_enab | 8 |
| white_cheese | 8 |
| white_rice | 4 |
| yogurt | 8 |

## 3. What would actually move the number

1. 40-60 real photos per dish taken on the phones the app runs on (angle, lighting, plate).
2. Keep the three-way split: the test set never enters model selection.
3. Freeze the first block of the network and train only the head for the first rounds.
4. Re-run CLIP zero-shot on the same held-out test set, so the two approaches are compared
   on identical images rather than on ten tidy web photos.

## 4. Barcode lookup (Open Food Facts)

Live probe while building this (December 2026):

- International brands sold in Egypt are present and complete: Coca-Cola 330 ml (44 kcal/100 ml),
  Nutella (539), Prince biscuits (467).
- Every 622-prefix (Egypt) barcode tried was absent. Egyptian own-brands and local products
  are the known gap in Open Food Facts.
- The product endpoint needs no API key. The **search** endpoint now answers with a login
  page, so only direct barcode lookups are used.
- The service reports `not_found` with a "type the numbers from the pack" message rather
  than guessing, and caches successful lookups for 30 days.

Real coverage has to be measured against packs the team owns: scan 20 products from a local
supermarket and count the misses. That number belongs in this file, and it is not invented
here.
