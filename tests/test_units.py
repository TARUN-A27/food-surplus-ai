import pytest

from intake.units import kg_to_meals, meals_to_kg


def test_meals_and_kilograms_convert_both_ways():
    assert meals_to_kg(200) == pytest.approx(80.0)
    assert kg_to_meals(72) == 180
