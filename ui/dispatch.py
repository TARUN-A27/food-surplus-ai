"""The coordinator's choice of pickups for one driver (driver dispatch design).

The best plan comes ticked and the 3 best pickups are marked. Nothing reaches a driver until
the coordinator accepts it.
"""

from datetime import datetime

import streamlit as st

from route.runs import (
    accept_pickups,
    drop_undeliverable,
    free_vehicle,
    options_by_vehicle,
    plan_for,
    undeliverable,
)
from store import queries
from ui import maps
from ui.common import (
    CATEGORY_LABELS,
    TIER_OF_RECEIVER,
    card,
    clock,
    deadline_chip,
    quantity,
    sentence,
    span,
    table,
)

BEST = 3  # this many pickups are marked as the best
CHOSEN = "dispatch_driver"


def _pickups(count):
    return f"{count} pickup{'' if count == 1 else 's'}"


def _key(vehicle_id, match_id):
    return f"take_{vehicle_id}_{match_id}"


def _names(match):
    return f"{match['donor_name']} → {match['receiver_name']}"


def _food(match):
    tier = TIER_OF_RECEIVER[match["receiver_type"]]
    return f"{CATEGORY_LABELS[match['category']]}, {quantity(match['quantity_kg'], tier)}"


def choose(conn, now: datetime, waiting: dict) -> dict:
    """Pick a driver and tick pickups. `waiting` is every accepted match with no vehicle, by
    id. Returns the pickups each vehicle could take now."""
    ranked = options_by_vehicle(conn, now)
    vehicle_id = _driver(conn, ranked)
    if vehicle_id is None:
        st.info("No vehicles yet. The admin adds them.")
        return ranked
    found = [option for option in ranked.get(vehicle_id, []) if option.match_id in waiting]
    if not found:
        st.info(
            "No pickups waiting for this driver. A pickup appears here once the food is"
            " accepted and this vehicle can deliver it in time."
        )
        return ranked
    ticked = _tick_list(conn, vehicle_id, found, waiting, now)
    _selection(conn, vehicle_id, ticked, waiting, now)
    return ranked


def _driver(conn, ranked):
    """Who has pickups waiting, then the driver picker; it starts on such a driver."""
    owners = {row["id"]: row["name"] for row in queries.receivers(conn)}
    drivers = {
        row["id"]: (row["name"], owners.get(row["receiver_id"], "Shared"))
        for row in queries.vehicles(conn)
    }
    if not drivers:
        return None
    busy = sorted(  # NGOs' own drivers first, then whoever has most waiting
        (vehicle_id for vehicle_id in drivers if ranked.get(vehicle_id)),
        key=lambda i: (drivers[i][1] == "Shared", -len(ranked[i]), i),
    )
    if busy:
        st.markdown("**Drivers with pickups waiting**")
        table(
            [
                {"Driver": drivers[i][0], "Waiting": len(ranked[i]), "NGO": drivers[i][1]}
                for i in busy
            ],
            rows_shown=5,
        )
    if st.session_state.get(CHOSEN) not in drivers:
        st.session_state[CHOSEN] = busy[0] if busy else next(iter(drivers))
    # The picker's words must not change: the browser keeps showing the old ones.
    return st.selectbox(
        "Driver", list(drivers), format_func=lambda i: " · ".join(drivers[i]), key=CHOSEN
    )


def _tick(vehicle_id, ids, best):
    for match_id in ids:
        st.session_state[_key(vehicle_id, match_id)] = match_id in best


def _tick_list(conn, vehicle_id, found, waiting, now):
    ids = [option.match_id for option in found]
    best = {trip.match_id for trip in plan_for(conn, vehicle_id, ids, now).trips}
    for match_id in ids:  # a new pickup starts as the best plan has it; a choice made stays
        st.session_state.setdefault(_key(vehicle_id, match_id), match_id in best)
    st.button(
        "Use the best plan", key=f"use_best_{vehicle_id}", on_click=_tick,
        args=(vehicle_id, ids, best),
    )
    for rank, option in enumerate(found, 1):
        _pickup(waiting[option.match_id], option, rank, vehicle_id, now)
    return [match_id for match_id in ids if st.session_state[_key(vehicle_id, match_id)]]


