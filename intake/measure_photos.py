"""Score the photo classifier on hand-labelled photos (plan.md, Phase 6).

    uv run --extra photo python -m intake.measure_photos [data/photos/labels.csv] [--split tune|test]

--split scores only one half (see `select`): tune the phrases on `tune`, then score `test` once
and report that number. A number from photos used to tune is not a measurement.

labels.csv sits next to the photos, one row per photo:

    file,category,diet,kg
    bread/roti1.jpg,bread,veg,2.5

`file` is relative to the CSV. `category` is one of the shelf-life categories and `diet` is veg
or non_veg. `kg` is how much food is really in the photo and is optional; it scores the size
ranges. Photos are of food only and stay on this computer: data/photos/ is not in git.
"""

import csv
import math
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from intake.clip_scorer import clip_scores
from intake.photo_classifier import (
    CATEGORY_PHRASES,
    CONFIDENCE,
    DIET_PHRASES,
    REVIEW_BELOW,
    Scorer,
    Suggestion,
    suggest,
)

TARGET = 50  # plan.md: about 50 hand-labelled photos
NOT_FOOD = "not_food"  # a category for photos that are not food, to score the not-food check
DEFAULT_LABELS = "data/photos/labels.csv"


@dataclass(frozen=True)
class Photo:
    file: Path
    category: str
    diet: str
    kg: float | None


def _photo(folder: Path, row: dict) -> Photo:
    name, category, diet, kg = (
        (row.get(column) or "").strip() for column in ("file", "category", "diet", "kg")
    )
    if not (folder / name).is_file():
        raise ValueError(f"no photo at {name}")
    if category == NOT_FOOD:  # a photo that should be refused: it has no diet or kg
        return Photo(folder / name, NOT_FOOD, "", None)
    if category not in CATEGORY_PHRASES:
        raise ValueError(f"unknown category '{category}'")
    if diet not in DIET_PHRASES:
        raise ValueError(f"unknown diet '{diet}'")
    try:
        number = float(kg) if kg else None
    except ValueError:
        number = math.nan
    if number is not None and not 0 < number < math.inf:
        raise ValueError("kg must be a number above 0")
    return Photo(folder / name, category, diet, number)


def load_labels(path: Path) -> list[Photo]:
    """Read labels.csv, or raise one ValueError naming every bad line."""
    photos, problems = [], []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not {"file", "category", "diet"} <= set(reader.fieldnames or ()):
            raise ValueError(f"{path.name}: needs the columns file, category, diet (kg is optional)")
        for row in reader:
            try:
                photos.append(_photo(path.parent, row))
            except ValueError as error:
                problems.append(f"{path.name} line {reader.line_num}: {error}")
    if problems:
        raise ValueError("\n".join(problems))
    if not photos:
        raise ValueError(f"{path.name} has no photos")
    return photos


def measure(photos: list[Photo], scorer: Scorer) -> tuple[list[tuple[Photo, Suggestion]], list[str]]:
    """Score every photo. A file that cannot be read is listed, not fatal."""
    scored, unreadable = [], []
    for photo in photos:
        try:
            scored.append((photo, suggest(photo.file.read_bytes(), scorer)))
        except ValueError as error:
            unreadable.append(f"{photo.file.name}: {error}")
    return scored, unreadable


def select(photos: list[Photo], split: str) -> list[Photo]:
    """Half the photos, so tuning and testing never share one. Within each category and diet,
    sorted by file name, 'tune' takes the first half (rounded up) and 'test' takes the rest."""
    groups: dict[tuple[str, str], list[Photo]] = {}
    for photo in sorted(photos, key=lambda p: p.file.name):
        groups.setdefault((photo.category, photo.diet), []).append(photo)
    chosen = []
    for group in groups.values():
        cut = (len(group) + 1) // 2
        chosen += group[:cut] if split == "tune" else group[cut:]
    return chosen


def _share(count: int, total: int) -> str:
    return f"{count} of {total} ({count / total:.0%})"


