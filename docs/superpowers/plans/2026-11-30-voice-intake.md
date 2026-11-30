# Voice intake Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans, task by task.
> Execution: inline, chosen because the user asked to build and test now. Commit only when
> the user asks.

**Goal:** A supplier speaks several foods in English, Tamil or Hindi, checks one list, and
posts it.

**Architecture:** `intake/speech.py` hears (Whisper, language detected), `intake/text_parser.py`
splits the text into foods with Qwen and reads each with today's rules after
`intake/spoken.py` turns Hindi, Tamil and number words into the rules' words. The screen lives in
`ui/supplier.py`; posting goes through `store/actions.py`.

**Tech Stack:** Python 3.12, Streamlit 1.67, torch + transformers (optional `voice` extra),
Ollama `qwen3:4b-instruct-2507-q4_K_M`.

**Spec:** [voice intake design](../specs/2026-11-30-voice-intake-design.md)

## Global Constraints

- No recording is saved or sent anywhere; Whisper loads from the saved copy, revision
  `41f01f3fe87f28c78e2fbf8b568835947dd65ed9`.
- Veg is never filled; a cooked time is never filled; no model chooses the tier.
- Tests run offline and never load a real model.
- Typed message sample score must not drop (`python -m intake.score_messages`).

## Review Focus

- Words the model changed or invented: that food's details are not filled, or it is dropped.
- A number said for one food never lands on another.
- "முட்டைக்கோஸ்" (cabbage) is not egg; "அசைவம்" is non-veg, "சைவம்" veg.
- Posting a list where one food is refused posts nothing.
- A new recording never keeps the last one's choices.

---

### Task 1: Spoken words into the rules' words (`intake/spoken.py`)

**Produces:** `plain(text: str) -> str`; `heard_time(text: str, now: datetime) -> time | None`.

- [ ] Failing tests in `tests/test_spoken.py` (number words en/hi/ta, native food, unit and
  non-veg words, cabbage, times), then the code, then green.

### Task 2: Several foods from one text (`intake/text_parser.py`)

**Consumes:** `plain`, `heard_time`. **Produces:** `Item(words, category, diet, quantity,
storage, cooked)`, `Spoken(items, by_model, unlisted)`,
`read_speech(text, now, ask=None) -> Spoken`.

- [ ] Failing tests in `tests/test_voice_reader.py` with a stand-in model; the code; green;
  sample score unchanged.

### Task 3: Hearing (`intake/speech.py`)

**Produces:** `Heard(text, language)`, `transcribe(recording: bytes, recognise=None) -> Heard`,
`installed() -> bool`, `voice` extra in `pyproject.toml`.

- [ ] Failing tests in `tests/test_speech.py` (silence, short, wrong format, language and text
  passed through); the code; green.

### Task 4: Post all or none, and the log

**Produces:** `actions.post_batches(conn, batches: list[dict], now) -> list[int]`;
`store/voice_log.write(path, record: dict) -> None`.

- [ ] Failing tests in `tests/test_actions.py` and `tests/test_voice_log.py`; the code; green.

### Task 5: Mic, list and posting on screen (`ui/supplier.py`, `app.py`)

- [ ] Failing AppTests: mic on step 1; a reading shows one card per food; missing details
  block posting and are named; filled list posts every batch and logs it; "Leave this out";
  Back. Then the code, then green.

### Task 6: Real clips, browser and documents

- [ ] Run the three recorded clips through the whole pipeline; check the screens in a browser;
  security check of the new inputs.
- [ ] `requirement.md` (FR-33, NFR-5), `design.md`, `product.md`, `plan.md`, `README.md`,
  `skill.md`; restart the app for the user's test.
