from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from intake.units import IST
from route.routing import FreeVehicle, Job, Plan, Trip, alone, plan_routes, servable

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=IST)
DONOR = (12.97, 77.59)
NEAR = (12.97, 77.60)  # about 1.08 km from the donor: 3 minutes at 25 km/h
EAST = (12.97, 77.62)  # 8 minutes east of the donor
WEST = (12.97, 77.56)  # 8 minutes west of it, 16 minutes from EAST


def at(hour, minute=0):
    return NOW.replace(hour=hour, minute=minute)


def job(id=1, tier="people", need="insulated", kg=20, minutes=120, pickup=DONOR, dropoff=NEAR,
        opens="00:00", closes="23:59"):
    deadline = NOW + timedelta(minutes=minutes)
    return Job(id, tier, need, kg, deadline, pickup, dropoff, opens, closes)


def van(id=1, use="food", insulated=True, kg=100, place=DONOR, free_at=NOW, owner=None):
    return FreeVehicle(id, use, insulated, kg, *place, free_at, owner)


def test_one_delivery_is_timed_from_the_vehicle_base():
    plan = plan_routes([job()], [van()], NOW)
    assert plan == Plan([Trip(1, 1, NOW, NOW + timedelta(minutes=8))], [], [])


def test_nothing_to_carry_gives_an_empty_plan():
    assert plan_routes([], [van()], NOW) == Plan([], [], [])


def test_compost_travels_only_by_waste_vehicle():
    scraps = job(tier="compost", need="waste", minutes=24 * 60)
    assert plan_routes([scraps], [van()], NOW).impossible == [1]
    truck = van(2, use="waste", insulated=False)
    [trip] = plan_routes([scraps], [van(), truck], NOW).trips
    assert trip.vehicle_id == 2


def test_perishable_food_for_people_needs_an_insulated_van():
    plain = van(insulated=False)
    assert plan_routes([job()], [plain], NOW).impossible == [1]
    assert plan_routes([job(need="food")], [plain], NOW).trips


def test_a_load_never_exceeds_the_vehicle():
    plan = plan_routes([job(1, kg=60), job(2, kg=60)], [van(kg=100)], NOW)
    first, second = sorted(plan.trips, key=lambda trip: trip.pickup_at)
    assert second.pickup_at >= first.deliver_at
    assert plan_routes([job(kg=150)], [van(kg=100)], NOW).impossible == [1]


@pytest.mark.parametrize("minutes", [5, -5])
def test_food_that_cannot_arrive_in_time_is_impossible(minutes):
    assert plan_routes([job(minutes=minutes)], [van()], NOW) == Plan([], [], [1])


def test_a_receiver_that_opens_soon_is_planned_for_its_opening():
    [trip] = plan_routes([job(minutes=300, opens="14:00")], [van()], NOW).trips
    assert at(14) <= trip.deliver_at <= at(17)


@pytest.mark.parametrize(
    "opens, closes",
    [("16:00", "20:00"), ("06:00", "11:00")],  # later today, and closed until tomorrow
)
def test_a_receiver_that_opens_much_later_makes_the_delivery_wait(opens, closes):
    later = job(minutes=30 * 60, opens=opens, closes=closes)
    assert plan_routes([later], [van()], NOW) == Plan([], [1], [])


def tight(id, tier, kg, place, **changes):
    """Only one of EAST and WEST can be served by one van within 20 minutes."""
    values = dict(id=id, tier=tier, need="food", kg=kg, minutes=20, pickup=place, dropoff=place)
    values.update(changes)
    return job(**values)


def test_food_for_people_wins_when_only_one_delivery_fits():
    jobs = [tight(1, "animals", 50, WEST), tight(2, "people", 10, EAST)]
    plan = plan_routes(jobs, [van()], NOW)
    assert ([trip.match_id for trip in plan.trips], plan.impossible) == ([2], [1])


def test_more_food_wins_within_the_same_tier():
    jobs = [tight(1, "animals", 10, WEST), tight(2, "animals", 50, EAST)]
    plan = plan_routes(jobs, [van()], NOW)
    assert ([trip.match_id for trip in plan.trips], plan.impossible) == ([2], [1])


def test_a_delivery_with_no_room_today_waits_if_it_can_go_tomorrow():
    jobs = [
        tight(id, "people", 10, place, minutes=30 * 60, closes="12:15")
        for id, place in ((1, WEST), (2, EAST))
    ]
    plan = plan_routes(jobs, [van()], NOW)
    assert (len(plan.trips), len(plan.waiting), plan.impossible) == (1, 1, [])


def test_a_busy_vehicle_starts_when_it_is_free():
    free_at = NOW + timedelta(minutes=60)
    [trip] = plan_routes([job()], [van(free_at=free_at)], NOW).trips
    assert trip.pickup_at >= free_at


def test_no_stop_is_planned_before_now():
    now = NOW + timedelta(seconds=30)
    [trip] = plan_routes([job()], [van(free_at=now)], now).trips
    assert trip.pickup_at >= now


def test_a_job_goes_only_to_a_vehicle_of_its_pool():
    theirs = replace(job(), pool=7)
    assert plan_routes([theirs], [van()], NOW).impossible == [1]
    assert plan_routes([job()], [van(owner=7)], NOW).impossible == [1]
    assert plan_routes([theirs], [van(owner=7)], NOW).trips


@pytest.mark.parametrize(
    "the_job, vehicle",
    [
        (job(), van()),
        (job(pickup=EAST), van(place=WEST, free_at=at(12, 30))),
        (job(opens="13:00", minutes=180), van()),
    ],
)
def test_one_job_alone_is_timed_as_the_planner_times_it(the_job, vehicle):
    [trip] = plan_routes([the_job], [vehicle], NOW).trips
    assert alone(the_job, vehicle, NOW) == trip


@pytest.mark.parametrize(
    "the_job, vehicle",
    [
        (job(minutes=2), van()),  # too late
        (job(kg=150), van()),  # too heavy
        (job(), van(use="waste")),
        (job(), van(owner=7)),
        (job(opens="16:00", minutes=300), van()),  # opens more than 3 hours from now
    ],
)
def test_one_job_alone_that_cannot_be_taken_now_has_no_trip(the_job, vehicle):
    assert alone(the_job, vehicle, NOW) is None


def test_a_job_whose_receiver_opens_much_later_can_still_be_served():
    assert servable(job(opens="16:00", minutes=300), [van()], NOW)
    assert not servable(job(minutes=2), [van()], NOW)
    assert not servable(job(), [], NOW)
