"""Reading a donor's words into batch details: word rules, with a model on this computer.

Nothing here decides anything. Each detail is either sure enough to fill into the form, or left
for the person to choose, with a guess where there is one (text intake design, 2026-11-30).
Spoken words can hold several foods: the model splits them, and the rules read each one
(voice intake design, 2026-11-30).
"""

import json
import os
import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, time
from http.client import HTTPException
from math import isfinite
from urllib.request import ProxyHandler, Request, build_opener

from intake.shelf_life import CATEGORIES, PERISHABLE
from intake.spoken import heard_time, plain

MODEL = "qwen3:4b-instruct-2507-q4_K_M"  # FOOD_TEXT_MODEL overrides it; "off" turns it off
URL = "http://localhost:11434/api/chat"  # Ollama on this computer
TIMEOUT_SECONDS = 20
SPOKEN_TIMEOUT_SECONDS = 60  # a list of foods takes longer, and the first one loads the model
MAX_CHARS = 500
MAX_SPOKEN_CHARS = 1000  # 30 seconds of speech
MAX_ITEMS = 10
DIETS = ("veg", "non_veg")
UNITS = ("meals", "kg")


def _words(pattern):
    return re.compile(rf"\b(?:{pattern})\b", re.IGNORECASE)


NON_VEG = _words(
    r"non[\s-]?veg(?:etarian)?|eggs?|anda|ande|omell?ettes?|omelets?|chicken|murgh?[ai]?|mutton"
    r"|gosht|meat|lamb|pork|beef|duck|turkey|bacon|sausages?|salami|keema|kheema|qeema|fish"
    r"|machh?li|machhi|pomfret|surmai|prawns?|shrimps?|jhinga|crabs?|seafood"
    # Other Indian languages. No word list is complete: the supplier still checks.
    r"|meen|chemmeen|nethili|maach|mach|machh?er|ilish|hilsa|rohu|bhetki|masoli|royyalu"
    r"|kozhi|koli|kodi|kombdi|erachi|irachi|mamsam|mangsho|motton|bakra|boti|kaleji|paya"
    r"|nihari|haleem|muttai|mutta|motte|guddu|gudlu"
)  # not "ham": in Hinglish it means "we"
VEG = _words(r"veg|vegetarian|shakahari")
# Its spellings, and how the speech model has misheard it.
_BIRYANI = (
    "biryani|biriyani|biriani|biriyan|briyani|miryani|miriyani|miriani|miri\u00e1ni|miryane"
    "|miriyane|brianne"
)
CATEGORY_WORDS = {
    category: _words(pattern)
    for category, pattern in {
        "cooked_meal": rf"rice|chawal|{_BIRYANI}|pulao|pulav"
        r"|pilaf|pilav|khichdi|khichri|noodles|pasta|upma|poha|pongal|idlis?|dosas?|thalis?"
        r"|poriyal|fry|fries|roast|kebabs?|cutlets?|vadas?|vadai|bonda|bajji|pakor[ai]s?"
        r"|samosas?|sandwich(?:es)?",
        # Every kind of curry or gravy dish, and milk dishes.
        "gravy_dairy": r"curry|curries|gravy|gravies|dal|daal|dhal|sambar|sambhar|rasam|kadhi"
        r"|paneer|curd|dahi|yogh?urt|raita|kheer|payasam|milk|doodh|custard|rabri|lassi"
        r"|buttermilk|chutney|kurma|korma|kootu|kuzhambu|kulambu|kozhambu|pulusu|gojju|salna"
        r"|salan|rajma|chole|chana\s+masala|saag|stew|soup|kofta",
        "cut_fruit": r"(?:cut|chopped|sliced)\s+(?:fresh\s+)?fruits?|fruit\s+(?:salad|chaat)",
        "bread": r"rotis?|chap(?:p)?ath?is?|phulkas?|naans?|paran?thas?|puris?|pooris?|kulchas?"
        r"|bhaturas?|breads?|buns?|pav",
        "produce": r"vegetables?|veggies|tomato(?:es)?|onions?|potato(?:es)?|fruits?|bananas?"
        r"|apples?|carrots?|spinach|palak",
        "scraps": r"peels?|scraps?|waste|spoiled|spoilt|kharab|compost",
    }.items()
}
_NUMBER = r"(?<![\d.:])(\d+(?:\.\d+)?)(?![\d:])"
_UNIT_WORDS = {
    # A litre of food is read as a kilogram: close enough for curry and dal, and shown.
    "kg": r"kg|kgs|kilo|kilos|kilogram|kilograms|litres?|liters?|ltrs?",
    "meals": r"meals?|plates?|servings?|portions?|people|persons?|logon|log|pax",
}
AMOUNTS = {
    unit: re.compile(
        rf"{_NUMBER}\s*(?:(?:veg|non[\s-]?veg|full|more)\s+)?(?:{words})\b", re.IGNORECASE
    )
    for unit, words in _UNIT_WORDS.items()
}
# Dishes with no meat, fish or egg, and dishes that can be made either way.
VEG_DISHES = _words(
    r"sambar|sambhar|rasam|dal|daal|dhal|paneer|curd|dahi|yogh?urt|raita|kheer|payasam|milk"
    r"|doodh|custard|rabri|lassi|buttermilk|chutney|rice|chawal|idlis?|dosas?|upma|poha|pongal"
    r"|rotis?|chap(?:p)?ath?is?|phulkas?|naans?|paran?thas?|puris?|pooris?|kootu|poriyal|rajma"
    r"|chole|kadhi|saag|vegetables?|veggies|fruits?|salad"
)
EITHER = _words(
    rf"curry|curries|gravy|gravies|kurma|korma|{_BIRYANI}|pulao"
    r"|pulav|pilaf|pilav|fried\s+rice|noodles|pasta|soup|stew|fry|fries|roast|kebabs?|cutlets?"
    r"|samosas?|sandwich(?:es)?|thalis?|meals|salna|salan|kofta"
)
# A unit word, also stuck to its number ("10kg"), to notice an amount that could not be read.
UNIT_MENTION = re.compile(
    rf"(?<![A-Za-z])(?:{'|'.join(_UNIT_WORDS.values())})(?![A-Za-z])", re.IGNORECASE
)
# Where one food's words may end and the next begin.
BETWEEN_FOODS = re.compile(r"\s+(?:and|with|aur|और|மற்றும்|அப்புறம்)\s+|[.;।]\s+", re.IGNORECASE)
FRIDGE = _words(r"fridge|refrigerator|refrigerated|chilled|freezer|cold\s+(?:room|storage)")
RANGE = re.compile(
    rf"\d\s*(?:-|–|—|\bto\b|\bor\b)\s*\d+(?:\.\d+)?\s*(?:{'|'.join(_UNIT_WORDS.values())})\b",
    re.IGNORECASE,
)

SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": ["string", "null"], "enum": [*CATEGORIES, None]},
        "diet": {"type": ["string", "null"], "enum": [*DIETS, None]},
        # A plain number: with "number or null" the model answered null for every quantity.
        "quantity": {"type": "number"},
        "unit": {"type": "string", "enum": [*UNITS, "none"]},
    },
    "required": ["category", "diet", "quantity", "unit"],
}
PROMPT = (
    "Read a food donor's message from India (English or Hinglish) and fill the JSON fields. "
    "category: cooked_meal (rice, biryani, dry dishes), gravy_dairy (curry, dal, paneer, curd,"
    " sweets with milk), cut_fruit, bread (bread, roti, chapati), produce (whole raw vegetables"
    " or fruit), scraps (peels, plate waste, spoiled food). diet: veg or non_veg. quantity and "
    "unit: only meals (plates, servings, people fed) or kg. quantity is 0 and unit is none when"
    " not said. Use null for category or diet the message does not tell."
)


@dataclass(frozen=True)
class Detail:
    value: object = None  # filled into the form: sure enough
    guess: object = None  # only shown, when not sure


@dataclass(frozen=True)
class Reading:
    category: Detail
    diet: Detail
    quantity: Detail  # (number, "meals" or "kg")
    by_model: bool  # False: only the word rules read it


