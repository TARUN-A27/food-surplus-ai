"""The recorder on step 1, the screen where a spoken list is checked and posted, and the food
card it shares with the typed form (voice intake design). Nothing is posted until the supplier
presses Post."""

import re
import time
from dataclasses import asdict
from datetime import datetime, timedelta

import streamlit as st

from intake import model_client, shelf_life, speech
from intake.spoken import plain
from intake.text_parser import read_speech
from intake.units import IST, meals_to_kg
from store import actions, voice_log
from ui import food_photo
from ui import recorder as microphone
from ui.common import (
    CATEGORY_LABELS,
    DIET_LABELS,
    ICONS,
    STORAGE_LABELS,
    TIER_LABELS,
    UNITS,
    amount_for,
    card,
    categories_for,
    clock,
    min_kg,
    safety_ticks,
    sentence,
)

# What a card needs before it can be posted, and how a refusal asks for it.
NEEDS = (("category", "choose a category"), ("diet", "choose veg or non-veg"),
         ("amount", "enter a quantity"))


def _record(path, record):
    try:
        voice_log.write(path, record)
    except OSError:
        st.caption("The voice log could not be written.")


def _remember_language():
    st.session_state["last_language"] = st.session_state["spoken_language"]


def recorder(donor_id: int, now: datetime, log_path) -> None:
    """The language choice and the microphone under the step 1 choices."""
    st.divider()
    if not speech.installed():
        st.caption("Voice is off. To turn it on: uv sync --extra voice")
        return
    state = st.session_state
    st.markdown("**Or say it all**")
    # Remembered past this screen, which Streamlit forgets when another role is shown.
    state.setdefault("spoken_language", state.get("last_language", "en"))
    language = st.segmented_control(
        "Speak in", list(speech.LANGUAGES), format_func=speech.OWN_NAMES.get, required=True,
        key="spoken_language", on_change=_remember_language,
    )
    # A new microphone after each recording, so an old one is never heard twice.
    recording = microphone.record(f"recorder_{state.get('voice_takes', 0)}")
    st.caption(
        "Say each food, how much, and when it was cooked. Your words are turned into text on"
        + (
            " the model server; the recording is not saved."
            if model_client.configured()
            else " this computer and kept in a log here; the recording is not saved."
        )
    )
    if recording is not None:
        _listen(recording, donor_id, language, state["tier"], now, log_path)


def _listen(recording, donor_id, language, tier, now, log_path):
    """Hear and read a recording, then show it for checking."""
    started = time.monotonic()
    try:
        with st.spinner("Listening... about half a minute. The first time takes longer."):
            heard = speech.transcribe(recording, language)
            reading = read_speech(heard.text, now)
    except ValueError as error:
        st.error(sentence(str(error)))
        return
    except (OSError, RuntimeError):  # the model could not be downloaded, opened or run
        st.error("The voice model could not load. Fill in the form by hand.")
        return
    take = st.session_state.get("voice_takes", 0) + 1
    st.session_state["voice_takes"] = take
    st.session_state["voice"] = {
        "take": take, "donor": donor_id, "tier": tier, "heard": heard, "reading": reading,
    }
    _record(log_path, {
        "event": "heard", "at": now, "donor": donor_id, "take": take,
        "language": heard.language, "loudness": heard.loudness, "heard": heard.text,
        "foods": [asdict(item) for item in reading.items], "unlisted": reading.unlisted,
        "model": reading.by_model, "seconds": round(time.monotonic() - started, 1),
    })
    st.rerun()


def _drop():
    st.session_state.pop("voice", None)


def waiting(donor_id: int) -> bool:
    """Whether this supplier has a recording to check. Another supplier's is dropped."""
    voice = st.session_state.get("voice")
    if voice and voice["donor"] != donor_id:
        _drop()
        return False
    return bool(voice)


