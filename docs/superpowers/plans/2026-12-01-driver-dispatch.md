# NGO Drivers, Coordinator Selection and Driver Map Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The coordinator picks suppliers for an NGO's driver from a recommended plan, and the driver follows only those pickups on a map with directions.

**Architecture:** One new column says which NGO a vehicle belongs to; matching and planning compare a job's "pool" with a vehicle's owner. `route/runs.py` offers ranked options, a best plan and all-or-nothing acceptance on top of the existing OR-Tools planner. `route/roads.py` fetches the road line; Streamlit screens draw it with pydeck.

**Tech Stack:** Python 3.12, Streamlit 1.67, OR-Tools, pydeck, SQLite / Postgres (psycopg), OSRM demo server over urllib.

**Spec:** [docs/superpowers/specs/2026-12-01-driver-dispatch-design.md](../specs/2026-12-01-driver-dispatch-design.md)

## Global Constraints

- No API key, and no new package beyond the already-locked `cloud` extra.
- Tests run offline: no test reaches the road service or a database server.
- Every accepted pickup respects type, insulation, capacity, ownership, receiving hours and deadline.
- Acceptance is all or none. A planned time never moves.
- Stored names are drawn with `st.text` or table cells, never Markdown, HTML or widget labels.
- Road service: at least 1 s between requests, coordinates only, `FOOD_ROADS=off` disables it, timeout 4 s.
- Urgent means under 30 minutes to spare. The 3 best are urgent first, then fewest minutes to the supplier.
- Upgrading from schema 6 keeps every row. Nothing changes a hosted database without the user's yes.

## Review Focus

- Two coordinators accept the same pickup: the second is refused and nothing is half saved (Task 3).
- Time passes between ticking and Accept: the pickup that no longer fits is refused by name on screen, nothing saved (Tasks 3, 5).
- The road service is down, slow or answers rubbish: straight line, a caption, the screen still works (Task 4).
- A database with no NGO drivers behaves as before: shared vans serve everyone (Task 2).
- A name holding Markdown or HTML on the new coordinator and driver screens shows as typed (Tasks 5, 6).

---

### Task 1: Drivers belong to NGOs (data)

**Files:** Modify `store/db.py`, `data/make_synthetic.py`, `data/sample_vehicles.csv`, `store/manage.py`, `ui/admin.py`, `store/auth.py`; tests `test_db.py`, `test_make_synthetic.py`, `test_manage.py`, `test_auth.py`, fixtures that insert vehicles by position.

**Interfaces:** Produces `vehicles.receiver_id` (nullable), `SCHEMA_VERSION = 7`, `store.db.upgrade(conn) -> bool` (True when it changed something), `python -m store.db --upgrade`.

- [ ] Test: `upgrade` on a version-6 database keeps every row, adds an empty `receiver_id`, sets 7; a second call returns False; a version-5 database raises ValueError.
- [ ] Test: opening a version-6 database names the upgrade command; a newer version says to pull the latest code.
- [ ] Test: a waste vehicle cannot belong to an NGO (CHECK).
- [ ] Test: sample data has 28 vehicles; each of the 20 NGOs owns one insulated 120 kg food van at its place; ids 1 to 8 are shared and unchanged; the batches file is unchanged.
- [ ] Test: seeding turns an empty owner into NULL.
- [ ] Test: admin sets an NGO owner; refuses a non-NGO owner, an owner on a waste vehicle, a change while a delivery is planned; an NGO that owns a vehicle cannot be removed.
- [ ] Test: demo driver accounts act for NGO vehicles when there are any.
- [ ] Run each test and watch it fail, implement, run the suite green.

### Task 2: Matching respects ownership

**Files:** Modify `match/assignment.py`, `match/runs.py`; tests `test_assignment.py`, `test_runs.py`.

**Interfaces:** Produces `Vehicle(..., owner: int | None = None)`, `match.assignment.pool(receiver_id: int, owners: set[int]) -> int | None`, `plan_offers(..., committed: Mapping[tuple[int | None, str], float] | None)`.

- [ ] Tests: an NGO with its own van is offered food only that van can carry; another NGO's van never counts; an NGO without a van uses shared ones; a shelter never uses an NGO van; pending kg counts against the owner's vans only; one NGO's offers cannot exceed its own vans' capacity.
- [ ] Watch fail, implement, green.

### Task 3: Options, best plan and acceptance

**Files:** Modify `route/routing.py`, `route/runs.py`; tests `test_routing.py`, `test_route_runs.py` (replaces the `plan_pickups` tests), `test_tracking.py`, `test_cloud.py`.