def _found(text):
    """The categories the words point to."""
    found = {category for category, words in CATEGORY_WORDS.items() if words.search(text)}
    # "cut fruit" is not produce, and peels of vegetables are scraps.
    if found & {"cut_fruit", "scraps"}:
        found.discard("produce")
    return found


def _common_category(text, said):
    """For spoken food: any variety goes under its common category (the user, 2026-11-30).

    The words decide; a dish with no known word takes the model's category only when that is
    one with the shortest times, so a mistake never gives food longer than it should have.
    """
    found = _found(text)
    if said in found:
        return Detail(said)
    if len(found) == 1:
        return Detail(found.pop())
    if "gravy_dairy" in found:  # a mix with a gravy
        return Detail("gravy_dairy")
    if not found and said in PERISHABLE:
        return Detail(said)
    return Detail(guess=said)


def _category(text, said):
    found = _found(text)
    if said in found or (said is None and len(found) == 1):
        return Detail(said or found.pop())
    return Detail(guess=said)


def _diet(text, said):
    if NON_VEG.search(text):
        return Detail("non_veg")  # the word wins over the model
    # Veg is never filled: a word for fish or meat that is not listed could sit beside "veg".
    if VEG.search(text) and said != "non_veg":
        said = "veg"
    return Detail(guess=said)


def _meal_diet(text, said):
    """For spoken food: veg or non-veg read from the meal (the user, 2026-11-30).

    A meat, fish or egg word, or the model saying non-veg, means non-veg. Veg is filled when
    the supplier says veg, or the dish has no meat and is never made with it; when the model
    disagrees with a spoken "veg", or the dish can be either, the supplier chooses.
    """
    if NON_VEG.search(text):
        return Detail("non_veg")
    if VEG.search(text):
        return Detail("veg") if said != "non_veg" else Detail(guess=said)
    if said == "non_veg":  # the safe side: it never reaches a veg-only receiver
        return Detail("non_veg")
    if VEG_DISHES.search(text) and not EITHER.search(text):
        return Detail("veg")
    return Detail(guess=said)


def _whole(number):
    return int(number) if number == int(number) else number


def _every_amount(text):
    """Each amount with its unit, as often as it is said."""
    return [
        (_whole(float(match)), unit_name)
        for unit_name, pattern in AMOUNTS.items()
        for match in pattern.findall(text)
    ]


def _amounts(text):
    """The different amounts in the text, such as {(30, "meals"), (8, "kg")}."""
    return set(_every_amount(text))


def _quantity(text, number, unit):
    found = _amounts(text)
    if len(found) == 1 and not RANGE.search(text):
        return Detail(found.pop())
    # The model's number counts as a guess only if the person wrote it.
    if number and unit in UNITS and re.search(rf"(?<![\d.]){number:g}(?![\d.])", text):
        return Detail(guess=(_whole(number), unit))
    return Detail()


def _checked(answer):
    """The model's answer with anything unlisted turned into None."""
    category, diet = answer.get("category"), answer.get("diet")
    quantity, unit = answer.get("quantity"), answer.get("unit")
    amount = (
        isinstance(quantity, (int, float)) and not isinstance(quantity, bool)
        and isfinite(quantity) and quantity > 0
    )
    return {
        "category": category if category in CATEGORIES else None,
        "diet": diet if diet in DIETS else None,
        "quantity": quantity if amount else None,
        "unit": unit if unit in UNITS else None,
    }


