"""Pickup-and-delivery routes for accepted matches. No database here.

Each job is one pickup and one drop-off on the same vehicle. OR-Tools orders them within each
vehicle's capacity, the receivers' hours and the deadlines (routing design, 2026-11-30).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from math import ceil, floor

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from intake.units import IST
from match.assignment import suits, travel_minutes

SERVICE_MINUTES = 5  # loading or unloading at one stop (unverified)
MAX_WAIT_HOURS = 3  # a receiver that opens later than this waits for a later run
SEARCH_SECONDS = 8
# Keeps any amount of driving cheaper than leaving food behind.
# ponytail: the penalties fit 64-bit integers for a few hundred ordinary deliveries a run.
TRAVEL_SCALE = 100_000


@dataclass(frozen=True)
class Job:
    """One accepted match to carry. Places are (lat, lon)."""

    match_id: int
    tier: str
    need: str  # match.assignment.vehicle_need
    kg: float
    deadline: datetime
    pickup: tuple[float, float]
    dropoff: tuple[float, float]
    opens: str
    closes: str
    pool: int | None = None  # whose vehicles may carry it: that NGO's own, or shared (None)


@dataclass(frozen=True)
class FreeVehicle:
    """A vehicle that can start from a place at a time."""

    id: int
    use: str
    insulated: bool
    kg: float
    lat: float
    lon: float
    free_at: datetime
    owner: int | None = None  # the NGO it belongs to


@dataclass(frozen=True)
class Trip:
    match_id: int
    vehicle_id: int
    pickup_at: datetime
    deliver_at: datetime


@dataclass(frozen=True)
class Plan:
    trips: list[Trip]
    waiting: list[int]  # match ids for a later run
    impossible: list[int]  # match ids that no run can serve


def _drive(a, b) -> int:
    return ceil(travel_minutes(*a, *b) - 1e-9)


def _load(kg) -> int:
    """Weight in whole units of 0.1 kg, never rounded down."""
    return ceil(kg * 10 - 1e-9)


def _room(kg) -> int:
    return floor(kg * 10 + 1e-9)


def _openings(job, start):
    """(first, last) minute of each time the receiver is open from `start` to the deadline."""
    deadline = floor((job.deadline - start).total_seconds() / 60)
    day = start.date()
    found = []
    while day <= job.deadline.astimezone(IST).date():
        opens = datetime.combine(day, time.fromisoformat(job.opens), IST)
        closes = datetime.combine(day, time.fromisoformat(job.closes), IST)
        first = max(ceil((opens - start).total_seconds() / 60), 0)
        last = min(floor((closes - start).total_seconds() / 60), deadline)
        if first <= last:
            found.append((first, last))
        day += timedelta(days=1)
    return found


def _can_carry(vehicle, job):
    return (
        vehicle.owner == job.pool
        and suits(vehicle, job.need)
        and _load(job.kg) <= _room(vehicle.kg)
    )


def _can_serve(job, vehicles, free, openings):
    """Could some vehicle, doing only this job, drop it off during one of these openings?"""
    for vehicle, ready in zip(vehicles, free):
        if not _can_carry(vehicle, job):
            continue
        arrives = (
            ready + _drive((vehicle.lat, vehicle.lon), job.pickup)
            + SERVICE_MINUTES + _drive(job.pickup, job.dropoff)
        )
        if any(max(first, arrives) <= last for first, last in openings):
            return True
    return False


def _start(now):
    """The first whole minute from `now`: the planner counts minutes from it."""
    start = now.astimezone(IST).replace(second=0, microsecond=0)
    return start if start >= now else start + timedelta(minutes=1)


def _ready(vehicle, start):
    return max(ceil((vehicle.free_at - start).total_seconds() / 60), 0)


def _soon(openings):
    return [(first, last) for first, last in openings if first <= MAX_WAIT_HOURS * 60]


def alone(job: Job, vehicle: FreeVehicle, now: datetime) -> Trip | None:
    """The times if the vehicle took only this job, or None when it cannot take it now."""
    if not _can_carry(vehicle, job):
        return None
    start = _start(now)
    picked = _ready(vehicle, start) + _drive((vehicle.lat, vehicle.lon), job.pickup)
    arrives = picked + SERVICE_MINUTES + _drive(job.pickup, job.dropoff)
    for first, last in _soon(_openings(job, start)):
        if (dropped := max(first, arrives)) <= last:
            return Trip(
                job.match_id, vehicle.id,
                start + timedelta(minutes=picked), start + timedelta(minutes=dropped),
            )
    return None


def servable(job: Job, vehicles: Iterable[FreeVehicle], now: datetime) -> bool:
    """Whether one of these vehicles could still do it, now or at a later opening."""
    vehicles, start = list(vehicles), _start(now)
    ready = [_ready(vehicle, start) for vehicle in vehicles]
    return _can_serve(job, vehicles, ready, _openings(job, start))


def plan_routes(jobs: Iterable[Job], vehicles: Iterable[FreeVehicle], now: datetime) -> Plan:
    """Give as many jobs as possible a vehicle and times: people first, then more food."""
    jobs, vehicles = list(jobs), list(vehicles)
    start = _start(now)
    free = [_ready(vehicle, start) for vehicle in vehicles]

    ready, waiting, impossible = [], [], []
    for job in jobs:
        openings = _openings(job, start)
        soon = _soon(openings)
        if not _can_serve(job, vehicles, free, openings):
            impossible.append(job.match_id)
        elif not _can_serve(job, vehicles, free, soon):
            waiting.append(job.match_id)
        else:
            ready.append((job, soon, openings[len(soon):]))

    trips = []
    if ready:
        for (job, _, later), found in zip(ready, _solve(ready, vehicles, free)):
            if found:
                vehicle, picked, dropped = found
                trips.append(Trip(
                    job.match_id, vehicles[vehicle].id,
                    start + timedelta(minutes=picked), start + timedelta(minutes=dropped),
                ))
            elif _can_serve(job, vehicles, free, later):
                waiting.append(job.match_id)
            else:
                impossible.append(job.match_id)
    return Plan(trips, sorted(waiting), sorted(impossible))


def _solve(ready, vehicles, free):
    """For each (job, openings, _): (vehicle index, pickup minute, drop-off minute) or None."""
    # Nodes: 0 is a free end for every route, then the vehicle starts, then job pairs.
    places = [None] + [(vehicle.lat, vehicle.lon) for vehicle in vehicles]
    demand = [0] * len(places)
    for job, _, _ in ready:
        places += [job.pickup, job.dropoff]
        demand += [_load(job.kg), -_load(job.kg)]
    first_job = 1 + len(vehicles)
    manager = pywrapcp.RoutingIndexManager(
        len(places), len(vehicles), list(range(1, first_job)), [0] * len(vehicles)
    )
    routing = pywrapcp.RoutingModel(manager)

    # Plain tables, not Python callbacks: OR-Tools turns an error inside a callback into zeros.
    drive = [
        [_drive(a, b) if a and b else 0 for b in places]  # the free end (None) costs nothing
        for a in places
    ]
    drive_and_serve = [
        [minutes + (SERVICE_MINUTES if node >= first_job else 0) for minutes in row]
        for node, row in enumerate(drive)
    ]
    routing.SetArcCostEvaluatorOfAllVehicles(routing.RegisterTransitMatrix(drive))
    horizon = max(free + [openings[-1][1] for _, openings, _ in ready]) + 24 * 60
    routing.AddDimension(
        routing.RegisterTransitMatrix(drive_and_serve), horizon, horizon, False, "time"
    )
    clock = routing.GetDimensionOrDie("time")
    routing.AddDimensionWithVehicleCapacity(
        routing.RegisterUnaryTransitVector(demand), 0,
        [_room(vehicle.kg) for vehicle in vehicles], True, "load",
    )
    for number, ready_at in enumerate(free):
        clock.CumulVar(routing.Start(number)).SetMin(ready_at)
        routing.AddVariableMinimizedByFinalizer(clock.CumulVar(routing.Start(number)))

    # One kg of food for people outweighs all the other food together.
    other = 1 + sum(_load(job.kg) for job, _, _ in ready if job.tier != "people")
    pairs = []
    for number, (job, openings, _) in enumerate(ready):
        pickup = manager.NodeToIndex(first_job + 2 * number)
        dropoff = manager.NodeToIndex(first_job + 2 * number + 1)
        pairs.append((pickup, dropoff))
        penalty = _load(job.kg) * (other if job.tier == "people" else 1) * TRAVEL_SCALE
        allowed = [i for i, vehicle in enumerate(vehicles) if _can_carry(vehicle, job)]
        routing.AddPickupAndDelivery(pickup, dropoff)
        routing.solver().Add(routing.VehicleVar(pickup) == routing.VehicleVar(dropoff))
        routing.solver().Add(clock.CumulVar(pickup) <= clock.CumulVar(dropoff))
        arrival = clock.CumulVar(dropoff)
        arrival.SetRange(openings[0][0], openings[-1][1])
        for (_, closed), (reopens, _) in zip(openings, openings[1:]):
            arrival.RemoveInterval(closed + 1, reopens - 1)
        for index in (pickup, dropoff):
            routing.VehicleVar(index).SetValues([-1, *allowed])
            routing.AddDisjunction([index], penalty)
            routing.AddVariableMinimizedByFinalizer(clock.CumulVar(index))

    search = pywrapcp.DefaultRoutingSearchParameters()
    search.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
    )
    search.time_limit.seconds = SEARCH_SECONDS
    solution = routing.SolveWithParameters(search)
    if solution is None:
        raise RuntimeError("route planning found no solution")

    results = []
    for pickup, dropoff in pairs:
        vehicle = solution.Value(routing.VehicleVar(pickup))
        results.append(None if vehicle < 0 else (
            vehicle,
            solution.Min(clock.CumulVar(pickup)),
            solution.Min(clock.CumulVar(dropoff)),
        ))
    return results
