# Phase 4: Working Screens Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One batch goes from a supplier's post to a receiver's receipt in the app, and the
waste-avoided counter moves.

**Architecture:** Writes live in `store/actions.py`, reads in `store/queries.py`, totals in
`impact/counter.py`. The `ui` modules only draw and call these. Routing is Phase 3 and its tab
only says so.

**Tech Stack:** Streamlit 1.67, SQLite, pytest with Streamlit's `AppTest`.

**Spec:** [design.md](../../../design.md) (screens and look),
[requirement.md](../../../requirement.md) FR-1, FR-2, FR-6 to FR-13, FR-20, FR-24 to FR-27.

## Global Constraints

- No new dependencies. Parameterised SQL only. No HTML built from stored text.
- Quantities are stored in kg; food for people is entered and shown in meals.
- Ticks required to post or move: people, the safety tick (FR-8); animals, the feed check and
  packaging removed; compost, packaging removed (FR-27).
- Time chips: grey above 60 minutes, orange 30 to 60, red under 30.
- AI intake (photo, sentence) is not part of this phase and is not shown.
- Tests run offline against a temporary database. Ask before committing.
- Branch `feat/phase-4-screens`.

## Review Focus

- An offer that lapsed while the screen was open must be refused, not accepted (Task 1 test).
- A received quantity larger than offered must be refused, while meal rounding passes
  (Task 1 test).
- A database from an older version must explain how to rebuild it, not crash (Task 1 test).
- Posting without the ticks must name what is missing (Task 1 and 3 tests).
- A cooked time later than now means yesterday, not the future (Task 3 test).

---

### Task 1: Actions and rules

**Files:** Create `store/actions.py`. Modify `intake/feed_check.py`, `match/runs.py`,
`store/db.py`. Tests `tests/test_actions.py`, `tests/test_runs.py`.

**Interfaces:**
- Produces: `intake.feed_check.SAFE_ITEM`, `PACKAGING_ITEM`,
  `missing_ticks(tier, ticked) -> list[str]`.
- Produces: `match.runs.refresh(conn, now)` (lapse and expire) and
  `match.runs.open_batches(conn) -> list[Batch]`; `move_down` requires `missing_ticks`.
- Produces: `store.actions.post_batch(conn, *, donor_id, tier, category, diet, quantity_kg,
  cooked_at, storage, ticked, now) -> int`, `answer_offer(conn, match_id, accept, now)`,
  `confirm_received(conn, match_id, received_kg, now)`,
  `save_needs(conn, receiver_id, capacity_kg, opens, closes, accepts_diet)`. All raise
  `ValueError` with a message fit to show.
- Produces: `store.db.open_database(path, now) -> Connection` (creates and seeds a missing
  file; refuses an old schema); `matches.received_at`.

- [ ] Tests first, then code, then `uv run pytest -q`.

### Task 2: Views and counter

**Files:** Create `store/queries.py`, `impact/counter.py`. Test `tests/test_counter.py`.

**Interfaces:**
- Produces: `store.queries.donors(conn)`, `receivers(conn)`, `receiver(conn, id)`,
  `donor_batches(conn, donor_id)`, `matches_for_receiver(conn, receiver_id)`,
  `all_matches(conn)`, `confirmed_deliveries(conn)`, returning rows by name.
- Produces: `impact.counter.totals(conn) -> Totals(people_kg, animals_kg, compost_kg,
  deliveries)` with `total_kg` and `meals`.

- [ ] Tests first, then code, then `uv run pytest -q`.

### Task 3: Screens

**Files:** Modify `app.py`, `ui/supplier.py`, `ui/receiver.py`, `ui/coordinator.py`; create
`ui/common.py`. Tests `tests/test_app.py`.

**Interfaces:** `app.py` reads the database path from `FOOD_DB` (default `data/app.db`), calls
`refresh`, and calls `supplier.render(conn, donor_id, now)`, `receiver.render(conn,
receiver_id, now)` or `coordinator.render(conn, now)`.

- [ ] Tests first: the roles still show their tabs; posting without ticks names them; one batch
  goes post, match, accept, receive, and the counter shows it.
- [ ] Then code, then `uv run pytest -q`.

### Task 4: Try it and document it

- [ ] Walk the flow in the browser; stress the screens with extreme data (`break-ui`).
- [ ] Update `plan.md`, `README.md`, `skill.md`, `design.md` where behaviour differs.
- [ ] Ask, then commit.