**Interfaces:**
- `Job(..., pool: int | None = None)`, `FreeVehicle(..., owner: int | None = None)`
- `routing.alone(job, vehicle, now) -> Trip | None`, `routing.servable(job, vehicles, now) -> bool`
- `runs.Option(match_id: int, trip: Trip, drive_minutes: int, km: float, spare_minutes: int)`
- `runs.free_vehicle(conn, vehicle_id, now) -> FreeVehicle`
- `runs.options(conn, vehicle_id, now) -> list[Option]` (ranked)
- `runs.plan_for(conn, vehicle_id, match_ids, now) -> Plan`
- `runs.accept_pickups(conn, vehicle_id, match_ids, now) -> list[Trip]` (ValueError, nothing saved)
- `runs.undeliverable(conn, now) -> list[int]`, `runs.drop_undeliverable(conn, match_id, now) -> None`
- `plan_pickups` is removed.

- [ ] Tests: a job only goes to a vehicle whose owner equals its pool; `alone` times match the planner's for one job.
- [ ] Tests: options list only accepted, unassigned matches the vehicle may carry and deliver in time; ranked urgent first, then nearest.
- [ ] Tests: `accept_pickups` saves vehicle and times for all; refuses an empty list, an offered or already taken match, a set that cannot all fit, and saves nothing; two connections racing, one wins.
- [ ] Tests: a vehicle starts after its last planned stop, else at a fresh shared position, else at base; earlier times never move.
- [ ] Tests: undeliverable lists matches no vehicle of the pool can serve; dropping returns the food to matching; a deliverable one cannot be dropped.
- [ ] Watch fail, implement, green.

### Task 4: The road line

**Files:** Create `route/roads.py`, `tests/test_roads.py`.

**Interfaces:** `Road(line: tuple[tuple[float, float], ...] (lon, lat), km: float, minutes: float, legs: tuple[tuple[float, float], ...] (km, minutes))`; `road(points: Sequence[tuple[float, float]] (lat, lon), fetch: Callable[[str], dict] | None = None) -> Road | None`; `directions_url(lat: float, lon: float) -> str`.

- [ ] Tests: the URL has `lon,lat` pairs in order and nothing else; a good answer parses; `code` other than `Ok`, missing fields, non-numbers, out-of-range points, a timeout and bad JSON give None; fewer than 2 points give None; `FOOD_ROADS=off` never calls `fetch`; two calls wait at least 1 s apart; the directions URL is `https://www.google.com/maps/dir/?api=1&destination=<lat>,<lon>&travelmode=driving`.
- [ ] Watch fail, implement, green.

### Task 5: The coordinator's Routes tab

**Files:** Create `ui/maps.py`, `ui/dispatch.py`; modify `ui/coordinator.py`; tests `test_app.py`.

**Interfaces:** Consumes Task 3 and 4. Widget keys: `dispatch_driver`, `take_{vehicle}_{match}`, `use_best_{vehicle}`, `accept_pickups`, `drop_{match}`. `maps.route_map(start, stops, key)` draws start, numbered stops and the road or a straight line.

- [ ] Tests: waiting pickups are listed for the chosen driver with the 3 best marked and the best plan ticked; unticking changes the button's count; Accept saves them and they leave the list; a pickup that cannot be fitted is named and Accept is off; with nothing waiting the screen says pickups appear after the NGO accepts; Drop removes an undeliverable one; names with Markdown and HTML show as typed; the tab keeps one title.
- [ ] Watch fail, implement, green.

### Task 6: The Driver screen

**Files:** Modify `ui/driver.py`; tests `test_app.py`.

- [ ] Tests: the next stop shows name, distance and time, a Google Maps button to its place and **Picked up**; later stops follow with their own buttons; without a shared position the screen says the distance is from the vehicle's start; after pickup the drop-off becomes next; names show as typed; no stops says the coordinator sends pickups.
- [ ] Watch fail, implement, green.

### Task 7: Run it, document it, review it

**Files:** `requirement.md`, `design.md`, `plan.md`, `product.md`, `skill.md`, `README.md`.

- [ ] `uv sync --inexact --frozen --extra voice --extra photo --extra cloud` (psycopg 3.3.9, from PyPI).
- [ ] Back up `data/app.db`, load fresh sample data, and in the running app: match, accept as NGOs, choose on the coordinator screen, accept, drive and pick up. Check phone width.
- [ ] Update the documents.
- [ ] Review the diff for bugs, security and needless code; fix what matters, test first.
- [ ] Show the Supabase change and ask before running it.
