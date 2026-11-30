# Phase 9: hosting and logins (design)

**Status: built; the container was run on this computer against Supabase and signed in to.
Not yet live: it needs an account on the host. 2026-12-01.**
Requirements: FR-33, NFR-10 in [requirement.md](../../../requirement.md).

## Intent

Put sur⁺ on the internet so people can open it from a phone or another computer. Until now it
listened on localhost only, because it has no login: anyone who reached it could act as
anyone. A public address needs a login first.

## Decisions

| Question | Choice | Why |
|---|---|---|
| Vercel? | No | sur⁺ is a Streamlit server. It needs a connection that stays open, and Vercel only runs short serverless functions. A rewrite of every screen for Vercel was the other way, and was not chosen. |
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
- A session ends when the browser tab is reloaded: the person signs in again.
