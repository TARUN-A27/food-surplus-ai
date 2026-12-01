"""Match runs on the store: lapse old offers, expire batches, offer free food, move down."""

import sqlite3
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime, timedelta

from intake import shelf_life
from intake.feed_check import missing_ticks
from intake.units import IST
from match.assignment import (
    SMALLEST_KG,
    Batch,
    Offer,
    Receiver,
    Vehicle,
    plan_offers,
    pool,
    vehicle_need,
)

ANSWER_MINUTES = 15  # proposed (plan.md, open questions)


def _lapse_old_offers(conn, now):
    cutoff = now - timedelta(minutes=ANSWER_MINUTES)
    offered = conn.execute("SELECT id, offered_at FROM matches WHERE status = 'offered'")
    old = [(row["id"],) for row in offered if datetime.fromisoformat(row["offered_at"]) <= cutoff]
    conn.executemany("UPDATE matches SET status = 'lapsed' WHERE id = ?", old)


def _expire_batches(conn, now):
    """Open batches past their deadline expire, unless all of their food was received."""
    batches = conn.execute(
        "SELECT id, deadline, quantity_kg FROM batches WHERE status = 'open'"
    ).fetchall()
    for batch in batches:
        if datetime.fromisoformat(batch["deadline"]) > now:
            continue
        conn.execute(
            "UPDATE matches SET status = 'lapsed' WHERE batch_id = ? AND status = 'offered'",
            (batch["id"],),
        )
        # Accepted matches stay: the receiver may still confirm a delivery late.
        [delivered] = conn.execute(
            "SELECT COALESCE(SUM(quantity_kg), 0) FROM matches"
            " WHERE batch_id = ? AND status = 'received'",
            (batch["id"],),
        ).fetchone()
        if batch["quantity_kg"] - delivered >= SMALLEST_KG:
            conn.execute("UPDATE batches SET status = 'expired' WHERE id = ?", (batch["id"],))


def open_batches(conn: sqlite3.Connection) -> list[Batch]:
    """Open batches with the food still free to offer."""
    refused = defaultdict(set)
    for row in conn.execute(
        "SELECT batch_id, receiver_id FROM matches"
        " WHERE status IN ('rejected', 'lapsed', 'dropped')"
    ):
        refused[row["batch_id"]].add(row["receiver_id"])
    rows = conn.execute(
        "SELECT b.id, b.tier, b.category, b.diet, b.deadline, d.lat, d.lon,"
        " b.quantity_kg - COALESCE((SELECT SUM(quantity_kg) FROM matches m"
        "   WHERE m.batch_id = b.id AND m.status IN ('offered', 'accepted', 'received')), 0)"
        "   AS free_kg"
        " FROM batches b JOIN donors d ON d.id = b.donor_id WHERE b.status = 'open'"
    )
    return [
        Batch(
            row["id"], row["tier"], row["category"], row["diet"], row["free_kg"],
            datetime.fromisoformat(row["deadline"]), row["lat"], row["lon"],
            frozenset(refused[row["id"]]),
        )
        for row in rows
    ]


def _receivers(conn, now):
    """Capacity is per day: pending matches of open batches count, and today's received food.

    Matches of expired batches can no longer arrive, so they take up no room.
    """
    rows = conn.execute(
        "SELECT r.*, r.capacity_kg - COALESCE((SELECT SUM("
        "   CASE WHEN m.status = 'received' THEN COALESCE(m.received_kg, m.quantity_kg)"
        "   ELSE m.quantity_kg END)"
        " FROM matches m JOIN batches b ON b.id = m.batch_id WHERE m.receiver_id = r.id AND ("
        "   (m.status IN ('offered', 'accepted') AND b.status = 'open')"
        "   OR (m.status = 'received' AND substr(m.offered_at, 1, 10) = ?))), 0) AS room_kg"
        " FROM receivers r",
        (now.date().isoformat(),),
    )
    return [
        Receiver(
            row["id"], row["type"], row["room_kg"], row["opens"], row["closes"],
            row["accepts_diet"], row["lat"], row["lon"],
        )
        for row in rows
    ]


def _vehicles(conn):
    return [
        Vehicle(
            row["use"], bool(row["insulated"]), row["capacity_kg"],
            row["start_lat"], row["start_lon"], row["receiver_id"],
        )
        for row in conn.execute("SELECT * FROM vehicles")
    ]


def _pending_loads(conn, owners):
    """kg offered or accepted, for each (vehicle owner, vehicle need)."""
    loads = defaultdict(float)
    for row in conn.execute(
        "SELECT m.receiver_id, b.tier, b.category, m.quantity_kg FROM matches m"
        " JOIN batches b ON b.id = m.batch_id"
        " WHERE m.status IN ('offered', 'accepted') AND b.status = 'open'"
    ):
        need = vehicle_need(row["tier"], row["category"])
        loads[pool(row["receiver_id"], owners), need] += row["quantity_kg"]
    return loads


def refresh(conn: sqlite3.Connection, now: datetime) -> None:
    """Lapse unanswered offers and expire batches, without offering anything."""
    now = now.astimezone(IST)
    with conn:
        _lapse_old_offers(conn, now)
        _expire_batches(conn, now)


def run_matching(conn: sqlite3.Connection, now: datetime) -> list[Offer]:
    """Lapse unanswered offers, expire old batches, then offer the free food."""
    now = now.astimezone(IST)
    with conn:
        _lapse_old_offers(conn, now)
        _expire_batches(conn, now)
        vehicles = _vehicles(conn)
        owners = {vehicle.owner for vehicle in vehicles} - {None}
        offers = plan_offers(
            open_batches(conn), _receivers(conn, now), vehicles, now,
            _pending_loads(conn, owners),
        )
        conn.executemany(
            "INSERT INTO matches (batch_id, receiver_id, quantity_kg, offered_at)"
            " VALUES (?, ?, ?, ?)",
            [(o.batch_id, o.receiver_id, o.kg, now.isoformat()) for o in offers],
        )
    return offers


def move_down(
    conn: sqlite3.Connection, batch_id: int, tier: str, ticked: Iterable[str], now: datetime
) -> None:
    """Move an expired batch to a lower tier, once a person has confirmed it.

    `ticked` holds what the donor confirmed (see intake.feed_check.required_ticks).
    """
    now = now.astimezone(IST)
    with conn:
        _expire_batches(conn, now)
        batch = conn.execute("SELECT * FROM batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise ValueError(f"no batch {batch_id}")
        if batch["status"] != "expired":
            raise ValueError("only an expired batch can move down a tier")
        order = shelf_life.TIERS
        if tier not in order or order.index(tier) <= order.index(batch["tier"]):
            raise ValueError(f"cannot move {batch['tier']} to {tier}")
        if missing := missing_ticks(tier, ticked):
            raise ValueError("tick first: " + ", ".join(missing))
        new_deadline = shelf_life.deadline(
            tier, batch["category"], batch["storage"],
            datetime.fromisoformat(batch["cooked_at"]),
        )
        if new_deadline <= now:
            raise ValueError(f"too old for {tier}")
        conn.execute(
            "UPDATE matches SET status = 'dropped'"
            " WHERE batch_id = ? AND status IN ('offered', 'accepted')",
            (batch_id,),
        )
        conn.execute(
            "UPDATE batches SET tier = ?, feed_check = ?, deadline = ?, status = 'open'"
            " WHERE id = ?",
            (tier, int(tier == "animals"), new_deadline.isoformat(), batch_id),
        )
