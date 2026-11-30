from datetime import datetime
from itertools import groupby

import streamlit as st

from impact.counter import totals
from match.assignment import MIN_OFFER_KG, travel_minutes
from match.runs import open_batches, run_matching
from route.runs import plan_pickups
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
        _routes(conn, now)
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


def _summary(plan):
    planned = len(plan.trips)
    words = f"{planned} deliver{'y' if planned == 1 else 'ies'} planned."
    if plan.waiting:
        words += f" {len(plan.waiting)} waiting."
    if plan.impossible:
        words += f" {len(plan.impossible)} dropped."
    return words


def _stops(matches, now):
    """One vehicle's pickups and drop-offs in time order."""
    stops = []
    for match in matches:
        tier = TIER_OF_RECEIVER[match["receiver_type"]]
        for when, stop, place in (
            (match["pickup_at"], "Pick up", match["donor_name"]),
            (match["deliver_at"], "Drop off", match["receiver_name"]),
        ):
            stops.append((when, {
                "Time": _deadline(when, now),
                "Stop": stop,
                "Place": place,
                "Food": CATEGORY_LABELS[match["category"]],
                "Quantity": quantity(match["quantity_kg"], tier),
                "Deliver by": _deadline(match["deadline"], now),
            }))
    return [row for _, row in sorted(stops, key=lambda stop: stop[0])]


def _deliveries(matches, now):
    return [
        {
            "Food": CATEGORY_LABELS[match["category"]],
            "From": match["donor_name"],
            "To": match["receiver_name"],
            "Quantity": quantity(
                match["quantity_kg"], TIER_OF_RECEIVER[match["receiver_type"]]
            ),
            "Deliver by": _deadline(match["deadline"], now),
        }
        for match in matches
    ]


def _routes(conn, now):
    st.header("Routes")
    if st.button("Plan routes", type="primary", key="plan_routes"):
        st.session_state["route_summary"] = _summary(plan_pickups(conn, now))
        st.rerun()  # the Matches tab was drawn before the plan changed anything
    if summary := st.session_state.pop("route_summary", None):
        st.success(summary)

    matches = queries.all_matches(conn)
    accepted = [match for match in matches if match["status"] == "accepted"]
    dropped = [match for match in matches if match["status"] == "dropped"]
    if not accepted and not dropped:
        st.info("Nothing accepted yet.")
        return
    planned = sorted(
        (match for match in accepted if match["vehicle_id"]),
        key=lambda match: match["vehicle_id"],
    )
    for _, group in groupby(planned, key=lambda match: match["vehicle_id"]):
        group = list(group)
        st.text(group[0]["vehicle_name"])
        st.dataframe(_stops(group, now), hide_index=True)
    waiting = [match for match in accepted if not match["vehicle_id"]]
    for title, some in (("Waiting for a route", waiting), ("Dropped", dropped)):
        if some:
            st.subheader(title)
            st.dataframe(_deliveries(some, now), hide_index=True)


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
