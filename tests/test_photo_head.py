import pytest

from intake import photo_head
from intake.photo_classifier import SIZE_PHRASES, suggest
from intake.photo_head import Head, head_scorer, load, logits, save

CATEGORIES = ("cooked_meal", "gravy_dairy", "cut_fruit", "bread", "produce", "scraps")


def toy_heads():
    """Three numbers per photo: the first says bread, the second non-veg, the third food."""
    zero = [0.0, 0.0, 0.0]
    return {
        "category": Head(CATEGORIES, [[10.0, 0.0, 0.0] if c == "bread" else zero for c in CATEGORIES], [0.0] * 6),
        "diet": Head(("veg", "non_veg"), [zero, [0.0, 10.0, 0.0]], [0.0, 0.0]),
        "food": Head(("food", "not_food"), [[0.0, 0.0, 10.0], zero], [0.0, 0.0]),
    }


def test_a_head_gives_one_score_per_class():
    head = toy_heads()["diet"]
    assert logits(head, [0.0, 1.0, 0.0]) == {"veg": 0.0, "non_veg": 10.0}


def test_a_saved_head_loads_back_the_same(tmp_path):
    path = tmp_path / "head.json"
    save(toy_heads(), path)
    assert load(path) == toy_heads()
    assert load(str(path)) == toy_heads()  # a plain path string works too


def test_the_scorer_answers_for_the_head_and_leaves_the_size_to_the_model(tmp_path, monkeypatch):
    path = tmp_path / "head.json"
    save(toy_heads(), path)
    monkeypatch.setattr(photo_head, "image_features", lambda image: [1.0, 0.0, 1.0])
    monkeypatch.setattr(
        photo_head, "clip_scores",
        lambda image, phrases: [10.0 if p == SIZE_PHRASES["small"] else 0.0 for p in phrases],
    )
    got = suggest(b"photo", head_scorer(path))

    assert got.category == "bread" and got.category_confidence > 0.99
    assert got.looks_like_food
    assert got.size == "small"  # the head does not cover size, so the zero-shot model answers it


def test_a_head_saved_for_another_model_is_refused(tmp_path):
    path = tmp_path / "head.json"
    path.write_text('{"clip_model": "some/other-model", "heads": {}}')
    with pytest.raises(ValueError, match="other-model"):
        load(path)


def test_without_a_trained_head_the_zero_shot_phrases_answer(tmp_path):
    assert photo_head.photo_scorer(tmp_path / "none.json") is photo_head.clip_scores


def test_with_a_trained_head_it_answers_instead(tmp_path):
    path = tmp_path / "head.json"
    save(toy_heads(), path)
    assert photo_head.photo_scorer(path) is not photo_head.clip_scores


def test_a_head_that_cannot_be_used_falls_back_and_says_so(tmp_path):
    path = tmp_path / "head.json"
    path.write_text('{"clip_model": "some/other-model", "heads": {}}')
    with pytest.warns(UserWarning, match="other-model"):
        assert photo_head.photo_scorer(path) is photo_head.clip_scores
