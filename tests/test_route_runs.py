import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from time import perf_counter
from types import SimpleNamespace

import pytest

from intake.units import IST
from match.assignment import suits, travel_minutes, vehicle_need
from match.runs import run_matching
from route import runs
from route.runs import plan_pickups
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
    conn.execute("INSERT INTO vehicles VALUES (1, 'Sample Van 1', 100, 1, 'food', 12.97, 77.59)")
    conn.commit()
    return conn


def add_match(conn, kg=20, status="accepted", minutes=120):
    """A batch of bread for people with one match to the receiver. Returns the match id."""
    batch = conn.execute(
        "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at, storage,"
        " feed_check, deadline) VALUES (1, 'people', 'bread', 'veg', ?, ?, 'room', 0, ?)",
        (kg, NOW.isoformat(), (NOW + timedelta(minutes=minutes)).isoformat()),
    ).lastrowid
    match = conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, offered_at)"
        " VALUES (?, 1, ?, ?, ?)",
        (batch, kg, status, NOW.isoformat()),
    ).lastrowid
    conn.commit()
    return match


def saved(conn, match_id):
    return dict(conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone())


def planned(conn, match_id):
    row = saved(conn, match_id)
    return datetime.fromisoformat(row["pickup_at"]), datetime.fromisoformat(row["deliver_at"])


def test_accepted_matches_get_a_vehicle_and_times_and_offers_do_not():
    conn = database()
    accepted, offered = add_match(conn), add_match(conn, status="offered")
    plan_pickups(conn, NOW)
    assert saved(conn, accepted)["vehicle_id"] == 1
    assert planned(conn, accepted) == (NOW, NOW + timedelta(minutes=8))
    assert saved(conn, offered)["vehicle_id"] is None
    [row] = [row for row in queries.all_matches(conn) if row["id"] == accepted]
    assert row["vehicle_name"] == "Sample Van 1"


def test_a_later_run_keeps_planned_times_and_follows_them():
    conn = database()
    first = add_match(conn)
    plan_pickups(conn, NOW)
    before = saved(conn, first)

    second = add_match(conn)
    plan_pickups(conn, NOW + timedelta(minutes=1))

    assert saved(conn, first) == before
    back = travel_minutes(12.97, 77.60, 12.97, 77.59)  # receiver to donor
    earliest = planned(conn, first)[1] + timedelta(minutes=5 + back)
    assert planned(conn, second)[0] >= earliest


@pytest.mark.parametrize("changes", [{"minutes": -5}, {"kg": 150}])
def test_a_match_no_vehicle_can_serve_is_dropped(changes):
    conn = database()
    match = add_match(conn, **changes)
    assert plan_pickups(conn, NOW).impossible == [match]
    assert saved(conn, match)["status"] == "dropped"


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
    plan_pickups(conn, NOW)
    assert planned(conn, new)[0] == NOW


def test_confirming_a_delivery_frees_its_vehicle():
    conn = database()
    first = add_match(conn)
    plan_pickups(conn, NOW)
    actions.confirm_received(conn, first, 20, NOW)
    second = add_match(conn)
    plan_pickups(conn, NOW)
    assert planned(conn, second)[0] == NOW


def test_a_run_started_while_another_is_planning_cannot_write(tmp_path, monkeypatch):
    first = database(tmp_path / "app.db")
    match = add_match(first)
    second = connect(tmp_path / "app.db")
    second.execute("PRAGMA busy_timeout = 0")  # fail at once instead of waiting
    plan = runs.plan_routes

    def another_run_starts_now(*args):
        monkeypatch.setattr(runs, "plan_routes", plan)
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            plan_pickups(second, NOW + timedelta(minutes=1))
        return plan(*args)

    monkeypatch.setattr(runs, "plan_routes", another_run_starts_now)
    plan_pickups(first, NOW)

    assert planned(first, match)[0] == NOW


def test_the_sample_data_is_planned_within_every_rule_in_under_ten_seconds():
    conn = connect(":memory:")
    seed(conn, DATA_DIR, NOW)
    offers = run_matching(conn, NOW)
    conn.execute("UPDATE matches SET status = 'accepted'")
    conn.commit()

    started = perf_counter()
    plan = plan_pickups(conn, NOW)

    assert perf_counter() - started < 10
    assert len(plan.trips) + len(plan.waiting) + len(plan.impossible) == len(offers)
    assert len(plan.trips) > len(offers) / 2
    rows = conn.execute(
        "SELECT m.vehicle_id, m.quantity_kg, m.pickup_at, m.deliver_at, b.tier, b.category,"
        " b.deadline, d.lat AS from_lat, d.lon AS from_lon, r.lat, r.lon, r.opens, r.closes,"
        " v.capacity_kg, v.use, v.insulated, v.start_lat, v.start_lon"
        " FROM matches m JOIN batches b ON b.id = m.batch_id"
        " JOIN donors d ON d.id = b.donor_id JOIN receivers r ON r.id = m.receiver_id"
        " JOIN vehicles v ON v.id = m.vehicle_id"
    ).fetchall()
    assert len(rows) == len(plan.trips)
    stops, vehicles = defaultdict(list), {}
    for row in rows:
        pickup = datetime.fromisoformat(row["pickup_at"])
        deliver = datetime.fromisoformat(row["deliver_at"])
        vehicle = SimpleNamespace(use=row["use"], insulated=row["insulated"])
        assert suits(vehicle, vehicle_need(row["tier"], row["category"]))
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
