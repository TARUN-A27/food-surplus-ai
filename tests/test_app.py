import json
import re
from datetime import datetime, time, timedelta
from types import SimpleNamespace

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from intake.units import IST
from route import roads
from route.runs import accept_pickups
from store import actions, auth, manage
from store.db import connect, create_schema
from test_photo_classifier import favouring
from ui import driver, food_photo, maps

TABS = {
    "Supplier": ["Post surplus", "My donations"],
    "Receiver": ["Incoming food", "My needs"],
    "Coordinator": ["Matches", "Routes", "Impact"],
    "Admin": ["Overview", "Donors", "Receivers", "Vehicles", "Accounts", "Food and matches"],
}


@pytest.fixture(autouse=True)
def no_real_model(monkeypatch):
    monkeypatch.setenv("FOOD_TEXT_MODEL", "off")


@pytest.fixture
def database(tmp_path, monkeypatch):
    """One donor, one NGO open all day and one insulated van, in a temporary database."""
    path = tmp_path / "app.db"
    conn = connect(path)
    create_schema(conn)
    conn.execute("INSERT INTO donors VALUES (1, 'Sample Donor 1', 12.97, 77.59)")
    conn.execute(
        "INSERT INTO receivers VALUES (1, 'Sample Shelter 1', 'ngo', 12.97, 77.60, 100,"
        " '00:00', '23:59', 'any')"
    )
    conn.execute("INSERT INTO vehicles VALUES (1, 'Sample Van 1', 500, 1, 'food', 12.97, 77.59, NULL)")
    conn.commit()
    conn.close()
    monkeypatch.setenv("FOOD_DB", str(path))
    return path


def saved(path, sql):
    conn = connect(path)
    try:
        return conn.execute(sql).fetchone()
    finally:
        conn.close()


def start(role):
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    return switch(app, role)


def switch(app, role):
    app.segmented_control(key="role").set_value(role).run()
    assert not app.exception
    return app


def drawn_html(app):
    """Every piece of HTML the screen draws, as one string."""
    return "\n".join(block.proto.body for block in app.get("html"))


@pytest.mark.parametrize("role", list(TABS))
def test_role_shows_its_tabs_and_sample_label(role, database):
    app = start(role)

    assert [tab.label for tab in app.tabs] == TABS[role]
    assert "Sample data (synthetic)" in [c.value for c in app.caption]


@pytest.mark.parametrize("role", list(TABS))
def test_each_screen_has_one_page_title(role, database):
    # The Admin screen draws only the tab that is chosen; the others draw all their tabs.
    assert len(start(role).title) == (1 if role == "Admin" else len(TABS[role]))


def test_the_app_is_named_sur_plus_and_has_no_sidebar(database):
    app = start("Supplier")

    assert "sur<sup>+</sup>" in drawn_html(app)
    assert len(app.sidebar) == 0


def test_the_models_load_in_the_background_only_when_asked_and_once(database, monkeypatch):
    # run-local.ps1 asks (FOOD_WARM_MODELS=1), so the first photo or recording does not wait.
    from time import sleep

    from intake import clip_scorer, speech

    loaded = []
    monkeypatch.setattr(clip_scorer, "_load", lambda: loaded.append("photo"))
    monkeypatch.setattr(speech, "_load", lambda: loaded.append("voice"))

    monkeypatch.delenv("FOOD_WARM_MODELS", raising=False)
    st.cache_resource.clear()
    start("Supplier")
    sleep(0.5)
    assert loaded == []

    monkeypatch.setenv("FOOD_WARM_MODELS", "1")
    st.cache_resource.clear()
    start("Supplier")
    for _ in range(100):
        if len(loaded) == 2:
            break
        sleep(0.05)
    assert loaded == ["photo", "voice"]

    start("Supplier")  # the next visitor: the server has them already
    sleep(0.3)
    assert loaded == ["photo", "voice"]
    st.cache_resource.clear()


def choose(app, category="cooked_meal", tier="people"):
    app.selectbox(key=f"category_{tier}").set_value(category)
    app.radio(key="diet").set_value("veg")


def test_posting_without_the_safety_tick_names_it(database):
    app = start("Supplier")
    choose(app)
    app.number_input(key="quantity_people_meals").set_value(20.0)
    app.button(key="confirm_batch").click().run()

    assert any("untouched and safe" in error.value for error in app.error)
    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 0


@pytest.mark.parametrize(
    "unit, typed, shown",
    [("meals", 25000, "**25,000 meals, 10,000 kg**"), ("kg", 12.0, "**30 meals, 12 kg**")],
)
def test_the_summary_gives_food_for_people_in_meals_and_kg(unit, typed, shown, database):
    app = start("Supplier")
    app.radio(key="unit").set_value(unit).run()
    app.number_input(key=f"quantity_people_{unit}").set_value(typed).run()

    assert shown in [block.value for block in app.markdown]


def test_a_cooked_time_later_than_now_means_yesterday(database):
    app = start("Supplier")
    app.radio(key="tier").set_value("compost").run()
    later = (datetime.now(IST) + timedelta(hours=1)).time().replace(second=0, microsecond=0)
    choose(app, "scraps", "compost")
    app.number_input(key="quantity_compost_kg").set_value(5.0)
    app.time_input(key="cooked").set_value(later)
    app.checkbox(key="tick_compost_0").check()
    app.button(key="confirm_batch").click().run()

    assert not app.error
    cooked = datetime.fromisoformat(saved(database, "SELECT cooked_at FROM batches")[0])
    assert timedelta(hours=22) < datetime.now(IST) - cooked < timedelta(hours=24)


def test_a_long_history_is_cut_to_twenty_without_hiding_a_live_batch(database):
    conn = connect(database)
    now = datetime.now(IST)
    with conn:
        for status, deadline in [("open", now + timedelta(hours=2))] + [("done", now)] * 25:
            conn.execute(
                "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at,"
                " storage, feed_check, deadline, status)"
                " VALUES (1, 'people', 'bread', 'veg', 5, ?, 'room', 0, ?, ?)",
                (now.isoformat(), deadline.isoformat(), status),
            )
    conn.close()
    captions = [c.value for c in start("Supplier").caption]

    assert "Showing 20 of 26 batches, open ones first." in captions
    assert "Pickup time: not planned yet." in captions


def add_match(conn, kg, offered_kg, status="offered", minutes=120, donor=1, receiver=1):
    """One open batch of bread for people, with one match to a receiver. Returns its id."""
    now = datetime.now(IST)
    batch_id = conn.execute(
        "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at,"
        " storage, feed_check, deadline)"
        " VALUES (?, 'people', 'bread', 'veg', ?, ?, 'room', 0, ?)",
        (donor, kg, now.isoformat(), (now + timedelta(minutes=minutes)).isoformat()),
    ).lastrowid
    return conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, offered_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (batch_id, receiver, offered_kg, status, now.isoformat()),
    ).lastrowid


@pytest.mark.parametrize("role, other_party", [("Supplier", "receivers"), ("Receiver", "donors")])
def test_a_name_with_markdown_and_links_is_shown_as_typed(role, other_party, database):
    name = "**Bold** ![x](https://example.com/p.png)"
    conn = connect(database)
    with conn:
        conn.execute(f"UPDATE {other_party} SET name = ?", (name,))
        add_match(conn, 8, 8)
    conn.close()
    app = start(role)

    assert any(name in block.value for block in app.text)
    assert not any("example.com" in block.value for block in (*app.markdown, *app.caption))


@pytest.mark.parametrize("role, other_party", [("Supplier", "receivers"), ("Receiver", "donors")])
def test_a_name_holding_html_is_shown_as_typed_and_never_drawn(role, other_party, database):
    name = "<img src=x onerror=alert(1)>"
    conn = connect(database)
    with conn:
        conn.execute(f"UPDATE {other_party} SET name = ?", (name,))
        add_match(conn, 8, 8, minutes=20)
    conn.close()
    app = start(role)

    assert any(name in block.value for block in app.text)
    assert "onerror" not in drawn_html(app)
    assert not any("onerror" in block.value for block in (*app.markdown, *app.caption))


@pytest.mark.parametrize("minutes, urgent", [(20, True), (120, False)])
def test_an_offer_close_to_its_deadline_wears_a_strip(minutes, urgent, database):
    conn = connect(database)
    with conn:
        add_match(conn, 8, 8, minutes=minutes)
    conn.close()
    app = start("Receiver")

    assert ('class="strip"' in drawn_html(app)) is urgent
    assert "1 offer waiting for you" in [title.value for title in app.title]


def test_your_needs_today_counts_offered_and_accepted_food(database):
    conn = connect(database)
    with conn:
        add_match(conn, 8, 8)
    conn.close()
    app = start("Receiver")

    assert "20 meals offered or on the way" in [c.value for c in app.caption]


def test_the_matches_headline_and_counts(database):
    conn = connect(database)
    with conn:
        add_match(conn, 20, 8)  # 12 kg still waiting, 8 kg offered
    conn.close()
    app = start("Coordinator")

    assert "1 batch needs an offer" in [title.value for title in app.title]
    assert [(m.label, m.value) for m in app.metric] == [
        ("Waiting", "1"),
        ("Offered", "1"),
        ("On the way", "0"),
        ("Expired", "0"),
    ]


def test_with_nothing_confirmed_the_impact_says_zero(database):
    app = start("Coordinator")

    assert "0 kg kept out of landfill" in [title.value for title in app.title]
    assert "Nothing confirmed yet." in [c.value for c in app.caption]


