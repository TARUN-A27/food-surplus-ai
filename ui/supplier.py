import base64
import binascii
import hashlib
import importlib.util
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

import streamlit as st

from intake import model_client, shelf_life
from intake.photo_classifier import CONFIDENCE, suggest
from intake.photo_head import photo_scorer
from intake.text_parser import MAX_CHARS, read_message
from intake.units import IST, kg_to_meals, meals_to_kg
from match.runs import move_down
from store import actions, queries
from store.db import database_file
from ui import live, style, voice
from ui.common import (
    CATEGORY_LABELS,
    DIET_LABELS,
    ICONS,
    STORAGE_LABELS,
    TIER_LABELS,
    TIER_OF_RECEIVER,
    UNITS,
    amount_for,
    card,
    categories_for,
    clock,
    deadline_chip,
    kilograms,
    min_kg,
    quantity,
    safety_ticks,
    sentence,
    status_chip,
    time_left_chip,
)

TABS = ["Post surplus", "My donations"]
TIER_HELP = [
    "Fresh, untouched food for an NGO",
    "Plain food for an animal shelter",
    "Spoiled or spicy food and scraps",
]
# The photo model: the classifier trained on public photos if intake/photo_head.json is there,
# else the zero-shot phrases. A test swaps this for a stand-in.
score_photo = photo_scorer()
STEPS = ("Who it's for", "The food", "Check and confirm")
STEP_TITLES = ("Who is it for?", "What food do you have?", "Check and confirm")
SHOWN_BATCHES = 20


def _units(tier):
    return UNITS if tier == "people" else ("kg",)  # a meal means nothing for animal feed or compost


# Every field a message or photo can fill. The quantity key carries its unit, so an amount typed
# in one unit is never read as the other.
FIELDS = ["diet", "unit"] + [f"category_{tier}" for tier in shelf_life.TIERS] + [
    f"quantity_{tier}_{unit}" for tier in shelf_life.TIERS for unit in _units(tier)
]


def render(conn, donor_id: int, now: datetime, voice_log) -> None:
    post, donations = st.tabs(TABS)
    with post:
        if voice.waiting(donor_id):  # a recording to check replaces the three steps
            voice.review(conn, donor_id, now, voice_log)
        else:
            _post(conn, donor_id, now, voice_log)
    with donations:
        _donations(conn, donor_id, now)


def _model_installed():
    """Whether a photo can be read: here, or on the model server."""
    return model_client.configured() or all(
        importlib.util.find_spec(name) for name in ("torch", "transformers")
    )


@dataclass(frozen=True)
class _Picked:
    """A photo chosen with the picker below, shaped like what st.file_uploader returns."""

    file_id: str
    data: bytes

    def getvalue(self):
        return self.data


# On a host that runs several copies of the app (Vercel), a file uploader loses the file: it is kept
# in the memory of the copy that got the upload, and the page may run on another. So there the
# browser shrinks the photo (the model looks at 224 pixels, so 1024 is plenty) and sends it over
# the page's own connection.
_PICKER = st.components.v2.component(
    "sur_photo_picker",
    html=(
        '<label class="pick"><input type="file" accept="image/jpeg,image/png">'
        "<span>Choose or take a photo</span></label><p role=\"status\"></p>"
    ),
    css="""
:host { display: block; }
.pick { position: relative; display: inline-flex; align-items: center; min-height: 44px;
  padding: 0 1rem; border-radius: 10px; border: 1px solid #111111; background: #FFFFFF;
  color: #111111; font: inherit; font-weight: 500; cursor: pointer; touch-action: manipulation; }
.pick input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
.pick:focus-within { outline: 3px solid rgba(17, 17, 17, 0.5); outline-offset: 2px; }
p { margin: 0.5rem 0 0; font-size: 0.875rem; color: #55585C; }
""",
    js="""
export default function (component) {
  const { parentElement, setTriggerValue } = component;
  const input = parentElement.querySelector('input');
  const status = parentElement.querySelector('p');
  input.onchange = async () => {
    const file = input.files[0];
    if (!file) return;
    status.textContent = 'Reading the photo...';
    try {
      const picture = await createImageBitmap(file, { imageOrientation: 'from-image' });
      const scale = Math.min(1, 1024 / Math.max(picture.width, picture.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(picture.width * scale));
      canvas.height = Math.max(1, Math.round(picture.height * scale));
      canvas.getContext('2d').drawImage(picture, 0, 0, canvas.width, canvas.height);
      const data = canvas.toDataURL('image/jpeg', 0.85).split(',')[1];
      setTriggerValue('photo', { name: file.name, data });
      status.textContent = file.name;
    } catch (error) {
      status.textContent = 'That file could not be read as a photo.';
    }
    input.value = '';
  };
}
""",
)
MAX_PICKED = 12_000_000  # characters of base64, about 9 MB


