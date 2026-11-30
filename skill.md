# Food Surplus AI: working conventions

How to work on this project, session to session. A project habits doc, not a Claude Code
skill.

## Commands

**Planned:** none of these work until the Phase 0 scaffold exists. Delete this line when they
do.

```bash
uv sync                                  # install dependencies (Python 3.12)
uv run python data/make_synthetic.py     # rebuild the sample CSVs
uv run pytest                            # tests
uv run streamlit run app.py              # app
```

## Code

- Folder layout: the Architecture section of the
  [design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).
- Time is timezone-aware, in Asia/Kolkata. Durations are in minutes, distances in km.
- Food quantity has one canonical unit (open question in `plan.md`), converted in one
  function.
- Shelf-life values and emission factors carry a comment citing their source.
- Synthetic data uses a fixed seed, so every machine gets the same CSVs.
- OR-Tools solves run with a time limit: under 10 s on the sample set.
- Tests run offline with no API key. One small test per module.

## The loop

1. Take the next unticked task in `plan.md` and stay inside its phase.
2. Write the test, then the code.
3. Run the tests.
4. Tick the task in `plan.md`. After a bug fix, add the `fixlog.md` entry.