def review(conn, donor_id: int, now: datetime, log_path) -> None:
    voice = st.session_state["voice"]
    take, heard, reading = voice["take"], voice["heard"], voice["reading"]
    st.title("Check what I heard")
    with card("voice_heard"):
        st.caption(f"Heard in {speech.LANGUAGES[heard.language]}")
        st.text(heard.text)
        st.caption(
            "Split into foods by the model on this computer." if reading.by_model else
            "The model on this computer did not answer, so the whole recording is read as one"
            " food."
        )
    if reading.unlisted:
        st.warning(
            f"You also said {', '.join(reading.unlisted)}. Check that no food is missing."
        )
    if reading.unlisted_time:
        st.warning(
            f"You said a time, {reading.unlisted_time:%H:%M}. Check each food's cooked time."
        )
    if not reading.items:
        st.info("I didn't catch any food. Add one, record again, or fill in the form.")
    times = {item.cooked for item in reading.items if item.cooked}
    shared = times.pop() if len(times) == 1 else None  # offered to foods that had no time
    added = voice.get("added", 0)
    items = [*reading.items, *[None] * added]  # None: a card the supplier added
    cards = (
        food_card(f"voice_{take}_{number}", number, item, voice["tier"], shared, now)
        for number, item in enumerate(items, 1)
    )
    foods = [details for details in cards if details]  # None: left out
    st.button("Add another food", key="voice_add_food", on_click=_add)
    ticked = {}
    for tier in shelf_life.TIERS:
        if any(details["tier"] == tier for details in foods):
            with card(f"voice_ticks_{tier}"):
                st.markdown(f"**For {TIER_LABELS[tier].lower()}**")
                ticked[tier] = safety_ticks(tier, f"voice_{take}_tick_{tier}")
    with st.container(horizontal=True, horizontal_alignment="distribute"):
        st.button("Back", key="voice_back", on_click=_drop)
        count = len(foods)
        label = f"Post {count} batch{'' if count == 1 else 'es'}"
        pressed = st.button(label, type="primary", key="voice_post", disabled=not count)
    st.caption("Nothing is matched until you confirm.")
    if pressed:
        counts = {"added": added, "left_out": len(items) - count}
        _post(conn, donor_id, now, log_path, take, foods, ticked, counts)


def _add():
    voice = st.session_state["voice"]
    voice["added"] = voice.get("added", 0) + 1


def _hint(value, suggested, guess=None, show=str):
    """Under a field: "Suggested" while it holds what was heard, or a request to choose."""
    if suggested is not None and value == suggested:
        st.badge("Suggested", color="orange", icon=ICONS["orange"])
    elif value is None:
        maybe = f" (maybe {show(guess)})" if guess else ""
        st.caption(f"Please choose{maybe}.")


def _cooked_at(now, moment):
    """That time of day, today or, if still to come, yesterday."""
    cooked = datetime.combine(now.date(), moment, IST)
    return cooked if cooked <= now else cooked - timedelta(days=1)


def _use_time(key, moment):
    st.session_state[key] = moment


def _heard_category(item, tier):
    """The category the words gave, where this tier allows it."""
    return item.category.value if item and item.category.value in categories_for(tier) else None


def _photo(prefix, item):
    """The card's own photo. A new one fills what the words left empty, and never veg."""
    seen, fresh = food_photo.read(f"{prefix}_photo")
    if seen and fresh:
        said = item and item.diet.value
        wanted = [(f"{prefix}_diet", said, seen.diet_detail.value)]
        for tier in shelf_life.TIERS:
            if seen.category in categories_for(tier):
                key, said = f"{prefix}_category_{tier}", _heard_category(item, tier)
                wanted.append((key, said, seen.category_detail.value))
        for key, said, value in wanted:
            if value and not said and st.session_state.get(key) is None:
                st.session_state[key] = st.session_state[f"{key}_from_photo"] = value
    return seen


