# Phase 3: Pickup Routes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The coordinator plans pickup-and-delivery routes for accepted matches, and suppliers
see their pickup time.

**Architecture:** `route/routing.py` plans from plain records with OR-Tools and no database.
`route/runs.py` reads accepted matches and free vehicles from the store, calls the planner and
saves the result on each match. The screens only call and draw.

**Tech Stack:** OR-Tools 9.15 routing (`ortools.constraint_solver`), SQLite, Streamlit, pytest.

**Spec:** [routing design](../specs/2026-11-30-routing-design.md),
[requirement.md](../../../requirement.md) FR-9, FR-18, FR-19, NFR-3.

## Global Constraints

- No new dependencies.
- Every drop-off is inside receiving hours and before the batch deadline. Load never exceeds
  capacity. Compost only in waste vehicles; perishable people food only in insulated ones.
- When not everything fits: people first, then more food, then less driving.
- A planned time never changes in a later run.
- `SERVICE_MINUTES = 5`, `MAX_WAIT_HOURS = 3`, `SEARCH_SECONDS = 8`; the sample data plans in
  under 10 s.
- Travel is `match.assignment.travel_minutes`. Times are IST, in whole minutes, never before
  `now`.
- Screens read through `store/queries.py`; stored names are drawn with `st.text` or tables.
- Tests run offline on temporary databases. Branch `feat/phase-3-routing`. Ask before
  committing.

## Review Focus

- Two planning runs at the same instant must not overwrite each other's times (Task 2).
- A planned match whose batch moves down loses its stops and frees the vehicle (Task 2).
- A receiver that has closed for today and opens tomorrow makes the delivery wait, not drop
  (Task 1).
- An accepted match whose deadline has passed is dropped, not left waiting (Tasks 1 and 2).
- A `now` with seconds never yields a stop in the past (Task 1).

---

### Task 1: The route planner

**Files:** Create `route/routing.py`. Modify `match/assignment.py` (rename `_suits` to
`suits`). Test `tests/test_routing.py`.

**Interfaces:**
- Consumes: `match.assignment.suits(vehicle, need) -> bool`, `travel_minutes`.
- Produces, in `route/routing.py`:
  - `Job(match_id, tier, need, kg, deadline, pickup, dropoff, opens, closes)`, places as
    `(lat, lon)`.
  - `FreeVehicle(id, use, insulated, kg, lat, lon, free_at)`.
  - `Trip(match_id, vehicle_id, pickup_at, deliver_at)`.
  - `Plan(trips: list[Trip], waiting: list[int], impossible: list[int])`.
  - `plan_routes(jobs, vehicles, now) -> Plan`.

**How:** A job no suitable vehicle could do alone, in any opening before its deadline, is
`impossible`. Drop-offs may only use openings that start within `MAX_WAIT_HOURS`; a job with no
such way waits. The solver gets one start node per vehicle, a shared free end node, a time
dimension (service plus travel, rounded up), a load dimension in 0.1 kg and an optional
pickup-and-delivery pair per job, with penalties that rank people, then kg, then driving. A job
the solver leaves out waits if a later opening could still serve it, else is `impossible`.

- [ ] Write failing tests: a delivery 1.08 km away from a van at the donor is picked up now and
  dropped 8 minutes later; compost needs a waste vehicle and perishable people food an
  insulated one; two 60 kg jobs in a 100 kg van never ride together and a 150 kg job is
  impossible; a deadline 5 minutes away or already past is impossible; opening at 14:00 is
  planned for 14:00 or later, at 16:00 waits, and closed until tomorrow waits; with room for
  one of two tight jobs the people job wins; a vehicle free in 60 minutes starts then; with
  `now` at 12:00:30 no stop is earlier than `now`.
- [ ] Run `uv run pytest -q tests/test_routing.py`. Expected: fails, `route.routing` missing.
- [ ] Implement, then run `uv run pytest -q`. Expected: all pass.

### Task 2: Planning from the store

**Files:** Create `route/runs.py`. Modify `store/db.py` (`matches.vehicle_id`, `pickup_at`,
`deliver_at`; `SCHEMA_VERSION = 3`), `store/queries.py` (`MATCHES` also gives
`vehicle_name`). Test `tests/test_route_runs.py`.

**Interfaces:**
- Consumes: Task 1; `match.runs.refresh(conn, now)`.
- Produces: `route.runs.plan_pickups(conn, now) -> Plan`.

**How:** One write transaction opened with `BEGIN IMMEDIATE`. Jobs are accepted matches with no
vehicle. A vehicle whose last accepted drop-off plus 5 minutes is ahead starts there then;
otherwise at its base now. Trips are saved on the match; impossible matches become `dropped`.

- [ ] Write failing tests: accepted matches get a vehicle and times while offered ones do not;
  a later run leaves them unchanged and starts the new pickup after the earlier drop-off plus
  service and travel; a match nothing can serve is dropped; a confirmed delivery, or a batch
  moved down, frees the vehicle; a run started while another is planning cannot write; the
  sample data, all offers accepted at 12:00, plans in under 10 s with every goal above holding.
- [ ] Run them. Expected: fail, `route.runs` missing.
- [ ] Implement, then run `uv run pytest -q`. Expected: all pass.

### Task 3: Screens

**Files:** Modify `ui/coordinator.py`, `ui/supplier.py`. Test `tests/test_app.py`.

**Interfaces:** Consumes `plan_pickups` and `queries.all_matches` rows with `vehicle_name`.

**How:** Routes tab: button `plan_routes` ("Plan routes"), a message with the planned, waiting
and dropped counts; per vehicle its name and a table (Time, Stop, Place, Food, Quantity,
Deliver by) of accepted, planned stops in time order; tables "Waiting for a route" and
"Dropped"; "Nothing accepted yet." when all three are empty. My donations: "Pickup HH:MM,
<vehicle>" per planned accepted match; "Pickup time: not planned yet." only on an open batch
with none.

- [ ] Write failing tests: the empty Routes tab says "Nothing accepted yet."; after one accepted
  match, `plan_routes` shows a pick up and a drop off, and the supplier sees the pickup time and
  vehicle name instead of "not planned yet".
- [ ] Implement, then run `uv run pytest -q`. Expected: all pass.

### Task 4: Try it and document it

- [ ] Walk post, match, accept, plan, confirm in the browser; look at the Routes tab at 1280 px
  and phone width.
- [ ] Review the diff (`ponytail-review`, security look at the new writes).
- [ ] Update `plan.md`, `README.md`, `design.md`, `requirement.md`, `skill.md`; `fixlog.md`
  for bugs fixed.
- [ ] Ask, then commit.