def test_a_sliver_too_small_to_offer_is_not_listed_as_waiting(database):
    conn = connect(database)
    with conn:
        add_match(conn, 10.1, 10, "accepted")
    conn.close()
    app = start("Coordinator")

    assert "Everything open has been offered." in [c.value for c in app.caption]


def test_the_coordinator_sees_status_and_deadline_first(database):
    conn = connect(database)
    with conn:
        add_match(conn, 8, 8)
    conn.close()
    [offers] = [f.value for f in start("Coordinator").dataframe if "Status" in f.value.columns]

    assert list(offers.columns[:2]) == ["Status", "Deliver by"]


def test_a_long_name_cannot_push_the_amounts_out_of_a_table(database):
    conn = connect(database)
    with conn:
        add_match(conn, 8, 4)  # leaves food waiting
        add_match(conn, 8, 8, "accepted")
        too_big = add_match(conn, 600, 600, "accepted")  # the van takes 500 kg
        add_match(conn, 8, 8, "received")
        conn.execute(
            "UPDATE matches SET received_kg = 8, received_at = offered_at WHERE status = 'received'"
        )
    conn.close()
    app = start("Coordinator")
    app.button(key="accept_pickups").click().run()
    app.button(key=f"drop_{too_big}").click().run()

    capped = []
    for frame in app.dataframe:
        settings = json.loads(frame.proto.columns or "{}")
        for column in frame.value.columns:
            if column in ("Supplier", "From", "To", "Place"):
                assert settings.get(column, {}).get("width") == "medium", column
                capped.append(column)
    # waiting, offers, one route, dropped and confirmed
    assert sorted(capped) == ["From"] * 3 + ["Place"] + ["Supplier"] + ["To"] * 3
    # The confirmed table sits in a narrower column, so the amount comes before the names.
    [confirmed] = [f.value for f in app.dataframe if "Received" in f.value.columns]
    assert list(confirmed.columns) == ["Received", "For", "Quantity", "From", "To"]


def test_the_routes_tab_says_when_nothing_is_accepted(database):
    assert "Nothing accepted yet." in [info.value for info in start("Coordinator").info]


# --- the coordinator takes pickups for a driver ---


def seeded_pickups(path, *matches):
    """Accepted matches in the app's database; each is a dict for add_match."""
    conn = connect(path)
    with conn:
        conn.execute("INSERT INTO donors VALUES (2, 'Sample Donor 2', 12.97, 77.58)")
        ids = [add_match(conn, 8, 8, "accepted", **match) for match in matches]
    conn.close()
    return ids


def add_second_ngo(path):
    """Sample Shelter 2, with Sample Van 2 of its own."""
    conn = connect(path)
    with conn:
        conn.execute(
            "INSERT INTO receivers VALUES (2, 'Sample Shelter 2', 'ngo', 12.97, 77.61, 100,"
            " '00:00', '23:59', 'any')"
        )
        conn.execute(
            "INSERT INTO vehicles VALUES (2, 'Sample Van 2', 500, 1, 'food', 12.97, 77.61, 2)"
        )
    conn.close()


def ticks(app):
    return {box.key: box.value for box in app.checkbox if box.key.startswith("take_")}


def accept_button(app):
    return app.button(key="accept_pickups")


def test_the_best_plan_is_ticked_and_only_the_best_three_are_marked(database):
    ids = seeded_pickups(database, {}, {"donor": 2}, {}, {"donor": 2})
    app = start("Coordinator")

    assert ticks(app) == {f"take_1_{match}": True for match in ids}
    marked = [m.value for m in app.markdown if "Best " in m.value]
    assert len(marked) == 3 and "Best 1" in marked[0]
    assert accept_button(app).label == "Accept 4 pickups"
    [stops] = [f.value for f in app.dataframe if "Stop" in f.value.columns]
    assert list(stops["Stop"]).count("Pick up") == 4


def test_unticking_changes_what_would_be_accepted_and_the_best_plan_ticks_it_again(database):
    first, second = seeded_pickups(database, {}, {"donor": 2})
    app = start("Coordinator")
    app.checkbox(key=f"take_1_{second}").uncheck().run()
    assert accept_button(app).label == "Accept 1 pickup"

    app.checkbox(key=f"take_1_{first}").uncheck().run()
    assert not [b for b in app.button if b.key == "accept_pickups"]
    assert "Tick a pickup to see the route." in [c.value for c in app.caption]

    app.button(key="use_best_1").click().run()
    assert ticks(app) == {f"take_1_{first}": True, f"take_1_{second}": True}


def test_accepting_sends_the_ticked_pickups_and_the_supplier_sees_the_pickup(database):
    first, second = seeded_pickups(database, {}, {"donor": 2})
    app = start("Coordinator")
    app.checkbox(key=f"take_1_{second}").uncheck().run()
    accept_button(app).click().run()

    assert not app.exception
    assert [m.value for m in app.success] == ["Sent 1 pickup to the driver."]
    assert list(ticks(app)) == [f"take_1_{second}"]  # the accepted one has left the list
    assert saved(database, f"SELECT vehicle_id FROM matches WHERE id = {first}")[0] == 1
    assert saved(database, f"SELECT vehicle_id FROM matches WHERE id = {second}")[0] is None
    assert "Sample Van 1" in [text.value for text in app.text]

    switch(app, "Supplier")
    [pickup] = [t.value for t in app.text if t.value.startswith("Pickup ")]
    assert pickup.endswith(", Sample Van 1")


def test_a_pickup_that_cannot_be_fitted_in_is_named_and_accept_is_off(database):
    first, second = seeded_pickups(database, {"minutes": 10}, {"donor": 2, "minutes": 20})
    app = start("Coordinator")
    assert ticks(app) == {f"take_1_{first}": True, f"take_1_{second}": False}

    app.checkbox(key=f"take_1_{second}").check().run()

    assert [w.value for w in app.warning] == [
        "Not all of these can be delivered in time. Untick one:"
    ]
    assert "Sample Donor 2 → Sample Shelter 1" in [t.value for t in app.text]
    assert accept_button(app).proto.disabled
    assert saved(database, "SELECT count(*) FROM matches WHERE vehicle_id IS NOT NULL")[0] == 0


def waiting_table(app):
    return [f.value for f in app.dataframe if "Waiting" in f.value.columns]


def test_the_drivers_with_pickups_are_listed_and_the_list_follows_an_accept(database):
    seeded_pickups(database, {}, {"donor": 2})
    app = start("Coordinator")
    [drivers] = waiting_table(app)
    assert drivers.to_dict("records") == [
        {"Driver": "Sample Van 1", "NGO": "Shared", "Waiting": 2}
    ]
    # The count comes before the NGO's name, so a phone shows it without scrolling.
    assert list(drivers.columns) == ["Driver", "Waiting", "NGO"]
    # A count in the picker's own words would go stale in the browser, so it holds none.
    assert app.selectbox(key="dispatch_driver").options == ["Sample Van 1 · Shared"]

    accept_button(app).click().run()

    assert not waiting_table(app)


def test_an_ngos_driver_with_pickups_is_listed_and_chosen_before_a_shared_one(database):
    add_second_ngo(database)
    seeded_pickups(database, {}, {"donor": 2}, {"receiver": 2})
    app = start("Coordinator")

    [drivers] = waiting_table(app)
    assert list(drivers["Driver"]) == ["Sample Van 2", "Sample Van 1"]
    assert app.selectbox(key="dispatch_driver").value == 2


def test_the_first_driver_with_pickups_is_chosen_and_stays_chosen(database):
    add_second_ngo(database)
    seeded_pickups(database, {"receiver": 2}, {"receiver": 2, "donor": 2})
    app = start("Coordinator")
    driver_pick = app.selectbox(key="dispatch_driver")
    assert driver_pick.value == 2
    assert "Sample Van 2 · Sample Shelter 2" in driver_pick.options

    app.checkbox(key=[k for k in ticks(app)][0]).uncheck().run()
    accept_button(app).click().run()
    assert app.selectbox(key="dispatch_driver").value == 2

    app.selectbox(key="dispatch_driver").set_value(1).run()
    assert ticks(app) == {}
    assert any(
        i.value.startswith("No pickups waiting for this driver.") for i in app.info
    )


def test_a_pickup_nobody_can_deliver_can_be_dropped(database):
    conn = connect(database)
    with conn:
        match = add_match(conn, 600, 600, "accepted")  # the only van takes 500 kg
    conn.close()
    app = start("Coordinator")
    assert "No driver can deliver these" in [title.value for title in app.subheader]

    app.button(key=f"drop_{match}").click().run()

    assert not app.exception
    assert "Dropped" in [title.value for title in app.subheader]
    [offers] = [f.value for f in app.dataframe if "Status" in f.value.columns]
    assert list(offers["Status"]) == ["Dropped"]  # the Matches tab is up to date too


def test_a_pickup_no_driver_can_take_yet_is_listed_as_waiting(database):
    opens = datetime.now(IST) + timedelta(hours=4)  # past the planner's 3 hours of waiting
    if f"{opens:%H:%M}" == "23:59":
        opens -= timedelta(minutes=1)
    conn = connect(database)
    with conn:
        conn.execute(
            "UPDATE receivers SET opens = ?, closes = ?",
            (f"{opens:%H:%M}", f"{opens + timedelta(minutes=1):%H:%M}"),
        )
        add_match(conn, 8, 8, "accepted", minutes=30 * 60)
    conn.close()
    app = start("Coordinator")

    assert "Waiting for later" in [title.value for title in app.subheader]
    assert not [b for b in app.button if b.key.startswith(("drop_", "accept_"))]