def food_card(prefix, number, item, default_tier, shared_time, now, boxed=True):
    """One food's card. `prefix` names its widgets. `item` is what was heard, or None for a
    food added by hand. `boxed` is off inside the typed form, which is a card already.
    Returns the food's details, or None when left out."""
    with card(f"food_{prefix}") if boxed else st.container(key=f"food_{prefix}"):
        if not boxed:
            st.divider()
        title, leave = st.columns([3, 1], vertical_alignment="center")
        title.subheader(f"Food {number}")
        left_out = leave.checkbox("Leave this out", key=f"{prefix}_out")
        if item:
            st.text(item.words)
        photo = _photo(prefix, item)
        told = item or photo  # nothing to say under a field that nothing was read for
        first, second = st.columns(2, gap="medium")
        with first:
            tier = st.selectbox(
                "For", shelf_life.TIERS, index=shelf_life.TIERS.index(default_tier),
                format_func=TIER_LABELS.get, key=f"{prefix}_tier",
            )
        with second:
            categories = categories_for(tier)
            heard = _heard_category(item, tier)
            key = f"{prefix}_category_{tier}"
            category = st.selectbox(
                "Category", categories, index=categories.index(heard) if heard else None,
                format_func=CATEGORY_LABELS.get, placeholder="Choose a category", key=key,
            )
            said_scraps = item and "scraps" in (item.category.value, item.category.guess)
            if said_scraps and tier != "compost":
                st.caption("Scraps can only go to compost.")
            elif photo and photo.category == "scraps" and tier != "compost":
                st.info("The photo looks like plate scraps. Choose Compost to use that category.")
            if told:
                guess = (item and item.category.guess) or (
                    photo and photo.category in categories and photo.category_detail.guess
                )
                filled = heard or st.session_state.get(f"{key}_from_photo")
                _hint(category, filled, guess, CATEGORY_LABELS.get)
        first, second = st.columns(2, gap="medium")
        with first:
            diets = list(DIET_LABELS)
            said = item.diet.value if item else None
            key = f"{prefix}_diet"
            diet = st.radio(
                "Diet", diets, format_func=DIET_LABELS.get, horizontal=True,
                index=diets.index(said) if said else None, key=key,
            )
            if told:
                guess = (item and item.diet.guess) or (photo and photo.diet_detail.guess)
                filled = said or st.session_state.get(f"{key}_from_photo")
                _hint(diet, filled, guess, DIET_LABELS.get)
            if photo:
                food_photo.check_diet(photo, diet)
        with second:
            amount_said = item.quantity.value if item else None
            unit = "kg"
            if tier == "people":
                said_unit = amount_said[1] if amount_said else "meals"
                unit = st.radio(
                    "Quantity in", UNITS, index=UNITS.index(said_unit),
                    format_func=str.capitalize, horizontal=True, key=f"{prefix}_unit",
                )
            in_meals = unit == "meals"
            suggested = amount_for(tier, unit, amount_said) if amount_said else None
            limit = actions.MAX_BATCH_KG
            amount = st.number_input(
                "Quantity (meals)" if in_meals else "Quantity (kg)",
                min_value=1 if in_meals else min_kg(tier),
                max_value=amount_for(tier, unit, (limit, "kg")),
                value=suggested, step=1 if in_meals else 1.0,
                key=f"{prefix}_quantity_{tier}_{unit}",
            )
            if item:
                _hint(amount, suggested)
                if re.search(r"\blit(?:re|er)", plain(item.words), re.IGNORECASE):
                    st.caption("Litres are read as kg.")
            if photo and amount is not None:
                food_photo.check_size(photo, amount, in_meals)
        first, second = st.columns(2, gap="medium")
        with first:
            cooked_key = f"{prefix}_cooked"
            time_said = item.cooked if item else None
            earlier = (now - timedelta(minutes=30)).time().replace(second=0, microsecond=0)
            st.session_state.setdefault(cooked_key, time_said or earlier)
            cooked = st.time_input("Cooked at", key=cooked_key, step=60)
            if item or shared_time:
                _time_hint(cooked_key, cooked, time_said, shared_time, now)
        with second:
            stored = item.storage if item else None
            storage = st.selectbox(
                "Storage", shelf_life.STORAGE, format_func=STORAGE_LABELS.get,
                index=shelf_life.STORAGE.index(stored or "room"), key=f"{prefix}_storage",
            )
            if stored:
                _hint(storage, stored)
        if category:
            deadline = shelf_life.deadline(tier, category, storage, _cooked_at(now, cooked))
            if deadline <= now:
                st.warning(
                    f"Too old for {TIER_LABELS[tier].lower()}: its deadline passed at"
                    f" {clock(deadline, now)}."
                )
            else:
                st.caption(f"Deliver by {clock(deadline, now)}.")
    if left_out:
        return None
    return {
        "label": f"Food {number}", "tier": tier, "category": category, "diet": diet,
        "amount": amount, "unit": unit, "cooked_at": _cooked_at(now, cooked),
        "storage": storage,
    }


