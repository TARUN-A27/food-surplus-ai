"""The road route through some points, from the public OSRM demo server (driver dispatch
design).

Only coordinates are sent, never names. The server allows reasonable non-commercial use, at
most one request a second, with no promise of uptime, so every failure gives None and the
screens draw straight lines instead. FOOD_ROADS=off switches it off.
"""

import json
import os
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from http.client import HTTPException
from math import isfinite
from time import monotonic, sleep
from urllib.request import Request, urlopen

URL = "https://router.project-osrm.org/route/v1/driving/"
TIMEOUT_SECONDS = 4
GAP_SECONDS = 1.0
MAX_BYTES = 2_000_000  # a route across a city is a few kilobytes

_turn = threading.Lock()  # every browser session of the app shares the one-a-second limit
_last_request = float("-inf")


@dataclass(frozen=True)
class Road:
    line: tuple[tuple[float, float], ...]  # (lon, lat) along the road, for the map
    km: float
    minutes: float  # the server's estimate; the planner uses its own
    legs: tuple[tuple[float, float], ...]  # (km, minutes) from each point to the next


def _fetch(url):
    request = Request(url, headers={"User-Agent": "sur-plus-student-demo"})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as reply:  # certificates are checked
        return json.loads(reply.read(MAX_BYTES))


def _wait_for_turn():
    global _last_request
    with _turn:
        wait = _last_request + GAP_SECONDS - monotonic()
        if wait > 0:
            sleep(wait)
        _last_request = monotonic()


def _number(value, low, high):
    if type(value) not in (int, float) or not isfinite(value) or not low <= value <= high:
        raise ValueError("not a number in range")
    return float(value)


def _read(reply, steps):
    """The reply as a Road: numbers only, whatever else it holds."""
    if reply["code"] != "Ok":
        raise ValueError("no route")
    route = reply["routes"][0]
    line = tuple(
        (_number(lon, -180, 180), _number(lat, -90, 90))
        for lon, lat in route["geometry"]["coordinates"]
    )
    legs = tuple(
        (_number(leg["distance"], 0, 1e8) / 1000, _number(leg["duration"], 0, 1e7) / 60)
        for leg in route["legs"]
    )
    if len(line) < 2 or len(legs) != steps:
        raise ValueError("not the route asked for")
    return Road(line, sum(km for km, _ in legs), sum(minutes for _, minutes in legs), legs)


def road(
    points: Sequence[tuple[float, float]], fetch: Callable[[str], object] | None = None
) -> Road | None:
    """The driving route through the (lat, lon) points in order, or None."""
    if os.environ.get("FOOD_ROADS") == "off" or len(points) < 2:
        return None
    try:
        path = ";".join(
            f"{_number(lon, -180, 180):.5f},{_number(lat, -90, 90):.5f}" for lat, lon in points
        )
        _wait_for_turn()
        reply = (fetch or _fetch)(f"{URL}{path}?overview=full&geometries=geojson&steps=false")
        return _read(reply, len(points) - 1)
    except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError):
        return None


def directions_url(lat: float, lon: float) -> str:
    """Google Maps' own link for driving directions to a place; it needs no key."""
    return (
        "https://www.google.com/maps/dir/?api=1"
        f"&destination={lat:.5f},{lon:.5f}&travelmode=driving"
    )
