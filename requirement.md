# Requirements: sur⁺

What the first build must do. Why and for whom: [product.md](product.md). Screens:
[design.md](design.md). How it is built: the
[design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).

**Status: approved 2026-11-30, and extended the same day with animals and compost.** Items
marked *(proposed)* are still suggestions that nobody has agreed to.

## 1. Problem

Cooked food keeps for only a few hours. Donors and NGOs coordinate by phone and chat, so
surplus often spoils before anyone collects it. Food that cannot go to people is usually
thrown away, although some can feed animals or become compost. The brief asks for matching
under shelf-life, quantity, distance and time windows, pickup routes, and a waste-avoided
counter.

## 2. Scope

One Streamlit app with Supplier, Receiver and Coordinator interfaces, on synthetic data, with
a SQLite database. Non-goals are in [product.md](product.md).

## 3. Terms

| Term | Meaning |
|---|---|
| Donor | Posts surplus food. Shown as "Supplier" on screen |
| Receiver | Takes food: an NGO, an animal shelter or a compost unit |
| Tier | Where a batch can go: `people`, `animals` or `compost` |
| Batch | One donor's surplus of one tier, category and diet, cooked at one time |
| Expiry deadline | Latest time a batch should reach a receiver, from the shelf-life table for its tier |
| Match | Part or all of one batch, offered to one receiver |
| Route | One vehicle's pickups and drop-offs, in order |

- **Batch status:** `open`, then `done` (all of it received, or what is left is too small to
  offer) or `expired` (the deadline passed with food undelivered). An expired batch that is moved down a tier is `open` again, with a
  new deadline.
- **Match status:** `offered`, then `accepted`, `rejected` or `lapsed` (no answer in time). An
  accepted match ends `received` or `dropped` (it cannot arrive before the deadline).

### Tiers

| Tier | Food | Receiver | Time window |
|---|---|---|---|
| `people` | Fresh, untouched food | NGO | 2 to 4 hours |
| `animals` | Plain rice, rotis, bread or peels that pass the feed check | Animal shelter | 6 to 18 hours |
| `compost` | Spoiled, oily or spiced food, and scraps | Compost or bio-gas unit | 24 to 72 hours |

The examples, time windows and feed check come from the original idea and are unverified. They
need a trusted source before real use, including any rules on feeding food waste to animals.
Until then, cooked meals, gravy or dairy, cut fruit and scraps take the shortest window of
their tier, bread and produce the longest, and chilled storage adds nothing.

