"""Pluggable food-recognition backends.

Three backends share one interface, so the API never changes when the model does:

``clip``
    Zero-shot CLIP over the dish catalog. No training data and no dataset needed:
    each dish is turned into text prompts (English and Arabic), the image is
    compared with them, and a set of negative prompts lets the model say
    "this is not a dish". This is the default: it needs no training run, so a
    new dish is a catalog entry rather than a new dataset.

``tflite``
    A trained classifier exported to TFLite, e.g. the team's existing
    ``food_model/final_model.tflite``. Drop it in and set HLAI_TFLITE_MODEL.

``stub``
    Deterministic fake used by tests. Never select it in production: responses
    are labelled ``stub`` so a caller can tell.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from PIL import Image

from app.data.catalog import DATA_DIR, Dish, all_dishes
from app.settings import Settings

log = logging.getLogger(__name__)

REJECT_LABEL = "__reject__"

# Prompts that mean "there is no single dish here". The model scores these next
# to the dishes, so a photo of a cat or an empty table can be rejected instead of
# being forced into the closest dish.
REJECT_PROMPTS = [
    "a photo of an empty plate",
    "a photo of a table",
    "a photo of a room",
    "a photo of a person",
    "a photo of an animal",
    "a screenshot of text",
    "a blurry photo",
    "a photo of a car",
    "a photo of a plant",
    "a photo of a phone",
    "a photo of a menu",
    "a photo of packaged food",
]

TEMPLATES_EN = [
    "a photo of {}",
    "a close-up photo of {}",
    "a plate of {}",
    "home cooked {}",
    "{} on a plate",
    "a bowl of {}",
    "Egyptian {}",
]
# No Arabic templates: CLIP's text encoder was trained on English, so an Arabic
# prompt lands near the middle of the embedding space and drags every dish's
# vector toward it, which flattens the scores. The Arabic name stays in the
# catalog for display.


class BackendUnavailable(RuntimeError):
    """Raised when a backend's dependencies or model files are missing."""


@dataclass(frozen=True)
class Prediction:
    dish_id: str
    score: float


class FoodBackend(Protocol):
    name: str
    model_id: str

    def predict(self, image: Image.Image, top_k: int = 5) -> list[Prediction]: ...

    def info(self) -> dict: ...


def _prompts_for(dish: Dish) -> list[str]:
    prompts = [t.format(dish.prompt_en) for t in TEMPLATES_EN]
    prompts += [t.format(dish.name_en) for t in ("a photo of {}", "{} on a plate", "a bowl of {}")]
    return prompts


class ClipBackend:
    """Zero-shot dish recognition with CLIP. No labelled training data required."""

    name = "clip"

    def __init__(self, model_name: str) -> None:
        try:
            import torch
            from transformers import CLIPModel, CLIPProcessor
        except ImportError as error:  # pragma: no cover - depends on environment
            raise BackendUnavailable(
                "The clip backend needs torch and transformers. Install them with "
                "`pip install -r requirements-ai.txt`, or set HLAI_FOOD_BACKEND=tflite."
            ) from error

        self._torch = torch
        self.model_id = model_name
        self._lock = threading.Lock()
        self._labels: list[str] = []
        self._text_features = None

        log.info("loading CLIP model %s", model_name)
        self._model = CLIPModel.from_pretrained(model_name)
        self._processor = CLIPProcessor.from_pretrained(model_name)
        self._model.eval()

    def _features(self, output):
        """Return L2-normalised embeddings for both transformers 4.x and 5.x.

        4.x returns a tensor; 5.x returns a model output object. Both are already
        projected into the shared image/text space, so no extra projection here.
        """

        feats = output.pooler_output if hasattr(output, "pooler_output") else output
        return feats / feats.norm(dim=-1, keepdim=True)

    def _ensure_text_features(self):
        if self._text_features is not None:
            return self._text_features
        with self._lock:
            if self._text_features is not None:
                return self._text_features
            prompts: list[str] = []
            owner: list[str] = []
            for dish in all_dishes().values():
                for prompt in _prompts_for(dish):
                    prompts.append(prompt)
                    owner.append(dish.id)
            for prompt in REJECT_PROMPTS:
                prompts.append(prompt)
                owner.append(REJECT_LABEL)

            tokenized = self._processor(text=prompts, return_tensors="pt", padding=True, truncation=True)
            with self._torch.no_grad():
                text_features = self._features(self._model.get_text_features(**tokenized))

            # Average each dish's prompt embeddings into one vector per label.
            # Every prompt is English: the Arabic ones put the dish vector near the
            # middle of the space and flattened the scores (koshari 0.19 instead of
            # 0.80 on the same plate).
            grouped: dict[str, list[int]] = {}
            for index, dish_id in enumerate(owner):
                grouped.setdefault(dish_id, []).append(index)
            vectors = []
            labels = []
            for dish_id, indices in grouped.items():
                stacked = text_features[indices].mean(dim=0)
                vectors.append(stacked / stacked.norm())
                labels.append(dish_id)
            self._labels = labels
            self._text_features = self._torch.stack(vectors)
            log.info("built %d label embeddings from %d prompts", len(labels), len(prompts))
            return self._text_features

    def warmup(self) -> None:
        """Build the label embeddings now instead of on the first photo (~3 s on CPU)."""

        self._ensure_text_features()

    def predict(self, image: Image.Image, top_k: int = 5) -> list[Prediction]:
        text_features = self._ensure_text_features()
        inputs = self._processor(images=image.convert("RGB"), return_tensors="pt")
        with self._torch.no_grad():
            image_features = self._features(self._model.get_image_features(**inputs))
            logits = (100.0 * image_features @ text_features.T).softmax(dim=-1)[0]
        order = self._torch.argsort(logits, descending=True)
        return [
            Prediction(dish_id=self._labels[int(i)], score=float(logits[int(i)]))
            for i in order[: max(top_k, 1)]
        ]

    def info(self) -> dict:
        return {
            "backend": self.name,
            "model_id": self.model_id,
            "labels": len(self._labels) or len(all_dishes()) + 1,
            "method": "zero-shot image-text matching, no training data",
        }