def _decode(text):
    if not isinstance(text, str) or len(text) > MAX_PICKED:
        return None
    try:
        return base64.b64decode(text, validate=True) or None
    except (binascii.Error, ValueError):
        return None


def _chosen_photo():
    """The photo the supplier chose, or None."""
    if not model_client.configured():
        return st.file_uploader(
            "Photo of the food (optional)", type=["jpg", "jpeg", "png"], key="photo"
        )
    state = st.session_state
    sent = _PICKER(key="photo_picker", on_photo_change=lambda: None).photo
    if isinstance(sent, dict) and (data := _decode(sent.get("data"))):
        state["picked"] = _Picked(hashlib.sha256(data).hexdigest(), data)
    if state.get("picked") and st.button("Remove the photo", key="photo_remove"):
        state.pop("picked")
        st.rerun()  # so the button goes too
    return state.get("picked")


def _photo():
    """An optional photo, read once per upload. Returns (suggestion, is_new)."""
    if not _model_installed():
        st.caption("Photo suggestions are off. To turn them on: uv sync --extra photo")
        return None, False
    photo = _chosen_photo()
    st.caption(
        "Food photos only. The photo is sent to the model server, read there and not saved."
        if model_client.configured()
        else "Food photos only. The photo is read on this computer and not saved."
    )
    state = st.session_state
    if photo is None:
        state.pop("photo_seen", None)
        return None, False
    fresh = photo.file_id != state.get("photo_seen")
    if fresh:  # score each upload once, not on every rerun
        with st.spinner("Looking at the photo. The first one can take a minute."):
            try:
                state["photo_result"] = suggest(photo.getvalue(), score_photo)
            except ValueError as error:
                state["photo_result"] = sentence(str(error))
            except OSError:  # the model could not be downloaded or opened
                state["photo_result"] = "The photo model could not load. Fill in the form by hand."
        state["photo_seen"] = photo.file_id
    result = state["photo_result"]
    if isinstance(result, str):
        st.error(result)
        return None, False
    if not result.looks_like_food:  # nothing it guessed about a non-food photo is worth showing
        st.warning("This does not look like food. Upload a photo of the food, or fill in the form yourself.")
        return None, False
    st.markdown(f"**Photo guess:** {CATEGORY_LABELS[result.category]}, {DIET_LABELS[result.diet]}")
    st.caption(
        f"Confidence: category {result.category_confidence:.0%}, diet {result.diet_confidence:.0%}."
        " A suggestion only: you decide."
    )
    if result.needs_review:
        st.warning("Not sure about this photo. Check the category and diet yourself.")
    if result.size_confidence >= CONFIDENCE:
        st.caption(f"Size guess: about {_kg_range(*result.kg_range, in_meals=False)}.")
    return result, fresh


def _kg_range(low, high, in_meals):
    if math.isinf(high):
        kg, meals = f"{kilograms(low)} or more", f"{kg_to_meals(low)} meals or more"
    else:
        kg = f"{low:g} to {kilograms(high)}"
        meals = f"{kg_to_meals(low)} to {kg_to_meals(high)} meals"
    return f"{kg} ({meals})" if in_meals else kg


def _check_size(suggestion, amount, in_meals):
    """Warn when the typed quantity is far from the photo's rough size. It never blocks."""
    kg = meals_to_kg(amount) if in_meals else amount
    low, high = suggestion.kg_range
    if suggestion.size_confidence < CONFIDENCE or low <= kg <= high:
        return
    typed = f"{amount:g} meals ({kilograms(kg)})" if in_meals else kilograms(kg)
    fits = _kg_range(low, high, in_meals)
    # The size guess cannot be measured (plan.md): show its range and ask for another photo or a
    # check, but never tell the person what quantity to enter.
    st.warning(
        f"The photo suggests about {fits}, but you entered {typed}."
        " Upload a different photo, or check the quantity."
    )


