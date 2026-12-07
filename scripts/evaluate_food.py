"""Measure the food recogniser on a labelled image set.

The team has no dataset yet, so this script is the thing that turns "it looks
right" into numbers the report can quote: top-1 and top-3 accuracy, per-class
recall, a confusion matrix, and expected calibration error so the confidence
number on screen means something.

Usage
    python scripts/evaluate_food.py --images data/eval_images --labels data/eval_labels.csv

Labels file: one row per image, ``filename,true_dish_id`` (use ``__reject__`` for a
photo that contains no dish).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from app.data.catalog import get_dish  # noqa: E402
from app.food.backends import REJECT_LABEL, get_backend  # noqa: E402
from app.settings import Settings  # noqa: E402


def expected_calibration_error(pairs: list[tuple[float, int]], bins: int = 5) -> float:
    if not pairs:
        return 0.0
    buckets: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for confidence, correct in pairs:
        index = min(int(confidence * bins), bins - 1)
        buckets[index].append((confidence, correct))
    total = len(pairs)
    error = 0.0
    for rows in buckets.values():
        accuracy = sum(correct for _, correct in rows) / len(rows)
        confidence = sum(conf for conf, _ in rows) / len(rows)
        error += len(rows) / total * abs(accuracy - confidence)
    return round(error, 3)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", default="data/eval_images")
    parser.add_argument("--labels", default="data/eval_labels.csv")
    parser.add_argument("--backend", default=None, help="clip, tflite or stub (default: env setting)")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--out", default="data/eval_report.json")
    args = parser.parse_args()

    settings = Settings(food_backend=args.backend) if args.backend else Settings()
    backend = get_backend(settings)
    images_dir = Path(args.images)
    labels_path = Path(args.labels)
    if not labels_path.exists():
        print(f"Missing labels file {labels_path}. Format: filename,true_dish_id", file=sys.stderr)
        return 2

    rows = list(csv.DictReader(labels_path.open(encoding="utf-8")))
    top1 = topk = 0
    per_class: dict[str, Counter] = defaultdict(Counter)
    calibration: list[tuple[float, int]] = []
    results = []

    for row in rows:
        path = images_dir / row["filename"]
        if not path.exists():
            print(f"skip missing {path}", file=sys.stderr)
            continue
        truth = row["true_dish_id"].strip()
        predictions = backend.predict(Image.open(path).convert("RGB"), top_k=args.top_k)
        predicted = predictions[0].dish_id if predictions else REJECT_LABEL
        labels = [p.dish_id for p in predictions]
        top1 += int(predicted == truth)
        topk += int(truth in labels)
        per_class[truth][predicted] += 1
        calibration.append((predictions[0].score, int(predicted == truth)))
        results.append(
            {
                "filename": row["filename"],
                "truth": truth,
                "predicted": predicted,
                "confidence": round(predictions[0].score, 4),
                "top_k": [{"dish_id": p.dish_id, "score": round(p.score, 4)} for p in predictions],
            }
        )

    total = len(results)
    if total == 0:
        print("No images evaluated.", file=sys.stderr)
        return 1

    report = {
        "backend": backend.info(),
        "images": total,
        "top1_accuracy": round(top1 / total, 3),
        "top{}_accuracy".format(args.top_k): round(topk / total, 3),
        "expected_calibration_error": expected_calibration_error(calibration),
        "per_class": {
            truth: {
                "n": sum(counter.values()),
                "recall": round(counter[truth] / sum(counter.values()), 3),
                "confusions": dict(counter.most_common(3)),
            }
            for truth, counter in sorted(per_class.items())
        },
        "results": results,
    }
    Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"images            : {total}")
    print(f"top-1 accuracy    : {report['top1_accuracy']:.1%}")
    print(f"top-{args.top_k} accuracy    : {report['top{}_accuracy'.format(args.top_k)]:.1%}")
    print(f"calibration error : {report['expected_calibration_error']}")
    for truth, stats in report["per_class"].items():
        name = get_dish(truth).name_en if get_dish(truth) else truth
        print(f"  {name:22s} n={stats['n']:2d} recall={stats['recall']:.2f}")
    print(f"report written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
