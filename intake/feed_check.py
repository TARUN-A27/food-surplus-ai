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


SAFE_ITEM = "I confirm this food is untouched and safe to eat"  # FR-8
PACKAGING_ITEM = "Packaging and cutlery removed"  # FR-27


def required_ticks(tier: str) -> tuple[str, ...]:
    """Everything the donor must tick before a batch can go to this tier."""
    if tier == "people":
        return (SAFE_ITEM,)
    if tier == "animals":
        return (*FEED_CHECK_ITEMS, PACKAGING_ITEM)
    return (PACKAGING_ITEM,)


def missing_ticks(tier: str, ticked: Iterable[str]) -> list[str]:
    ticked = set(ticked)
    return [item for item in required_ticks(tier) if item not in ticked]
