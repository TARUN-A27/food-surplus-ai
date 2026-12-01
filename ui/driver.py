"""The Driver screen: the next stop on a map with directions, then the later ones.

Sharing the phone's GPS position starts and stops only when the driver taps the button, and
the browser asks first.
"""

from datetime import datetime
from math import ceil

import streamlit as st

from match.assignment import SPEED_KMH, travel_minutes
from route.roads import directions_url
from route.tracking import fresh, remaining_stops, usable
from store import actions, queries
from ui import maps
from ui.common import CATEGORY_LABELS, TIER_OF_RECEIVER, card, clock, quantity, sentence

HTML = """
<div class="share">
  <button type="button" id="toggle">Start sharing</button>
  <p id="status" role="status">Not sharing.</p>
</div>
"""

CSS = """
.share { display: flex; flex-direction: column; gap: 0.5rem; font-family: var(--st-font, sans-serif); color: var(--st-text-color); }
button { align-self: flex-start; min-height: 44px; padding: 0 1.25rem; border-radius: 10px; border: 1px solid var(--st-primary-color); background: var(--st-primary-color); color: var(--st-background-color, #fff); font: inherit; font-weight: 500; cursor: pointer; }
button.on { background: transparent; color: var(--st-primary-color); }
p { margin: 0; font-size: 0.875rem; }
"""

# The position goes to Python at most every 5 seconds: each one reruns this screen.
JS = """
export default function (component) {
  const { setTriggerValue, parentElement } = component;
  const button = parentElement.querySelector('#toggle');
  const status = parentElement.querySelector('#status');
  const GAP_MS = 5000;
  let watch = null;
  let last = 0;

  function stop(tell) {
    if (watch !== null) navigator.geolocation.clearWatch(watch);
    watch = null;
    button.textContent = 'Start sharing';
    button.classList.remove('on');
    status.textContent = 'Not sharing.';
    if (tell) setTriggerValue('stopped', Date.now());
  }

  button.onclick = () => {
    if (watch !== null) return stop(true);
    if (!window.isSecureContext || !navigator.geolocation) {
      status.textContent = 'This page cannot read a location. It needs HTTPS, or to be opened on this computer.';
      return;
    }
    button.textContent = 'Stop sharing';
    button.classList.add('on');
    status.textContent = 'Waiting for the first position...';
    watch = navigator.geolocation.watchPosition(
      (p) => {
        const now = Date.now();
        if (now - last < GAP_MS) return;
        last = now;
        setTriggerValue('position', {
          lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy,
        });
        status.textContent = 'Sharing. Sent ' + new Date(now).toLocaleTimeString()
          + ', accurate to about ' + Math.round(p.coords.accuracy) + ' m.';
      },
      (e) => {
        if (e.code === 1) {
          stop(true);
          status.textContent = 'Location is blocked for this page. Allow it in the browser, then start again.';
        } else {
          status.textContent = 'No position yet: ' + e.message;
        }
      },
      { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 },
    );
  };

  return () => { if (watch !== null) navigator.geolocation.clearWatch(watch); };
}
"""

SHARING = st.components.v2.component("location_sharing", html=HTML, css=CSS, js=JS)


def render(conn, vehicle_id: int, now: datetime) -> None:
    st.title("Your stops")
    _share(conn, vehicle_id, now)
    matches = queries.matches_for_vehicle(conn, vehicle_id)
    stops = remaining_stops(matches)
    if not stops:
        st.info("No stops yet. The coordinator sends pickups to this vehicle.")
        return
    by_id = {match["id"]: match for match in matches}
    _next(conn, vehicle_id, matches, stops, now)
    if len(stops) > 1:
        st.subheader("Then")
    for stop in stops[1:]:
        with card(f"stop_{stop.match_id}_{stop.kind}"):
            st.markdown(f"**{_KINDS[stop.kind]} {clock(stop.planned_at, now)}**")
            _describe(by_id[stop.match_id], stop)
            _actions(conn, by_id[stop.match_id], stop, now)


