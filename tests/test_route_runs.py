import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from time import perf_counter
from types import SimpleNamespace

import pytest

from intake.units import IST
from match.assignment import suits, travel_minutes, vehicle_need
from match.runs import run_matching
from match.runs import open_batches
from route import runs
from route.runs import (
    accept_pickups,
    drop_undeliverable,
    free_vehicle,
    options,
    plan_for,
    undeliverable,
)
from store import actions, queries
from store.db import DATA_DIR, connect, create_schema, seed

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=IST)


def database(path=":memory:"):
    """One donor, one NGO open all day and one insulated 100 kg van at the donor's door."""
    conn = connect(path)
    create_schema(conn)
    conn.execute("INSERT INTO donors VALUES (1, 'Sample Donor 1', 12.97, 77.59)")
    conn.execute(
        "INSERT INTO receivers VALUES (1, 'Sample Shelter 1', 'ngo', 12.97, 77.60, 500,"
        " '00:00', '23:59', 'any')"
    )
    conn.execute("INSERT INTO vehicles VALUES (1, 'Sample Van 1', 100, 1, 'food', 12.97, 77.59, NULL)")
    conn.commit()
    return conn


def add_donor(conn, id, lon):
    conn.execute("INSERT INTO donors VALUES (?, ?, 12.97, ?)", (id, f"Sample Donor {id}", lon))
    conn.commit()


def add_ngo_with_van(conn, id=2):
    """A second NGO, with a van of its own."""
    conn.execute(
        "INSERT INTO receivers VALUES (?, 'Sample Shelter 2', 'ngo', 12.97, 77.61, 500,"
        " '00:00', '23:59', 'any')", (id,),
    )
    conn.execute(
        "INSERT INTO vehicles VALUES (?, 'Sample Van 2', 100, 1, 'food', 12.97, 77.59, ?)",
        (id, id),
    )
    conn.commit()


def add_match(conn, kg=20, status="accepted", minutes=120, donor=1, receiver=1):
    """A batch of bread for people with one match to a receiver. Returns the match id."""
    batch = conn.execute(
        "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at, storage,"
        " feed_check, deadline) VALUES (?, 'people', 'bread', 'veg', ?, ?, 'room', 0, ?)",
        (donor, kg, NOW.isoformat(), (NOW + timedelta(minutes=minutes)).isoformat()),
    ).lastrowid
    match = conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, offered_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (batch, receiver, kg, status, NOW.isoformat()),
    ).lastrowid
    conn.commit()
    return match


def saved(conn, match_id):
    return dict(conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone())


def planned(conn, match_id):
    row = saved(conn, match_id)
    return datetime.fromisoformat(row["pickup_at"]), datetime.fromisoformat(row["deliver_at"])


# --- the coordinator takes pickups for one vehicle ---


def taken(conn):
    return conn.execute("SELECT count(*) FROM matches WHERE vehicle_id IS NOT NULL").fetchone()[0]


def test_accepting_gives_only_the_ticked_matches_the_vehicle_and_times():
    conn = database()
    ticked, left, offered = add_match(conn), add_match(conn), add_match(conn, status="offered")

    trips = accept_pickups(conn, 1, [ticked], NOW)

    assert [trip.match_id for trip in trips] == [ticked]
    assert planned(conn, ticked) == (NOW, NOW + timedelta(minutes=8))
    assert saved(conn, left)["vehicle_id"] is None
    assert saved(conn, offered)["vehicle_id"] is None


def test_more_pickups_follow_the_planned_ones_and_move_no_time():
    conn = database()
    first = add_match(conn)
    accept_pickups(conn, 1, [first], NOW)
    before = saved(conn, first)
    second = add_match(conn)

    accept_pickups(conn, 1, [second], NOW + timedelta(minutes=1))

    assert saved(conn, first) == before
    back = travel_minutes(12.97, 77.60, 12.97, 77.59)  # receiver to donor
    assert planned(conn, second)[0] >= planned(conn, first)[1] + timedelta(minutes=5 + back)


@pytest.mark.parametrize(
    "ticked, words",
    [
        (lambda conn: [], "tick at least one pickup"),
        (lambda conn: [999], "not every ticked pickup"),
        (lambda conn: [add_match(conn, status="offered")], "not every ticked pickup"),
        (lambda conn: [add_match(conn), add_match(conn, kg=150)], "not every ticked pickup"),
        (lambda conn: [add_match(conn), add_match(conn, minutes=-5)], "not every ticked pickup"),
    ],
)
def test_what_cannot_all_be_taken_is_refused_and_nothing_is_saved(ticked, words):
    conn = database()
    matches = ticked(conn)
    with pytest.raises(ValueError, match=words):
        accept_pickups(conn, 1, matches, NOW)
    assert taken(conn) == 0


