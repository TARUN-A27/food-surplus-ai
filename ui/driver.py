"""The Driver screen: share this phone's GPS position and mark pickups done.

Sharing starts and stops only when the driver taps the button, and the browser asks first.
"""

from datetime import datetime

import streamlit as st

from intake.units import IST
from route.tracking import remaining_stops
from store import actions, queries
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
        st.info("No stops planned for this vehicle. The coordinator plans routes.")
    by_id = {match["id"]: match for match in matches}
    for stop in stops:
        _stop(conn, by_id[stop.match_id], stop, now)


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
            st.caption(
                f"Last position received {clock(seen, now)},"
                f" accurate to about {saved['accuracy_m']:.0f} m."
            )


def _stop(conn, match, stop, now):
    pickup = stop.kind == "pickup"
    tier = TIER_OF_RECEIVER[match["receiver_type"]]
    with card(f"stop_{match['id']}_{stop.kind}"):
        st.markdown(f"**{'Pick up' if pickup else 'Drop off'} {clock(stop.planned_at, now)}**")
        # st.text: a stored name is never read as Markdown or turned into a link.
        st.text(match["donor_name"] if pickup else match["receiver_name"])
        st.caption(f"{CATEGORY_LABELS[match['category']]}, {quantity(match['quantity_kg'], tier)}")
        if not pickup:
            st.caption("The receiver confirms the delivery on arrival.")
        elif st.button("Picked up", key=f"picked_{match['id']}", type="primary"):
            try:
                actions.confirm_pickup(conn, match["id"], now)
            except ValueError as error:
                st.error(sentence(str(error)))
            else:
                st.rerun()
