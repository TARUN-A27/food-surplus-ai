"""Train a small classifier on CLIP's features from labelled photos (plan.md, Phase 6).

    uv run --extra photo python -m intake.train_photos labels.csv [more labels.csv] [--out path]

CLIP itself stays as it is. Each photo becomes CLIP's vector of 512 numbers, and three logistic
regressions learn from those: the category, the diet, and whether it is food at all. A rare
class counts as much as a common one. The strength of the regularisation is chosen by
cross-validation on the training photos only. It writes intake/photo_head.json (numbers only).
Whether it is any good is answered on photos it never saw: measure_photos --head.
"""

import sys
from collections import Counter
from pathlib import Path

from intake.measure_photos import DEFAULT_LABELS, NOT_FOOD, load_labels
from intake.photo_classifier import CATEGORY_PHRASES, DIET_PHRASES
from intake.photo_head import DEFAULT_PATH, SCALE, Head, logits, save

REGULARISATION = (0.01, 0.1, 1.0, 10.0)  # C, as in a linear probe: smaller is stricter


def fit(vectors: list[list[float]], labels: list[int], classes: tuple[str, ...], c: float) -> Head:
    import torch

    x = torch.tensor(vectors, dtype=torch.float32) * SCALE
    y = torch.tensor(labels)
    counts = torch.bincount(y, minlength=len(classes)).clamp(min=1).float()
    weight = len(y) / (len(classes) * counts)  # a rare class counts as much as a common one
    w = torch.zeros(len(classes), x.shape[1], requires_grad=True)
    b = torch.zeros(len(classes), requires_grad=True)
    optimiser = torch.optim.LBFGS([w, b], max_iter=200, line_search_fn="strong_wolfe")

    def closure():
        optimiser.zero_grad()
        loss = torch.nn.functional.cross_entropy(x @ w.T + b, y, weight=weight)
        loss = loss + (w ** 2).sum() / (2 * c * len(y))
        loss.backward()
        return loss

    optimiser.step(closure)
    return Head(tuple(classes), (w.detach() * SCALE).tolist(), b.detach().tolist())


def _guess(head: Head, vector: list[float]) -> int:
    scores = logits(head, vector)
    return head.classes.index(max(scores, key=scores.get))


def _balanced_accuracy(truth: list[int], guess: list[int]) -> float:
    recalls = [
        sum(g == label for g, t in zip(guess, truth) if t == label) / truth.count(label)
        for label in set(truth)
    ]
    return sum(recalls) / len(recalls)


def cross_validate(vectors, labels, classes, c: float, folds: int = 5) -> float:
    """Mean balanced accuracy over folds, each class dealt out evenly."""
    seen, fold_of = Counter(), []
    for label in labels:
        fold_of.append(seen[label] % folds)
        seen[label] += 1
    scores = []
    for k in range(folds):
        train = [i for i, f in enumerate(fold_of) if f != k]
        test = [i for i, f in enumerate(fold_of) if f == k]
        head = fit([vectors[i] for i in train], [labels[i] for i in train], classes, c)
        scores.append(
            _balanced_accuracy([labels[i] for i in test], [_guess(head, vectors[i]) for i in test])
        )
    return sum(scores) / len(scores)


def best_head(vectors, labels, classes, cs=REGULARISATION, folds: int = 5):
    """The head at the regularisation that cross-validates best; on a tie, the stricter one."""
    score, c = max(((cross_validate(vectors, labels, classes, c, folds), c) for c in cs), key=lambda s: (s[0], -s[1]))
    return fit(vectors, labels, classes, c), c, score


def train(photos, vectors):
    """{question: (head, chosen C, cross-validated balanced accuracy)} for each question."""
    food = [i for i, p in enumerate(photos) if p.category != NOT_FOOD]
    pick = lambda rows: [vectors[i] for i in rows]  # noqa: E731
    category = tuple(CATEGORY_PHRASES)
    diet = tuple(DIET_PHRASES)
    return {
        "category": best_head(pick(food), [category.index(photos[i].category) for i in food], category),
        "diet": best_head(pick(food), [diet.index(photos[i].diet) for i in food], diet),
        "food": best_head(
            vectors, [int(p.category == NOT_FOOD) for p in photos], ("food", "not_food")
        ),
    }


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    out = DEFAULT_PATH
    if "--out" in args:
        at = args.index("--out")
        out = Path(args[at + 1])
        del args[at : at + 2]
    from intake.clip_scorer import image_features

    try:
        photos = [p for path in (args or [DEFAULT_LABELS]) for p in load_labels(Path(path))]
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    kept, vectors = [], []
    for photo in photos:
        try:
            vectors.append(image_features(photo.file.read_bytes()))
            kept.append(photo)
        except ValueError as error:
            print(f"skipped {photo.file.name}: {error}")
    trained = train(kept, vectors)
    save({question: head for question, (head, _, _) in trained.items()}, out)
    print(f"Trained on {len(kept)} photos ({sum(p.category == NOT_FOOD for p in kept)} not food); wrote {out}")
    for question, (_, c, score) in trained.items():
        print(f"  {question}: C={c}, cross-validated balanced accuracy {score:.0%}")


if __name__ == "__main__":
    main()
