# Fix log

Newest first. One entry per non-trivial bug, written right after the fix: the root cause, not
the symptom. Library quirks (PuLP, OR-Tools, Streamlit, CLIP, LLM output) go here so nobody
rediscovers them.

## Entry format

### YYYY-MM-DD: short title (who)
- **Symptom:** what was seen, and the steps
- **Root cause:** why it happened
- **Fix:** what changed (file or commit)
- **Verify:** the check that fails if it comes back

---

### 2026-11-30: OR-Tools read a crashing travel callback as zero time (Claude)
- **Symptom:** on the sample data every planned stop fell on the same minute and the solver
  reported a cost of 0, while small test cases looked right.
- **Root cause:** the Python transit callback raised for the routes' shared end node, which has
  no place. OR-Tools did not report the error and used 0.
- **Fix:** travel and load are passed as tables (`RegisterTransitMatrix`,
  `RegisterUnaryTransitVector` in `route/routing.py`), not Python callbacks.
- **Verify:** `tests/test_route_runs.py::test_the_sample_data_is_planned_within_every_rule_in_under_ten_seconds`

### 2026-11-30: stored names were drawn as Markdown (Claude)
- **Symptom:** a donor name holding Markdown showed bold text and links, and could load a
  remote image. Escaping it still left bare web addresses clickable.
- **Root cause:** `st.write`, `st.markdown` and `st.caption` render Markdown, and Streamlit
  links bare addresses in it.
- **Fix:** names are drawn with `st.text` (`ui/supplier.py`, `ui/receiver.py`).
- **Verify:** `tests/test_app.py::test_a_name_with_markdown_and_links_is_shown_as_typed`

### 2026-11-30: a delivered batch with a little left stayed open (Claude)
- **Symptom:** 10 kg of a 10.1 kg batch was received; the batch stayed open, then expired.
- **Root cause:** offers under half a meal are not made, but `done` still needed less than
  0.01 kg left.
- **Fix:** a batch is done when less than `MIN_OFFER_KG` is left (`store/actions.py`).
- **Verify:** `tests/test_actions.py::test_a_leftover_too_small_to_offer_still_finishes_the_batch`

### 2026-11-30: cutting a long donation list hid a live batch (Claude)
- **Symptom:** a donor with a long history could not see an open batch posted earlier.
- **Root cause:** the list was cut by posting order alone.
- **Fix:** open batches come first (`store/queries.py`).
- **Verify:** `tests/test_app.py::test_a_long_history_is_cut_to_twenty_without_hiding_a_live_batch`

### 2026-11-30: Streamlit cuts long metric values short (Claude)
- **Symptom:** a total showed as "1,234,568…" with four metrics in a row.
- **Root cause:** `st.metric` truncates a value wider than its column.
- **Fix:** two metrics per row (`ui/coordinator.py`).
- **Verify:** by eye at 1280 px and on a phone width; no test sees the width.

### 2026-11-30: matches of expired food blocked receivers and vehicles (Claude)
- **Symptom:** after a batch expired with an accepted match, new food was not offered to that
  receiver.
- **Root cause:** capacity counted every accepted match, even of food that can no longer
  arrive.
- **Fix:** only matches of open batches count as pending (`match/runs.py`).
- **Verify:** `tests/test_runs.py::test_food_that_missed_its_deadline_no_longer_takes_up_room`

### 2026-11-30: importing OR-Tools CP-SAT warns about "Bitwise inversion" (Claude)
- **Symptom:** the tests print `DeprecationWarning: Bitwise inversion '~' on bool`.
- **Root cause:** it is raised while `ortools.sat` is imported, which PuLP does. It is not
  from this project's code.
- **Fix:** none. It is left visible, so a filter cannot hide the same mistake in our code.
- **Verify:** `uv run python -W always -c "import pulp"` prints it.

### 2026-11-30: PuLP 4 ships no CBC solver and changed its API (Claude)
- **Symptom:** with PuLP 4.3.1, `prob.solve()` raises `PulpError: No solver available`,
  `pulp.LpVariable(..., cat=...)` raises `TypeError`, and `LpProblem` has no `status`.
- **Root cause:** the PuLP 4 package holds no CBC solver, and its interface differs from
  earlier versions. The solvers found here are `CPSAT` and `GLOP`, which come from OR-Tools.
- **Fix:** none in the code yet. In Phase 2, create variables with `prob.add_variable(...)`,
  solve with `prob.solve(pulp.getSolver("CPSAT"))` (`CPSAT` was probed with integer
  variables), and read the status from the object that `solve` returns.
- **Verify:** the Phase 2 matching test.
