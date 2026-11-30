"""AI-1: a photo suggests a category and a diet (requirement FR-4).

The model only suggests. A person confirms every field, and a suggestion that is not
confident is marked for review. The tier is never chosen here (FR-24), and the photo is only
read, never saved (NFR-5).

`Scorer` is the CLIP call: it takes the photo bytes and some phrases and returns one
similarity score per phrase, as CLIP logits (cosine similarity times its scale of about 100).
Raw cosines would make every answer look unsure. `intake.clip_scorer` is the real one; tests
use a stand-in.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from intake.text_parser import Detail

# Placeholders: the phrases and the threshold are unverified until scored on the hand-labelled
# photo set (plan.md, Phase 6).
CATEGORY_PHRASES = {
    "cooked_meal": "a photo of a cooked meal of rice, curry or biryani",
    "gravy_dairy": "a photo of dal, gravy, curd or milk",
    "cut_fruit": "a photo of cut fruit",
    "bread": "a photo of bread, rotis or chapatis",
    "produce": "a photo of raw vegetables or whole fruit",
    "scraps": "a photo of plate scraps and leftover waste",
}
# CLIP ignores negation: "no meat" pulled meat dishes towards veg, so the veg phrase names no meat.
DIET_PHRASES = {
    "veg": "a photo of a vegetarian dish",
    "non_veg": "a photo of a chicken, mutton, fish or egg dish",
}
# A photo cannot measure food: this is only a rough size, to catch a typed quantity that is far
# off. The kg ranges are placeholders; they overlap, so a quantity near an edge is not flagged.
SIZE_PHRASES = {
    "small": "a photo of a single plate or a small bowl of food",
    "medium": "a photo of several plates or a tray of food",
    "large": "a photo of a big pot, a heap or many trays of food",
}
SIZE_KG = {"small": (0.4, 3), "medium": (2, 30), "large": (20, math.inf)}
CONFIDENCE = 0.6

Scorer = Callable[[bytes, list[str]], list[float]]


@dataclass(frozen=True)
class Suggestion:
    category: str
    diet: str
    size: str
    category_confidence: float
    diet_confidence: float
    size_confidence: float

    @property
    def needs_review(self) -> bool:
        return min(self.category_confidence, self.diet_confidence) < CONFIDENCE

    @property
    def category_detail(self) -> Detail:
        """Filled into the form only when sure; otherwise a guess to show."""
        if self.category_confidence >= CONFIDENCE:
            return Detail(self.category)
        return Detail(guess=self.category)

    @property
    def diet_detail(self) -> Detail:
        """Only non-veg is ever filled, and only when sure: veg is always the person's choice."""
        if self.diet == "non_veg" and self.diet_confidence >= CONFIDENCE:
            return Detail(self.diet)
        return Detail(guess=self.diet)

    @property
    def kg_range(self) -> tuple[float, float]:
        return SIZE_KG[self.size]


def _pick(image: bytes, scorer: Scorer, phrases: dict[str, str]) -> tuple[str, float]:
    scores = scorer(image, list(phrases.values()))
    if len(scores) != len(phrases):
        raise ValueError(f"expected {len(phrases)} scores, got {len(scores)}")
    top = max(scores)
    odds = [math.exp(score - top) for score in scores]  # softmax, shifted so it cannot overflow
    return list(phrases)[scores.index(top)], 1 / sum(odds)


def suggest(image: bytes, scorer: Scorer) -> Suggestion:
    category, category_confidence = _pick(image, scorer, CATEGORY_PHRASES)
    diet, diet_confidence = _pick(image, scorer, DIET_PHRASES)
    size, size_confidence = _pick(image, scorer, SIZE_PHRASES)
    return Suggestion(
        category, diet, size, category_confidence, diet_confidence, size_confidence
    )
