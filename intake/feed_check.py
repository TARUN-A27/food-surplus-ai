"""What a donor must confirm before food goes to animals (requirement FR-25).

The list comes from the original project idea and is unverified.
"""

from collections.abc import Iterable

FEED_CHECK_ITEMS = (
    "No onion or garlic",
    "No chocolate",
    "No mould",
    "Not heavily oiled or spiced",
)


def missing_items(ticked: Iterable[str]) -> list[str]:
    """The items not ticked. An empty list means the food may go to animals."""
    ticked = set(ticked)
    return [item for item in FEED_CHECK_ITEMS if item not in ticked]
