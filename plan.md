# Food Surplus AI: plan

Status, phases and open decisions. What to build: [requirement.md](requirement.md). Reasoning
and architecture: the
[design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).
Last updated: 2026-11-30.

## Current focus

Phases 0 to 5 are built: a batch goes from a supplier's post (typed by hand or filled from a
message) through matching, acceptance and pickup routes to a receiver's receipt, and the
waste counter moves. Next: Phase 6, photo recognition, and the team's hand scoring of text
intake on real messages. The tier hours, the feed check, 0.4 kg per meal and 5 minutes of
loading are unverified placeholders (open question 1).

## Phases

| Phase | Scope | Status |
|---|---|---|
| 0 | Repo, project docs, design approval, scaffold | done |
| 1 | Sample data and shelf-life | done |
| 2 | Matching (PuLP) | done |
| 3 | Routing (OR-Tools) | done |
| 4 | Three interfaces and waste counter | done |
| 5 | AI-2: text intake | built, hand scoring open |
| 6 | AI-1: photo recognition | planned |

After Phase 1 fixes the batch record, phases 5 and 6 can run in parallel with 2 and 3.

## Phase 0: foundation

- [x] Private GitHub repo `TARUN-A27/food-surplus-ai`
- [x] Design doc drafted
- [x] `CLAUDE.md`, `automate.md`, `skill.md`, `plan.md`, `fixlog.md`
- [x] `product.md`, `requirement.md`, `design.md` and screen mockups
- [x] Design approved
- [x] Amrit (`Amrit-NR`) added as collaborator
- [x] Scaffold: `pyproject.toml`, folders, app shell, passing tests

## Phase 1: sample data and shelf-life

- [x] `data/make_synthetic.py`: donors, NGOs, animal shelters, compost units, vehicles and
  sample batches, with the counts in FR-23
- [x] CSV loading that rejects bad rows with a clear message
- [x] SQLite storage for batches, receiver needs and matches, seeded from the CSVs (database
  file ignored by git)
- [x] Shelf-life lookup (category, tier and storage) giving an expiry deadline
- [x] Feed check (FR-25)

Done when the sample data is in the database and every batch has a deadline.

## Phase 2: matching

Read the PuLP 4 entry in `fixlog.md` first.

- [x] PuLP model: tier, capacity, receiving hours, deadline, diet, vehicle type, a batch
  split across receivers
- [x] Rejected and lapsed quantities go into the next run
- [x] Moving an expired batch down a tier, only after confirmation (FR-26)
- [x] Test that every match respects the constraints

Done when that test passes on the sample data.

## Phase 3: routing

Matching only checks that one vehicle could reach in time, with one load per vehicle; routes
confirm each accepted match. Rules and choices:
[routing design](docs/superpowers/specs/2026-11-30-routing-design.md).

- [x] OR-Tools pickup-and-delivery routes for accepted matches
- [x] Compost only in waste vehicles
- [x] The Coordinator's Routes tab, and pickup times on My donations

Done when the sample set solves in under 10 s, every stop meets its deadline and no vehicle
mixes compost with food.

Known gaps from the Phase 3 review, none of which breaks a route rule:

- The route search is a quick method: it favours people's food but does not prove its plan is
  the best.
- A run of a couple of hundred deliveries can reach the 8 s limit, and what it leaves out is
  dropped. An action taken during a run over 5 s can fail with "database is locked".
- Loading time counts once for each delivery, even for several picked up together.
- Matching still allows one load per vehicle, so it can offer less than several trips carry.
- A receiver is not told when an accepted delivery is dropped; it leaves Incoming food.
- After the last delivery is confirmed, the Routes tab says "Nothing accepted yet."
- Pressing Plan routes twice quickly leaves the message "0 deliveries planned."

## Phase 4: interfaces

- [x] Role menu: Supplier, Receiver or Coordinator, then which supplier or receiver
- [x] Supplier: post surplus (tier, feed check, confirm), my donations (move down a tier)
- [x] Receiver: my needs, incoming food (accept, reject, confirm received)
- [x] Coordinator: matches (routes come with Phase 3)
- [x] Waste-avoided counter per tier from confirmed deliveries (CO2e only with a cited factor)

Done when one batch goes from supplier post to receiver receipt in the app and the counter
moves.

Known gaps from the Phase 4 review, none of which breaks a matching or safety rule:

- Two matching runs at the same instant: one shows "database is locked". Nothing is offered
  twice.