@pytest.mark.parametrize("party", ["donors", "receivers"])
@pytest.mark.parametrize(
    "name", ["**Bold** ![x](https://example.com/p.png)", "<img src=x onerror=alert(1)>"]
)
def test_the_coordinators_pickups_show_a_name_as_typed(party, name, database):
    conn = connect(database)
    with conn:
        conn.execute(f"UPDATE {party} SET name = ?", (name,))
        add_match(conn, 8, 8, "accepted")
        add_match(conn, 600, 600, "accepted")  # listed as one nobody can deliver
    conn.close()
    app = start("Coordinator")

    assert any(name in block.value for block in app.text)
    assert "onerror" not in drawn_html(app)
    shown = [block.value for block in (*app.markdown, *app.caption)]
    assert not any("example.com" in value or "onerror" in value for value in shown)


@pytest.mark.parametrize("role", ["Supplier", "Receiver"])
def test_an_empty_database_says_how_to_load_data(role, tmp_path, monkeypatch):
    conn = connect(tmp_path / "empty.db")
    create_schema(conn)
    conn.commit()
    conn.close()
    monkeypatch.setenv("FOOD_DB", str(tmp_path / "empty.db"))
    app = start(role)

    assert any("python -m store.db" in info.value for info in app.info)


def test_a_posted_batch_says_so_and_returns_to_an_empty_first_step(database):
    # The message used to sit under the Confirm button for one run and the filled form stayed:
    # it looked as if nothing had happened, and another tap posted the same food again.
    app = start("Supplier")
    app.button(key="to_food").click().run()  # step 2
    choose(app)
    app.number_input(key="quantity_people_meals").set_value(20)
    app.button(key="to_confirm").click().run()  # step 3
    assert app.session_state["step"] == 3
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()

    assert not app.exception and not app.error
    assert [s.value for s in app.success][0].startswith("Batch 1 posted. Deliver by ")
    # ... and a pop-up says it too, with an OK that closes it.
    assert len(app.get("dialog")) == 1
    assert any(m.value.startswith("Batch 1 posted. Deliver by ") for m in app.markdown)
    assert "posted_ok" in {b.key for b in app.button}
    assert [t.value for t in app.title][0] == "Who is it for?"  # step 1, as on a first visit
    assert app.session_state["step"] == 1
    assert app.radio(key="diet").value is None
    assert app.selectbox(key="category_people").value is None
    assert app.number_input(key="quantity_people_meals").value is None

    app.button(key="posted_ok").click().run()  # OK closes the pop-up
    assert not app.get("dialog") and not app.exception

    app.button(key="confirm_batch").click().run()  # nothing is left to post
    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 1


def test_one_batch_goes_from_post_to_receipt_and_the_counter_moves(database):
    app = start("Supplier")
    choose(app)
    app.number_input(key="quantity_people_meals").set_value(20)
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()
    assert app.success

    switch(app, "Coordinator").button(key="run_matching").click().run()
    assert saved(database, "SELECT status, quantity_kg FROM matches")[:] == ("offered", 8.0)

    switch(app, "Receiver").button(key="accept_1").click().run()
    meals = app.number_input(key="received_1").value
    assert (meals, type(meals)) == (20, int)  # whole meals, not 20.00
    app.button(key="confirm_1").click().run()
    assert not app.exception
    assert saved(database, "SELECT status FROM batches")[0] == "done"

    switch(app, "Coordinator")
    assert "8 kg kept out of landfill" in [title.value for title in app.title]


def hidden(app):
    """The posting steps the stylesheet hides."""
    return [n for n in (1, 2, 3) if f".st-key-step_{n}" in drawn_html(app).split("<style>")[-1]]


def at_step_two(app):
    app.button(key="to_food").click().run()
    return app


def test_posting_starts_at_step_one_and_continue_moves_on(database):
    app = start("Supplier")
    assert hidden(app) == [2, 3]

    assert hidden(at_step_two(app)) == [1, 3]


def test_continue_names_every_missing_detail_and_stays(database):
    app = at_step_two(start("Supplier"))
    app.button(key="to_confirm").click().run()

    assert [error.value for error in app.error] == [
        "Choose a category",
        "Choose veg or non-veg",
        "Enter a quantity.",
    ]
    assert hidden(app) == [1, 3]


def test_values_survive_moving_between_steps(database):
    app = at_step_two(start("Supplier"))
    choose(app)
    app.number_input(key="quantity_people_meals").set_value(20)
    app.button(key="to_confirm").click().run()
    assert hidden(app) == [1, 2]
    assert "Deliver by" in drawn_html(app)

    app.button(key="back_to_food").click().run()
    app.button(key="back_to_tier").click().run()
    assert hidden(app) == [2, 3]
    assert values(app, "people") == ("cooked_meal", "veg", 20)


def test_coming_back_to_the_supplier_starts_at_step_one(database):
    app = at_step_two(start("Supplier"))
    switch(app, "Coordinator")
    switch(app, "Supplier")

    assert hidden(app) == [2, 3]


class Upload:
    """What Streamlit hands back for an uploaded file. AppTest cannot upload one."""

    file_id = "photo-1"

    def getvalue(self):
        return b"photo"


@pytest.fixture
def photo(monkeypatch):
    """Make the Supplier screen see an uploaded photo, scored by the function you pass."""

    def upload(scorer):
        monkeypatch.setattr(food_photo, "_model_installed", lambda: True)
        monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: Upload())
        monkeypatch.setattr(food_photo, "score_photo", scorer)

    return upload


@pytest.fixture
def card_photo(monkeypatch):
    """Make one food card's photo box, named by its key, see an upload; the others stay empty."""

    def upload(key, scorer):
        monkeypatch.setattr(food_photo, "_model_installed", lambda: True)
        monkeypatch.setattr(
            st, "file_uploader",
            lambda *args, **kwargs: Upload() if kwargs.get("key") == key else None,
        )
        monkeypatch.setattr(food_photo, "score_photo", scorer)

    return upload


def test_a_photo_fills_the_category_and_diet_and_shows_its_confidence(database, photo):
    photo(favouring("gravy_dairy", "non_veg"))
    app = start("Supplier")

    assert app.selectbox(key="category_people").value == "gravy_dairy"
    assert app.radio(key="diet").value == "non_veg"
    assert app.radio(key="tier").value == "people"  # a photo never picks the tier
    assert any("Confidence: category 100%, diet 100%" in c.value for c in app.caption)
    assert not app.warning


def test_an_unsure_photo_asks_the_person_to_check(database, photo):
    photo(lambda image, phrases: [0.0] * len(phrases))
    app = start("Supplier")

    assert any("Check the category and diet yourself" in w.value for w in app.warning)


def test_a_plate_scraps_photo_waits_for_the_compost_tier(database, photo):
    photo(favouring("scraps", "veg"))
    app = start("Supplier")
    assert app.selectbox(key="category_people").value is None
    assert any("Choose Compost" in info.value for info in app.info)

    app.radio(key="tier").set_value("compost").run()
    assert app.selectbox(key="category_compost").value == "scraps"


def test_a_file_that_is_not_a_photo_is_named_and_the_form_still_works(database, photo):
    def refuse(image, phrases):
        raise ValueError("that file is not a readable photo")

    photo(refuse)
    app = start("Supplier")

    assert [error.value for error in app.error] == ["That file is not a readable photo"]
    assert app.selectbox(key="category_people").value is None


def test_without_the_photo_extra_the_screen_says_how_to_turn_it_on(database, monkeypatch):
    monkeypatch.setattr(food_photo, "_model_installed", lambda: False)
    app = start("Supplier")

    assert any("uv sync --extra photo" in c.value for c in app.caption)


# With a model server (FOOD_MODEL_URL) the photo and the voice are read there, so a host too small
# for PyTorch can offer both.


@pytest.fixture
def model_server(monkeypatch):
    monkeypatch.setenv("FOOD_MODEL_URL", "https://models.example.com")


def sent_photo(monkeypatch, data=b"photo"):
    """The picker as a browser fills it: the shrunk photo as base64, once. AppTest runs no JavaScript."""
    import base64

    waiting = {"photo": {"name": "a.jpg", "data": base64.b64encode(data).decode()}}
    monkeypatch.setattr(
        food_photo, "_PICKER", lambda **kwargs: SimpleNamespace(photo=waiting.pop("photo", None))
    )


def test_with_a_model_server_the_photo_is_picked_in_the_page_not_uploaded(database, model_server):
    app = start("Supplier")

    assert not app.get("file_uploader")  # an uploader loses its file between copies of the app
    assert "sur_photo_picker" in [e.proto.component_name for e in app.get("bidi_component")]
    assert any("sent to the model server" in c.value for c in app.caption)
    assert not any("Photo suggestions are off" in c.value for c in app.caption)


def test_a_picked_photo_is_read_like_an_uploaded_one_and_can_be_removed(
    database, model_server, monkeypatch
):
    monkeypatch.setattr(food_photo, "score_photo", favouring("gravy_dairy", "non_veg"))
    sent_photo(monkeypatch)
    app = start("Supplier")

    assert app.selectbox(key="category_people").value == "gravy_dairy"
    assert any("Confidence: category 100%, diet 100%" in c.value for c in app.caption)
    app.run()  # the component sends a photo once; the page keeps it
    assert any("Photo guess" in m.value for m in app.markdown)

    app.button(key="photo_remove").click().run()
    assert not any("Photo guess" in m.value for m in app.markdown)
    assert "photo_remove" not in {b.key for b in app.button}


