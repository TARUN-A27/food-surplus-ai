"""Food moving through every screen: what one role does, the others see."""

from datetime import datetime, timedelta

import pytest

from intake.units import IST
from match.runs import ANSWER_MINUTES
from store import actions
from store.db import connect
from test_app import (  # noqa: F401  (database, phone and no_real_model are fixtures)
    add_match,
    add_second_ngo,
    choose,
    database,
    directions,
    launch,
    logins,
    no_real_model,
    open_tab,
    phone,
    planned_match,
    saved,
    sign_in,
    start,
    switch,
    to,
    words,
)


def own_van(path, van=1, ngo=1):
    """Give an NGO the van, so that it is its own driver."""
    conn = connect(path)
    with conn:
        conn.execute("UPDATE vehicles SET receiver_id = ? WHERE id = ?", (ngo, van))
    conn.close()


def titles(app):
    return [title.value for title in app.title]


def infos(app):
    return [info.value for info in app.info]


def counts(app):
    return {metric.label: metric.value for metric in app.metric}


def said(app):
    return [text.value for text in app.text]


def test_food_goes_from_a_supplier_through_every_screen_and_back(database, phone):
    own_van(database)

    app = start("Supplier")  # post
    choose(app)
    app.number_input(key="quantity_people_meals").set_value(20)
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()
    assert app.success
    assert "Pickup time: not planned yet." in words(app)

    switch(app, "Coordinator").button(key="run_matching").click().run()
    assert counts(app)["Offered"] == "1"

    switch(app, "Receiver").button(key="accept_1").click().run()
    assert "No driver yet. The coordinator sends one." in words(app)
    # Not "On the way" before anyone is collecting it.
    assert "Accepted" in [s.value for s in app.subheader]

    switch(app, "Coordinator")
    assert counts(app)["On the way"] == "0"
    assert "1 accepted delivery needs a driver. Send one on the Routes tab." in infos(app)
    app.button(key="accept_pickups").click().run()
    assert [m.value for m in app.success] == ["Sent 1 pickup to the driver."]
    assert counts(app)["On the way"] == "1"
    assert not any("needs a driver" in info for info in infos(app))

    switch(app, "Supplier")
    assert any(t.startswith("Pickup ") and t.endswith(", Sample Van 1") for t in said(app))
    assert any(c.startswith("The driver is not sharing a location.") for c in words(app))

    switch(app, "Driver")  # the stop, then a shared position
    assert "Next: pick up" in [s.value for s in app.subheader]
    assert directions(app) == [to(12.97, 77.59), to(12.97, 77.60)]
    phone.position = {"lat": 12.96, "lon": 77.59, "accuracy": 12}
    app.run()
    phone.position = None

    switch(app, "Supplier")
    assert any(line.startswith("**Arriving about ") for line in words(app))
    switch(app, "Receiver")
    assert "Vehicle: Sample Van 1" in said(app)
    assert "Not picked up yet." in words(app)

    switch(app, "Driver").button(key="picked_1").click().run()
    assert "Next: drop off" in [s.value for s in app.subheader]
    switch(app, "Supplier")
    assert any(c.startswith("Picked up ") for c in words(app))
    switch(app, "Receiver")
    assert any(c.startswith("Picked up ") for c in words(app))
    app.button(key="confirm_1").click().run()
    assert not app.exception

    switch(app, "Driver")
    assert "No stops yet. The coordinator sends pickups to this vehicle." in infos(app)
    switch(app, "Coordinator")
    assert "8 kg kept out of landfill" in titles(app)
    assert counts(app)["On the way"] == "0"
    app.session_state["admin_tab"] = "Food and matches"
    switch(app, "Admin")
    [matches] = [f.value for f in app.dataframe if "Vehicle" in f.value.columns]
    assert list(matches["Status"]) == ["Received"]
    assert saved(database, "SELECT status FROM batches")[0] == "done"


def test_a_refused_offer_goes_to_the_next_ngo_and_each_screen_opens_where_the_work_is(
    database, phone
):
    own_van(database)
    add_second_ngo(database)  # farther away, with Sample Van 2
    conn = connect(database)
    with conn:
        add_match(conn, 8, 8)
    conn.close()

    app = switch(start("Supplier"), "Receiver")
    app.button(key="reject_1").click().run()
    switch(app, "Coordinator").button(key="run_matching").click().run()

    switch(app, "Receiver")  # opens on the receiver that has an offer
    assert app.selectbox(key="receiver").value == 2
    app.button(key="accept_2").click().run()

    switch(app, "Coordinator")
    assert app.selectbox(key="dispatch_driver").value == 2
    app.button(key="accept_pickups").click().run()

    switch(app, "Driver")  # opens on the vehicle that has stops
    assert app.selectbox(key="vehicle").value == 2
    assert "Sample Shelter 2" in said(app)


