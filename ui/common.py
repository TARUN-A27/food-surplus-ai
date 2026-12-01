"""Words, numbers and chips shared by the screens (design.md sections 3 and 7)."""

from datetime import datetime

import streamlit as st

from intake import shelf_life
from intake.feed_check import required_ticks
from intake.units import kg_to_meals, meals_to_kg
from match.assignment import RECEIVER_FOR_TIER
from store import actions

TIER_LABELS = {"people": "People", "animals": "Animals", "compost": "Compost"}
TIER_OF_RECEIVER = {receiver: tier for tier, receiver in RECEIVER_FOR_TIER.items()}
CATEGORY_LABELS = {
    "cooked_meal": "Cooked meal",
    "gravy_dairy": "Gravy or dairy",
    "cut_fruit": "Cut fruit",
    "bread": "Bread and rotis",
    "produce": "Vegetables and fruit",
    "scraps": "Plate scraps and spoiled food",
}
DIET_LABELS = {"veg": "Veg", "non_veg": "Non-veg"}
STORAGE_LABELS = {"room": "Room temperature", "chilled": "Chilled"}
UNITS = ("meals", "kg")

# status: (label, badge colour). Words and an icon always go with the colour.
STATUSES = {
    "open": ("Open", "gray"),
    "offered": ("Offered", "gray"),
    "rejected": ("Rejected", "gray"),
    "lapsed": ("No answer", "gray"),
    "accepted": ("Accepted", "green"),
    "received": ("Received", "green"),
    "done": ("Done", "green"),
    "expired": ("Expired", "red"),
    "dropped": ("Dropped", "red"),
}
ICONS = {
    "gray": ":material/schedule:",
    "orange": ":material/warning:",
    "red": ":material/error:",
    "green": ":material/check:",
}


# A long name stops at this width, so the amounts beside it stay in view. An opened cell
# shows the whole name.
NAME_WIDTHS = {
    column: st.column_config.TextColumn(width="medium")
    for column in ("Supplier", "From", "To", "Place", "Driver", "NGO")
}


def table(rows, rows_shown: int | None = None) -> None:
    """A table; with `rows_shown`, a longer one scrolls inside that height."""
    height = "auto" if rows_shown is None or len(rows) <= rows_shown else 36 * (rows_shown + 1)
    st.dataframe(rows, hide_index=True, column_config=NAME_WIDTHS, height=height)


def card(key: str):
    """A bordered card; its key lets the stylesheet draw it (ui/style.py)."""
    return st.container(border=True, key=f"card_{key}")


def kilograms(kg: float) -> str:
    kg = round(kg, 1)
    return f"{kg:,.0f} kg" if kg >= 1000 else f"{kg:g} kg"


def quantity(kg: float, tier: str) -> str:
    """Food for people is shown in meals, everything else in kg."""
    if tier != "people":
        return kilograms(kg)
    meals = kg_to_meals(kg)
    if meals == 0 and kg > 0:
        return "under 1 meal"
    return f"{meals:,} meal{'' if meals == 1 else 's'}"


def sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def clock(moment: datetime, now: datetime) -> str:
    days = (moment.date() - now.date()).days
    day = {0: "", 1: " tomorrow", -1: " yesterday"}.get(days, f" on {moment:%d %b}")
    return f"{moment:%H:%M}{day}"


def span(minutes: int) -> str:
    hours, rest = divmod(max(minutes, 0), 60)
    return f"{hours} h {rest} min" if hours else f"{rest} min"


def time_left(deadline: datetime, now: datetime) -> tuple[str, str]:
    """(words, colour). Thresholds from design.md: under 30 red, up to 60 orange."""
    minutes = int((deadline - now).total_seconds() // 60)
    if minutes <= 0:
        return "past the deadline", "red"
    colour = "red" if minutes < 30 else "orange" if minutes <= 60 else "gray"
    return f"{span(minutes)} left", colour


def is_urgent(deadline: str, now: datetime) -> bool:
    """Close enough to the deadline to be drawn as urgent (design.md: under 30 minutes)."""
    return time_left(datetime.fromisoformat(deadline), now)[1] == "red"


def deadline_chip(deadline: str, now: datetime) -> None:
    moment = datetime.fromisoformat(deadline)
    words, colour = time_left(moment, now)
    st.badge(f"Deliver by {clock(moment, now)}, {words}", color=colour, icon=ICONS[colour])


def time_left_chip(moment: datetime, now: datetime) -> None:
    """Only the time left, where the deadline itself is already shown large."""
    words, colour = time_left(moment, now)
    st.badge(sentence(words), color=colour, icon=ICONS[colour])


def status_chip(status: str) -> None:
    label, colour = STATUSES[status]
    st.badge(label, color=colour, icon=ICONS[colour])


# ---- shared by the typed form and the spoken list ----


def categories_for(tier: str) -> list[str]:
    return [c for c in shelf_life.CATEGORIES if c != "scraps" or tier == "compost"]


def min_kg(tier: str) -> float:
    return meals_to_kg(1) if tier == "people" else 1.0  # food for people can be one meal


def amount_for(tier: str, unit: str, amount: tuple) -> float | None:
    """A heard amount (number, "meals" or "kg") in this field's unit, or None if no batch
    can hold it."""
    number, said = amount
    if unit == "meals":
        value = round(number if said == "meals" else kg_to_meals(number))
        low, high = 1, kg_to_meals(actions.MAX_BATCH_KG)
    else:
        value = round(float(meals_to_kg(number) if said == "meals" else number), 1)
        low, high = min_kg(tier), actions.MAX_BATCH_KG
    return value if low <= value <= high else None


def safety_ticks(tier: str, key: str) -> list[str]:
    """The tier's safety ticks; returns those ticked."""
    if tier == "animals":
        st.markdown("**Feed check.** If any of these is not true, choose Compost.")
    return [
        item
        for index, item in enumerate(required_ticks(tier))
        if st.checkbox(item, key=f"{key}_{index}")
    ]
