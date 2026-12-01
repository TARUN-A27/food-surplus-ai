"""Several foods from one spoken text. The model is a stand-in; its answers copy real ones."""

from datetime import datetime, time

import pytest

from intake.text_parser import Detail, ask_items, read_message, read_speech
from intake.units import IST

NIGHT = datetime(2026, 11, 30, 22, 0, tzinfo=IST)
THREE = (
    "We have 30 plates of veg pulao left cooked at 1 o clock. About 8 kilos of sambar is in the"
    " fridge. Chicken biryani for 25 people."
)


def food(*words, category="unknown", diet="unknown"):
    return {"words": list(words), "category": category, "diet": diet}


def model(*foods):
    return lambda text: list(foods)


def test_one_recording_of_three_foods_gives_three_to_check():
    answer = model(
        food("We have 30 plates of veg pulao left cooked at 1 o clock",
             category="cooked_meal", diet="veg"),
        food("About 8 kilos of sambar is in the fridge", category="gravy_dairy"),
        food("Chicken biryani for 25 people", category="cooked_meal", diet="non_veg"),
    )

    pulao, sambar, biryani = read_speech(THREE, NIGHT, answer).items

    assert (pulao.category, pulao.quantity) == (Detail("cooked_meal"), Detail((30, "meals")))
    assert (pulao.diet, sambar.diet) == (Detail("veg"), Detail("veg"))  # read from the meal
    assert (pulao.cooked, pulao.storage) == (time(13, 0), None)
    assert (sambar.category, sambar.quantity) == (Detail("gravy_dairy"), Detail((8, "kg")))
    assert (sambar.storage, sambar.cooked) == ("chilled", None)
    assert (biryani.diet, biryani.quantity) == (Detail("non_veg"), Detail((25, "meals")))


def test_nothing_said_is_left_out_when_every_food_is_found():
    answer = model(
        food("We have 30 plates of veg pulao", category="cooked_meal"),
        food("About 8 kilos of sambar", category="gravy_dairy"),
        food("Chicken biryani for 25 people", category="cooked_meal"),
    )

    assert read_speech(THREE, NIGHT, answer).unlisted == ()


def test_an_amount_said_but_in_no_food_is_reported():
    # The model names the food without its amount, so the sentence is not added again.
    answer = model(
        food("veg pulao", category="cooked_meal"),
        food("About 8 kilos of sambar", category="gravy_dairy"),
        food("Chicken biryani", category="cooked_meal"),
    )

    assert read_speech(THREE, NIGHT, answer).unlisted == ("25 meals", "30 meals")


# The user's own recording (2026-12-01), and the model's answer to it: "biry-ani".
BIRYANI = (
    "Today I cooked a chicken biryani by 10 pm and with that I have a 10 kg of chicken biryani"
    " and also a 10 liters of chicken gravy."
)


def test_a_copy_that_differs_only_in_punctuation_is_kept_as_it_was_heard():
    answer = model(
        food("Today I cooked a chicken biryani by 10 pm", category="cooked_meal"),
        food(
            "with that I have a 10 kg of chicken biry-ani and also a 10 liters of chicken gravy",
            category="gravy_dairy",
        ),
    )

    reading = read_speech(BIRYANI, NIGHT, answer)

    biryani, gravy = reading.items  # the biryani named twice is one food
    assert (biryani.quantity, biryani.cooked) == (Detail((10, "kg")), time(22, 0))
    assert "10 kg of chicken biryani" in biryani.words
    assert gravy.quantity == Detail((10, "kg"))
    assert reading.unlisted == ()


def test_the_same_dish_with_another_diet_stays_a_food_of_its_own():
    said = "veg biryani cooked at noon and 5 kg chicken biryani"
    answer = model(food("veg biryani cooked at noon"), food("5 kg chicken biryani"))

    assert len(read_speech(said, NIGHT, answer).items) == 2


def test_a_sentence_with_an_amount_the_model_skipped_becomes_a_food():
    answer = model(food("30 plates of veg pulao", category="cooked_meal"))

    items = read_speech(THREE, NIGHT, answer).items

    assert [item.quantity for item in items] == [
        Detail((30, "meals")), Detail((8, "kg")), Detail((25, "meals"))
    ]


def test_an_amount_with_no_food_named_adds_nothing():
    reading = read_speech("we waited 10 minutes. it is 5 kg", NIGHT, model())

    assert (reading.items, reading.unlisted) == ((), ("5 kg",))


def test_two_equal_amounts_are_both_reported():
    reading = read_speech("10 kg and also 10 kg", NIGHT, model())

    assert reading.unlisted == ("10 kg", "10 kg")


