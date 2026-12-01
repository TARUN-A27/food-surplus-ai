from datetime import datetime, time

import streamlit as st

from intake.units import kg_to_meals, meals_to_kg
from match.assignment import travel_minutes
from match.runs import ANSWER_MINUTES
from store import actions, queries
from store.db import database_file
from ui import live, style
from ui.common import (
    CATEGORY_LABELS,
    DIET_LABELS,
    TIER_LABELS,
    TIER_OF_RECEIVER,
    card,
    clock,
    deadline_chip,
    is_urgent,
    quantity,
    sentence,
    time_left,
)

TABS = ["Incoming food", "My needs"]
DIET_CHOICES = {"veg_only": "Veg only", "any": "Veg and non-veg"}
TYPE_LABELS = {
    "ngo": "NGO",
    "animal_shelter": "Animal shelter",
    "compost_unit": "Compost or bio-gas unit",
}


def render(conn, receiver_id: int, now: datetime) -> None:
    me = queries.receiver(conn, receiver_id)
    incoming, needs = st.tabs(TABS)
    with incoming:
        _incoming(conn, me, now)
    with needs:
        _needs(conn, me)


def _describe(match, tier):
    minutes = travel_minutes(
        match["donor_lat"], match["donor_lon"], match["receiver_lat"], match["receiver_lon"]
    )
    st.markdown(
        f"**{CATEGORY_LABELS[match['category']]}, {quantity(match['quantity_kg'], tier)}**"
    )
    # st.text: a stored name is never read as Markdown or turned into a link.
    st.text(f"From {match['donor_name']}")
    st.caption(
        f"{TIER_LABELS[tier]} · {DIET_LABELS[match['diet']]} ·"
        f" about {minutes:.0f} min away"
    )


def _act(action, *arguments):
    """Run an action; show why it was refused, or redraw with the new state."""
    try:
        action(*arguments)
    except ValueError as error:
        st.error(sentence(str(error)))
    else:
        st.rerun()


def _incoming(conn, me, now):
    tier = TIER_OF_RECEIVER[me["type"]]
    matches = queries.matches_for_receiver(conn, me["id"])
    offers = [m for m in matches if m["status"] == "offered"]
    accepted = [m for m in matches if m["status"] == "accepted"]
    if offers:
        st.title(f"{len(offers)} offer{'' if len(offers) == 1 else 's'} waiting for you")
    else:
        st.title("Incoming food")
    main, side = st.columns([2, 1], gap="medium")
    with main:
        if not offers and not accepted:
            st.info("No offers right now.")
        elif not offers:
            st.caption("No offers waiting for an answer.")
        for match in sorted(offers, key=lambda offer: offer["deadline"]):
            _offer(conn, match, tier, now)
    with side:
        if accepted:
            st.subheader("Accepted")
        for match in accepted:
            _on_the_way(conn, match, tier, now)
        _needs_today(me, offers + accepted)


def _offer(conn, match, tier, now):
    urgent = is_urgent(match["deadline"], now)
    box = (
        st.container(border=True, key=f"urgent_{match['id']}")
        if urgent
        else card(f"offer_{match['id']}")
    )
    with box:
        if urgent:
            deadline = datetime.fromisoformat(match["deadline"])
            words, _ = time_left(deadline, now)
            st.html(style.strip(sentence(words), f"Deliver by {clock(deadline, now)}"))
        _describe(match, tier)
        if not urgent:
            deadline_chip(match["deadline"], now)
        waited = (now - datetime.fromisoformat(match["offered_at"])).total_seconds() // 60
        st.caption(f"Answer within {max(ANSWER_MINUTES - int(waited), 1)} minutes.")
        with st.container(horizontal=True):
            if st.button("Accept", key=f"accept_{match['id']}", type="primary"):
                _act(actions.answer_offer, conn, match["id"], True, now)
            if st.button("Reject", key=f"reject_{match['id']}"):
                _act(actions.answer_offer, conn, match["id"], False, now)


def _on_the_way(conn, match, tier, now):
    with card(f"coming_{match['id']}"):
        _describe(match, tier)
        deadline_chip(match["deadline"], now)
        if match["vehicle_id"]:
            st.text(f"Vehicle: {match['vehicle_name']}")
            live.van(database_file(conn), match["id"], "dropoff")
        else:
            st.caption("No driver yet. The coordinator sends one.")
        in_meals = tier == "people"
        offered = match["quantity_kg"]
        amount = st.number_input(
            "Meals received" if in_meals else "Kg received",
            min_value=0 if in_meals else 0.0, step=1 if in_meals else 1.0,
            value=max(kg_to_meals(offered), 1) if in_meals else float(offered),
            key=f"received_{match['id']}",
        )
        if st.button("Confirm received", key=f"confirm_{match['id']}"):
            kg = meals_to_kg(amount) if in_meals else amount
            _act(actions.confirm_received, conn, match["id"], kg, now)


def _needs_today(me, pending):
    """What this receiver has room for, and how much of it is spoken for."""
    tier = TIER_OF_RECEIVER[me["type"]]
    spoken_for = sum(match["quantity_kg"] for match in pending)
    with card("needs_today"):
        st.subheader("Your needs today")
        st.markdown(f"Room for **{quantity(me['capacity_kg'], tier)}**")
        if me["capacity_kg"] > 0:
            st.progress(min(spoken_for / me["capacity_kg"], 1.0))
        st.caption(f"{quantity(spoken_for, tier)} offered or on the way")
        if me["type"] == "ngo":
            st.markdown(f"Food: **{DIET_CHOICES[me['accepts_diet']]}**")
        st.markdown(f"Receiving: **{me['opens']} to {me['closes']}**")
        st.caption("Change these in My needs.")


def _needs(conn, me):
    st.title("My needs")
    st.caption(f"{TYPE_LABELS[me['type']]}. You only get offers that fit these.")
    narrow, _ = st.columns([2, 1], gap="medium")
    with narrow, card("needs"):
        _needs_form(conn, me)


def _needs_form(conn, me):
    in_meals = me["type"] == "ngo"
    shown = kg_to_meals(me["capacity_kg"]) if in_meals else float(me["capacity_kg"])
    capacity = st.number_input(
        "Meals you can take today" if in_meals else "Kilograms you can take today",
        min_value=0 if in_meals else 0.0, value=shown, step=1 if in_meals else 1.0,
        key=f"capacity_{me['id']}",
    )
    accepts = "any"
    if me["type"] == "ngo":
        accepts = st.radio(
            "Food you accept", list(DIET_CHOICES), format_func=DIET_CHOICES.get,
            index=list(DIET_CHOICES).index(me["accepts_diet"]), key=f"accepts_{me['id']}",
            horizontal=True,
        )
    st.markdown("**When you can receive food**")
    start, end = st.columns(2)
    opens = start.time_input(
        "From", value=time.fromisoformat(me["opens"]), key=f"opens_{me['id']}", step=60
    )
    closes = end.time_input(
        "Until", value=time.fromisoformat(me["closes"]), key=f"closes_{me['id']}", step=60
    )
    if st.button("Save needs", type="primary", key=f"save_{me['id']}"):
        # Saving without changing the number must not move it by meal rounding.
        if capacity == shown:
            capacity_kg = me["capacity_kg"]
        else:
            capacity_kg = meals_to_kg(capacity) if in_meals else capacity
        try:
            actions.save_needs(
                conn, me["id"], capacity_kg, f"{opens:%H:%M}", f"{closes:%H:%M}", accepts
            )
        except ValueError as error:
            st.error(sentence(str(error)))
        else:
            st.success("Saved.")