def test_a_pickup_taken_once_cannot_be_taken_again():
    conn = database()
    add_ngo_with_van(conn)
    match = add_match(conn, receiver=2)
    accept_pickups(conn, 2, [match], NOW)
    before = saved(conn, match)
    with pytest.raises(ValueError, match="not every ticked pickup"):
        accept_pickups(conn, 2, [match], NOW + timedelta(minutes=1))
    assert saved(conn, match) == before


def test_an_accept_started_while_another_is_saving_cannot_write(tmp_path, monkeypatch):
    first = database(tmp_path / "app.db")
    match = add_match(first)
    second = connect(tmp_path / "app.db")
    second.execute("PRAGMA busy_timeout = 0")  # fail at once instead of waiting
    plan = runs.plan_routes

    def another_accept_starts_now(*args):
        monkeypatch.setattr(runs, "plan_routes", plan)
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            accept_pickups(second, 1, [match], NOW + timedelta(minutes=1))
        return plan(*args)

    monkeypatch.setattr(runs, "plan_routes", another_accept_starts_now)
    accept_pickups(first, 1, [match], NOW)

    assert planned(first, match)[0] == NOW


@pytest.mark.parametrize("status", ["received", "dropped"])
def test_a_stop_that_is_finished_or_dropped_does_not_hold_its_vehicle(status):
    conn = database()
    done = add_match(conn, status=status)
    conn.execute(
        "UPDATE matches SET vehicle_id = 1, pickup_at = ?, deliver_at = ? WHERE id = ?",
        (NOW.isoformat(), (NOW + timedelta(hours=1)).isoformat(), done),
    )
    conn.commit()
    new = add_match(conn)
    accept_pickups(conn, 1, [new], NOW)
    assert planned(conn, new)[0] == NOW


def test_confirming_a_delivery_frees_its_vehicle():
    conn = database()
    first = add_match(conn)
    accept_pickups(conn, 1, [first], NOW)
    actions.confirm_received(conn, first, 20, NOW)
    second = add_match(conn)
    accept_pickups(conn, 1, [second], NOW)
    assert planned(conn, second)[0] == NOW


@pytest.mark.parametrize("seconds_ago, start", [(10, 77.58), (600, 77.59)])
def test_a_vehicle_with_nothing_ahead_starts_at_a_recent_shared_position(seconds_ago, start):
    conn = database()
    actions.save_position(conn, 1, 12.97, 77.58, 10, NOW - timedelta(seconds=seconds_ago))
    vehicle = free_vehicle(conn, 1, NOW)
    assert (vehicle.lon, vehicle.free_at) == (start, NOW)


def test_a_vehicle_with_a_stop_ahead_starts_after_it_wherever_it_is_now():
    conn = database()
    accept_pickups(conn, 1, [add_match(conn)], NOW)
    actions.save_position(conn, 1, 12.97, 77.55, 10, NOW)
    vehicle = free_vehicle(conn, 1, NOW)
    assert (vehicle.lat, vehicle.lon) == (12.97, 77.60)  # the receiver it drops at
    assert vehicle.free_at == NOW + timedelta(minutes=13)


def test_options_hold_only_what_this_vehicle_may_carry_and_deliver_in_time():
    conn = database()
    add_ngo_with_van(conn)
    own, shared = add_match(conn, receiver=2), add_match(conn)
    add_match(conn, minutes=3)  # too late for anyone
    add_match(conn, status="offered")

    assert [option.match_id for option in options(conn, 2, NOW)] == [own]
    assert [option.match_id for option in options(conn, 1, NOW)] == [shared]


def test_options_put_urgent_food_first_and_then_the_nearest_supplier():
    conn = database()
    add_donor(conn, 2, 77.58)
    add_donor(conn, 3, 77.55)  # about 4.3 km west of the van
    near, far = add_match(conn, minutes=300), add_match(conn, donor=2, minutes=300)
    urgent = add_match(conn, donor=3, minutes=40)

    found = options(conn, 1, NOW)

    assert [option.match_id for option in found] == [urgent, near, far]
    assert found[0].reach_minutes == 11 and found[0].spare_minutes < 30
    assert found[0].km == pytest.approx(4.34, abs=0.05)


def test_planning_for_a_vehicle_saves_nothing_and_leaves_out_what_does_not_fit():
    conn = database()
    add_donor(conn, 2, 77.58)
    first = add_match(conn, minutes=10)
    second = add_match(conn, donor=2, minutes=20)  # fits alone, not as well as the first
    assert len(options(conn, 1, NOW)) == 2

    plan = plan_for(conn, 1, [first, second], NOW)

    assert [trip.match_id for trip in plan.trips] == [first]
    assert plan.waiting + plan.impossible == [second]
    assert taken(conn) == 0


