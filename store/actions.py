"""What people do in the app: post food, answer offers, confirm deliveries, set needs.

Every refusal is a ValueError whose message can be shown on screen.
"""

import sqlite3
from collections.abc import Iterable
from datetime import datetime
from math import isfinite

from intake import shelf_life
from intake.feed_check import missing_ticks
from intake.text_parser import DIETS
from intake.units import IST, MEAL_KG
from match.assignment import MIN_OFFER_KG
from match.runs import refresh

MAX_BATCH_KG = 10_000  # far above any one kitchen; stops typing slips
NEEDS_PROBLEMS = {
    "positive_capacity": "capacity must be more than zero",
    "opens_before_closes": "the opening time must be before the closing time",
    "only_ngos_limit_diet": "only NGOs can limit the diet",
}


_INSERT_BATCH = (
    "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at,"
    " storage, feed_check, deadline) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id"
)


def _batch_row(
    *,
    donor_id: int,
    tier: str,
    category: str,
    diet: str,
    quantity_kg: float,
    cooked_at: datetime,
    storage: str,
    ticked: Iterable[str],
    now: datetime,
) -> tuple:
    """The row for one confirmed batch, or a ValueError saying why it cannot be posted."""
    now = now.astimezone(IST)
    if quantity_kg <= 0:
        raise ValueError("quantity must be more than zero")
    if quantity_kg > MAX_BATCH_KG:
        raise ValueError(f"one batch can hold at most {MAX_BATCH_KG:,} kg")
    if category not in shelf_life.CATEGORIES:
        raise ValueError("choose a category")
    if diet not in DIETS:
        raise ValueError("choose veg or non-veg")
    if cooked_at > now:
        raise ValueError("the cooked time is in the future")
    deadline = shelf_life.deadline(tier, category, storage, cooked_at)
    if missing := missing_ticks(tier, ticked):
        raise ValueError("tick first: " + ", ".join(missing))
    if deadline <= now:
        raise ValueError(f"too old for {tier}")
    return (
        donor_id, tier, category, diet, quantity_kg, cooked_at.isoformat(), storage,
        int(tier == "animals"), deadline.isoformat(),
    )


def post_batch(conn: sqlite3.Connection, **batch) -> int:
    """Save a batch the donor has confirmed, and return its id. Arguments as _batch_row."""
    row = _batch_row(**batch)
    with conn:
        return conn.execute(_INSERT_BATCH, row).fetchone()[0]


def post_batches(conn: sqlite3.Connection, batches: list[dict], now: datetime) -> list[int]:
    """Save several confirmed batches together, or none. Each may carry a "label" that a
    refusal names."""
    rows = []
    for number, batch in enumerate(batches, 1):
        details = {key: value for key, value in batch.items() if key != "label"}
        try:
            rows.append(_batch_row(**details, now=now))
        except ValueError as error:
            raise ValueError(f"{batch.get('label', f'Food {number}')}: {error}") from None
    with conn:
        return [conn.execute(_INSERT_BATCH, row).fetchone()[0] for row in rows]


def answer_offer(conn: sqlite3.Connection, match_id: int, accept: bool, now: datetime) -> None:
    refresh(conn, now)
    with conn:
        changed = conn.execute(
            "UPDATE matches SET status = ? WHERE id = ? AND status = 'offered'",
            ("accepted" if accept else "rejected", match_id),
        ).rowcount
    if not changed:
        raise ValueError("this offer is no longer waiting for an answer")


