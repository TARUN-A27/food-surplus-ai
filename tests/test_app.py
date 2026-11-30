import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from intake.units import IST
from route.runs import plan_pickups
from store import actions
from store.db import connect, create_schema
from test_photo_classifier import favouring
from ui import driver, supplier

TABS = {
    "Supplier": ["Post surplus", "My donations"],
    "Receiver": ["Incoming food", "My needs"],
    "Coordinator": ["Matches", "Routes", "Impact"],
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
    conn.execute("INSERT INTO vehicles VALUES (1, 'Sample Van 1', 500, 1, 'food', 12.97, 77.59)")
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
    assert len(start(role).title) == len(TABS[role])


def test_the_app_is_named_sur_plus_and_has_no_sidebar(database):
    app = start("Supplier")

    assert "sur<sup>+</sup>" in drawn_html(app)
    assert len(app.sidebar) == 0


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


def add_match(conn, kg, offered_kg, status="offered", minutes=120):
    """One open batch of bread for people, with one match to the only receiver."""
    now = datetime.now(IST)
    batch_id = conn.execute(
        "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at,"
        " storage, feed_check, deadline)"
        " VALUES (1, 'people', 'bread', 'veg', ?, ?, 'room', 0, ?)",
        (kg, now.isoformat(), (now + timedelta(minutes=minutes)).isoformat()),
    ).lastrowid
    conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, offered_at)"
        " VALUES (?, 1, ?, ?, ?)",
        (batch_id, offered_kg, status, now.isoformat()),
    )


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
        add_match(conn, 600, 600, "accepted")  # too big for the van: dropped
        add_match(conn, 8, 8, "received")
        conn.execute(
            "UPDATE matches SET received_kg = 8, received_at = offered_at WHERE status = 'received'"
        )
    conn.close()
    app = start("Coordinator")
    app.button(key="plan_routes").click().run()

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


def test_planning_shows_each_stop_and_the_supplier_sees_the_pickup(database):
    conn = connect(database)
    with conn:
        add_match(conn, 8, 8, "accepted")
    conn.close()
    app = start("Coordinator")
    app.button(key="plan_routes").click().run()

    assert [message.value for message in app.success] == ["1 delivery planned."]
    [stops] = [f.value for f in app.dataframe if "Stop" in f.value.columns]
    assert list(stops["Stop"]) == ["Pick up", "Drop off"]
    assert "Sample Van 1" in [text.value for text in app.text]
    [offers] = [f.value for f in app.dataframe if "Status" in f.value.columns]
    assert list(offers["Status"]) == ["Accepted"]

    switch(app, "Supplier")
    [pickup] = [t.value for t in app.text if t.value.startswith("Pickup ")]
    assert pickup.endswith(", Sample Van 1")
    assert "Pickup time: not planned yet." not in [c.value for c in app.caption]


def test_a_delivery_no_vehicle_can_make_is_listed_as_dropped_everywhere(database):
    conn = connect(database)
    with conn:
        add_match(conn, 600, 600, "accepted")  # the only van takes 500 kg
    conn.close()
    app = start("Coordinator")
    assert "Waiting for a route" in [title.value for title in app.subheader]
    app.button(key="plan_routes").click().run()

    assert [message.value for message in app.success] == ["0 deliveries planned. 1 dropped."]
    assert "Dropped" in [title.value for title in app.subheader]
    [offers] = [f.value for f in app.dataframe if "Status" in f.value.columns]
    assert list(offers["Status"]) == ["Dropped"]  # the Matches tab is up to date too


@pytest.mark.parametrize("role", ["Supplier", "Receiver"])
def test_an_empty_database_says_how_to_load_data(role, tmp_path, monkeypatch):
    conn = connect(tmp_path / "empty.db")
    create_schema(conn)
    conn.commit()
    conn.close()
    monkeypatch.setenv("FOOD_DB", str(tmp_path / "empty.db"))
    app = start(role)

    assert any("python -m store.db" in info.value for info in app.info)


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
        monkeypatch.setattr(supplier, "_model_installed", lambda: True)
        monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: Upload())
        monkeypatch.setattr(supplier, "score_photo", scorer)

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
    monkeypatch.setattr(supplier, "_model_installed", lambda: False)
    app = start("Supplier")

    assert any("uv sync --extra photo" in c.value for c in app.caption)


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
    plan_pickups(conn, datetime.now(IST))
    match = conn.execute("SELECT max(id) FROM matches").fetchone()[0]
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
    assert "No stops planned for this vehicle. The coordinator plans routes." in [
        i.value for i in app.info
    ]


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
    assert any(c.startswith("In about ") and "Location 10 s ago." in c for c in words(app))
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
