"""The recorder on step 1 and the screen where a spoken list is checked."""

import json
from datetime import datetime, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from intake import speech
from intake.speech import Heard
from intake.spoken import heard_time
from intake.text_parser import read_speech
from intake.units import IST
from test_app import card_photo, database, no_real_model, saved  # noqa: F401  (fixtures)
from test_photo_classifier import favouring
from test_voice_reader import THREE, food, model
from ui import recorder

# Food 2's diet is left for the person: "kurma" could be either.
KURMA = "and 3 kilos of kurma"
FOODS = (
    food("We have 30 plates of veg pulao left cooked at 1 o clock", category="cooked_meal"),
    food("About 8 kilos of sambar is in the fridge", category="gravy_dairy"),
    food("Chicken biryani for 25 people", category="cooked_meal"),
)


def screen(said=THREE, foods=FOODS, donor=1):
    """The check screen for a recording, as if it had just been heard."""
    reading = read_speech(said, datetime.now(IST), model(*foods))
    app = AppTest.from_file("../app.py", default_timeout=30)
    app.session_state["voice"] = {
        "take": 1, "donor": donor, "tier": "people", "heard": Heard(said, "en"),
        "reading": reading,
    }
    app.run()
    assert not app.exception
    return app


def titles(app):
    return [title.value for title in app.title]


