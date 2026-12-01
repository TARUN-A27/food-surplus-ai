# Phase 9: hosting and logins (design)

**Status: built. Live on Vercel since 2026-12-01 (https://sur-plus-three.vercel.app); the
container was also run on this computer against Supabase. Not set up on a Docker host. The
signed-in screens were not yet checked on the live address after the fixes below.**
Requirements: FR-33, NFR-10 in [requirement.md](../../../requirement.md).

## Intent

Put sur⁺ on the internet so people can open it from a phone or another computer. Until now it
listened on localhost only, because it has no login: anyone who reached it could act as
anyone. A public address needs a login first.

## Decisions

| Question | Choice | Why |
|---|---|---|
| Vercel? | Yes, since 2026-12-01 (this row first said no, from out-of-date knowledge) | Vercel now runs Python WebSockets (beta), so Streamlit runs as a function: `serve.py`, `vercel.json`, `[tool.vercel]` in `pyproject.toml`. Limits: the free plan cuts a connection every 5 minutes and the next may reach another copy (a signed cookie keeps people signed in), no photo or voice (no PyTorch), nothing held in one copy's memory is shared. Steps and settings are in `skill.md`. The Docker route below still works. |
| Where | A Docker host, Render or Railway | Runs the app as it is. The `Dockerfile` is host-neutral; `render.yaml` is a Render blueprint. |
| Who may open it | Sign in with a demo account | The user asked for 2 demo credentials for every role, saved, behind a login page. |
| Logins always? | No: `FOOD_AUTH=on` turns them on | The local demo, and the tests, stay open and offline. The `Dockerfile` sets it on, so the hosted app cannot start without it. |

## How it works

- `FOOD_AUTH=on`: the first screen is a sign-in page and nothing else. The role menu and the
  pickers are gone: an account has one role and acts for one donor, receiver or vehicle (a
  coordinator for no one), and sees only that screen. A **Sign out** button ends the session.
- `users` table (schema 5): username, role, what it acts for, a salted scrypt hash and a
  failed-try count. `store/auth.py` hashes, checks and locks.
- `python -m store.auth` replaces every account with 10 new ones: `supplier1`, `supplier2`,
  `receiver1`, `receiver2`, `driver1`, `driver2`, `coordinator1`, `coordinator2`, `admin1`,
  `admin2` (the [Admin panel](2026-12-01-admin-panel-design.md)). Their
  passwords, like `abcd-efgh-jkmn`, are made at that moment and saved to `demo-logins.txt`,
  which git and the Docker image leave out.
- The session keeps only the username. The role and the party are read from the database on
  every run, so a deleted or rebuilt account stops working at once.
- The image has the Supabase driver, not PyTorch or Ollama. Photos therefore say the photo
  packages are off, and a typed message is read by the word rules alone. It runs as a normal
  user, and the database address comes from the host's `FOOD_DB` setting.

## On Vercel

- `serve.py` hands the app to Vercel's Python runtime as an ASGI app (`streamlit.starlette.App`).
  `pyproject.toml` names it, and `vercel.json` sets the `bom1` region (beside Supabase) and a
  300 s limit. The bundle is about 443 MB, under the 500 MB limit, which is why PyTorch is left out.
- Settings on the project (production): `FOOD_DB` and `STREAMLIT_SERVER_COOKIE_SECRET` (sensitive),
  `FOOD_AUTH=on`, `FOOD_TEXT_MODEL=off`, `STREAMLIT_BROWSER_GATHER_USAGE_STATS=false`,
  `STREAMLIT_SERVER_FILE_WATCHER_TYPE=none`.
- The free plan cuts a connection after 5 minutes, and the next one may reach another copy of the
  app, with none of the first copy's memory. So the sign-in is also a signed cookie (12 hours,
  `store/auth.py`, made with the shared secret); the Admin CSV is built in the browser; and
  `serve.py` makes `/tmp` the home folder, because Streamlit fails at every session start when it
  cannot write one (the page then never learns its session id and every reconnect signs out).
- A page run no longer locks the `meta` table when it connects. Before, one slow run held up the
  next 15 seconds of everyone's.
- Photo suggestions and voice do not run there: they run on the model server below. WebSockets
  for Python functions are a beta.
- A file uploader loses its file between Vercel's copies of the app (the upload is kept in the
  memory of the copy that got it, and the page may run on another), and a request over 4.5 MB
  is refused. With a model server set, the photo is picked by a small component that shrinks it
  in the browser (the model looks at 224 pixels) and sends it over the page's own connection.

## The model server

- `modelserver/server.py` is a small web service holding CLIP (photos) and Whisper (voice). The
  app calls it through `intake/model_client.py` when `FOOD_MODEL_URL` is set; with it unset
  nothing changes and the models load in the app as before.
- `POST /photo` takes a photo and the phrases to score it against and returns one score each;
  `POST /voice` takes 16 kHz 16-bit sound and a language and returns the words. `GET /health`
  says whether each model is loading, ready or failed.
- Every request but `/health` needs `Authorization: Bearer <secret>`, compared in constant
  time. A server with no secret answers 503 to everything. The app refuses a model server that
  is not https (plain http only to this computer). The body is read, up to 20 MB, before any
  answer, so a wrong secret shows as 401 rather than a broken connection.
- Nothing is saved: a photo or recording is read in memory. The app's silence check runs before
  anything is sent, so silence never leaves the app.
- `python -m modelserver.build_space <folder>` assembles what a host needs (Dockerfile, the
  README Hugging Face reads, the server and the few modules it imports); a test proves the folder
  runs alone. The Dockerfile fetches both models while the image is built.
- Limits: the free CPU is slow for Whisper, a free Space sleeps when idle, and there is no rate
  limit beyond the secret. NFR-5 was reworded: photos and recordings go only to machines we run.

## Safety

- Passwords are stored as salted scrypt hashes and compared in constant time. A wrong name
  takes as long as a wrong password, and both give the same answer.
- Five wrong passwords in a row lock that account for 5 minutes, even for the right password.
  A wrong name locks nothing.
- With no accounts, or no `FOOD_DB`, the sign-in page cannot be passed: it fails closed.
- Hosts give an https address, which browsers need before a phone shares its GPS.
- `.env`, `demo-logins.txt` and the sample database are kept out of the image.

## Limits

- The demo passwords are shared secrets for a demo on synthetic data, not real accounts. There
  is no sign-up, password change or reset.
- The checks that an account acts only for its own party live in what each screen shows, not
  in `store/actions.py`, which trusts the ids it is given.
- The app and the data are still shared with the Lore MVP's Supabase project (see the
  [Supabase design](2026-12-01-supabase-database-design.md)).
- Render's free plan sleeps after 15 minutes idle (the first page then takes about a minute)
  and has 512 MB of memory. Streamlit with OR-Tools should fit; it was not run there.
- With no session secret, a session ends when the tab is reloaded or the connection is cut: the
  person signs in again. With one, a signed 12-hour cookie signs the browser back in. It is
  not HttpOnly (the browser sets it), and signing out clears it in that browser only: a copy
  of the cookie elsewhere works until it expires or the password changes.
