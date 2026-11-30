# sur⁺ redesign: the Ledger look

Written 2026-11-30 from the mock-ups the user approved ("Yes, build it"). Mock-ups:
[Claude Design canvas](https://claude.ai/artifact/J1snrGeLtmNnuFH9Zn5s1C), pages "Pick a look"
(A: Ledger) and "Ledger on desktop".

## Why

The user wants the interface easy to use, simple and attractive, in one colour. The old screens
were Streamlit's defaults: a sidebar of radio buttons, one long form, plain tables, a blue accent.

## Goals

- Black, white and grey only. Urgency and status come from fill, weight, icon and words.
- The role switch is always in view, on a phone too.
- Posting food takes three short steps.
- Offers and donations are cards; the "Deliver by" time is large and early.
- The app is named **sur⁺** ("surplus"), with no "Food" in the name.

## Non-goals

- No change to matching, routing, intake, the database or any rule in `requirement.md`.
- No new dependency and no custom web front end.
- Folder, repository and package names stay.

## Approaches

| Way | Trade-off |
|---|---|
| **A. Restyle inside Streamlit (picked)** | Keeps code, tests and NFR-2; some widget details cannot be changed |
| B. A new HTML or React front end | Any look, but seven screens, a server and the tests rewritten |
| C. Theme only | An hour, but the layout, the real problem, stays |

Looks drawn: A: Ledger (picked), B: Ink, C: Leaf.

## Visual system

| Token | Value | Use |
|---|---|---|
| ink | `#111111` | Text, primary button, urgent fill |
| muted | `#55585C` | Help text and labels (7:1 on white) |
| ground | `#FAFAFA` | Page |
| card | `#FFFFFF` | Cards, inputs |
| soft | `#EFEFEF` | Chips, segmented track |
| line | `#E4E4E4` | Card edges |
| control | `#8A8F94` | Input and button borders (3.3:1) |

- Face: Atkinson Hyperlegible Next, falling back to the system sans. Figures are tabular.
- Radius: 14 px cards, 10 px controls. No shadows, no gradients, no emoji.
- Urgency, on every deadline: under 30 minutes a black fill with a warning icon; 30 to 60
  minutes a darker grey with a warning icon; later a light grey with a clock. Words always.
- Status chips: grey, with an icon and a word.

## App shell

A top bar replaces the sidebar: the sur⁺ mark, "Sample data (synthetic)", the role switch
(Supplier, Receiver, Coordinator), then which supplier or receiver. It wraps on a phone. Content
is a centred column up to 1180 px. Streamlit's Deploy button is hidden.

## Screens

1. **Post surplus**, three steps beside a "Your batch so far" panel (below it on a phone):
   1. *Who it's for*: three large choices.
   2. *The food*: message box, photo, category, diet, quantity, cooked at, storage.
      Continue names what is missing.
   3. *Check and confirm*: the large "Deliver by", the tier's ticks, Confirm batch.
   Moving between steps keeps everything typed. Suggestions stay labelled and editable.
2. **My donations**: one card per batch with status, deadline, who accepted, pickup, and the
   move-down box.
3. **Incoming food**: offers as cards, urgent ones with a black strip, Accept and Reject; beside
   them "On the way" (confirm received) and "Your needs today".
4. **My needs**: one card with the same fields and Save.
5. **Matches**: a headline count, Run matching, four counts, the two tables.
6. **Routes**: Plan routes, one card per vehicle with its stops, waiting and dropped.
7. **Impact**: the total as the headline, a three-shade bar with its figures, confirmed
   deliveries.

Empty and error states keep today's words.

## How it is built

- `.streamlit/config.toml`: the theme, with Streamlit's status colours set to greys, so badges
  and alerts follow.
- `ui/style.py`: the page's CSS and the few static HTML pieces. CSS targets widgets only through
  the `st-key-…` classes that a keyed container gets.
- Steps are three keyed containers, all drawn on every run; CSS hides the two not in use, so no
  field loses its value.
- Stored names are still drawn with `st.text` or tables. HTML built by the app holds numbers,
  times and fixed words only.

## Done when

- All tests pass, updated only where a screen changed.
- Each screen is checked in a browser at 1280 px and 390 px, with long names, large amounts and
  empty data.
- `design.md` and the Claude Design canvas match the built screens.

## Left to the builder

Spacing, exact sizes, and any widget whose Streamlit form cannot match the mock-up: the closest
plain form wins, noted in `design.md`.
