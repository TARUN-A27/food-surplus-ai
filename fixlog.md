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