def missing(food):
    """What a food still needs before it can be posted, or ""."""
    return ", ".join(words for field, words in NEEDS if food[field] is None)


def still_needed(prefix, default_tier):
    """`missing` for a card, read from its widgets before the next run draws them."""
    state = st.session_state
    if state.get(f"{prefix}_out"):
        return ""
    tier = state.get(f"{prefix}_tier", default_tier)
    unit = state.get(f"{prefix}_unit", "meals") if tier == "people" else "kg"
    return missing({
        "category": state.get(f"{prefix}_category_{tier}"),
        "diet": state.get(f"{prefix}_diet"),
        "amount": state.get(f"{prefix}_quantity_{tier}_{unit}"),
    })


def batches(foods, donor_id, ticked):
    """The checked foods as store.actions.post_batches takes them; `ticked` holds each tier's."""
    return [
        {
            "label": food["label"], "donor_id": donor_id, "tier": food["tier"],
            "category": food["category"], "diet": food["diet"],
            "quantity_kg": meals_to_kg(food["amount"]) if food["unit"] == "meals"
            else food["amount"],
            "cooked_at": food["cooked_at"], "storage": food["storage"],
            "ticked": ticked[food["tier"]],
        }
        for food in foods
    ]


def _time_hint(key, chosen, said, shared, now):
    """A time said for this food fills the field; a later one chosen instead is warned about.
    A food with no time of its own is offered the one said for another."""
    offered = said or shared
    if offered is None:
        st.caption("No time heard: check it.")
        return
    if offered == chosen:
        st.caption("The time you said." if said else "The time you said for another food.")
        return
    if said is None:
        st.caption(f"You said {shared:%H:%M} for another food.")
    elif _cooked_at(now, said) < _cooked_at(now, chosen):
        st.warning(f"You said {said:%H:%M}, earlier than {chosen:%H:%M}. Check the time.")
    st.button(
        f"Use {offered:%H:%M}", key=f"{key.removesuffix('_cooked')}_use_time",
        on_click=_use_time, args=(key, offered),
    )


def _post(conn, donor_id, now, log_path, take, foods, ticked, counts):
    problems = [f"{food['label']}: {words}." for food in foods if (words := missing(food))]
    for problem in problems:
        st.error(problem)
    if problems:
        return
    checked = batches(foods, donor_id, ticked)
    try:
        posted = actions.post_batches(conn, checked, now)
    except ValueError as error:
        st.error(sentence(str(error)))
        return
    _record(log_path, {
        "event": "posted", "at": now, "donor": donor_id, "take": take, **counts,
        "batches": [
            {"id": number, **{k: v for k, v in batch.items() if k not in ("label", "ticked")}}
            for number, batch in zip(posted, checked)
        ],
    })
    _drop()
    count = len(posted)
    st.session_state["posted"] = (
        f"Posted {count} batch{'' if count == 1 else 'es'}. Find them in My donations."
    )
    st.rerun()
