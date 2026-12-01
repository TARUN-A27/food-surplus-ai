# sur⁺: working conventions

How to work on this project, session to session. A project habits doc, not a Claude Code
skill.

## Commands

```bash
uv sync                                  # install dependencies (Python 3.12)
uv run python -m data.make_synthetic     # rewrite the sample CSVs
uv run python -m store.db                # rebuild data/app.db from the CSVs (replaces it)
uv run python -m store.db --upgrade      # bring data/app.db up to date, keeping its rows
uv run python -m store.db --ngo-drivers  # a sample van for each NGO without its own
uv run pytest                            # tests
uv run streamlit run app.py              # app
uv run python -m intake.score_messages   # score text intake on the sample messages
uv sync --extra photo                    # photo suggestions: PyTorch, then a model on first use
uv sync --extra voice                    # voice intake: the same packages, a 1.6 GB model on first use
uv run --extra photo python -m intake.measure_photos   # score data/photos/labels.csv
uv run --extra photo python -m intake.measure_photos --split test   # one half: tune on tune, report test
uv run python -m intake.review_labels    # data/photos/review.html: check the labels by eye, save fixes
uv run --extra photo python -m intake.train_photos data/photos_train/labels.csv --out intake/photo_head.json   # train the photo classifier
uv run --extra photo python -m intake.measure_photos data/photos_fresh/labels.csv --head intake/photo_head.json   # score it on photos it never saw
```

Plain `uv sync` removes the photo and voice packages again. The first photo and the first
recording download their models, so try one of each while online before showing the app
without internet.

Voice intake keeps a text log of what was heard and posted in `voice_log.jsonl` beside the
database (`data/`), ignored by git. Recordings are not saved.

The Driver and Coordinator maps ask the public OSRM server for the road line (coordinates only,
at most one request a second; its policy allows light non-commercial use) and draw straight
lines when it does not answer. `FOOD_ROADS=off` keeps the app from asking; the map background
still comes from the internet.

Driver GPS on a phone: a browser gives a page its location only over HTTPS (or on this
computer), and the app listens on this computer only. For a demo on a network you trust, make
a throwaway certificate and start the app on the network with it:

```powershell
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=sur" -keyout $env:TEMP\sur-key.pem -out $env:TEMP\sur-cert.pem
uv run streamlit run app.py --server.address 0.0.0.0 --server.sslCertFile $env:TEMP\sur-cert.pem --server.sslKeyFile $env:TEMP\sur-key.pem
```

Open `https://<this computer's address>:8501` on the phone, accept the certificate warning,
choose Driver, pick the vehicle and tap Start sharing. The app has no login, so anyone on
that network can open it and act as anyone: stop it afterwards. Keep the key outside the
repository. (`openssl` comes with Git for Windows, in `Git\usr\bin`.) The HTTPS start was
checked on this computer; a phone was not tried.

Supabase (optional): keep the database in Supabase instead of on this computer. Copy
`.env.example` to `.env` (git ignores it), fill in the password of the `sur_app` login, then:

```powershell
uv sync --inexact --extra cloud                                  # --inexact keeps the photo and voice packages
uv run --extra cloud --env-file .env python -m store.db --upgrade --ngo-drivers   # an older sur schema: keeps its rows, adds NGO drivers
uv run --extra cloud --env-file .env python -m store.db          # load the sample data into the sur schema (replaces it)
uv run --extra cloud --env-file .env streamlit run app.py
uv run --extra cloud --env-file .env pytest tests/test_cloud.py   # live checks in the schema sur_test, about 3 minutes
```

Run only `tests/test_cloud.py` with `--env-file`: it sets `FOOD_DB`, which the other tests must not see.
The same live tests run on any Postgres: set `FOOD_TEST_PG` to a local one that has a schema
`sur_test`.
Code older than the database calls it "an older version" and offers a rebuild, which replaces
everything: everyone who shares the database pulls the latest code before running it.

Logins and hosting: the hosted app signs people in (`FOOD_AUTH=on`; the local demo stays open).
`python -m store.db` replaces the data and every account, so make the accounts after it:

```powershell
uv run --extra cloud --env-file .env python -m store.auth   # 2 demo accounts per role; passwords saved to demo-logins.txt
$env:FOOD_AUTH = "on"; uv run --extra cloud --env-file .env streamlit run app.py   # try the sign-in page here
docker build -t sur-plus .                                  # the image a host runs
docker run --rm -p 8501:8501 -e FOOD_DB="<the address from .env>" sur-plus
```

Vercel cannot run Streamlit, so go live on a Docker host. Rotate the `sur_app` password first
and give the host only the new address, as its `FOOD_DB` setting. Never put it in the repository.

- Render: New, Blueprint, pick the repository (the GitHub owner must allow Render to see it).
  Render reads `render.yaml` and asks for `FOOD_DB`. The free plan sleeps when idle.
- Railway: `railway login`, `railway init`, `railway variables set FOOD_DB=<address>`,
  `railway up` (it builds the `Dockerfile` from this folder), then `railway domain`.

Open the https address and sign in with a line from `demo-logins.txt`. The `admin1` and
`admin2` logins open the Admin screen, which can change and delete everything the app holds:
give them only to people who may.

Without `FOOD_DB` everything stays in SQLite on this computer, and the other tests never
touch Supabase. The address, password included, belongs only in `.env`.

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
- The app opens `data/app.db`, or what `FOOD_DB` names: a file, or a `postgresql://` address
  for Supabase. It creates a missing one from the sample CSVs. `python -m store.db` rebuilds
  the same target and replaces its data.
- `store/cloud.py` lets Postgres answer the calls the app makes on SQLite, so keep SQL plain:
  `?` marks, no SQLite-only functions, and test a new query on both.
- Shelf-life values and emission factors carry a comment citing their source.
- Synthetic data uses a fixed seed, so every machine gets the same CSVs.
- OR-Tools solves run with a time limit: under 10 s on the sample set.
- Tests run offline with no API key and never call a real model. One small test per module.

## The loop

1. Take the next unticked task in `plan.md` and stay inside its phase.
2. Write the test, then the code.
3. Run the tests.
4. Tick the task in `plan.md`. After a bug fix, add the `fixlog.md` entry.
