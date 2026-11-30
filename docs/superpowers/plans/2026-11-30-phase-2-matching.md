# Phase 2: Matching Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One call offers open batches to receivers under every rule, and expired food can move
down a tier.

**Architecture:** `match/assignment.py` is pure: feasibility rules and a PuLP model solved
with OR-Tools' GLOP, in three stages. `match/runs.py` reads and writes the SQLite store around
it.

**Tech Stack:** Python 3.12, PuLP 4 (see `fixlog.md`), SQLite, pytest.

**Spec:** [requirement.md](../../../requirement.md) FR-12, FR-14 to FR-17, FR-26, with the
[design doc](../specs/2026-11-30-food-surplus-matching-design.md).

## Global Constraints

- No new dependencies.
- Receiver type must match the batch tier: people to `ngo`, animals to `animal_shelter`,
  compost to `compost_unit`. A `veg_only` receiver gets only `veg` food.
- Vehicles: compost needs a `waste` vehicle; perishable food for people needs an insulated
  `food` vehicle; everything else a `food` vehicle. Pending offers use up capacity.
- Arrival is at the earliest moment a suitable vehicle can pick up and drive there at 25 km/h
  (straight-line distance), waiting for the receiver to open if needed, no later than the
  deadline.
- Stages: most food to people, then most food overall, then shortest travel. *(People first is
  proposed.)*
- Unanswered offers lapse after 15 minutes *(proposed)*.
- A receiver that rejected, let lapse or dropped a batch is not offered it again.
- Tests run offline. Ask before committing. Branch `feat/phase-2-matching`.

## Review Focus

- Running twice in a row must not offer the same food twice (Task 2 test).
- A receiver that opens tomorrow must still get long-life food (Task 1 test).
- Capacity must count what is already offered or accepted (Task 2 test).
- Food too old for the next tier must not move down (Task 2 test).
- A batch that expired between runs must be treated as expired when moved (Task 2 test).

---

### Task 1: Rules and model

**Files:** Create `match/assignment.py`. Test `tests/test_assignment.py`.

**Interfaces:**
- Consumes: `intake.shelf_life.PERISHABLE`, `intake.units.IST`.
- Produces: frozen dataclasses `Batch(id, tier, category, diet, kg, deadline, lat, lon,
  excluded=frozenset())`, `Receiver(id, type, kg, opens, closes, accepts_diet, lat, lon)`,
  `Vehicle(use, insulated, kg, lat, lon)`, `Offer(batch_id, receiver_id, kg, travel_minutes,
  arrives)`; `RECEIVER_FOR_TIER`; `vehicle_need(tier, category) -> "insulated" | "food" |
  "waste"`; `travel_minutes(lat1, lon1, lat2, lon2) -> float`; and
  `plan_offers(batches, receivers, vehicles, now, committed=None) -> list[Offer]`, where `kg`
  means what is still free and `committed` is kg already pending per vehicle need.

- [ ] **Step 1: Tests** through `plan_offers`, one behaviour each: veg-only gets no non-veg; a
  20 kg batch splits over two 15 kg receivers; no offer when closed until after the deadline;
  a long-life batch waits for a morning opening; too far to arrive in time; perishable people
  food refused without an insulated van; compost only with a waste vehicle; people before
  animals when vans are full; nearer receiver preferred; most food wins over short travel; an
  excluded receiver is skipped; committed kg shrinks the fleet; 25 km at 25 km/h is 60
  minutes.
- [ ] **Step 2: Run** `uv run pytest tests/test_assignment.py -q`. Expected: collection error.
- [ ] **Step 3: Write `match/assignment.py`.**
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.

### Task 2: Match runs and moving down

**Files:** Create `match/runs.py`. Modify `store/db.py` (`matches.offered_at`,
`create_schema(conn)`). Test `tests/test_runs.py`.

**Interfaces:**
- Consumes: Task 1; `store.db`; `intake.feed_check.missing_items`; `intake.shelf_life`.
- Produces: `match.runs.run_matching(conn, now) -> list[Offer]` (in one transaction: lapse
  old offers, expire batches past their deadline, plan, insert `offered` matches) and
  `move_down(conn, batch_id, tier, ticked, now) -> None`, which raises `ValueError` unless the
  batch is expired, the tier is lower, the feed check passes for animals and the new deadline
  is still ahead. Accepted matches of the old tier become `dropped`.

- [ ] **Step 1: Tests:** a second run offers nothing new; a rejected batch goes to another
  receiver; an offer unanswered for 16 minutes lapses and is re-offered elsewhere; capacity
  counts pending offers; an expired batch moves to animals with the feed check and is then
  offered; a missing feed item, an upward move, a fresh batch and food too old are refused; on
  the sample data every offer meets all the rules, checked independently, with offers in all
  three tiers.
- [ ] **Step 2: Run** `uv run pytest tests/test_runs.py -q`. Expected: collection error.
- [ ] **Step 3: Write `match/runs.py`** and the schema change.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Update** `plan.md`, `requirement.md` (match fields) and `skill.md`.
- [ ] **Step 6: Ask, then commit.**
