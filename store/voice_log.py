"""The voice log: what was heard and what was posted, as text on this computer. Never sound."""

import json
from pathlib import Path


def write(path: Path, record: dict) -> None:
    """Append one line of JSON. Times are written as text."""
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
