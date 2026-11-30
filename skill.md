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
uv run python -m intake.score_messages   # score text intake on the sample messages
uv sync --extra photo                    # photo suggestions: PyTorch, then a model on first use
uv run --extra photo python -m intake.measure_photos   # score data/photos/labels.csv
uv run --extra photo python -m intake.measure_photos --split test   # one half: tune on tune, report test
uv run python -m intake.review_labels    # data/photos/review.html: check the labels by eye, save fixes
uv run --extra photo python -m intake.train_photos data/photos_train/labels.csv --out intake/photo_head.json   # train the photo classifier
uv run --extra photo python -m intake.measure_photos data/photos_fresh/labels.csv --head intake/photo_head.json   # score it on photos it never saw
```

Plain `uv sync` removes the photo packages again. The first photo downloads the model, so add
one while online before showing the app without internet.

Text intake uses Ollama on this computer, if it is there:
`ollama pull qwen3:4b-instruct-2507-q4_K_M` once. `FOOD_TEXT_MODEL` names another model, or
`off` for the word rules alone.

## Code

- Folder layout: the Architecture section of the
  [design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).
- Time is timezone-aware, in India Standard Time (`intake.units.IST`). Durations are in
  minutes, distances in km.
- Quantities are stored in kg. Convert meals with `intake/units.py`.
- Screens write through `store/actions.py`, `match/runs.py` and `route/runs.py`, and read
  through `store/queries.py`; `ui/` only draws. A refused action raises a `ValueError` worded
  for the person.
- Show stored names with `st.text` or a table, so they are never read as Markdown or links.
  Show amounts with `ui.common.quantity`.
- The app opens `data/app.db`, or the file named in `FOOD_DB`, and creates a missing one from
  the sample CSVs. `python -m store.db` rebuilds only `data/app.db`.
- Shelf-life values and emission factors carry a comment citing their source.
- Synthetic data uses a fixed seed, so every machine gets the same CSVs.
- OR-Tools solves run with a time limit: under 10 s on the sample set.
- Tests run offline with no API key and never call a real model. One small test per module.

## The loop

1. Take the next unticked task in `plan.md` and stay inside its phase.
2. Write the test, then the code.
3. Run the tests.
4. Tick the task in `plan.md`. After a bug fix, add the `fixlog.md` entry.
