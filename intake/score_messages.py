"""Score text intake on the sample messages, for checking by hand.

Run: uv run python -m intake.score_messages    (FOOD_TEXT_MODEL=off scores the rules alone)
"""

import csv
from pathlib import Path

from intake.text_parser import read_message

MESSAGES = Path(__file__).resolve().parent.parent / "data" / "sample_messages.csv"
DETAILS = ("category", "diet", "quantity")


def rows(path: Path = MESSAGES) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _true(row):
    """What each detail should be; None when the message does not say."""
    amount = (float(row["quantity"]), row["unit"]) if row["quantity"] else None
    return {"category": row["category"] or None, "diet": row["diet"] or None, "quantity": amount}


def _mark(filled, true):
    if filled == true:
        return "right"
    return "empty" if filled is None else "wrong"


def score(rows: list[dict], read=read_message, show=lambda line: None) -> tuple[int, int, int]:
    """(right, left empty, wrong) over the three details of every message."""
    totals = {"right": 0, "empty": 0, "wrong": 0}
    for row in rows:
        reading, true = read(row["message"]), _true(row)
        show(row["message"])
        for name in DETAILS:
            detail = getattr(reading, name)
            mark = _mark(detail.value, true[name])
            totals[mark] += 1
            guess = f" (guess {detail.guess})" if detail.guess else ""
            show(f"  {name:9} {mark:6} filled {detail.value}{guess}  true {true[name]}")
        show(f"  read by {'the model and rules' if reading.by_model else 'rules only'}")
    return totals["right"], totals["empty"], totals["wrong"]


def main() -> None:
    right, empty, wrong = score(rows(), show=print)
    print(f"Synthetic messages. Details: {right} right, {empty} left empty, {wrong} wrong.")


if __name__ == "__main__":
    main()
