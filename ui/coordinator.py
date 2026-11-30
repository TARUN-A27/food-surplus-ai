from datetime import datetime
from itertools import groupby

import streamlit as st

from impact.counter import totals
from match.assignment import MIN_OFFER_KG, travel_minutes
from match.runs import open_batches, run_matching
from route.runs import plan_pickups
from store import queries
from ui import style
from ui.common import (
    CATEGORY_LABELS,
    STATUSES,
    TIER_LABELS,
    TIER_OF_RECEIVER,
    card,
    clock,
    kilograms,
    quantity,
)

TABS = ["Matches", "Routes", "Impact"]
# A long name stops at this width, so the amounts beside it stay in view. An opened cell
# shows the whole name.
NAME_WIDTHS = {
    column: st.column_config.TextColumn(width="medium")
    for column in ("Supplier", "From", "To", "Place")
}


def render(conn, now: datetime) -> None:
    matches, routes, impact = st.tabs(TABS)
    with matches:
        _matches(conn, now)
    with routes:
        _routes(conn, now)
    with impact:
        _impact(conn, now)


def _table(rows):
    st.dataframe(rows, hide_index=True, column_config=NAME_WIDTHS)


def _deadline(value, now):
    return clock(datetime.fromisoformat(value), now)


def _headline(waiting):
    count = len(waiting)
    if not count:
        return "Matches"
    return f"{count} batch{'' if count == 1 else 'es'} need{'s' if count == 1 else ''} an offer"


def _matches(conn, now):
    head, action = st.columns([3, 1], vertical_alignment="bottom")
    made = None
    if action.button("Run matching", type="primary", key="run_matching"):
        made = len(run_matching(conn, now))

    batches = {row["id"]: row for row in queries.batches(conn)}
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
    head.title(_headline(waiting))
    if made is not None:
        st.success(f"{made} new offer{'' if made == 1 else 's'}.")
    matches = queries.all_matches(conn)
    expired = sum(row["status"] == "expired" for row in batches.values())
    with st.container(horizontal=True, key="counts"):
        for label, count in (
            ("Waiting", len(waiting)),
            ("Offered", sum(match["status"] == "offered" for match in matches)),
            ("On the way", sum(match["status"] == "accepted" for match in matches)),
            ("Expired", expired),
        ):
            st.metric(label, f"{count:,}", border=True)

    with card("waiting"):
        st.subheader("Food not offered yet")
        if waiting:
            _table(waiting)
        else:
            st.caption("Everything open has been offered.")
        if expired:
            st.caption(f"Expired batches: {expired}. Their suppliers can move them down.")
    with card("offers"):
        st.subheader("Offers and deliveries")
        _offers(matches, now)


def _offers(matches, now):
    rows = []
    for match in matches:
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
        _table(rows)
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
    st.title("Routes")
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
    for vehicle_id, group in groupby(planned, key=lambda match: match["vehicle_id"]):
        group = list(group)
        with card(f"route_{vehicle_id}"):
            st.text(group[0]["vehicle_name"])
            _table(_stops(group, now))
    waiting = [match for match in accepted if not match["vehicle_id"]]
    for key, title, some in (
        ("unplanned", "Waiting for a route", waiting),
        ("dropped", "Dropped", dropped),
    ):
        if some:
            with card(key):
                st.subheader(title)
                _table(_deliveries(some, now))


def _impact(conn, now):
    counted = totals(conn)
    st.title(f"{kilograms(counted.total_kg)} kept out of landfill")
    st.caption("Counts only what receivers confirm they received.")
    where, confirmed = st.columns([1, 2], gap="medium")
    with where, card("where"):
        st.subheader("Where it went")
        parts = [
            ("People", counted.people_kg),
            ("Animals", counted.animals_kg),
            ("Compost", counted.compost_kg),
        ]
        # Fixed words and numbers only go into this HTML.
        st.html(style.share_bar(parts))
        people = f"{quantity(counted.people_kg, 'people')}, {kilograms(counted.people_kg)}"
        st.html(
            style.share_legend(
                [("People", people)] + [(name, kilograms(kg)) for name, kg in parts[1:]]
            )
        )
        st.markdown(f"Deliveries confirmed: **{counted.deliveries:,}**")
        st.caption("CO2e avoided is not shown yet: it needs a cited emission factor.")
    with confirmed, card("confirmed"):
        st.subheader("Confirmed deliveries")
        _confirmed(conn, now)


def _confirmed(conn, now):
    rows = []
    for delivery in queries.confirmed_deliveries(conn):
        tier = TIER_OF_RECEIVER[delivery["receiver_type"]]
        rows.append(
            {
                "Received": _deadline(delivery["received_at"], now),
                "For": TIER_LABELS[tier],
                # Before the names: this table's column is narrow.
                "Quantity": quantity(delivery["received_kg"], tier),
                "From": delivery["donor_name"],
                "To": delivery["receiver_name"],
            }
        )
    if rows:
        _table(rows)
    else:
        st.caption("Nothing confirmed yet.")
