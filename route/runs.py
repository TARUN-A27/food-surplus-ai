"""Route runs on the store: plan accepted matches, save their times, drop what cannot go."""

import sqlite3
from datetime import datetime, timedelta

from intake.units import IST
from match.assignment import vehicle_need
from match.runs import refresh
from route.routing import SERVICE_MINUTES, FreeVehicle, Job, Plan, plan_routes


def _unplanned_jobs(conn):
    rows = conn.execute(
        "SELECT m.id, m.quantity_kg, b.tier, b.category, b.deadline,"
        " d.lat AS from_lat, d.lon AS from_lon, r.lat, r.lon, r.opens, r.closes"
        " FROM matches m JOIN batches b ON b.id = m.batch_id"
        " JOIN donors d ON d.id = b.donor_id JOIN receivers r ON r.id = m.receiver_id"
        " WHERE m.status = 'accepted' AND m.vehicle_id IS NULL ORDER BY m.id"
    )
    return [
        Job(
            row["id"], row["tier"], vehicle_need(row["tier"], row["category"]),
            row["quantity_kg"], datetime.fromisoformat(row["deadline"]),
            (row["from_lat"], row["from_lon"]), (row["lat"], row["lon"]),
            row["opens"], row["closes"],
        )
        for row in rows
    ]


def _free_vehicles(conn, now):
    """A vehicle with a stop still ahead starts after its last one; any other from its base."""
    busy = {}  # vehicle id -> (free from, lat, lon)
    for row in conn.execute(
        "SELECT m.vehicle_id, m.deliver_at, r.lat, r.lon FROM matches m"
        " JOIN receivers r ON r.id = m.receiver_id"
        " WHERE m.status = 'accepted' AND m.vehicle_id IS NOT NULL"
    ):
        free_at = datetime.fromisoformat(row["deliver_at"]) + timedelta(minutes=SERVICE_MINUTES)
        if free_at > busy.get(row["vehicle_id"], (now,))[0]:
            busy[row["vehicle_id"]] = (free_at, row["lat"], row["lon"])
    vehicles = []
    for row in conn.execute("SELECT * FROM vehicles ORDER BY id"):
        base = (now, row["start_lat"], row["start_lon"])
        free_at, lat, lon = busy.get(row["id"], base)
        vehicles.append(FreeVehicle(
            row["id"], row["use"], bool(row["insulated"]), row["capacity_kg"], lat, lon, free_at
        ))
    return vehicles


def plan_pickups(conn: sqlite3.Connection, now: datetime) -> Plan:
    """Give accepted matches a vehicle and times, and drop those no vehicle can serve.

    Matches that already have a vehicle keep their times.
    """
    now = now.astimezone(IST)
    refresh(conn, now)
    with conn:
        # Lock before reading: a second run must not plan the same matches meanwhile.
        conn.execute("BEGIN IMMEDIATE")
        plan = plan_routes(_unplanned_jobs(conn), _free_vehicles(conn, now), now)
        conn.executemany(
            "UPDATE matches SET vehicle_id = ?, pickup_at = ?, deliver_at = ? WHERE id = ?",
            [
                (t.vehicle_id, t.pickup_at.isoformat(), t.deliver_at.isoformat(), t.match_id)
                for t in plan.trips
            ],
        )
        conn.executemany(
            "UPDATE matches SET status = 'dropped' WHERE id = ?",
            [(match_id,) for match_id in plan.impossible],
        )
    return plan
