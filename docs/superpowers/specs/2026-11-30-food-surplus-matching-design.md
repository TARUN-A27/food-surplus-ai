# Surplus Food Redistribution Matching - Design

Date: 2026-11-30
Status: DRAFT, awaiting approval. No product code until approved.
Source spec: [gemini-code-1796016613835.md](../../../gemini-code-1796016613835.md)

## Intent and why

Cooked food has a 2-4 hour safe window. Today, donors and NGOs coordinate by
phone and chat, so food often spoils before a vehicle arrives. This project
matches donor batches to NGOs before they expire, plans the pickup route, and
shows how much food was kept out of landfill.

Two AI pieces make the intake faster and more reliable than a self-reported
checklist:

- **AI-1 Photo recognition:** a photo of the surplus suggests its category
  and veg / non-veg status.
- **AI-2 Natural-language intake:** a short text description becomes a
  structured batch record.

## Interfaces

One Streamlit app with three interfaces. The user picks a role from a menu, then which
supplier or NGO they are. There are no logins.

| Interface | Used by | Screens |
|---|---|---|
| Supplier | Hotels, kitchens, event organisers | Post surplus (form, sentence or photo); My donations (status, pickup time) |
| NGO | Shelters, community kitchens | My needs (capacity, veg / non-veg); Incoming food (accept, reject, confirm received) |
| Coordinator | The team running the service | Matches; Routes; Waste-avoided counter |

"Supplier" is the donor in the brief; code and data say `donor`. There is no consumer
interface: the people who eat the food get it through the NGO.

How a batch moves through the app:

1. The supplier posts a batch and confirms it.
2. The coordinator runs matching.
3. The NGO accepts or rejects each match. Rejected or unanswered quantity goes into the
   next run.
4. Accepted matches get pickup routes.
5. The NGO confirms what it received. Only confirmed deliveries count as waste avoided.

## Goals

1. Seed a SQLite database with donors, NGOs and vehicles from synthetic CSV files.
2. Turn each batch into a record with category, quantity, prep time, diet and
   expiry deadline (shelf-life lookup).
3. Match batches to NGOs with PuLP. Constraints: capacity, travel time within
   the remaining shelf-life, diet compatibility, insulated vehicle for
   perishables. Allow a batch to split across NGOs.
4. Plan pickup-and-delivery routes with OR-Tools for accepted matches.
5. Streamlit app with the Supplier, NGO and Coordinator interfaces.
6. AI-1: photo to suggested category and diet, with a confidence score.
7. AI-2: text to structured batch fields, with a rule-based fallback.

## Non-goals (first build)

- Live traffic, GPS tracking, mid-route flash-diversion.
- Learned shelf-life model. Lookup table only.
- Tier 2 and Tier 3 routing logic. Tier is a label on the batch only.
- Payments, real user accounts, real NGO verification.
- A consumer or driver interface. The coordinator shares the route list.
- Spoilage detection from photos. Photos only give category and diet.

## Anti-goals

- The system must never accept food automatically. A human confirms every batch
  (the supplier) and every match (the NGO).
- The AI never declares food safe. It only suggests a category and flags
  low confidence for human review.
- No photos of people are stored. Food photos stay on the local machine.

## Constraints

- Free tools only. Python, OR-Tools, PuLP, Streamlit.
- Demo must run without an API key. The LLM step is optional.
- Student timeline: a working demo first, then polish.

## Approaches considered

**AI-1 photo recognition**

| Option | Trade-off | Pick |
|---|---|---|
| Zero-shot CLIP with text labels | No training data needed, works on day one, less accurate on unusual dishes | **Pick for first build** |
| Fine-tuned small CNN (MobileNet) | More accurate, needs a labelled photo set we don't have yet | Later, once photos are collected |
| Manual checkbox only | No AI, trivial, weak story | Fallback only |

**AI-2 text intake**

| Option | Trade-off | Pick |
|---|---|---|
| LLM API with a JSON schema | Handles messy wording well, needs an API key and small cost | **Pick, with fallback** |
| Regex / keyword parser | Free and offline, brittle on free text | **Fallback when no key** |

**Interfaces**

| Option | Trade-off | Pick |
|---|---|---|
| Coordinator screens only | Least work, but suppliers and NGOs never touch the app | No |
| Three role interfaces in one app | Shows the whole flow, needs shared storage | **Pick** |
| Three separate apps | Closer to a real product, three things to run and deploy | No |

**Shared storage**

| Option | Trade-off | Pick |
|---|---|---|
| Streamlit session state | Nothing to set up, but each browser sees only its own data | No |
| SQLite file | Comes with Python; every browser on one server shares it | **Pick** |
| Hosted database | Works across servers, needs an account, keys and network | Later, if deployed for real |

## Architecture

```
intake/      photo_classifier.py   (AI-1, CLIP zero-shot)
             text_parser.py        (AI-2, LLM or regex fallback)
             shelf_life.py         (category + temperature lookup)
match/       assignment.py         (PuLP model)
route/       routing.py            (OR-Tools pickup-delivery)
impact/      counter.py            (kg diverted, meals, CO2e with cited factor)
store/       db.py                 (SQLite, seeded from the CSVs)
ui/          supplier.py, ngo.py, coordinator.py
data/        sample_*.csv, make_synthetic.py
app.py       Streamlit entry point and role menu
tests/       one small test per module
```

Data flow: intake -> batch record in SQLite -> shelf-life deadline -> PuLP matching ->
NGO accepts -> OR-Tools routes -> NGO confirms receipt -> impact counter.

## Success criteria

- Demo runs end to end on synthetic data (about 30 donors, 20 NGOs, 8 vehicles).
- Every match respects capacity, diet, vehicle type and deadline. A test checks this.
- One batch goes from supplier post to NGO receipt through the three interfaces, and the
  counter moves.
- Route solve finishes in under 10 seconds on the sample set.
- Text intake extracts quantity, category and diet correctly for 10 sample
  phrases, scored by hand.
- Photo classifier top-1 category accuracy reported on a small hand-labelled
  set (target 50 photos). The score is reported as it is, even if low.

## Risks

- CLIP accuracy on Indian dishes may be weak. Mitigation: show confidence,
  require human confirmation.
- LLM cost or key limits. Mitigation: regex fallback keeps the demo working.
- No real donor data. Mitigation: synthetic data, clearly labelled as such.
- Impact numbers (CO2e) need a cited emission factor, or they are left out.
- No logins, so anyone using the app can act as any role. Acceptable for a demo only.
- An NGO that never answers uses up the food's shelf-life. Mitigation: the match lapses
  after a time limit and the quantity is matched again.

## Left to the builder (my calls, to check)

- Shelf-life table values: use conservative published food-safety guidance,
  cite the source in the code comment.
- Travel time: haversine distance at an assumed 25 km/h average.
- Streamlit layout: role menu in the sidebar, one tab per screen.

## Open items for approval

- Approve this approach (AI-1 CLIP zero-shot, AI-2 LLM with regex fallback).
- Which LLM provider to use for AI-2. Default: decide at build time, env var key.
- How long an NGO has to answer before a match lapses. Proposed: 15 minutes.
