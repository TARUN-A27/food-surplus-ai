"""Posting a spoken list all or nothing, and the voice log."""

import json
from datetime import datetime, timedelta

import pytest

from intake.feed_check import required_ticks
from intake.units import IST
from store import voice_log
from store.actions import post_batches
from store.db import connect, create_schema

NOW = datetime(2026, 11, 30, 14, 0, tzinfo=IST)


@pytest.fixture
def conn(tmp_path):
    conn = connect(tmp_path / "app.db")
    create_schema(conn)
    conn.execute("INSERT INTO donors VALUES (1, 'Sample Donor 1', 12.97, 77.59)")
    conn.commit()
    yield conn
    conn.close()


def batch(label, hours_ago=0.5, **changes):
    return {
        "label": label, "donor_id": 1, "tier": "people", "category": "cooked_meal",
        "diet": "veg", "quantity_kg": 12.0, "cooked_at": NOW - timedelta(hours=hours_ago),
        "storage": "room", "ticked": required_ticks("people"), **changes,
    }


def count(conn):
    return conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0]


def test_a_list_is_posted_together(conn):
    posted = post_batches(conn, [batch("Food 1"), batch("Food 3", quantity_kg=3.2)], NOW)

    assert len(posted) == 2 and count(conn) == 2


def test_one_refused_food_posts_nothing_and_is_named(conn):
    with pytest.raises(ValueError, match="Food 2: too old for people"):
        post_batches(conn, [batch("Food 1"), batch("Food 2", hours_ago=5)], NOW)

    assert count(conn) == 0


def test_the_log_keeps_one_line_for_each_record_in_any_language(tmp_path):
    path = tmp_path / "voice_log.jsonl"

    voice_log.write(path, {"heard": "முப்பது பிளேட்", "at": NOW})
    voice_log.write(path, {"posted": [1, 2]})

    first, second = path.read_text(encoding="utf-8").splitlines()
    assert json.loads(first)["heard"] == "முப்பது பிளேட்"
    assert "முப்பது" in first  # readable as written, not escaped
    assert json.loads(second)["posted"] == [1, 2]
