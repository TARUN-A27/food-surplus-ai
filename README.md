# sur⁺

Surplus food redistribution matching: a social-impact project under MoFPI.

Food that would be thrown away (from kitchens, hotels, hostels, canteens and banquet halls)
is matched to NGOs, animal shelters and compost units before it spoils. The app plans each
NGO's driver pickups and drop-offs, and counts the waste avoided.

**Live demo:** https://sur-plus-three.vercel.app (sample data only, labelled synthetic on screen)

## What it does

- **Supplier:** post food by typing a message, uploading a photo, or saying it aloud (English,
  Tamil or Hindi). Each batch gets an expiry deadline from its food, tier and storage.
- **Coordinator:** run matching, choose each NGO driver's pickups from a suggested plan, see
  the best three options by time and distance, and accept them together.
- **Receiver:** accept or reject offers, then confirm how much arrived.
- **Driver:** see only the accepted pickups on a map, with directions and a **Picked up**
  button. A driver's location is shown only while it is fresh and accurate enough.
- **Admin:** manage donors, receivers, vehicles and accounts, with the database's own rules
  still applied.

Animal shelters and compost units are served by the shared vans; compost travels only in
waste vehicles.

## Run it on your computer

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
uv sync                          # install the app
uv run python -m store.db        # load the sample data into data/app.db
uv run streamlit run app.py      # open http://localhost:8501
```

The app works offline with no API key. Optional extras:

- `uv sync --extra photo` for photo suggestions (PyTorch and a model downloaded on first use)
- `uv sync --extra voice` for voice intake (a 1.6 GB model downloaded on first use)
- `uv sync --extra cloud` to use a Supabase Postgres database (set `FOOD_DB` in `.env`)

Run the tests with `uv run pytest`. More commands, including upgrading an older database and
running it on Supabase, are in [skill.md](skill.md).

## Built with

- Python 3.12
- Streamlit (the screens)
- PuLP (matching) and OR-Tools (pickup routes)
- SQLite by default, or Supabase Postgres
- Optional local models for text (Ollama), photos (CLIP) and voice (Whisper)

## Data and privacy

- All places, names, batches and accounts in the sample data are invented and labelled
  synthetic.
- Keys and database addresses live in `.env`, which git ignores. Nothing secret is in the code.
- Photos and voice recordings are read in memory and never saved. The voice log keeps the
  words heard, on this computer.

## Status

The whole flow works on sample data: post, match, accept, plan driver routes, deliver,
confirm, and count the waste avoided. Photo and voice intake need their optional extras.

Open items, the plan and the design decisions are in [plan.md](plan.md).

## Documents

- [requirement.md](requirement.md): what the app must do (the rules win over the other docs)
- [design.md](design.md): the screens
- [product.md](product.md): users, scope and non-goals
- [skill.md](skill.md): commands for running, testing and deploying
- [plan.md](plan.md): phases, status and open questions
- [fixlog.md](fixlog.md): bugs fixed and how to spot them again
- [docs/superpowers/specs](docs/superpowers/specs): design documents for each feature
