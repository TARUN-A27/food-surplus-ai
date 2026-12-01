# Food Surplus AI

Matches surplus food from kitchens and events to NGOs, animal shelters and compost units
before it expires, plans the pickup routes, and counts the waste avoided. MoFPI social-impact
student project: Python, PuLP, OR-Tools, Streamlit. The repo is shared by more than one
person.

@automate.md

## Read first

- [`plan.md`](plan.md): at the start of every task, for status, the current phase and open
  questions. Update it in the same change that finishes or alters a task.
- [`requirement.md`](requirement.md): before changing what the app does. It wins over the
  other docs on behaviour.
- [`design.md`](design.md): before building or changing a screen.
- [Design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md): before
  changing how shelf-life, matching, routing or AI intake are built; for routes also the
  [routing design](docs/superpowers/specs/2026-11-30-routing-design.md), and for text intake
  the [text intake design](docs/superpowers/specs/2026-11-30-text-intake-design.md). Product
  code starts once `plan.md` marks it approved.
- [`product.md`](product.md): before changing users, scope or non-goals.
- [`skill.md`](skill.md): before writing or running code.
- [`fixlog.md`](fixlog.md): search it before debugging; add an entry after fixing a bug.
- [Original idea](gemini-code-1796016613835.md): background only. The design doc wins where
  they differ.

## Invariants

- A person confirms every batch and every match.
- Models only suggest, and the screen shows their confidence. A person decides whether food
  is safe.
- Every match respects the batch's tier, the receiver's capacity and receiving hours, veg /
  non-veg diet, vehicle type and expiry deadline.
- Food goes to animals only after the donor's feed check, and moves down a tier only when a
  person confirms.
- Compost travels only in waste vehicles, which carry nothing else.
- The app runs end to end with no API key.
- Keys live in `.env`, which git ignores.
- Photos are of food only. They stay on machines we run (this computer, or our own model
  server) and go to no third party.
- Synthetic data is labelled synthetic, in files and on screen.
