"""Score the photo classifier on hand-labelled photos (plan.md, Phase 6).

    uv run --extra photo python -m intake.measure_photos [data/photos/labels.csv]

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
    Scorer,
    Suggestion,
    suggest,
)

TARGET = 50  # plan.md: about 50 hand-labelled photos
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


def _share(count: int, total: int) -> str:
    return f"{count} of {total} ({count / total:.0%})"


def report(scored: list[tuple[Photo, Suggestion]], unreadable: list[str]) -> str:
    if not scored:
        return "No photo could be scored.\n" + "\n".join(unreadable)
    n = len(scored)
    right_category = [photo.category == guess.category for photo, guess in scored]
    right_diet = [photo.diet == guess.diet for photo, guess in scored]
    flagged = [guess.needs_review for _, guess in scored]
    quiet_misses = [
        not (category and diet) and not review
        for category, diet, review in zip(right_category, right_diet, flagged)
    ]
    lines = [f"Photos scored: {n}" + (f", {len(unreadable)} unreadable" if unreadable else "")]
    lines += [f"  {problem}" for problem in unreadable]
    if n < TARGET:
        lines.append(f"Fewer than the {TARGET} photos the plan asks for, so read these as rough.")
    lines += [
        f"Category top-1 accuracy: {_share(sum(right_category), n)}",
        f"Diet accuracy: {_share(sum(right_diet), n)}",
        f"Flagged for review (confidence under {CONFIDENCE:.0%}): {_share(sum(flagged), n)}",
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
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    path = Path((argv if argv is not None else sys.argv[1:] or [DEFAULT_LABELS])[0])
    try:
        photos = load_labels(path)
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    print(report(*measure(photos, clip_scores)))


if __name__ == "__main__":
    main()
