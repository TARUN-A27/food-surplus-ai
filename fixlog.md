# Fix log

Newest first. One entry per non-trivial bug, written right after the fix: the root cause, not
the symptom. Library quirks (PuLP, OR-Tools, Streamlit, CLIP, LLM output) go here so nobody
rediscovers them.

## Entry format

### YYYY-MM-DD: short title (who)
- **Symptom:** what was seen, and the steps
- **Root cause:** why it happened
- **Fix:** what changed (file or commit)
- **Verify:** the check that fails if it comes back

---

### 2026-12-01: a cooked time that Whisper wrote with a full stop ("12.30") was dropped (Claude)
- **Symptom:** a spoken test through the recorder: "Chicken biryani, 20 meals, cooked at 12.30.
  Vegetable curry, 5 liters, cooked at 1 o'clock." With the text model on, food 1 got no cooked
  time; with `FOOD_TEXT_MODEL=off` the one food got 13:00, the second food's time. "12:30" and
  "12.30 pm" were read.
- **Root cause:** Whisper writes "twelve thirty" as "12.30". `heard_time` (`intake/spoken.py`)
  takes a time with no o'clock or am/pm only when it has a colon, and the loose rule for "made
  at 12" refuses a following full stop so that "made at 12.5 kg" is not read as a time. A dotted
  time matched neither.
- **Fix:** `heard_time` first rewrites "cooked, made or prepared at (or around) H.MM" as "H:MM"
  (`_DOTTED`), so it follows the rules a colon time has: the latest such time that has passed,
  and the first time said wins. Only after those words, with hour 1 to 23, minutes of exactly
  two digits 00 to 59, and no amount word (kg, meals, plates, ...) after: "made at 12.5 kg" and
  "5.30 kg of rice" stay amounts. A bare "12.30" with no "made at" before it is still not read.
- **Verify:** `tests/test_spoken.py::test_a_cooked_time_that_was_said` (the dotted rows, and
  the amounts that stay amounts) and
  `tests/test_voice_reader.py::test_a_time_written_with_a_full_stop_is_still_the_cooked_time`
  (that sentence, model on and off). Not spoken again: the "12.30" spelling is as Whisper wrote
  it in the recorder test.

### 2026-12-01: spoken food came out garbled or lost its amount (Claude)
- **Symptom:** in the user's recordings "curd" came out as "code", "litres" as "letters" (so
  the amount was left empty), "biryani" as "miryani", and some clips as nonsense.
- **Root cause (likely, from code and a test sound):** the recorder brought 48 kHz down to 16
  kHz by averaging, so a 12 kHz tone came out at a third of its strength as 4 kHz, inside the
  speech; the browser's noise and echo filters were on; Whisper took its first guess.
- **Fix:** a windowed-sinc filter before downsampling and both filters off
  (`ui/recorder.py`), beam search with 5 (`intake/speech.py`), "letters" after a number read
  as litres and more spellings of biryani (`intake/spoken.py`, `intake/text_parser.py`).
- **Verify:** `tests/test_speech.py`, `test_spoken.py`, `test_voice_reader.py`. The filter was
  checked in a browser with tones (12 kHz removed, 1 and 5 kHz kept); not with a voice.

### 2026-12-01: a posted batch showed no clear message and left the filled form on screen (Claude)
- **Symptom:** a supplier pressed Confirm batch; the page stayed on "Check and confirm" with the
  form still filled and no message at the top (the success line sat under the button for one
  run and was gone on the next). A second tap on Confirm posted the same food again.
- **Root cause:** the typed flow in `ui/supplier.py` drew `st.success` inline and did nothing
  else. Only the voice flow set `posted`, cleared its state and reran.
- **Fix:** after a post the typed flow sets `posted`, clears the wizard's fields (`_start_again`,
  the photo is left alone) and reruns: step 1, an empty form, the message at the top, and a
  pop-up (`st.dialog`, `_posted`) with the same words and an OK. The voice flow's "Posted N
  batches" message uses the same pop-up.
- **Verify:** `tests/test_app.py::test_a_posted_batch_says_so_and_returns_to_an_empty_first_step`
  walks the three steps, checks the message, the pop-up, the step and the empty fields, that OK
  closes it, and that a second Confirm posts nothing. Also seen in a browser on a throwaway
  database.

