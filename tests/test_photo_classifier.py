import pytest

from intake import shelf_life
from intake.photo_classifier import (
    CATEGORY_PHRASES,
    DIET_PHRASES,
    FOOD_PHRASES,
    SIZE_KG,
    SIZE_PHRASES,
    Suggestion,
    suggest,
)
from intake.text_parser import Detail


def favouring(category, diet, size="medium", margin=10.0, food=True):
    """A stand-in for CLIP that scores the named phrases above the rest. size=None favours none."""
    favoured = {
        CATEGORY_PHRASES[category], DIET_PHRASES[diet], SIZE_PHRASES.get(size),
        FOOD_PHRASES["food" if food else "not_food"],
    }
    return lambda image, phrases: [margin if p in favoured else 0.0 for p in phrases]


def test_a_clear_photo_suggests_its_category_and_diet():
    got = suggest(b"photo", favouring("bread", "veg"))
    assert (got.category, got.diet) == ("bread", "veg")
    assert got.category_confidence > 0.99 and got.diet_confidence > 0.99
    assert not got.needs_review


def test_a_photo_fills_only_what_it_is_sure_of_and_never_veg():
    veg = suggest(b"photo", favouring("bread", "veg"))
    assert veg.category_detail == Detail("bread")
    assert veg.diet_detail == Detail(guess="veg")  # never filled, however sure
    meat = suggest(b"photo", favouring("cooked_meal", "non_veg"))
    assert meat.diet_detail == Detail("non_veg")
    maybe_meat = suggest(b"photo", favouring("bread", "non_veg", margin=0.1))
    assert maybe_meat.diet_detail == Detail(guess="non_veg")
    toss_up = suggest(b"photo", lambda image, phrases: [0.0] * len(phrases))
    assert toss_up.category_detail == Detail(guess="cooked_meal")


def test_a_toss_up_goes_to_a_person():
    got = suggest(b"photo", lambda image, phrases: [0.0] * len(phrases))
    assert got.needs_review


def test_one_unsure_answer_is_enough_to_ask_a_person():
    only_meat = DIET_PHRASES["non_veg"]  # the diet is certain, the category is a toss-up
    got = suggest(b"photo", lambda image, phrases: [10.0 if p == only_meat else 0.0 for p in phrases])
    assert got.diet_confidence > 0.99 and got.needs_review


def test_a_photo_is_scored_in_one_model_call():
    calls = []

    def counting(image, phrases):
        calls.append(len(phrases))
        return [0.0] * len(phrases)

    suggest(b"photo", counting)
    assert len(calls) == 1  # the image is read once, however many questions are asked


def test_a_scorer_that_returns_the_wrong_count_is_refused():
    with pytest.raises(ValueError):
        suggest(b"photo", lambda image, phrases: [1.0])


def test_every_category_has_a_phrase():
    assert set(CATEGORY_PHRASES) == set(shelf_life.CATEGORIES)


def test_a_clear_photo_also_guesses_a_size_with_its_kg_range():
    got = suggest(b"photo", favouring("bread", "veg", size="small"))
    assert got.size == "small" and got.size_confidence > 0.99
    assert got.kg_range == SIZE_KG["small"]


def test_every_size_has_a_phrase_and_a_range():
    assert set(SIZE_PHRASES) == set(SIZE_KG)
    assert all(low < high for low, high in SIZE_KG.values())


@pytest.mark.parametrize("confidence, sure", [(0.7, False), (0.8, True)])
def test_one_line_decides_between_filling_the_form_and_asking_for_a_check(confidence, sure):
    got = Suggestion("bread", "non_veg", "small", confidence, confidence, 0.9)

    assert got.needs_review is not sure
    assert (got.category_detail.value == "bread") is sure  # it never fills and says "not sure"
    assert (got.diet_detail.value == "non_veg") is sure
    assert got.category_detail.guess == (None if sure else "bread")


def test_a_photo_that_does_not_look_like_food_fills_nothing_and_asks_for_a_check():
    got = suggest(b"photo", favouring("bread", "non_veg", food=False))

    assert not got.looks_like_food and got.needs_review
    assert got.category_detail == Detail(guess="bread")  # a guess to show, never filled
    assert got.diet_detail == Detail(guess="non_veg")
