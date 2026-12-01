from collections import Counter
from datetime import datetime, time, timedelta
from math import cos, hypot, radians
from pathlib import Path

import pytest

from intake.feed_check import FEED_CHECK_ITEMS, PACKAGING_ITEM
from intake.shelf_life import deadline
from intake.units import IST
from match.runs import move_down, run_matching
from store.db import connect, create_schema, seed

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=IST)
DATA = Path(__file__).resolve().parent.parent / "data"
ANIMAL_TICKS = (*FEED_CHECK_ITEMS, PACKAGING_ITEM)


def database():
    conn = connect(":memory:")
    create_schema(conn)
    conn.execute("INSERT INTO donors VALUES (1, 'Sample Donor 1', 12.97, 77.59)")
    return conn


def add_receiver(conn, id, type="ngo", kg=100, lon=77.60):
    conn.execute(
        "INSERT INTO receivers VALUES (?, ?, ?, 12.97, ?, ?, '00:00', '23:59', 'any')",
        (id, f"Sample Receiver {id}", type, lon, kg),
    )


def add_van(conn):
    conn.execute("INSERT INTO vehicles VALUES (1, 'Sample Van 1', 500, 1, 'food', 12.97, 77.59, NULL)")


def add_batch(conn, id=1, tier="people", category="cooked_meal", kg=20,
              cooked=NOW - timedelta(minutes=10)):
    conn.execute(
        "INSERT INTO batches (id, donor_id, tier, category, diet, quantity_kg, cooked_at,"
        " storage, feed_check, deadline) VALUES (?, 1, ?, ?, 'veg', ?, ?, 'room', ?, ?)",
        (id, tier, category, kg, cooked.isoformat(), int(tier == "animals"),
         deadline(tier, category, "room", cooked).isoformat()),
    )


def matches(conn):
    rows = conn.execute("SELECT batch_id, receiver_id, quantity_kg, status FROM matches ORDER BY id")
    return [tuple(row) for row in rows]


def one_batch_two_receivers():
    conn = database()
    add_van(conn)
    add_receiver(conn, 1, lon=77.60)
    add_receiver(conn, 2, lon=77.70)
    add_batch(conn)
    return conn


def test_offers_are_saved_and_not_made_twice():
    conn = one_batch_two_receivers()
    assert len(run_matching(conn, NOW)) == 1
    assert run_matching(conn, NOW) == []
    assert matches(conn) == [(1, 1, 20, "offered")]


def test_a_rejected_batch_goes_to_another_receiver():
    conn = one_batch_two_receivers()
    run_matching(conn, NOW)
    conn.execute("UPDATE matches SET status = 'rejected'")
    run_matching(conn, NOW)
    assert matches(conn) == [(1, 1, 20, "rejected"), (1, 2, 20, "offered")]


def test_an_unanswered_offer_lapses_after_15_minutes():
    conn = one_batch_two_receivers()
    run_matching(conn, NOW)
    assert run_matching(conn, NOW + timedelta(minutes=14)) == []
    run_matching(conn, NOW + timedelta(minutes=16))
    assert matches(conn) == [(1, 1, 20, "lapsed"), (1, 2, 20, "offered")]


def test_pending_offers_use_up_a_receivers_room():
    conn = database()
    add_van(conn)
    add_receiver(conn, 1, kg=25)
    add_batch(conn, 1)
    run_matching(conn, NOW)
    add_batch(conn, 2)
    run_matching(conn, NOW)
    assert matches(conn) == [(1, 1, 20, "offered"), (2, 1, 5, "offered")]


def test_food_that_missed_its_deadline_no_longer_takes_up_room():
    conn = database()
    conn.execute("INSERT INTO vehicles VALUES (1, 'Sample Van 1', 20, 1, 'food', 12.97, 77.59, NULL)")
    add_receiver(conn, 1, kg=20)
    add_batch(conn, 1, category="bread", cooked=NOW - timedelta(hours=5))
    conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, offered_at)"
        " VALUES (1, 1, 20, 'accepted', ?)",
        ((NOW - timedelta(hours=3)).isoformat(),),
    )
    add_batch(conn, 2)
    assert [(offer.batch_id, offer.kg) for offer in run_matching(conn, NOW)] == [(2, 20)]


def expired_bread(hours_old=5):
    """Bread for people keeps 4 hours, for animals 18 and for compost 72."""
    conn = database()
    add_van(conn)
    add_receiver(conn, 1, type="animal_shelter")
    add_batch(conn, category="bread", cooked=NOW - timedelta(hours=hours_old))
    conn.commit()  # a refused move rolls back, so the setup must already be saved
    return conn


def test_an_expired_batch_moves_to_animals_after_the_feed_check():
    conn = expired_bread()
    assert run_matching(conn, NOW) == []
    assert conn.execute("SELECT status FROM batches").fetchone()[0] == "expired"

    move_down(conn, 1, "animals", ANIMAL_TICKS, NOW)

    batch = conn.execute("SELECT * FROM batches").fetchone()
    assert (batch["tier"], batch["status"], batch["feed_check"]) == ("animals", "open", 1)
    assert datetime.fromisoformat(batch["deadline"]) == NOW + timedelta(hours=13)
    assert [offer.receiver_id for offer in run_matching(conn, NOW)] == [1]


def test_a_batch_that_expired_since_the_last_run_can_move():
    conn = expired_bread()
    move_down(conn, 1, "compost", [PACKAGING_ITEM], NOW)
    assert conn.execute("SELECT tier, status FROM batches").fetchone()[:] == ("compost", "open")