### 2026-12-01: the first Vercel run signed people out every 5 minutes and could freeze for 15 s (Claude)
- **Symptom:** on the live address a signed-in page fell back to the sign-in form at the 5-minute
  connection cut, with the old "admin1 · Admin" bar still drawn above it; the Admin CSV buttons
  gave 404; one page run waited 15 s and failed with a statement timeout.
- **Root cause:** (1) Vercel's home folder is read-only and Streamlit saves an install id there
  as each session starts. It failed (`Read-only file system` in the logs), so the session's first
  message was never sent: the page learned no session id and could not resume or clear old
  elements. (2) Every page run connected and ran `ALTER TABLE meta ENABLE ROW LEVEL SECURITY`,
  which locks the table against readers; Postgres logged two connects queued behind one open
  transaction until the 15 s timeout. (3) `st.download_button` keeps its file in one server's
  memory; Vercel runs several copies and the request reached another. (4) A sign-in kept only in
  one copy's memory is lost when the reconnect reaches another copy.
- **Fix:** `serve.py` points HOME at /tmp when it cannot be written; `store/cloud.py` makes `meta`
  only when it is missing; the Admin CSV is built in the browser (`ui/admin.py`); a signed
  12-hour cookie (`store/auth.py` remember and recall, `ui/login.py`) restores the sign-in on
  any copy. Needs `STREAMLIT_SERVER_COOKIE_SECRET` or `FOOD_SESSION_SECRET`.
- **Verify:** `tests/test_serve.py` (home folder), `tests/test_cloud.py` (a new connection is not
  held up), `tests/test_auth.py` and `tests/test_app.py` (the cookie), the Overview export test.
  Run locally: with the home folder blocked the sign-in was lost at the first cut and kept after
  the fix; killing the server and starting a new one left the open page signed in.
  Redeployed the same day: the live logs then held no errors, including at session starts. The
  signed-in screens were not checked on the live address (no password is typed there by Claude).

### 2026-12-01: a laptop's guessed location moved the driver 96 km (Claude)
- **Symptom:** sharing from a laptop saved a position accurate to about 96 km; screens took it
  as where the van was.
- **Root cause:** only a position's age was checked, never its accuracy.
- **Fix:** `route.tracking.usable` also requires 500 m or better; supplier, receiver, driver
  and planner use it (`ui/live.py`, `ui/driver.py`, `route/runs.py`).
- **Verify:** `tests/test_tracking.py` (accurate and recent); `tests/test_flows.py` (rough
  position).

### 2026-12-01: after a pickup the driver saw "0.0 km" to the drop-off (Claude)
- **Symptom:** with no usable position, "0.0 km, about 0 min from your vehicle's start" after
  marking a pickup, when the van's base was at the receiver.
- **Root cause:** without a position the distance always started at the vehicle's base, even
  after the driver had driven to a pickup.
- **Fix:** it starts at the last pickup, else the base (`ui/driver.py`).
- **Verify:** `tests/test_flows.py` (after a pickup with no good position).

### 2026-12-01: the driver picker kept saying "4 waiting" after the pickups were accepted (Claude)
- **Symptom:** on Coordinator, Routes, after Accept the closed picker still read "4 waiting"
  while the screen below said nothing was waiting for that driver.
- **Root cause:** Streamlit 1.67 keeps showing a keyed selectbox's old words when only
  `format_func` changes their text. AppTest reads the new words, so no test saw it.
- **Fix:** the picker holds only the vehicle and its NGO; the counts are a table above it
  (`ui/dispatch.py`).
- **Verify:** `tests/test_app.py`: the drivers with pickups are listed and the list follows an
  accept. In a browser, accept and read the picker.

### 2026-12-01: a spoken food and its amount disappeared (Claude)
- **Symptom:** two foods of 10 kg said in one recording; the check screen had no 10 kg of
  biryani, and the "You also said" warning named one 10 kg instead of two.
- **Root cause:** Qwen returned both foods but copied "biryani" as "biry-ani", and an item
  whose copy was not letter for letter in the text was dropped. Unplaced amounts were held in a
  set, so equal amounts counted once.
- **Fix:** copies are matched on letters and digits and the heard words kept; a skipped
  sentence with one amount becomes its own item; a dish named twice, once without an amount, is
  one item; amounts are counted each time (`intake/text_parser.py`).
- **Verify:** `tests/test_voice_reader.py`: a copy differing only in punctuation, a skipped
  sentence, two equal amounts, and the same dish cooked or kept differently.

