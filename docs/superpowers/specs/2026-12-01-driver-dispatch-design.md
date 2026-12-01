# Phase 12: NGO drivers, coordinator selection and the driver map (design)

**Status: approved to build 2026-12-01 (approved in chat; the lines marked *(my call)* were
added while writing this and are open to change).** Requirements: FR-14, FR-18, FR-19,
FR-23 and FR-38 to FR-40, NFR-8 and NFR-11 in [requirement.md](../../../requirement.md).

## Intent

Each NGO has its own drivers. A coordinator chooses which suppliers a driver collects from,
with the app recommending the best choice by time and route. The driver then sees only those
pickups, on a map with directions, as a delivery app does.

## Goals

- Every driver (vehicle) can belong to one NGO. That driver carries only that NGO's food.
- The coordinator picks a driver, sees a recommended plan ticked and the 3 best pickups
  marked, ticks any number of suppliers and accepts them together.
- Nothing reaches a driver without the coordinator's Accept.
- The driver sees the next stop on a map with the road route, the time and distance, a button
  that opens Google Maps directions, and **Picked up**.
- Runs on the existing tables, in SQLite or Supabase, without losing data.

## Non-goals

A coordinator login for each NGO, live traffic, turn-by-turn directions inside the app,
removing a pickup a driver already has (the Admin panel can drop it).

## Anti-goals

- A pickup accepted that cannot be delivered before its deadline, in the receiver's hours,
  within the vehicle's capacity and type.
- Moving a time a supplier has already seen.
- A map failure that stops the driver or coordinator from working.

## Approaches

| Question | Choice | Other considered |
|---|---|---|
| Who accepts a pickup | The coordinator, after the NGO has accepted the food | The NGO itself: rejected by the user |
| Choosing | A recommended plan, ticked, plus the 3 best pickups; any number can be ticked | One-tap planning of every driver: removed, so nothing bypasses Accept |
| The route line | The free OSRM demo server, with a straight line when it cannot be reached | A straight line only: not directions |
| Directions | A Google Maps link (no key), the phone's own turn-by-turn | Building navigation: out of scope |

## Who may carry what

- `vehicles.receiver_id` (new, may be empty): the NGO the driver belongs to. Empty means a
  shared vehicle. Only food vehicles can belong to an NGO.
- An NGO with at least one vehicle of its own uses only its own vehicles. An NGO with none uses
  shared vehicles *(my call: an old database keeps working)*. Animal shelters and compost units
  use shared vehicles.
- Matching offers food only where a vehicle that may carry it suits it, and counts pending food
  against that NGO's own vehicles (or the shared ones).

## The coordinator's Routes tab

1. **Driver**: every vehicle, with its NGO or "shared" and how many pickups wait for it. The
   first one with waiting pickups is chosen.
2. **Waiting pickups**: matches the receiver accepted, with no vehicle yet, that this vehicle
   may carry and could deliver in time on its own. Each shows the supplier, the drop-off, food,
   quantity, minutes and km to the supplier, time to spare and "deliver by".
3. **3 best**, marked 1 to 3: pickups with under 30 minutes to spare first, then the quickest
   to reach.
4. **Best plan**, ticked at first: the route planner (OR-Tools) on this vehicle alone, which
   takes food for people first, then the most food, then the least driving. **Use the best
   plan** ticks it again.
5. Under the ticks: the planned stops in order, the finish time and a map. If a ticked pickup
   cannot be fitted in, it is named and **Accept** is off.
6. **Accept N pickups** saves the vehicle and times for all of them, or none.
7. Below, as before: each vehicle's planned stops, then dropped deliveries. Pickups that no
   vehicle can deliver in time are listed with a **Drop** button, which returns the food to
   matching (FR-19) *(my call: it was dropped by the old planning button)*.

A vehicle starts after its last planned stop; with none ahead, at its driver's shared
position if recent, else at its base *(my call)*.

## The Driver screen

Share my location (unchanged), then the **next stop**: name, food, distance and time, a map of
the driver, the numbered stops and the route, **Open in Google Maps** and, for a pickup,
**Picked up**. The later stops follow in order, each with its own Google Maps button.

## Rough positions, and where distances start

*(Added 2026-12-01 after the user's laptop shared a position accurate to about 96 km.)* A
position rougher than 500 m is stored but never used: not for the supplier's or receiver's
arrival time, not as where a vehicle starts, and not on the driver's map, which says so. The
driver's distance is then from the last pickup, or from the vehicle's base before one.

## Moving between screens

*(Added with the workflow check.)* The top bar's picker first opens on a supplier, receiver or
vehicle with something to do. The Matches tab counts accepted deliveries that need a driver,
says why a run made no offer, and says where a receiver answers. An accepted delivery with no
driver says so on the receiver's screen.

## The route line

`route/roads.py` asks `router.project-osrm.org` for a driving route through the points, in
order. Its [policy](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server) allows
reasonable non-commercial use, at most one request a second, with no promise of uptime. The
app keeps at least a second between requests, reuses answers for a minute, sends only
coordinates (never names), and draws a straight line when there is no answer.
`FOOD_ROADS=off` turns it off. The screens say that the map service receives the points,
which include the driver's position.

The planner, the ranking and every deadline still use straight lines at 25 km/h, so a road
time on the map can differ from a planned time. The screens label which is which.

## Data

Schema 7 adds one column. `uv run python -m store.db --upgrade` adds it to a version 6
database without touching its rows (`--env-file .env` and `--extra cloud` for Supabase).
Older code opening a version 7 database says it is "from an older version" and suggests a
rebuild, so everyone sharing a database must pull before using it.

Sample data gains one insulated 120 kg van for each of the 20 NGOs, at the NGO, beside the 6
shared vans and 2 waste trucks *(my call: the numbers)*. Demo driver logins act for NGO vans.
The Admin panel shows and sets a vehicle's NGO; it is fixed while a delivery is planned, and
an NGO with drivers cannot be removed.

## Done when

- Tests cover the ownership rule in matching and planning, ranking, the best plan, all-or-none
  acceptance, the drop button, the upgrade, the road route's answers and failures (offline),
  and both screens.
- The flow is tried in the running app: accept offers, choose pickups, accept, drive.
- `requirement.md`, `design.md`, `plan.md` and `skill.md` are updated.

## Left to the builder

Screen wording, the order of equal pickups, and how the map is drawn.