@pytest.mark.parametrize("sent", [None, "not base64!", "", 5, {"data": 5}])
def test_a_picker_that_sends_nothing_usable_changes_nothing(database, model_server, monkeypatch, sent):
    monkeypatch.setattr(
        food_photo, "_PICKER",
        lambda **kwargs: SimpleNamespace(photo=sent if not isinstance(sent, dict) else sent),
    )
    app = start("Supplier")

    assert not app.exception and not app.error
    assert "photo_remove" not in {b.key for b in app.button}


def test_with_a_model_server_the_microphone_is_offered_and_says_where_the_words_go(
    database, model_server
):
    app = start("Supplier")

    assert any("turned into text on the model server" in c.value for c in app.caption)
    assert not any("Voice is off" in c.value for c in app.caption)


def test_a_quantity_far_from_the_photos_size_warns_with_a_range_but_can_still_be_posted(
    database, photo
):
    photo(favouring("bread", "veg", size="small"))
    app = start("Supplier")
    assert any("Size guess: about 0.4 to 3 kg" in c.value for c in app.caption)

    app.number_input(key="quantity_people_meals").set_value(200).run()  # 200 meals is 80 kg
    [warning] = [w.value for w in app.warning]
    assert "you entered 200 meals (80 kg)" in warning
    assert "0.4 to 3 kg (1 to 8 meals)" in warning
    # It asks for another photo, and shows the photo's range but never tells them what to enter.
    assert warning.endswith("Upload a different photo, or check the quantity.")

    app.radio(key="diet").set_value("veg")  # a photo never fills veg
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()  # a person decides: the warning does not block
    assert app.success
    assert saved(database, "SELECT quantity_kg FROM batches")[0] == 80.0


def test_too_little_for_a_large_photo_is_named_in_kg(database, photo):
    photo(favouring("scraps", "veg", size="large"))
    app = start("Supplier")
    app.radio(key="tier").set_value("compost").run()
    app.number_input(key="quantity_compost_kg").set_value(5.0).run()

    assert [w.value for w in app.warning] == [
        "The photo suggests about 20 kg or more, but you entered 5 kg."
        " Upload a different photo, or check the quantity."
    ]


def test_a_quantity_inside_the_photos_range_gets_no_warning(database, photo):
    photo(favouring("bread", "veg", size="small"))
    app = start("Supplier")
    app.number_input(key="quantity_people_meals").set_value(5).run()  # 5 meals is 2 kg

    assert not app.warning


def test_an_unsure_size_says_nothing_about_the_quantity(database, photo):
    photo(favouring("bread", "veg", size=None))
    app = start("Supplier")
    app.number_input(key="quantity_people_meals").set_value(200).run()

    assert not app.warning
    assert not any("Size guess" in c.value for c in app.caption)


def test_a_people_batch_can_be_typed_in_kg_instead_of_meals(database):
    app = start("Supplier")
    assert app.radio(key="unit").value == "meals"

    app.radio(key="unit").set_value("kg").run()
    choose(app)
    app.number_input(key="quantity_people_kg").set_value(8.0)
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()

    assert app.success
    assert saved(database, "SELECT quantity_kg FROM batches")[0] == 8.0


def test_animals_and_compost_are_in_kg_only(database):
    app = start("Supplier")
    for tier in ("animals", "compost"):
        app.radio(key="tier").set_value(tier).run()
        assert "unit" not in [radio.key for radio in app.radio]
        assert app.number_input(key=f"quantity_{tier}_kg").label == "Quantity (kg)"


def test_a_kg_quantity_is_checked_against_the_photo_in_kg(database, photo):
    photo(favouring("bread", "veg", size="small"))
    app = start("Supplier")
    app.radio(key="unit").set_value("kg").run()
    app.number_input(key="quantity_people_kg").set_value(80.0).run()

    assert [w.value for w in app.warning] == [
        "The photo suggests about 0.4 to 3 kg, but you entered 80 kg."
        " Upload a different photo, or check the quantity."
    ]


def test_category_and_diet_start_empty_and_posting_asks_for_them(database):
    app = start("Supplier")
    assert app.selectbox(key="category_people").value is None
    assert app.radio(key="diet").value is None
    assert "Choose a category to see the deadline." in [c.value for c in app.caption]
    app.number_input(key="quantity_people_meals").set_value(20)
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()

    assert [error.value for error in app.error] == ["Choose a category"]
    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 0


def fill(app, message):
    app.text_area(key="message").input(message)
    app.button(key="fill").click().run()
    assert not app.exception
    return app


def suggested(app):
    return sum("Suggested" in block.value for block in app.markdown)


def unsure(app):
    return [c.value for c in app.caption if c.value.startswith("Not sure, please choose")]


def values(app, tier):
    return (
        app.selectbox(key=f"category_{tier}").value,
        app.radio(key="diet").value,
        app.number_input(key=f"quantity_{tier}_{'meals' if tier == 'people' else 'kg'}").value,
    )


def test_a_message_fills_sure_details_in_each_tiers_unit(database):
    app = fill(start("Supplier"), "30 plates veg pulao")

    assert values(app, "people") == ("cooked_meal", None, 30)  # veg is never filled
    assert unsure(app) == ["Not sure, please choose (maybe Veg)."]
    assert suggested(app) == 2
    app.radio(key="tier").set_value("compost").run()
    assert values(app, "compost") == ("cooked_meal", None, 12.0)
    app.radio(key="tier").set_value("people").run()
    assert values(app, "people") == ("cooked_meal", None, 30)
    app.number_input(key="quantity_people_meals").set_value(25).run()
    assert suggested(app) == 1
    assert "Read by word rules only, without the model on this computer." in [
        c.value for c in app.caption
    ]


def test_a_corrected_amount_survives_switching_tier_and_back(database):
    app = fill(start("Supplier"), "30 plates veg pulao")
    app.number_input(key="quantity_people_meals").set_value(25).run()
    app.radio(key="tier").set_value("compost").run()
    app.radio(key="tier").set_value("people").run()

    assert app.number_input(key="quantity_people_meals").value == 25
    assert suggested(app) == 1


def test_unsure_details_stay_empty_and_show_the_models_guess(database, monkeypatch):
    answer = {"category": None, "diet": "veg", "quantity": 40, "unit": "meals"}
    monkeypatch.setattr("intake.text_parser.ask_model", lambda text: answer)
    app = fill(start("Supplier"), "40 rotis")

    assert values(app, "people") == ("bread", None, None)
    assert unsure(app) == [
        "Not sure, please choose (maybe Veg).",
        "Not sure, please choose (maybe 40 meals).",
    ]
    assert "Read by the model on this computer and word rules." in [c.value for c in app.caption]


def test_a_second_message_clears_what_the_first_filled(database):
    app = fill(start("Supplier"), "30 plates chicken rice")
    assert values(app, "people") == ("cooked_meal", "non_veg", 30)
    fill(app, "5 kg vegetable peels")

    assert values(app, "people") == (None, None, 12)
    assert "Sounds like scraps, which can only go to compost." in [c.value for c in app.caption]
    app.radio(key="tier").set_value("compost").run()
    assert values(app, "compost") == ("scraps", None, 5.0)


@pytest.mark.parametrize("message", ["30000 kg rice", "0 plates rice"])
def test_an_amount_that_cannot_be_a_batch_is_left_empty(message, database):
    app = fill(start("Supplier"), message)

    assert app.number_input(key="quantity_people_meals").value is None


def test_a_message_fills_both_units_so_switching_unit_keeps_the_suggestion(database):
    app = fill(start("Supplier"), "30 plates veg pulao")
    app.radio(key="unit").set_value("kg").run()

    assert app.number_input(key="quantity_people_kg").value == 12.0  # 30 meals at 0.4 kg
    assert suggested(app) == 2  # the category and the quantity


def test_a_photo_after_a_message_keeps_what_the_message_filled(database, photo):
    app = fill(start("Supplier"), "30 plates chicken rice")
    photo(favouring("bread", "veg", size="small"))
    app.run()

    assert values(app, "people") == ("cooked_meal", "non_veg", 30)
    assert any("The photo suggests about 0.4 to 3 kg" in w.value for w in app.warning)


def unsure_photo(image, phrases):
    return [0.0] * len(phrases)  # every phrase as likely as the next


def test_an_unsure_photo_fills_nothing_and_shows_its_guesses(database, photo):
    photo(unsure_photo)
    app = start("Supplier")

    assert app.selectbox(key="category_people").value is None
    assert app.radio(key="diet").value is None
    assert unsure(app) == [
        "Not sure, please choose (maybe Cooked meal).",
        "Not sure, please choose (maybe Veg).",
    ]


def test_a_sure_veg_photo_fills_the_category_but_never_veg(database, photo):
    photo(favouring("bread", "veg"))
    app = start("Supplier")

    assert app.selectbox(key="category_people").value == "bread"
    assert app.radio(key="diet").value is None
    assert unsure(app) == ["Not sure, please choose (maybe Veg)."]
    assert suggested(app) == 1  # the category


@pytest.mark.parametrize("chosen, seen", [("non_veg", "veg"), ("veg", "non_veg")])
def test_a_photo_never_replaces_what_the_supplier_chose(chosen, seen, database, photo):
    app = start("Supplier")
    app.selectbox(key="category_people").set_value("gravy_dairy")
    app.radio(key="diet").set_value(chosen).run()
    photo(favouring("bread", seen))
    app.run()

    assert app.selectbox(key="category_people").value == "gravy_dairy"
    assert app.radio(key="diet").value == chosen


