# Product: sur⁺

## One-liner

Get surplus food to people before it spoils, send what people cannot eat to animals or
compost, and count what was saved.

## Why

Brief (MoFPI, AI social impact): surplus food goes to waste instead of reaching NGOs in time.
Cooked food keeps for only a few hours, and coordinating by phone and chat is too slow. Food
that misses people is usually thrown away, although some of it can still be used.

## Users

| Who | Needs |
|---|---|
| **Supplier** (donor): hotel, kitchen, event organiser | Post surplus quickly, choose where it can go, and know when it will be collected |
| **Receiver**: NGO, animal shelter, compost or bio-gas unit | Only food it can use: the right kind and amount, at a time it can receive it |
| **Coordinator**: the team running the service | Match food in time, plan pickups, show the impact |

The people and animals who eat the food are served by the receiver and have no screen.

## Core flow

1. The supplier picks people, animals or compost, then posts a batch by form, sentence or
   photo, or says several foods at once in English, Tamil or Hindi, checks each and confirms.
   Animal food needs a feed check.
2. The app works out the expiry deadline from a shelf-life table.
3. The coordinator runs matching.
4. Receivers accept or reject. Rejected and unanswered food is matched again.
5. The coordinator picks an NGO's driver and accepts suppliers for them from a suggested
   plan; the driver follows a map with directions. Compost travels in its own vehicles.
6. The receiver confirms what arrived, and the waste-avoided counter moves.
7. Food that misses its deadline can move down to animals or compost, once a person confirms.

## Screens

Three interfaces and seven screens: [design.md](design.md).

## What makes it different

- **Deadline first:** food is offered only where it can arrive in time.
- **Nothing is all or nothing:** food people cannot eat can still feed animals or become
  compost.
- **AI at the weakest step:** speech, a sentence or a photo fills the form. AI suggests; a
  person confirms.
- **Honest impact:** only food a receiver confirms counts as saved.

## Non-goals (first build)

- Real accounts, payments, real NGO verification. (Fixed demo logins for the hosted app came
  later: [hosting and logins](docs/superpowers/specs/2026-12-01-hosting-and-login-design.md).)
- Consumer interfaces
- Live traffic, rerouting during a trip. (A driver screen that shares a phone's GPS position
  came in later: [vehicle tracking](docs/superpowers/specs/2026-12-01-vehicle-tracking-design.md).)
- Learned shelf-life, and spoilage detection from photos
- Special bulk-collection planning for compost

## Later

- Batch passport: a QR trail of every handoff, to ease donors' worry about liability
- Fine-tuned photo model, learned shelf-life

## Risks

- No real data: everything is synthetic and labelled so.
- The photo model may be weak on Indian dishes: confidence is shown and a person decides.
- Food safety: the app never declares food safe. With no logins, it is a demo only.
- Animal safety: the feed check relies on the donor, and its rules need a trusted source.

Requirements and success criteria: [requirement.md](requirement.md).
