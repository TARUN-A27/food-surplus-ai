from datetime import datetime, timedelta

import pytest

from intake.units import IST
from match.assignment import Batch, Receiver, Vehicle, plan_offers, travel_minutes

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=IST)


def batch(id=1, tier="people", category="cooked_meal", diet="veg", kg=20, hours=2, excluded=()):
    deadline = NOW + timedelta(hours=hours)
    return Batch(id, tier, category, diet, kg, deadline, 12.97, 77.59, frozenset(excluded))


def receiver(id=1, type="ngo", kg=100, opens="00:00", closes="23:59", diet="any", lat=12.97,
             lon=77.60):
    return Receiver(id, type, kg, opens, closes, diet, lat, lon)


def van(kg=500, insulated=True, use="food"):
    return Vehicle(use, insulated, kg, 12.97, 77.59)


def own(owner, kg=500, insulated=True):
    """A van that belongs to one NGO."""
    return Vehicle("food", insulated, kg, 12.97, 77.59, owner)


def sent(offers):
    return {(offer.batch_id, offer.receiver_id): offer.kg for offer in offers}


def test_a_veg_only_receiver_gets_no_non_veg_food():
    offers = plan_offers([batch(diet="non_veg")], [receiver(diet="veg_only")], [van()], NOW)
    assert offers == []


def test_a_batch_splits_across_receivers():
    offers = plan_offers([batch(kg=20)], [receiver(1, kg=15), receiver(2, kg=15)], [van()], NOW)
    assert len(offers) == 2
    assert sum(offer.kg for offer in offers) == pytest.approx(20)


def test_a_receiver_closed_until_after_the_deadline_gets_nothing():
    closed = receiver(opens="15:00", closes="20:00")
    assert plan_offers([batch(hours=2)], [closed], [van()], NOW) == []


def test_long_life_food_waits_for_a_morning_opening():
    bread = batch(tier="animals", category="bread", hours=20)
    shelter = receiver(type="animal_shelter", opens="06:00", closes="11:00")
    [offer] = plan_offers([bread], [shelter], [van()], NOW)
    assert offer.arrives == datetime(2026, 12, 2, 6, 0, tzinfo=IST)


def test_food_that_cannot_arrive_in_time_is_not_offered():
    far = receiver(lat=13.97)  # about 111 km, over four hours away
    assert plan_offers([batch(hours=2)], [far], [van()], NOW) == []


def test_perishable_food_for_people_needs_an_insulated_van():
    plain = van(insulated=False)
    assert plan_offers([batch(category="cooked_meal")], [receiver()], [plain], NOW) == []
    assert plan_offers([batch(category="bread")], [receiver()], [plain], NOW) != []


def test_compost_travels_only_by_waste_vehicle():
    scraps = batch(tier="compost", category="scraps", hours=24)
    unit = receiver(type="compost_unit")
    assert plan_offers([scraps], [unit], [van()], NOW) == []
    truck = van(use="waste", insulated=False)
    assert sent(plan_offers([scraps], [unit], [van(), truck], NOW)) == {(1, 1): 20}


def test_people_come_before_animals_when_vans_are_full():
    batches = [
        batch(1, category="bread"),
        batch(2, tier="animals", category="bread", hours=18),
    ]
    receivers = [receiver(1), receiver(2, type="animal_shelter")]
    offers = plan_offers(batches, receivers, [van(kg=20, insulated=False)], NOW)
    assert sent(offers) == {(1, 1): 20}


def test_the_nearer_receiver_is_preferred():
    near, far = receiver(1, lon=77.60), receiver(2, lon=77.70)
    assert sent(plan_offers([batch()], [far, near], [van()], NOW)) == {(1, 1): 20}


def test_delivering_more_food_beats_a_shorter_trip():
    batches = [batch(1, kg=10, diet="veg"), batch(2, kg=10, diet="non_veg")]
    near_any = receiver(1, kg=10, lon=77.60)
    far_veg = receiver(2, kg=10, diet="veg_only", lon=77.70)
    offers = plan_offers(batches, [near_any, far_veg], [van()], NOW)
    assert sent(offers) == {(2, 1): 10, (1, 2): 10}


def test_an_excluded_receiver_is_skipped():
    near, far = receiver(1, lon=77.60), receiver(2, lon=77.70)
    offers = plan_offers([batch(excluded={1})], [near, far], [van()], NOW)
    assert sent(offers) == {(1, 2): 20}


def test_pending_loads_use_up_vehicle_capacity():
    offers = plan_offers([batch()], [receiver()], [van(kg=20)], NOW, committed={(None, "insulated"): 15})
    assert sent(offers) == {(1, 1): 5}


def test_an_offer_smaller_than_half_a_meal_is_not_made():
    assert plan_offers([batch()], [receiver(kg=0.1)], [van()], NOW) == []


def test_a_remainder_just_under_half_a_meal_is_not_offered():
    near, far = receiver(1, kg=10, lon=77.60), receiver(2, lon=77.70)
    assert sent(plan_offers([batch(kg=10.194)], [near, far], [van()], NOW)) == {(1, 1): 10}


def test_travel_time_assumes_25_km_per_hour():
    assert travel_minutes(0, 0, 25 / 111.195, 0) == pytest.approx(60, abs=0.1)


def test_an_ngos_own_van_serves_it():
    assert sent(plan_offers([batch()], [receiver(1)], [own(1)], NOW)) == {(1, 1): 20}


def test_an_ngo_with_its_own_van_gets_only_food_that_van_can_carry():
    # Cooked food needs insulation, and a shared insulated van does not stand in.
    assert plan_offers([batch()], [receiver(1)], [own(1, insulated=False), van()], NOW) == []


def test_another_ngos_van_never_counts():
    assert plan_offers([batch()], [receiver(2)], [own(1)], NOW) == []


def test_an_ngo_without_a_van_of_its_own_uses_the_shared_ones():
    offers = plan_offers([batch()], [receiver(2)], [own(1), van()], NOW)
    assert sent(offers) == {(1, 2): 20}


def test_a_shelter_never_uses_an_ngos_van():
    bread, shelter = batch(tier="animals", category="bread"), receiver(5, type="animal_shelter")
    assert plan_offers([bread], [shelter], [own(1)], NOW) == []


def test_an_ngo_is_offered_no_more_than_its_own_vans_hold():
    near, far = receiver(1), receiver(2, lon=77.70)
    offers = plan_offers([batch(kg=50)], [near, far], [own(1, kg=15), van()], NOW)
    assert sent(offers) == {(1, 1): 15, (1, 2): 35}


def test_pending_food_counts_against_the_vans_that_carry_it():
    near, far = receiver(1), receiver(2, lon=77.70)
    offers = plan_offers(
        [batch(kg=60)], [near, far], [own(1, kg=20), van(kg=20)], NOW,
        committed={(1, "insulated"): 15},
    )
    assert sent(offers) == {(1, 1): 5, (1, 2): 20}
