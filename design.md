# Interface design: sur⁺

How the screens look and behave. What they must do: [requirement.md](requirement.md).
Mockups: the Claude Design canvas
[sur⁺ Interfaces](https://claude.ai/artifact/J1snrGeLtmNnuFH9Zn5s1C) (private until its owner
shares it). Why this look: the
[redesign design doc](docs/superpowers/specs/2026-11-30-ledger-redesign-design.md).

**Status: approved 2026-11-30, extended the same day with animals and compost, and redrawn the
same day in the Ledger look.** Items marked *(proposed)* have not been agreed.

## 1. Principles

1. **The deadline comes first.** Anything that shows food shows when it must arrive.
2. **One main action per screen.** On Incoming food, each offer has its own Accept.
3. **A suggestion looks like a suggestion:** labelled, with its confidence, and editable.
4. **Readable in a busy kitchen:** plain words, large controls, works on a phone.
5. **One colour.** Black, white and grey. Urgency and status come from fill, weight, icon and
   words.

## 2. Layout

- **Name:** sur⁺ ("surplus"), with a bowl-and-leaf mark. No "Food" in the name.
- **Top bar** in place of a sidebar: the name, the role switch (Supplier, Receiver,
  Driver, Coordinator, Admin), which supplier, receiver or vehicle, then "Sample data (synthetic)".
  With logins on there is no role switch: the bar shows who is signed in, and Sign out. The role switch is
  in view on every screen, and the bar wraps on a phone. Streamlit's Deploy button is hidden.
- **Main area:** one tab per screen, each with one page title, in a centred column up to
  1180 px. Two-column screens put the main task left and the summary or table right. A receiver
  opens on Incoming food. The top bar's picker first opens on a supplier, receiver or vehicle
  that has something to do.
- **Cards:** white, 14 px corners, a light edge. No shadows, gradients or emoji.
- **Phone:** columns stack, and the four counts sit two to a row.

## 3. Colour

| Token | Hex | Use | Contrast |
|---|---|---|---|
| ink | `#111111` | Text, main button, urgent fill | 18.1:1 on ground |
| muted | `#55585C` | Labels and steps | 7.2:1 on card |
| ground | `#FAFAFA` | Page | |
| card | `#FFFFFF` | Cards, inputs, top bar | |
| soft | `#EFEFEF` | Chips | |
| line | `#E4E4E4` | Card and table edges | decorative |
| control | `#8A8F94` | Input and button borders | 3.3:1 on card |

Help text is ink at 60%, 5.0:1 on a card. Streamlit's status colours are set to greys, so
badges and alerts follow. Every chip has words and an icon.

| Chip | Text on fill | Contrast | Icon | Used for |
|---|---|---|---|---|
| black | white on `#111111` | 18.9:1 | error | Deadline very close, Expired, Dropped |
| darker grey | `#111111` on `#D4D4D4` | 12.7:1 | warning | Deadline soon, a suggestion to check |
| grey | `#3D3D3D` on `#EFEFEF` | 9.4:1 | clock | Time to spare, Open, Offered, No answer, Rejected |
| grey | `#111111` on `#EFEFEF` | 16.4:1 | tick | Accepted, Received, Done |

An offer under the "very close" line also gets a 2 px black edge and a black strip with a
warning icon, the time left and the "Deliver by" time.

Time thresholds *(proposed)*: grey above 60 minutes, darker grey from 30 to 60, black under 30.

The Coordinator's tables have no chips: deadlines and statuses there are plain words.

## 4. Type

Atkinson Hyperlegible Next (400, 500 and 700), chosen for legibility. It loads from Google
Fonts and falls back to the default sans-serif when offline.

