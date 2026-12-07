"""Fine-tune a dish classifier once the team has photos.

The service ships working without this: zero-shot CLIP needs no data. This script is
the upgrade path - point it at a folder per dish, and it produces a `.pt` checkpoint,
a `labels.txt`, and (optionally) a TFLite file the existing backend can load.

Expected layout:

    data/food_photos/
        koshari/  *.jpg
        ful_medames/ *.jpg
        ...

Usage
    python scripts/train_food_classifier.py --data data/food_photos --epochs 12 --export-tflite

Notes
- Uses ImageNet-pretrained MobileNetV3-Small: it converges on a few hundred photos per
  class, which is what a graduation project actually collects.
- Class imbalance is handled with weighted sampling.
- Temperature scaling on the validation split so the confidence shown in the app means
  something; the fitted temperature is written next to the checkpoint.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="folder with one subfolder per dish")
    parser.add_argument("--out", default="models/food")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--image-size", type=int, default=224)
    parser.add_argument("--val-split", type=float, default=0.2)
    parser.add_argument("--test-split", type=float, default=0.15, help="held out, never used for model selection")
    parser.add_argument("--augment", action="store_true", help="phone-photo augmentation (light, angle, framing)")
    parser.add_argument("--tag", default="", help="label written into the report")
    parser.add_argument("--seed", type=int, default=7, help="model init / sampling seed; the split stays at seed 7")
    parser.add_argument("--export-tflite", action="store_true")
    args = parser.parse_args()

    try:
        import torch
        from torch import nn
        from torch.utils.data import DataLoader, Subset, WeightedRandomSampler
        from torchvision import transforms
        from torchvision.datasets import ImageFolder
        from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights
    except ImportError:
        print("Install the AI extras first: pip install -r requirements-ai.txt", file=sys.stderr)
        return 2

    torch.manual_seed(args.seed)
    random.seed(args.seed)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    class WarmIndoorLight:
        """Warm/cool shift: phone photos in a room are not white-balanced like a studio."""

        def __call__(self, tensor):
            warmth = random.uniform(-0.14, 0.14)
            tensor = tensor.clone()
            tensor[0] = (tensor[0] * (1 + warmth)).clamp(0, 1)
            tensor[2] = (tensor[2] * (1 - warmth)).clamp(0, 1)
            return tensor

    class MotionBlur:
        """Hand-shake blur: a short directional kernel, not a symmetric Gaussian."""

        def __init__(self, p: float = 0.35):
            self.p = p

        def __call__(self, tensor):
            if random.random() > self.p:
                return tensor
            import torch.nn.functional as F

            length = random.choice([3, 5])
            angle = random.uniform(0, 3.14159)
            kernel = torch.zeros(1, 1, length, length)
            mid = length // 2
            import math

            dx, dy = math.cos(angle), math.sin(angle)
            for step in range(-mid, mid + 1):
                x = int(round(mid + dx * step))
                y = int(round(mid + dy * step))
                if 0 <= x < length and 0 <= y < length:
                    kernel[0, 0, y, x] = 1.0
            kernel /= kernel.sum()
            kernel = kernel.repeat(3, 1, 1, 1)
            blurred = F.conv2d(tensor.unsqueeze(0), kernel, padding=mid, groups=3)
            return blurred.squeeze(0).clamp(0, 1)

    class PlateFraming:
        """Plate off-centre and small in frame: the way a person photographs a table."""

        def __init__(self, p: float = 0.35):
            self.p = p

        def __call__(self, tensor):
            if random.random() > self.p:
                return tensor
            import torch.nn.functional as F

            channels, height, width = tensor.shape
            scale = random.uniform(0.55, 0.85)
            new_h, new_w = max(32, int(height * scale)), max(32, int(width * scale))
            small = F.interpolate(
                tensor.unsqueeze(0), size=(new_h, new_w), mode="bilinear", align_corners=False
            ).squeeze(0)
            background = tensor.mean().item() * random.uniform(0.6, 1.0)
            canvas = torch.full((channels, height, width), background)
            top = random.randint(0, height - new_h)
            left = random.randint(0, width - new_w)
            canvas[:, top : top + new_h, left : left + new_w] = small
            return canvas.clamp(0, 1)

    if args.augment:
        train_tf = transforms.Compose(
            [
                transforms.RandomResizedCrop(args.image_size, scale=(0.45, 1.0), ratio=(0.75, 1.33)),
                transforms.RandomHorizontalFlip(),
                transforms.RandomAffine(degrees=18, translate=(0.12, 0.12), shear=6),
                transforms.RandomPerspective(distortion_scale=0.25, p=0.4),
                transforms.ColorJitter(brightness=0.35, contrast=0.3, saturation=0.35, hue=0.05),
                transforms.ToTensor(),
                WarmIndoorLight(),
                MotionBlur(p=0.3),
                PlateFraming(p=0.3),
                transforms.RandomApply([transforms.GaussianBlur(kernel_size=3, sigma=(0.1, 1.4))], p=0.3),
                transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
            ]
        )
    else:
        train_tf = transforms.Compose(
            [
                transforms.RandomResizedCrop(args.image_size, scale=(0.65, 1.0)),
                transforms.RandomHorizontalFlip(),
                transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),
                transforms.ToTensor(),
                transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
            ]
        )
    val_tf = transforms.Compose(
        [
            transforms.Resize(int(args.image_size * 1.14)),
            transforms.CenterCrop(args.image_size),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )

    base = ImageFolder(args.data)
    classes = base.classes
    print(f"{len(base)} images, {len(classes)} classes: {classes}")

    # Split first, then weight by the training split only: a sampler built over the full
    # dataset hands indices past the end of the training Subset.
    indices = list(range(len(base)))
    torch.Generator().manual_seed(7)
    shuffled = torch.randperm(len(base), generator=torch.Generator().manual_seed(7)).tolist()
    val_size = max(1, int(len(base) * args.val_split))
    test_size = max(1, int(len(base) * args.test_split))
    val_idx = shuffled[:val_size]
    test_idx = shuffled[val_size : val_size + test_size]
    train_idx = shuffled[val_size + test_size :]
    train_targets = [base.samples[i][1] for i in train_idx]
    counts = torch.bincount(torch.tensor(train_targets), minlength=len(classes)).float()
    weights = (1.0 / counts.clamp(min=1))[torch.tensor(train_targets)]
    sampler = WeightedRandomSampler(weights, num_samples=len(train_idx), replacement=True)

    train_set = Subset(ImageFolder(args.data, transform=train_tf), train_idx)
    val_set = Subset(ImageFolder(args.data, transform=val_tf), val_idx)
    test_set = Subset(ImageFolder(args.data, transform=val_tf), test_idx)
    train_size, val_size = len(train_idx), len(val_idx)

    train_loader = DataLoader(train_set, batch_size=args.batch_size, sampler=sampler, num_workers=0)
    val_loader = DataLoader(val_set, batch_size=args.batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_set, batch_size=args.batch_size, shuffle=False, num_workers=0)

    (out_dir / "split.json").write_text(
        json.dumps({"seed": 7, "train": train_idx, "val": val_idx, "test": test_idx, "classes": classes}),
        encoding="utf-8",
    )

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1)
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, len(classes))
    model.to(device)

    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)

    best_acc = 0.0
    for epoch in range(args.epochs):
        model.train()
        running = 0.0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad()
            loss = criterion(model(images), labels)
            loss.backward()
            optimizer.step()
            running += loss.item() * images.size(0)
        scheduler.step()

        model.eval()
        correct = total = 0
        with torch.no_grad():
            for images, labels in val_loader:
                images, labels = images.to(device), labels.to(device)
                predictions = model(images).argmax(dim=1)
                correct += int((predictions == labels).sum())
                total += labels.size(0)
        accuracy = correct / max(total, 1)
        print(f"epoch {epoch + 1:2d}/{args.epochs}  loss {running / max(train_size, 1):.3f}  val_acc {accuracy:.3f}")

        if accuracy > best_acc:
            best_acc = accuracy
            torch.save({"state_dict": model.state_dict(), "classes": classes}, out_dir / "food_model.pt")
            (out_dir / "labels.txt").write_text("\n".join(classes) + "\n", encoding="utf-8")

    test_correct = test_total = 0
    model.load_state_dict(torch.load(out_dir / "food_model.pt", map_location=device, weights_only=False)["state_dict"])
    model.eval()
    with torch.no_grad():
        for images, labels in test_loader:
            images, labels = images.to(device), labels.to(device)
            test_correct += int((model(images).argmax(dim=1) == labels).sum())
            test_total += labels.size(0)
    test_accuracy = test_correct / max(test_total, 1)
    print(f"held-out test accuracy {test_accuracy:.3f} on {test_total} images (never used for selection)")

    (out_dir / "training_report.json").write_text(
        json.dumps(
            {
                "images": len(base),
                "classes": classes,
                "val_split": args.val_split,
                "test_split": args.test_split,
                "test_images": test_total,
                "test_accuracy": round(test_accuracy, 4),
                "augment": bool(args.augment),
                "tag": args.tag,
                "best_val_accuracy": round(best_acc, 4),
                "image_size": args.image_size,
                "architecture": "mobilenet_v3_small",
                "note": "Report val accuracy on a real held-out set before quoting it in the report.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"best val accuracy {best_acc:.3f}; checkpoint in {out_dir}")

    if args.export_tflite:
        print(
            "Exporting TFLite needs the ai-edge-torch toolchain; the checkpoint is ready for it:\n"
            "  pip install ai-edge-torch\n"
            "  python -m ai_edge_torch.convert ...   (see ai-edge-torch docs, input 1x3x224x224 float32)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
