import importlib.util
import math
from collections import defaultdict
from datetime import datetime, timedelta

import streamlit as st

from intake import shelf_life
from intake.clip_scorer import clip_scores
from intake.feed_check import required_ticks
from intake.photo_classifier import CONFIDENCE, suggest
from intake.units import IST, kg_to_meals, meals_to_kg
from match.runs import move_down
from store import actions, queries
from ui.common import (
    CATEGORY_LABELS,
    DIET_LABELS,
    TIER_LABELS,
    TIER_OF_RECEIVER,
    clock,
    deadline_chip,
    kilograms,
    quantity,
    sentence,
    status_chip,
)

TABS = ["Post surplus", "My donations"]
TIER_HELP = [
    "Fresh, untouched food for an NGO",
    "Plain food for an animal shelter",
    "Spoiled or spicy food and scraps",
]
UNITS = ("meals", "kg")
STORAGE_LABELS = {"room": "Room temperature", "chilled": "Chilled"}
SHOWN_BATCHES = 20


def render(conn, donor_id: int, now: datetime) -> None:
    post, donations = st.tabs(TABS)
    with post:
        _post(conn, donor_id, now)
    with donations:
        _donations(conn, donor_id, now)


def _ticks(tier, key):
    if tier == "animals":
        st.markdown("**Feed check.** If any of these is not true, choose Compost.")
    return [
        item
        for index, item in enumerate(required_ticks(tier))
        if st.checkbox(item, key=f"{key}_{index}")
    ]


def _model_installed():
    return all(importlib.util.find_spec(name) for name in ("torch", "transformers"))


def _photo():
    """An optional photo suggests the category and diet. Returns (suggestion, is_new)."""
    if not _model_installed():
        st.caption("Photo suggestions are off. To turn them on: uv sync --extra photo")
        return None, False
    photo = st.file_uploader(
        "Photo of the food (optional)", type=["jpg", "jpeg", "png"], key="photo"
    )
    st.caption("Food photos only. The photo is read on this computer and not saved.")
    state = st.session_state
    if photo is None:
        state.pop("photo_seen", None)
        return None, False
    fresh = photo.file_id != state.get("photo_seen")
    if fresh:  # score each upload once, not on every rerun
        with st.spinner("Looking at the photo. The first one can take a minute."):
            try:
                state["photo_result"] = suggest(photo.getvalue(), clip_scores)
            except ValueError as error:
                state["photo_result"] = sentence(str(error))
            except OSError:  # the model could not be downloaded or opened
                state["photo_result"] = "The photo model could not load. Fill in the form by hand."
        state["photo_seen"] = photo.file_id
    result = state["photo_result"]
    if isinstance(result, str):
        st.error(result)
        return None, False
    st.markdown(f"**Suggested:** {CATEGORY_LABELS[result.category]}, {DIET_LABELS[result.diet]}")
    st.caption(
        f"Confidence: category {result.category_confidence:.0%}, diet {result.diet_confidence:.0%}."
        " A suggestion only: you decide."
    )
    if result.needs_review:
        st.warning("Not sure about this photo. Check the category and diet yourself.")
    if result.size_confidence >= CONFIDENCE:
        st.caption(f"Size guess: about {_kg_range(*result.kg_range, in_meals=False)}.")
    return result, fresh


def _kg_range(low, high, in_meals):
    if math.isinf(high):
        kg, meals = f"{kilograms(low)} or more", f"{kg_to_meals(low)} meals or more"
    else:
        kg = f"{low:g} to {kilograms(high)}"
        meals = f"{kg_to_meals(low)} to {kg_to_meals(high)} meals"
    return f"{kg} ({meals})" if in_meals else kg


def _check_size(suggestion, amount, in_meals):
    """Warn when the typed quantity is far from the photo's rough size. It never blocks."""
    kg = meals_to_kg(amount) if in_meals else amount
    low, high = suggestion.kg_range
    if suggestion.size_confidence < CONFIDENCE or low <= kg <= high:
        return
    typed = f"{amount:g} meals ({kilograms(kg)})" if in_meals else kilograms(kg)
    fits = _kg_range(low, high, in_meals)
    st.warning(
        f"The photo looks like about {fits}, but you entered {typed}."
        f" Upload a different photo, or change the quantity to {fits}."
    )


