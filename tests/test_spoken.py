from datetime import datetime, time

import pytest

from intake.spoken import heard_time, plain
from intake.units import IST


@pytest.mark.parametrize(
    "said, words",
    [
        # Hindi: number words, units, foods, fridge.
        ("तीस प्लेट वेज पुलाव है", "30 plates veg pulao"),
        ("पंद्रह किलो चिकन बिरयानी फ्रिज में", "15 kg chicken biryani fridge"),
        ("पच्चीस लोगों के लिए दाल", "25 people"),
        ("दाल चावल", "dal rice"),
        ("साढ़े तीन किलो सांभर", "3.5 kg sambar"),
        ("डेढ़ सौ प्लेट चावल", "150 plates rice"),
        ("दो सौ पचास लोग", "250 people"),
        ("सब्ज़ी के छिलके", "peels"),
        ("अंडा करी", "egg curry"),
        ("मछली और मटन", "fish"),
        ("नॉन वेज", "non veg"),
        # Tamil: number words with their spoken and joined forms.
        ("முப்பது பிளேட் வெஜ் புலாவ்", "30 plates veg pulao"),
        ("பதினைந்து கிலோ சிக்கன் பிரியாணி", "15 kg chicken biryani"),
        ("இருபத்தைந்து பேருக்கு", "25 people"),
        ("இருபத்தி ஐந்து பேர்", "25 people"),
        ("முப்பத்திரெண்டு பேர்", "32 people"),
        ("ஒரு பத்துப் பேர் சாப்பிடலாம்", "10 people"),
        ("நூற்றி ஐம்பது பிளேட்", "150 plates"),
        ("ஒன்றரை கிலோ தயிர்", "1.5 kg curd"),
        ("காய்கறி தோல் கழிவு", "vegetables peels waste"),
        ("கோழி குழம்பு", "chicken curry"),
        ("மீன் வறுவல்", "fish"),
        ("அசைவம்", "non veg"),
        ("சைவம் சாதம்", "veg rice"),
        ("நான் வெஜ்", "non veg"),
        ("ஃபிரிட்ஜ்ல இருக்கு", "fridge"),
        # English number words.
        ("forty chapatis for twenty-five people", "40 chapatis for 25 people"),
        ("a hundred and fifty plates", "150 plates"),
        ("two thousand meals", "2000 meals"),
        ("1,000 plates", "1000 plates"),
        # As Whisper wrote the user's own Tamil (2026-11-30).
        ("நான் ஓரு பத்திகிலோ சிக்கன் விரியானி", "10 kg chicken biryani"),
        ("ஏன் லிட்டரு மட்டன் கொலம்பே", "litre mutton curry"),
        ("அஞ்சு லிட்டர் சாம்பார்", "5 litre sambar"),
        ("पांच लीटर दाल", "5 litre dal"),
        ("சாப்பாடு", "rice"),
        # English words as the model writes them in Hindi and Tamil script (2026-11-30).
        ("10 kg वाइट राइस", "10 kg वाइट rice"),
        ("7 kg बिर्यानी", "7 kg biryani"),
        ("कर्ड", "curd"),
        ("ரைஸ்", "rice"),
        ("பத்தி கிலோ வெல்ல சாதம்", "10 kg"),
        # Dish varieties, also joined to the word before.
        ("புளிக்குழம்பு", "curry"),
        ("சிக்கன்பிரியாணி", "chicken biryani"),
        ("காய்கறி குருமா", "kurma"),
        ("காய்கறி கூட்டு", "kootu"),
        ("मसालेदार छोले", "chole"),
        ("राजमा", "rajma"),
        ("மசால் வடை", "vada"),
        ("(thirty plates) 'twenty kilos'", "(30 plates) '20 kilos"),
    ],
)
def test_spoken_words_become_the_rules_words(said, words):
    assert words in plain(said)


@pytest.mark.parametrize(
    "said, never",
    [
        ("முட்டைக்கோஸ் பொரியல்", "egg"),  # cabbage
        ("மீதம் இருக்கு", "fish"),  # left over
        ("बारह किलो कीमत", "keema"),  # price
        ("खाद्य पदार्थ", "compost"),  # foodstuff
        ("சைவம்", "non veg"),
    ],
)
def test_look_alike_words_are_left_alone(said, never):
    assert never not in plain(said)


