# sur⁺: plan

Status, phases and open decisions. What to build: [requirement.md](requirement.md). Reasoning
and architecture: the
[design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).
Last updated: 2026-12-01.

## Current focus

NGO drivers, the coordinator's selection screen and the driver map (Phase 12) are built on
branch `feat/driver-dispatch`; the Supabase database still needs its new column and drivers.
Voice intake (Phase 11) is in `main` and waits for the user's test. Phases 0 to 10 are in
`main`: a batch goes from a supplier's post (typed, or filled from a message, a photo or a
recording) through matching, acceptance and a route to a receiver's receipt, and the waste
counter moves. Next: score text intake on real messages and check the photo labels. The tier
hours, the feed check, 0.4 kg per meal and 5 minutes of loading are unverified placeholders
(open question 1).

## Phases

| Phase | Scope | Status |
|---|---|---|
| 0 | Repo, project docs, design approval, scaffold | done |
| 1 | Sample data and shelf-life | done |
| 2 | Matching (PuLP) | done |
| 3 | Routing (OR-Tools) | done |
| 4 | Three interfaces and waste counter | done |
| 5 | AI-2: text intake | built, hand scoring open |
| 6 | AI-1: photo recognition | done: a classifier trained on 562 public photos scores 95% category and 91% diet on 74 never-seen ones; label check open, size unmeasured |
| 7 | Vehicle tracking: a driver's phone shares its GPS position | built and checked with a faked phone; real phone open |
| 8 | The database in Supabase (schema `sur`), SQLite still the default | built, tested and run on Supabase; password to rotate, Receiver screen not yet looked at there |
| 9 | Hosting: a sign-in page with demo logins, and a Docker image | built; the image ran here and was signed in to; not live until someone makes the host account |
| 10 | The Admin panel: manage the data and the accounts | built and tested; used in a browser on Supabase; not tried on a real phone |
| 11 | AI-3: voice intake | built, the user's test open |
| 12 | NGO drivers, coordinator selection and the driver map | built and tried on this computer; Supabase upgrade and a real phone open |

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

- [x] Suggestion logic (`intake/photo_classifier.py`): phrases for the category, the diet, a rough
  size and "is it food", all scored in one model call. A confidence under 0.75 asks for a check
  (tuned, see below); a photo under 0.5 for "food" fills nothing and says it does not look like
  food. Tested with a stand-in scorer.
- [x] The CLIP scorer (`intake/clip_scorer.py`): `openai/clip-vit-base-patch32`, in the optional
  `photo` extra (`uv sync --extra photo`). The first call downloads the model (about 600 MB);
  later loads use the saved copy without asking the network. It turns a phone photo upright from
  its rotation tag. Scored on 134 food photos (60 and 74), below. Its test with the real model runs only
  where the model is already downloaded.
- [x] Photo upload on Post surplus (`ui/food_photo.py`, also on each food card): fills only empty fields it is sure
  about (0.75 or more, the same line that shows the "Not sure" warning), never veg, so it never
  replaces a typed message or the person's choice. It shows the confidence, and a low one
  asks the person to check. A photo that does not look like food fills nothing and says so. It
  never picks the tier. A scraps photo is offered on the Compost
  tier. Without the `photo` extra it says how to turn it on. Uploads are capped at 20 MB
  (`.streamlit/config.toml`). Tried in the running app with the real model after the merge of
  Phase 3, 5 and 6 (drawn cards, not food): a photo alone filled a sure category and left an
  unsure diet empty with "maybe Veg"; a photo after a typed message left the message's
  category, diet and amount alone. The first photo took up to 2 minutes while the model loaded,
  the next under 15 s (before the loading fix, below).
- [x] Rough size from the photo (FR-28): small, medium or large, as a kg range (0.4 to 3, 2 to
  30, 20 and up; placeholders). A typed quantity outside it warns under the quantity box: it
  names the range in kg (and meals for people) and asks for a different photo or a check, but
  never says what quantity to enter; the supplier can still post. A size guess under 0.6
  confidence says nothing. **Not measured, and not measurable with these photos:** CLIP has no
  sense of scale, and none of the public photos has a known weight. The weights in Commons
  titles turned out to be tins, graphs, recipes and a 5 kg iron weight. To measure it: weigh 30
  or more portions, photograph each, put the weight in the `kg` column of a `labels.csv` and run
  the script, which reports how often the true weight falls inside the guessed range.
