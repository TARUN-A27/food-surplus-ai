# Food Surplus AI: plan

Status, phases and open decisions. What to build: [requirement.md](requirement.md). Reasoning
and architecture: the
[design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).
Last updated: 2026-11-30.

## Current focus

Get the design approved, then scaffold. **Design: not yet approved.** No product code until
it is.

## Phases

| Phase | Scope | Status |
|---|---|---|
| 0 | Repo, project docs, design approval, scaffold | **ACTIVE** |
| 1 | Sample data and shelf-life | planned |
| 2 | Matching (PuLP) | planned |
| 3 | Routing (OR-Tools) | planned |
| 4 | Three interfaces and waste counter | planned |
| 5 | AI-2: text intake | planned |
| 6 | AI-1: photo recognition | planned |

After Phase 1 fixes the batch record, phases 5 and 6 can run in parallel with 2 and 3.

## Phase 0: foundation

- [x] Private GitHub repo `TARUN-A27/food-surplus-ai`
- [x] Design doc drafted
- [x] `CLAUDE.md`, `automate.md`, `skill.md`, `plan.md`, `fixlog.md`
- [x] `product.md`, `requirement.md`, `design.md` and screen mockups (drafts)
- [ ] Design approved
- [x] Amrit (`Amrit-NR`) added as collaborator
- [ ] Scaffold: `pyproject.toml`, folders, one passing test

## Phase 1: sample data and shelf-life

- [ ] `data/make_synthetic.py`: about 30 donors, 20 NGOs, 8 vehicles
- [ ] CSV loaders that reject bad rows with a clear message
- [ ] SQLite storage for batches, NGO needs and matches, seeded from the CSVs (database file
  ignored by git)
- [ ] Shelf-life lookup (category and temperature) giving an expiry deadline

Done when the sample data is in the database and every batch has a deadline.

## Phase 2: matching

- [ ] PuLP model: capacity, receiving hours, deadline, diet, vehicle type, a batch split
  across NGOs
- [ ] Rejected and lapsed quantities go into the next run
- [ ] Test that every match respects the constraints

Done when that test passes on the sample data.

## Phase 3: routing

- [ ] OR-Tools pickup-and-delivery routes for accepted matches

Done when the sample set solves in under 10 s and every stop meets its deadline.

## Phase 4: interfaces

- [ ] Role menu: Supplier, NGO or Coordinator, then which supplier or NGO
- [ ] Supplier: post surplus (with confirm), my donations
- [ ] NGO: my needs, incoming food (accept, reject, confirm received)
- [ ] Coordinator: matches, routes
- [ ] Waste-avoided counter from confirmed deliveries (CO2e only with a cited factor)

Done when one batch goes from supplier post to NGO receipt in the app and the counter moves.

## Phase 5: AI-2 text intake

- [ ] Regex parser (offline fallback)
- [ ] LLM parser with a JSON schema, falling back to regex

Done when quantity, category and diet are scored by hand on 10 sample phrases and correct.

## Phase 6: AI-1 photo recognition

- [ ] CLIP zero-shot category and veg / non-veg, with confidence
- [ ] Low confidence goes to a person

Done when top-1 accuracy on about 50 hand-labelled photos is reported as measured.

## Stretch

- Batch passport: QR code, handoff timestamps, arrival photo check
- Fine-tuned photo model
- Learned shelf-life model
- Tier 2 and Tier 3 routing

## Decisions

| Date | Decision |
|---|---|
| 2026-11-30 | First build is the matching core plus AI-1 and AI-2. |
| 2026-11-30 | The GitHub repo is private. |
| 2026-11-30 | Three interfaces (Supplier, NGO, Coordinator) in one app. No logins, no consumer interface. |
| 2026-11-30 | SQLite for shared storage. |
| 2026-11-30 | A new look for the screens, not a saved design system. Mockups are in Claude Design. |

## Open questions

1. Is the design approved?
2. Who takes which phases?
3. Team workflow. Proposed: one branch per task, a pull request into `main`, reviewed by the
   other person.
4. LLM provider for AI-2.
5. Quantity unit: donors speak in meals, the waste counter reports kg. Which is canonical,
   and what is the conversion?
6. CO2e: which emission factor, or leave it out?
7. How long does an NGO have to answer before a match lapses? Proposed: 15 minutes.
8. Which items marked *(proposed)* in `requirement.md` and `design.md` do we keep?