def test_typed_english_and_hinglish_stay_as_they_were():
    said = "paneer curry bacha hai, 30 plates, 20-25 log"

    assert plain(said) == said


NIGHT = datetime(2026, 11, 30, 22, 0, tzinfo=IST)


@pytest.mark.parametrize(
    "said, now, expected",
    [
        ("veg pulao cooked at 1 o clock", NIGHT, time(13, 0)),
        ("cooked at one o'clock in the morning", NIGHT, time(1, 0)),
        ("made around half past one", NIGHT, time(13, 30)),
        ("cooked at half past one o'clock", NIGHT, time(13, 30)),
        ("made at 13:30", NIGHT, time(13, 30)),
        ("at 8 am", NIGHT, time(8, 0)),
        ("I am sending food cooked at 1 o'clock", NIGHT, time(13, 0)),
        ("एक बजे बनाई थी", NIGHT, time(13, 0)),
        ("सुबह आठ बजे", NIGHT, time(8, 0)),
        ("दोपहर साढ़े बारह बजे", NIGHT, time(12, 30)),
        ("காலை எட்டு மணிக்கு", NIGHT, time(8, 0)),
        ("மதியம் ஒரு மணிக்கு செஞ்சது", NIGHT, time(13, 0)),
        # Not said morning or night: the latest such time that has already passed.
        ("at 10 o'clock", datetime(2026, 11, 30, 9, 0, tzinfo=IST), time(22, 0)),
        ("30 plates of rice", NIGHT, None),
        ("cooked 2 hours ago", NIGHT, time(20, 0)),
        ("दो घंटे पहले बनाया", NIGHT, time(20, 0)),
        ("ரெண்டு மணி நேரம் முன்னாடி செஞ்சது", NIGHT, time(20, 0)),
        ("made at 12", NIGHT, time(12, 0)),
        ("cooked around 8", NIGHT, time(20, 0)),
        ("8 in the morning", NIGHT, time(8, 0)),
        ("सुबह आठ बनाया", NIGHT, time(8, 0)),
        ("காலை எட்டு செஞ்சது", NIGHT, time(8, 0)),
        ("this morning 5 kg of rice", NIGHT, None),
        ("made 20 plates", NIGHT, None),
        # Whisper writes "twelve thirty" as 12.30: a time after "cooked at", an amount elsewhere.
        ("cooked at 12.30", NIGHT, time(12, 30)),
        ("made around 5.45", NIGHT, time(17, 45)),
        ("prepared at 1.05", NIGHT, time(13, 5)),
        ("cooked at 8.30 in the morning", NIGHT, time(8, 30)),
        ("cooked at 12.30", datetime(2026, 11, 30, 9, 0, tzinfo=IST), time(0, 30)),
        ("cooked at 12.30. Curry cooked at 1 o'clock", NIGHT, time(12, 30)),
        ("cooked at 12.30. People can collect after 2", NIGHT, time(12, 30)),
        ("made at 12.5 kg", NIGHT, None),
        ("5.30 kg of rice", NIGHT, None),
        ("biryani at 12.30", NIGHT, None),  # no "cooked", "made" or "prepared": left to the supplier
        ("cooked at 12.50 litres of curry", NIGHT, None),
        ("made at 12.60", NIGHT, None),
        ("made at 12.305", NIGHT, None),
        ("made at 0.30", NIGHT, None),
        ("made at 24.30", NIGHT, None),
    ],
)
def test_a_cooked_time_that_was_said(said, now, expected):
    assert heard_time(said, now) == expected


@pytest.mark.parametrize(
    "heard, read",
    [
        ("6 letters of chicken gravy", "6 litres of chicken gravy"),
        ("ten letter of curd", "10 litres of curd"),
        ("2.5 letters of milk", "2.5 litres of milk"),
        ("I sent letters to 6 homes", "I sent letters to 6 homes"),
    ],
)
def test_litres_heard_as_letters_after_a_number_are_litres(heard, read):
    assert plain(heard) == read
