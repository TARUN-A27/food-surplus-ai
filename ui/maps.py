"""A map of a driver's stops: along the road when the route service answers, else in straight
lines."""

import pydeck  # installed with streamlit
import streamlit as st
from pydeck.data_utils import compute_view

from route import roads

HEIGHT = 300
INK, MUTED, WHITE = [17, 17, 17], [138, 143, 148], [255, 255, 255]
CLOSEST_ZOOM = 15  # stops a few doors apart would otherwise fill the map with one street


@st.cache_data(ttl=60, show_spinner=False)  # a screen redraws often; the service allows little
def _road(points: tuple) -> roads.Road | None:
    return roads.road(points)


def _dots(rows, name, pixels, colour):
    return pydeck.Layer(
        "ScatterplotLayer", rows, id=name, get_position="[lon, lat]", get_radius=1,
        radius_min_pixels=pixels, get_fill_color=colour,
    )


def view_for(places, line) -> pydeck.ViewState:
    """A view holding the (lat, lon) places and the whole (lon, lat) road line."""
    view = compute_view([[lon, lat] for lat, lon in places] + [list(point) for point in line])
    view.zoom = min(view.zoom - 1, CLOSEST_ZOOM)  # one step out, so no dot sits on the edge
    return view


def route_map(start: tuple[float, float] | None, stops: list, key: str) -> roads.Road | None:
    """Draw the driver's start (if known) and the (lat, lon) stops, numbered in order.

    Returns the road drawn, or None when only straight lines are shown.
    """
    points = ([start] if start else []) + list(stops)
    road = _road(tuple(points)) if len(points) > 1 else None
    line = road.line if road else [(lon, lat) for lat, lon in points]
    numbers = {}  # two stops at one place share a dot: "2,3"
    for number, place in enumerate(stops, 1):
        numbers.setdefault(place, []).append(str(number))
    marked = [{"lat": a, "lon": b, "n": ",".join(n)} for (a, b), n in numbers.items()]
    layers = [
        pydeck.Layer(
            "PathLayer", [{"path": [list(point) for point in line]}], id="route",
            get_path="path", get_color=INK, get_width=1, width_min_pixels=3,
        ),
        _dots([{"lat": start[0], "lon": start[1]}] if start else [], "start", 7, MUTED),
        _dots(marked, "stops", 12, INK),
        pydeck.Layer(
            "TextLayer", marked, id="numbers", get_position="[lon, lat]", get_text="n",
            get_size=13, get_color=WHITE,
        ),
    ]
    view = view_for(points, line)
    # A map keeps the view it first drew, so a new view needs a new key.
    st.pydeck_chart(
        pydeck.Deck(layers=layers, initial_view_state=view, map_style="light"), height=HEIGHT,
        key=f"{key}_{view.zoom}_{view.latitude:.2f}_{view.longitude:.2f}",
    )
    if road:
        st.caption(
            f"Road route: about {road.km:.1f} km, {road.minutes:.0f} min. The OSRM map"
            " service receives these points."
        )
    else:
        st.caption("Straight lines: no road route right now.")
    return road