def _chat(schema, messages, timeout, check, **options):
    """Ask the model on this computer. None when it is off, absent, slow or unreadable."""
    name = os.environ.get("FOOD_TEXT_MODEL", MODEL)
    if name in ("", "off"):
        return None
    body = {
        "model": name, "stream": False, "format": schema,
        "options": {"temperature": 0, **options}, "messages": messages,
    }
    request = Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        # No proxy: the words must stay on this computer.
        with build_opener(ProxyHandler({})).open(request, timeout=timeout) as reply:
            return check(json.loads(json.load(reply)["message"]["content"]))
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return None


def ask_model(text: str) -> dict | None:
    """The model's reading of a typed message."""
    messages = [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}]
    return _chat(SCHEMA, messages, TIMEOUT_SECONDS, _checked)


def read_message(text: str, ask: Callable[[str], dict | None] | None = None) -> Reading:
    text = text[:MAX_CHARS]
    answer = (ask or ask_model)(text)
    said = answer or {}
    clear = plain(text)  # Hindi, Tamil and number words in the rules' words
    return Reading(
        category=_category(clear, said.get("category")),
        diet=_diet(clear, said.get("diet")),
        quantity=_quantity(clear, said.get("quantity"), said.get("unit")),
        by_model=answer is not None,
    )


# ---- spoken words: several foods at once ----

_ITEM = {
    "type": "object",
    "properties": {
        "words": {"type": "array", "items": {"type": "string"}},
        "category": {"type": "string", "enum": [*CATEGORIES, "unknown"]},
        "diet": {"type": "string", "enum": [*DIETS, "unknown"]},
    },
    "required": ["words", "category", "diet"],
}
ITEMS_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": _ITEM}},
    "required": ["items"],
}
ITEMS_PROMPT = """A food donor in India speaks about surplus food, in English, Hindi or Tamil, \
often
mixed. The text comes from speech recognition, so spellings can be wrong.

Split it into one item for each different food the donor names, in the order said. For each item:
- "words": the parts of the text about this food, copied exactly, letter for letter, in the
  same script: its name, amount, time cooked and where it is kept. If something is said about
  all the foods, copy it into every item.
- "category": only the broad kind, whatever the dish is called: cooked_meal (any rice, biryani,
  tiffin, dry or fried dish), gravy_dairy (any curry or gravy of any variety: sabzi with gravy,
  dal, sambar, rasam, kuzhambu, kurma, kootu, rajma; also paneer, curd, chutney, milk sweets),
  cut_fruit, bread (bread, roti, chapati, puri), produce (whole raw vegetables or fruit),
  scraps (peels, plate waste, spoiled food).
- "diet": non_veg for any egg, meat, chicken or fish; veg when the donor says veg or the dish is
  vegetarian (sambar, dal, paneer, curd, rice, idli, roti, vegetables); unknown when it could
  be either (biryani, curry or kurma with nothing more said).
If no food is named, give no items. Never add a food that was not said."""


def _shown(*foods):
    return json.dumps({"items": list(foods)}, ensure_ascii=False)


# Worked examples. Change them only with the measurements in the voice intake design in view.
_EXAMPLES = (
    (
        "20 plates veg biryani made at 12, and 5 kg curd in the fridge",
        _shown(
            {"words": ["20 plates veg biryani made at 12"], "category": "cooked_meal",
             "diet": "veg"},
            {"words": ["5 kg curd in the fridge"], "category": "gravy_dairy", "diet": "unknown"},
        ),
    ),
    (
        "सब कुछ फ्रिज में है, दस किलो दाल और बीस लोगों के लिए चावल",
        _shown(
            {"words": ["सब कुछ फ्रिज में है", "दस किलो दाल"], "category": "gravy_dairy",
             "diet": "unknown"},
            {"words": ["सब कुछ फ्रिज में है", "बीस लोगों के लिए चावल"], "category": "cooked_meal",
             "diet": "unknown"},
        ),
    ),
    (
        "எங்க வீட்ல ரசம் சாதம் ஒரு பத்து பேர் சாப்பிடலாம் அப்புறம் முட்டை பொரியல் ஒரு கிலோ",
        _shown(
            {"words": ["ரசம் சாதம் ஒரு பத்து பேர் சாப்பிடலாம்"], "category": "cooked_meal",
             "diet": "unknown"},
            {"words": ["முட்டை பொரியல் ஒரு கிலோ"], "category": "cooked_meal", "diet": "non_veg"},
        ),
    ),
)


