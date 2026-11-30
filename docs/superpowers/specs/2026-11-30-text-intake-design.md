# Phase 5: text intake (design)

**Status: approved and built, 2026-11-30.** Extends the
[main design](2026-11-30-food-surplus-matching-design.md), which assumed an online AI service
with a key; this uses a model on the computer instead. Requirements: FR-3, FR-5, FR-24,
NFR-1, NFR-4 and NFR-7 in [requirement.md](../../../requirement.md).

## Intent

A supplier in a busy kitchen types one message, such as "paneer curry bacha hai, 30 plates",
and the post form fills in. They check it and confirm.

## Goals

- A message suggests the category, veg or non-veg, and the quantity.
- A suggestion that is not sure is left empty for the person to choose, and says so.
- Every suggestion is labelled on screen. Nothing is posted until the supplier confirms.
- It works with no key and no internet, and still works when the model is not there.
- On 10 sample messages, quantity, category and veg or non-veg are right, scored by hand.

## Non-goals

Filling the cooked time or storage, Hindi in Devanagari script, voice input, photo intake
(Phase 6), any online AI service.

## Anti-goals

- The model choosing who the food is for, or saying that food is safe.
- Food with egg, meat or fish suggested as veg.
- A number the supplier did not write.

## Approaches

| Approach | Trade-off | Pick |
|---|---|---|
| A model on this computer (Ollama), with word rules | Free, the text stays here; other computers need a 2.5 GB download | **Picked by the user** |
| Claude over the internet | Probably more accurate; needs a key, a package and money, and sends the text away | No |
| Word rules only | Free and instant; misses unusual wording | Only as the fallback |

A trial on 8 made-up messages: `qwen3:4b-instruct-2507-q4_K_M` got 29 of 32 details right in
about 2 s each, after about 8 s for the first. It called an egg curry veg.

## How it works

Word rules read the message, then the model does. Each detail is **sure** (filled in) or **not
sure** (left empty, with the guess shown if there is one).

| Detail | Sure when | Otherwise |
|---|---|---|
| Veg or non-veg | A word for egg, meat or fish: always non-veg | Everything else, veg included: the app shows "maybe Veg" or the model's guess, and **never fills veg** |
| Category | The model's answer is one the words point to; or the words point to exactly one and the model gives none | Not sure |
| Quantity | The word rules find exactly one amount, in kg or in meals, plates, servings or people | Not sure: no amount, two amounts, or a range such as 20-25. The model's number is only shown as a guess, and only if the message contains it |

- Without the model (not installed, not running, too slow after 20 s, or a bad answer), the
  word rules fill what they can and the screen says the model did not answer.
- The model's answer is checked: only listed categories and diets, and no new numbers.
- Meals and kg convert at 0.4 kg per meal (unverified), to suit the chosen tier.
- The message goes only to this computer and is not saved. It is cut at 500 characters.

## Screen

On Post surplus, above the form: a message box and **Fill the form**. Each filled field shows
an orange "Suggested" label until the supplier changes it. Each field left empty shows "Not
sure, please choose", with the guess. A line says whether the model or only the word rules read
the message.

## My calls, to check

- Veg or non-veg and category **start empty** for every post, so nothing is chosen by
  accident. Today veg and cooked meal are pre-selected.
- **Veg is never filled** (changed after review, when a fish word in another language beside
  "veg" was filled as veg). "30 plates of veg pulao" shows "Not sure, maybe Veg", and the
  supplier taps it. This counts as not filled when scoring.
- The cooked time is never filled: a wrong time would move the safety deadline.
- No percentages ("62% sure"): the model gives none that mean anything.
- The model's name can be changed, or the model turned off, with the `FOOD_TEXT_MODEL`
  environment variable.

## Known limits

- The word rules know English and common Hinglish words, plus common regional words for fish,
  meat and egg. A word that is not listed is missed, and the guess can then say veg.
- The model fills nothing on its own: it picks between categories the words point to, can
  turn a veg guess into non-veg, and offers guesses.
- The 10 sample messages are made up by the builder, so the score flatters the app until real
  messages replace them.

## Left to the builder

- `intake/text_parser.py` holds the rules, the model call (standard library only) and the
  combining; tests never call a real model.
- `data/sample_messages.csv` holds the labelled synthetic messages, and a small command prints
  the app's answers beside them for hand scoring.

## Done when

Tests cover each row of the table and the fallback; the supplier can fill, check and post in
the app; the 10 messages are scored with the real model; the documents match.