def test_tamil_words_and_numbers_are_read_by_the_app():
    said = "முட்டை குழம்பு, இருபத்தைந்து பேருக்கு"

    [item] = read_speech(said, NIGHT, model(food(said, category="gravy_dairy"))).items

    assert item.category == Detail("gravy_dairy")
    assert item.diet == Detail("non_veg")
    assert item.quantity == Detail((25, "meals"))


def test_words_about_all_the_foods_reach_each_one():
    said = "सब कुछ फ्रिज में है, दस किलो दाल और बीस लोगों के लिए चावल"
    answer = model(
        food("सब कुछ फ्रिज में है", "दस किलो दाल", category="gravy_dairy"),
        food("सब कुछ फ्रिज में है", "बीस लोगों के लिए चावल", category="cooked_meal"),
    )

    dal, rice = read_speech(said, NIGHT, answer).items

    assert (dal.quantity, dal.storage) == (Detail((10, "kg")), "chilled")
    assert (rice.quantity, rice.storage) == (Detail((20, "meals")), "chilled")


def test_a_food_the_supplier_did_not_say_is_dropped():
    answer = model(
        food("Chicken biryani for 25 people", category="cooked_meal"),
        food("40 rotis made this morning", category="bread"),
    )

    assert not any("rotis" in item.words for item in read_speech(THREE, NIGHT, answer).items)


def test_words_the_model_changed_give_no_details():
    answer = model(food("Chicken biryani for 25 people", "about 80 kilos", category="cooked_meal"))

    biryani = read_speech(THREE, NIGHT, answer).items[0]

    assert biryani.quantity == Detail((25, "meals"))
    assert "80" not in biryani.words


def test_the_same_food_twice_is_listed_once():
    twice = food("Chicken biryani for 25 people", category="cooked_meal")

    items = read_speech(THREE, NIGHT, model(twice, dict(twice))).items

    assert sum("biryani" in item.words for item in items) == 1


def test_the_words_decide_the_common_category_over_the_model():
    said = "paneer curry, no amount"

    [item] = read_speech(said, NIGHT, model(food(said, category="cut_fruit"))).items

    assert item.category == Detail("gravy_dairy")
    assert item.quantity == Detail()


@pytest.mark.parametrize(
    "said, category",
    [
        # Any variety goes under its common category (the user, 2026-11-30).
        ("2 liters of chicken gravy", "gravy_dairy"),
        ("kadai veg kurma", "gravy_dairy"),
        ("राजमा बचा है", "gravy_dairy"),
        ("வத்தக்குழம்பு", "gravy_dairy"),
        ("காய்கறி கூட்டு", "gravy_dairy"),
        ("10 kg of chicken biriyan", "cooked_meal"),
        ("சிக்கன்பிரியாணி", "cooked_meal"),
        ("மசால் வடை", "cooked_meal"),
        ("छोले और चावल", "gravy_dairy"),  # a mix with a gravy is filed as gravy
    ],
)
def test_any_variety_is_filed_under_its_common_category(said, category):
    [item] = read_speech(said, NIGHT, model(food(said))).items

    assert item.category == Detail(category)


@pytest.mark.parametrize(
    "said_by_model, expected",
    [
        ("gravy_dairy", Detail("gravy_dairy")),  # a shorter time: safe to fill
        ("cooked_meal", Detail("cooked_meal")),
        ("bread", Detail(None, "bread")),  # a longer time needs the person
        ("scraps", Detail(None, "scraps")),
        ("unknown", Detail()),
    ],
)
def test_a_dish_with_no_known_word_takes_the_models_category_when_that_is_safe(
    said_by_model, expected
):
    said = "andhra special dish, five kilos"

    [item] = read_speech(said, NIGHT, model(food(said, category=said_by_model))).items

    assert item.category == expected


def test_without_the_model_the_rules_read_the_whole_text_as_one_food():
    reading = read_speech(THREE, NIGHT, lambda text: None)

    assert reading.by_model is False
    [item] = reading.items
    assert item.quantity == Detail()  # three amounts: not sure which
    assert item.diet == Detail("non_veg")


def test_speech_with_no_food_gives_nothing():
    reading = read_speech("hello, please come and collect soon", NIGHT, model())

    assert (reading.items, reading.by_model) == ((), True)


def test_the_item_reader_is_off_when_the_model_is_turned_off(monkeypatch):
    monkeypatch.setenv("FOOD_TEXT_MODEL", "off")

    assert ask_items("30 plates of rice") is None


@pytest.mark.parametrize("said", ["5 litres of sambar", "அஞ்சு லிட்டர் சாம்பார்", "पांच लीटर सांभर"])
def test_litres_of_food_are_read_as_kilograms(said):
    [item] = read_speech(said, NIGHT, model(food(said, category="gravy_dairy"))).items

    assert item.quantity == Detail((5, "kg"))