def _listed(answer):
    items = answer["items"]
    if not isinstance(items, list):
        raise ValueError("no list of items")
    return [item for item in items if isinstance(item, dict)]


def ask_items(text: str) -> list[dict] | None:
    """The model's split of spoken words into foods."""
    messages = [{"role": "system", "content": ITEMS_PROMPT}]
    for said, answer in _EXAMPLES:
        messages += [{"role": "user", "content": said}, {"role": "assistant", "content": answer}]
    messages.append({"role": "user", "content": text})
    # Room for the examples, thirty seconds of Tamil (many tokens a word) and the answer.
    return _chat(ITEMS_SCHEMA, messages, SPOKEN_TIMEOUT_SECONDS, _listed, num_ctx=4096)


@dataclass(frozen=True)
class Item:
    """One food heard: what the supplier said about it, and what the rules read from that."""

    words: str
    category: Detail
    diet: Detail
    quantity: Detail
    storage: str | None = None  # "chilled" when a fridge is said
    cooked: time | None = None  # a time said for this food: it fills the cooked time


@dataclass(frozen=True)
class Spoken:
    items: tuple[Item, ...]
    by_model: bool  # False: the whole text was read as one food
    unlisted: tuple[str, ...] = ()  # amounts said that no item holds
    unlisted_time: time | None = None  # a cooked time said that no item holds


def _same(text):
    """Text with case, punctuation and spacing evened out, to find copied words."""
    letters = unicodedata.normalize("NFC", text).casefold()
    return " ".join(
        "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in letters).split()
    )


def _spoken_quantity(text):
    """One readable amount, and no second unit word whose number was lost in hearing."""
    amounts = sum(len(pattern.findall(text)) for pattern in AMOUNTS.values())
    if len(UNIT_MENTION.findall(text)) > amounts:
        return Detail()
    return _quantity(text, None, None)


def _apart(words):
    """Foods the model kept together, when each part states its own amount."""
    parts = [part.strip(" ,.।") for part in BETWEEN_FOODS.split(words)]
    if len(parts) > 1 and all(len(_amounts(plain(part))) == 1 for part in parts):
        return parts
    return [words]


def _item(words, category, diet, now):
    clear = plain(words)
    return Item(
        words=words,
        category=_common_category(clear, category),
        diet=_meal_diet(clear, diet),
        quantity=_spoken_quantity(clear),
        storage="chilled" if FRIDGE.search(clear) else None,
        cooked=heard_time(words, now),
    )


def _letters(text):
    """The letters, marks and digits alone, and the place in `text` each came from."""
    kept = [
        (folded, place)
        for place, char in enumerate(text)
        for folded in char.casefold()
        if unicodedata.category(folded)[0] in "LMN"
    ]
    return "".join(letter for letter, _ in kept), [place for _, place in kept]


def _in_a_word(text, place):
    return 0 <= place < len(text) and unicodedata.category(text[place])[0] in "LMN"


def _as_heard(copy, text):
    """The stretch of the heard text that the model copied, even with its spacing or
    punctuation changed ("biry-ani" for biryani); "" when those words were not said."""
    heard, places = _letters(text)
    wanted, _ = _letters(unicodedata.normalize("NFC", copy))
    start = heard.find(wanted) if wanted else -1
    while start >= 0:
        first, last = places[start], places[start + len(wanted) - 1]
        if not _in_a_word(text, first - 1) and not _in_a_word(text, last + 1):  # whole words
            return text[first : last + 1]
        start = heard.find(wanted, start + 1)
    return ""


