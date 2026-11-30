import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from intake import score_messages, text_parser
from intake.shelf_life import CATEGORIES
from intake.text_parser import (
    DIETS,
    MAX_CHARS,
    MODEL,
    UNITS,
    Detail,
    Reading,
    ask_model,
    read_message,
)


def model(category=None, diet=None, quantity=None, unit=None):
    """A stand-in for the model: it always gives this answer."""
    answer = {"category": category, "diet": diet, "quantity": quantity, "unit": unit}
    return lambda text: answer


def no_model(text):
    return None


@pytest.mark.parametrize(
    "text, said, expected",
    [
        ("chicken biryani", "veg", Detail("non_veg")),  # the word always wins
        ("anda curry for the shelter", "veg", Detail("non_veg")),
        ("2 plates of fish fry", None, Detail("non_veg")),
        # Veg is never filled: a word for fish or meat that is not listed could sit beside it.
        ("veg pulao", "veg", Detail(None, "veg")),
        ("pure veg thali", None, Detail(None, "veg")),
        ("veg pulao", "non_veg", Detail(None, "non_veg")),
        ("paneer curry", "veg", Detail(None, "veg")),  # the model alone is only a guess
        ("paneer curry", None, Detail(None)),
        ("non veg curry", "veg", Detail("non_veg")),
        ("Non-Veg biryani", "veg", Detail("non_veg")),
        ("nonveg snacks", "veg", Detail("non_veg")),
        ("eggplant sabzi", None, Detail(None)),
        ("eggless cake", None, Detail(None)),
        ("murgi curry", "veg", Detail("non_veg")),
        ("ham sab ke liye khana", None, Detail(None)),  # "ham" is Hinglish for "we"
        # Regional words for fish, meat and egg: found filled as veg in a trial.
        ("meen curry and veg thoran", "veg", Detail("non_veg")),
        ("veg meals and erachi fry", "veg", Detail("non_veg")),
        ("kozhi curry", "veg", Detail("non_veg")),
        ("kodi kura, veg rice also", "veg", Detail("non_veg")),
        ("maach bhaat", "veg", Detail("non_veg")),
        ("chemmeen roast and veg avial", "veg", Detail("non_veg")),
        ("muttai curry, veg poriyal", "veg", Detail("non_veg")),
        ("veg thali and mangsho", "veg", Detail("non_veg")),
        ("veg payasam", "veg", Detail(None, "veg")),  # not "paya", the meat dish
    ],
)
def test_veg_or_non_veg(text, said, expected):
    assert read_message(text, model(diet=said)).diet == expected


@pytest.mark.parametrize(
    "text, said, expected",
    [
        ("paneer curry", "gravy_dairy", Detail("gravy_dairy")),
        ("veg rice and dal", "cooked_meal", Detail("cooked_meal")),
        ("40 rotis", None, Detail("bread")),
        ("40 rotis", "cooked_meal", Detail(None, "cooked_meal")),
        ("rice and dal", None, Detail(None)),
        ("food from the function", "cooked_meal", Detail(None, "cooked_meal")),
        ("cut fruit after the wedding", None, Detail("cut_fruit")),
        ("vegetable peels", None, Detail("scraps")),
    ],
)
def test_category(text, said, expected):
    assert read_message(text, model(category=said)).category == expected


@pytest.mark.parametrize(
    "text, amount",
    [
        ("20 meals of rice", (20, "meals")),
        ("About 15 kg biryani", (15, "kg")),
        ("5.5 kilos of dal", (5.5, "kg")),
        ("food for 25 people", (25, "meals")),
        ("khana for 25 logon ka", (25, "meals")),
        ("30 veg plates", (30, "meals")),
        ("20 meals, that is 20 plates", (20, "meals")),
        ("rice cooked at 1:30 pm, 5 plates", (5, "meals")),
        ("20-25 plates", None),
        ("20 to 25 plates", None),
        ("2 kg rice for 20 people", None),
        ("40 rotis", None),
        ("lunch cooked at 1:30", None),
        ("some rice", None),
    ],
)
def test_only_one_plain_amount_is_filled(text, amount):
    assert read_message(text, no_model).quantity == Detail(amount)