def test_a_cleared_category_stays_cleared_while_the_photo_is_there(database, photo):
    photo(favouring("bread", "veg"))
    app = start("Supplier")
    app.selectbox(key="category_people").set_value(None).run()
    app.run()

    assert app.selectbox(key="category_people").value is None


def test_a_message_keeps_the_non_veg_a_photo_found(database, photo):
    photo(favouring("cooked_meal", "non_veg"))
    app = fill(start("Supplier"), "30 plates")

    assert app.radio(key="diet").value == "non_veg"


def test_a_message_after_a_photo_wins_the_fields_it_fills(database, photo):
    photo(favouring("bread", "veg", size="small"))
    app = fill(start("Supplier"), "30 plates chicken rice")

    assert values(app, "people") == ("cooked_meal", "non_veg", 30)


def test_the_chosen_unit_survives_switching_tier_and_back(database):
    app = start("Supplier")
    app.radio(key="unit").set_value("kg").run()
    app.radio(key="tier").set_value("compost").run()
    app.radio(key="tier").set_value("people").run()

    assert app.radio(key="unit").value == "kg"


def test_a_photo_that_is_not_food_fills_nothing_and_says_so(database, photo):
    photo(favouring("bread", "non_veg", food=False))
    app = start("Supplier")

    assert any("does not look like food" in w.value for w in app.warning)
    assert app.selectbox(key="category_people").value is None
    assert app.radio(key="diet").value is None
    assert not any("Photo guess" in block.value for block in app.markdown)


# --- vehicle tracking: the driver's phone, and what a supplier and a receiver see ---


@pytest.fixture
def phone(monkeypatch):
    """A fake GPS component: a test sets what the driver's phone sends."""
    sent = SimpleNamespace(position=None, stopped=None)
    monkeypatch.setattr(driver, "SHARING", lambda **kwargs: sent)
    return sent


def planned_match(path):
    """One accepted match with the van planned for it; returns the match id."""
    conn = connect(path)
    with conn:
        add_match(conn, 8, 8, "accepted")
    match = conn.execute("SELECT max(id) FROM matches").fetchone()[0]
    accept_pickups(conn, 1, [match], datetime.now(IST))
    conn.close()
    return match


def share(path, lat=12.96, lon=77.59, seconds_ago=10):
    conn = connect(path)
    seen = datetime.now(IST) - timedelta(seconds=seconds_ago)
    actions.save_position(conn, 1, lat, lon, 20, seen)
    conn.close()


def words(app):
    return [m.value for m in app.markdown] + [c.value for c in app.caption]


def test_the_driver_sees_the_stops_and_marks_a_pickup_done(database, phone):
    match = planned_match(database)
    app = switch(start("Supplier"), "Driver")

    assert [t.value for t in app.title] == ["Your stops"]
    assert [t.value for t in app.text] == ["Sample Donor 1", "Sample Shelter 1"]
    app.button(key=f"picked_{match}").click().run()

    assert not app.exception
    assert saved(database, f"SELECT picked_up_at FROM matches WHERE id = {match}")[0]
    assert [t.value for t in app.text] == ["Sample Shelter 1"]  # only the drop-off is left
    assert not app.button


def test_a_driver_with_no_stops_is_told_who_plans_them(database, phone):
    app = switch(start("Supplier"), "Driver")
    assert "No stops yet. The coordinator sends pickups to this vehicle." in [
        i.value for i in app.info
    ]


def directions(app):
    return [element.proto.url for element in app.get("link_button")]


def to(lat, lon):
    return (
        "https://www.google.com/maps/dir/?api=1"
        f"&destination={lat:.5f},{lon:.5f}&travelmode=driving"
    )


def test_the_next_stop_comes_first_with_directions_to_each_stop(database, phone):
    planned_match(database)
    app = switch(start("Supplier"), "Driver")

    assert [s.value for s in app.subheader][-2:] == ["Next: pick up", "Then"]
    assert directions(app) == [to(12.97, 77.59), to(12.97, 77.60)]
    assert any("0.0 km, about 0 min** in a straight line from your vehicle's start" in line
               for line in words(app))


def test_with_a_shared_position_the_distance_is_from_the_driver(database, phone):
    planned_match(database)
    share(database)  # about 1.1 km south of the supplier
    app = switch(start("Supplier"), "Driver")

    assert any("1.1 km, about 3 min** in a straight line from you" in line for line in words(app))


def test_the_road_distance_is_shown_when_the_route_service_answers(database, phone, monkeypatch):
    planned_match(database)
    asked = []

    def answer(points, fetch=None):
        asked.append(points)
        legs = ((2.4, 5.0), (1.2, 3.0))
        return roads.Road(((77.59, 12.97), (77.60, 12.97)), 3.6, 8.0, legs)

    monkeypatch.setattr(roads, "road", answer)
    maps._road.clear()
    app = switch(start("Supplier"), "Driver")
    maps._road.clear()

    assert any("2.4 km, about 5 min** by road from your vehicle's start" in line
               for line in words(app))
    assert [len(points) for points in asked] == [3]  # the start and both stops


def test_after_the_pickup_the_drop_off_is_next(database, phone):
    match = planned_match(database)
    app = switch(start("Supplier"), "Driver")
    app.button(key=f"picked_{match}").click().run()

    assert not app.exception
    assert "Next: drop off" in [s.value for s in app.subheader]
    assert directions(app) == [to(12.97, 77.60)]


def test_two_stops_at_one_place_are_both_listed(database, phone):
    planned_match(database)
    planned_match(database)
    app = switch(start("Supplier"), "Driver")

    assert not app.exception
    assert len(directions(app)) == 4


@pytest.mark.parametrize(
    "name", ["**Bold** ![x](https://example.com/p.png)", "<img src=x onerror=alert(1)>"]
)
def test_the_driver_sees_a_name_as_typed(name, database, phone):
    conn = connect(database)
    with conn:
        conn.execute("UPDATE donors SET name = ?", (name,))
        conn.execute("UPDATE receivers SET name = ?", (name,))
    conn.close()
    planned_match(database)
    app = switch(start("Supplier"), "Driver")

    assert [t.value for t in app.text] == [name, name]
    assert "onerror" not in drawn_html(app)
    assert not any("example.com" in line or "onerror" in line for line in words(app))


def test_the_phones_position_is_kept_and_stopping_forgets_it(database, phone):
    phone.position = {"lat": 12.95, "lon": 77.58, "accuracy": 18.4}
    app = switch(start("Supplier"), "Driver")
    row = saved(database, "SELECT lat, lon, accuracy_m FROM vehicle_positions")
    assert tuple(row) == (12.95, 77.58, 18.4)
    assert any(c.startswith("Last position received") for c in words(app))

    phone.position, phone.stopped = None, 1
    app.run()
    assert saved(database, "SELECT count(*) FROM vehicle_positions")[0] == 0


def test_a_position_that_is_not_a_place_shows_why_and_is_not_kept(database, phone):
    phone.position = {"lat": 123.0, "lon": 77.58, "accuracy": 5}
    app = switch(start("Supplier"), "Driver")
    assert [e.value for e in app.error] == ["Latitude must be between -90 and 90"]
    assert saved(database, "SELECT count(*) FROM vehicle_positions")[0] == 0


def test_the_supplier_sees_when_the_van_arrives_and_where_it_is(database):
    planned_match(database)
    share(database)
    app = switch(start("Receiver"), "Supplier")

    assert any(m.startswith("**Arriving about ") for m in words(app))
    # The position was saved 10 s before the page was drawn, and drawing takes longer on a busy
    # machine, so the age is a few seconds more, never fewer.
    assert any(re.search(r"^In about \d+ min\..* Location \d+ s ago\.$", c) for c in words(app))
    assert len(app.get("deck_gl_json_chart")) == 1


def test_a_supplier_whose_driver_is_not_sharing_sees_the_planned_time_only(database):
    planned_match(database)
    app = switch(start("Receiver"), "Supplier")

    [message] = [c for c in words(app) if c.startswith("The driver is not sharing")]
    assert message.endswith(".") and "Planned pickup" in message
    assert not app.get("deck_gl_json_chart")


def test_an_old_position_is_not_shown_as_where_the_van_is(database):
    planned_match(database)
    share(database, seconds_ago=6 * 60)
    app = switch(start("Receiver"), "Supplier")

    assert any(c.startswith("The driver is not sharing") for c in words(app))
    assert not app.get("deck_gl_json_chart")


def test_after_the_pickup_the_supplier_sees_picked_up_and_no_map(database):
    match = planned_match(database)
    share(database)
    conn = connect(database)
    actions.confirm_pickup(conn, match, datetime.now(IST))
    conn.close()
    app = switch(start("Receiver"), "Supplier")

    assert any(c.startswith("Picked up ") for c in words(app))
    assert not any(m.startswith("**Arriving") for m in words(app))
    assert not app.get("deck_gl_json_chart")


def test_the_receiver_is_told_the_food_is_not_picked_up_yet_then_that_it_was(database):
    match = planned_match(database)
    share(database)
    app = start("Receiver")

    assert "Not picked up yet." in words(app)
    assert "Vehicle: Sample Van 1" in [t.value for t in app.text]
    assert any(m.startswith("**Arriving about ") for m in words(app))
    assert len(app.get("deck_gl_json_chart")) == 1

    conn = connect(database)
    actions.confirm_pickup(conn, match, datetime.now(IST))
    conn.close()
    app.run()
    assert any(c.startswith("Picked up ") for c in words(app))