def _copied(entry, text):
    """The model's words that really are in the text, without one that repeats inside another."""
    words = entry.get("words")
    found = [
        heard
        for word in (words if isinstance(words, list) else [])
        if isinstance(word, str) and (heard := _as_heard(word, text).strip(" ,.।"))
    ]
    return [
        word for index, word in enumerate(found)
        if not any(
            f" {_same(word)} " in f" {_same(other)} " and (_same(word) != _same(other) or j < index)
            for j, other in enumerate(found) if j != index
        )
    ]


def _skipped(text, items, now):
    """Sentences naming a food and an amount that the model left out, each read as a food."""
    held = Counter(amount for item in items for amount in _every_amount(plain(item.words)))
    missing = Counter(_every_amount(plain(text))) - held
    taken = [_letters(words)[0] for item in items for words in item.words.split(", ")]
    added = []
    for part in BETWEEN_FOODS.split(text):
        part = part.strip(" ,.।")
        clear, letters = plain(part), _letters(part)[0]
        amounts = _every_amount(clear)
        if (
            len(amounts) == 1
            and missing[amounts[0]]
            and (_found(clear) or NON_VEG.search(clear))  # a food is named
            and not any(words in letters or letters in words for words in taken)
        ):
            added.append(_item(part, None, None, now))
            missing -= Counter(amounts)
    return added


def _dishes(words):
    """The food words in a food's words, such as {"biryani"}."""
    text = plain(words).lower()
    return {match for pattern in CATEGORY_WORDS.values() for match in pattern.findall(text)}


def _merged(items):
    """A dish named once without an amount and again with one is one food."""
    for bare in [item for item in items if not _every_amount(plain(item.words))]:
        for full in items:
            if (
                _every_amount(plain(full.words))
                and (full.category, full.diet) == (bare.category, bare.diet)
                # two cooked times or two places are two batches, with two deadlines
                and full.storage == bare.storage
                and (None in (bare.cooked, full.cooked) or bare.cooked == full.cooked)
                and _dishes(bare.words)
                and _dishes(bare.words) == _dishes(full.words)
            ):
                items[items.index(full)] = replace(
                    full, words=f"{bare.words}, {full.words}",
                    cooked=full.cooked or bare.cooked,
                )
                items.remove(bare)
                break
    return items


def read_speech(
    text: str, now: datetime, ask: Callable[[str], list[dict] | None] | None = None
) -> Spoken:
    """Each food in spoken words, for the supplier to check."""
    text = unicodedata.normalize("NFC", text[:MAX_SPOKEN_CHARS])
    answer = (ask or ask_items)(text)
    if answer is None:
        items = [_item(text, None, None, now)] if text.strip() else []
    else:
        items, seen = [], set()
        for entry in answer[:MAX_ITEMS]:
            words = _copied(entry, text)
            key = frozenset(map(_same, words))
            if not words or key in seen:  # invented, or the same food again
                continue
            seen.add(key)
            category = entry.get("category") if entry.get("category") in CATEGORIES else None
            diet = entry.get("diet") if entry.get("diet") in DIETS else None
            parts = _apart(", ".join(words))
            if len(parts) > 1:  # the model's one answer does not say which part it meant
                category = diet = None
            items += [_item(part, category, diet, now) for part in parts]
        items = _merged(items + _skipped(text, items, now))
    listed = Counter(amount for item in items for amount in _every_amount(plain(item.words)))
    left = Counter(_every_amount(plain(text))) - listed
    unlisted = sorted(f"{number:g} {unit}" for number, unit in left.elements())
    missed = None if any(item.cooked for item in items) else heard_time(text, now)
    return Spoken(tuple(items), answer is not None, tuple(unlisted), missed)