def test_the_models_number_is_only_a_guess_and_must_be_in_the_message():
    said = model(quantity=40, unit="meals")
    assert read_message("40 rotis", said).quantity == Detail(None, (40, "meals"))
    assert read_message("some rice", said).quantity == Detail(None)


def test_the_rules_alone_still_fill_what_they_can():
    reading = read_message("30 veg rotis", no_model)
    assert (reading.category, reading.diet) == (Detail("bread"), Detail(None, "veg"))
    assert reading.quantity == Detail(None)  # rotis are not meals or kg
    assert reading.by_model is False
    assert read_message("30 plates", model()).by_model is True


def test_a_long_message_is_cut():
    seen = []
    read_message("a" * (MAX_CHARS + 100), lambda text: seen.append(text))
    assert len(seen[0]) == MAX_CHARS


@pytest.fixture
def stand_in(monkeypatch):
    """A local server that answers like Ollama, so no real model is called."""
    reply = {"status": 200, "content": "{}"}
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(reply["status"])
            self.end_headers()
            self.wfile.write(json.dumps({"message": {"content": reply["content"]}}).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setattr(text_parser, "URL", f"http://127.0.0.1:{server.server_port}/api/chat")
    monkeypatch.delenv("FOOD_TEXT_MODEL", raising=False)
    yield reply, seen
    server.shutdown()
    server.server_close()


def test_the_model_on_this_computer_is_asked(stand_in, monkeypatch):
    reply, seen = stand_in
    answer = {"category": "gravy_dairy", "diet": "veg", "quantity": 30, "unit": "meals"}
    reply["content"] = json.dumps(answer)
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")  # the message must not use a proxy

    assert ask_model("paneer curry, 30 plates") == answer
    assert seen[0]["model"] == MODEL
    assert seen[0]["messages"][-1] == {"role": "user", "content": "paneer curry, 30 plates"}


def test_another_model_can_be_named(stand_in, monkeypatch):
    monkeypatch.setenv("FOOD_TEXT_MODEL", "another:3b")
    ask_model("rice")
    assert stand_in[1][0]["model"] == "another:3b"


def test_only_listed_answers_are_kept(stand_in):
    stand_in[0]["content"] = json.dumps(
        {"category": "soup", "diet": "maybe", "quantity": -3, "unit": "none"}
    )
    assert ask_model("rice") == {
        "category": None, "diet": None, "quantity": None, "unit": None
    }


@pytest.mark.parametrize("status, content", [(500, "{}"), (200, "not json"), (200, "[1]")])
def test_a_bad_reply_counts_as_no_answer(stand_in, status, content):
    stand_in[0].update(status=status, content=content)
    assert ask_model("rice") is None


def test_no_server_counts_as_no_answer(monkeypatch):
    monkeypatch.delenv("FOOD_TEXT_MODEL", raising=False)
    monkeypatch.setattr(text_parser, "URL", "http://127.0.0.1:9/api/chat")
    assert ask_model("rice") is None


@pytest.mark.parametrize("name", ["off", ""])
def test_the_model_can_be_turned_off(stand_in, monkeypatch, name):
    monkeypatch.setenv("FOOD_TEXT_MODEL", name)
    assert ask_model("rice") is None
    assert stand_in[1] == []


def test_the_sample_messages_are_labelled_synthetic():
    rows = score_messages.rows()
    assert len(rows) == 10
    for row in rows:
        assert row["source"] == "synthetic"
        assert row["category"] in ("", *CATEGORIES)
        assert row["diet"] in ("", *DIETS)
        assert row["unit"] in ("", *UNITS)
        assert bool(row["quantity"]) == bool(row["unit"])


def test_the_score_counts_right_empty_and_wrong():
    row = {"message": "m", "category": "bread", "diet": "veg", "quantity": "20", "unit": "meals"}
    unstated = {"message": "n", "category": "", "diet": "", "quantity": "", "unit": ""}

    def read(message):
        return Reading(Detail("scraps"), Detail(guess="veg"), Detail((20, "meals")), True) \
            if message == "m" else Reading(Detail(), Detail(), Detail(), True)

    lines = []
    assert score_messages.score([row, unstated], read, lines.append) == (4, 1, 1)
    assert any("guess veg" in line for line in lines)  # shown for scoring by hand