### 2026-12-01: a running Streamlit server kept an old copy of an edited module (Claude)
- **Symptom:** after editing `ui/admin.py`, the app on Supabase still behaved like the old code:
  the chosen tab was forgotten after a change, and a debug line I added never showed. Earlier a
  new `SCHEMA_VERSION` in `store/db.py` made a running app call a rebuilt database "from an
  older version".
- **Root cause:** the server imports the modules a page uses once, and here its file watcher did
  not reload them (the project is under OneDrive, on Windows). Not our code. It cost an hour of
  chasing a layout cause that did not exist.
- **Fix:** none in the code. Restart the server after editing a module under `store/`, `ui/`,
  `route/` or `match/`, and prove the new code is live (a temporary caption) before judging
  what the browser shows.
- **Verify:** add `st.caption("DEBUG")` to the module and reload the page. If it does not
  appear, the server is stale.

### 2026-12-01: a refused action rolled back the test's own setup (Claude)
- **Symptom:** a test inserted a batch and a match, called `manage.remove_batch` and expected a
  refusal, then found the batch gone.
- **Root cause:** the test's inserts were pending in sqlite3's implicit transaction. The refusal
  was raised inside `with conn:`, which rolls back everything pending, not only its own
  statements. The app is not affected: a screen has committed before its next action.
- **Fix:** the test helpers commit after they insert, as the older ones do.
- **Verify:** `uv run pytest tests/test_manage.py -k received_food`.

### 2026-12-01: a query SQLite accepts, Postgres refuses (Claude)
- **Symptom:** on Supabase, confirming a delivery raised `GroupingError: column "b.quantity_kg"
  must appear in the GROUP BY clause or be used in an aggregate function`. SQLite ran it.
- **Root cause:** `confirm_received` selected `b.quantity_kg - COALESCE(SUM(m.quantity_kg), 0)`
  with no `GROUP BY`. SQLite lets a bare column sit beside an aggregate; Postgres does not.
  Only the live test in `tests/test_cloud.py` could show it, since the other tests use SQLite.
- **Fix:** `GROUP BY b.id` in `store/actions.py`. It is one row either way and valid on both.
- **Verify:** `uv run --extra cloud --env-file .env pytest tests/test_cloud.py -k planned_route`.

### 2026-12-01: the van was missing from the map, then the map would not follow it (Claude)
- **Symptom:** on the supplier's and receiver's screens the map showed a huge dot, or only the
  place and no van, or stayed on the first view while the van drove out of it. The role bar
  also ran off the edge of a 375 px phone once the Driver role made it four.
- **Root cause:** four things. `st.map` sizes dots in metres, so a van at the door got a dot as
  big as the map. A Streamlit map keeps the view it first drew and ignores a new centre or zoom
  sent later. Two pydeck layers without their own `id` both get the id `ScatterplotLayer`, so
  only one is drawn. And the map's world is 512 px wide at zoom 0, not the 256 of OpenStreetMap's
  scale, so a zoom worked out with 256 showed half the area and cut off the van.
- **Fix:** `ui.live._map`: pydeck with a dot of fixed pixel size per layer and a layer `id` each,
  a view centred on the stop, a zoom worked out from the van's distance (`_zoom`, with
  `WORLD_PX = 512`), and a `key` that holds the zoom so the map is drawn again when the zoom
  changes. The role buttons are smaller under 640 px (`ui/style.py`).
- **Verify:** `test_the_map_zooms_in_as_the_van_nears_and_always_holds_the_van`. In a browser,
  open a supplier with an accepted delivery while a van's position moves toward the pickup: both
  dots stay in view and the map zooms in as the van nears. At 375 px all four roles show.

### 2026-11-30: Tamil speech written as English nonsense (Claude)
- **Symptom:** a Tamil recording came back as "I have a chicken and a chicken and a chicken…",
  or as a loose English translation with the amounts gone.
- **Root cause:** Whisper's language scores were nearly tied (English won by 1.4 to 2); forced
  to English it translates or loops.
- **Fix:** the close call is flagged, "Listen again in …" hears the same recording in another
  language, and a supplier's chosen language wins close calls (`intake/speech.py`,
  `ui/voice.py`). Everyday Tamil spellings and joined words added (`intake/spoken.py`).
- **Verify:** replaced 2026-12-01: detection was removed and the supplier chooses the
  language (`tests/test_speech.py`).

### 2026-11-30: tapping a tier card's text chose nothing (Claude)
- **Symptom:** on "Who is it for?", only the title line of each card chose it; its description
  and edges did nothing.
