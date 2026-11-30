import pytest

from intake import shelf_life
from intake.photo_classifier import CATEGORY_PHRASES, DIET_PHRASES, suggest


def favouring(category, diet, margin=10.0):
    """A stand-in for CLIP that scores the two named phrases above the rest."""
    favoured = {CATEGORY_PHRASES[category], DIET_PHRASES[diet]}
    return lambda image, phrases: [margin if p in favoured else 0.0 for p in phrases]


def test_a_clear_photo_suggests_its_category_and_diet():
    got = suggest(b"photo", favouring("bread", "veg"))
    assert (got.category, got.diet) == ("bread", "veg")
    assert got.category_confidence > 0.99 and got.diet_confidence > 0.99
    assert not got.needs_review


def test_a_toss_up_goes_to_a_person():
    got = suggest(b"photo", lambda image, phrases: [0.0] * len(phrases))
    assert got.needs_review


def test_one_unsure_answer_is_enough_to_ask_a_person():
    sure_diet_only = favouring("bread", "non_veg")
    got = suggest(b"photo", lambda image, phrases: (
        sure_diet_only(image, phrases) if len(phrases) == len(DIET_PHRASES) else [0.0] * len(phrases)
    ))
    assert got.diet_confidence > 0.99 and got.needs_review


def test_a_scorer_that_returns_the_wrong_count_is_refused():
    with pytest.raises(ValueError):
        suggest(b"photo", lambda image, phrases: [1.0])


def test_every_category_has_a_phrase():
    assert set(CATEGORY_PHRASES) == set(shelf_life.CATEGORIES)