def _fill(message):
    """Put the sure details into every tier's fields, and remember them to label them."""
    reading = read_message(message)
    filled = {"diet": reading.diet.value}
    for tier in shelf_life.TIERS:
        category, amount = reading.category.value, reading.quantity.value
        filled[f"category_{tier}"] = category if category in categories_for(tier) else None
        for unit in _units(tier):  # both units, so switching unit keeps the suggestion
            filled[f"quantity_{tier}_{unit}"] = amount_for(tier, unit, amount) if amount else None
    st.session_state.update(filled)
    st.session_state["filled"] = filled
    st.session_state["reading"] = reading


def _apply_photo(suggestion):
    """A photo fills only empty fields it is sure about, so it never replaces a choice."""
    filled = st.session_state.setdefault("filled", {})
    wanted = {"diet": suggestion.diet_detail.value}
    for tier in shelf_life.TIERS:
        if suggestion.category in categories_for(tier):
            wanted[f"category_{tier}"] = suggestion.category_detail.value
    for key, value in wanted.items():
        if value and st.session_state.get(key) is None:
            st.session_state[key] = filled[key] = value


def _message_box():
    """The message and its Fill button. True when the form was just filled from it."""
    message = st.text_area(
        "Describe the food in a message (optional)", key="message", max_chars=MAX_CHARS,
        placeholder="paneer curry bacha hai, 30 plates",
    )
    pressed = st.button("Fill the form", key="fill") and bool(message.strip())
    if pressed:
        with st.spinner("Reading your message..."):
            _fill(message)
    if reading := st.session_state.get("reading"):
        st.caption(
            "Read by the model on this computer and word rules." if reading.by_model
            else "Read by word rules only, without the model on this computer."
        )
    # Streamlit forgets a field while another tier's is shown. Writing it back keeps what
    # it holds now, including any correction.
    for key in FIELDS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]
    return pressed


def _detail(from_message, from_photo):
    """What to say under a field: what the message told, else what the photo did."""
    if from_message and (from_message.value or from_message.guess):
        return from_message
    return from_photo or from_message


def _label(key, detail, show):
    """Under a field: "Suggested" until it is changed, or a request to choose."""
    if not detail:  # neither a message nor a photo said anything about it
        return
    value = st.session_state.get(key)
    filled = st.session_state.get("filled", {}).get(key)
    if filled is not None:
        if value == filled:
            st.badge("Suggested", color="orange", icon=ICONS["orange"])
    elif value is None:
        guess = f" (maybe {show(detail.guess)})" if detail.guess else ""
        st.caption(f"Not sure, please choose{guess}.")


def _go(step):
    st.session_state["step"] = step


@st.dialog("Posted")
def _posted(words):
    """A pop-up, so the confirmation is not missed. OK or the cross closes it."""
    st.markdown(words)
    if st.button("OK", type="primary", key="posted_ok"):
        st.rerun()


def _start_again():
    """Back to step 1 with an empty form, as on a first visit. The photo is left as it is."""
    keys = ["step", "tier", "message", "cooked", "storage", "filled", "reading", "missing", *FIELDS]
    for key in [*keys, *(k for k in st.session_state if k.startswith("tick_"))]:
        st.session_state.pop(key, None)


def _to_confirm():
    """Move on only when the food is described; otherwise name everything still missing."""
    state = st.session_state
    tier = state["tier"]
    unit = state.get("unit", "meals") if tier == "people" else "kg"
    wanted = (
        (f"category_{tier}", "Choose a category"),
        ("diet", "Choose veg or non-veg"),
        (f"quantity_{tier}_{unit}", "Enter a quantity."),
    )
    state["missing"] = [words for key, words in wanted if state.get(key) is None]
    if not state["missing"]:
        _go(3)