- **Root cause:** a radio option's `<label>` holds only the circle and title; the caption is its
  sibling. Stretching the label over the card was not enough, because Streamlit draws captions
  with `opacity`, which puts them above the stretched layer.
- **Fix:** the label's `::after` covers the card with `z-index: 1` (`ui/style.py`).
- **Verify:** in a browser, tap a card's description: that card becomes chosen.

### 2026-11-30: a long name pushed amounts out of a table (Claude)
- **Symptom:** with a 200-character name, Confirmed deliveries showed no quantity without
  scrolling sideways.
- **Root cause:** `st.dataframe` sizes a column to its longest value.
- **Fix:** name columns are held to a medium width, and that table puts the amount first
  (`ui/coordinator.py`).
- **Verify:** `tests/test_app.py::test_a_long_name_cannot_push_the_amounts_out_of_a_table`

### 2026-11-30: icons drawn with `st.html` vanished (Claude)
- **Symptom:** the name's mark and the urgent offer's warning icon did not show; tests passed.
- **Root cause:** `st.html` sanitises its HTML and removes inline `<svg>`.
- **Fix:** icons are `<img>` tags holding the SVG as a data URI (`ui/style.py`).
- **Verify:** `tests/test_style.py::test_icons_are_images_because_inline_svg_is_removed_from_the_page`

### 2026-11-30: the saved photo model took 77 s to load without internet (Claude)
- **Symptom:** with the network cut off, or behind an untrusted certificate, loading the
  downloaded CLIP model took 77 s. Online, every load still sent requests to Hugging Face, and
  the first use downloaded the weights twice.
- **Root cause:** `from_pretrained` asks the Hub before using the saved copy and retries when it
  cannot get through. transformers 5 also starts a background thread that fetches a safetensors
  copy, even with `local_files_only=True`. Loading the saved copy alone has its own trap: with
  the word files missing, `CLIPProcessor` loads anyway and reads every word as unknown.