| Role | Size |
|---|---|
| "Deliver by" time | 40 px |
| Screen title (Impact's is the total) | 30 px |
| The name | 24 px |
| Section title | 18 px |
| Body, inputs, tables | 16 px |
| Help text and steps | 14 px |

Figures in the "Deliver by" time and the Impact legend are tabular.

## 5. Building it in Streamlit

- `.streamlit/config.toml` holds the theme: colours, font, corner sizes, heading sizes, and a
  minimal toolbar.
- `ui/style.py` holds the CSS and the few fixed HTML pieces (name, steps, strip, "Deliver by",
  share bar). CSS finds our widgets by the `st-key-…` class of a keyed container, and some
  Streamlit parts by their `data-testid`, which an upgrade can rename. Check the screens after
  upgrading.
- Icons inside those pieces are images, because `st.html` removes inline SVG. Elsewhere,
  Streamlit's Material icons.
- That HTML holds fixed words, numbers and times only, escaped. Names from the database are
  drawn as plain text or in tables, never inside HTML or Markdown.
- The three posting steps are all drawn on every run, and CSS hides two, so no field loses its
  value.
- Tables hold name columns to a medium width, so amounts stay in view; opening a cell shows the
  whole name. Confirmed deliveries puts the amount before the names.

## 6. Screens

| # | Screen | Shows | Main action | Empty or error state | FR |
|---|---|---|---|---|---|
| 1 | Supplier: Post surplus | Three steps beside "Your batch so far" (below it on a phone): **Who it's for** (three large choices, then "Or say it all" with a language choice and a microphone that stops by itself); **The food** (message box, photo, category, diet, quantity, cooked at, storage, then any added foods, each under a divider with its own photo box, and "Add another food"); **Check and confirm** (the large "Deliver by", or on a phone a line for each food with its deadline; the ticks of each tier) | Continue, then Confirm batch or Confirm N batches | Continue names everything missing, food by food; a refused batch says why | 2 to 8, 24, 25, 27, 28, 41 |
| 1a | Supplier: Check what I heard | The language and words heard, then a card per food (its words, a photo box, who it is for, category, diet, quantity, cooked at, storage, deadline, "Leave this out"), "Add another food" and the safety ticks for each tier; a time said fills "Cooked at", one said for another food is offered as "Use 13:00", and a later time chosen is warned about | Post N batches (all or none), Back | "I didn't hear anything."; each food says what is missing | 37, 41 |
| 2 | Supplier: My donations | 20 batches, open ones first, as cards two to a row: tier, status, deadline, who has it, pickup time and vehicle; the move-down box on a missed one | none | "No donations yet. Post your first surplus." | 9, 26 |
| 3 | Receiver: Incoming food | Offers as cards, nearest deadline first, with food, donor, travel time and time to answer; beside them "Accepted" (each with its driver, or "No driver yet") and "Your needs today" | Accept (Reject beside it); Confirm received | "No offers right now." | 11 to 13 |
| 4 | Receiver: My needs | Receiver type, capacity, diet (NGOs), receiving hours, in one card | Save needs | A refused value says why | 10 |
| 5 | Coordinator: Matches | Headline of batches needing an offer; counts of Waiting, Offered, On the way and Expired; how many accepted deliveries need a driver; food not offered yet; offers and deliveries, with how long a receiver has to answer. A run that makes no offer says why | Run matching | "Everything open has been offered." and "No offers yet. Run matching." | 14 to 17 |
| 6 | Coordinator: Routes | A driver picker; that driver's waiting pickups as cards (supplier and drop-off, food, minutes and km to reach, time to spare, deadline), the 3 best marked and the best plan ticked; **Your selection** with the finish time, the stops in order and a map; then each vehicle's planned stops, pickups nobody can deliver, pickups waiting for later, and dropped | Accept N pickups; Use the best plan; Drop delivery | "Nothing accepted yet.", "No pickups waiting for this driver. …", "Tick a pickup to see the route." | 18, 19, 39 |
| 7 | Coordinator: Impact | Total kept out of landfill; a bar and figures for people, animals and compost; confirmed deliveries | none | "0 kg kept out of landfill", "Nothing confirmed yet." | 20 |
| 8 | Sign in (hosted app) | A username and a password, nothing else | Sign in | "Wrong username or password.", "Too many wrong tries. Try again in 5 min." | 33 |
| 9 | Driver: Your stops | Share my location (start and stop); the next stop with its map, route, distance and time; then the later stops in order; a warning when the phone's position is too rough to use | Open in Google Maps; Picked up; Start sharing | "No stops yet. The coordinator sends pickups to this vehicle." | 29 to 32, 40 |
| 10 | Admin: Overview | Counts of donors, receivers, vehicles, batches, matches and accounts, what is in each, and a CSV download for each data table | none | none | 34 |
| 11 | Admin: Donors, Receivers, Vehicles | The rows as a table, then Add and Change or remove (fields that cannot change now are greyed out and named; removing needs a tick) | Add; Save changes | A refused change says why; "No donors yet." | 34, 36 |
| 12 | Admin: Accounts | Every account with its role, what it acts for and whether it is locked; make an account, a new password (shown once), unlock, remove | Make account | "No accounts yet." | 35 |
| 13 | Admin: Food and matches | Batches and offers, newest first; remove a batch; drop an offer or delivery | none | "No batches yet.", "Nothing offered yet." | 34 |

Why a batch has no match (FR-21) and the route map (FR-22) are not built.

## 7. Words

| Say | Meaning |
|---|---|
| sur⁺ | The app |
| Supplier | A donor (code and data say `donor`) |
| Receiver | An NGO, animal shelter or compost unit |
| Admin | A person who manages the data and the accounts |
| People, Animals, Compost | The three tiers |
| Deliver by | The expiry deadline |
| Continue, Back | Moving between the posting steps |
| Move to animals, Move to compost | Moving a batch down a tier |
| Suggested | A field filled from the message, photo or speech, to be checked |
| Or say it all | The recorder for several foods at once |
| Leave this out | A food that should not be posted |
| Add another food | One more food to post with the rest: a second dish, or one the recording missed |
| Speak in | The language the supplier will speak: English, தமிழ், हिन्दी |
| Tap to speak, Stop | The microphone; it also stops by itself after a pause |
| Not sure, please choose | A field left empty, with a guess if there is one |
| No answer | A lapsed offer |
| Sample data | Synthetic data |

Only the person confirming speaks about safety: screens never call food safe on their own.

## 8. Accessibility

- Text contrast at least 4.5:1, control borders at least 3:1.
- Status and urgency never depend on colour alone.
- Touch targets at least 44 px high (Streamlit's dropdown list rows are 40 px).
- A whole tier card chooses its tier.
- Every input has a visible label (the top bar's role switch and picker show their choice
  instead), and everything works from the keyboard, with a visible focus ring.
- Motion: a press shrinks a button slightly, and a new step fades in (180 ms). With reduced
  motion set, nothing moves.
- Phone: pulling down does not reload (a reload loses a half-filled form), and tapping a field
  does not zoom the page. Tested in a browser's phone view, not yet on a real phone.
