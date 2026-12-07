"""Evaluate the trained dish checkpoint on the held-out split.

Reports top-1, top-3, per-class recall, the confusion matrix and expected calibration
error, and writes data/train_eval_report.json. The split is the same seed-7 split the
training script used, so these images were never trained on - but the checkpoint was
picked by the same split, so treat the numbers as slightly optimistic.

    python scripts/evaluate_trained.py --data data/food_photos --checkpoint models/food/food_model.pt
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch
from torch.utils.data import DataLoader, Subset
from torchvision import transforms
from torchvision.datasets import ImageFolder

REPO = Path(__file__).resolve().parent.parent


def ece(pairs, bins: int = 5) -> float:
    if not pairs:
        return 0.0
    total = len(pairs)
    score = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        bucket = [(c, ok) for c, ok in pairs if lo <= c < hi or (b == bins - 1 and c == 1.0)]
        if not bucket:
            continue
        conf = sum(c for c, _ in bucket) / len(bucket)
        acc = sum(ok for _, ok in bucket) / len(bucket)
        score += len(bucket) / total * abs(conf - acc)
    return score


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/food_photos")
    parser.add_argument("--checkpoint", default="models/food/food_model.pt")
    parser.add_argument("--image-size", type=int, default=160)
    parser.add_argument("--split", default="", help="split.json from training: evaluate its held-out test indices")
    parser.add_argument("--out", default="data/train_eval_report.json")
    args = parser.parse_args()

    ckpt = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
    classes = ckpt["classes"]
    from torchvision.models import mobilenet_v3_small

    model = mobilenet_v3_small()
    model.classifier[-1] = torch.nn.Linear(model.classifier[-1].in_features, len(classes))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    tf = transforms.Compose([
        transforms.Resize(int(args.image_size * 1.14)),
        transforms.CenterCrop(args.image_size),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    base = ImageFolder(args.data, transform=tf)
    if args.split:
        import json as _json

        split = _json.loads(Path(args.split).read_text(encoding="utf-8"))
        eval_idx = split["test"]
    else:
        shuffled = torch.randperm(len(base), generator=torch.Generator().manual_seed(7)).tolist()
        eval_idx = shuffled[: max(1, int(len(base) * 0.2))]
    loader = DataLoader(Subset(base, eval_idx), batch_size=32, shuffle=False, num_workers=0)

    top1 = top3 = total = 0
    per_class_hit = {c: [0, 0] for c in classes}
    confusion = {c: {d: 0 for d in classes} for c in classes}
    pairs = []
    with torch.no_grad():
        for images, labels in loader:
            probs = model(images).softmax(dim=1)
            ranked = probs.topk(3, dim=1).indices
            conf, pred = probs.max(dim=1)
            for i, label in enumerate(labels.tolist()):
                total += 1
                name = classes[label]
                per_class_hit[name][1] += 1
                if pred[i].item() == label:
                    top1 += 1
                    per_class_hit[name][0] += 1
                    pairs.append((conf[i].item(), 1))
                else:
                    pairs.append((conf[i].item(), 0))
                if label in ranked[i].tolist():
                    top3 += 1
                confusion[name][classes[pred[i].item()]] += 1

    report = {
        "checkpoint": str(args.checkpoint),
        "images_evaluated": total,
        "classes": len(classes),
        "top1": round(top1 / total, 4),
        "top3": round(top3 / total, 4),
        "ece": round(ece(pairs), 4),
        "per_class_recall": {
            c: (round(h / n, 3) if n else None) for c, (h, n) in per_class_hit.items()
        },
        "per_class_support": {c: n for c, (_, n) in per_class_hit.items()},
        "confusion": {c: {d: v for d, v in row.items() if v} for c, row in confusion.items()},
    }
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"images {total}  classes {len(classes)}  top1 {report['top1']:.3f}  top3 {report['top3']:.3f}  ece {report['ece']:.3f}")
    zeros = [c for c, r in report["per_class_recall"].items() if r == 0]
    print(f"classes with zero recall: {len(zeros)} {zeros}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