@pytest.mark.parametrize(
    "tier, category, receiver_type, vehicle_use",
    [("animals", "bread", "animal_shelter", "food"), ("compost", "scraps", "compost_unit", "waste")],
)
def test_animal_food_and_compost_travel_on_shared_vehicles(
    tier, category, receiver_type, vehicle_use, database, phone
):
    own_van(database)  # the NGO's van may not carry them
    conn = connect(database)
    now = datetime.now(IST)
    with conn:
        conn.execute(
            "INSERT INTO receivers VALUES (2, 'Sample Place 2', ?, 12.97, 77.60, 500,"
            " '00:00', '23:59', 'any')", (receiver_type,),
        )
        conn.execute(
            "INSERT INTO vehicles VALUES (2, 'Sample Shared 2', 500, 0, ?, 12.97, 77.59, NULL)",
            (vehicle_use,),
        )
        conn.execute(
            "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at,"
            " storage, feed_check, deadline) VALUES (1, ?, ?, 'veg', 8, ?, 'room', ?, ?)",
            (tier, category, now.isoformat(), int(tier == "animals"),
             (now + timedelta(hours=12)).isoformat()),
        )
    conn.close()

    app = switch(start("Supplier"), "Coordinator")
    app.button(key="run_matching").click().run()
    switch(app, "Receiver").button(key="accept_1").click().run()
    switch(app, "Coordinator")
    assert app.selectbox(key="dispatch_driver").value == 2
    app.button(key="accept_pickups").click().run()
    switch(app, "Driver")

    assert app.selectbox(key="vehicle").value == 2
    assert "Next: pick up" in [s.value for s in app.subheader]


def test_matching_again_says_why_there_is_nothing_new(database):
    conn = connect(database)
    with conn:
        add_match(conn, 20, 8)  # 12 kg left, and the only receiver has no room for it
        conn.execute("UPDATE receivers SET capacity_kg = 8")
    conn.close()
    app = switch(start("Supplier"), "Coordinator")
    app.button(key="run_matching").click().run()

    [message] = [m.value for m in app.success]
    assert message == "No new offers: no receiver can take what is left right now."
    assert f"Each receiver answers on the Receiver screen within {ANSWER_MINUTES} minutes." in [
        c.value for c in app.caption
    ]


def test_matching_with_everything_offered_says_so(database):
    app = switch(start("Supplier"), "Coordinator")
    app.button(key="run_matching").click().run()

    [message] = [m.value for m in app.success]
    assert message == "No new offers: everything open is already offered or taken."


def test_a_driver_the_admin_adds_for_an_ngo_is_the_one_the_coordinator_can_send(database, phone):
    conn = connect(database)
    with conn:
        add_match(conn, 8, 8, "accepted")
    conn.close()

    app = open_tab(switch(start("Supplier"), "Admin"), "Vehicles")
    app.text_input(key="add_vehicles_name").set_value("Sample NGO Van")
    app.selectbox(key="add_vehicles_receiver_id").set_value(1)
    app.button(key="add_vehicles_submit").click().run()
    assert saved(database, "SELECT receiver_id FROM vehicles WHERE id = 2")[0] == 1

    switch(app, "Coordinator")
    [drivers] = [f.value for f in app.dataframe if "Waiting" in f.value.columns]
    assert list(drivers["Driver"]) == ["Sample NGO Van"]  # the shared van no longer may
    app.button(key="accept_pickups").click().run()
    switch(app, "Driver")
    assert app.selectbox(key="vehicle").value == 2


def test_the_same_journey_works_when_everyone_signs_in_to_their_own_screen(logins, database):
    own_van(database)

    def screen(role):
        return sign_in(launch(), f"{role}1")

    app = screen("supplier")
    choose(app)
    app.number_input(key="quantity_people_meals").set_value(20)
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()
    assert app.success

    screen("coordinator").button(key="run_matching").click().run()
    screen("receiver").button(key="accept_1").click().run()
    screen("coordinator").button(key="accept_pickups").click().run()
    screen("driver").button(key="picked_1").click().run()
    app = screen("receiver")
    assert any(c.startswith("Picked up ") for c in words(app))
    app.button(key="confirm_1").click().run()

    assert "8 kg kept out of landfill" in titles(screen("coordinator"))
    assert "No stops yet. The coordinator sends pickups to this vehicle." in infos(screen("driver"))


# --- a position too rough to be the driver's place ---


def share_roughly(path, metres=96_000):
    conn = connect(path)
    actions.save_position(conn, 1, 13.2, 77.1, metres, datetime.now(IST))
    conn.close()


@pytest.mark.parametrize("role", ["Supplier", "Receiver"])
def test_a_rough_position_is_not_shown_as_where_the_driver_is(role, database, phone):
    planned_match(database)
    share_roughly(database)
    app = switch(start("Supplier"), role)

    assert any(
        line.startswith("The driver's location is too rough to show.") for line in words(app)
    )
    assert not any(line.startswith("**Arriving") for line in words(app))


def test_the_driver_is_told_a_rough_position_is_not_used(database, phone):
    planned_match(database)
    share_roughly(database)
    app = switch(start("Supplier"), "Driver")

    [warning] = [w.value for w in app.warning]
    assert "too rough to use (about 96 km)" in warning and "A phone with GPS" in warning
    assert any("from your vehicle's start" in line for line in words(app))
    assert not any("from you**" in line or "by road from you" in line for line in words(app))


def test_after_a_pickup_with_no_good_position_the_distance_is_from_that_pickup(database, phone):
    conn = connect(database)
    with conn:
        conn.execute("UPDATE vehicles SET start_lon = 77.60")  # it waits where it drops off
    conn.close()
    match = planned_match(database)
    app = switch(start("Supplier"), "Driver")
    app.button(key=f"picked_{match}").click().run()

    assert any(
        "1.1 km, about 3 min** in a straight line from your last pickup" in line
        for line in words(app)
    )


def test_the_supplier_screen_opens_on_a_kitchen_whose_food_is_being_collected(database, phone):
    conn = connect(database)
    with conn:
        conn.execute("INSERT INTO donors VALUES (2, 'Sample Donor 2', 12.97, 77.58)")
        add_match(conn, 8, 8, "offered")  # donor 1: only an offer
        add_match(conn, 8, 8, "accepted", donor=2)
    conn.close()

    app = start("Supplier")

    assert app.selectbox(key="donor").value == 2
