"""Spoken Hindi, Tamil and number words turned into the words the reading rules know.

Speech recognition writes Hindi and Tamil in their own scripts, and often writes numbers as
words. `plain` swaps those for the English words and digits the rules in `text_parser.py` read.
No list is complete: whatever is missed stays empty on screen for the supplier to fill.
"""

import re
import unicodedata
from datetime import datetime, time, timedelta


def _nfc(words):
    return {unicodedata.normalize("NFC", key): value for key, value in words.items()}


# Word -> the word the rules know. Matched whole.
_WORDS = _nfc({
    "खाद": "compost", "रात": "night", "कटे": "cut", "कटा": "cut", "कटी": "cut",
    "कीमा": "keema", "फल": "fruit", "नान": "naan", "पाल": "palak", "பால்": "milk",
    "साग": "saag",
    "நான்": "",  # only meaningful before "வெஜ்" (non veg): handled below
})
# Word start -> the word the rules know. Tamil joins endings onto words, so starts are matched.
_STARTS = _nfc({
    # Hindi
    "चावल": "rice", "भात": "rice", "बिरयानी": "biryani", "बिरियानी": "biryani",
    "पुलाव": "pulao", "पुलाओ": "pulao", "खिचड़ी": "khichdi", "इडली": "idli", "डोसा": "dosa",
    "पोहा": "poha", "उपमा": "upma", "नूडल": "noodles", "थाली": "thali", "दाल": "dal",
    "सांभर": "sambar", "सांबर": "sambar", "साम्भर": "sambar", "रसम": "rasam", "करी": "curry",
    "कढ़ी": "kadhi", "पनीर": "paneer", "दही": "dahi", "रायता": "raita", "खीर": "kheer",
    "दूध": "milk", "चटनी": "chutney", "रोट": "roti", "चपात": "chapati", "पराठ": "paratha",
    "परांठ": "paratha", "पूड़ी": "puri", "ब्रेड": "bread", "सब्ज़ियाँ": "vegetables",
    "सब्ज़ियां": "vegetables", "सब्जियां": "vegetables", "सब्जियाँ": "vegetables",
    "टमाटर": "tomato", "प्याज": "onion", "प्याज़": "onion", "आलू": "potato", "केला": "banana",
    "केले": "banana", "सेब": "apple", "गाजर": "carrot", "पालक": "spinach", "फलो": "fruit",
    "छिलक": "peels", "कचर": "waste", "खराब": "spoiled", "जूठ": "scraps", "चिकन": "chicken",
    "मुर्ग": "chicken", "मटन": "mutton", "गोश्त": "gosht", "मांस": "meat", "मछल": "fish",
    "अंड": "egg", "अण्ड": "egg", "झींग": "prawn", "किलो": "kg", "केजी": "kg",
    "प्लेट": "plates", "लोग": "people", "आदमी": "people", "सर्विंग": "servings",
    "शाकाहारी": "veg", "वेज": "veg", "नॉनवेज": "non veg", "नॉन": "non", "फ्रिज": "fridge",
    "फ़्रिज": "fridge", "बजे": "o'clock", "सुबह": "morning", "दोपहर": "afternoon",
    "शाम": "evening", "घंट": "hours", "पहले": "ago", "முன்": "ago",
    # Tamil
    "சாத": "rice", "சோற": "rice", "பிரியாண": "biryani", "புலாவ": "pulao", "இட்லி": "idli",
    "தோச": "dosa", "பொங்கல": "pongal", "உப்புமா": "upma", "நூடுல்ஸ": "noodles",
    "கிச்சடி": "khichdi", "சாம்பார": "sambar", "ரசம": "rasam", "குழம்ப": "curry",
    "பருப்ப": "dal", "பனீர": "paneer", "பன்னீர": "paneer", "தயிர": "curd",
    "பாயச": "payasam", "சட்னி": "chutney", "சப்பாத்": "chapati", "ரொட்டி": "roti",
    "பரோட்டா": "paratha", "புரோட்டா": "paratha", "பூரி": "puri", "பிரெட": "bread",
    "ப்ரெட": "bread", "காய்கறி": "vegetables", "தக்காளி": "tomato", "வெங்காய": "onion",
    "உருளை": "potato", "வாழைப்பழ": "banana", "ஆப்பிள": "apple", "கேரட": "carrot",
    "பழங்க": "fruits", "பழம": "fruit", "வெட்டிய": "cut", "வெட்டின": "cut", "தோல": "peels",
    "கழிவ": "waste", "குப்பை": "waste", "கெட்ட": "spoiled", "கெட்டு": "spoiled",
    "முட்டைக்கோ": "cabbage", "முட்டைகோ": "cabbage", "முட்டை": "egg", "கோழி": "chicken",
    "சிக்கன": "chicken", "மீன": "fish", "மட்டன": "mutton", "ஆட்டுக்கறி": "mutton",
    "இறால": "prawn", "நண்ட": "crab", "கருவாட": "fish", "கிலோ": "kg", "கேஜி": "kg",
    "பிளேட": "plates", "ப்ளேட": "plates", "பேர்": "people", "பேரு": "people",
    "நபர": "people", "அசைவ": "non veg", "நான்வெஜ": "non veg", "சைவ": "veg", "வெஜ": "veg",
    "ஃபிரிட்ஜ": "fridge", "ஃப்ரிட்ஜ": "fridge", "பிரிட்ஜ": "fridge", "ப்ரிட்ஜ": "fridge",
    "குளிர்பதன": "fridge",
    # As the speech model writes everyday Tamil (the user's recordings, 2026-11-30).
    "விரியான": "biryani", "விரியாண": "biryani", "பிரியான": "biryani", "கொலம்ப": "curry",
    "கொழம்ப": "curry", "குலம்ப": "curry", "சாப்பாட": "rice", "லிட்டர": "litre",
    "लीटर": "litre", "लिटर": "litre",
    # Dish varieties, so each is filed under its common category.
    "राइस": "rice", "बिर्यानी": "biryani", "कर्ड": "curd", "ரைஸ": "rice",
    "ग्रेवी": "gravy", "कोरमा": "korma", "कुर्मा": "kurma", "राजमा": "rajma", "छोले": "chole",
    "शोरबा": "gravy", "वड़ा": "vada", "पकौड़": "pakora", "समोस": "samosa",
    "கிரேவி": "gravy", "குருமா": "kurma", "கூட்டு": "kootu", "சால்னா": "salna",
    "வடை": "vada", "பொரியல": "poriyal", "வறுவல": "fry", "பிரை": "fry",
    "மணி": "o'clock", "காலை": "morning", "மதிய": "afternoon",
    "மாலை": "evening", "இரவ": "night", "ராத்திரி": "night",
})
_LONGEST_FIRST = sorted(_STARTS, key=len, reverse=True)