## 4. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Pick a role (Supplier, Receiver, Driver, Coordinator or Admin), then which donor, receiver or vehicle. No login when run on this computer; the hosted app signs people in (FR-33) | Must |
| FR-2 | A donor posts a batch: tier, category, diet, quantity (at most 10,000 kg *(proposed)*; for people, typed in meals or kg *(proposed)*), cooked time (a time later than now means yesterday *(proposed)*; category and diet start empty) and storage (room temperature or chilled; storage is *(proposed)*) | Must |
| FR-3 | A typed sentence fills the batch form (AI text intake), using a model on the computer with word rules, and the rules alone when the model is missing. Veg is never filled, only offered as a guess | Must |
| FR-4 | A photo suggests category and diet, with a confidence score (AI photo intake), on the typed form and on each food card (FR-41). It fills only empty fields it is sure about, and never veg. A photo sure of non-veg on a food marked veg asks the supplier to check *(proposed)* | Must |
| FR-5 | A low-confidence suggestion is marked and left for the person to choose, showing the guess | Must |
| FR-6 | The expiry deadline is shown before the donor confirms | Must |
| FR-7 | Only batches the donor has confirmed enter matching | Must |
| FR-8 | Confirming a `people` batch needs a tick that the food is untouched and safe to eat *(proposed)* | Should |
| FR-9 | A donor sees their batches with status and pickup time | Must |
| FR-10 | A receiver sets its capacity and receiving hours. An NGO also sets the diet it accepts (veg only, or any) | Must |
| FR-11 | A receiver sees each offer: donor, food, quantity, deadline and estimated travel time | Must |
| FR-12 | A receiver accepts or rejects each offer. An unanswered offer lapses (time limit open) | Must |
| FR-13 | A receiver confirms the quantity received, which may be less than offered. More than offered is refused, allowing half a meal of rounding *(proposed)* | Must |
| FR-14 | The coordinator runs matching. Every match goes to a receiver for the batch's tier, fits its capacity and receiving hours (and an NGO's diet), uses a suitable vehicle that may carry it (insulated for perishable food for people; whose vehicle, FR-38) and can arrive before the deadline | Must |
| FR-15 | Matching may split a batch across receivers. No offer is smaller than half a meal, 0.2 kg *(proposed)* | Must |
| FR-16 | Matching delivers as much food to people as it can, then as much food overall, then prefers shorter distances *(proposed)* | Must |
| FR-17 | Food from rejected, lapsed and dropped matches returns to the batch for the next run, and is not offered to the same receiver again *(the second part is proposed)* | Must |
| FR-18 | The coordinator gives accepted matches to drivers (FR-39), and the app orders each vehicle's pickups and drop-offs within its capacity, the receivers' hours and the deadlines. Compost travels only in waste vehicles, which carry nothing else. Later pickups keep the times already planned. Loading and unloading take 5 minutes each *(proposed)* | Must |
| FR-19 | An accepted match that no vehicle can deliver in time is shown to the coordinator, who can drop it, so its food is matched again *(proposed)*. One that no driver can take yet, such as a receiver opening more than 3 hours from now, is listed as waiting *(proposed)* | Should |
| FR-20 | A waste-avoided counter adds up received quantity for each tier (kg, plus meals for people), and CO2e only with a cited factor | Must |
| FR-21 | The coordinator sees why an open batch has no match *(proposed)* | Could |
| FR-22 | A map on the Routes screen *(proposed; built for the coordinator's selection, FR-39)* | Could |
| FR-23 | The database is seeded from synthetic CSV files: about 30 donors, 20 NGOs and 28 vehicles (one insulated van for each NGO, 6 shared vans and 2 waste vehicles), plus 5 animal shelters, 3 compost units *(the counts of vehicles, shelters and compost units are proposed)*, and 15 sample batches. Bad rows are rejected with a clear message | Must |
| FR-24 | Every batch has a tier chosen by the donor. No model chooses it | Must |
| FR-25 | An `animals` batch needs a feed check ticked by the donor: no onion, garlic, chocolate or mould, and not heavily oiled or spiced. Food that fails it can only go to compost | Must |
| FR-26 | A batch past its deadline can be moved down a tier (to `animals` or `compost`) when the donor *(who confirms is proposed)* confirms it. A move needs the new tier's ticks (FR-25, FR-27). The app never moves food by itself | Must |
| FR-27 | `animals` and `compost` batches need a tick that packaging and cutlery are removed *(proposed)* | Should |
| FR-28 | A photo also gives a rough size (small, medium or large, as a kg range). A typed quantity outside that range shows a warning that asks the supplier to check it. The supplier can still post, so a person decides *(proposed)* | Should |
| FR-29 | A driver picks a vehicle and shares the phone's GPS position while on duty. Sharing starts and stops only when the driver says so; the app keeps the latest position only | Should |
| FR-30 | A supplier sees where the vehicle for an accepted, planned match is, how far it is in minutes, and an estimated pickup time next to the planned one, until the food is picked up. A position older than 5 minutes, or rougher than 500 m, is not used, and the screen says which *(proposed)* | Should |
| FR-31 | A receiver sees the same for the drop-off. Before the pickup, the estimate counts the pickup stop first *(proposed)* | Should |
| FR-32 | A driver marks a pickup done. The supplier then sees "Picked up" *(proposed)* | Should |
| FR-33 | The hosted app (`FOOD_AUTH=on`) shows a sign-in page first. An account has one role and acts for one donor, receiver or vehicle, and sees nothing else. Five wrong passwords lock the account for 5 minutes. There are 2 demo accounts for each role, made by `python -m store.auth` *(proposed)* | Should |
| FR-34 | An admin adds, changes and removes donors, receivers and vehicles, with every rule of the database still applied. An admin also sees what the database holds, exports each data table as a CSV file, removes a batch with its offers, and drops an offer or delivery that has not happened *(proposed)* | Should |
| FR-35 | An admin makes accounts, gives an account a new password (shown once), unlocks it and removes it, but never removes their own account or the last admin *(proposed)* | Should |
| FR-36 | A change that would break a delivery is refused: a receiver's type and a vehicle's use are fixed once made, a vehicle's capacity and insulation are fixed while a delivery is planned for it, a row with history cannot be removed, and a batch with received food stays, because the waste-avoided total counts it *(proposed)* | Should |
| FR-37 | A supplier can say several foods in one recording, in a chosen language: English, Tamil or Hindi. The recorder stops by itself after a pause. Any variety of a dish is filed under its common category. Veg or non-veg is read from the meal: veg is filled only when the supplier says it or the dish is never made with meat. A cooked time said fills the time. The supplier chooses the tier. The words are turned into text on this computer, each food becomes a line the supplier checks, and the checked lines are posted together or not at all. The text heard and what was posted are logged on this computer ([voice intake design](docs/superpowers/specs/2026-11-30-voice-intake-design.md)) | Must |
| FR-38 | A vehicle belongs to one NGO (its own driver) or is shared. An NGO with vehicles of its own is served only by them; other receivers by shared ones. Only food vehicles can belong to an NGO, and an admin sets it *(proposed)* | Must |
| FR-39 | The coordinator picks a driver and sees the accepted pickups that vehicle can take, with the best plan ticked and the 3 best marked (under 30 minutes to spare first, then the soonest reached). They tick any number, see the order, times and route, and accept them all or none. The Matches tab says how many accepted deliveries still need a driver. Nothing reaches a driver without Accept *(proposed)* | Must |
| FR-40 | A driver sees the next stop on a map with the route, its distance and time, a button that opens Google Maps directions and **Picked up**, then the later stops in order. Without a good position the distance is from the last pickup, else from the vehicle's base *(proposed)* | Must |
| FR-41 | A supplier can add more foods under the typed form and on the spoken list. Each added food has its own fields and photo, and can be left out. All are confirmed together or none, with the safety ticks of every tier among them *(proposed)* | Must |

## 5. Data

| Record | Fields |
|---|---|
| Donor | name, location |
| Receiver | name, location, type (NGO, animal shelter, compost unit), capacity, receiving hours, diet accepted (NGOs) |
| Vehicle | capacity, insulated or not, use (food or waste), start location *(proposed)* |
| Batch | donor, tier, category, diet, quantity, cooked time, storage, feed check, expiry deadline, status |
| Match | batch, receiver, quantity, status, received quantity, offered time, vehicle, planned pickup and delivery times, picked-up time |
| Vehicle position | vehicle, latitude, longitude, accuracy, time received (one row per vehicle, the latest) |
| Account | username, role, what it acts for (a donor, receiver or vehicle; no one for a coordinator or admin), password hash, wrong tries, lock time |

Food vehicles carry both `people` and `animals` batches *(proposed)*. Quantities are stored in
kg; food for people is also shown in meals, at 0.4 kg per meal (unverified). The categories
are `cooked_meal`, `gravy_dairy`, `cut_fruit`, `bread`, `produce` and `scraps`, and scraps go
only to compost.

## 6. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-1 | Runs end to end with no API key |
| NFR-2 | Free tools only: Python, PuLP, OR-Tools, Streamlit, SQLite |
| NFR-3 | Routes solve in under 10 s on the sample data |
| NFR-4 | Tests run offline |
| NFR-5 | Photos are of food only. A photo or a voice recording is read in memory and not saved, and goes only to machines we run: the computer running the app, or the model server it is set to use (`FOOD_MODEL_URL`, over https, with a shared secret). Never to a third party *(wording changed 2026-12-01 for the hosted app; to be agreed with the team)* |
| NFR-6 | API keys come from environment variables and are never committed |
| NFR-7 | Synthetic data and AI suggestions are labelled as such on screen |
| NFR-8 | A driver's position is stored only as the latest one, in the app's database (this computer, or Supabase when `FOOD_DB` names it), and is shown only through an accepted match; a position older than 5 minutes, or rougher than 500 m, is not shown. The Driver and Coordinator maps send the points of a route, which can include that position, to the road service (NFR-11) |
| NFR-9 | The database is SQLite on this computer unless `FOOD_DB` is a `postgresql://` address; the Supabase address, with its password, lives only in `.env`, and the app's login has no rights on any other app's tables |
| NFR-10 | Passwords are stored only as salted scrypt hashes. The demo passwords are saved in `demo-logins.txt`, which git and the Docker image leave out |
| NFR-11 | The road line comes from the public OSRM demo server: coordinates only, never names, at most one request a second, a straight line when there is no answer, and off with `FOOD_ROADS=off`. Directions open in Google Maps only when someone taps the button |

## 7. Success criteria

- The demo runs end to end on the sample data.
- A test checks that every match meets FR-14 and every route meets FR-18.
- One batch goes from supplier post to receiver receipt through the three interfaces, and the
  counter moves.
- A batch past its people deadline is moved down after confirmation, and matched to an animal
  shelter or compost unit.
- Routes solve in under 10 s.
- Text intake gets quantity, category and diet right on 10 sample phrases, scored by hand.
- Photo intake's top-1 category accuracy on about 50 hand-labelled photos is reported as
  measured.

## 8. Open questions

Kept in one place: [plan.md](plan.md).
