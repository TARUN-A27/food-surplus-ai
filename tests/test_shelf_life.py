from datetime import datetime, timedelta

import pytest

from intake.shelf_life import PERISHABLE, deadline
from intake.units import IST

COOKED = datetime(2026, 12, 1, 18, 0, tzinfo=IST)


@pytest.mark.parametrize(
    "tier, category, hours",
    [
        ("people", "cooked_meal", 2),
        ("people", "bread", 4),
        ("animals", "cooked_meal", 6),
        ("animals", "produce", 18),
        ("compost", "scraps", 24),
        ("compost", "bread", 72),
    ],
)
def test_deadline_depends_on_tier_and_category(tier, category, hours):
    assert deadline(tier, category, "room", COOKED) == COOKED + timedelta(hours=hours)


def test_chilled_food_gets_no_extra_time():
    assert deadline("people", "cooked_meal", "chilled", COOKED) == deadline(
        "people", "cooked_meal", "room", COOKED
    )


@pytest.mark.parametrize(
    "tier, category, storage, message",
    [
        ("people", "scraps", "room", "scraps cannot go to people"),
        ("animals", "scraps", "room", "scraps cannot go to animals"),
        ("pets", "bread", "room", "unknown tier"),
        ("people", "soup", "room", "unknown category"),
        ("people", "bread", "frozen", "unknown storage"),
    ],
)
def test_impossible_combinations_are_refused(tier, category, storage, message):
    with pytest.raises(ValueError, match=message):
        deadline(tier, category, storage, COOKED)


def test_a_time_without_a_timezone_is_refused():
    with pytest.raises(ValueError, match="timezone"):
        deadline("people", "bread", "room", datetime(2026, 12, 1, 18, 0))


def test_perishable_categories_need_insulation():
    assert PERISHABLE == {"cooked_meal", "gravy_dairy", "cut_fruit"}