# ---- numbers ----

_ENGLISH = {
    word: value
    for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen"
        " fifteen sixteen seventeen eighteen nineteen".split()
    )
} | {
    word: 10 * tens
    for tens, word in enumerate(
        "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2
    )
}
_HINDI_LIST = """शून्य एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह
अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस
तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस
छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ
साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर
चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी
छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे
अट्ठानवे निन्यानवे""".split()
_HINDI = _nfc({word: value for value, word in enumerate(_HINDI_LIST)} | {
    "पाँच": 5, "छः": 6, "छे": 6, "पन्द्रह": 15, "इकत्तीस": 31, "चौवालीस": 44,
    "डेढ़": 1.5, "ढाई": 2.5, "आधा": 0.5, "आधी": 0.5,
})
_HINDI_FRACTIONS = _nfc({"साढ़े": 0.5, "साढे": 0.5, "सवा": 0.25, "पौने": -0.25})

_TAMIL_ONES = {
    1: ("ஒன்று", "ஒரு", "ஒண்ணு"), 2: ("இரண்டு", "ரெண்டு"), 3: ("மூன்று", "மூணு"),
    4: ("நான்கு", "நாலு"), 5: ("ஐந்து", "அஞ்சு"), 6: ("ஆறு",), 7: ("ஏழு",), 8: ("எட்டு",),
    9: ("ஒன்பது", "ஒம்பது"),
}
_TAMIL_TEENS = {
    10: ("பத்து",), 11: ("பதினொன்று", "பதினொரு", "பதினொண்ணு"),
    12: ("பன்னிரண்டு", "பன்னெண்டு", "பனிரெண்டு"), 13: ("பதின்மூன்று", "பதிமூணு", "பதிமூன்று"),
    14: ("பதினான்கு", "பதினாலு"), 15: ("பதினைந்து", "பதினஞ்சு"), 16: ("பதினாறு",),
    17: ("பதினேழு",), 18: ("பதினெட்டு",), 19: ("பத்தொன்பது", "பத்தொம்பது"),
}
_TAMIL_TENS = {
    20: ("இருபது", "இருவது"), 30: ("முப்பது",), 40: ("நாற்பது", "நாப்பது"),
    50: ("ஐம்பது", "அம்பது"), 60: ("அறுபது",), 70: ("எழுபது",), 80: ("எண்பது",),
    90: ("தொண்ணூறு",),
}
# How a ten starts when a unit follows: இருபத்தைந்து, முப்பத்தி இரண்டு.
_TAMIL_TEN_STEMS = {
    20: "இருபத்", 30: "முப்பத்", 40: "நாற்பத்", 50: "ஐம்பத்", 60: "அறுபத்", 70: "எழுபத்",
    80: "எண்பத்", 90: "தொண்ணூற்ற",
}
# A unit joined to its ten: the vowel it starts with becomes a sign on "த".
_TAMIL_JOINS = {"ஒ": "ொ", "இ": "ி", "ஐ": "ை", "ஆ": "ா", "ஏ": "ே", "எ": "ெ", "அ": ""}
_TAMIL_HUNDREDS = {
    100: "நூறு", 200: "இருநூறு", 300: "முந்நூறு", 400: "நானூறு", 500: "ஐநூறு",
    600: "அறுநூறு", 700: "எழுநூறு", 800: "எண்ணூறு", 900: "தொள்ளாயிரம்", 1000: "ஆயிரம்",
}


