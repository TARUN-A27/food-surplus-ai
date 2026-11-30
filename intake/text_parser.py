"""Reading a donor's message into batch details: word rules, with a model on this computer.

Nothing here decides anything. Each detail is either sure enough to fill into the form, or left
for the person to choose, with a guess where there is one (text intake design, 2026-11-30).
"""

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from http.client import HTTPException
from math import isfinite
from urllib.request import ProxyHandler, Request, build_opener

from intake.shelf_life import CATEGORIES

MODEL = "qwen3:4b-instruct-2507-q4_K_M"  # FOOD_TEXT_MODEL overrides it; "off" turns it off
URL = "http://localhost:11434/api/chat"  # Ollama on this computer
TIMEOUT_SECONDS = 20
MAX_CHARS = 500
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
CATEGORY_WORDS = {
    category: _words(pattern)
    for category, pattern in {
        "cooked_meal": r"rice|chawal|biryani|biriyani|pulao|pulav|khichdi|khichri|noodles"
        r"|pasta|upma|poha|pongal|idlis?|dosas?|thalis?",
        "gravy_dairy": r"curry|curries|gravy|dal|daal|dhal|sambar|sambhar|rasam|kadhi|paneer"
        r"|curd|dahi|yogh?urt|raita|kheer|payasam|milk|doodh|custard|rabri|lassi|buttermilk",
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
    "kg": r"kg|kgs|kilo|kilos|kilogram|kilograms",
    "meals": r"meals?|plates?|servings?|portions?|people|persons?|logon|log|pax",
}
AMOUNTS = {
    unit: re.compile(
        rf"{_NUMBER}\s*(?:(?:veg|non[\s-]?veg|full|more)\s+)?(?:{words})\b", re.IGNORECASE
    )
    for unit, words in _UNIT_WORDS.items()
}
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


def _category(text, said):
    found = {category for category, words in CATEGORY_WORDS.items() if words.search(text)}
    # "cut fruit" is not produce, and peels of vegetables are scraps.
    if found & {"cut_fruit", "scraps"}:
        found.discard("produce")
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


def _whole(number):
    return int(number) if number == int(number) else number


def _quantity(text, number, unit):
    found = {
        (_whole(float(match)), unit_name)
        for unit_name, pattern in AMOUNTS.items()
        for match in pattern.findall(text)
    }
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


def ask_model(text: str) -> dict | None:
    """Ask the model on this computer. None when it is off, absent, slow or unreadable."""
    name = os.environ.get("FOOD_TEXT_MODEL", MODEL)
    if name in ("", "off"):
        return None
    body = {
        "model": name, "stream": False, "format": SCHEMA, "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": text},
        ],
    }
    request = Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        # No proxy: the message must stay on this computer.
        with build_opener(ProxyHandler({})).open(request, timeout=TIMEOUT_SECONDS) as reply:
            return _checked(json.loads(json.load(reply)["message"]["content"]))
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return None


def read_message(text: str, ask: Callable[[str], dict | None] | None = None) -> Reading:
    text = text[:MAX_CHARS]
    answer = (ask or ask_model)(text)
    said = answer or {}
    return Reading(
        category=_category(text, said.get("category")),
        diet=_diet(text, said.get("diet")),
        quantity=_quantity(text, said.get("quantity"), said.get("unit")),
        by_model=answer is not None,
    )