def _food_lines(scored: list[tuple[Photo, Suggestion]]) -> list[str]:
    n = len(scored)
    right_category = [photo.category == guess.category for photo, guess in scored]
    right_diet = [photo.diet == guess.diet for photo, guess in scored]
    flagged = [guess.needs_review for _, guess in scored]
    quiet_misses = [
        not (category and diet) and not review
        for category, diet, review in zip(right_category, right_diet, flagged)
    ]
    lines = [
        f"Category top-1 accuracy: {_share(sum(right_category), n)}",
        f"Diet accuracy: {_share(sum(right_diet), n)}",
        f"Flagged for review (confidence under {REVIEW_BELOW:.0%}): {_share(sum(flagged), n)}",
        f"Wrong and not flagged: {_share(sum(quiet_misses), n)}",
        "By category:",
    ]
    for category in sorted({photo.category for photo, _ in scored}):
        seen = [ok for (photo, _), ok in zip(scored, right_category) if photo.category == category]
        lines.append(f"  {category}: {sum(seen)} of {len(seen)}")
    mixups = Counter(
        (photo.category, guess.category)
        for (photo, guess), ok in zip(scored, right_category)
        if not ok
    )
    if mixups:
        lines.append("Category mix-ups (true -> guessed):")
        lines += [f"  {a} -> {b}: {count}" for (a, b), count in mixups.most_common()]
    wrong = []
    for (photo, guess), quiet in zip(scored, quiet_misses):
        parts = []
        if photo.category != guess.category:
            parts.append(
                f"category {photo.category} -> {guess.category} ({guess.category_confidence:.0%})"
            )
        if photo.diet != guess.diet:
            parts.append(f"diet {photo.diet} -> {guess.diet} ({guess.diet_confidence:.0%})")
        if parts:
            wrong.append(f"  {photo.file.name}: {', '.join(parts)}" + (" [not flagged]" if quiet else ""))
    if wrong:
        lines += ["Wrong photos:", *wrong]
    sized = [(photo, guess) for photo, guess in scored if photo.kg is not None]
    clear = [(p, g) for p, g in sized if g.size_confidence >= CONFIDENCE]
    if sized:
        fits = sum(g.kg_range[0] <= p.kg <= g.kg_range[1] for p, g in clear)
        unsure = len(sized) - len(clear)
        lines.append(
            f"Size: the true kg fits the guessed range for {fits} of {len(clear)} photos with a kg"
            + (f" ({unsure} more had an unsure size guess and say nothing)" if unsure else "")
        )
    else:
        lines.append("Size: no photo has a kg, so the size ranges are not scored.")
    return lines


def report(everything: list[tuple[Photo, Suggestion]], unreadable: list[str]) -> str:
    if not everything:
        return "No photo could be scored.\n" + "\n".join(unreadable)
    food = [(p, g) for p, g in everything if p.category != NOT_FOOD]
    not_food = [(p, g) for p, g in everything if p.category == NOT_FOOD]
    lines = [f"Photos scored: {len(everything)}" + (f", {len(unreadable)} unreadable" if unreadable else "")]
    lines += [f"  {problem}" for problem in unreadable]
    if len(food) < TARGET:
        lines.append(f"Fewer than the {TARGET} food photos the plan asks for, so read these as rough.")
    if food:
        lines += _food_lines(food)
        false_alarms = [(p, g) for p, g in food if not g.looks_like_food]
        lines.append(f"Food photos wrongly called not food: {_share(len(false_alarms), len(food))}")
        lines += [f"  {p.file.name} ({g.food_confidence:.0%} food)" for p, g in false_alarms]
    if not_food:
        caught = [(p, g) for p, g in not_food if not g.looks_like_food]
        lines.append(f"Not food caught: {_share(len(caught), len(not_food))}")
        lines += [
            f"  missed {p.file.name} ({g.food_confidence:.0%} food)"
            for p, g in not_food
            if g.looks_like_food
        ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    split = head = None
    if "--head" in args:
        at = args.index("--head")
        head = args[at + 1] if at + 1 < len(args) else sys.exit("--head takes a path")
        del args[at : at + 2]
    if "--split" in args:
        at = args.index("--split")
        split = args[at + 1] if at + 1 < len(args) else ""
        del args[at : at + 2]
        if split not in ("tune", "test"):
            sys.exit("--split takes tune or test")
    try:
        photos = load_labels(Path(args[0] if args else DEFAULT_LABELS))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    if split:
        photos = select(photos, split)
        print(f"Half: {split} ({len(photos)} photos)")
    scorer = clip_scores
    if head:
        from intake.photo_head import head_scorer

        scorer = head_scorer(Path(head))
        print(f"Scored with the trained head {head}")
    print(report(*measure(photos, scorer)))


if __name__ == "__main__":
    main()
