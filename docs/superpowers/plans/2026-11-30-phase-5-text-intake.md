# Phase 5: Text Intake Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A supplier types one message and the post form fills in the details the app is sure
of, using a model on this computer with word rules beside it.

**Architecture:** `intake/text_parser.py` holds the word rules, the call to the local Ollama
server (standard library only) and the combining of the two. `ui/supplier.py` applies the
result to the form's widgets. Tests never call a real model.

**Tech Stack:** Python standard library (`re`, `urllib`), Ollama 0.30 HTTP API, Streamlit,
pytest.

**Spec:** [text intake design](../specs/2026-11-30-text-intake-design.md),
[requirement.md](../../../requirement.md) FR-3, FR-5, FR-24, NFR-1, NFR-4, NFR-7.

## Global Constraints

- No new dependencies and no online service.
- A word for egg, meat or fish is always non-veg. Veg is never filled, only offered as a
  guess (changed after review; the first version filled it).
- Category is filled when the model's answer is one the words point to, or the words point to
  exactly one and the model gives none.
- Quantity is filled only from the rules, when they find exactly one amount (kg, or meals,
  plates, servings, people) and no range. A model number is only a guess, and only if the
  message contains it.
- The model is `qwen3:4b-instruct-2507-q4_K_M`, or `FOOD_TEXT_MODEL` (`off` or empty turns it
  off), at `http://localhost:11434/api/chat`, 20 s at most. Messages are cut at 500
  characters and not saved.
- Never fill the tier or the cooked time. Category and diet start empty. Meals and kg convert
  at 0.4 kg per meal.
- Filled fields show an orange "Suggested" badge until changed; empty ones show "Not sure,
  please choose", with the guess.
- Tests run offline, with `FOOD_TEXT_MODEL=off` or a fake model. Branch
  `feat/phase-5-text-intake`. Ask before committing.

## Review Focus

- "non veg", "non-veg" and "nonveg" must never read as veg (Task 1).
- "eggplant" and "eggless" are not egg (Task 1).
- A time such as "cooked at 1:30" is not a quantity (Task 1).
- A model that answers with a number not in the message, or an unknown category, is ignored
  (Task 1).
- Filling a second time clears everything the first filled (Task 2).

---

### Task 1: Reading a message

**Files:** Create `intake/text_parser.py`. Test `tests/test_text_parser.py`.

**Interfaces:**
- Produces: `Detail(value, guess=None)`; `Reading(category, diet, quantity, by_model)`, where
  a quantity is `(number, "meals" | "kg")`.
- Produces: `read_message(text, ask=None) -> Reading`; `ask(text) -> dict | None` is the model
  call, `ask_model` by default.
- Produces: `ask_model(text) -> dict | None`, only listed values, None when off or failing.

- [ ] Write failing tests: each row of the design's table (sure and not sure), with a fake
  `ask`; the Review Focus lines; "20-25 plates" and "2 kg rice for 20 people" leave the
  quantity empty; with no model the single-word cases still fill and `by_model` is False;
  `ask_model` against a local stand-in server sends the message and model name and parses the
  reply, returns None for an error status, a bad reply, an unreachable server and
  `FOOD_TEXT_MODEL=off`.
- [ ] Run `uv run pytest -q tests/test_text_parser.py`. Expected: fails, module missing.
- [ ] Implement, then run `uv run pytest -q`. Expected: all pass.

### Task 2: Filling the form

**Files:** Modify `ui/supplier.py`, `store/actions.py`. Tests `tests/test_app.py`,
`tests/test_actions.py`.

**Interfaces:** Consumes `read_message`. `actions.post_batch` refuses a missing category with
"choose a category" and a missing diet with "choose veg or non-veg".

- [ ] Write failing tests: category and diet start empty and posting says what to choose;
  after a message and `fill`, sure fields hold the values for the chosen tier (meals for
  people, kg otherwise, converted) and show "Suggested", unsure ones are empty with "Not
  sure"; switching tier keeps suggestions; a second fill clears the first; scraps for people
  says they can only go to compost; the screen says when only the word rules read it.
- [ ] Implement, then run `uv run pytest -q`. Expected: all pass.

### Task 3: Sample messages and scoring

**Files:** Create `data/sample_messages.csv` (10 synthetic messages with the true category,
diet, quantity and unit, `source` = `synthetic`), `intake/score_messages.py`. Test
`tests/test_text_parser.py`.

**Interfaces:** `score(rows, read) -> (right, empty, wrong)` counts the three details per
message (quantity with its unit is one detail); `python -m intake.score_messages` prints each
message's filled values beside the true ones and the totals.

- [ ] Write failing tests: the file has 10 labelled rows with listed values; `score` counts
  right, empty and wrong with a fake reader.
- [ ] Implement, run `uv run pytest -q`, then score once with the real model and once with
  `FOOD_TEXT_MODEL=off`.

### Task 4: Try it and document it

- [ ] Walk typing, filling, correcting and posting in the browser, at 1280 px and phone width,
  with the model and without it.
- [ ] Review the diff (`ponytail-review`, security look at the typed text and the model call).
- [ ] Update `plan.md`, `README.md`, `skill.md`, `design.md`, `requirement.md`, the main
  design doc's AI-2 row, `fixlog.md`.
- [ ] Ask, then commit.