def test_once_the_food_is_received_nobody_follows_the_van(database):
    match = planned_match(database)
    share(database)
    conn = connect(database)
    actions.confirm_received(conn, match, 3.2, datetime.now(IST))
    conn.close()

    for role in ("Receiver", "Supplier"):
        app = start(role)
        assert not app.exception
        assert not any(m.startswith("**Arriving") for m in words(app))


def test_the_map_zooms_in_as_the_van_nears_and_always_holds_the_van():
    from ui.live import MAP_HEIGHT, WORLD_PX, _zoom

    gaps = [5, 0.5, 0.05, 0.005, 0.0005, 0.00001, 0]
    zooms = [_zoom(gap) for gap in gaps]
    assert zooms == sorted(zooms)
    assert zooms[0] == 6 and zooms[-1] == 17
    # 0.16 degrees (17 km) is the widest gap between a donor and a receiver in the sample data
    for gap in [0.5, 0.2, 0.16, 0.08, 0.04, 0.02, 0.013, 0.0066, 0.003, 0.0011, 0.0004]:
        half_view = MAP_HEIGHT * 360 / WORLD_PX / 2 ** _zoom(gap) / 2  # degrees, centre to edge
        assert gap <= 0.7 * half_view  # the van is inside the map, with room to spare


# --- logins: the hosted app (FOOD_AUTH=on) ---

PASSWORD = "abcd-efgh-jkmn"
ACCOUNTS = {
    "supplier": ("supplier1", "Sample Donor 1"),
    "receiver": ("receiver1", "Sample Shelter 1"),
    "driver": ("driver1", "Sample Van 1"),
    "coordinator": ("coordinator1", "Coordinator"),
    "admin": ("admin1", "Admin"),
}


@pytest.fixture
def logins(database, monkeypatch, phone):
    """The app with logins on, and one account for each role, all with PASSWORD."""
    monkeypatch.setenv("FOOD_AUTH", "on")
    conn = connect(database)
    with conn:
        for role, (name, _) in ACCOUNTS.items():
            conn.execute(
                "INSERT INTO users (username, role, party_id, password_hash) VALUES (?, ?, ?, ?)",
                (name, role, None if role in ("coordinator", "admin") else 1, auth.hash_password(PASSWORD)),
            )
    conn.close()


def launch():
    return AppTest.from_file("../app.py", default_timeout=30).run()


def sign_in(app, name, password=PASSWORD):
    app.text_input(key="login_name").set_value(name)
    app.text_input(key="login_password").set_value(password)
    app.button(key="login_submit").click().run()
    assert not app.exception
    return app


def test_with_logins_the_first_screen_is_the_sign_in_page_and_nothing_else(logins):
    app = launch()

    assert [t.value for t in app.title] == ["Sign in"]
    assert not app.segmented_control and not app.tabs and not app.selectbox
    assert [i.label for i in app.text_input] == ["Username", "Password"]
    assert app.text_input(key="login_password").proto.type == 1  # a password box, not text


def test_a_wrong_password_says_so_and_stays_on_the_page(logins):
    app = sign_in(launch(), "supplier1", "wrong-pass-word")

    assert [e.value for e in app.error] == ["Wrong username or password."]
    assert [t.value for t in app.title] == ["Sign in"]
    assert not app.tabs


def test_a_wrong_name_gets_the_same_answer_as_a_wrong_password(logins):
    app = sign_in(launch(), "nobody", PASSWORD)
    assert [e.value for e in app.error] == ["Wrong username or password."]


def test_an_empty_form_asks_for_both(logins):
    app = launch()
    app.button(key="login_submit").click().run()
    assert [e.value for e in app.error] == ["Enter a username and a password."]


@pytest.mark.parametrize("role", list(ACCOUNTS))
def test_each_account_lands_on_its_own_screen_with_no_role_menu(role, logins):
    name, shown = ACCOUNTS[role]
    app = sign_in(launch(), name)

    # The account fixes the role and who it acts for: no role menu, no picker.
    assert "role" not in {menu.key for menu in app.segmented_control}  # voice has its own
    assert not {"donor", "receiver", "vehicle"} & {box.key for box in app.selectbox}
    assert f"{name} · {shown}" in [t.value for t in app.text]
    if role == "driver":
        assert [t.value for t in app.title] == ["Your stops"]
    else:
        assert [tab.label for tab in app.tabs] == TABS[role.capitalize()]


def test_an_account_acts_only_for_its_own_party(database, logins):
    conn = connect(database)
    with conn:
        conn.execute("INSERT INTO donors VALUES (2, 'Sample Donor 2', 12.98, 77.60)")
        conn.execute(
            "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at, storage,"
            " feed_check, deadline) VALUES (2, 'people', 'bread', 'veg', 9, ?, 'room', 0, ?)",
            (datetime.now(IST).isoformat(), (datetime.now(IST) + timedelta(hours=3)).isoformat()),
        )
    conn.close()
    app = sign_in(launch(), "supplier1")
    app.tabs[1].run()  # My donations

    assert "Sample Donor 2" not in drawn_html(app) + " ".join(t.value for t in app.text)
    assert "No donations yet. Post your first surplus." in [i.value for i in app.info]


def test_signing_out_returns_to_the_sign_in_page(logins):
    app = sign_in(launch(), "coordinator1")
    assert app.tabs
    app.button(key="sign_out").click().run()

    assert [t.value for t in app.title] == ["Sign in"]
    assert not app.tabs


def test_five_wrong_tries_lock_an_account_even_for_its_password(logins):
    app = launch()
    for _ in range(auth.MAX_TRIES):
        sign_in(app, "receiver1", "wrong-pass-word")
    sign_in(app, "receiver1", PASSWORD)

    assert [e.value for e in app.error] == ["Too many wrong tries. Try again in 5 min."]
    assert not app.tabs


def test_an_account_removed_while_signed_in_is_signed_out_on_the_next_run(database, logins):
    app = sign_in(launch(), "supplier1")
    assert app.tabs
    conn = connect(database)
    with conn:
        conn.execute("DELETE FROM users WHERE username = 'supplier1'")
    conn.close()
    app.run()

    assert [t.value for t in app.title] == ["Sign in"]
    assert not app.tabs


# A browser that is cut off and reconnects to another server brings a cookie, not a session.


@pytest.fixture
def session_secret(monkeypatch):
    monkeypatch.delenv("STREAMLIT_SERVER_COOKIE_SECRET", raising=False)
    monkeypatch.setenv("FOOD_SESSION_SECRET", "a-test-secret")


def browser_sends(monkeypatch, cookies):
    """AppTest has no browser: say what one would send as its session starts."""
    from streamlit.runtime.context import ContextProxy

    monkeypatch.setattr(ContextProxy, "cookies", property(lambda self: dict(cookies)))


def cookie_drawn(app):
    """The cookie the page tells the browser to keep: (value, seconds), or None."""
    found = [e.proto for e in app.get("bidi_component") if e.proto.component_name == "sur_session_cookie"]
    return (json.loads(found[0].json)["token"], json.loads(found[0].json)["seconds"]) if found else None


def test_signing_in_hands_the_browser_a_cookie_only_for_that_run(database, logins, session_secret):
    app = sign_in(launch(), "coordinator1")
    token, seconds = cookie_drawn(app)

    conn = connect(database)
    assert auth.recall(conn, token, datetime.now(IST))["username"] == "coordinator1"
    conn.close()
    assert seconds == auth.SESSION_HOURS * 3600
    app.run()  # the next run: it was handed over once
    assert cookie_drawn(app) is None and app.tabs


def test_without_a_secret_no_cookie_is_handed_out(logins, monkeypatch):
    monkeypatch.delenv("FOOD_SESSION_SECRET", raising=False)
    monkeypatch.delenv("STREAMLIT_SERVER_COOKIE_SECRET", raising=False)
    app = sign_in(launch(), "coordinator1")
    assert cookie_drawn(app) is None and app.tabs


def test_a_browser_that_arrives_with_its_cookie_is_signed_in_without_the_password(
    database, logins, session_secret, monkeypatch
):
    conn = connect(database)
    token = auth.remember(conn, "coordinator1", datetime.now(IST))
    conn.close()
    browser_sends(monkeypatch, {"sur_session": token})
    app = launch()

    assert not app.exception
    assert "coordinator1 · Coordinator" in [t.value for t in app.text]
    assert [tab.label for tab in app.tabs] == TABS["Coordinator"]
    assert not app.text_input  # no sign-in form was drawn


@pytest.mark.parametrize("cookie", ["", "garbage", "MXx8"])
def test_a_browser_with_a_bad_cookie_gets_the_sign_in_page(cookie, logins, session_secret, monkeypatch):
    browser_sends(monkeypatch, {"sur_session": cookie})
    app = launch()
    assert [t.value for t in app.title] == ["Sign in"] and not app.tabs


def test_a_cookie_for_an_account_since_removed_gets_the_sign_in_page(
    database, logins, session_secret, monkeypatch
):
    conn = connect(database)
    token = auth.remember(conn, "supplier1", datetime.now(IST))
    with conn:
        conn.execute("DELETE FROM users WHERE username = 'supplier1'")
    conn.close()
    browser_sends(monkeypatch, {"sur_session": token})
    assert [t.value for t in launch().title] == ["Sign in"]


