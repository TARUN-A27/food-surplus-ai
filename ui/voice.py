"""The recorder on step 1, and the screen where a spoken list is checked and posted
(voice intake design). Nothing is posted until the supplier presses Post."""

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
        with st.spinner("Listening... about 20 seconds. The first time takes longer."):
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
        st.info("I didn't catch any food. Record again, or fill in the form.")
    times = {item.cooked for item in reading.items if item.cooked}
    shared = times.pop() if len(times) == 1 else None  # offered to foods that had no time
    foods = [
        food
        for number, item in enumerate(reading.items, 1)
        if (food := _food(take, number, item, voice["tier"], shared, now))
    ]
    ticked = {}
    for tier in shelf_life.TIERS:
        if any(food["tier"] == tier for food in foods):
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
        _post(conn, donor_id, now, log_path, take, foods, ticked, len(reading.items) - count)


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


def _food(take, number, item, default_tier, shared_time, now):
    """One food's card. Returns its details, or None when left out."""
    key = f"voice_{take}_{number}"
    with card(f"voice_item_{take}_{number}"):
        title, leave = st.columns([3, 1], vertical_alignment="center")
        title.subheader(f"Food {number}")
        left_out = leave.checkbox("Leave this out", key=f"{key}_out")
        st.text(item.words)
        first, second = st.columns(2, gap="medium")
        with first:
            tier = st.selectbox(
                "For", shelf_life.TIERS, index=shelf_life.TIERS.index(default_tier),
                format_func=TIER_LABELS.get, key=f"{key}_tier",
            )
        with second:
            categories = categories_for(tier)
            heard = item.category.value if item.category.value in categories else None
            category = st.selectbox(
                "Category", categories, index=categories.index(heard) if heard else None,
                format_func=CATEGORY_LABELS.get, placeholder="Choose a category",
                key=f"{key}_category_{tier}",
            )
            if "scraps" in (item.category.value, item.category.guess) and tier != "compost":
                st.caption("Scraps can only go to compost.")
            _hint(category, heard, item.category.guess, CATEGORY_LABELS.get)
        first, second = st.columns(2, gap="medium")
        with first:
            diets = list(DIET_LABELS)
            diet = st.radio(
                "Diet", diets, format_func=DIET_LABELS.get, horizontal=True,
                index=diets.index(item.diet.value) if item.diet.value else None,
                key=f"{key}_diet",
            )
            _hint(diet, item.diet.value, item.diet.guess, DIET_LABELS.get)
        with second:
            unit = "kg"
            if tier == "people":
                said = item.quantity.value[1] if item.quantity.value else "meals"
                unit = st.radio(
                    "Quantity in", UNITS, index=UNITS.index(said), format_func=str.capitalize,
                    horizontal=True, key=f"{key}_unit",
                )
            in_meals = unit == "meals"
            suggested = (
                amount_for(tier, unit, item.quantity.value) if item.quantity.value else None
            )
            limit = actions.MAX_BATCH_KG
            amount = st.number_input(
                "Quantity (meals)" if in_meals else "Quantity (kg)",
                min_value=1 if in_meals else min_kg(tier),
                max_value=amount_for(tier, unit, (limit, "kg")),
                value=suggested, step=1 if in_meals else 1.0,
                key=f"{key}_quantity_{tier}_{unit}",
            )
            _hint(amount, suggested)
            if re.search(r"\blit(?:re|er)", plain(item.words), re.IGNORECASE):
                st.caption("Litres are read as kg.")
        first, second = st.columns(2, gap="medium")
        with first:
            cooked_key = f"{key}_cooked"
            earlier = (now - timedelta(minutes=30)).time().replace(second=0, microsecond=0)
            st.session_state.setdefault(cooked_key, item.cooked or earlier)
            cooked = st.time_input("Cooked at", key=cooked_key, step=60)
            _time_hint(cooked_key, cooked, item.cooked, shared_time, now)
        with second:
            storage = st.selectbox(
                "Storage", shelf_life.STORAGE, format_func=STORAGE_LABELS.get,
                index=shelf_life.STORAGE.index(item.storage or "room"), key=f"{key}_storage",
            )
            if item.storage:
                _hint(storage, item.storage)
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


def _post(conn, donor_id, now, log_path, take, foods, ticked, left_out):
    needs = (("category", "choose a category"), ("diet", "choose veg or non-veg"),
             ("amount", "enter a quantity"))
    problems = []
    for food in foods:
        missing = [words for field, words in needs if food[field] is None]
        if missing:
            problems.append(f"{food['label']}: {', '.join(missing)}.")
    for problem in problems:
        st.error(problem)
    if problems:
        return
    batches = [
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
    try:
        posted = actions.post_batches(conn, batches, now)
    except ValueError as error:
        st.error(sentence(str(error)))
        return
    _record(log_path, {
        "event": "posted", "at": now, "donor": donor_id, "take": take, "left_out": left_out,
        "batches": [
            {"id": number, **{k: v for k, v in batch.items() if k not in ("label", "ticked")}}
            for number, batch in zip(posted, batches)
        ],
    })
    _drop()
    count = len(posted)
    st.session_state["posted"] = (
        f"Posted {count} batch{'' if count == 1 else 'es'}. Find them in My donations."
    )
    st.rerun()