def confirm_received(
    conn: sqlite3.Connection, match_id: int, received_kg: float, now: datetime
) -> None:
    now = now.astimezone(IST)
    with conn:
        match = conn.execute(
            "SELECT * FROM matches WHERE id = ? AND status = 'accepted'", (match_id,)
        ).fetchone()
        if match is None:
            raise ValueError("only an accepted delivery can be confirmed")
        if received_kg <= 0:
            raise ValueError("the received amount must be more than zero")
        # Meals are rounded on screen, so allow up to half a meal above the offer.
        if received_kg > match["quantity_kg"] + MEAL_KG / 2:
            raise ValueError("that is more than was offered")
        conn.execute(
            "UPDATE matches SET status = 'received', received_kg = ?, received_at = ?"
            " WHERE id = ?",
            (min(received_kg, match["quantity_kg"]), now.isoformat(), match_id),
        )
        [left] = conn.execute(
            "SELECT b.quantity_kg - COALESCE(SUM(m.quantity_kg), 0) FROM batches b"
            " LEFT JOIN matches m ON m.batch_id = b.id AND m.status = 'received'"
            " WHERE b.id = ? GROUP BY b.id",  # Postgres wants the group; SQLite does not mind
            (match["batch_id"],),
        ).fetchone()
        if left < MIN_OFFER_KG:  # what remains will never be offered
            conn.execute("UPDATE batches SET status = 'done' WHERE id = ?", (match["batch_id"],))


POSITION_PROBLEMS = {
    "valid_lat": "latitude must be between -90 and 90",
    "valid_lon": "longitude must be between -180 and 180",
    "valid_accuracy": "accuracy cannot be negative",
    "foreign key": "no such vehicle",  # SQLite says FOREIGN KEY, Postgres foreign key
}


def save_position(
    conn: sqlite3.Connection,
    vehicle_id: int,
    lat: float,
    lon: float,
    accuracy_m: float,
    now: datetime,
) -> None:
    """Keep a vehicle's latest GPS position, replacing the one before it."""
    try:
        lat, lon, accuracy_m = float(lat), float(lon), float(accuracy_m)
    except (TypeError, ValueError):
        raise ValueError("the position must be numbers") from None
    if not all(map(isfinite, (lat, lon, accuracy_m))):
        raise ValueError("the position must be numbers")
    try:
        with conn:
            conn.execute(
                "INSERT INTO vehicle_positions (vehicle_id, lat, lon, accuracy_m, seen_at)"
                " VALUES (?, ?, ?, ?, ?) ON CONFLICT (vehicle_id) DO UPDATE SET"
                " lat = excluded.lat, lon = excluded.lon, accuracy_m = excluded.accuracy_m,"
                " seen_at = excluded.seen_at",
                (vehicle_id, lat, lon, accuracy_m, now.astimezone(IST).isoformat()),
            )
    except sqlite3.IntegrityError as error:
        reason = next(
            (text for rule, text in POSITION_PROBLEMS.items() if rule in str(error).lower()), str(error)
        )
        raise ValueError(reason) from None


def clear_position(conn: sqlite3.Connection, vehicle_id: int) -> None:
    """Forget a vehicle's position: its driver stopped sharing."""
    with conn:
        conn.execute("DELETE FROM vehicle_positions WHERE vehicle_id = ?", (vehicle_id,))


def confirm_pickup(conn: sqlite3.Connection, match_id: int, now: datetime) -> None:
    """The driver has the food: only a planned, accepted match, and only once."""
    with conn:
        changed = conn.execute(
            "UPDATE matches SET picked_up_at = ? WHERE id = ? AND status = 'accepted'"
            " AND vehicle_id IS NOT NULL AND picked_up_at IS NULL",
            (now.astimezone(IST).isoformat(), match_id),
        ).rowcount
    if not changed:
        raise ValueError("this pickup cannot be confirmed")


def save_needs(
    conn: sqlite3.Connection,
    receiver_id: int,
    capacity_kg: float,
    opens: str,
    closes: str,
    accepts_diet: str,
) -> None:
    try:
        with conn:
            conn.execute(
                "UPDATE receivers SET capacity_kg = ?, opens = ?, closes = ?, accepts_diet = ?"
                " WHERE id = ?",
                (capacity_kg, opens, closes, accepts_diet, receiver_id),
            )
    except sqlite3.IntegrityError as error:
        reason = next(
            (text for rule, text in NEEDS_PROBLEMS.items() if rule in str(error).lower()), str(error)
        )
        raise ValueError(reason) from None