class TfliteBackend:
    """A trained image classifier exported to TFLite (drop-in for the team's model)."""

    name = "tflite"

    def __init__(self, model_path: str, labels_path: str) -> None:
        if not model_path or not labels_path:
            raise BackendUnavailable(
                "The tflite backend needs HLAI_TFLITE_MODEL and HLAI_TFLITE_LABELS pointing at "
                "the .tflite file and its labels file."
            )
        try:
            from ai_edge_litert.interpreter import Interpreter  # type: ignore
        except ImportError:  # pragma: no cover
            try:
                from tflite_runtime.interpreter import Interpreter  # type: ignore
            except ImportError as error:
                raise BackendUnavailable(
                    "The tflite backend needs `ai-edge-litert` (or tflite-runtime)."
                ) from error

        import numpy as np

        self._np = np
        model = Path(model_path)
        labels_file = Path(labels_path)
        if not model.exists() or not labels_file.exists():
            raise BackendUnavailable(f"Missing tflite model or labels file: {model} / {labels_file}")

        self.model_id = model.name
        self._interpreter = Interpreter(model_path=str(model))
        self._interpreter.allocate_tensors()
        self._input = self._interpreter.get_input_details()[0]
        self._output = self._interpreter.get_output_details()[0]
        raw_labels = [line.strip() for line in labels_file.read_text(encoding="utf-8-sig").splitlines() if line.strip()]

        mapping_path = DATA_DIR / "tflite_label_map.json"
        mapping = json.loads(mapping_path.read_text(encoding="utf-8")) if mapping_path.exists() else {}
        self._labels = [mapping.get(label, label) for label in raw_labels]
        known = set(all_dishes())
        unknown = [label for label in self._labels if label not in known]
        if unknown:
            log.warning("tflite labels with no catalog row: %s", unknown)

    def predict(self, image: Image.Image, top_k: int = 5) -> list[Prediction]:
        np = self._np
        height, width = (int(v) for v in self._input["shape"][1:3])
        resized = image.convert("RGB").resize((width, height), Image.Resampling.BILINEAR)
        array = np.asarray(resized, dtype=np.float32)
        if np.issubdtype(self._input["dtype"], np.integer):
            scale, zero = self._input["quantization"]
            if scale:
                array = np.rint(array / scale + zero)
            info = np.iinfo(self._input["dtype"])
            array = np.clip(array, info.min, info.max)
        else:
            array = array / 127.5 - 1.0
        self._interpreter.set_tensor(self._input["index"], array.astype(self._input["dtype"])[None, ...])
        self._interpreter.invoke()
        scores = self._interpreter.get_tensor(self._output["index"])[0].astype(np.float64)
        if scores.sum() <= 0 or not np.isclose(scores.sum(), 1.0, atol=0.05):
            scores = np.exp(scores - scores.max())
            scores /= scores.sum()
        order = np.argsort(scores)[::-1][: max(top_k, 1)]
        return [Prediction(dish_id=self._labels[int(i)], score=float(scores[int(i)])) for i in order]

    def info(self) -> dict:
        return {"backend": self.name, "model_id": self.model_id, "labels": len(self._labels), "method": "trained classifier"}


class StubBackend:
    """Deterministic stand-in for tests. Never used unless explicitly selected."""

    name = "stub"

    def __init__(self, fixed_dish: str = "koshari") -> None:
        self.model_id = "stub"
        self._fixed = fixed_dish

    def predict(self, image: Image.Image, top_k: int = 5) -> list[Prediction]:
        others = [d for d in all_dishes() if d != self._fixed][: max(top_k - 1, 0)]
        results = [Prediction(self._fixed, 0.82)]
        results += [Prediction(dish_id, 0.06) for dish_id in others]
        return results[: max(top_k, 1)]

    def info(self) -> dict:
        return {"backend": self.name, "model_id": "stub", "labels": len(all_dishes()), "method": "test stub"}


_cache: dict[str, FoodBackend] = {}
_cache_lock = threading.Lock()


def get_backend(settings: Settings) -> FoodBackend:
    key = f"{settings.food_backend}:{settings.clip_model}:{settings.tflite_model}"
    with _cache_lock:
        if key in _cache:
            return _cache[key]
        name = settings.food_backend
        if name == "clip":
            backend: FoodBackend = ClipBackend(settings.clip_model)
        elif name == "tflite":
            backend = TfliteBackend(settings.tflite_model, settings.tflite_labels)
        elif name == "stub":
            backend = StubBackend()
        else:
            raise BackendUnavailable(f"Unknown HLAI_FOOD_BACKEND={name!r}. Use clip, tflite or stub.")
        _cache[key] = backend
        return backend


def reset_backend_cache() -> None:
    """Test helper: forget cached backends."""

    with _cache_lock:
        _cache.clear()