def _tamil_numbers():
    numbers = {}
    for table in (_TAMIL_ONES, _TAMIL_TEENS, _TAMIL_TENS):
        numbers.update({word: value for value, words in table.items() for word in words})
    for ten, stem in _TAMIL_TEN_STEMS.items():
        for one, words in _TAMIL_ONES.items():
            for word in words:
                for join in ("ி", "ு"):  # இருபத்தி நாலு written as one word
                    numbers[f"{stem}த{join}{word}"] = ten + one
                if word[0] in _TAMIL_JOINS:
                    numbers[f"{stem}த{_TAMIL_JOINS[word[0]]}{word[1:]}"] = ten + one
    numbers.update({word: value for value, word in _TAMIL_HUNDREDS.items() if value != 1000})
    halves = {"ஒன்றரை": 1.5, "ஒன்னரை": 1.5, "இரண்டரை": 2.5, "ரெண்டரை": 2.5, "மூன்றரை": 3.5,
              "மூணரை": 3.5, "நான்கரை": 4.5, "நாலரை": 4.5, "ஐந்தரை": 5.5, "அஞ்சரை": 5.5,
              "பத்தரை": 10.5, "பன்னிரண்டரை": 12.5, "அரை": 0.5}
    return _nfc(numbers | halves)


_TAMIL = _tamil_numbers()
# "இருபத்தி" or "நூற்றி" followed by another word: 20 + that, 100 + that.
_TAMIL_PREFIXES = _nfc(
    {f"{stem}த{join}": ten for ten, stem in _TAMIL_TEN_STEMS.items() for join in ("ி", "ு")}
    | {"நூற்றி": 100, "நூத்தி": 100}
)
_HUNDRED = _nfc({"hundred": 100, "सौ": 100})
_THOUSAND = _nfc({"thousand": 1000, "हज़ार": 1000, "हजार": 1000, "ஆயிரம்": 1000})
_NUMBERS = _ENGLISH | _HINDI | _TAMIL
_KILO = unicodedata.normalize("NFC", "கிலோ")
_UNITS_AFTER = tuple(unicodedata.normalize("NFC", unit) for unit in ("கிலோ", "லிட்டர"))
_DISH_ENDINGS = tuple(
    unicodedata.normalize("NFC", dish)
    for dish in ("குழம்ப", "கொழம்ப", "கொலம்ப", "குருமா", "பிரியாண", "விரியான", "சாதம")
)
_SANDHI = tuple(unicodedata.normalize("NFC", end) for end in ("க்", "ச்", "த்", "ப்"))
# Punctuation before a word, the word, punctuation after it.
_EDGES = re.compile(r"^([('\"\[]*)(.*?)([.,!?;:।'\")\]]*)$", re.DOTALL)


