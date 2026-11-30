# Requirements: Food Surplus AI

What the first build must do. Why and for whom: [product.md](product.md). Screens:
[design.md](design.md). How it is built: the
[design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).

**Status: draft, not yet approved.** Items marked *(proposed)* are suggestions that nobody has
agreed to yet.

## 1. Problem

Cooked food keeps for only a few hours. Donors and NGOs coordinate by phone and chat, so
surplus often spoils before anyone collects it. The brief asks for matching under shelf-life,
quantity, distance and time windows, pickup routes, and a waste-avoided counter.

## 2. Scope

One Streamlit app with Supplier, NGO and Coordinator interfaces, on synthetic data, with a
SQLite database. Non-goals are in [product.md](product.md).

## 3. Terms

| Term | Meaning |
|---|---|
| Donor | Posts surplus food. Shown as "Supplier" on screen |
| NGO | Receives food: a shelter or community kitchen |
| Batch | One donor's surplus of one category and one diet, cooked at one time |
| Expiry deadline | Latest time a batch should reach an NGO, from the shelf-life table |
| Match | Part or all of one batch, offered to one NGO |
| Route | One vehicle's pickups and drop-offs, in order |

- **Batch status:** `open`, then `done` (all of it received) or `expired` (the deadline passed
  with food undelivered).
- **Match status:** `offered`, then `accepted`, `rejected` or `lapsed` (no answer in time). An
  accepted match ends `received` or `dropped` (it cannot arrive before the deadline).

## 4. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Pick a role (Supplier, NGO or Coordinator), then which donor or NGO. No login | Must |
| FR-2 | A donor posts a batch: category, diet, quantity, cooked time and storage (room temperature or chilled; storage is *(proposed)*) | Must |
| FR-3 | A typed sentence fills the batch form (AI text intake), with a regex fallback when no API key is set | Must |
| FR-4 | A photo suggests category and diet, with a confidence score (AI photo intake) | Must |
| FR-5 | A low-confidence suggestion is marked and left for the person to choose | Must |
| FR-6 | The expiry deadline is shown before the donor confirms | Must |
| FR-7 | Only batches the donor has confirmed enter matching | Must |
| FR-8 | Confirming needs a tick that the food is untouched and safe to eat *(proposed)* | Should |
| FR-9 | A donor sees their batches with status and pickup time | Must |
| FR-10 | An NGO sets its capacity, diet accepted (veg only, or any) and receiving hours | Must |
| FR-11 | An NGO sees each offer: donor, food, quantity, deadline and estimated travel time | Must |
| FR-12 | An NGO accepts or rejects each offer. An unanswered offer lapses (time limit open) | Must |
| FR-13 | An NGO confirms the quantity received, which may differ from the quantity offered | Must |
| FR-14 | The coordinator runs matching. Every match fits the NGO's capacity, diet and receiving hours, uses a suitable vehicle (insulated for perishables) and can arrive before the deadline | Must |
| FR-15 | Matching may split a batch across NGOs | Must |
| FR-16 | Matching delivers as much food as it can, then prefers shorter distances *(proposed)* | Must |
| FR-17 | Food from rejected, lapsed and dropped matches returns to the batch for the next run | Must |
| FR-18 | The coordinator plans pickup-and-delivery routes for accepted matches, within vehicle capacity and deadlines | Must |
| FR-19 | An accepted match that no route can serve in time is shown to the coordinator and marked `dropped` *(proposed)* | Should |
| FR-20 | A waste-avoided counter adds up received quantity in kg and meals, and CO2e only with a cited factor | Must |
| FR-21 | The coordinator sees why an open batch has no match *(proposed)* | Could |
| FR-22 | A map on the Routes screen *(proposed)* | Could |
| FR-23 | The database is seeded from synthetic CSV files (about 30 donors, 20 NGOs, 8 vehicles). Bad rows are rejected with a clear message | Must |

## 5. Data

| Record | Fields |
|---|---|
| Donor | name, location |
| NGO | name, location, capacity, diet accepted, receiving hours |
| Vehicle | capacity, insulated or not, start location *(proposed)* |
| Batch | donor, category, diet, quantity, cooked time, storage, expiry deadline, status |
| Match | batch, NGO, quantity, status, received quantity |

The main quantity unit (meals or kg) is an open question.

## 6. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-1 | Runs end to end with no API key |
| NFR-2 | Free tools only: Python, PuLP, OR-Tools, Streamlit, SQLite |
| NFR-3 | Routes solve in under 10 s on the sample data |
| NFR-4 | Tests run offline |
| NFR-5 | Photos are of food only and stay on the local machine |
| NFR-6 | API keys come from environment variables and are never committed |
| NFR-7 | Synthetic data and AI suggestions are labelled as such on screen |

## 7. Success criteria

- The demo runs end to end on the sample data.
- A test checks that every match meets FR-14.
- One batch goes from supplier post to NGO receipt through the three interfaces, and the
  counter moves.
- Routes solve in under 10 s.
- Text intake gets quantity, category and diet right on 10 sample phrases, scored by hand.
- Photo intake's top-1 category accuracy on about 50 hand-labelled photos is reported as
  measured.

## 8. Open questions

Kept in one place: [plan.md](plan.md).
