# sur⁺: plan

Status, phases and open decisions. What to build: [requirement.md](requirement.md). Reasoning
and architecture: the
[design doc](docs/superpowers/specs/2026-11-30-food-surplus-matching-design.md).
Last updated: 2026-11-30.

## Current focus

Voice intake (Phase 7) is built on branch `feat/voice-intake` and waits for the user's test.
The screens are redrawn in the monochrome Ledger look and the app is named sur⁺ (branch
`feat/ledger-redesign`, see Redesign below). Phases 0 to 6 are built: a batch goes from a supplier's post (typed by hand, or filled from a
message or a photo) through matching, acceptance and pickup routes to a receiver's receipt,
and the waste counter moves. Next: the team reviews and merges the open pull requests, scores
text intake on real messages, and checks the photo labels before measuring the accuracy
again. The tier hours, the feed check, 0.4 kg per meal and 5 minutes of loading are
unverified placeholders (open question 1).

## Phases

| Phase | Scope | Status |
|---|---|---|
| 0 | Repo, project docs, design approval, scaffold | done |
| 1 | Sample data and shelf-life | done |
| 2 | Matching (PuLP) | done |
| 3 | Routing (OR-Tools) | done |
| 4 | Three interfaces and waste counter | done |
| 5 | AI-2: text intake | built, hand scoring open |
| 6 | AI-1: photo recognition | tuned, label check open: 82% category top-1 on a held-out half (28 public photos) |
| 7 | AI-3: voice intake | built, the user's test open |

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

- [x] Suggestion logic (`intake/photo_classifier.py`): phrases for each category and diet,
  a confidence from the scores, and a review flag below 0.75 (tuned, see below). Tested with a
  stand-in scorer.
- [x] The CLIP scorer (`intake/clip_scorer.py`): `openai/clip-vit-base-patch32`, in the optional
  `photo` extra (`uv sync --extra photo`). The first call downloads the model (about 600 MB);
  later loads use the saved copy without asking the network. It turns a phone photo upright from
  its rotation tag. Scored on 60 food photos, below. Its test with the real model runs only
  where the model is already downloaded.
- [x] Photo upload on Post surplus (`ui/supplier.py`): fills only empty fields it is sure
  about (0.75 or more, the same line that shows the "Not sure" warning), never veg, so it never
  replaces a typed message or the person's choice. It shows the confidence, and a low one
  asks the person to check. It never picks the tier. A scraps photo is offered on the Compost
  tier. Without the `photo` extra it says how to turn it on. Uploads are capped at 20 MB
  (`.streamlit/config.toml`). Tried in the running app with the real model after the merge of
  Phase 3, 5 and 6 (drawn cards, not food): a photo alone filled a sure category and left an
  unsure diet empty with "maybe Veg"; a photo after a typed message left the message's
  category, diet and amount alone. The first photo took up to 2 minutes while the model loaded,
  the next under 15 s (before the loading fix, below).
- [x] Rough size from the photo (FR-28): small, medium or large, as a kg range (0.4 to 3, 2 to
  30, 20 and up; placeholders). A typed quantity outside it warns under the quantity box,
  names the range in kg (and meals for people) and asks the supplier to check; they can
  still post. A size guess under 0.6 confidence says nothing. Its accuracy is unmeasured: CLIP
  has no sense of scale, so it needs the labelled photos too.
- [x] The accuracy script (`intake/measure_photos.py`): scores the photos listed in
  `data/photos/labels.csv` (columns `file,category,diet` and an optional `kg`) and prints the
  category top-1 accuracy, diet accuracy, how many wrong answers were not flagged for review,
  the mix-ups and the size check. Run: `uv run --extra photo python -m intake.measure_photos`;
  add `--split tune` or `--split test` to score one half (see the next items).
- [x] 60 labelled food photos in `data/photos/` (git-ignored) and the measured result below.
  They are public photos from Wikimedia Commons (CC BY-SA, CC BY, CC0 or public domain; authors
  and links in `data/photos/SOURCES.csv`, needed if any is ever shown). 98 were found by search
  and every one was checked by eye for the right food and no people; 60 were kept. Claude set
  the labels (from the search, corrected by eye); no team member has checked them yet.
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
- A team member has to check the photo labels: the plan asks for hand-labelled photos, and
  Claude set these. A few real donor photos (kept outside OneDrive) would also say how far the
  public-photo numbers carry over.
- The tuned setup is measured on 28 photos, not the "about 50" the criterion names; the 80% on
  all 60 is for the first phrases.
- No "not food" answer: the model must pick one of the phrases. A plain orange square scored
  0.71 for category and 0.75 for diet with the first phrases, and 0.90 and 0.83 with the new
  ones, so it now fills both fields.
- The size ranges (0.4 to 3, 2 to 30, 20 and up kg) are still placeholders: the photos have no
  true kg, so they are not measured.

Done when top-1 accuracy on about 50 hand-labelled photos is reported as measured: not yet.
No team member has checked the labels, and the tuned score is on 28 photos.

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

## Phase 7: AI-3 voice intake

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
| 2026-11-30 | Voice: Whisper large-v3-turbo on this computer, several foods per recording, one Post for the checked list, recordings not saved, their text logged. |
| 2026-12-01 | Voice: the supplier chooses the language (detection dropped); the recorder stops after a pause; veg filled only for a clearly vegetarian meal and a spoken time filled, for spoken food only. |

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
