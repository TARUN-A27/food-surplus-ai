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

Everything on this computer, in one go: `.\run-local.ps1` (or the Desktop shortcut `sur+ (this PC)`)
starts the app on http://localhost:8501 with the SQLite database (`data/app.db`, made on the first
run and upgraded when the code moves on), the photo model (CLIP), the voice model (Whisper) and
the text model (Ollama: `qwen3:4b-instruct-2507-q4_K_M` if it is installed, else any model that
is, such as `llama3.1:8b`; with none, the word rules). It always runs the offline demo: it clears
`FOOD_DB`, `FOOD_AUTH` and `FOOD_MODEL_URL`, so there is no sign-in and nothing goes to Supabase or
a model server. The models load in the background once the first page opens
(`FOOD_WARM_MODELS=1`), so the first photo or recording is quick after about two minutes, and
Ollama is told to keep the text model for half an hour. Options: `-Phone` (shortcut `sur+ (phone
too)`) also serves https on the Wi-Fi address for a driver's phone GPS, with a certificate made in
`%USERPROFILE%\.sur-plus-https` for localhost and the current address (it is remade when the
address changes); `-Rebuild` replaces `data/app.db` with fresh sample data; `-Port 8502`. Only the
map background and the road line need the internet.

Driver GPS on a phone by hand: a browser gives a page its location only over HTTPS (or on this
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

Go live on Vercel or on a Docker host. Either way, rotate the `sur_app` password first and give
the host only the new address, as its `FOOD_DB` setting. Never put it in the repository.

- Vercel (it runs Streamlit as a Python function now: `serve.py`, `vercel.json`, and
  `[tool.vercel]` in `pyproject.toml`; it ran in the `bom1` region, beside Supabase):
  `npx vercel login` (approve the link it prints), `npx vercel link --yes --project sur-plus`,
  then each setting once with `npx vercel env add NAME production` (the value on stdin):
  `FOOD_DB` and `STREAMLIT_SERVER_COOKIE_SECRET` with `--sensitive`, and plain
  `FOOD_AUTH=on`, `FOOD_TEXT_MODEL=off`, `STREAMLIT_BROWSER_GATHER_USAGE_STATS=false`,
  `STREAMLIT_SERVER_FILE_WATCHER_TYPE=none`. Make the secret with
  `python -c "import secrets; print(secrets.token_urlsafe(32))"`; every copy of the app must
  share it, and it signs the stay-signed-in cookie. Then `npx vercel deploy --prod --yes`
  uploads this folder (`.vercelignore` keeps `.env`, `demo-logins.txt` and the databases out).
  Read what it logged with `npx vercel logs --since 20m` (`logs function-invocations` for
  starts and durations; older than 30 minutes needs a paid add-on).
- What Vercel changes: it cuts every connection after 5 minutes on the free plan, and the
  browser's next connection may reach another copy of the app, so a cookie (12 hours, signed,
  `store/auth.py`) keeps the person signed in; without the secret they sign in again. Anything
  held in one copy's memory is lost between copies, which is why the Admin CSV is built in the
  browser. Photo suggestions and voice need PyTorch, which does not fit the 500 MB function
  limit: they say so. WebSockets for Python functions were a public beta in 2026.
- Photo and voice on Vercel need the model server (`modelserver/`): Vercel cannot hold PyTorch
  or the two models (CLIP about 0.6 GB, Whisper about 1.6 GB). It runs the same code as the
  app, behind `Authorization: Bearer <secret>`, and saves nothing. Steps:
  1. `python -m modelserver.build_space ../sur-model-space` makes the folder to host.
  2. On https://huggingface.co make a Space (SDK: Docker, free CPU, 16 GB), then in its
     Settings, Secrets, add `MODEL_SERVER_TOKEN` (a long secret:
     `python -c "import secrets; print(secrets.token_urlsafe(32))"`). Push the folder to the
     Space's git address (`git init`, `git add .`, `git commit`, `git remote add space <address>`,
     `git push space HEAD:main`); it builds the image and fetches both models, which takes
     several minutes. `<address>/health` shows `{"photo":"ready","voice":"ready"}` when done.
  3. On Vercel add `FOOD_MODEL_URL` (the Space's `https://<owner>-<space>.hf.space`) and
     `FOOD_MODEL_TOKEN` (the same secret, `--sensitive`), then `npx vercel deploy --prod --yes`.
  The app then picks photos in the page (a file uploader loses its file between Vercel's copies
  of the app) and shrinks them first, so Vercel's 4.5 MB request limit does not matter.
  Limits: on the free CPU a recording takes about 20 to 60 seconds, a free Space sleeps when
  idle (the first request after waking fails with "could not load"; try again in a minute), and
  typed messages are still read by the word rules (no Ollama there). Any Docker host with about
  6 GB of memory can run the same folder. Try the server on this computer first:
  `MODEL_SERVER_TOKEN=abc uvicorn modelserver.server:app --port 8701`, then run the app with
  `FOOD_MODEL_URL=http://127.0.0.1:8701 FOOD_MODEL_TOKEN=abc` (plain http is allowed only here).
- The model server on your own PC instead (no hosting account; for a demo): `modelserver/.env`
  holds its secret (git ignores it; `MODEL_SERVER_TOKEN`). In one window, from the project
  folder, start it on this computer only:
  `uv run --frozen --extra photo --extra voice --env-file modelserver/.env python -m uvicorn modelserver.server:app --host 127.0.0.1 --port 8701`
  (the first start fetches the voice model, 1.6 GB; `http://127.0.0.1:8701/health` says when
  both are `ready`). In a second window open a tunnel so Vercel can reach it:
  `ssh -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -R 80:127.0.0.1:8701 nokey@localhost.run`
  (Windows has `ssh`; it prints an `https://...` address). Set that address as `FOOD_MODEL_URL`
  and the value of `MODEL_SERVER_TOKEN` as `FOOD_MODEL_TOKEN` (`--sensitive`) on Vercel with
  `npx vercel env add ... production` (paste when asked), then `npx vercel deploy --prod --yes`.
  Limits: the PC must stay on, awake and online; a free tunnel gets a new address each time it
  starts, so every restart means setting `FOOD_MODEL_URL` again and redeploying; the tunnel
  company relays the traffic (the https ends at its servers), so use it for a demo. For one
  address that never changes, use a free ngrok account's static domain, or a Space above.
  Seen on 2026-12-01: the first free address dropped after about 25 minutes (it then answers
  "no tunnel" with a 502) and localhost.run slowed requests ("the free tier is busy"); the
  PC's own connection gave 60 to 170 KB/s from Hugging Face, so the 1.6 GB voice model would
  take hours. A host in a data centre (a Space) does not have either problem.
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
