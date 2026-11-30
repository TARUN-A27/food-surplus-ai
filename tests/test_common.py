from ui.common import kilograms, quantity


def test_big_and_small_amounts_stay_readable():
    assert kilograms(8) == "8 kg"
    assert kilograms(12.5) == "12.5 kg"
    assert kilograms(1234567.8) == "1,234,568 kg"
    assert quantity(0.4, "people") == "1 meal"
    assert quantity(400000, "people") == "1,000,000 meals"
    assert quantity(0.1, "people") == "under 1 meal"


def test_nothing_is_zero_meals_not_a_fraction():
    assert quantity(0, "people") == "0 meals"


def test_an_amount_that_rounds_up_to_a_thousand_gets_the_separator():
    assert kilograms(999.96) == "1,000 kg"
