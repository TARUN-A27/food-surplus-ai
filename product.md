# Product: Food Surplus AI

## One-liner

Get surplus food from kitchens and events to NGOs before it spoils, and count what was saved.

## Why

Brief (MoFPI, AI social impact): surplus food goes to waste instead of reaching NGOs in time.
Cooked food keeps for only a few hours, and coordinating by phone and chat is too slow.

## Users

| Who | Needs |
|---|---|
| **Supplier** (donor): hotel, kitchen, event organiser | Post surplus quickly and know when it will be collected |
| **NGO**: shelter, community kitchen | Only food it can use: the right amount and diet, at a time it can receive it |
| **Coordinator**: the team running the service | Match food in time, plan pickups, show the impact |

The people who eat the food are served by the NGO and have no screen.

## Core flow

1. The supplier posts a batch by form, sentence or photo, and confirms it.
2. The app works out the expiry deadline from a shelf-life table.
3. The coordinator runs matching.
4. NGOs accept or reject. Rejected and unanswered food is matched again.
5. Accepted food gets pickup routes.
6. The NGO confirms what arrived, and the waste-avoided counter moves.

## Screens

Three interfaces and seven screens: [design.md](design.md).

## What makes it different

- **Deadline first:** food is offered only where it can arrive in time.
- **AI at the weakest step:** a sentence or a photo fills the form. AI suggests; a person
  confirms.
- **Honest impact:** only food an NGO confirms counts as saved.

## Non-goals (first build)

- Logins, payments, real NGO verification
- Consumer or driver interfaces
- Live traffic, GPS tracking, rerouting during a trip
- Learned shelf-life, and spoilage detection from photos
- Animal-feed and compost routing (tiers 2 and 3 are a label only)

## Later

- Batch passport: a QR trail of every handoff, to ease donors' worry about liability
- Fine-tuned photo model, learned shelf-life, tier 2 and 3 routing

## Risks

- No real data: everything is synthetic and labelled so.
- The photo model may be weak on Indian dishes: confidence is shown and a person decides.
- Food safety: the app never declares food safe. With no logins, it is a demo only.

Requirements and success criteria: [requirement.md](requirement.md).
