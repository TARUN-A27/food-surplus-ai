# Phase 7: vehicle tracking (design)

**Status: built and checked in a browser with a faked phone, 2026-12-01; not tried on a real
phone.** Extends the
[routing design](2026-11-30-routing-design.md), whose non-goals ("vehicle tracking, a driver
screen") this lifts. Requirements: FR-29 to FR-32 and NFR-8 in
[requirement.md](../../../requirement.md).

## Intent

Routes give each pickup and drop-off a planned time, but once a van leaves, nobody knows where
it is. A supplier waiting for a pickup, or a receiver waiting for food, cannot tell whether the
van is five minutes away or lost. The driver shares the phone's location; the supplier and the
receiver see where the van is and when it will arrive.

## Goals

- A driver opens the app on a phone, picks the vehicle, taps **Start sharing**, and the phone's
  GPS position reaches the app every few seconds.
- A supplier with an accepted, planned match sees the van on a map, "about N min away" and an
  estimated pickup time, next to the planned one, until the food is picked up.
- A receiver sees the same for the drop-off, and the estimate counts the pickup stop first when
  the food has not been picked up yet.
- Both screens refresh by themselves, with no button.
- A driver marks a pickup done, so the supplier sees "Picked up" and the estimate for the
  receiver stops counting that stop.

## Non-goals

Live traffic, rerouting or replanning during a trip, a trail of past positions, turn-by-turn
navigation, logins for drivers, a native app.

## How it works

- `vehicle_positions` holds one row per vehicle: its latest latitude, longitude, accuracy in
  metres and the time the server received it. Schema version 4. A new position replaces the
  old one. **Stop sharing** deletes the row.
- `matches.picked_up_at` is set when the driver taps **Picked up**.
- A small browser component (`st.components.v2`) on the Driver screen watches
  `navigator.geolocation` and sends a position at most every 5 seconds.
- A vehicle's remaining stops are its accepted matches in planned order: a pickup until it is
  picked up, then a drop-off until it is received. The estimate drives them in that order from
  the vehicle's position, at the same straight-line speed as the planner (25 km/h) and with
  the planner's 5 minutes at each stop. This is `route.tracking.arrivals`.
- Supplier and receiver views are fragments that rerun every 10 seconds and read the latest
  position with their own database connection.
- The map is centred on the stop and zoomed to hold the van. A map keeps the view it first
  drew, so it is drawn again whenever the zoom level changes (`ui.live._map`).

## Privacy and safety

- Nothing is sent until the driver taps **Start sharing** and the browser's own permission
  prompt is accepted. **Stop sharing** ends it and deletes the stored position.
- Only the latest position is kept, never a trail. A position older than 5 minutes is not
  drawn and not used for an estimate; the screen says the vehicle is not sharing.
- A supplier or receiver sees a vehicle only through their own accepted match.
- By default the position is stored in the local SQLite file and goes to no service. When
  `FOOD_DB` names the Supabase database it is stored there instead
  ([Supabase design](2026-12-01-supabase-database-design.md)), so it leaves this computer.
  Either way the map is a second exception: the browser fetches map tiles from the map
  provider, which tells it roughly which area is being viewed.
- The server stamps the time itself. Latitude and longitude are checked to be real numbers in
  range; anything else is refused.
- The app has no logins, so anyone who can open it can post a position for any vehicle, as they
  can act for any supplier. That is why it listens on localhost only. A phone has to reach the
  app, and browsers give a page their location only over HTTPS or on localhost, so a phone
  demo needs the app opened to the network with HTTPS, on a network the team trusts
  (the phone demo steps in [skill.md](../../../skill.md)).

## Limits

- Distances are straight lines at 25 km/h, like the planner, so an estimate can be off by a
  lot on real roads and traffic.
- An estimate ignores a receiver's opening time; the planned time is shown beside it.
- A phone that locks, or a browser tab sent to the background, usually stops sharing. The
  driver keeps the screen on.
- Not tried on a real phone yet.