- Clicking Confirm batch twice posts two batches.
- Coordinator: with no open batches it says "Everything open has been offered", not the
  design's "No open batches". The expired count includes compost, which cannot move down.
  At 1280 px the offers table needs sideways scrolling for its last columns.
- Look: screen titles are 36 px (design 28), buttons 40 px high (design 44), the sample label
  is not a yellow chip, and the Impact caption is worded differently.
- A receiver cannot set zero capacity to pause offers.
- `store.actions` accepts a NaN quantity; the screens cannot send one.
- Why a batch has no match (FR-21) is not shown.

## Phase 5: AI-2 text intake

- [x] Word rules (offline fallback)
- [x] A model on this computer with a JSON schema, combined with the rules
- [x] Message box on Post surplus, with suggestions labelled
- [ ] Score on 10 real messages from the team, by hand

Done when quantity, category and diet are scored by hand on 10 sample phrases and correct.
Rules and choices: [text intake design](docs/superpowers/specs/2026-11-30-text-intake-design.md).
On the 10 made-up messages in `data/sample_messages.csv` (2026-11-30): 25 of 30 details
filled correctly and 0 wrong, with and without the model. The other 5 are veg, which is never
filled: the right guess showed for 4 with the model and 3 with the rules alone.

Known gaps from the Phase 5 review:

- On those 10 messages the word rules alone score the same as with the model. The model
  mostly adds guesses, since it fills nothing on its own.
- Word lists cannot cover every language: a fish or meat word that is not listed, in a
  message that also says veg, would still offer veg as the guess.
- Spoiled food ("kharab") can be suggested as a cooked meal. The supplier still picks who it
  is for and ticks safety.
- A converted amount (5 kg shown as 12 meals) does not say it was converted.
- Amounts written in words ("twenty meals") are not filled.
- The first message after a start waits about 8 s while the model loads.
- The fallback without the model is tested in code, not by hand in the browser.

## Phase 6: AI-1 photo recognition

- [ ] CLIP zero-shot category and veg / non-veg, with confidence
- [ ] Low confidence goes to a person

Done when top-1 accuracy on about 50 hand-labelled photos is reported as measured.

## Stretch

- Batch passport: QR code, handoff timestamps, arrival photo check
- Fine-tuned photo model
- Learned shelf-life model
- Special bulk-collection planning for compost

## Decisions

| Date | Decision |
|---|---|
| 2026-11-30 | First build is the matching core plus AI-1 and AI-2. |
| 2026-11-30 | The GitHub repo is private. |
| 2026-11-30 | Three interfaces in one app. No logins, no consumer interface. |
| 2026-11-30 | SQLite for shared storage. |
| 2026-11-30 | A new look for the screens, not a saved design system. Mockups are in Claude Design. |
| 2026-11-30 | Design approved. Items marked *(proposed)* stay open. |
| 2026-11-30 | Animals and compost join the first build in a light form. The NGO interface becomes Receiver. |
| 2026-11-30 | Quantities are stored in kg, and food for people is also shown in meals. Until sources arrive, the idea's time windows and 0.4 kg per meal are used, marked unverified. |
| 2026-11-30 | Matching: people before animals when vehicles are short, and a receiver that refused a batch is not offered it again *(both proposed)*. |
| 2026-11-30 | The screens (Phase 4) are built before routing (Phase 3), so the flow can be shown early. |
| 2026-11-30 | Routes keep planned stops: a later run adds work only after each vehicle's last planned stop. |
| 2026-11-30 | Routing allows 5 minutes to load or unload, drops what no vehicle can serve, and leaves a receiver that opens over 3 hours away to a later run *(all proposed)*. |
| 2026-11-30 | Text intake uses a model on this computer (Ollama) with word rules, not an online service. |
| 2026-11-30 | Category and veg or non-veg start empty. Veg is never filled, only offered as a guess, and the cooked time is never filled. |

## Open questions

1. Trusted sources for the tier time windows, the feed check and 0.4 kg per meal, including
   any rules on feeding food waste to animals.
2. Who takes which phases?
3. Team workflow. Proposed: one branch per task, a pull request into `main`, reviewed by the
   other person.
4. Is the local model worth keeping? On the made-up messages the word rules fill the same
   details; real messages will tell.
5. CO2e: which emission factor, or leave it out?
6. How long does a receiver have to answer before a match lapses? Proposed: 15 minutes.
7. Which items marked *(proposed)* in `requirement.md` and `design.md` do we keep?
8. Should other devices reach the app? It has no login, and `streamlit run` listens on the
   whole network. Proposed: set `server.address` to `localhost`, unless a phone demo needs the
   network.