- **Fix:** load the saved copy alone, download only when it is missing or incomplete (the
  tokenizer's size is checked), and set `DISABLE_SAFETENSORS_CONVERSION`
  (`intake/clip_scorer.py`).
- **Verify:** `tests/test_clip_scorer.py::test_a_saved_model_loads_without_asking_the_network`
  and `::test_loading_leaves_no_request_running_in_the_background`

### 2026-11-30: a photo switched food to veg (Claude)
- **Symptom:** adding a photo filled veg even at 50% confidence, replaced non-veg from a typed
  message or the supplier's own choice, and refilled a category as soon as it was cleared.
- **Root cause:** each new photo wrote its top answer into the form whatever its confidence or
  the field's content, and an empty category was rewritten on every rerun.
- **Fix:** a photo fills only empty fields it is sure about, never veg, once per upload or
  message (`ui/supplier.py`, `intake/photo_classifier.py`).
- **Verify:** `tests/test_app.py::test_a_photo_never_replaces_what_the_supplier_chose`

### 2026-11-30: phone photos saved sideways were read sideways (Claude)
- **Symptom:** a photo with a rotation tag reached the model unrotated.
- **Root cause:** Pillow opens the stored pixels and ignores the EXIF orientation tag.
- **Fix:** `ImageOps.exif_transpose` in `intake/clip_scorer.py`.
- **Verify:** `tests/test_clip_scorer.py::test_a_phone_photo_saved_sideways_is_turned_upright`

### 2026-11-30: the local model answered null for every quantity (Claude)
- **Symptom:** with Ollama's `format` asking for `"type": ["number", "null"]`, qwen3 4B read
  the unit but returned no number, on every message.
- **Root cause:** the constrained answer format with a nullable number steers the model to
  null.
- **Fix:** ask for a plain number, 0 meaning not said (`intake/text_parser.py`).
- **Verify:** `uv run python -m intake.score_messages` with the model.

### 2026-11-30: fish and meat in other languages were filled as veg (Claude)
- **Symptom:** "meen curry and veg thoran" filled veg; so did "erachi" and "kodi" dishes.
  The model said veg too.
- **Root cause:** the word list knew only English and Hindi words, so the "veg" word won.
- **Fix:** regional words added to `NON_VEG`, and veg is no longer filled, only offered as a
  guess. No list is complete.
- **Verify:** `tests/test_text_parser.py::test_veg_or_non_veg`

### 2026-11-30: switching tier put a corrected amount back to the suggestion (Claude)
- **Symptom:** after a fill, changing 30 to 25, switching tier and back showed 30 again.
- **Root cause:** Streamlit drops the state of a widget that is not drawn, and the suggestion
  was written back in its place.
- **Fix:** each run writes the current field values back to session state (`ui/supplier.py`).
- **Verify:** `tests/test_app.py::test_a_corrected_amount_survives_switching_tier_and_back`

### 2026-11-30: OR-Tools read a crashing travel callback as zero time (Claude)
- **Symptom:** on the sample data every planned stop fell on the same minute and the solver
  reported a cost of 0, while small test cases looked right.
- **Root cause:** the Python transit callback raised for the routes' shared end node, which has
  no place. OR-Tools did not report the error and used 0.
- **Fix:** travel and load are passed as tables (`RegisterTransitMatrix`,
  `RegisterUnaryTransitVector` in `route/routing.py`), not Python callbacks.
- **Verify:** `tests/test_route_runs.py::test_the_sample_data_is_planned_within_every_rule_in_under_ten_seconds`

### 2026-11-30: stored names were drawn as Markdown (Claude)
- **Symptom:** a donor name holding Markdown showed bold text and links, and could load a
  remote image. Escaping it still left bare web addresses clickable.
- **Root cause:** `st.write`, `st.markdown` and `st.caption` render Markdown, and Streamlit
  links bare addresses in it.
- **Fix:** names are drawn with `st.text` (`ui/supplier.py`, `ui/receiver.py`).
- **Verify:** `tests/test_app.py::test_a_name_with_markdown_and_links_is_shown_as_typed`

### 2026-11-30: a delivered batch with a little left stayed open (Claude)
- **Symptom:** 10 kg of a 10.1 kg batch was received; the batch stayed open, then expired.
- **Root cause:** offers under half a meal are not made, but `done` still needed less than
  0.01 kg left.
- **Fix:** a batch is done when less than `MIN_OFFER_KG` is left (`store/actions.py`).
- **Verify:** `tests/test_actions.py::test_a_leftover_too_small_to_offer_still_finishes_the_batch`

### 2026-11-30: cutting a long donation list hid a live batch (Claude)
- **Symptom:** a donor with a long history could not see an open batch posted earlier.
- **Root cause:** the list was cut by posting order alone.
- **Fix:** open batches come first (`store/queries.py`).
- **Verify:** `tests/test_app.py::test_a_long_history_is_cut_to_twenty_without_hiding_a_live_batch`

### 2026-11-30: Streamlit cuts long metric values short (Claude)
- **Symptom:** a total showed as "1,234,568…" with four metrics in a row.
- **Root cause:** `st.metric` truncates a value wider than its column.
- **Fix:** two metrics per row (`ui/coordinator.py`).
- **Verify:** by eye at 1280 px and on a phone width; no test sees the width.

### 2026-11-30: matches of expired food blocked receivers and vehicles (Claude)
- **Symptom:** after a batch expired with an accepted match, new food was not offered to that
  receiver.
- **Root cause:** capacity counted every accepted match, even of food that can no longer
  arrive.
- **Fix:** only matches of open batches count as pending (`match/runs.py`).
- **Verify:** `tests/test_runs.py::test_food_that_missed_its_deadline_no_longer_takes_up_room`

### 2026-11-30: importing OR-Tools CP-SAT warns about "Bitwise inversion" (Claude)
- **Symptom:** the tests print `DeprecationWarning: Bitwise inversion '~' on bool`.
- **Root cause:** it is raised while `ortools.sat` is imported, which PuLP does. It is not
  from this project's code.
- **Fix:** none. It is left visible, so a filter cannot hide the same mistake in our code.
- **Verify:** `uv run python -W always -c "import pulp"` prints it.

### 2026-11-30: PuLP 4 ships no CBC solver and changed its API (Claude)
- **Symptom:** with PuLP 4.3.1, `prob.solve()` raises `PulpError: No solver available`,
  `pulp.LpVariable(..., cat=...)` raises `TypeError`, and `LpProblem` has no `status`.
- **Root cause:** the PuLP 4 package holds no CBC solver, and its interface differs from
  earlier versions. The solvers found here are `CPSAT` and `GLOP`, which come from OR-Tools.
- **Fix:** none in the code yet. In Phase 2, create variables with `prob.add_variable(...)`,
  solve with `prob.solve(pulp.getSolver("CPSAT"))` (`CPSAT` was probed with integer
  variables), and read the status from the object that `solve` returns.
- **Verify:** the Phase 2 matching test.
