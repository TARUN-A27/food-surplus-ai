import random

import pytest

pytest.importorskip("torch")

from intake.photo_head import logits  # noqa: E402
from intake.train_photos import best_head, cross_validate, fit  # noqa: E402


def clusters(per_class=30, classes=3, dim=8, seed=0):
    """Photos as short vectors: each class sits around its own corner, plus noise."""
    noise = random.Random(seed)
    vectors, labels = [], []
    for label in range(classes):
        for _ in range(per_class):
            vectors.append([(3.0 if i == label else 0.0) + noise.gauss(0, 0.6) for i in range(dim)])
            labels.append(label)
    return vectors, labels


def test_the_classifier_learns_separable_classes_and_keeps_them_on_new_points():
    vectors, labels = clusters(seed=0)
    head = fit(vectors, labels, ("a", "b", "c"), c=1.0)
    fresh_vectors, fresh_labels = clusters(seed=1)  # new noise, same classes
    right = 0
    for vector, label in zip(fresh_vectors, fresh_labels):
        scores = logits(head, vector)
        right += max(scores, key=scores.get) == ("a", "b", "c")[label]
    assert right / len(fresh_labels) > 0.95


def test_cross_validation_scores_a_clear_problem_far_above_chance():
    vectors, labels = clusters(per_class=20)
    assert cross_validate(vectors, labels, ("a", "b", "c"), c=1.0, folds=4) > 0.9


def test_a_rare_class_counts_as_much_as_a_common_one():
    # 40 veg against 8 non-veg, with the two apart: balanced accuracy must not hide the rare class
    noise = random.Random(2)
    vectors = [[noise.gauss(0, 0.5), 0.0] for _ in range(40)] + [[3.0 + noise.gauss(0, 0.5), 0.0] for _ in range(8)]
    labels = [0] * 40 + [1] * 8
    head, c, score = best_head(vectors, labels, ("veg", "non_veg"), folds=4)
    assert score > 0.9 and c > 0
