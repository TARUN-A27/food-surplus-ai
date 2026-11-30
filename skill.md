# Food Surplus AI: working conventions

How to work on this project, session to session. A project habits doc, not a Claude Code
skill.

## Commands

```bash
uv sync                                  # install dependencies (Python 3.12)
uv run python -m data.make_synthetic     # rewrite the sample CSVs
uv run python -m store.db                # rebuild data/app.db from the CSVs (replaces it)
uv run pytest                            # tests
uv run streamlit run app.py              # app
```

## Code

- Folder layout: the Architecture section of the
  [design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).
- Time is timezone-aware, in India Standard Time (`intake.units.IST`). Durations are in
  minutes, distances in km.
- Quantities are stored in kg. Convert meals with `intake/units.py`.
- Shelf-life values and emission factors carry a comment citing their source.
- Synthetic data uses a fixed seed, so every machine gets the same CSVs.
- OR-Tools solves run with a time limit: under 10 s on the sample set.
- Tests run offline with no API key. One small test per module.

## The loop

1. Take the next unticked task in `plan.md` and stay inside its phase.
2. Write the test, then the code.
3. Run the tests.
4. Tick the task in `plan.md`. After a bug fix, add the `fixlog.md` entry.
