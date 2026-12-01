from datetime import timedelta

import pytest

from match.assignment import travel_minutes
from route.runs import accept_pickups
from route.tracking import (
    SERVICE_MINUTES,
    STALE_MINUTES,
    arrivals,
    fresh,
    remaining_stops,
    usable,
)
from store import actions, queries
from store.db import SCHEMA_VERSION
from test_route_runs import NOW, add_match, database, saved

DONOR = (12.97, 77.59)
RECEIVER = (12.97, 77.60)
SOUTH = (12.96, 77.59)  # about 1.1 km from the donor


def positions(conn):
    return conn.execute("SELECT * FROM vehicle_positions").fetchall()


def planned_match(conn):
    match = add_match(conn)
    accept_pickups(conn, 1, [match], NOW)
    return match


def test_the_schema_has_positions_and_a_picked_up_time():
    conn = database()
    assert SCHEMA_VERSION >= 4
    assert positions(conn) == []
    assert saved(conn, add_match(conn))["picked_up_at"] is None


def test_a_new_position_replaces_the_last_one_for_its_vehicle():
    conn = database()
    actions.save_position(conn, 1, 12.97, 77.59, 30, NOW)
    later = NOW + timedelta(seconds=5)
    actions.save_position(conn, 1, 12.98, 77.60, 12, later)

    [row] = positions(conn)
    assert (row["lat"], row["lon"], row["accuracy_m"]) == (12.98, 77.60, 12)
    assert row["seen_at"] == later.isoformat()


@pytest.mark.parametrize(
    "lat, lon, accuracy",
    [
        (float("nan"), 77.6, 10),
        (float("inf"), 77.6, 10),
        (91, 77.6, 10),
        (12.9, -181, 10),
        (12.9, 77.6, -1),
        (12.9, 77.6, float("nan")),
        ("north", 77.6, 10),
        (None, 77.6, 10),
        (12.9, 77.6, None),
    ],
)
def test_a_position_that_is_not_a_place_is_refused_and_not_kept(lat, lon, accuracy):
    conn = database()
    with pytest.raises(ValueError):
        actions.save_position(conn, 1, lat, lon, accuracy, NOW)
    assert positions(conn) == []


def test_a_position_for_a_vehicle_that_does_not_exist_is_refused():
    conn = database()
    with pytest.raises(ValueError, match="no such vehicle"):
        actions.save_position(conn, 99, 12.9, 77.6, 10, NOW)


def test_stopping_deletes_the_position_and_stopping_twice_is_fine():
    conn = database()
    actions.save_position(conn, 1, 12.9, 77.6, 10, NOW)
    actions.clear_position(conn, 1)
    actions.clear_position(conn, 1)
    assert positions(conn) == []
    assert queries.position(conn, 1) is None


def test_a_position_goes_stale_after_five_minutes():
    conn = database()
    actions.save_position(conn, 1, 12.9, 77.6, 10, NOW)
    row = queries.position(conn, 1)
    assert STALE_MINUTES == 5
    assert fresh(row, NOW + timedelta(minutes=4, seconds=59))
    assert not fresh(row, NOW + timedelta(minutes=5, seconds=1))
    assert not fresh(None, NOW)


def test_the_driver_confirms_a_pickup_once():
    conn = database()
    match = planned_match(conn)
    actions.confirm_pickup(conn, match, NOW + timedelta(minutes=2))
    assert saved(conn, match)["picked_up_at"] == (NOW + timedelta(minutes=2)).isoformat()
    with pytest.raises(ValueError, match="cannot be confirmed"):
        actions.confirm_pickup(conn, match, NOW + timedelta(minutes=3))


@pytest.mark.parametrize("status", ["offered", "rejected", "received", "dropped"])
def test_only_an_accepted_match_can_be_picked_up(status):
    conn = database()
    match = add_match(conn, status=status)
    with pytest.raises(ValueError, match="cannot be confirmed"):
        actions.confirm_pickup(conn, match, NOW)