@pytest.mark.parametrize(
    "said, by_model, diet",
    [
        ("chicken biryani", "veg", Detail("non_veg")),  # a meat word always wins
        ("முட்டை குழம்பு", "unknown", Detail("non_veg")),
        ("30 plates veg pulao", "veg", Detail("veg")),
        ("वेज बिरयानी", "unknown", Detail("veg")),
        ("சைவ சாப்பாடு", "veg", Detail("veg")),
        ("veg biryani", "non_veg", Detail(None, "non_veg")),  # they disagree: ask
        ("eight kilos of sambar", "unknown", Detail("veg")),  # a vegetarian dish
        ("दाल चावल", "veg", Detail("veg")),
        ("தயிர் சாதம்", "unknown", Detail("veg")),
        ("10 kg of rice", "veg", Detail("veg")),
        ("காய்கறி பொரியல்", "unknown", Detail("veg")),
        ("ambur biryani", "non_veg", Detail("non_veg")),  # the model's non-veg is the safe side
        ("biryani for 20 people", "veg", Detail(None, "veg")),  # could be either: ask
        ("kurma, five kilos", "unknown", Detail()),
        ("rice and mutton curry", "veg", Detail("non_veg")),
    ],
)
def test_veg_or_non_veg_is_read_from_the_meal(said, by_model, diet):
    [item] = read_speech(said, NIGHT, model(food(said, diet=by_model))).items

    assert item.diet == diet


def test_a_time_said_that_no_food_holds_is_reported():
    answer = model(food("veg pulao"), food("About 8 kilos of sambar", category="gravy_dairy"))

    assert read_speech(THREE, NIGHT, answer).unlisted_time == time(13, 0)


def test_a_time_that_a_food_holds_is_not_reported_twice():
    said = "veg pulao cooked at 1 o clock"

    assert read_speech(said, NIGHT, model(food(said))).unlisted_time is None


def test_a_time_written_with_a_full_stop_is_still_the_cooked_time():
    said = (
        "Chicken biryani, 20 meals, cooked at 12.30. Vegetable curry, 5 liters,"
        " cooked at 1 o'clock."
    )
    answer = model(
        food("Chicken biryani, 20 meals, cooked at 12.30", category="cooked_meal"),
        food("Vegetable curry, 5 liters, cooked at 1 o'clock", category="gravy_dairy"),
    )

    biryani, curry = read_speech(said, NIGHT, answer).items
    [whole] = read_speech(said, NIGHT, lambda text: None).items  # no model: one food, first time

    assert (biryani.cooked, curry.cooked, whole.cooked) == (time(12, 30), time(13, 0), time(12, 30))


def test_two_foods_the_model_kept_together_are_split():
    said = "10 kg वाइट राइस और 7 kg बिर्यानी है"  # the user's own recording (2026-11-30)

    rice, biryani = read_speech(said, NIGHT, model(food(said, category="cooked_meal"))).items

    assert (rice.quantity, rice.category, rice.diet) == (
        Detail((10, "kg")), Detail("cooked_meal"), Detail("veg")
    )
    assert (biryani.quantity, biryani.category) == (Detail((7, "kg")), Detail("cooked_meal"))
    assert biryani.diet == Detail()  # a biryani can be either


def test_an_amount_that_cannot_be_read_leaves_the_quantity_empty():
    said = "10 kg rice ஆர் லிட்டரி சாம்பார்"  # "six litres" misheard

    [item] = read_speech(said, NIGHT, model(food(said))).items

    assert item.quantity == Detail()


def test_a_typed_tamil_message_is_read_too():
    reading = read_message(
        "பன்னீர் குழம்பு முப்பது பிளேட்", lambda text: {"category": "gravy_dairy"}
    )

    assert reading.category == Detail("gravy_dairy")
    assert reading.quantity == Detail((30, "meals"))


@pytest.mark.parametrize("first, second", [
    ("cooked at 10 am", "cooked at 12 pm"),
    ("kept in the fridge", ""),  # one in the fridge must not lend the other its longer deadline
])
def test_the_same_dish_cooked_or_kept_differently_stays_two_foods(first, second):
    words = [f"chicken biryani {first}", f"5 kg chicken biryani {second}"]
    answer = model(*(food(each) for each in words))

    assert len(read_speech(" and ".join(words), NIGHT, answer).items) == 2


@pytest.mark.parametrize("word", ["miryani", "miriyane", "miriáni", "brianne"])
def test_biryani_as_the_voice_model_has_misheard_it_is_still_a_cooked_meal(word):
    [item] = read_speech(f"10 kg of veg {word}", NIGHT, lambda text: None).items
    assert (item.category.value, item.quantity.value) == ("cooked_meal", (10, "kg"))