def test_accepted_matches_are_dropped_when_the_batch_moves():
    conn = expired_bread()
    add_receiver(conn, 2)
    conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, offered_at)"
        " VALUES (1, 2, 20, 'accepted', ?)",
        ((NOW - timedelta(hours=3)).isoformat(),),
    )
    move_down(conn, 1, "animals", ANIMAL_TICKS, NOW)
    assert matches(conn) == [(1, 2, 20, "dropped")]


def test_a_batch_received_in_full_does_not_expire():
    conn = expired_bread()
    add_receiver(conn, 2)
    conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, offered_at)"
        " VALUES (1, 2, 20, 'received', ?)",
        ((NOW - timedelta(hours=3)).isoformat(),),
    )
    run_matching(conn, NOW)
    assert conn.execute("SELECT status FROM batches").fetchone()[0] == "open"


@pytest.mark.parametrize(
    "hours_old, tier, ticked, reason",
    [
        (5, "animals", ANIMAL_TICKS[1:], "No onion or garlic"),
        (5, "people", ANIMAL_TICKS, "cannot move people to people"),
        (1, "animals", ANIMAL_TICKS, "only an expired batch"),
        (20, "animals", ANIMAL_TICKS, "too old for animals"),
    ],
)
def test_a_move_that_breaks_a_rule_is_refused(hours_old, tier, ticked, reason):
    conn = expired_bread(hours_old)
    with pytest.raises(ValueError, match=reason):
        move_down(conn, 1, tier, ticked, NOW)
    assert conn.execute("SELECT tier FROM batches").fetchone()[0] == "people"


def _drive_minutes(lat1, lon1, lat2, lon2):
    """A second, flat-earth estimate, so the test does not reuse the code it checks."""
    north = (lat2 - lat1) * 111.195
    east = (lon2 - lon1) * 111.195 * cos(radians((lat1 + lat2) / 2))
    return hypot(north, east) / 25 * 60


def _open_before(receiver, arrival, limit):
    opening = datetime.combine(arrival.date(), time.fromisoformat(receiver["opens"]), IST)
    if arrival.time() > time.fromisoformat(receiver["closes"]):
        opening += timedelta(days=1)
    return max(arrival, opening) <= limit


def test_every_sample_offer_meets_the_rules():
    conn = connect(":memory:")
    seed(conn, DATA, NOW)
    offers = run_matching(conn, NOW)

    batches = {
        row["id"]: row
        for row in conn.execute(
            "SELECT b.*, d.lat, d.lon FROM batches b JOIN donors d ON d.id = b.donor_id"
        )
    }
    receivers = {row["id"]: row for row in conn.execute("SELECT * FROM receivers")}
    vehicles = conn.execute("SELECT * FROM vehicles").fetchall()
    rows = conn.execute("SELECT * FROM matches").fetchall()
    assert len(rows) == len(offers) > 0
    assert {batches[row["batch_id"]]["tier"] for row in rows} == {"people", "animals", "compost"}

    wanted = {"people": "ngo", "animals": "animal_shelter", "compost": "compost_unit"}
    by_batch, by_receiver, loads = Counter(), Counter(), Counter()
    for row in rows:
        batch, receiver = batches[row["batch_id"]], receivers[row["receiver_id"]]
        assert receiver["type"] == wanted[batch["tier"]]
        assert receiver["accepts_diet"] == "any" or batch["diet"] == "veg"
        insulated = batch["tier"] == "people" and batch["category"] in (
            "cooked_meal", "gravy_dairy", "cut_fruit")
        suitable = [
            v for v in vehicles
            if (v["use"] == "waste") == (batch["tier"] == "compost")
            and (v["insulated"] or not insulated)
        ]
        pickup = min(
            _drive_minutes(v["start_lat"], v["start_lon"], batch["lat"], batch["lon"])
            for v in suitable
        )
        leg = _drive_minutes(batch["lat"], batch["lon"], receiver["lat"], receiver["lon"])
        arrival = NOW + timedelta(minutes=pickup + leg - 1)
        assert _open_before(receiver, arrival, datetime.fromisoformat(batch["deadline"]))
        by_batch[batch["id"]] += row["quantity_kg"]
        by_receiver[receiver["id"]] += row["quantity_kg"]
        kind = "waste" if batch["tier"] == "compost" else "insulated" if insulated else "food"
        loads[kind] += row["quantity_kg"]

    assert all(kg <= batches[i]["quantity_kg"] + 0.01 for i, kg in by_batch.items())
    assert all(kg <= receivers[i]["capacity_kg"] + 0.01 for i, kg in by_receiver.items())
    room = lambda use, only_insulated=False: sum(
        v["capacity_kg"] for v in vehicles
        if v["use"] == use and (v["insulated"] or not only_insulated))
    assert loads["insulated"] <= room("food", only_insulated=True) + 0.01
    assert loads["insulated"] + loads["food"] <= room("food") + 0.01
    assert loads["waste"] <= room("waste") + 0.01


def test_pending_food_of_an_ngo_with_its_own_van_fills_only_that_van():
    conn = database()
    add_van(conn)  # shared, 500 kg
    add_receiver(conn, 1)
    add_receiver(conn, 2, lon=77.70)
    conn.execute(
        "INSERT INTO vehicles VALUES (2, 'Sample Van 2', 25, 1, 'food', 12.97, 77.60, 1)"
    )
    add_batch(conn, 1)
    run_matching(conn, NOW)
    add_batch(conn, 2)
    run_matching(conn, NOW)
    assert matches(conn) == [(1, 1, 20, "offered"), (2, 1, 5, "offered"), (2, 2, 15, "offered")]
