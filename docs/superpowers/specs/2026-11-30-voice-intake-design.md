# Voice intake (design)

**Status: approved to build, 2026-11-30; changed 2026-12-01.** The user asked for the
microphone in the app after the first real-voice test, with several foods in one recording and a
log. After more tests they replaced language detection with a choice, asked for the recorder to
stop by itself, for veg or non-veg from the meal, and for a spoken time to be filled. Extends the [text intake design](2026-11-30-text-intake-design.md), which left voice and
Devanagari out.

## Intent

A supplier taps a mic on "Who is it for?" and says everything they have, in English, Tamil or
Hindi: often several foods at once. Each food becomes one line to check. They fix what is
missing and approve. Posting gets faster, and what is entered is what they said.

## Goals

- One recording can hold several foods; each becomes its own batch.
- The supplier chooses the language, English, Tamil or Hindi, and it is remembered.
- The recorder stops by itself when the supplier pauses.
- Speech becomes text on this computer, and the app reads the details from the text.
- A value that is not sure is left empty and asked for.
- The supplier approves everything on one screen.
- Each recording's text and what was posted are logged on this computer.
- Works with no key and, after one download, no internet.

## Non-goals

Voice for receivers or the coordinator, choosing the tier or ticking safety by voice, live
text while speaking, translating the screens, other languages, training or fine-tuning a
model, a phone demo (a browser only gives the mic to `localhost` or HTTPS).

## Anti-goals

- A quantity, category or time filled that the supplier did not say.
- A food added that the supplier did not name.
- Food with egg, meat or fish suggested as veg.
- A dish that could be either filled as veg without anyone saying so.
- A recording saved or sent anywhere.

## Approaches

| Way to hear | Trade-off | Pick |
|---|---|---|
| Whisper large-v3-turbo on this computer | Free, no account, one 1.6 GB download, no new package; weaker on Tamil | **Picked by the user** |
| AI4Bharat IndicConformer for Tamil and Hindi, Whisper for English | Likely better Tamil; needs an account and accepted terms, more packages, runs downloaded code | No |
| The browser's voice typing | Sends audio to Google, needs internet | No |

Qwen 3 4B on Ollama splits the text into foods; the app reads the details.

## Measured on this computer (2026-11-30)

- The user's recordings: two English ones were heard word for word; one Tamil one was heard
  with spelling mistakes but understandable. The language was detected right all three times.
- A first prompt that read one food caught only the first of three said at once.
- A prompt that splits into foods and copies the speaker's words split all of 9 sentences
  correctly (the 3 recordings and 6 typed by Claude in the three languages), in 3 to 14 s.
- Rejected after trying: a smaller 8-bit Whisper (twice as fast, but heard "vegetable oil"
  for "veg pulao") and a food-word hint to Whisper (it turned "fish" into "fridge").
- Whisper takes about 8 s a recording on the processor, which keeps Qwen on the graphics
  card. **About 15 to 25 s from stopping to the check screen.** Since 2026-12-01 it weighs five
  ways of hearing each sentence, about 7 s more (measured on a made-up 10 s sound).
- On silence and noise Whisper "hears" words ("you", "I am coming").

## How it works

1. The supplier chooses who it is for and the language, then records. The browser recorder
   (`ui/recorder.py`, no new package) stops after 2.5 s of quiet once speech was heard, after
   30 s, or after 8 s with no speech. Speech is sound well above the room's noise. The
   browser's noise and echo filters are off (they blur words), and the sound is filtered before
   it is brought down to 16 kHz.
2. A silent or under one second recording is refused: "I didn't hear anything."
3. Whisper writes the words in the chosen language, searching five ways (`intake/speech.py`;
   pinned version, loaded from the saved copy without the network). Detection was dropped: it took the user's
   Tamil for English several times and wrote nonsense.
4. Qwen splits the text into one item per food and copies the words about each one. The copy
   may differ in spacing and punctuation ("biry-ani"); the app keeps the words as heard. An item
   whose words are not in the text is dropped. A sentence with one amount and a food that no item
   took becomes an item of its own. A dish named once without an amount and once with one, with
   the same diet and storage and no second cooked time, is one item. An item holding two amounts is split at "and"
   (also in Hindi and Tamil) when each part has its own amount.
5. The app reads each item's words itself (`intake/spoken.py` turns Hindi and Tamil food words
   and number words in the three languages into the words today's rules know):

| Detail | Filled when | Otherwise |
|---|---|---|
| Quantity | The item's words hold exactly one amount, in meals or kg, that the app reads itself. Litres are read as kg, and the card says so; "letters" after a number is a misheard "litres" | Empty, also when a unit is heard without its number |
| Category | Any variety is filed under its common category: the food words decide (a mix with a gravy is gravy); with no known word, Qwen's category if it has the shortest times (cooked meal, gravy, cut fruit) | Empty, with a guess |
| Veg or non-veg | Non-veg: a word for egg, meat or fish, or Qwen says non-veg. Veg: the supplier says veg, or the dish is never made with meat (sambar, dal, curd, rice, idli, roti, vegetables) and Qwen does not disagree | Empty, with a guess: a dish that can be either (biryani, curry, kurma) or a disagreement |
| Storage | A fridge or cold-store word: chilled | Room temperature |
| Cooked time | A time said for that food ("1 o'clock", "8 in the morning", "2 hours ago") fills it | 30 minutes ago; a time said for another food is offered in one tap. A later time chosen instead is warned about |
| Tier | **Never.** The supplier's choice on step 1, changeable per food | |

6. An amount said but in no item, counted each time it is said, raises a warning: "You also said … — check the list."
7. Without Ollama the word rules read the whole text as one food, and the screen says so.

## Screen

- Step 1, under the three choices: "Or say it all", "Speak in" (English, தமிழ், हिन्दी), the
  microphone with a level bar, and "Say each food, how much, and when it was cooked. Your words
  are turned into text on this computer and kept in a log here; the recording is not saved."
  While working: "Listening… about half a minute". Without the packages: "Voice is off. To turn it
  on: uv sync --extra voice".
- **Check what I heard:** the language and the text heard, then one card per food with who it is for, category, veg or non-veg, quantity, cooked time, storage and "Leave this out". Filled
  fields say "Suggested"; empty ones "Please choose". The safety ticks appear once per tier.
  **Post N batches** posts all or none, naming what is missing. **Back** drops the recording.

## Log

`voice_log.jsonl` beside the database (ignored by git): when heard, the language, the text,
each food as read, whether Qwen answered, and the seconds taken; when posted, each batch's
final values and the number left out. No audio.

## Constraints

- Packages: `voice` extra, the same two as `photo` (torch, transformers). No new package.
- Tests run offline and never load a real model.
- Typed messages also get the Hindi and Tamil words; their sample score must not drop.

## Done when

- Tests cover each row of the table, the number reading in three languages, silence, several
  foods, an unheard or invented food, posting all or none, and the log.
- The user records several-food sentences in the three languages in the running app; what was
  heard and filled is written in `plan.md`.
- `requirement.md` (a new voice requirement; recordings are not saved), `design.md`,
  `product.md` and `plan.md` are updated.

## Left to the builder

The exact word lists and prompt, how number words are read, and the wording of messages.

## My calls, to check

- The tier is still chosen by hand. Filling veg and a spoken time changes two earlier rules,
  for spoken food only, because the user asked; typed messages and photos keep them.
- One **Post** button confirms every food listed; one safety tick per tier covers its foods.
- "Train it" is done with the prompt and the app's reading rules, not by training a model.