def test_only_a_pickup_no_vehicle_can_deliver_is_listed_and_can_be_dropped():
    conn = database()
    heavy, fine = add_match(conn, kg=150), add_match(conn)
    assert undeliverable(conn, NOW) == [heavy]
    with pytest.raises(ValueError, match="can still be delivered"):
        drop_undeliverable(conn, fine, NOW)

    drop_undeliverable(conn, heavy, NOW)

    assert saved(conn, heavy)["status"] == "dropped"
    assert saved(conn, fine)["status"] == "accepted"
    assert 150 in [batch.kg for batch in open_batches(conn)]  # back to be matched again


def test_the_sample_data_is_taken_within_every_rule_in_under_ten_seconds():
    conn = connect(":memory:")
    seed(conn, DATA_DIR, NOW)
    offers = run_matching(conn, NOW)
    conn.execute("UPDATE matches SET status = 'accepted'")
    conn.commit()
    owners = {
        row[0] for row in conn.execute(
            "SELECT receiver_id FROM vehicles WHERE receiver_id IS NOT NULL"
        )
    }

    started = perf_counter()
    accepted = 0
    for vehicle in queries.vehicles(conn):
        ids = [option.match_id for option in options(conn, vehicle["id"], NOW)]
        best = [trip.match_id for trip in plan_for(conn, vehicle["id"], ids, NOW).trips]
        if best:
            accepted += len(accept_pickups(conn, vehicle["id"], best, NOW))

    assert perf_counter() - started < 10
    assert accepted > len(offers) / 2
    rows = conn.execute(
        "SELECT m.vehicle_id, m.receiver_id, m.quantity_kg, m.pickup_at, m.deliver_at, b.tier,"
        " b.category, b.deadline, d.lat AS from_lat, d.lon AS from_lon, r.lat, r.lon,"
        " r.opens, r.closes, v.capacity_kg, v.use, v.insulated, v.start_lat, v.start_lon,"
        " v.receiver_id AS owner FROM matches m JOIN batches b ON b.id = m.batch_id"
        " JOIN donors d ON d.id = b.donor_id JOIN receivers r ON r.id = m.receiver_id"
        " JOIN vehicles v ON v.id = m.vehicle_id"
    ).fetchall()
    assert len(rows) == accepted
    stops, vehicles = defaultdict(list), {}
    for row in rows:
        pickup = datetime.fromisoformat(row["pickup_at"])
        deliver = datetime.fromisoformat(row["deliver_at"])
        vehicle = SimpleNamespace(use=row["use"], insulated=row["insulated"])
        assert suits(vehicle, vehicle_need(row["tier"], row["category"]))
        assert row["owner"] == (row["receiver_id"] if row["receiver_id"] in owners else None)
        assert NOW <= pickup < deliver <= datetime.fromisoformat(row["deadline"])
        assert row["opens"] <= f"{deliver:%H:%M}" <= row["closes"]
        vehicles[row["vehicle_id"]] = row
        stops[row["vehicle_id"]] += [
            (pickup, row["quantity_kg"], (row["from_lat"], row["from_lon"])),
            (deliver, -row["quantity_kg"], (row["lat"], row["lon"])),
        ]
    for vehicle_id, visits in stops.items():
        place = vehicles[vehicle_id]["start_lat"], vehicles[vehicle_id]["start_lon"]
        ready, load = NOW, 0
        for when, kg, there in sorted(visits):
            assert when >= ready + timedelta(minutes=travel_minutes(*place, *there))
            load += kg
            assert load <= vehicles[vehicle_id]["capacity_kg"] + 1e-6
            place, ready = there, when + timedelta(minutes=5)


@pytest.mark.parametrize("change", ["status = 'received'", "vehicle_id = 1"])
def test_a_pickup_changed_while_it_is_being_accepted_is_not_overwritten(change, monkeypatch):
    # Postgres lets other writes run beside the lock, so the save checks each row again.
    conn = database()
    match = add_match(conn)
    plan = runs.plan_routes

    def change_first(*args):
        conn.execute(f"UPDATE matches SET {change} WHERE id = ?", (match,))
        return plan(*args)

    monkeypatch.setattr(runs, "plan_routes", change_first)
    with pytest.raises(ValueError, match="not every ticked pickup"):
        accept_pickups(conn, 1, [match], NOW)
    assert saved(conn, match)["pickup_at"] is None


def test_a_rough_position_is_not_where_a_vehicle_starts():
    conn = database()
    actions.save_position(conn, 1, 13.2, 77.1, 96_000, NOW)
    vehicle = free_vehicle(conn, 1, NOW)
    assert (vehicle.lat, vehicle.lon) == (12.97, 77.59)  # its base