def _number_of(word):
    """The value of one number word, ignoring the doubled consonant Tamil adds before a word."""
    if word in _NUMBERS:
        return _NUMBERS[word]
    if word.endswith(_SANDHI) and word[:-2] in _NUMBERS:
        return _NUMBERS[word[:-2]]
    return None


def _word(core):
    """The rules' word for a Hindi or Tamil word, or the word itself."""
    if core in _WORDS:
        return _WORDS[core] or core
    for start in _LONGEST_FIRST:
        if core.startswith(start):
            return _STARTS[start]
    return core


def _show(number):
    return str(int(number)) if number == int(number) else f"{number:g}"


def _unfused(core):
    """Words the model or the speaker joined: "பத்திகிலோ" is a number and its unit,
    "புளிக்குழம்பு" is a kind of குழம்பு."""
    start = core.find(_KILO)
    if start > 0:
        head, unit = core[:start], core[start:]
        for number in (head, head[:-1] + "\u0bc1"):  # the number may end in another vowel
            if _number_of(number) is not None:
                return [number, unit]
    for dish in _DISH_ENDINGS:
        start = core.find(dish)
        if start > 0:
            return [core[:start], core[start:]]
    return [core]


def _pieces(text):
    """(lead, word, tail) for every space-separated piece, joined and hyphenated number words
    split."""
    for piece in unicodedata.normalize("NFC", text).split():
        lead, core, tail = _EDGES.match(piece).groups()
        *before, core = _unfused(core)
        for part in before:
            yield lead, part, ""
            lead = ""
        parts = core.split("-")
        if len(parts) > 1 and all(part.lower() in _ENGLISH for part in parts):
            for part in parts[:-1]:
                yield lead, part, ""
                lead = ""
            core = parts[-1]
        yield lead, core, tail


_MISHEARD_LITRES = re.compile(r"(\d)\s*letters?\b", re.IGNORECASE)


def plain(text: str) -> str:
    """The text with Hindi and Tamil food, unit and time words, and number words, swapped."""
    out = []
    total = current = None  # the number being put together
    fraction = 0.0
    lead, tail = "", ""

    def flush():
        nonlocal total, current, fraction, lead, tail
        if total is not None or current is not None:
            out.append(f"{lead}{_show((total or 0) + (current or 0))}{tail}")
        total = current = None
        fraction, lead, tail = 0.0, "", ""

    pieces = list(_pieces(text))
    for index, (before, core, after) in enumerate(pieces):
        low = core.lower()
        following = pieces[index + 1][1].lower() if index + 1 < len(pieces) else ""
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", core):
            core = low = core.replace(",", "")
        value = _number_of(low)
        if value is None and low.endswith("\u0bbf") and following.startswith(_UNITS_AFTER):
            value = _number_of(low[:-1] + "\u0bc1")  # "பத்தி கிலோ": பத்து, ten
        if low in _HINDI_FRACTIONS and _number_of(following) is not None:
            flush()
            fraction, lead = _HINDI_FRACTIONS[low], before
            continue
        if low in _TAMIL_PREFIXES and _number_of(following) is not None:
            if current is not None and current % 1000:
                flush()
            current, lead = (current or 0) + _TAMIL_PREFIXES[low], lead or before
            continue
        if low == "a" and following in ("hundred", "thousand"):
            continue
        if low == "and" and current is not None and current % 100 == 0:
            if _number_of(following) is not None:
                continue
        if low in _HUNDRED and (current is None or current < 100):
            current, lead, tail = (current or 1) * 100, lead or before, after
        elif low in _THOUSAND and (current is None or current < 1000):
            total, current = (total or 0) + (current or 1) * 1000, None
            lead, tail = lead or before, after
        elif value is not None:
            value += fraction
            fraction = 0.0
            fits = current is None or (
                (current % 100 == 0 and value < 100)
                or (current < 100 and current % 10 == 0 and current >= 20 and value < 10)
            )
            if not fits:
                flush()
            current = (current or 0) + value
            lead, tail = lead or before, after
        else:
            flush()
            if low == "நான்" and following.startswith("வெஜ"):
                core = "non"
            if low.startswith("மணி") and following.startswith("நேர"):
                core = "hours"  # "ரெண்டு மணி நேரம் முன்": two hours ago
            out.append(f"{before}{_word(core)}{after}")
            continue
        if after:  # a comma or full stop ends the number
            flush()
    flush()
    # The speech model often writes "litres" as "letters": after a number it means litres.
    return _MISHEARD_LITRES.sub(r"\1 litres", " ".join(word for word in out if word))


