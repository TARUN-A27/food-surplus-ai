"""The latest time a batch should reach a receiver.

The hours come from the original project idea and are unverified. Replace them when a
trusted food-safety source is found (plan.md, open questions).
"""

from datetime import datetime, timedelta

# tier: (hours for perishable food and scraps, hours for bread and produce)
_HOURS = {"people": (2, 4), "animals": (6, 18), "compost": (24, 72)}

TIERS = tuple(_HOURS)
STORAGE = ("room", "chilled")
PERISHABLE = frozenset({"cooked_meal", "gravy_dairy", "cut_fruit"})
CATEGORIES = ("cooked_meal", "gravy_dairy", "cut_fruit", "bread", "produce", "scraps")


def deadline(tier: str, category: str, storage: str, cooked_at: datetime) -> datetime:
    if tier not in TIERS:
        raise ValueError(f"unknown tier '{tier}'")
    if category not in CATEGORIES:
        raise ValueError(f"unknown category '{category}'")
    # ponytail: chilled food gets no extra time until a source gives longer windows.
    if storage not in STORAGE:
        raise ValueError(f"unknown storage '{storage}'")
    if category == "scraps" and tier != "compost":
        raise ValueError(f"scraps cannot go to {tier}")
    if cooked_at.tzinfo is None:
        raise ValueError("cooked_at needs a timezone")
    short_hours, long_hours = _HOURS[tier]
    short = category in PERISHABLE or category == "scraps"
    return cooked_at + timedelta(hours=short_hours if short else long_hours)