def _pickup(match, option, rank, vehicle_id, now):
    with card(f"pickup_{match['id']}"):
        with st.container(horizontal=True, horizontal_alignment="distribute"):
            st.checkbox("Take this pickup", key=_key(vehicle_id, match["id"]))
            if rank <= BEST:
                st.badge(f"Best {rank}", color="gray", icon=":material/star:")
        st.text(_names(match))  # st.text: a stored name is never read as Markdown
        st.caption(
            f"{_food(match)} · reach in {span(option.reach_minutes)} · {option.km:.1f} km ·"
            f" {span(option.spare_minutes)} to spare"
        )
        deadline_chip(match["deadline"], now)


def _selection(conn, vehicle_id, ticked, waiting, now):
    with card("selection"):
        st.subheader("Your selection")
        if not ticked:
            st.caption("Tick a pickup to see the route.")
            return
        trips = plan_for(conn, vehicle_id, ticked, now).trips
        fitted = {trip.match_id for trip in trips}
        left_out = [match_id for match_id in ticked if match_id not in fitted]
        if left_out:
            st.warning("Not all of these can be delivered in time. Untick one:")
            for match_id in left_out:
                st.text(_names(waiting[match_id]))
        if trips:
            _route(conn, vehicle_id, trips, waiting, now)
        count = len(ticked)
        if st.button(
            f"Accept {_pickups(count)}", type="primary", key="accept_pickups",
            disabled=bool(left_out),
        ):
            try:
                accept_pickups(conn, vehicle_id, ticked, now)
            except ValueError as error:
                st.error(sentence(str(error)))
            else:
                st.session_state["dispatched"] = f"Sent {_pickups(count)} to the driver."
                st.rerun()


def _route(conn, vehicle_id, trips, waiting, now):
    """The planned stops in order, when they finish, and where they are."""
    stops = []
    for trip in trips:
        match = waiting[trip.match_id]
        for when, order, kind, side in (
            (trip.pickup_at, 0, "Pick up", "donor"),
            (trip.deliver_at, 1, "Drop off", "receiver"),
        ):
            place = (match[f"{side}_lat"], match[f"{side}_lon"])
            stops.append((when, order, kind, match[f"{side}_name"], place, match))
    stops.sort(key=lambda stop: stop[:2])
    finish = stops[-1][0]
    minutes = round((finish - now).total_seconds() / 60)
    st.markdown(f"**Finished by {clock(finish, now)}**, {span(minutes)} from now")
    table([
        {"Time": clock(when, now), "Stop": kind, "Place": name, "Food": _food(match)}
        for when, _, kind, name, _, match in stops
    ])
    start = free_vehicle(conn, vehicle_id, now)
    maps.route_map((start.lat, start.lon), [stop[4] for stop in stops], key="preview")
    st.caption("Planned times assume straight lines at 25 km/h.")


def leftovers(conn, now: datetime, waiting: dict, ranked: dict) -> None:
    """The waiting pickups no driver is offered: nobody can deliver them, or not yet."""
    nobody = set(undeliverable(conn, now))
    offered = {option.match_id for found in ranked.values() for option in found}
    stuck = [match for match_id, match in waiting.items() if match_id in nobody]
    later = [m for match_id, m in waiting.items() if match_id not in nobody | offered]
    if stuck:
        st.subheader("No driver can deliver these")
        for match in stuck:
            with card(f"stuck_{match['id']}"):
                st.text(_names(match))
                st.caption(_food(match))
                deadline_chip(match["deadline"], now)
                if st.button("Drop delivery", key=f"drop_{match['id']}"):
                    try:
                        drop_undeliverable(conn, match["id"], now)
                    except ValueError as error:
                        st.error(sentence(str(error)))
                    else:
                        st.rerun()
        st.caption("Dropping a delivery returns its food to matching.")
    if later:
        with card("later"):
            st.subheader("Waiting for later")
            st.caption("No driver can take these yet.")
            table([
                {
                    "Food": _food(match),
                    "From": match["donor_name"],
                    "To": match["receiver_name"],
                    "Deliver by": clock(datetime.fromisoformat(match["deadline"]), now),
                }
                for match in later
            ])
