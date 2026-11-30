from collections import defaultdict
from datetime import datetime, timedelta

import streamlit as st

from intake import shelf_life
from intake.feed_check import required_ticks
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


def _post(conn, donor_id, now):
    st.header("Post surplus")
    tier = st.radio(
        "Who is this food for?", shelf_life.TIERS, format_func=TIER_LABELS.get,
        captions=TIER_HELP, key="tier", horizontal=True,
    )
    # Widget keys carry the tier, so a choice never survives into a tier that forbids it.
    categories = [c for c in shelf_life.CATEGORIES if c != "scraps" or tier == "compost"]
    category = st.selectbox(
        "Category", categories, format_func=CATEGORY_LABELS.get, key=f"category_{tier}"
    )
    diet = st.radio(
        "Diet", list(DIET_LABELS), format_func=DIET_LABELS.get, key="diet", horizontal=True
    )
    in_meals = tier == "people"
    limit = actions.MAX_BATCH_KG
    amount = st.number_input(
        "Quantity (meals)" if in_meals else "Quantity (kg)",
        min_value=1 if in_meals else 1.0,
        max_value=kg_to_meals(limit) if in_meals else float(limit),
        value=None, step=1 if in_meals else 1.0, key=f"quantity_{tier}",
    )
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
                if not any(
                    m["status"] == "accepted" and m["vehicle_id"] for m in matches[batch["id"]]
                ):
                    st.caption("Pickup time: not planned yet.")
            for match in matches[batch["id"]]:
                tier = TIER_OF_RECEIVER[match["receiver_type"]]
                # st.text: a stored name is never read as Markdown or turned into a link.
                st.text(f"{match['receiver_name']}: {quantity(match['quantity_kg'], tier)}")
                status_chip(match["status"])
                if match["status"] == "accepted" and match["pickup_at"]:
                    pickup = clock(datetime.fromisoformat(match["pickup_at"]), now)
                    st.text(f"Pickup {pickup}, {match['vehicle_name']}")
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
