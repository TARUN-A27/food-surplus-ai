"""Where a vehicle is and when it will reach its stops, from a driver's GPS position.

The estimate drives the vehicle's remaining stops in their planned order, at the planner's
straight-line speed and with its loading time at each stop. It is a guide, not a promise.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from match.assignment import travel_minutes
from route.routing import SERVICE_MINUTES

STALE_MINUTES = 5  # an older position is not shown: the driver has stopped sharing
ROUGH_METRES = 500  # a rougher one is a guess from the network, not where the vehicle is


@dataclass(frozen=True)
class Stop:
    match_id: int
    kind: str  # "pickup" or "dropoff"
    lat: float
    lon: float
    planned_at: datetime


def fresh(position, now: datetime) -> bool:
    """Is this stored position recent enough to show and to estimate from?"""
    if position is None:
        return False
    return now - datetime.fromisoformat(position["seen_at"]) <= timedelta(minutes=STALE_MINUTES)


def usable(position, now: datetime) -> bool:
    """Is it where the vehicle is: recent, and accurate enough to show and to estimate from?"""
    return fresh(position, now) and position["accuracy_m"] <= ROUGH_METRES


def remaining_stops(matches) -> list[Stop]:
    """One vehicle's stops still to do, in planned order.

    `matches` are its accepted matches (queries.matches_for_vehicle). A pickup is done when the
    driver confirmed it; a drop-off is done when the match is received, which ends it being
    accepted.
    """
    stops = []
    for match in matches:
        if match["status"] != "accepted" or not match["vehicle_id"]:
            continue
        if not match["picked_up_at"]:
            stops.append(Stop(
                match["id"], "pickup", match["donor_lat"], match["donor_lon"],
                datetime.fromisoformat(match["pickup_at"]),
            ))
        stops.append(Stop(
            match["id"], "dropoff", match["receiver_lat"], match["receiver_lon"],
            datetime.fromisoformat(match["deliver_at"]),
        ))
    return sorted(stops, key=lambda stop: (stop.planned_at, stop.kind != "pickup"))


def arrivals(lat: float, lon: float, stops, now: datetime) -> dict[tuple[int, str], datetime]:
    """When the vehicle, now at (lat, lon), reaches each stop: {(match id, kind): time}."""
    reached = {}
    here = (lat, lon)
    moment = now
    for stop in stops:
        moment += timedelta(minutes=travel_minutes(*here, stop.lat, stop.lon))
        reached[(stop.match_id, stop.kind)] = moment
        moment += timedelta(minutes=SERVICE_MINUTES)
        here = (stop.lat, stop.lon)
    return reached
