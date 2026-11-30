# sur⁺ Ledger Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this
> plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the seven screens in the black-and-white Ledger look, named sur⁺.

**Architecture:** Streamlit theme for colour, type and status greys; `ui/style.py` holds the one
stylesheet and the static HTML pieces; screens keep their store calls and widget keys. Posting
becomes three keyed containers, all drawn, with CSS hiding the two not in use.

**Tech Stack:** Python 3.12, Streamlit 1.67, pytest with AppTest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-11-30-ledger-redesign-design.md`

## Global Constraints

- Colours: ink `#111111`, muted `#55585C`, ground `#FAFAFA`, card `#FFFFFF`, soft `#EFEFEF`,
  line `#E4E4E4`, control `#8A8F94`. No other hue.
- Font: Atkinson Hyperlegible Next, then the system sans. Radius: cards 14 px, controls 10 px.
- The app is "sur⁺"; the label reads "Sample data (synthetic)".
- Stored names are drawn only with `st.text` or a table. Built HTML holds numbers, times and
  fixed words only.
- Widget keys keep their names. Rules, store calls and messages do not change.
- Veg is never filled; a person confirms every batch and match.
- Tests run offline: `uv run --no-sync pytest -q`.
- Commit only when the user asks.

## Review Focus

1. A 200-character name with no spaces wraps inside its card; the page never scrolls sideways.
2. A name holding HTML is shown as typed and never rendered.
3. No offers, deliveries or impact: each screen keeps today's empty words.
4. Moving between posting steps loses nothing typed, filled or uploaded.
5. A 10,000 kg amount is never cut off in a card, a count or a headline.

---

### Task 1: Theme, top bar and name

**Files:** Modify `.streamlit/config.toml`, `app.py`; create `ui/style.py`; test
`tests/test_app.py`.

**Produces:** `ui.style.inject(step: int | None = None) -> None` (adds the stylesheet, hiding
`step_N` containers other than `step`); `ui.style.BRAND: str` (static HTML with
`sur<sup>+</sup>`). Role: `st.segmented_control(key="role", required=True)`; donor and receiver
keep keys `donor`, `receiver`.

- [ ] Update `switch` to `app.segmented_control(key="role").set_value(role).run()` and
  `test_role_shows_its_tabs_and_sample_label` to assert
  `"Sample data (synthetic)" in [c.value for c in app.caption]`.
- [ ] Add `test_the_app_is_named_sur_plus_and_has_no_sidebar`: `any("sur<sup>+</sup>" in
  h.proto.body for h in app.get("html"))` and `len(app.sidebar) == 0`.
- [ ] Run, expect failures; implement; run, expect all pass.

### Task 2: Posting in three steps

**Files:** Modify `ui/supplier.py`; test `tests/test_app.py`.

**Consumes:** `style.inject`. **Produces:** `st.session_state["step"]` (1 to 3, starts 1);
containers `step_1`, `step_2`, `step_3`, `summary`; buttons `to_food`, `to_confirm`,
`back_to_tier`, `back_to_food`.

- [ ] Tests: `test_posting_starts_at_step_one_and_continue_moves_on`;
  `test_continue_names_every_missing_detail_and_stays` (errors exactly
  `["Choose a category", "Choose veg or non-veg", "Enter a quantity."]`, step 2);
  `test_values_survive_moving_between_steps` (choose, quantity 20, to step 3, back twice:
  category `cooked_meal`, diet `veg`, quantity 20); the stylesheet hides `.st-key-step_1`
  and `.st-key-step_3` on step 2.
- [ ] Run, expect failures; implement (summary column shows tier, food, diet, amount, "Deliver
  by" large and the unverified note); run all tests.

### Task 3: Donation cards

**Files:** Modify `ui/supplier.py`, `ui/common.py` (add `card(key: str)` returning a bordered
container with key `card_{key}`).

- [ ] Redraw each batch as a card: heading line, status chip and deadline chip together, one line
  per match, pickup line, move-down box. Existing tests must stay green.

### Task 4: Receiver screens

**Files:** Modify `ui/receiver.py`, `ui/common.py`, `ui/style.py`; test `tests/test_app.py`,
create `tests/test_style.py`.

**Produces:** `ui.common.is_urgent(deadline: str, now) -> bool` (under 30 minutes);
`ui.style.strip(left: str, by: str) -> str` (escaped HTML, black strip with warning icon).

- [ ] Tests: `strip("<b>", "18:48")` holds `&lt;b&gt;` and `18:48`; an offer due in 20 minutes
  puts "min left" in an html element and sits in a container keyed `urgent_{id}`; a donor name
  `<img src=x onerror=alert(1)>` appears in `app.text` and in no html or markdown element;
  "Your needs today" caption counts offered plus accepted meals
  ("20 meals offered or on the way" for one 8 kg offer).
- [ ] Run, expect failures; implement offers column and side column (columns `[2, 1]`), then
  the My needs card; run all tests.

### Task 5: Coordinator screens

**Files:** Modify `ui/coordinator.py`, `ui/style.py`; test `tests/test_app.py`,
`tests/test_style.py`.

**Produces:** `ui.style.share_bar(parts: list[tuple[str, float]]) -> str` (segment widths in
percent of the total, three greys, `aria-label` naming each part; all zero gives one empty
track).

- [ ] Tests: `share_bar` for 84, 30, 12 has widths 66.7%, 23.8%, 9.5%; for zeros has no
  segment; with one waiting batch the header is "1 batch needs an offer"; metrics are
  Waiting, Offered, On the way, Expired; the receipt test's end checks headers for
  "8 kg kept out of landfill"; an empty database shows "0 kg kept out of landfill".
- [ ] Run, expect failures; implement Matches, Routes (card per vehicle) and Impact; run all.

### Task 6: Browser check, polish and stress

- [ ] Screenshots of all seven screens at 1280 px and 390 px against the mock-ups; fix gaps.
- [ ] Apply the mobile-native and motion skills' checks that Streamlit allows; stress with the
  Review Focus cases on a temporary database (`FOOD_DB`).
- [ ] Design audit (contrast, focus rings, touch size); security check of the HTML pieces.

### Task 7: Documents and Claude Design

- [ ] Rewrite `design.md` for the built screens; update `plan.md`, `README.md`, `product.md`
  title and `skill.md` if commands changed.
- [ ] Bring the canvas in line with the build, adding My donations, My needs and Routes; keep
  the user's own canvas edits.