def log(database):
    lines = database.with_name("voice_log.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def post(app):
    app.button(key="voice_post").click().run()
    assert not app.exception
    return app


@pytest.mark.parametrize("installed", [True, False])
def test_step_one_offers_the_recorder_when_voice_is_installed(installed, database, monkeypatch):
    monkeypatch.setattr(speech, "installed", lambda: installed)
    drawn = []
    monkeypatch.setattr(recorder, "record", lambda key: drawn.append(key))
    app = AppTest.from_file("../app.py", default_timeout=30).run()

    assert bool(drawn) is installed
    assert any("uv sync --extra voice" in c.value for c in app.caption) is not installed
    if installed:
        assert app.segmented_control(key="spoken_language").value == "en"


def test_the_chosen_language_is_the_one_heard(database, monkeypatch):
    clips, asked = [b"the recording"], []

    def transcribe(clip, language):
        asked.append((clip, language))
        return Heard("முப்பது பிளேட் சாதம்", language)

    monkeypatch.setattr(speech, "installed", lambda: True)
    monkeypatch.setattr(speech, "transcribe", transcribe)
    monkeypatch.setattr(recorder, "record", lambda key: clips.pop() if clips else None)
    app = AppTest.from_file("../app.py", default_timeout=30)
    app.session_state["spoken_language"] = "ta"
    app.run()

    assert asked == [(b"the recording", "ta")]
    assert "Check what I heard" in titles(app)
    assert "முப்பது பிளேட் சாதம்" in [block.value for block in app.text]
    assert log(database)[-1]["language"] == "ta"


def test_each_food_heard_has_its_own_card(database):
    app = screen()

    assert "Check what I heard" in titles(app)
    assert [s.value for s in app.subheader if s.value.startswith("Food ")] == [
        "Food 1", "Food 2", "Food 3",
    ]
    shown = [block.value for block in app.text]
    assert THREE in shown
    assert "Chicken biryani for 25 people" in shown
    assert app.selectbox(key="voice_1_2_category_people").value == "gravy_dairy"
    assert app.selectbox(key="voice_1_2_storage").value == "chilled"
    assert app.radio(key="voice_1_1_diet").value == "veg"
    assert app.radio(key="voice_1_3_diet").value == "non_veg"
    one_o_clock = heard_time(THREE, datetime.now(IST))  # 13:00, or 01:00 before then
    assert app.time_input(key="voice_1_1_cooked").value == one_o_clock
    assert app.number_input(key="voice_1_2_quantity_people_kg").value == 8.0


def test_posting_names_what_each_food_still_needs(database):
    said = f"{THREE} {KURMA}"
    app = post(screen(said, (*FOODS, food(KURMA, category="gravy_dairy"))))

    errors = [error.value for error in app.error]
    assert "Food 4: choose veg or non-veg." in errors
    assert not any(error.startswith(("Food 1", "Food 2", "Food 3")) for error in errors)
    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 0


def checked(app):
    """Tick the safety box, with the pulao's time moved to now so it is not too old."""
    app.time_input(key="voice_1_1_cooked").set_value(just_now())
    app.checkbox(key="voice_1_tick_people_0").check()
    return app


def just_now():
    return (datetime.now(IST) - timedelta(minutes=20)).time().replace(second=0, microsecond=0)


def test_a_checked_list_posts_every_food_and_logs_it(database):
    app = post(checked(screen()))

    assert saved(database, "SELECT COUNT(*), SUM(quantity_kg) FROM batches")[:] == (3, 30.0)
    assert any(s.value.startswith("Posted 3 batches") for s in app.success)
    assert "Who is it for?" in titles(app)  # ready for the next one
    [posted] = [entry for entry in log(database) if entry["event"] == "posted"]
    assert [batch["category"] for batch in posted["batches"]] == [
        "cooked_meal", "gravy_dairy", "cooked_meal",
    ]


def test_the_safety_tick_is_needed(database):
    app = screen()
    app.time_input(key="voice_1_1_cooked").set_value(just_now())
    post(app)

    assert any("untouched and safe" in error.value for error in app.error)
    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 0


def test_a_food_left_out_is_not_posted(database):
    app = screen()
    app.checkbox(key="voice_1_1_out").check().run()
    app.checkbox(key="voice_1_tick_people_0").check()
    post(app)

    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 2
    assert log(database)[-1]["left_out"] == 1


def test_back_drops_the_recording(database):
    app = screen()
    app.button(key="voice_back").click().run()

    assert "Who is it for?" in titles(app)


def test_a_recording_for_another_supplier_is_dropped(database):
    assert "Who is it for?" in titles(screen(donor=2))


def hours_ago(hours):
    return (datetime.now(IST) - timedelta(hours=hours)).strftime("%H:%M")


def test_a_time_that_was_said_fills_cooked_at(database):
    said_at = hours_ago(1)
    said = f"30 plates veg pulao cooked at {said_at}"
    app = screen(said, (food(said, category="cooked_meal"),))

    assert app.time_input(key="voice_1_1_cooked").value.strftime("%H:%M") == said_at
    assert "The time you said." in [c.value for c in app.caption]


def test_a_later_time_than_the_one_said_is_warned_about_and_undone_in_one_tap(database):
    said_at = hours_ago(1)
    said = f"30 plates veg pulao cooked at {said_at}"
    app = screen(said, (food(said, category="cooked_meal"),))
    app.time_input(key="voice_1_1_cooked").set_value(datetime.now(IST).time()).run()

    assert any(said_at in warning.value for warning in app.warning)
    app.button(key="voice_1_1_use_time").click().run()

    assert app.time_input(key="voice_1_1_cooked").value.strftime("%H:%M") == said_at


def test_a_food_past_its_deadline_says_so_before_posting(database):
    said = f"30 plates veg pulao cooked at {hours_ago(6)}"
    app = screen(said, (food(said, category="cooked_meal"),))

    assert any("Too old for people" in warning.value for warning in app.warning)


def test_litres_say_that_they_are_read_as_kilograms(database):
    said = "5 litres of sambar"
    app = screen(said, (food(said, category="gravy_dairy"),))

    assert "Litres are read as kg." in [c.value for c in app.caption]


def test_a_food_with_no_time_offers_the_time_said_for_another(database):
    said_at = hours_ago(1)
    said = f"veg pulao cooked at {said_at} and 5 kg sambar"
    app = screen(said, (food(f"veg pulao cooked at {said_at}"), food("5 kg sambar")))

    assert any(said_at in c.value for c in app.caption)
    app.button(key="voice_1_2_use_time").click().run()

    assert app.time_input(key="voice_1_2_cooked").value.strftime("%H:%M") == said_at


def test_a_time_heard_in_no_food_is_pointed_out(database):
    app = screen(foods=(food("veg pulao"), FOODS[1], FOODS[2]))

    said_at = f"{heard_time(THREE, datetime.now(IST)):%H:%M}"
    assert any(said_at in warning.value for warning in app.warning)


def test_an_amount_heard_in_no_food_is_pointed_out(database):
    app = screen(foods=(food("veg pulao"), FOODS[1], FOODS[2]))

    assert any("30 meals" in warning.value for warning in app.warning)


# Foods the voice missed can be added, and every card takes a photo.


def add(app):
    app.button(key="voice_add_food").click().run()
    assert not app.exception
    return app


def test_a_missed_food_can_be_added_and_posted_with_the_rest(database):
    app = add(checked(screen()))

    assert [s.value for s in app.subheader if s.value.startswith("Food ")] == [
        "Food 1", "Food 2", "Food 3", "Food 4",
    ]
    assert app.selectbox(key="voice_1_4_category_people").value is None
    assert app.radio(key="voice_1_4_diet").value is None
    assert app.number_input(key="voice_1_4_quantity_people_meals").value is None
    assert not any(c.value.startswith("Please choose") for c in app.caption)

    post(app)
    assert [e.value for e in app.error] == [
        "Food 4: choose a category, choose veg or non-veg, enter a quantity."
    ]
    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 0

    app.selectbox(key="voice_1_4_category_people").set_value("bread")
    app.radio(key="voice_1_4_diet").set_value("veg")
    app.number_input(key="voice_1_4_quantity_people_meals").set_value(10)
    post(app)

    assert saved(database, "SELECT COUNT(*), SUM(quantity_kg) FROM batches")[:] == (4, 34.0)
    [posted] = [entry for entry in log(database) if entry["event"] == "posted"]
    assert (posted["added"], posted["left_out"]) == (1, 0)


def test_an_added_food_left_out_is_counted_as_left_out(database):
    app = add(checked(screen()))
    app.checkbox(key="voice_1_4_out").check()
    post(app)

    assert saved(database, "SELECT COUNT(*) FROM batches")[0] == 3
    [posted] = [entry for entry in log(database) if entry["event"] == "posted"]
    assert (posted["added"], posted["left_out"]) == (1, 1)


def test_a_food_can_be_added_when_none_was_heard(database):
    app = add(screen("hello there", ()))

    assert [s.value for s in app.subheader if s.value.startswith("Food ")][-1].startswith("Food ")
    assert app.button(key="voice_post").disabled is False


def test_a_photo_on_a_card_fills_only_what_the_words_left_empty(database, card_photo):
    card_photo("voice_1_4_photo", favouring("bread", "non_veg"))
    app = screen(f"{THREE} {KURMA}", (*FOODS, food(KURMA, category="gravy_dairy")))

    assert app.selectbox(key="voice_1_4_category_people").value == "gravy_dairy"  # as heard
    assert app.radio(key="voice_1_4_diet").value == "non_veg"  # nobody had said
    assert app.radio(key="voice_1_1_diet").value == "veg"  # another card is not touched
    assert len([m for m in app.markdown if "Photo guess" in m.value]) == 1


def test_a_photo_fills_an_added_food(database, card_photo):
    card_photo("voice_1_4_photo", favouring("bread", "non_veg"))
    app = add(screen())

    assert app.selectbox(key="voice_1_4_category_people").value == "bread"
    assert app.radio(key="voice_1_4_diet").value == "non_veg"


def test_a_non_veg_photo_never_changes_a_veg_card_but_asks_to_check(database, card_photo):
    card_photo("voice_1_1_photo", favouring("cooked_meal", "non_veg"))
    app = screen()

    assert app.radio(key="voice_1_1_diet").value == "veg"
    assert any(w.value.startswith("The photo looks non-veg") for w in app.warning)


def test_a_card_quantity_far_from_its_photo_is_pointed_out(database, card_photo):
    card_photo("voice_1_2_photo", favouring("gravy_dairy", "veg", size="small"))
    app = screen()  # 8 kg of sambar

    assert any(
        w.value.startswith("The photo suggests about 0.4 to 3 kg, but you entered 8 kg.")
        for w in app.warning
    )
