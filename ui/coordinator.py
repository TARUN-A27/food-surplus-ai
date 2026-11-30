from datetime import datetime

import streamlit as st

from impact.counter import totals
from match.assignment import MIN_OFFER_KG, travel_minutes
from match.runs import open_batches, run_matching
from store import queries
from ui.common import (
    CATEGORY_LABELS,
    STATUSES,
    TIER_LABELS,
    TIER_OF_RECEIVER,
    clock,
    kilograms,
    quantity,
)

TABS = ["Matches", "Routes", "Impact"]


def render(conn, now: datetime) -> None:
    matches, routes, impact = st.tabs(TABS)
    with matches:
        _matches(conn, now)
    with routes:
        st.header("Routes")
        st.info("Pickup routes arrive in the next phase.")
    with impact:
        _impact(conn, now)


def _deadline(value, now):
    return clock(datetime.fromisoformat(value), now)


def _matches(conn, now):
    st.header("Matches")
    if st.button("Run matching", type="primary", key="run_matching"):
        made = len(run_matching(conn, now))
        st.success(f"{made} new offer{'' if made == 1 else 's'}.")

    batches = {row["id"]: row for row in queries.batches(conn)}
    st.subheader("Food not offered yet")
    waiting = [
        {
            "Supplier": batches[free.id]["donor_name"],
            "Food": CATEGORY_LABELS[free.category],
            "For": TIER_LABELS[free.tier],
            "Not offered": quantity(free.kg, free.tier),
            "Deliver by": clock(free.deadline, now),
        }
        for free in open_batches(conn)
        if free.kg >= MIN_OFFER_KG
    ]
    if waiting:
        st.dataframe(waiting, hide_index=True)
    else:
        st.caption("Everything open has been offered.")
    expired = sum(row["status"] == "expired" for row in batches.values())
    if expired:
        st.caption(f"Expired batches: {expired}. Their suppliers can move them down.")

    st.subheader("Offers and deliveries")
    rows = []
    for match in queries.all_matches(conn):
        tier = TIER_OF_RECEIVER[match["receiver_type"]]
        minutes = travel_minutes(
            match["donor_lat"], match["donor_lon"], match["receiver_lat"], match["receiver_lon"]
        )
        rows.append(
            {
                # Status and deadline first: the last columns scroll off on a small laptop.
                "Status": STATUSES[match["status"]][0],
                "Deliver by": _deadline(match["deadline"], now),
                "Food": CATEGORY_LABELS[match["category"]],
                "For": TIER_LABELS[tier],
                "Quantity": quantity(match["quantity_kg"], tier),
                "From": match["donor_name"],
                "To": match["receiver_name"],
                "Travel": f"{minutes:.0f} min",
            }
        )
    if rows:
        st.dataframe(rows, hide_index=True)
    else:
        st.caption("No offers yet. Run matching.")


def _impact(conn, now):
    st.header("Waste avoided")
    st.caption("Counts only what receivers confirm they received.")
    counted = totals(conn)
    st.caption("Food kept out of landfill")
    # Only a number goes into this HTML. Streamlit's metric is smaller than the design asks.
    st.markdown(
        f"<div style='font-size:56px;font-weight:700'>{kilograms(counted.total_kg)}</div>",
        unsafe_allow_html=True,
    )
    # Two per row: four across cuts long totals off.
    people, animals = st.columns(2)
    people.metric("To people", kilograms(counted.people_kg))
    people.caption(quantity(counted.people_kg, "people"))
    animals.metric("To animals", kilograms(counted.animals_kg))
    compost, deliveries = st.columns(2)
    compost.metric("To compost", kilograms(counted.compost_kg))
    deliveries.metric("Deliveries confirmed", f"{counted.deliveries:,}")
    st.caption("CO2e avoided is not shown yet: it needs a cited emission factor.")

    st.subheader("Confirmed deliveries")
    rows = []
    for delivery in queries.confirmed_deliveries(conn):
        tier = TIER_OF_RECEIVER[delivery["receiver_type"]]
        rows.append(
            {
                "Received": _deadline(delivery["received_at"], now),
                "For": TIER_LABELS[tier],
                "From": delivery["donor_name"],
                "To": delivery["receiver_name"],
                "Quantity": quantity(delivery["received_kg"], tier),
            }
        )
    if rows:
        st.dataframe(rows, hide_index=True)
    else:
        st.caption("Nothing confirmed yet.")
