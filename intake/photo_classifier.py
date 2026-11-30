"""AI-1: a photo suggests a category and a diet (requirement FR-4).

The model only suggests. A person confirms every field, and a suggestion that is not
confident is marked for review. The tier is never chosen here (FR-24), and the photo is only
read, never saved (NFR-5).

`Scorer` is the CLIP call: it takes the photo bytes and some phrases and returns one
similarity score per phrase, as CLIP logits (cosine similarity times its scale of about 100).
Raw cosines would make every answer look unsure. The real scorer is `intake.clip_scorer`;
tests use a stand-in.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from intake.text_parser import Detail

# Category phrases and the review line were tuned on one half of the labelled photos and scored
# on the other (plan.md, Phase 6). Each phrase names what tells it from the one it is mixed up
# with: "cut" against "whole", and scraps as waste, peels and mould.
CATEGORY_PHRASES = {
    "cooked_meal": "a photo of a plate of cooked rice or a cooked meal",
    "gravy_dairy": "a photo of a bowl of curry, dal, gravy, curd or yogurt",
    "cut_fruit": "a photo of fruit that has been peeled and cut into slices or pieces",
    "bread": "a photo of bread, rotis, chapatis or naan",
    "produce": "a photo of whole uncut raw vegetables or whole fruit",
    "scraps": "a photo of food waste: peels, rotten or mouldy food and leftovers",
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
# Is it food at all? Both sides are described, since CLIP ignores "not". A photo below FOOD_ABOVE
# fills nothing and says so. Placeholders until scored on non-food photos (plan.md, Phase 6).
FOOD_PHRASES = {
    "food": "a photo of a dish, a meal or food",
    "not_food": "a photo of a person, an animal, a building, a vehicle, an object or scenery",
}
FOOD_ABOVE = 0.5
# One line for "sure": under it a photo fills nothing and asks for a check, over it it fills the
# form (never veg) and does not. 0.6 caught none of the tune half's errors; 0.75 caught most.
REVIEW_BELOW = 0.75
CONFIDENCE = 0.6  # a size guess under this says nothing; the size ranges are not measured

Scorer = Callable[[bytes, list[str]], list[float]]


@dataclass(frozen=True)
class Suggestion:
    category: str
    diet: str
    size: str
    category_confidence: float
    diet_confidence: float
    size_confidence: float
    food_confidence: float = 1.0  # the chance the photo is food at all

    @property
    def looks_like_food(self) -> bool:
        return self.food_confidence >= FOOD_ABOVE

    @property
    def needs_review(self) -> bool:
        if not self.looks_like_food:
            return True
        return min(self.category_confidence, self.diet_confidence) < REVIEW_BELOW

    @property
    def category_detail(self) -> Detail:
        """Filled into the form only when sure; otherwise a guess to show."""
        if self.looks_like_food and self.category_confidence >= REVIEW_BELOW:
            return Detail(self.category)
        return Detail(guess=self.category)

    @property
    def diet_detail(self) -> Detail:
        """Only non-veg is ever filled, and only when sure: veg is always the person's choice."""
        if self.looks_like_food and self.diet == "non_veg" and self.diet_confidence >= REVIEW_BELOW:
            return Detail(self.diet)
        return Detail(guess=self.diet)

    @property
    def kg_range(self) -> tuple[float, float]:
        return SIZE_KG[self.size]


def _pick(scores: list[float], names: list[str]) -> tuple[str, float]:
    top = max(scores)
    odds = [math.exp(score - top) for score in scores]  # softmax, shifted so it cannot overflow
    return names[scores.index(top)], 1 / sum(odds)


def suggest(image: bytes, scorer: Scorer) -> Suggestion:
    questions = (CATEGORY_PHRASES, DIET_PHRASES, SIZE_PHRASES, FOOD_PHRASES)
    # One model call for every question: CLIP scores each phrase on its own, so the answers
    # are the same as asking one question at a time, and the photo is read only once.
    phrases = [phrase for question in questions for phrase in question.values()]
    scores = scorer(image, phrases)
    if len(scores) != len(phrases):
        raise ValueError(f"expected {len(phrases)} scores, got {len(scores)}")
    picks, start = [], 0
    for question in questions:
        picks.append(_pick(scores[start : start + len(question)], list(question)))
        start += len(question)
    (category, category_confidence), (diet, diet_confidence), (size, size_confidence), food = picks
    food_confidence = food[1] if food[0] == "food" else 1 - food[1]
    return Suggestion(
        category, diet, size, category_confidence, diet_confidence, size_confidence,
        food_confidence,
    )
