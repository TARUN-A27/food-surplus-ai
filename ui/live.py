"""Where the van is and when it arrives, for the supplier or receiver it is serving.

Each view is a fragment that redraws itself every few seconds, so nobody presses a button.
A fragment reruns after the page's connection is closed, so each opens its own.
"""

import math
from contextlib import closing
from datetime import datetime

import pydeck  # installed with streamlit; st.map cannot refit its view when the van moves
import streamlit as st

from intake.units import IST
from route.tracking import arrivals, fresh, remaining_stops, usable
from store import queries
from store.db import connect
from ui.common import clock

REFRESH = "10s"
PLACE = {"pickup": "pickup", "dropoff": "drop-off"}
MAP_HEIGHT = 220
WORLD_PX = 512  # the map's width at zoom 0: 512 here, where OpenStreetMap's own scale has 256
VAN, STOP = [17, 17, 17], [138, 143, 148]  # the map dots: the van dark, the place grey


def _ago(seconds: int) -> str:
    return f"{seconds} s ago" if seconds < 90 else f"{round(seconds / 60)} min ago"


def _zoom(gap_degrees: float) -> int:
    """The map zoom (OpenStreetMap scale) at which a map centred on the stop holds the van.

    The map is MAP_HEIGHT pixels high, 360 / (WORLD_PX * 2 ** zoom) degrees a pixel, and the
    van may be a gap away in any direction. Rounding down the zoom leaves it at most 70% of
    the way from the centre to the edge.
    """
    fits = math.log2(MAP_HEIGHT * 360 / WORLD_PX / (3 * max(gap_degrees, 1e-6)))
    return max(6, min(17, int(fits)))  # 6 holds a gap of about 100 km, farther than any run


def _map(match_id: int, kind: str, place, position) -> None:
    """The place in grey and the van over it. The view stays on the place, and the map is
    drawn again only when the van is near enough to zoom in (or far enough to zoom out):
    a map that is not drawn again keeps its first view, which would lose the van."""
    zoom = _zoom(max(abs(place[0] - position["lat"]), abs(place[1] - position["lon"])))
    dots = [
        pydeck.Layer(
            "ScatterplotLayer", [{"lat": lat, "lon": lon}], id=name,  # each layer needs its own id
            get_position="[lon, lat]", get_radius=1, radius_min_pixels=pixels,
            get_fill_color=colour,
        )
        for name, (lat, lon), colour, pixels in (
            ("place", place, STOP, 8), ("van", (position["lat"], position["lon"]), VAN, 5),
        )
    ]
    view = pydeck.ViewState(latitude=place[0], longitude=place[1], zoom=zoom)
    st.pydeck_chart(
        pydeck.Deck(layers=dots, initial_view_state=view, map_style="light"),
        height=MAP_HEIGHT, key=f"vanmap_{match_id}_{kind}_{zoom}",
    )


@st.fragment(run_every=REFRESH)
def van(path: str, match_id: int, kind: str) -> None:
    """kind is "pickup" for the supplier's view and "dropoff" for the receiver's."""
    now = datetime.now(IST)
    with closing(connect(path)) as conn:
        match = queries.match(conn, match_id)
        if match is None or match["status"] != "accepted" or not match["vehicle_id"]:
            return  # received, dropped or not planned: nothing to follow
        position = queries.position(conn, match["vehicle_id"])
        stops = remaining_stops(queries.matches_for_vehicle(conn, match["vehicle_id"]))
    picked_up = match["picked_up_at"] and datetime.fromisoformat(match["picked_up_at"])
    if picked_up and kind == "pickup":
        st.caption(f"Picked up {clock(picked_up, now)}.")
        return
    if kind == "dropoff":
        st.caption(f"Picked up {clock(picked_up, now)}." if picked_up else "Not picked up yet.")
    planned = datetime.fromisoformat(match["pickup_at" if kind == "pickup" else "deliver_at"])
    if not usable(position, now):
        why = (
            "The driver's location is too rough to show." if fresh(position, now)
            else "The driver is not sharing a location."
        )
        st.caption(f"{why} Planned {PLACE[kind]} {clock(planned, now)}.")
        return
    eta = arrivals(position["lat"], position["lon"], stops, now)[(match_id, kind)]
    minutes = max(round((eta - now).total_seconds() / 60), 0)
    age = max(int((now - datetime.fromisoformat(position["seen_at"])).total_seconds()), 0)
    st.markdown(f"**Arriving about {clock(eta, now)}**")
    st.caption(
        f"In about {minutes} min. Planned {clock(planned, now)}. Location {_ago(age)}."
    )
    place = (
        (match["donor_lat"], match["donor_lon"])
        if kind == "pickup"
        else (match["receiver_lat"], match["receiver_lon"])
    )
    _map(match_id, kind, place, position)
