"""Words, numbers and chips shared by the screens (design.md sections 3 and 7)."""

from datetime import datetime

import streamlit as st

from intake.units import kg_to_meals
from match.assignment import RECEIVER_FOR_TIER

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


def time_left(deadline: datetime, now: datetime) -> tuple[str, str]:
    """(words, colour). Thresholds from design.md: under 30 red, up to 60 orange."""
    minutes = int((deadline - now).total_seconds() // 60)
    if minutes <= 0:
        return "past the deadline", "red"
    hours, rest = divmod(minutes, 60)
    words = f"{hours} h {rest} min left" if hours else f"{rest} min left"
    return words, "red" if minutes < 30 else "orange" if minutes <= 60 else "gray"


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