def _post(conn, donor_id, now):
    st.header("Post surplus")
    suggestion, fresh = _photo()
    tier = st.radio(
        "Who is this food for?", shelf_life.TIERS, format_func=TIER_LABELS.get,
        captions=TIER_HELP, key="tier", horizontal=True,
    )
    # Widget keys carry the tier, so a choice never survives into a tier that forbids it.
    categories = [c for c in shelf_life.CATEGORIES if c != "scraps" or tier == "compost"]
    key = f"category_{tier}"
    if suggestion and suggestion.category == "scraps" and tier != "compost":
        st.info("The photo looks like plate scraps. Choose Compost to use that category.")
    # The photo never picks the tier. A tier switched to later starts from the suggestion too.
    if suggestion and suggestion.category in categories and (fresh or key not in st.session_state):
        st.session_state[key] = suggestion.category
    category = st.selectbox("Category", categories, format_func=CATEGORY_LABELS.get, key=key)
    if suggestion and fresh:
        st.session_state["diet"] = suggestion.diet
    diet = st.radio(
        "Diet", list(DIET_LABELS), format_func=DIET_LABELS.get, key="diet", horizontal=True
    )
    unit = "kg"
    if tier == "people":  # a meal means nothing for animal feed or compost
        unit = st.radio(
            "Quantity in", UNITS, format_func=str.capitalize, key="unit", horizontal=True
        )
    in_meals = unit == "meals"
    limit = actions.MAX_BATCH_KG
    min_kg = meals_to_kg(1) if tier == "people" else 1.0  # food for people can be one meal
    # The key carries the unit, so an amount typed in one unit is never read as the other.
    amount = st.number_input(
        "Quantity (meals)" if in_meals else "Quantity (kg)",
        min_value=1 if in_meals else min_kg,
        max_value=kg_to_meals(limit) if in_meals else float(limit),
        value=None, step=1 if in_meals else 1.0, key=f"quantity_{tier}_{unit}",
    )
    if suggestion and amount is not None:
        _check_size(suggestion, amount, in_meals)
    earlier = (now - timedelta(minutes=30)).time().replace(second=0, microsecond=0)
    st.session_state.setdefault("cooked", earlier)
    cooked = st.time_input("Cooked at", key="cooked", step=60)
    storage = st.selectbox(
        "Storage", shelf_life.STORAGE, format_func=STORAGE_LABELS.get, key="storage"
    )

    cooked_at = datetime.combine(now.date(), cooked, IST)
    if cooked_at > now:  # a time later than now was yesterday
        cooked_at -= timedelta(days=1)
    deadline = shelf_life.deadline(tier, category, storage, cooked_at)
    deadline_chip(deadline.isoformat(), now)
    st.caption("From the shelf-life table, which is not yet verified.")

    ticked = _ticks(tier, f"tick_{tier}")
    if st.button("Confirm batch", type="primary", key="confirm_batch"):
        if amount is None:
            st.error("Enter a quantity.")
            return
        try:
            batch_id = actions.post_batch(
                conn, donor_id=donor_id, tier=tier, category=category, diet=diet,
                quantity_kg=meals_to_kg(amount) if in_meals else amount,
                cooked_at=cooked_at, storage=storage, ticked=ticked, now=now,
            )
        except ValueError as error:
            st.error(sentence(str(error)))
        else:
            st.success(f"Batch {batch_id} posted. Deliver by {clock(deadline, now)}.")
    st.caption("Nothing is matched until you confirm.")


def _donations(conn, donor_id, now):
    st.header("My donations")
    batches = queries.donor_batches(conn, donor_id)
    if not batches:
        st.info("No donations yet. Post your first surplus.")
        return
    matches = defaultdict(list)
    for match in queries.matches_for_donor(conn, donor_id):
        matches[match["batch_id"]].append(match)
    if len(batches) > SHOWN_BATCHES:
        st.caption(f"Showing {SHOWN_BATCHES} of {len(batches)} batches, open ones first.")
    for batch in batches[:SHOWN_BATCHES]:
        with st.container(border=True):
            st.markdown(
                f"**{CATEGORY_LABELS[batch['category']]}** for"
                f" {TIER_LABELS[batch['tier']].lower()},"
                f" {quantity(batch['quantity_kg'], batch['tier'])}"
            )
            status_chip(batch["status"])
            if batch["status"] == "open":
                deadline_chip(batch["deadline"], now)
                st.caption("Pickup time: not planned yet.")
            for match in matches[batch["id"]]:
                tier = TIER_OF_RECEIVER[match["receiver_type"]]
                # st.text: a stored name is never read as Markdown or turned into a link.
                st.text(f"{match['receiver_name']}: {quantity(match['quantity_kg'], tier)}")
                status_chip(match["status"])
            if batch["status"] == "expired" and batch["tier"] != "compost":
                _move(conn, batch, now)


def _move(conn, batch, now):
    with st.expander("Missed its deadline: move it down"):
        lower = shelf_life.TIERS[shelf_life.TIERS.index(batch["tier"]) + 1 :]
        for tier in lower:
            ticked = _ticks(tier, f"move_{batch['id']}_{tier}")
            label = f"Move to {TIER_LABELS[tier].lower()}"
            if st.button(label, key=f"move_{batch['id']}_{tier}"):
                try:
                    move_down(conn, batch["id"], tier, ticked, now)
                except ValueError as error:
                    st.error(sentence(str(error)))
                else:
                    st.rerun()