# ---- the time something was cooked ----

_AGO = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*(?:hours?|hrs?)\b(?:\s+\S+)?\s+(?:ago|back)")
_TIME = re.compile(
    r"(?P<half>half\s+past\s+|quarter\s+past\s+)?"
    r"(?<![\d.:])(?P<hour>\d{1,2})(?:[:.](?P<minutes>\d{1,2}))?"
    r"\s*(?P<oclock>o\s*['’]?\s*clock)?\s*(?P<half_of_day>[ap]\.?m\.?(?![a-z]))?",
    re.IGNORECASE,
)
_NOT_AN_AMOUNT = r"(?![\d.:])(?!\s*(?:kg|kilos?|plates?|people|persons?|meals?|servings?|litres?|liters?))"
_MADE_AT = r"(?:cooked|made|prepared)\s+(?:at|around)\s+"
# "morning 8", "8 in the morning", "made at 12": a time said without "o'clock".
_LOOSE = (
    re.compile(rf"(?:morning|afternoon|evening|night)\s+(\d{{1,2}}){_NOT_AN_AMOUNT}"),
    re.compile(r"(?<![\d.:])(\d{1,2})\s+in\s+the\s+(?:morning|afternoon|evening|night)"),
    re.compile(rf"{_MADE_AT}(\d{{1,2}}){_NOT_AN_AMOUNT}"),
)
# Whisper writes "twelve thirty" as "12.30". After "made at" that is a time, so it is read as
# "12:30"; anywhere else, or before an amount word, 12.30 could be an amount. A full stop after
# the minutes ends the sentence.
_DOTTED = re.compile(rf"({_MADE_AT}[1-9]\d?)\.(\d\d)(?=\.|{_NOT_AN_AMOUNT})")


def _minutes(text):
    """"30" after a colon is minutes; ".5" is a half hour."""
    if text is None:
        return 0
    if len(text) == 2:
        return int(text)
    return round(float(f"0.{text}") * 60)


def _of_day(hour, minute, half_of_day, said, now):
    """The 24-hour time. With neither morning nor evening said, the latest one passed."""
    if hour > 23 or minute > 59:
        return None
    if hour > 12:
        return time(hour, minute)
    if half_of_day == "am" or "morning" in said:
        return time(hour % 12, minute)
    if half_of_day == "pm" or re.search(r"afternoon|evening|noon", said):
        return time(hour % 12 + 12, minute)
    if "night" in said:
        return time(hour + 12 if 6 <= hour <= 11 else hour % 12, minute)
    so_far = now.hour * 60 + now.minute
    latest = min((hour % 12, hour % 12 + 12), key=lambda h: (so_far - (h * 60 + minute)) % 1440)
    return time(latest, minute)


def heard_time(text: str, now: datetime) -> time | None:
    """The first time food was cooked that is said, such as "1 o'clock", "8 in the morning",
    "13:30", "made at 12.30" or "two hours ago"; else None."""
    said = _DOTTED.sub(r"\1:\2", plain(text).lower())
    if ago := _AGO.search(said):
        then = now - timedelta(hours=float(ago[1]))
        return time(then.hour, then.minute)
    for found in _TIME.finditer(said):
        clock = found["oclock"] or found["half_of_day"] or found["half"]
        colon = found["minutes"] and ":" in found.group() and len(found["minutes"]) == 2
        if not (clock or colon):
            continue
        minute = _minutes(found["minutes"])
        if found["half"]:
            minute = 30 if "half" in found["half"] else 15
        half_of_day = (found["half_of_day"] or "").replace(".", "")
        moment = _of_day(int(found["hour"]), minute, half_of_day, said, now)
        if moment is not None:
            return moment
    for pattern in _LOOSE:
        if found := pattern.search(said):
            moment = _of_day(int(found[1]), 0, "", said, now)
            if moment is not None:
                return moment
    return None
