"""Units and time used across the app. Quantities are stored in kg."""

from datetime import timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")

# Unverified: no trusted source yet (plan.md, open questions).
MEAL_KG = 0.4


def meals_to_kg(meals: float) -> float:
    return meals * MEAL_KG


def kg_to_meals(kg: float) -> int:
    return round(kg / MEAL_KG)
