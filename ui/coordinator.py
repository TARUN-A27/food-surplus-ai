from datetime import datetime
from itertools import groupby

import streamlit as st

from impact.counter import totals
from match.assignment import MIN_OFFER_KG, travel_minutes
from match.runs import ANSWER_MINUTES, open_batches, run_matching
from store import queries
from ui import dispatch, style
from ui.common import (
    CATEGORY_LABELS,
    STATUSES,
    TIER_LABELS,
    TIER_OF_RECEIVER,
    card,
    clock,
    kilograms,
    quantity,
    table,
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


def _headline(waiting):
    count = len(waiting)
    if not count:
        return "Matches"
    return f"{count} batch{'' if count == 1 else 'es'} need{'s' if count == 1 else ''} an offer"


def _made(made, waiting):
    """What a matching run did, in words that say why when it did nothing."""
    if made:
        return f"{made} new offer{'' if made == 1 else 's'}."
    if waiting:
        return "No new offers: no receiver can take what is left right now."
    return "No new offers: everything open is already offered or taken."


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
        st.success(_made(made, waiting))
    matches = queries.all_matches(conn)
    offered = sum(match["status"] == "offered" for match in matches)
    accepted = [match for match in matches if match["status"] == "accepted"]
    on_the_way = sum(bool(match["vehicle_id"]) for match in accepted)
    expired = sum(row["status"] == "expired" for row in batches.values())
    with st.container(horizontal=True, key="counts"):
        for label, count in (
            ("Waiting", len(waiting)),
            ("Offered", offered),
            ("On the way", on_the_way),
            ("Expired", expired),
        ):
            st.metric(label, f"{count:,}", border=True)
    if driverless := len(accepted) - on_the_way:
        one = driverless == 1
        st.info(
            f"{driverless} accepted deliver{'y needs' if one else 'ies need'} a driver. Send"
            f" {'one' if one else 'them'} on the Routes tab."
        )

    with card("waiting"):
        st.subheader("Food not offered yet")
        if waiting:
            table(waiting)
        else:
            st.caption("Everything open has been offered.")
        if expired:
            st.caption(f"Expired batches: {expired}. Their suppliers can move them down.")
    with card("offers"):
        st.subheader("Offers and deliveries")
        if offered:
            st.caption(
                f"Each receiver answers on the Receiver screen within {ANSWER_MINUTES} minutes."
            )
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
        table(rows)
    else:
        st.caption("No offers yet. Run matching.")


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
    if sent := st.session_state.pop("dispatched", None):
        st.success(sent)
    matches = queries.all_matches(conn)
    accepted = [match for match in matches if match["status"] == "accepted"]
    dropped = [match for match in matches if match["status"] == "dropped"]
    if not accepted and not dropped:
        st.info("Nothing accepted yet.")
        return
    waiting = {match["id"]: match for match in accepted if not match["vehicle_id"]}
    ranked = dispatch.choose(conn, now, waiting) if waiting else {}
    planned = sorted(
        (match for match in accepted if match["vehicle_id"]),
        key=lambda match: match["vehicle_id"],
    )
    for vehicle_id, group in groupby(planned, key=lambda match: match["vehicle_id"]):
        group = list(group)
        with card(f"route_{vehicle_id}"):
            st.text(group[0]["vehicle_name"])
            table(_stops(group, now))
    if waiting:
        dispatch.leftovers(conn, now, waiting, ranked)
    if dropped:
        with card("dropped"):
            st.subheader("Dropped")
            table(_deliveries(dropped, now))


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
        table(rows)
    else:
        st.caption("Nothing confirmed yet.")
