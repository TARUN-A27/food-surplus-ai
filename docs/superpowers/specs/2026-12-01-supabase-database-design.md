# Phase 8: the Supabase database (design)

**Status: built and run on the hosted database with a faked phone, 2026-12-01. The password
still has to be rotated, and the Receiver screen was not looked at there.**
Requirements: NFR-9 in [requirement.md](../../../requirement.md).

## Intent

Everything the app stores, including a driver's GPS position, sat in a SQLite file on one
computer, so a phone or a second laptop could not share it. The team's Supabase organisation
holds the data instead, in its own schema, and the app reaches it from anywhere.

## Decisions

| Question | Choice | Why |
|---|---|---|
| New project or reuse | Reuse `lore_mvp`, schema `sur` | The free plan allows 2 active projects and both are in use. The user chose this over upgrading. |
| What it holds | The whole database: donors, receivers, vehicles, batches, matches, vehicle positions | The user asked for everything together in a schema of its own. |
| Replace SQLite? | No: SQLite stays the default | The rules say the app runs with no key and the tests run offline. `FOOD_DB=postgresql://...` switches to Supabase. |
| How the app connects | A direct Postgres connection (psycopg) through the session pooler, as a login that can reach only the `sur` schema | The app's SQL, transactions and constraints carry over. The REST API would need a rewrite and cannot make a transaction. |

## How it works

- `store/cloud.py` wraps the Postgres connection so the code that already ran on SQLite runs
  unchanged: `?` marks become `%s`, `PRAGMA user_version` is a one-row `meta` table, `BEGIN
  IMMEDIATE` is an advisory lock, rows read by name or position, and a broken rule raises
  `sqlite3.IntegrityError` as before.
- The tables are the same ones. They are written for Postgres when created: `DOUBLE
  PRECISION` for `REAL`, identity ids, `COLLATE "C"` on text so ISO times sort as they do in
  SQLite, a regular expression for the `HH:MM` checks. Row-level security is switched on.
- `python -m store.db` loads the sample data into whatever `FOOD_DB` names, and replaces it.
- Optional tests in `tests/test_cloud.py` run on the schema `sur_test`, only when
  `FOOD_TEST_PG` is set.

## Safety

- The login `sur_app` has no password in any file in the repository. The address, with the
  password, lives in `.env`, which git ignores. A template is in `.env.example`.
- `sur_app` is an ordinary role. It cannot create roles, bypass row-level security or read or
  write any table of the Lore app (checked on 2026-12-01), and its search path holds only its
  own schema, so a query cannot reach another one by mistake.
- It can reach what every login on a Supabase project can: the two pg_net queue tables in the
  `net` schema (empty then), which Supabase grants to everyone. Closing that is a change to the
  Lore app's setup, so it was left alone.
- Nobody else, including the API roles `anon` and `authenticated`, may use the schemas `sur`
  and `sur_test`, and Supabase's API does not expose them.
- The connection is encrypted (`sslmode=require`).

## Limits

- The app still has no logins: anyone who can open it acts as anyone. Supabase holds the data,
  not the access rules.
- Driver locations, and the sample suppliers' and receivers' places, now leave the computer.
  They are synthetic; real data would need a decision first.
- The project is shared with the Lore MVP: its dashboard, backups, team access and free-plan
  limits are common to both. If Folio upgrades, move `sur` to a project of its own by changing
  `FOOD_DB`.
- Each screen opens a new connection and runs a handful of queries, so a screen is slower than
  on SQLite (about a second, from India to the Mumbai region). A connection pool would fix it.
- A query written for SQLite alone (a function SQLite has and Postgres lacks) fails only on
  Supabase. `skill.md` asks for a test on both.