def _share(conn, vehicle_id, now):
    with card("share"):
        st.subheader("Share my location")
        st.caption(
            "Suppliers and receivers waiting for this vehicle see where it is and when it"
            " arrives. Only the latest position is kept, and Stop sharing deletes it."
            " Keep this screen open while you drive."
        )
        result = SHARING(
            key=f"share_{vehicle_id}",
            on_position_change=lambda: None,
            on_stopped_change=lambda: None,
        )
        try:
            if place := result.position:
                actions.save_position(
                    conn, vehicle_id, place.get("lat"), place.get("lon"),
                    place.get("accuracy"), now,
                )
            if result.stopped:
                actions.clear_position(conn, vehicle_id)
        except ValueError as error:
            st.error(sentence(str(error)))
        saved = queries.position(conn, vehicle_id)
        if saved:
            seen = datetime.fromisoformat(saved["seen_at"])
            metres = saved["accuracy_m"]
            about = f"{metres / 1000:.0f} km" if metres >= 1000 else f"{metres:.0f} m"
            st.caption(f"Last position received {clock(seen, now)}, accurate to about {about}.")
            if fresh(saved, now) and not usable(saved, now):
                st.warning(
                    f"This position is too rough to use (about {about}), so nobody sees it."
                    " A phone with GPS gives a better one."
                )


_KINDS = {"pickup": "Pick up", "dropoff": "Drop off"}


def _describe(match, stop):
    # st.text: a stored name is never read as Markdown or turned into a link.
    st.text(match["donor_name"] if stop.kind == "pickup" else match["receiver_name"])
    tier = TIER_OF_RECEIVER[match["receiver_type"]]
    st.caption(f"{CATEGORY_LABELS[match['category']]}, {quantity(match['quantity_kg'], tier)}")


def _from(conn, vehicle_id, matches, now):
    """Where the driver is, as well as it is known: ((lat, lon), words for it)."""
    position = queries.position(conn, vehicle_id)
    if usable(position, now):
        # Rounded to about 100 m, so a moving van does not ask for a new route every time.
        return (round(position["lat"], 3), round(position["lon"], 3)), "you"
    if collected := [match for match in matches if match["picked_up_at"]]:
        last = max(collected, key=lambda match: match["picked_up_at"])
        return (last["donor_lat"], last["donor_lon"]), "your last pickup"
    vehicle = queries.vehicle(conn, vehicle_id)
    return (vehicle["start_lat"], vehicle["start_lon"]), "your vehicle's start"


def _next(conn, vehicle_id, matches, stops, now):
    """The stop to drive to now: where it is, how far, and what to do there."""
    stop = stops[0]
    match = next(match for match in matches if match["id"] == stop.match_id)
    start, source = _from(conn, vehicle_id, matches, now)
    with card("next_stop"):
        st.subheader(f"Next: {_KINDS[stop.kind].lower()}")
        _describe(match, stop)
        st.caption(f"Planned {clock(stop.planned_at, now)}.")
        road = maps.route_map(start, [(s.lat, s.lon) for s in stops], key="driver")
        if road:
            (km, minutes), how = road.legs[0], "by road"
        else:
            straight = travel_minutes(*start, stop.lat, stop.lon)
            km, minutes, how = straight * SPEED_KMH / 60, straight, "in a straight line"
        st.markdown(f"**{km:.1f} km, about {ceil(minutes)} min** {how} from {source}")
        _actions(conn, match, stop, now)


def _actions(conn, match, stop, now):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.link_button(
            "Open in Google Maps", directions_url(stop.lat, stop.lon),
            icon=":material/directions:", key=f"go_{stop.match_id}_{stop.kind}",
        )
        if stop.kind == "pickup" and st.button(
            "Picked up", key=f"picked_{match['id']}", type="primary"
        ):
            try:
                actions.confirm_pickup(conn, match["id"], now)
            except ValueError as error:
                st.error(sentence(str(error)))
            else:
                st.rerun()
    if stop.kind != "pickup":
        st.caption("The receiver confirms the delivery on arrival.")