def test_signing_out_is_not_undone_by_the_cookie_the_session_started_with(
    database, logins, session_secret, monkeypatch
):
    conn = connect(database)
    token = auth.remember(conn, "coordinator1", datetime.now(IST))
    conn.close()
    browser_sends(monkeypatch, {"sur_session": token})
    app = launch()
    assert app.tabs
    app.button(key="sign_out").click().run()

    assert [t.value for t in app.title] == ["Sign in"] and not app.tabs
    assert cookie_drawn(app) == ("", 0)  # the browser is told to forget it
    app.run()  # another run on the same session: still signed out
    assert [t.value for t in app.title] == ["Sign in"]


def test_with_no_accounts_the_page_says_how_to_make_them(database, monkeypatch, phone):
    monkeypatch.setenv("FOOD_AUTH", "on")
    app = launch()
    assert "There are no accounts yet. Make them: uv run python -m store.auth" in [
        c.value for c in app.caption
    ]


def test_with_logins_off_the_open_demo_still_has_its_role_menu(database, monkeypatch):
    monkeypatch.delenv("FOOD_AUTH", raising=False)
    app = launch()
    assert app.segmented_control(key="role").value == "Supplier"
    assert not app.text_input


# --- the Admin screen ---


def open_tab(app, tab):
    """Choose a tab of the Admin screen, as a click on it would, and draw it."""
    app.session_state["admin_tab"] = tab
    app.run()
    assert not app.exception
    return app


def admin_app(tab="Overview"):
    app = start("Admin")
    return open_tab(app, tab) if tab != "Overview" else app


def db_rows(path, sql, *values):
    conn = connect(path)
    try:
        return conn.execute(sql, values).fetchall()
    finally:
        conn.close()


def newest_batch(path):
    return db_rows(path, "SELECT MAX(id) FROM batches")[0][0]


def test_only_the_chosen_tab_is_drawn_and_it_stays_chosen_after_a_change(database):
    app = admin_app()
    assert [t.value for t in app.title] == ["Overview"]  # not one title for each tab

    open_tab(app, "Donors")
    assert [t.value for t in app.title] == ["Donors"]
    app.text_input(key="add_donors_name").set_value("Sample Donor 2")
    app.button(key="add_donors_submit").click().run()

    assert [s.value for s in app.success] == ["Added a donor."]
    assert [t.value for t in app.title] == ["Donors"]  # still on Donors, not back on Overview
    assert app.session_state["admin_tab"] == "Donors"


def test_the_overview_counts_what_is_in_the_database_and_says_which_one(database):
    app = admin_app()

    assert [(m.label, m.value) for m in app.metric] == [
        ("Donors", "1"), ("Receivers", "1"), ("Vehicles", "1"),
        ("Batches", "0"), ("Matches", "0"), ("Accounts", "0"),
    ]
    assert "Working on app.db" in [t.value for t in app.text]
    [counts] = [f.value for f in app.dataframe if "Of which" in f.value.columns]
    assert list(counts["Data"]) == [
        "Donors", "Receivers", "Vehicles", "Batches", "Matches", "Accounts",
    ]
    assert counts.loc[counts["Data"] == "Receivers", "Of which"].item() == "NGO 1"


def test_the_overview_offers_a_csv_for_each_data_table_and_none_for_accounts(database):
    # The file is built in the browser from what the page sends: no server memory to lose.
    found = [
        json.loads(e.proto.json)
        for e in admin_app().get("bidi_component")
        if e.proto.component_name == "sur_csv_download"
    ]
    assert [f["label"] for f in found] == [
        "Donors (CSV)", "Receivers (CSV)", "Vehicles (CSV)", "Batches (CSV)", "Matches (CSV)",
    ]
    assert [f["name"] for f in found] == [
        "sur-donors.csv", "sur-receivers.csv", "sur-vehicles.csv", "sur-batches.csv",
        "sur-matches.csv",
    ]
    assert found[0]["text"].splitlines()[0].startswith("id,name,")


def test_a_donor_is_added_from_the_form(database):
    app = admin_app("Donors")
    app.text_input(key="add_donors_name").set_value("Sample Donor 2")
    app.number_input(key="add_donors_lat").set_value(12.91)
    app.number_input(key="add_donors_lon").set_value(77.61)
    app.button(key="add_donors_submit").click().run()

    assert not app.exception
    assert [s.value for s in app.success] == ["Added a donor."]
    [row] = db_rows(database, "SELECT name, lat, lon FROM donors WHERE id = 2")
    assert tuple(row) == ("Sample Donor 2", 12.91, 77.61)


def test_the_note_after_a_change_is_shown_once(database):
    app = admin_app("Donors")
    app.text_input(key="add_donors_name").set_value("Sample Donor 2")
    app.button(key="add_donors_submit").click().run()
    assert [s.value for s in app.success] == ["Added a donor."]
    app.run()
    assert not app.success


def test_a_donor_form_that_breaks_a_rule_says_why_and_adds_nothing(database):
    app = admin_app("Donors")
    app.text_input(key="add_donors_name").set_value("   ")
    app.button(key="add_donors_submit").click().run()

    assert [e.value for e in app.error] == ["Name cannot be empty"]
    assert len(db_rows(database, "SELECT 1 FROM donors")) == 1


def test_a_receiver_that_opens_after_it_closes_is_refused(database):
    app = admin_app("Receivers")
    app.text_input(key="add_receivers_name").set_value("Late Shelter")
    app.time_input(key="add_receivers_opens").set_value(time(21, 0))
    app.button(key="add_receivers_submit").click().run()

    assert [e.value for e in app.error] == ["The opening time must be before the closing time"]
    assert len(db_rows(database, "SELECT 1 FROM receivers")) == 1


def test_a_vehicle_is_added_with_its_choices(database):
    app = admin_app("Vehicles")
    app.text_input(key="add_vehicles_name").set_value("Sample Van 2")
    app.selectbox(key="add_vehicles_use").select("waste")
    app.selectbox(key="add_vehicles_insulated").select(0)
    app.button(key="add_vehicles_submit").click().run()

    assert [s.value for s in app.success] == ["Added a vehicle."]
    [row] = db_rows(database, "SELECT name, use, insulated FROM vehicles WHERE id = 2")
    assert tuple(row) == ("Sample Van 2", "waste", 0)


def test_a_donor_is_renamed_from_the_change_form(database):
    app = admin_app("Donors")
    app.text_input(key="change_donors_1_name").set_value("Renamed Kitchen")
    app.button(key="change_donors_1_submit").click().run()

    assert [s.value for s in app.success] == ["Saved the donor."]
    assert db_rows(database, "SELECT name FROM donors WHERE id = 1")[0][0] == "Renamed Kitchen"


def test_what_cannot_change_is_greyed_out_and_named(database):
    app = admin_app("Receivers")
    assert app.selectbox(key="change_receivers_1_type").proto.disabled  # fixed once made
    assert not app.text_input(key="change_receivers_1_name").proto.disabled
    assert "Greyed out and fixed for now: Type." in [c.value for c in app.caption]


def test_a_vehicle_with_a_planned_delivery_has_its_load_fields_greyed_out(database):
    planned_match(database)
    app = admin_app("Vehicles")

    assert app.number_input(key="change_vehicles_1_capacity_kg").proto.disabled
    assert app.selectbox(key="change_vehicles_1_insulated").proto.disabled
    assert app.selectbox(key="change_vehicles_1_use").proto.disabled
    assert not app.text_input(key="change_vehicles_1_name").proto.disabled
    assert not app.number_input(key="change_vehicles_1_start_lat").proto.disabled


def test_removing_needs_the_tick_and_then_removes(database):
    conn = connect(database)
    donor = manage.add_row(conn, "donors", {"name": "Spare Kitchen", "lat": 12.9, "lon": 77.5})
    conn.close()
    app = admin_app("Donors")
    app.selectbox(key="pick_donors").select(donor).run()

    app.button(key=f"remove_donors_{donor}").click().run()
    assert [e.value for e in app.error] == ["Tick the box first"]
    assert len(db_rows(database, "SELECT 1 FROM donors")) == 2

    app.checkbox(key=f"sure_donors_{donor}").check().run()
    app.button(key=f"remove_donors_{donor}").click().run()
    assert [s.value for s in app.success] == ["Removed the donor."]
    assert len(db_rows(database, "SELECT 1 FROM donors")) == 1


def test_a_donor_with_a_batch_cannot_be_removed_and_the_refusal_names_no_one(database):
    conn = connect(database)
    with conn:
        conn.execute("UPDATE donors SET name = '**Bold** [x](https://evil.example)' WHERE id = 1")
        add_match(conn, 8, 8)
    conn.close()
    app = admin_app("Donors")
    app.checkbox(key="sure_donors_1").check().run()
    app.button(key="remove_donors_1").click().run()

    assert [e.value for e in app.error] == [
        "This donor is part of 1 batch, so it cannot be removed"
    ]
    assert len(db_rows(database, "SELECT 1 FROM donors")) == 1
    # The odd name is in tables and pickers only, never in text drawn as Markdown.
    assert not any("evil.example" in m.value for m in app.markdown)
    assert not any("evil.example" in e.value for e in app.error)


def test_an_account_is_made_and_its_password_is_shown_once_and_works(database):
    app = admin_app("Accounts")
    app.selectbox(key="new_role").select("supplier").run()
    app.text_input(key="new_username").set_value(" Kitchen.One ")
    app.button(key="new_account_submit").click().run()

    assert [s.value for s in app.success] == [
        "New password for kitchen.one. It is shown only now, so copy it."
    ]
    [password] = [c.value for c in app.code]
    conn = connect(database)
    assert auth.log_in(conn, "kitchen.one", password, datetime.now(IST))["role"] == "supplier"
    conn.close()
    app.run()
    assert not app.success and not app.code  # gone on the next draw


