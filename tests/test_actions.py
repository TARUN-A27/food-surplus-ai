import sqlite3
from datetime import datetime, timedelta

import pytest

from intake.feed_check import FEED_CHECK_ITEMS, SAFE_ITEM
from intake.units import IST
from match.runs import run_matching
from store import actions
from store.db import connect, create_schema, open_database

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=IST)


def database(capacity=100):
    conn = connect(":memory:")
    create_schema(conn)
    conn.execute("INSERT INTO donors VALUES (1, 'Sample Donor 1', 12.97, 77.59)")
    conn.execute(
        "INSERT INTO receivers VALUES (1, 'Sample Shelter 1', 'ngo', 12.97, 77.60, ?,"
        " '00:00', '23:59', 'any')",
        (capacity,),
    )
    conn.execute("INSERT INTO vehicles VALUES (1, 'Sample Van 1', 500, 1, 'food', 12.97, 77.59, NULL)")
    conn.commit()
    return conn


def post(conn, **changes):
    values = dict(
        donor_id=1, tier="people", category="cooked_meal", diet="veg", quantity_kg=20.0,
        cooked_at=NOW - timedelta(minutes=10), storage="room", ticked=[SAFE_ITEM], now=NOW,
    )
    values.update(changes)
    return actions.post_batch(conn, **values)


def value(conn, sql):
    return conn.execute(sql).fetchone()[0]


def test_a_posted_batch_is_open_with_its_deadline():
    conn = database()
    batch_id = post(conn)
    row = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
    assert row["status"] == "open"
    assert datetime.fromisoformat(row["deadline"]) == NOW + timedelta(minutes=110)


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"ticked": []}, "untouched and safe"),
        ({"tier": "animals", "ticked": FEED_CHECK_ITEMS}, "Packaging"),
        ({"quantity_kg": 0}, "more than zero"),
        ({"quantity_kg": 10001}, "10,000 kg"),
        ({"category": None}, "choose a category"),
        ({"diet": None}, "choose veg or non-veg"),
        ({"cooked_at": NOW + timedelta(minutes=5)}, "future"),
        ({"cooked_at": NOW - timedelta(hours=3)}, "too old for people"),
    ],
)
def test_a_bad_post_is_refused_and_nothing_is_saved(changes, reason):
    conn = database()
    with pytest.raises(ValueError, match=reason):
        post(conn, **changes)
    assert value(conn, "SELECT COUNT(*) FROM batches") == 0


def offered(conn):
    post(conn)
    run_matching(conn, NOW)
    return value(conn, "SELECT id FROM matches")


@pytest.mark.parametrize("accept, status", [(True, "accepted"), (False, "rejected")])
def test_an_offer_can_be_answered_once(accept, status):
    conn = database()
    match_id = offered(conn)
    actions.answer_offer(conn, match_id, accept, NOW)
    assert value(conn, "SELECT status FROM matches") == status
    with pytest.raises(ValueError, match="no longer waiting"):
        actions.answer_offer(conn, match_id, True, NOW)


def test_a_lapsed_offer_cannot_be_accepted():
    conn = database()
    match_id = offered(conn)
    with pytest.raises(ValueError, match="no longer waiting"):
        actions.answer_offer(conn, match_id, True, NOW + timedelta(minutes=16))
    assert value(conn, "SELECT status FROM matches") == "lapsed"


def accepted(conn):
    match_id = offered(conn)
    actions.answer_offer(conn, match_id, True, NOW)
    return match_id


def test_receiving_everything_finishes_the_batch():
    conn = database()
    actions.confirm_received(conn, accepted(conn), 20, NOW)
    row = conn.execute("SELECT status, received_kg, received_at FROM matches").fetchone()
    assert (row["status"], row["received_kg"]) == ("received", 20)
    assert datetime.fromisoformat(row["received_at"]) == NOW
    assert value(conn, "SELECT status FROM batches") == "done"


def test_a_batch_stays_open_while_food_is_left():
    conn = database(capacity=15)
    actions.confirm_received(conn, accepted(conn), 15, NOW)
    assert value(conn, "SELECT status FROM batches") == "open"


def test_a_leftover_too_small_to_offer_still_finishes_the_batch():
    conn = database(capacity=10)
    post(conn, quantity_kg=10.1)
    run_matching(conn, NOW)
    actions.answer_offer(conn, 1, True, NOW)
    actions.confirm_received(conn, 1, 10, NOW)
    assert value(conn, "SELECT status FROM batches") == "done"


def test_more_than_offered_is_refused_but_meal_rounding_passes():
    conn = database()
    match_id = accepted(conn)
    with pytest.raises(ValueError, match="more than was offered"):
        actions.confirm_received(conn, match_id, 20.5, NOW)
    actions.confirm_received(conn, match_id, 20.2, NOW)
    assert value(conn, "SELECT received_kg FROM matches") == 20


def test_only_an_accepted_delivery_can_be_confirmed():
    conn = database()
    with pytest.raises(ValueError, match="only an accepted"):
        actions.confirm_received(conn, offered(conn), 20, NOW)


def test_needs_are_saved_and_impossible_ones_refused():
    conn = database()
    actions.save_needs(conn, 1, 50, "09:00", "18:00", "veg_only")
    assert value(conn, "SELECT capacity_kg FROM receivers") == 50
    with pytest.raises(ValueError, match="opening time"):
        actions.save_needs(conn, 1, 50, "18:00", "09:00", "any")
    with pytest.raises(ValueError, match="capacity"):
        actions.save_needs(conn, 1, 0, "09:00", "18:00", "any")


def test_a_missing_database_is_created_with_sample_data(tmp_path):
    conn = open_database(tmp_path / "app.db", NOW)
    assert value(conn, "SELECT COUNT(*) FROM donors") == 30


def test_a_database_from_an_older_version_says_how_to_rebuild(tmp_path):
    old = sqlite3.connect(tmp_path / "old.db")
    old.execute("CREATE TABLE donors (id INTEGER)")
    old.close()
    with pytest.raises(ValueError, match="python -m store.db"):
        open_database(tmp_path / "old.db", NOW)