def _food(tier, suggestion, now):
    """Step 2: what the food is. Returns the details as the person left them."""
    reading = st.session_state.get("reading")
    # Widget keys carry the tier, so a choice never survives into a tier that forbids it.
    categories = categories_for(tier)
    key = f"category_{tier}"
    if suggestion and suggestion.category == "scraps" and tier != "compost":
        st.info("The photo looks like plate scraps. Choose Compost to use that category.")
    first, second = st.columns(2, gap="medium")
    with first:
        # Nothing is pre-selected: the supplier, their message or their photo says what it is.
        category = st.selectbox(
            "Category", categories, format_func=CATEGORY_LABELS.get, key=key,
            index=None, placeholder="Choose a category",
        )
        if reading and reading.category.value and reading.category.value not in categories:
            st.caption("Sounds like scraps, which can only go to compost.")
        else:
            seen = suggestion and suggestion.category in categories and suggestion.category_detail
            _label(key, _detail(reading and reading.category, seen), CATEGORY_LABELS.get)
    with second:
        diet = st.radio(
            "Diet", list(DIET_LABELS), format_func=DIET_LABELS.get, key="diet", horizontal=True,
            index=None,
        )
        seen = suggestion and suggestion.diet_detail
        _label("diet", _detail(reading and reading.diet, seen), DIET_LABELS.get)
    first, second = st.columns(2, gap="medium")
    with first:
        unit = "kg"
        if tier == "people":
            unit = st.radio(
                "Quantity in", _units(tier), format_func=str.capitalize, key="unit",
                horizontal=True,
            )
        in_meals = unit == "meals"
        limit = actions.MAX_BATCH_KG
        quantity_key = f"quantity_{tier}_{unit}"
        amount = st.number_input(
            "Quantity (meals)" if in_meals else "Quantity (kg)",
            min_value=1 if in_meals else min_kg(tier),
            max_value=kg_to_meals(limit) if in_meals else float(limit),
            value=None, step=1 if in_meals else 1.0, key=quantity_key,
        )
        if suggestion and amount is not None:
            _check_size(suggestion, amount, in_meals)
        if reading:
            _label(quantity_key, reading.quantity, lambda g: f"{g[0]:g} {g[1]}")
    with second:
        earlier = (now - timedelta(minutes=30)).time().replace(second=0, microsecond=0)
        st.session_state.setdefault("cooked", earlier)
        cooked = st.time_input("Cooked at", key="cooked", step=60)
        storage = st.selectbox(
            "Storage", shelf_life.STORAGE, format_func=STORAGE_LABELS.get, key="storage"
        )
    cooked_at = datetime.combine(now.date(), cooked, IST)
    if cooked_at > now:  # a time later than now was yesterday
        cooked_at -= timedelta(days=1)
    return category, diet, amount, in_meals, cooked_at, storage


def _summary(tier, category, diet, amount, in_meals, deadline, now):
    """The batch as it stands, with its deadline large."""
    st.subheader("Your batch so far")
    if deadline:
        st.html(style.deliver_by(clock(deadline, now)))
        time_left_chip(deadline, now)
        st.caption("From the shelf-life table, which is not yet verified.")
    else:
        st.caption("Choose a category to see the deadline.")
    food = CATEGORY_LABELS.get(category, "Not chosen yet")
    if diet:
        food += f", {DIET_LABELS[diet].lower()}"
    how_much = "Not entered yet"
    if amount is not None:
        kg = meals_to_kg(amount) if in_meals else amount
        how_much = kilograms(kg)
        if tier == "people":  # food for people is also shown in meals
            how_much = f"{quantity(kg, tier)}, {how_much}"
    for label, value in (("For", TIER_LABELS[tier]), ("Food", food), ("Amount", how_much)):
        with st.container(horizontal=True, horizontal_alignment="distribute"):
            st.caption(label, width="content")
            st.markdown(f"**{value}**", width="content")