def test_a_match_with_no_vehicle_yet_cannot_be_picked_up():
    conn = database()
    match = add_match(conn)  # accepted, but routes are not planned
    with pytest.raises(ValueError, match="cannot be confirmed"):
        actions.confirm_pickup(conn, match, NOW)
    assert saved(conn, match)["picked_up_at"] is None


def test_the_stops_left_are_the_pickup_then_the_drop_off_in_planned_order():
    conn = database()
    match = planned_match(conn)
    stops = remaining_stops(queries.matches_for_vehicle(conn, 1))

    assert [(s.match_id, s.kind) for s in stops] == [(match, "pickup"), (match, "dropoff")]
    assert (stops[0].lat, stops[0].lon) == DONOR
    assert (stops[1].lat, stops[1].lon) == RECEIVER
    assert stops[0].planned_at < stops[1].planned_at


def test_a_picked_up_match_has_only_its_drop_off_left():
    conn = database()
    match = planned_match(conn)
    actions.confirm_pickup(conn, match, NOW)
    stops = remaining_stops(queries.matches_for_vehicle(conn, 1))
    assert [(s.match_id, s.kind) for s in stops] == [(match, "dropoff")]


def test_a_received_or_unplanned_match_has_no_stops():
    conn = database()
    done = planned_match(conn)
    actions.confirm_received(conn, done, 20, NOW)
    add_match(conn)  # accepted, no vehicle
    assert remaining_stops(queries.matches_for_vehicle(conn, 1)) == []


def test_the_estimate_drives_the_stops_in_order_with_loading_time_between():
    conn = database()
    match = planned_match(conn)
    stops = remaining_stops(queries.matches_for_vehicle(conn, 1))

    estimate = arrivals(*SOUTH, stops, NOW)

    to_donor = travel_minutes(*SOUTH, *DONOR)
    to_receiver = travel_minutes(*DONOR, *RECEIVER)
    minutes = {key: (when - NOW).total_seconds() / 60 for key, when in estimate.items()}
    assert minutes[(match, "pickup")] == pytest.approx(to_donor)
    assert minutes[(match, "dropoff")] == pytest.approx(to_donor + SERVICE_MINUTES + to_receiver)


def test_after_the_pickup_the_drop_off_estimate_starts_from_the_van():
    conn = database()
    match = planned_match(conn)
    actions.confirm_pickup(conn, match, NOW)
    stops = remaining_stops(queries.matches_for_vehicle(conn, 1))

    estimate = arrivals(*DONOR, stops, NOW)

    minutes = (estimate[(match, "dropoff")] - NOW).total_seconds() / 60
    assert list(estimate) == [(match, "dropoff")]
    assert minutes == pytest.approx(travel_minutes(*DONOR, *RECEIVER))


def test_a_second_delivery_waits_for_the_first_in_the_estimate():
    conn = database()
    first = planned_match(conn)
    second = planned_match(conn)
    stops = remaining_stops(queries.matches_for_vehicle(conn, 1))

    estimate = arrivals(*DONOR, stops, NOW)

    assert len(stops) == 4
    assert {(first, "pickup"), (second, "dropoff")} <= set(estimate)
    ordered = [estimate[(s.match_id, s.kind)] for s in stops]
    assert ordered == sorted(ordered)
    assert ordered[-1] - ordered[0] >= timedelta(minutes=3 * SERVICE_MINUTES)


@pytest.mark.parametrize("metres, usable_one", [(20, True), (500, True), (501, False), (95852, False)])
def test_only_an_accurate_recent_position_is_where_the_vehicle_is(metres, usable_one):
    conn = database()
    actions.save_position(conn, 1, 12.97, 77.59, metres, NOW)
    [row] = positions(conn)
    assert usable(row, NOW) is usable_one
    assert not usable(row, NOW + timedelta(minutes=10))
    assert not usable(None, NOW)