def test_a_username_that_is_taken_or_not_plain_is_refused(database):
    conn = connect(database)
    manage.create_account(conn, "boss1", "admin")
    conn.close()
    app = admin_app("Accounts")
    app.text_input(key="new_username").set_value("BOSS1")
    app.button(key="new_account_submit").click().run()
    assert [e.value for e in app.error] == ["That username is taken"]

    app.text_input(key="new_username").set_value("a b")
    app.button(key="new_account_submit").click().run()
    assert app.error[0].value.startswith("A username has 3 to 30 letters")


def test_a_new_password_replaces_the_old_one(database):
    conn = connect(database)
    old = manage.create_account(conn, "boss1", "admin")
    conn.close()
    app = admin_app("Accounts")
    app.button(key="reset_password").click().run()

    [new] = [c.value for c in app.code]
    conn = connect(database)
    assert auth.log_in(conn, "boss1", new, datetime.now(IST))["username"] == "boss1"
    with pytest.raises(ValueError):
        auth.log_in(conn, "boss1", old, datetime.now(IST))
    conn.close()


def test_a_locked_account_shows_as_locked_and_unlock_opens_it(database):
    conn = connect(database)
    manage.create_account(conn, "boss1", "admin")
    for _ in range(auth.MAX_TRIES):
        with pytest.raises(ValueError):
            auth.log_in(conn, "boss1", "wrong-pass", datetime.now(IST))
    conn.close()
    app = admin_app("Accounts")
    [accounts] = [f.value for f in app.dataframe if "Username" in f.value.columns]
    assert accounts["Status"].item().startswith("Locked until")

    app.button(key="unlock_account").click().run()
    assert [s.value for s in app.success] == ["Unlocked the account."]
    assert db_rows(database, "SELECT locked_until FROM users")[0][0] is None


def test_an_admin_cannot_remove_the_account_they_are_signed_in_with(database, logins):
    app = open_tab(sign_in(launch(), "admin1"), "Accounts")
    app.selectbox(key="pick_account").select("admin1").run()
    app.checkbox(key="sure_account_admin1").check().run()
    app.button(key="remove_account").click().run()

    assert "You cannot remove the account you are signed in with" in [e.value for e in app.error]
    assert db_rows(database, "SELECT 1 FROM users WHERE username = 'admin1'")


def test_an_admin_can_remove_another_account(database, logins):
    conn = connect(database)
    manage.create_account(conn, "boss2", "admin")
    conn.close()
    app = open_tab(sign_in(launch(), "admin1"), "Accounts")
    app.selectbox(key="pick_account").select("boss2").run()
    app.checkbox(key="sure_account_boss2").check().run()
    app.button(key="remove_account").click().run()

    assert [s.value for s in app.success] == ["Removed the account."]
    assert not db_rows(database, "SELECT 1 FROM users WHERE username = 'boss2'")


def test_a_batch_is_removed_with_its_offers(database):
    conn = connect(database)
    with conn:
        add_match(conn, 8, 8, "offered")
    conn.close()
    batch = newest_batch(database)
    app = admin_app("Food and matches")
    app.selectbox(key="pick_batch").select(batch).run()
    app.checkbox(key=f"sure_batch_{batch}").check().run()
    app.button(key="remove_batch").click().run()

    assert [s.value for s in app.success] == ["Removed the batch."]
    assert not db_rows(database, "SELECT 1 FROM batches")
    assert not db_rows(database, "SELECT 1 FROM matches")


def test_a_batch_with_received_food_cannot_be_removed(database):
    conn = connect(database)
    with conn:
        add_match(conn, 8, 8, "received")
    conn.close()
    batch = newest_batch(database)
    app = admin_app("Food and matches")
    assert "Food from it was received and is in the waste-avoided total, so it stays." in [
        c.value for c in app.caption
    ]
    app.checkbox(key=f"sure_batch_{batch}").check().run()
    app.button(key="remove_batch").click().run()

    assert [e.value for e in app.error] == [
        "Food from this batch was received and is in the waste-avoided total, so the batch stays"
    ]
    assert db_rows(database, "SELECT 1 FROM batches")


def test_an_accepted_delivery_is_dropped_from_the_screen(database):
    match = planned_match(database)
    app = admin_app("Food and matches")
    app.selectbox(key="pick_match").select(match).run()
    app.checkbox(key=f"sure_match_{match}").check().run()
    app.button(key="drop_match").click().run()

    assert [s.value for s in app.success] == ["Dropped the offer or delivery."]
    assert db_rows(database, "SELECT status FROM matches WHERE id = ?", match)[0][0] == "dropped"


def test_with_nothing_open_the_food_tab_says_so(database):
    captions = [c.value for c in admin_app("Food and matches").caption]
    assert "There are no batches." in captions
    assert "There is no open offer or delivery." in captions


# Several foods on the typed form: more are added under the first and all are confirmed together.


def food_titles(app):
    return [s.value for s in app.subheader if s.value.startswith("Food ")]


def two_foods(database):
    """Step 2 with the first food filled in (20 veg meals) and a second one added."""
    app = at_step_two(start("Supplier"))
    choose(app)
    app.number_input(key="quantity_people_meals").set_value(20)
    app.button(key="add_food").click().run()
    assert not app.exception
    return app


def fill_second(app):
    app.selectbox(key="extra_1_category_people").set_value("bread")
    app.radio(key="extra_1_diet").set_value("veg")
    app.number_input(key="extra_1_quantity_people_meals").set_value(10)


def test_one_food_alone_has_no_food_number(database):
    app = at_step_two(start("Supplier"))

    assert food_titles(app) == []
    assert "add_food" in {b.key for b in app.button}


def test_an_added_food_starts_empty_and_continue_names_what_it_lacks(database):
    app = two_foods(database)
    assert food_titles(app) == ["Food 1", "Food 2"]
    assert app.selectbox(key="extra_1_category_people").value is None
    assert app.radio(key="extra_1_diet").value is None
    assert app.number_input(key="extra_1_quantity_people_meals").value is None

    app.button(key="to_confirm").click().run()

    assert [e.value for e in app.error] == [
        "Food 2: choose a category, choose veg or non-veg, enter a quantity."
    ]
    assert hidden(app) == [1, 3]


def test_every_added_food_is_confirmed_together_with_the_first(database):
    app = two_foods(database)
    fill_second(app)
    app.button(key="to_confirm").click().run()

    assert hidden(app) == [1, 2]
    shown = [m.value for m in app.markdown]
    assert any(m.startswith("**Food 1**: Cooked meal, veg, 20 meals. Deliver by ") for m in shown)
    assert any(m.startswith("**Food 2**: Bread and rotis, veg, 10 meals. Deliver by ") for m in shown)
    assert app.button(key="confirm_batch").label == "Confirm 2 batches"

    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()

    assert not app.exception and not app.error
    assert any(s.value.startswith("Posted 2 batches") for s in app.success)
    assert saved(database, "SELECT COUNT(*), SUM(quantity_kg) FROM batches")[:] == (2, 12.0)
    assert food_titles(app) == []  # a fresh form again
    assert app.number_input(key="quantity_people_meals").value is None


def test_an_added_food_for_another_tier_needs_its_ticks_or_nothing_is_posted(database):
    app = two_foods(database)
    app.selectbox(key="extra_1_tier").set_value("compost").run()
    app.selectbox(key="extra_1_category_compost").set_value("scraps")
    app.radio(key="extra_1_diet").set_value("veg")
    app.number_input(key="extra_1_quantity_compost_kg").set_value(5.0)
    app.button(key="to_confirm").click().run()
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()

    assert any(e.value.startswith("Food 2: tick first") for e in app.error)
    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 0

    app.checkbox(key="tick_compost_0").check()
    app.button(key="confirm_batch").click().run()

    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 2


def test_an_added_food_left_out_is_not_asked_for_or_posted(database):
    app = two_foods(database)
    app.checkbox(key="extra_1_out").check()
    app.button(key="to_confirm").click().run()

    assert not app.error and hidden(app) == [1, 2]
    assert app.button(key="confirm_batch").label == "Confirm batch"
    app.checkbox(key="tick_people_0").check()
    app.button(key="confirm_batch").click().run()

    assert any(s.value.startswith("Batch 1 posted.") for s in app.success)
    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 1


def test_added_foods_are_gone_after_visiting_another_role(database):
    app = two_foods(database)
    switch(app, "Coordinator")
    switch(app, "Supplier")

    assert food_titles(app) == []


def test_a_photo_on_an_added_food_fills_that_food_only(database, card_photo):
    card_photo("extra_1_photo", favouring("bread", "non_veg"))
    app = at_step_two(start("Supplier"))
    app.button(key="add_food").click().run()

    assert app.selectbox(key="extra_1_category_people").value == "bread"
    assert app.radio(key="extra_1_diet").value == "non_veg"
    assert app.selectbox(key="category_people").value is None
    assert [m.value for m in app.markdown if "Photo guess" in m.value] == [
        "**Photo guess:** Bread and rotis, Non-veg"
    ]


def test_a_non_veg_photo_of_a_food_marked_veg_asks_to_check_the_diet(database, photo):
    app = start("Supplier")
    app.radio(key="diet").set_value("veg").run()
    photo(favouring("cooked_meal", "non_veg"))
    app.run()

    assert app.radio(key="diet").value == "veg"
    assert any(w.value.startswith("The photo looks non-veg") for w in app.warning)
