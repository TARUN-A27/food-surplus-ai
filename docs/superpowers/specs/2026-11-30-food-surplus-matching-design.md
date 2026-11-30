# Surplus Food Redistribution Matching - Design

Date: 2026-11-30
Status: approved 2026-11-30, and extended the same day with tiers 2 and 3. The open
items at the end are not yet decided.
Source spec: [gemini-code-1796016613835.md](../../../gemini-code-1796016613835.md)

## Intent and why

Cooked food has a 2-4 hour safe window. Today, donors and NGOs coordinate by
phone and chat, so food often spoils before a vehicle arrives. This project
matches donor batches to receivers before they expire, plans the pickup route,
and shows how much food was kept out of landfill. Food that cannot go to people
goes to animals or compost.

Two AI pieces make the intake faster and more reliable than a self-reported
checklist:

- **AI-1 Photo recognition:** a photo of the surplus suggests its category
  and veg / non-veg status.
- **AI-2 Natural-language intake:** a short text description becomes a
  structured batch record.

## Interfaces

One Streamlit app with three interfaces. The user picks a role from a menu, then which
supplier or receiver they are. There are no logins.

| Interface | Used by | Screens |
|---|---|---|
| Supplier | Hotels, kitchens, event organisers | Post surplus (form, sentence or photo, tier); My donations (status, pickup time, move down a tier) |
| Receiver | NGOs, animal shelters, compost or bio-gas units | My needs (capacity, receiving hours, diet for NGOs); Incoming food (accept, reject, confirm received) |
| Coordinator | The team running the service | Matches; Routes; Waste-avoided counter |

"Supplier" is the donor in the brief; code and data say `donor`. There is no consumer
interface: those who eat the food get it through the receiver. Screens and look:
[design.md](../../../design.md).

How a batch moves through the app:

1. The supplier posts a batch, picks its tier and confirms it.
2. The coordinator runs matching.
3. The receiver accepts or rejects each match. Rejected or unanswered quantity goes into
   the next run.
4. Accepted matches get pickup routes.
5. The receiver confirms what it received. Only confirmed deliveries count as waste
   avoided.
6. A batch past its deadline can move down a tier, once the supplier confirms.

## Tiers

| Tier | Receiver | Extra rules |
|---|---|---|
| `people` | NGO | Insulated vehicle for perishables; veg / non-veg match |
| `animals` | Animal shelter | Donor's feed check |
| `compost` | Compost or bio-gas unit | Waste vehicles only |

Deadlines come from the shelf-life table, per category and tier. Tier time windows and
the feed check are listed in requirement.md and still need a trusted source.

## Goals

1. Seed a SQLite database with donors, receivers and vehicles from synthetic CSV files.
2. Turn each batch into a record with tier, category, quantity, prep time, diet and
   expiry deadline (shelf-life lookup per tier).
3. Match batches to receivers with PuLP. Constraints: tier, capacity, receiving hours,
   travel time within the remaining shelf-life, diet compatibility, insulated vehicle
   for perishable food for people. Allow a batch to split across receivers.
4. Plan pickup-and-delivery routes with OR-Tools for accepted matches, keeping compost
   in waste vehicles.
5. Streamlit app with the Supplier, Receiver and Coordinator interfaces.
6. AI-1: photo to suggested category and diet, with a confidence score.
7. AI-2: text to structured batch fields, with a rule-based fallback.
8. Tiers: a feed check before food goes to animals, and moving an expired batch down a
   tier only after a person confirms.

## Non-goals (first build)

- Live traffic, GPS tracking, mid-route flash-diversion.
- Learned shelf-life model. Lookup table only.
- Special bulk-collection planning for compost, and automatic tier changes.
- Payments, real user accounts, real NGO verification.
- A consumer or driver interface. The coordinator shares the route list.
- Spoilage detection from photos. Photos give category, diet and a rough size (a kg range,
  only to warn about a typed quantity far off), nothing else.

## Anti-goals

- The system must never accept food automatically. A human confirms every batch
  (the supplier) and every match (the receiver).
- The system never moves food to another tier on its own.
- The AI never declares food safe and never picks the tier. It only suggests a category
  and flags low confidence for human review.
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

Changed on 2026-11-30: the model runs on this computer, with word rules beside it. See the
[text intake design](2026-11-30-text-intake-design.md).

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

**Tiers**

| Option | Trade-off | Pick |
|---|---|---|
| Label only | Almost no work, but animals and compost never receive anything | No |
| Light form: tier rules in the same matching and routing | One engine, more fields and screens | **Pick** |
| Full idea: bulk compost runs, automatic downgrade, diversion mid-trip | Closest to the idea, needs live data and much more work | Later or never |

## Architecture

```
intake/      photo_classifier.py   (AI-1, CLIP zero-shot)
             text_parser.py        (AI-2, LLM or regex fallback)
             shelf_life.py         (category, tier and temperature lookup)
             feed_check.py         (rules before food goes to animals)
             units.py              (kg, meals and India time)
match/       assignment.py         (rules and PuLP model)
             runs.py               (match runs, lapsing, moving down a tier)
route/       routing.py            (OR-Tools pickup-delivery)
impact/      counter.py            (kg per tier, meals, CO2e with cited factor)
store/       db.py                 (SQLite, seeded from the CSVs)
ui/          supplier.py, receiver.py, coordinator.py
data/        sample_*.csv, make_synthetic.py
app.py       Streamlit entry point and role menu
tests/       one small test per module
```

Data flow: intake -> batch record in SQLite -> shelf-life deadline -> PuLP matching ->
receiver accepts -> OR-Tools routes -> receiver confirms receipt -> impact counter.

## Success criteria

Listed in [requirement.md](../../../requirement.md), section 7.

## Risks

- CLIP accuracy on Indian dishes may be weak. Mitigation: show confidence,
  require human confirmation.
- The local model may be missing on a computer. Mitigation: word rules keep the demo working.
- No real donor data. Mitigation: synthetic data, clearly labelled as such.
- Impact numbers (CO2e) need a cited emission factor, or they are left out.
- No logins, so anyone using the app can act as any role. Acceptable for a demo only.
- A receiver that never answers uses up the food's shelf-life. Mitigation: the match
  lapses after a time limit and the quantity is matched again.
- Unsafe animal feed could harm animals. Mitigation: the donor's feed check, with rules
  from a trusted source.

## Left to the builder (my calls, to check)

- Shelf-life table values: unverified placeholders from the original idea until a
  published food-safety source is found, and said so in the code.
- Travel time: haversine distance at an assumed 25 km/h average.
- Streamlit layout: role menu in the sidebar, one tab per screen.
- The supplier, not the coordinator, confirms moving a batch down a tier.
- Food vehicles carry both food for people and food for animals. Waste vehicles carry
  compost only.

## Open items

- How long a receiver has to answer before a match lapses. Proposed: 15 minutes.
- Trusted sources for the tier time windows, the feed check and 0.4 kg per meal,
  including rules on feeding food waste to animals.
