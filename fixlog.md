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

### 2026-11-30: PuLP 4 ships no CBC solver and changed its API (Claude)
- **Symptom:** with PuLP 4.3.1, `prob.solve()` raises `PulpError: No solver available`,
  `pulp.LpVariable(..., cat=...)` raises `TypeError`, and `LpProblem` has no `status`.
- **Root cause:** the PuLP 4 package holds no CBC solver, and its interface differs from
  earlier versions. The solvers found here are `CPSAT` and `GLOP`, which come from OR-Tools.
- **Fix:** none in the code yet. In Phase 2, create variables with `prob.add_variable(...)`,
  solve with `prob.solve(pulp.getSolver("CPSAT"))` (`CPSAT` was probed with integer
  variables), and read the status from the object that `solve` returns.
- **Verify:** the Phase 2 matching test.
