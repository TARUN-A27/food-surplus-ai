# Interface design: Food Surplus AI

How the screens look and behave. What they must do: [requirement.md](requirement.md).
Mockups: the Claude Design canvas
[Food Surplus Interfaces](https://claude.ai/artifact/J1snrGeLtmNnuFH9Zn5s1C) (private until
its owner shares it).

**Status: approved 2026-11-30, and extended the same day with animals and compost.** Items
marked *(proposed)* have not been agreed.

## 1. Principles

1. **The deadline comes first.** Anything that shows food shows when it must arrive.
2. **One main action per screen.**
3. **A suggestion looks like a suggestion:** labelled, with its confidence, and editable.
4. **Readable in a busy kitchen:** plain words, large controls, works on a phone.

## 2. Layout

- **Sidebar:** role (Supplier, Receiver, Coordinator), then which donor or receiver, then the
  "Sample data" label.
- **Main area:** one tab per screen, one column of content up to about 960 px wide; the
  Coordinator uses the full width for its tables. A receiver opens on Incoming food.
- **Phone:** the sidebar collapses (Streamlit's own behaviour) and rows stack.

## 3. Colour

| Token | Hex | Use | Contrast |
|---|---|---|---|
| primary | `#1D4ED8` | Main button, selected tab, links | 6.7:1 with white |
| text | `#14202B` | Body text and headings | 16.5:1 on page |
| muted | `#4A5967` | Help text and labels | 7.2:1 on page |
| page | `#FFFFFF` | Background | |
| panel | `#F3F5F7` | Sidebar and grouped areas | |
| field border | `#7B8794` | Inputs | 3.7:1 on page |
| divider | `#D5DCE3` | Lines between rows | decorative |

Status and deadline chips carry words and an icon, never colour alone.

| Chip | Text on fill | Contrast | Used for |
|---|---|---|---|
| grey | `#2F3E4D` on `#E8ECF0` | 9.2:1 | Time to spare, Open, Offered, No answer, Rejected |
| orange | `#7A3E00` on `#FFEDD1` | 7.3:1 | Deadline soon, a suggestion to check |
| red | `#9B1C1C` on `#FDE5E5` | 6.8:1 | Deadline very close, Expired, Dropped |
| green | `#0B5132` on `#DDF2E6` | 8.0:1 | Accepted, Received, Done |
| sample | `#5B4300` on `#FFF4C2` | 8.4:1 | "Sample data" |

The tier (People, Animals, Compost) is a plain outlined label, so it never looks like a
status.

Time thresholds *(proposed)*: grey above 60 minutes, orange from 30 to 60, red under 30.

## 4. Type

Atkinson Hyperlegible (400 and 700), chosen for legibility. It falls back to the default
sans-serif when offline.

| Role | Size |
|---|---|
| Hero number (one per screen) | 56 px |
| Screen title | 28 px |
| Section title | 20 px |
| Body, inputs, tables | 16 px |
| Help text | 14 px |

Numbers in table columns use tabular figures.

## 5. Building it in Streamlit

`.streamlit/config.toml`:

```toml
[theme]
base = "light"
primaryColor = "#1D4ED8"
backgroundColor = "#FFFFFF"
secondaryBackgroundColor = "#F3F5F7"
textColor = "#14202B"
```

- Font: set it in the theme, using the syntax of the installed Streamlit version.
- Chips: Streamlit's badge element, if the installed version has it. Its built-in colours
  stand in for the hex values above.
- Hero number: custom Markdown, because the built-in metric is smaller than 48 px.
- Icons: Streamlit's Material icons. No emoji.
- Names from the database are drawn as plain text or in tables, never inside Markdown.
- Impact figures sit two per row, so long totals are not cut off.

## 6. Screens

| # | Screen | Shows | Main action | Empty or error state | FR |
|---|---|---|---|---|---|
| 1 | Supplier: Post surplus | Message box with Fill the form, photo upload, tier choice, batch form, feed check for animals, "Deliver by" | Confirm batch | A missing field or tick is named next to it | 2 to 8, 24, 25, 27 |
| 2 | Supplier: My donations | 20 batches, open ones first, with tier, status, who accepted, pickup time and vehicle; missed deadlines | none | "No donations yet. Post your first surplus." | 9, 26 |
| 3 | Receiver: My needs | Receiver type, capacity, diet (NGOs), receiving hours | Save needs | "Set your needs to start getting offers." | 10 |
| 4 | Receiver: Incoming food | Offers with tier, deadline and travel time; accepted food | Accept | "No offers right now." | 11 to 13 |
| 5 | Coordinator: Matches | Open batches, match results by tier, unmatched food | Run matching | "No open batches." | 14 to 17, 21 |
| 6 | Coordinator: Routes | Each vehicle's stops (time, pick up or drop off, place, food, quantity, deliver by); waiting and dropped matches | Plan routes | "Nothing accepted yet." | 18, 19 |
| 7 | Coordinator: Impact | Total kg kept out of landfill; people, animals and compost | none | Zero, with "Counts confirmed deliveries only" | 20 |

The route map (FR-22) is not drawn in the mockups.

## 7. Words

| Say | Meaning |
|---|---|
| Supplier | A donor (code and data say `donor`) |
| Receiver | An NGO, animal shelter or compost unit |
| People, Animals, Compost | The three tiers |
| Deliver by | The expiry deadline |
| Move to animals, Move to compost | Moving a batch down a tier |
| Suggested | A field filled from the message, to be checked |
| Not sure, please choose | A field left empty, with a guess if there is one |
| No answer | A lapsed offer |
| Sample data | Synthetic data |

Only the person confirming speaks about safety: screens never call food safe on their own.

## 8. Accessibility

- Text contrast at least 4.5:1, control borders at least 3:1.
- Status and urgency never depend on colour alone.
- Touch targets at least 44 px high.
- Every input has a visible label, and everything works from the keyboard.
