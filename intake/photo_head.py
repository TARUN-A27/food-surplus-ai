"""A small classifier trained on CLIP's features, to use in place of the hand-written phrases.

`intake.train_photos` learns it from labelled photos and saves it as JSON: numbers only, nothing
that can run code. `head_scorer` then answers the same questions `suggest` asks, so the rest of
the app does not change. Size has no training photos, so the zero-shot model still answers it.
"""

import json
import warnings
from dataclasses import dataclass
from pathlib import Path

from intake import model_client
from intake.clip_scorer import MODEL, clip_scores, image_features
from intake.photo_classifier import CATEGORY_PHRASES, DIET_PHRASES, FOOD_PHRASES, Scorer

SCALE = 10.0  # training sees each unit vector times this; saved weights have it folded in
DEFAULT_PATH = Path(__file__).with_name("photo_head.json")
QUESTIONS = {"category": CATEGORY_PHRASES, "diet": DIET_PHRASES, "food": FOOD_PHRASES}


@dataclass(frozen=True)
class Head:
    classes: tuple[str, ...]
    weights: list[list[float]]  # one row of numbers per class
    bias: list[float]


def logits(head: Head, vector: list[float]) -> dict[str, float]:
    return {
        name: sum(w * x for w, x in zip(row, vector)) + bias
        for name, row, bias in zip(head.classes, head.weights, head.bias)
    }


def save(heads: dict[str, Head], path: Path = DEFAULT_PATH) -> None:
    body = {q: {"classes": list(h.classes), "weights": h.weights, "bias": h.bias} for q, h in heads.items()}
    path.write_text(json.dumps({"clip_model": MODEL, "heads": body}), encoding="utf-8")


def load(path: Path | str = DEFAULT_PATH) -> dict[str, Head]:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["clip_model"] != MODEL:  # the vectors of one CLIP model mean nothing to another
        raise ValueError(f"{path.name} was trained on {data['clip_model']}, not {MODEL}")
    return {
        q: Head(tuple(h["classes"]), h["weights"], h["bias"]) for q, h in data["heads"].items()
    }


def photo_scorer(path: Path | str = DEFAULT_PATH) -> Scorer:
    """What the app scores photos with: the trained head if there is one, else the zero-shot model.

    With a model server configured, the server scores them, with its own copy of the same choice.
    """
    if model_client.configured():
        return model_client.photo_scores
    path = Path(path)
    if not path.exists():
        return clip_scores
    try:
        return head_scorer(path)
    except (ValueError, KeyError, OSError) as error:  # a bad head must not take the app down
        warnings.warn(f"{path.name} is not used: {error}")
        return clip_scores


def head_scorer(path: Path | str = DEFAULT_PATH) -> Scorer:
    """A Scorer for `suggest`: the trained head answers what it learned, the model the rest."""
    heads = load(path)
    lookup = {
        phrase: (question, name)
        for question, phrases in QUESTIONS.items() if question in heads
        for name, phrase in phrases.items()
    }

    def scorer(image: bytes, phrases: list[str]) -> list[float]:
        rest = [p for p in phrases if p not in lookup]
        zero_shot = dict(zip(rest, clip_scores(image, rest))) if rest else {}
        vector = image_features(image)
        scored = {q: logits(h, vector) for q, h in heads.items()}
        return [scored[lookup[p][0]][lookup[p][1]] if p in lookup else zero_shot[p] for p in phrases]

    return scorer