def _post(conn, donor_id, now, voice_log):
    if "tier" not in st.session_state:  # first visit, or the fields were dropped: start again
        st.session_state["step"] = 1
    step = st.session_state["step"]
    st.title(STEP_TITLES[step - 1])
    if posted := st.session_state.pop("posted", None):
        st.success(posted)  # stays when the pop-up is closed with its cross; OK reruns and clears it
        _posted(posted)
    style.show_only_step(step)
    main, side = st.columns([2, 1], gap="medium")
    with main:
        st.html(style.steps(step, STEPS))
        with st.container(border=True, key="step_1"):
            tier = st.radio(
                "Who is this food for?", shelf_life.TIERS, format_func=TIER_LABELS.get,
                captions=TIER_HELP, key="tier", horizontal=True,
            )
            st.button("Continue", type="primary", key="to_food", on_click=_go, args=(2,))
            voice.recorder(donor_id, now, voice_log)
        with st.container(border=True, key="step_2"):
            typed, shown = st.columns(2, gap="medium")
            with typed:
                just_filled = _message_box()
            with shown:
                suggestion, fresh = _photo()
            if suggestion and (fresh or just_filled):  # the message first; the photo fills gaps
                _apply_photo(suggestion)
            category, diet, amount, in_meals, cooked_at, storage = _food(tier, suggestion, now)
            for words in st.session_state.pop("missing", []):
                st.error(words)
            with st.container(horizontal=True, horizontal_alignment="distribute"):
                st.button("Back", key="back_to_tier", on_click=_go, args=(1,))
                st.button("Continue", type="primary", key="to_confirm", on_click=_to_confirm)
        deadline = category and shelf_life.deadline(tier, category, storage, cooked_at)
        with st.container(border=True, key="step_3"):
            if deadline:  # on a phone the summary falls below the Confirm button
                st.html(style.deliver_by(clock(deadline, now), phone_only=True))
            ticked = safety_ticks(tier, f"tick_{tier}")
            with st.container(horizontal=True, horizontal_alignment="distribute"):
                st.button("Back", key="back_to_food", on_click=_go, args=(2,))
                confirmed = st.button("Confirm batch", type="primary", key="confirm_batch")
            if confirmed:
                if amount is None:
                    st.error("Enter a quantity.")
                else:
                    try:
                        batch_id = actions.post_batch(
                            conn, donor_id=donor_id, tier=tier, category=category, diet=diet,
                            quantity_kg=meals_to_kg(amount) if in_meals else amount,
                            cooked_at=cooked_at, storage=storage, ticked=ticked, now=now,
                        )
                    except ValueError as error:
                        st.error(sentence(str(error)))
                    else:  # say so on the first step of an empty form, so it cannot be posted twice
                        st.session_state["posted"] = (
                            f"Batch {batch_id} posted. Deliver by {clock(deadline, now)}."
                        )
                        _start_again()
                        st.rerun()
            st.caption("Nothing is matched until you confirm.")
    with side, st.container(border=True, key="summary"):
        _summary(tier, category, diet, amount, in_meals, deadline, now)


def _donations(conn, donor_id, now):
    st.title("My donations")
    batches = queries.donor_batches(conn, donor_id)
    if not batches:
        st.info("No donations yet. Post your first surplus.")
        return
    matches = defaultdict(list)
    for match in queries.matches_for_donor(conn, donor_id):
        matches[match["batch_id"]].append(match)
    if len(batches) > SHOWN_BATCHES:
        st.caption(f"Showing {SHOWN_BATCHES} of {len(batches)} batches, open ones first.")
    shown = batches[:SHOWN_BATCHES]
    for start in range(0, len(shown), 2):  # two to a row; the order reads left to right
        for column, batch in zip(st.columns(2, gap="medium"), shown[start : start + 2]):
            with column:
                _batch(conn, batch, matches[batch["id"]], now)


def _batch(conn, batch, matches, now):
    with card(f"batch_{batch['id']}"):
        st.markdown(
            f"**{CATEGORY_LABELS[batch['category']]}** for"
            f" {TIER_LABELS[batch['tier']].lower()},"
            f" {quantity(batch['quantity_kg'], batch['tier'])}"
        )
        with st.container(horizontal=True):
            status_chip(batch["status"])
            if batch["status"] == "open":
                deadline_chip(batch["deadline"], now)
        if batch["status"] == "open" and not any(
            m["status"] == "accepted" and m["vehicle_id"] for m in matches
        ):
            st.caption("Pickup time: not planned yet.")
        for match in matches:
            tier = TIER_OF_RECEIVER[match["receiver_type"]]
            with st.container(horizontal=True, vertical_alignment="center"):
                # st.text: a stored name is never read as Markdown or turned into a link.
                st.text(
                    f"{match['receiver_name']}: {quantity(match['quantity_kg'], tier)}",
                    width="content",
                )
                status_chip(match["status"])
            if match["status"] == "accepted" and match["pickup_at"]:
                pickup = clock(datetime.fromisoformat(match["pickup_at"]), now)
                st.text(f"Pickup {pickup}, {match['vehicle_name']}")
                live.van(database_file(conn), match["id"], "pickup")
        if batch["status"] == "expired" and batch["tier"] != "compost":
            _move(conn, batch, now)


def _move(conn, batch, now):
    with st.expander("Missed its deadline: move it down"):
        lower = shelf_life.TIERS[shelf_life.TIERS.index(batch["tier"]) + 1 :]
        for tier in lower:
            ticked = safety_ticks(tier, f"move_{batch['id']}_{tier}")
            label = f"Move to {TIER_LABELS[tier].lower()}"
            if st.button(label, key=f"move_{batch['id']}_{tier}"):
                try:
                    move_down(conn, batch["id"], tier, ticked, now)
                except ValueError as error:
                    st.error(sentence(str(error)))
                else:
                    st.rerun()
