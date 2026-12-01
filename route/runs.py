"""Route runs on the store: what each vehicle could take, and taking it."""

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil, floor

from intake.units import IST
from match.assignment import SPEED_KMH, pool, travel_minutes, vehicle_need
from match.runs import refresh
from route.routing import (
    SERVICE_MINUTES,
    FreeVehicle,
    Job,
    Plan,
    Trip,
    alone,
    plan_routes,
    servable,
)
from route.tracking import usable

URGENT_MINUTES = 30  # with less than this to spare, a pickup is listed first
WAITING = "status = 'accepted' AND vehicle_id IS NULL"  # accepted, and nobody collecting it


@dataclass(frozen=True)
class Option:
    """A waiting pickup a vehicle could take now, timed as if it took nothing else."""

    match_id: int
    trip: Trip
    reach_minutes: int  # from now until the vehicle is at the supplier
    km: float  # a straight line from where the vehicle starts to the supplier
    spare_minutes: int  # between that delivery and the deadline


def _unplanned_jobs(conn):
    owners = {
        row[0] for row in conn.execute(
            "SELECT DISTINCT receiver_id FROM vehicles WHERE receiver_id IS NOT NULL"
        )
    }
    rows = conn.execute(
        "SELECT m.id, m.receiver_id, m.quantity_kg, b.tier, b.category, b.deadline,"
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
            row["opens"], row["closes"], pool(row["receiver_id"], owners),
        )
        for row in rows
    ]


def _free_vehicles(conn, now):
    """Each vehicle by id. One with a stop still ahead starts after its last one; any other
    where its driver last shared a recent, accurate position, else at its base."""
    busy = {}  # vehicle id -> (free from, lat, lon)
    for row in conn.execute(
        "SELECT m.vehicle_id, m.deliver_at, r.lat, r.lon FROM matches m"
        " JOIN receivers r ON r.id = m.receiver_id"
        " WHERE m.status = 'accepted' AND m.vehicle_id IS NOT NULL"
    ):
        free_at = datetime.fromisoformat(row["deliver_at"]) + timedelta(minutes=SERVICE_MINUTES)
        if free_at > busy.get(row["vehicle_id"], (now,))[0]:
            busy[row["vehicle_id"]] = (free_at, row["lat"], row["lon"])
    positions = {
        row["vehicle_id"]: row for row in conn.execute("SELECT * FROM vehicle_positions")
    }
    vehicles = {}
    for row in conn.execute("SELECT * FROM vehicles ORDER BY id"):
        position = positions.get(row["id"])
        place = (
            (position["lat"], position["lon"]) if usable(position, now)
            else (row["start_lat"], row["start_lon"])
        )
        free_at, lat, lon = busy.get(row["id"], (now, *place))
        vehicles[row["id"]] = FreeVehicle(
            row["id"], row["use"], bool(row["insulated"]), row["capacity_kg"], lat, lon,
            free_at, row["receiver_id"],
        )
    return vehicles


def free_vehicle(conn: sqlite3.Connection, vehicle_id: int, now: datetime) -> FreeVehicle:
    """Where and when this vehicle can start on new work."""
    found = _free_vehicles(conn, now.astimezone(IST)).get(vehicle_id)
    if found is None:
        raise ValueError("no such vehicle")
    return found


def _ranked(jobs, vehicle, now):
    """Urgent pickups first, then the soonest reached."""
    found = []
    for job in jobs:
        if trip := alone(job, vehicle, now):
            km = travel_minutes(vehicle.lat, vehicle.lon, *job.pickup) * SPEED_KMH / 60
            found.append(Option(
                job.match_id, trip,
                max(ceil((trip.pickup_at - now).total_seconds() / 60), 0), km,
                floor((job.deadline - trip.deliver_at).total_seconds() / 60),
            ))
    return sorted(
        found,
        key=lambda option: (
            option.spare_minutes >= URGENT_MINUTES, option.trip.pickup_at,
            option.spare_minutes, option.match_id,
        ),
    )


def options_by_vehicle(conn: sqlite3.Connection, now: datetime) -> dict[int, list[Option]]:
    """The waiting pickups each vehicle could take now, best first."""
    now = now.astimezone(IST)
    jobs = _unplanned_jobs(conn)
    return {
        vehicle_id: _ranked(jobs, vehicle, now)
        for vehicle_id, vehicle in _free_vehicles(conn, now).items()
    }


def options(conn: sqlite3.Connection, vehicle_id: int, now: datetime) -> list[Option]:
    now = now.astimezone(IST)
    return _ranked(_unplanned_jobs(conn), free_vehicle(conn, vehicle_id, now), now)


def plan_for(
    conn: sqlite3.Connection, vehicle_id: int, match_ids: Iterable[int], now: datetime
) -> Plan:
    """What the vehicle can do with these pickups, planned together. Saves nothing.

    Its trips are in the order driven; a pickup no longer waiting counts as impossible.
    """
    now = now.astimezone(IST)
    wanted = set(match_ids)
    vehicle = free_vehicle(conn, vehicle_id, now)
    jobs = [job for job in _unplanned_jobs(conn) if job.match_id in wanted]
    plan = plan_routes(jobs, [vehicle], now)
    gone = wanted - {job.match_id for job in jobs}
    return Plan(
        sorted(plan.trips, key=lambda trip: (trip.pickup_at, trip.deliver_at)),
        plan.waiting, sorted([*plan.impossible, *gone]),
    )


def accept_pickups(
    conn: sqlite3.Connection, vehicle_id: int, match_ids: Iterable[int], now: datetime
) -> list[Trip]:
    """Give the vehicle these pickups, all of them or none, and return their times."""
    now = now.astimezone(IST)
    wanted = set(match_ids)
    if not wanted:
        raise ValueError("tick at least one pickup")
    refresh(conn, now)
    with conn:
        # Lock before reading: nobody else may take the same pickups meanwhile.
        conn.execute("BEGIN IMMEDIATE")
        trips = plan_for(conn, vehicle_id, wanted, now).trips
        saved = sum(
            conn.execute(
                "UPDATE matches SET vehicle_id = ?, pickup_at = ?, deliver_at = ?"
                f" WHERE id = ? AND {WAITING}",
                (t.vehicle_id, t.pickup_at.isoformat(), t.deliver_at.isoformat(), t.match_id),
            ).rowcount
            for t in trips
        )
        if saved != len(wanted):  # leaving the block undoes what was saved
            raise ValueError("not every ticked pickup can still be taken. Check the list again")
    return trips


def undeliverable(conn: sqlite3.Connection, now: datetime) -> list[int]:
    """Accepted pickups that no vehicle allowed to carry them could still deliver."""
    now = now.astimezone(IST)
    vehicles = list(_free_vehicles(conn, now).values())
    return [job.match_id for job in _unplanned_jobs(conn) if not servable(job, vehicles, now)]


def drop_undeliverable(conn: sqlite3.Connection, match_id: int, now: datetime) -> None:
    """Give up a pickup nobody can deliver, so its food is matched again."""
    now = now.astimezone(IST)
    refresh(conn, now)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if match_id not in undeliverable(conn, now):
            raise ValueError("this pickup can still be delivered")
        conn.execute(
            f"UPDATE matches SET status = 'dropped' WHERE id = ? AND {WAITING}", (match_id,)
        )
