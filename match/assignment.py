"""Which open food should go where. No database here.

An offer is possible when the receiver fits the tier and diet, and a suitable vehicle can
get the food there while the receiver is open and before the deadline. A linear model then
shares the food out without overfilling receivers or vehicles.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from math import asin, cos, radians, sin, sqrt

import pulp

from intake.shelf_life import PERISHABLE
from intake.units import IST, MEAL_KG

SPEED_KMH = 25.0
SMALLEST_KG = 0.01  # anything smaller is solver rounding
MIN_OFFER_KG = MEAL_KG / 2  # half a meal: smaller offers are not worth a trip
RECEIVER_FOR_TIER = {"people": "ngo", "animals": "animal_shelter", "compost": "compost_unit"}


@dataclass(frozen=True)
class Batch:
    id: int
    tier: str
    category: str
    diet: str
    kg: float  # still free to offer
    deadline: datetime
    lat: float
    lon: float
    excluded: frozenset[int] = frozenset()  # receivers that already said no


@dataclass(frozen=True)
class Receiver:
    id: int
    type: str
    kg: float  # room left
    opens: str
    closes: str
    accepts_diet: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Vehicle:
    use: str
    insulated: bool
    kg: float
    lat: float
    lon: float


@dataclass(frozen=True)
class Offer:
    batch_id: int
    receiver_id: int
    kg: float
    travel_minutes: float  # donor to receiver
    arrives: datetime


def vehicle_need(tier: str, category: str) -> str:
    """The kind of vehicle a batch needs: "insulated", "food" or "waste"."""
    if tier == "compost":
        return "waste"
    if tier == "people" and category in PERISHABLE:
        return "insulated"
    return "food"


def suits(vehicle, need: str) -> bool:
    """Whether a vehicle (anything with `use` and `insulated`) may carry this kind of load."""
    if need == "waste":
        return vehicle.use == "waste"
    return vehicle.use == "food" and (need == "food" or vehicle.insulated)


def travel_minutes(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Straight-line (haversine) distance driven at SPEED_KMH."""
    north1, north2 = radians(lat1), radians(lat2)
    half = (
        sin((north2 - north1) / 2) ** 2
        + cos(north1) * cos(north2) * sin(radians(lon2 - lon1) / 2) ** 2
    )
    km = 2 * 6371 * asin(sqrt(half))
    return km / SPEED_KMH * 60


def _arrival_at_open_door(earliest, receiver, deadline):
    """The first moment from `earliest` when the receiver is open, if before the deadline."""
    earliest = earliest.astimezone(IST)
    opening = datetime.combine(earliest.date(), time.fromisoformat(receiver.opens), IST)
    if earliest.time() > time.fromisoformat(receiver.closes):
        opening += timedelta(days=1)
    arrives = max(earliest, opening)
    return arrives if arrives <= deadline else None


def _possible(batch, receiver, vehicles, now):
    """(arrival, donor-to-receiver minutes) if this offer can work, else None."""
    if receiver.type != RECEIVER_FOR_TIER[batch.tier] or receiver.id in batch.excluded:
        return None
    if receiver.accepts_diet == "veg_only" and batch.diet != "veg":
        return None
    need = vehicle_need(batch.tier, batch.category)
    pickups = [
        travel_minutes(vehicle.lat, vehicle.lon, batch.lat, batch.lon)
        for vehicle in vehicles
        if suits(vehicle, need)
    ]
    if not pickups:
        return None
    leg = travel_minutes(batch.lat, batch.lon, receiver.lat, receiver.lon)
    earliest = now + timedelta(minutes=min(pickups) + leg)
    arrives = _arrival_at_open_door(earliest, receiver, batch.deadline)
    return (arrives, leg) if arrives else None


def plan_offers(
    batches: Iterable[Batch],
    receivers: Iterable[Receiver],
    vehicles: Iterable[Vehicle],
    now: datetime,
    committed: Mapping[str, float] | None = None,
) -> list[Offer]:
    """Share free food among receivers. `committed` is kg already pending per vehicle need."""
    receivers, vehicles, committed = list(receivers), list(vehicles), committed or {}
    arcs = [
        (batch, receiver, *found)
        for batch in batches
        for receiver in receivers
        if min(batch.kg, receiver.kg) >= MIN_OFFER_KG and batch.deadline > now
        if (found := _possible(batch, receiver, vehicles, now))
    ]
    if not arcs:
        return []

    problem = pulp.LpProblem("matching", pulp.LpMaximize)
    amounts = [
        problem.add_variable(f"kg_{index}", 0, min(batch.kg, receiver.kg))
        for index, (batch, receiver, _, _) in enumerate(arcs)
    ]

    def total(wanted):
        return pulp.lpSum(
            amount for amount, (batch, receiver, _, _) in zip(amounts, arcs)
            if wanted(batch, receiver)
        )

    for one in {batch for batch, *_ in arcs}:
        problem += total(lambda batch, receiver: batch == one) <= one.kg
    for one in {receiver for _, receiver, *_ in arcs}:
        problem += total(lambda batch, receiver: receiver == one) <= one.kg

    needs = {vehicle_need(batch.tier, batch.category) for batch, *_ in arcs}
    # An insulated load also takes room in the food fleet as a whole.
    for fleet, loads in (
        ("insulated", {"insulated"}),
        ("food", {"insulated", "food"}),
        ("waste", {"waste"}),
    ):
        if needs & loads:
            room = sum(vehicle.kg for vehicle in vehicles if suits(vehicle, fleet))
            room -= sum(committed.get(load, 0) for load in loads)
            problem += total(
                lambda batch, receiver: vehicle_need(batch.tier, batch.category) in loads
            ) <= max(room, 0)

    # Three stages, each keeping what the one before it reached.
    stages = [(pulp.lpSum(amounts), pulp.LpMaximize)]
    if any(batch.tier == "people" for batch, *_ in arcs):
        stages.insert(0, (total(lambda batch, receiver: batch.tier == "people"), pulp.LpMaximize))
    travel = pulp.lpSum(leg * amount for amount, (_, _, _, leg) in zip(amounts, arcs))
    stages.append((travel, pulp.LpMinimize))
    for goal, sense in stages:
        problem.sense = sense
        problem.setObjective(goal)
        result = problem.solve(pulp.getSolver("GLOP", msg=False))
        if result.status != pulp.LpSolveStatus.Optimal:
            raise RuntimeError(f"matching failed: {result.status.name}")
        if sense == pulp.LpMaximize:
            problem += goal >= goal.value() - SMALLEST_KG / 10

    return [
        Offer(batch.id, receiver.id, kg, leg, arrives)
        for amount, (batch, receiver, arrives, leg) in zip(amounts, arcs)
        if (kg := round(amount.value(), 2)) >= MIN_OFFER_KG
    ]