- [x] The accuracy script (`intake/measure_photos.py`): scores the photos listed in a
  `labels.csv` (columns `file,category,diet` and an optional `kg`; a category of `not_food`
  scores the not-food check) and prints the category top-1 accuracy, diet accuracy, how many
  wrong answers were not flagged for review, the mix-ups, the not-food check and the size check.
  Run: `uv run --extra photo python -m intake.measure_photos [labels.csv]`; add `--split tune`
  or `--split test` to score one half (see the next items).
- [x] Labelled photos, all public (Wikimedia Commons: CC BY-SA, CC BY, CC0 or public domain;
  authors and links in each folder's `SOURCES.csv`, needed if any is ever shown) and git-ignored
  in `data/photos*/`: 60 food photos and 31 not-food photos in `data/photos/`, and 74 fresh
  food photos in `data/photos_fresh/` that nothing was tuned on. Every photo found was checked
  by eye for the right food and no people (kept 60 of 98, 31 of 40 and 74 of 125). Claude set
  the labels. A second look at the riskiest 31 at a larger size found one wrong, a leftover plate
  with a sausage, now non-veg; that moved one photo between the halves, so the halves are now 33
  and 27. A team member can check every label in a few minutes: `uv run python -m
  intake.review_labels` writes `data/photos/review.html` with each photo, its label as dropdowns
  and a button that saves a corrected `labels.csv`. Nobody on the team has done that yet.
- [x] Tune the phrases and the review line without grading on the photos used to tune. The photos
  are split in half by `--split`: within each category and diet, sorted by file name, the first
  half tunes and the rest tests (32 and 28 photos). The baseline on the test half was taken
  before any change. Four category phrase sets and three diet sets were tried on the tune half
  only. New category phrases won (27 to 30 of 32 there): each names what tells it from its
  look-alike, "cut" against "whole", and scraps as waste, peels and mould. No diet set beat the
  current one, so diet is unchanged. The review line moved from 0.6, which caught none of the tune
  half's 4 wrong answers, to 0.75, the lowest line leaving at most 1 undetected. The test half
  was then scored once. I had already seen the whole set's errors from the first run, so treat
  the gain as slightly optimistic.

- [x] Train a classifier on public photos (`intake/train_photos.py`, `intake/photo_head.py`).
  CLIP stays as it is; a logistic regression learns from its 512-number vector for each photo
  three things: the category, the diet and food-or-not. A rare class counts as much as a common
  one, and the strength is chosen by 5-fold cross-validation on the training photos only. It is
  saved as `intake/photo_head.json` (numbers only). The app uses it when that file is there, and
  the hand-written phrases when it is not; size still comes from the phrases. You asked for 500
  photos; 562 were ready after checking, so all were used (496 food, 66 not food). They came from
  about 710 found by search. The old model's guess was compared with each search label: the
  316 that agreed were accepted, and the 324 that disagreed, looked non-food or had a person in
  frame were checked by eye, keeping the hard ones, which are what it needs to learn from. A
  non-veg label also needs a meat or egg word in the photo's title. 9 near-duplicates were
  dropped, 2 of them of test photos. Test photos: the 74 fresh food photos and 41 non-food
  photos, none trained on. Train: `uv run --extra photo python -m intake.train_photos
  data/photos_train/labels.csv --out intake/photo_head.json`; score: `measure_photos ... --head
  intake/photo_head.json`.

**The trained head against the phrases, on photos neither was trained or tuned on (2026-11-30):**

| | Phrases | Trained head |
|---|---|---|
| Category, 74 food photos | 68 of 74 (92%) | 70 of 74 (95%) |
| Diet | 59 of 74 (80%) | 67 of 74 (91%) |
| Non-veg dishes found, of 17 | 5 | 13 |
| Flagged for review | 25 of 74 | 19 of 74 |
| Wrong and not flagged | 11 of 74 | 4 of 74 |
| Real food refused as "not food" | 0 of 74 | 1 of 74 (a banana peel on a seat) |
| Non-food caught, 41 photos | 23 (56%) | 40 (98%) |
| Plain orange, white, black, red squares | accepted, and filled a diet | all refused, nothing filled |

Tried in the running app with real photos: a chapati read as bread at 98%, a mutton biryani read
as non-veg and the form filled Non-veg (the phrases called that photo veg), a laptop and a flat
orange square both refused with "This does not look like food".

Read it with care. Cross-validation on the training photos said 90% category and 91% diet, which
flatters it because look-alike photos land in different folds; the table above is the real test.
A check for look-alikes found no test photo with a near-twin in training (the closest was a
cosine of 0.953, and only 7 of 74 passed 0.90). Training and test photos all come from one
source and one way of searching, so real donor photos may score lower. Still wrong: 3 non-veg
dishes called veg with 84 to 97% confidence and no flag (an egg biryani and two fish curries),
two scraps photos (candied peel, roasted potato) and a mango called cut fruit. The 380 accepted
without a look were ones the old model already got right, so the set leans easy.
The 91 and 74 and 562 are all labelled by Claude. `intake/photo_head.json` holds numbers learned
from CC BY-SA, CC BY, CC0 and public-domain photos (sources in `data/photos_train/SOURCES.csv`);
whether that counts as an adaptation under ShareAlike is a licence question for the team before
the file is committed or shared.

**Phrases alone on the 74 never-seen photos, before the trained head (2026-11-30):**

| | |
|---|---|
| Category top-1 accuracy | 68 of 74 (92%) |
| Diet accuracy | 59 of 74 (80%) |
| Flagged for review | 25 of 74 (34%) |
| Wrong and not flagged | 11 of 74 (15%) |
| Food wrongly called not food | 0 of 74 |

By category: bread 8 of 9, cooked_meal 14 of 15, cut_fruit 13 of 13, gravy_dairy 17 of 17,
produce 10 of 13, scraps 6 of 7. Category is the solid part. **Diet is not.** Of the 17 non-veg
dishes, 12 were called veg, and 7 of those were not flagged (chicken fried rice at 98% veg,
mutton biryani at 94%); veg dishes were right 54 of 57. A photo model cannot see small pieces
of meat, so a "veg" guess from a photo means little. The app never fills veg and only shows it
as a guess, so the harm is a misleading "maybe Veg". One fix was tried: Indian-food wording for
the diet phrases, chosen on the old 60 photos (it found 12 of 13 non-veg there). On the 74 it
found 9 of 17 non-veg, up from 5, but wrongly called 12 more veg dishes non-veg, so diet fell
from 59 to 51 right. Not adopted.

**The not-food check** (phrases and the 0.5 line picked on the tune half: 33 food and 16
not-food photos, where 14 of 16 were caught and no food refused; no variant beat it by 2
photos). On the held-out half it caught 7 of 15 not-food photos (47%) and refused 0 of 27 food
photos; on the 74 fresh photos it refused 0. It catches animals, scenes and crowds but misses
objects: a laptop, bottles, a stack of books and a nebula scored 60 to 98% food. The tune half
held mostly the easy animals and scenes, so its 88% overstated it. In 134 food photos it has
never refused real food, so where it fires it only adds a warning.

Older results, kept for the record. The two tables below were measured before the second look
fixed a label (the halves were then 32 and 28), so they are left as they were.

**Result on the held-out half (28 photos, 2026-11-30):**

| | Before tuning | After tuning |
|---|---|---|
| Category top-1 accuracy | 21 of 28 (75%) | 23 of 28 (82%) |
| Diet accuracy | 24 of 28 (86%) | 24 of 28 (86%) |
| Flagged for review | 5 of 28 (18%), line 0.6 | 13 of 28 (46%), line 0.75 |
| Wrong and not flagged | 6 of 28 | 3 of 28 |

Two more photos right is inside the noise of 28 photos. The clearer gain is that the review
line now catches more: of the 8 photos with a wrong answer, 5 are flagged. The cost is that
nearly half of all photos show the "Not sure" warning, and only 5 of those 13 were really
wrong. A person still confirms every batch, so a flag only asks for a check. By category after
tuning: bread 3 of 3, cooked_meal 3 of 5, cut_fruit 6 of 6, gravy_dairy 5 of 5, produce 4 of 5,
scraps 2 of 4. Still wrong: two veg thalis called gravy, mouldy bread and a banana peel (scraps),
a banana bunch called scraps, and two non-veg rice dishes called veg. The whole set is not
re-scored, since half of it was used to tune.

**Baseline before tuning, all 60 photos (2026-11-30, first phrases, line 0.6):**

| | |
|---|---|
| Category top-1 accuracy | 48 of 60 (80%) |
| Diet accuracy | 54 of 60 (90%) |
| Flagged for review | 10 of 60 |
| Wrong and not flagged | 10 of 60 |

By category: bread 7 of 7, cooked_meal 11 of 11, cut_fruit 12 of 12, gravy_dairy 8 of 12,
produce 7 of 10, scraps 3 of 8. Weak spots: whole bananas were called cut fruit (3 produce),
banana peels and mouldy bread were called cut fruit and bread (5 scraps), some curries were
called cooked meal. Diet: 3 non-veg rice dishes were called veg, and mouldy bread and compost were
called non-veg. Not measured: the size ranges (the photos have no true kg).

Read it with care. These are tidy public photos, not kitchen leftovers, so real donor photos
will probably score lower. Each category has 7 to 12 photos, so one photo moves it 8 to 14
points. `data/photos/` sits in a OneDrive folder on this machine and may sync to the cloud:
harmless for these, but a donor's photos would leave the computer (NFR-5), so keep any real
ones outside OneDrive.

The diet phrases name no "no meat", because CLIP ignores negation: with it, MUTTON BIRYANI was
called veg at 0.96.

Checked again after TARUN's photo fixes were merged (2026-11-30): the held-out half was
re-scored with phone rotation tags read, and the numbers did not change (23 of 28, 24 of 28,
13 flagged, 3 not flagged). These photos are Commons thumbnails with no rotation tags, so they
do not exercise that fix; a unit test does. The photo form was also tried with the real model,
not a stand-in (see the upload item).

**Real model on a second computer (2026-11-30, drawn pictures only, so nothing here measures
accuracy on food):**

- `uv sync --extra photo` added 43 packages, about 3 GB. All 249 tests pass, none skipped.
- Through the post form (upload box stood in), the photo left a category from a message
  alone, showed the size warning, and answered a broken file with a message. Before the tuning
  was merged, an upload in the running app filled the empty category and diet and marked both
  as suggested.
- The first call took 49 s with the download, and each photo took under 2 s on the processor.
- Found, and fixed the same day (`fixlog.md`): loading took 77 s with the internet cut off
  (simulated) or behind an untrusted certificate, each load asked the network, and the first
  download held the weights twice (1.2 GB). The saved copy is now loaded alone: 3 s with no
  internet, and no requests. A half-downloaded copy, which could load without an error and
  read every word wrong, is downloaded again or refused.
- The first use still needs internet (without it the app gives up after about 26 s), so add
  one photo while online before a demo. That first download was not re-run after the fix.
- With the tuned phrases and the 0.75 line, nine of ten drawn pictures were still called
  non-veg, and seven of them filled non-veg. A drawn flatbread filled bread and left the diet
  empty. Real food photos have to show whether this lean matters.

Still open, none of it blocking:
- A team member has to check the photo labels with the review page: the plan asks for
  hand-labelled photos, and Claude set these. A few real donor photos (kept outside OneDrive)
  would also say how far the public-photo numbers carry over.
- The size ranges (0.4 to 3, 2 to 30, 20 and up kg) are unmeasured. The protocol is in the size
  item: weigh and photograph portions.
- The diet guess is much better with the trained head (91%, 13 of 17 non-veg found) but not
  solved: egg and fish dishes still get called veg with high confidence. Decide whether to keep
  showing a photo's "maybe Veg". More non-veg photos, especially egg and fish, would help most.
- Real donor photos, not public ones, are the true test; a head trained on them would fit them.
- Whether `intake/photo_head.json` may be committed and shared (the licence note above).
- Closed by the trained head: the not-food check used to miss about half of non-food photos, and
  a plain orange square was accepted and filled both the category and the diet. With the head
  it catches 98% of 41 held-out non-food photos and refuses flat squares. Without the file, the
  app falls back to the phrases and those gaps return.

Done when top-1 accuracy on about 50 hand-labelled photos is reported as measured: met, 95% for
the trained head and 92% for the phrases, on 74 never-seen photos. It is hand-labelled only once
a team member has checked the labels.

## Phase 7: vehicle tracking

Asked for on 2026-12-01: real GPS from the driver's phone, so suppliers and receivers see where
the vehicle is and when it arrives. [Design](docs/superpowers/specs/2026-12-01-vehicle-tracking-design.md).
FR-29 to FR-32, NFR-8. Lifts the non-goals "driver screen" and "GPS tracking".

- [x] Schema 4: `vehicle_positions` and `matches.picked_up_at`
- [x] Arrival estimates from a position along a vehicle's remaining stops
- [x] Driver screen: share location, mark pickups
- [x] Supplier and receiver see the van, the minutes away and the estimated time, refreshing
- [x] Checked in a browser with a faked moving phone, and at 375 px
- [ ] Try it on a real phone over HTTPS (steps in `skill.md`)

Known gaps, none of which breaks a rule:

- The app has no login, so anyone who can open it can post a position for any vehicle. It
  stays on localhost unless someone opens it on purpose.
- Estimates are straight lines at 25 km/h, like the planner, and ignore a receiver's opening
  time; the planned time is shown beside them.
- A phone that locks, or a tab sent to the background, usually stops sharing. A driver who
  switches vehicle while sharing leaves the old vehicle's position up for 5 minutes.
- The map's tiles come from the map provider, which learns roughly which area is viewed.
- The coordinator's Routes tab does not show vehicle positions.

## Phase 8: the database in Supabase

Asked for on 2026-12-01: connect the app to Supabase and hold everything together, in a schema
of its own. [Design](docs/superpowers/specs/2026-12-01-supabase-database-design.md). NFR-9.

- [x] Schema `sur` (and `sur_test` for the tests) and a login, `sur_app`, in the `lore_mvp`
  project. The free plan allows 2 active projects, so a new one was refused
- [x] `store/cloud.py`: Postgres answers the calls the app makes on SQLite. `FOOD_DB` may be a
  `postgresql://` address; SQLite stays the default. 335 tests pass, none needing a server
- [x] The tables written for Postgres, checked on Supabase in a transaction that was rolled back
- [x] The `sur_app` password is set and the address is in `.env` (`.env.example`)
- [x] Sample data loaded into `sur`; the 7 live tests in `tests/test_cloud.py` pass on `sur_test`
  (they found one query Postgres refused, see `fixlog.md`)
- [x] The app ran on Supabase: the Driver screen shared a faked phone's position, the supplier
  saw the arrival time and the van on the map refreshing, and Stop sharing deleted the row
- [ ] The Receiver screen on Supabase in a browser (it is covered by tests, not looked at)
- [ ] Rotate the `sur_app` password: this one passed through a chat transcript

Known gaps, none of which breaks a rule:

- The project is shared with the Lore MVP, and `sur_app` can reach what every login there can
  (the two pg_net queue tables). Upgrading Folio would allow a project of its own.
- Every screen opens a new connection, so it is slower than on SQLite. A pool would help.
- Positions and the sample places now leave the computer when `FOOD_DB` is set. They are
  synthetic.
- The login has no password in any file; the address lives in `.env`, which git ignores.

## Phase 9: hosting and logins

Asked for on 2026-12-01: run sur⁺ in Vercel and make it live. A Docker host (Render or Railway)
was built first, on the belief that Vercel cannot run a Streamlit server; that was out of date
(Vercel now runs Python WebSockets, in beta), so it was deployed on Vercel too. Both sit behind a
sign-in page with 2 demo logins for each role.
[Design](docs/superpowers/specs/2026-12-01-hosting-and-login-design.md). FR-33, NFR-10.

- [x] `users` table (schema 5), salted scrypt hashes, a lockout, 8 demo accounts
  (`python -m store.auth`, saved to `demo-logins.txt`, which git ignores)
- [x] The sign-in page and a signed-in shell: role and party fixed by the account, Sign out.
  `FOOD_AUTH=on` turns it on; left off, the local demo is unchanged
- [x] `Dockerfile`, `.dockerignore`, `render.yaml`. The image ran here against Supabase, as a
  normal user, with no `.env` or logins file inside, and a login worked in a browser
- [x] The 8 demo accounts exist in the Supabase `sur` schema (the sample data was rebuilt)
- [x] The `sur_app` password was rotated and the new address is the `FOOD_DB` setting on Vercel
- [x] Deployed on Vercel (`serve.py`, `vercel.json`; steps in `skill.md`):
  https://sur-plus-three.vercel.app, region `bom1`. Its logs showed an unwritable home folder, a
  table lock, 404 downloads and a sign-in lost at the 5-minute cut; all four were fixed and
  redeployed (`fixlog.md`). The redeployed logs hold no errors for the sign-in page. Not yet
  checked live while signed in
- [ ] Check the live site signed in: stay signed in past 6 minutes, each role's screen, the Admin
  CSV buttons, the driver's GPS over https on a phone
- [x] Photo and voice on Vercel: a model server (`modelserver/`, `intake/model_client.py`), and a
  photo picked in the page instead of uploaded when `FOOD_MODEL_URL` is set. Built and tested
  here, including the real server with the real models on this computer
- [ ] Host the model server for the live site, set `FOOD_MODEL_URL` and `FOOD_MODEL_TOKEN` on
  Vercel, redeploy, then try a photo and a recording there. Not done: a free Hugging Face
  Space is gone (Docker Spaces now need PRO, 402), and a free tunnel to a PC dropped twice in
  about 30 minutes (`skill.md`). The live site's `FOOD_MODEL_URL` points at a dead tunnel
- [ ] The team agrees the wording of NFR-5 (photos and recordings go to our own machines only)
- [ ] A Docker host (Render or Railway) was not set up
- [x] Everything on one computer (2026-12-01): `run-local.ps1` and two Desktop shortcuts start the
  app with a SQLite database, CLIP, Whisper and an Ollama text model. Run in a browser here: a
  typed message and a photo filled a batch, which was posted; matching, a driver's shared position
  and the supplier's arrival time worked; Whisper heard a spoken list that the text model split
  into foods. https for a phone's GPS (`-Phone`) answers on this PC; a real phone was not tried

Known gaps, none of which breaks a rule:

- The demo passwords are shared secrets: no sign-up, change or reset.
- An account acts only for its own party because of what its screen shows; `store/actions.py`
  does not check it.
- Render's free plan sleeps when idle and has 512 MB of memory; it was not run there.
- The app and its data share the Lore MVP's Supabase project.
- Vercel's free plan cuts every connection after 5 minutes; a signed 12-hour cookie brings the
  person back. Photo suggestions and voice are off there (no PyTorch). WebSockets for Python
  functions are a beta.

## Phase 10: the Admin panel

Asked for on 2026-12-01: an admin panel for managing the overall data.
[Design](docs/superpowers/specs/2026-12-01-admin-panel-design.md). FR-34 to FR-36.

- [x] `admin` role (schema 6), with demo logins `admin1` and `admin2`
- [x] `store/manage.py`: add, change and remove donors, receivers and vehicles; accounts; remove
  a batch; drop an offer or delivery; counts; CSV export. Refusals say why and hold no name
- [x] `ui/admin.py`: Overview, Donors, Receivers, Vehicles, Accounts, Food and matches. The
  chosen tab is remembered and only it is drawn
- [x] Tests on SQLite and on Supabase (`sur_test`); the screen used in a browser on Supabase
  and at 375 px
- [ ] Try it on a real phone

Known gaps, none of which breaks a rule:

- No log of who changed what, and `admin1` and `admin2` are shared logins.
- A row with history cannot be retired, only left alone: there is no inactive flag.
- One row is changed at a time; there is no import or bulk edit.
- Nothing in `store/manage.py` checks who is calling it; the screen is only reached by an
  Admin account.

## Redesign: the Ledger look

Asked for on 2026-11-30: easy to use, simple, attractive, one colour. Mock-ups approved the
same day. [Design doc](docs/superpowers/specs/2026-11-30-ledger-redesign-design.md) and
[plan](docs/superpowers/plans/2026-11-30-ledger-redesign.md). No rule, matching, routing,
intake or database change.

- [x] Greyscale theme, a top bar in place of the sidebar, and the name sur⁺
- [x] Post surplus in three steps
- [x] Donation, offer, route and impact cards
- [x] Checked in a browser at 1280 and 375 px with long names, 10,000 kg amounts, empty data and
  1,000 batches; phone behaviour, touch size, motion and keyboard focus
- [ ] Try it on a real phone
- [x] Commit, and a pull request for review (pull request 9, on top of pull request 8)

Known gaps from the redesign checks, none of which breaks a rule:

- A receiver's capacity has no upper limit: 1,000,000 kg saves, shown as 2,500,000 meals.
- Incoming food draws every offer: 200 offers make a very long page.
- A long name is cut short in the top bar's picker and in table cells (whole when opened).
- Dropdown list rows are 40 px high, under the 44 px touch size.

## Phase 11: AI-3 voice intake

Asked for on 2026-11-30: say the food instead of typing it, several at once, in English, Tamil
or Hindi. [Design](docs/superpowers/specs/2026-11-30-voice-intake-design.md) and
[plan](docs/superpowers/plans/2026-11-30-voice-intake.md).

- [x] Whisper large-v3-turbo on this computer (processor), in the language the supplier chooses
- [x] Qwen splits the words into foods; the app reads each food's details with the word rules,
  after turning Hindi, Tamil and number words into theirs
- [x] "Or say it all" on step 1, the check list, posting all or none, and the voice log
- [ ] The user records several foods in each language in the app; results written here
- [x] Everyday Tamil spellings, litres as kg, any dish variety under its common category (after
  the user's second round of tests)
- [x] Third round (2026-12-01, the user's requests): a language choice instead of detection, a
  recorder that stops by itself, veg or non-veg from the meal, a spoken time filled, foods the
  model kept together split
- [ ] Tamil heard with spelling mistakes in the first test: watch how often words are lost.
  A Tamil-trained Whisper (vasista22/whisper-tamil-medium, free, about 3 GB) is the next
  thing to try

First test with the user's voice (2026-11-30, three recordings, before the app had the mic):
both English ones were heard word for word and the Tamil one was understandable. The language
was right all three times. The app's pipeline then listed all three foods of the first
recording correctly, the one food of each other, and the amounts and times. Hearing took 8 to
10 s a recording after the first (31 s, loading the model); reading 2 to 10 s.

Second round in the app (2026-11-30): two Tamil recordings were taken for English (scores 1.4
to 2 apart) and written as nonsense. A third was heard as Tamil with many misspellings and
"5 litres" garbled. A four-food English one was heard well but "biriyan" got no category and
litres no amount; both fixed, and it now reads as four foods with categories and amounts.

Third round: replaying the last four recordings through the new rules, both English ones gave
every food its category and amount, the Hindi one split into rice and biryani, and the Tamil one
split into rice and sambar with both amounts left empty ("six litres" was misheard). The
recorder was tried with a made-up signal, not a voice: it stopped 2.6 s after the sound ended.

A later recording (2026-12-01) lost 10 kg of biryani: Qwen wrote "biry-ani" and the exact-copy
check dropped the food. Fixed; replayed, it gives 10 kg of biryani and 10 kg of gravy. Still not
read: "before 2 hours" as a cooked time ("2 hours ago" is), and amounts whose unit was misheard.

Mishearing (2026-12-01): the recorder now filters before downsampling with the browser's noise
and echo filters off, Whisper searches five ways, and "letters" is read as litres. Checked
with test sounds; the user's voice decides whether it helps.

Asked for on 2026-12-01 (FR-41): **Add another food** on the typed form and the check screen,
and a photo box on every food card.

- [x] Built; tried in the app with a drawn picture (the real model ran on a card) and two
  foods confirmed together on a copy of the database
- [ ] The user tries it with real food photos

## Phase 12: NGO drivers and dispatch

Asked for on 2026-12-01: every NGO has its own drivers; the coordinator picks suppliers for
them, with the best choice by time and route; the driver follows a map like a delivery app,
on the existing Supabase tables. [Design](docs/superpowers/specs/2026-12-01-driver-dispatch-design.md)
(approved) and [plan](docs/superpowers/plans/2026-12-01-driver-dispatch.md). FR-38 to FR-40,
NFR-11; changes FR-14, FR-18, FR-19 and FR-23.

- [x] Schema 7: a vehicle can belong to an NGO; `python -m store.db --upgrade` keeps the rows
- [x] Matching and planning use only the vehicles that may carry each receiver's food
- [x] Coordinator Routes tab: driver picker, 3 best marked, best plan ticked, route map,
  all-or-nothing Accept; the Plan routes button is gone
- [x] Driver screen: the next stop on a map with distance, time and Google Maps directions
- [x] Road line from the public OSRM server, straight lines without it
- [x] Workflow check across all five screens (`tests/test_flows.py` and a browser walk): a
  position rougher than 500 m is not used, pickers open where the work is, and the Matches
  tab says what needs doing next
- [x] The live tests, the upgrade and the screens pass on a local Postgres 16
- [ ] Supabase: after everyone has this code, run `--upgrade --ngo-drivers` (skill.md); the
  `sur_app` login owns the tables, so it runs with `.env`
- [ ] Try it on a real phone

Known gaps, none of which breaks a rule:

- Planned times and the ranking use straight lines at 25 km/h; the road distance on the map
  can differ, and the screens say which is which.
- A pickup cannot be taken back from a driver on the Routes tab; the Admin panel can drop it.
- The public route server has no promise of uptime and allows light use only.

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
| 2026-11-30 | A batch for people can be typed in meals or kg (meals is the default); animals and compost are kg only, because a meal is not defined for them. Stored in kg either way. A typed message fills both units. |
| 2026-11-30 | The app listens on localhost only (`.streamlit/config.toml`): it has no login and now takes photo uploads. A phone demo needs `--server.address 0.0.0.0`. |
| 2026-11-30 | The app is named sur⁺. The folder, repository and package names stay. |
| 2026-11-30 | The screens use the Ledger look (black, white and grey), restyled inside Streamlit rather than rebuilt as a web front end. |
| 2026-12-01 | An Admin role manages the overall data from the app: donors, receivers and vehicles, accounts, and clean-up of food. A reset to the sample data, an audit log and a CSV import were left out. |
| 2026-12-01 | sur⁺ goes live behind a sign-in page (`FOOD_AUTH=on`, 2 demo accounts per role; the local demo stays open and offline). Vercel was asked for and built (`serve.py`): the first note that it cannot run a Streamlit server was out of date. A Docker host (Render or Railway) stays as the other route. A signed 12-hour cookie keeps people signed in across Vercel's 5-minute connection cut. |
| 2026-12-01 | The database can live in Supabase: schema `sur` in the `lore_mvp` project (a new project was refused by the free plan), reached by a login that owns only that schema. SQLite stays the default so the app runs offline and the tests need no server. |
| 2026-12-01 | Vehicle tracking uses the driver's phone GPS, not a simulation. The app keeps only the latest position, deletes it when sharing stops, and stays on localhost unless someone opens it on purpose. |
| 2026-11-30 | Voice: Whisper large-v3-turbo on this computer, several foods per recording, one Post for the checked list, recordings not saved, their text logged. |
| 2026-12-01 | Voice: the supplier chooses the language (detection dropped); the recorder stops after a pause; veg filled only for a clearly vegetarian meal and a spoken time filled, for spoken food only. |
| 2026-12-01 | Each NGO has its own drivers. The coordinator, not the app, gives pickups to a driver, after the NGO accepted the food. An NGO with no driver of its own uses the shared vans. |
| 2026-12-01 | Road lines come from the free OSRM demo server and directions from a Google Maps link; no key. Planning still uses straight lines. |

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
