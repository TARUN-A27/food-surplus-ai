from collections import defaultdict
from datetime import datetime, timedelta

import streamlit as st

from intake import shelf_life
from intake.text_parser import MAX_CHARS, read_message
from intake.units import IST, kg_to_meals, meals_to_kg
from match.runs import move_down
from store import actions, queries
from store.db import database_file
from ui import food_photo, live, style, voice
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
    added = [k for k in st.session_state if k.startswith(("tick_", "extra_"))]
    for key in [*keys, *added]:
        st.session_state.pop(key, None)


def _add_food():
    state = st.session_state
    number = state["food_count"] = state.get("food_count", 0) + 1  # never reused: starts empty
    state["extra_foods"] = [*state.get("extra_foods", []), number]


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
    for number, extra in enumerate(state.get("extra_foods", []), 2):
        if words := voice.still_needed(f"extra_{extra}", tier):
            state["missing"].append(f"Food {number}: {words}.")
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
        if suggestion:
            food_photo.check_diet(suggestion, diet)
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
            food_photo.check_size(suggestion, amount, in_meals)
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


def _listed(foods, now):
    """Every food about to be confirmed, a line each with its deadline."""
    for food in foods:
        words = CATEGORY_LABELS.get(food["category"], "Not chosen yet")
        if food["diet"]:
            words += f", {DIET_LABELS[food['diet']].lower()}"
        if food["amount"] is not None:
            amount = food["amount"]
            kg = meals_to_kg(amount) if food["unit"] == "meals" else amount
            words += f", {quantity(kg, food['tier'])}"
        if food["category"]:
            deadline = shelf_life.deadline(
                food["tier"], food["category"], food["storage"], food["cooked_at"]
            )
            words += f". Deliver by {clock(deadline, now)}"
        st.markdown(f"**{food['label']}**: {words}.")


def _confirm(conn, donor_id, now, foods, ticked):
    """Post what step 3 shows: one batch, or several together or none."""
    if len(foods) == 1:
        [food] = foods
        if food["amount"] is None:
            st.error("Enter a quantity.")
            return
        [batch] = voice.batches(foods, donor_id, ticked)
        del batch["label"]  # one food needs no number in a refusal
        try:
            batch_id = actions.post_batch(conn, **batch, now=now)
        except ValueError as error:
            st.error(sentence(str(error)))
            return
        deadline = shelf_life.deadline(
            food["tier"], food["category"], food["storage"], food["cooked_at"]
        )
        words = f"Batch {batch_id} posted. Deliver by {clock(deadline, now)}."
    else:
        problems = [f"{f['label']}: {m}." for f in foods if (m := voice.missing(f))]
        for problem in problems:
            st.error(problem)
        if problems:
            return
        try:
            posted = actions.post_batches(conn, voice.batches(foods, donor_id, ticked), now)
        except ValueError as error:
            st.error(sentence(str(error)))
            return
        words = f"Posted {len(posted)} batches. Find them in My donations."
    # Say so on the first step of an empty form, so it cannot be posted twice.
    st.session_state["posted"] = words
    _start_again()
    st.rerun()


def _post(conn, donor_id, now, voice_log):
    if "tier" not in st.session_state:  # first visit, or the fields were dropped: start again
        st.session_state["step"] = 1
        st.session_state.pop("extra_foods", None)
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
            extras = st.session_state.get("extra_foods", [])
            if extras:
                st.subheader("Food 1")
            typed, shown = st.columns(2, gap="medium")
            with typed:
                just_filled = _message_box()
            with shown:
                suggestion, fresh = food_photo.read()
            if suggestion and (fresh or just_filled):  # the message first; the photo fills gaps
                _apply_photo(suggestion)
            category, diet, amount, in_meals, cooked_at, storage = _food(tier, suggestion, now)
            first = {
                "label": "Food 1", "tier": tier, "category": category, "diet": diet,
                "amount": amount, "unit": "meals" if in_meals else "kg",
                "cooked_at": cooked_at, "storage": storage,
            }
            more = [
                voice.food_card(f"extra_{extra}", number, None, tier, None, now, boxed=False)
                for number, extra in enumerate(extras, 2)
            ]
            foods = [first, *filter(None, more)]  # None: left out
            st.button("Add another food", key="add_food", on_click=_add_food)
            for words in st.session_state.pop("missing", []):
                st.error(words)
            with st.container(horizontal=True, horizontal_alignment="distribute"):
                st.button("Back", key="back_to_tier", on_click=_go, args=(1,))
                st.button("Continue", type="primary", key="to_confirm", on_click=_to_confirm)
        deadline = category and shelf_life.deadline(tier, category, storage, cooked_at)
        with st.container(border=True, key="step_3"):
            # On a phone the summary falls below the Confirm button, so it is repeated here.
            if len(foods) > 1:
                with st.container(key="phone_list"):
                    _listed(foods, now)
            elif deadline:
                st.html(style.deliver_by(clock(deadline, now), phone_only=True))
            tiers = [t for t in shelf_life.TIERS if any(food["tier"] == t for food in foods)]
            ticked = {}
            for each in tiers:
                if len(tiers) > 1:
                    st.markdown(f"**For {TIER_LABELS[each].lower()}**")
                ticked[each] = safety_ticks(each, f"tick_{each}")
            with st.container(horizontal=True, horizontal_alignment="distribute"):
                st.button("Back", key="back_to_food", on_click=_go, args=(2,))
                count = len(foods)
                confirmed = st.button(
                    "Confirm batch" if count == 1 else f"Confirm {count} batches",
                    type="primary", key="confirm_batch",
                )
            if confirmed:
                _confirm(conn, donor_id, now, foods, ticked)
            st.caption("Nothing is matched until you confirm.")
    with side, st.container(border=True, key="summary"):
        if len(foods) > 1:
            st.subheader("Your batches so far")
            _listed(foods, now)
        else:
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
