"""The model server (modelserver/server.py) and the client the app reaches it with.

The real server runs in a thread with fake models, and the real client talks to it, so the two
sides are proven to agree on the wire. No PyTorch is needed.
"""

import base64
import http.server
import io
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from intake import model_client, speech
from intake.photo_head import photo_scorer

TOKEN = "a-test-token"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def fake_score(image, phrases):
    return [float(len(image) + number) for number, _ in enumerate(phrases)]


def fake_recognise(audio, language):
    return f"{language} {len(audio)} {float(audio.sum()):.4f}"


@pytest.fixture
def server(monkeypatch):
    import uvicorn

    from modelserver import server as models

    monkeypatch.setattr(models, "score", fake_score)
    monkeypatch.setattr(models, "recognise", fake_recognise)
    monkeypatch.setenv("MODEL_SERVER_TOKEN", TOKEN)
    port = free_port()
    runner = uvicorn.Server(
        uvicorn.Config(models.app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    )
    thread = threading.Thread(target=runner.run, daemon=True)
    thread.start()
    deadline = time.time() + 20
    while not runner.started:
        assert time.time() < deadline, "the model server did not start"
        time.sleep(0.05)
    monkeypatch.setenv("FOOD_MODEL_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setenv("FOOD_MODEL_TOKEN", TOKEN)
    yield models
    runner.should_exit = True
    thread.join(10)


def raw(path, body=None, token=TOKEN, headers=None):
    """One request straight to the server: (status, JSON answer)."""
    send = {"Content-Type": "application/json", **(headers or {})}
    if token is not None:
        send["Authorization"] = f"Bearer {token}"
    data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        os.environ["FOOD_MODEL_URL"] + path, data=data, headers=send,
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def b64(raw_bytes):
    return base64.b64encode(raw_bytes).decode()


# --- the client and server agree ---


def test_a_photo_is_scored_on_the_server_and_the_scores_come_back(server):
    assert model_client.photo_scores(b"abcd", ["one", "two", "three"]) == [4.0, 5.0, 6.0]


def test_a_recording_arrives_on_the_server_sample_for_sample(server):
    samples = np.array([0, 16384, -16384, 32767, -32768], dtype=np.int16)
    audio = (samples / 32768).astype(np.float32)
    heard = model_client.recognise(audio, "ta")
    assert heard == f"ta 5 {float((samples / 32768).astype(np.float32).sum()):.4f}"


def test_the_apps_own_listening_reaches_the_server(server):
    sound = io.BytesIO()
    with wave.open(sound, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(speech.SAMPLE_RATE)
        out.writeframes((np.random.default_rng(1).normal(0, 4000, 32000)).astype("<i2").tobytes())
    heard = speech.transcribe(sound.getvalue(), "hi")  # no recogniser given: it asks the server
    assert heard.text.startswith("hi 32000 ") and heard.language == "hi"


def test_silence_never_leaves_the_computer(server, monkeypatch):
    monkeypatch.setattr(model_client, "recognise", lambda *a: pytest.fail("sent to the server"))
    quiet = io.BytesIO()
    with wave.open(quiet, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(speech.SAMPLE_RATE)
        out.writeframes(bytes(64000))
    with pytest.raises(ValueError, match="didn't hear anything"):
        speech.transcribe(quiet.getvalue(), "en")


def test_the_server_says_what_is_wrong_with_a_file_in_words_for_the_person(server, monkeypatch):
    def refuse(image, phrases):
        raise ValueError("that file is not a readable photo")

    monkeypatch.setattr(server, "score", refuse)
    with pytest.raises(ValueError, match="not a readable photo"):
        model_client.photo_scores(b"x", ["a"])


# --- who may ask ---


def test_a_wrong_or_missing_secret_is_refused_and_a_server_with_none_fails_closed(server, monkeypatch):
    body = {"image": b64(b"abc"), "phrases": ["a"]}
    assert raw("/photo", body, token="not-the-token")[0] == 401
    assert raw("/photo", body, token=None)[0] == 401
    assert raw("/voice", {"audio": b64(bytes(4)), "language": "en"}, token="")[0] == 401
    monkeypatch.setenv("FOOD_MODEL_TOKEN", "not-the-token")
    with pytest.raises(OSError, match="401"):
        model_client.photo_scores(b"abc", ["a"])
    monkeypatch.delenv("MODEL_SERVER_TOKEN")
    assert raw("/photo", body)[0] == 503
    assert raw("/photo", body, token=None)[0] == 503


def test_an_error_never_repeats_the_secret_or_the_address(server, monkeypatch):
    monkeypatch.setenv("FOOD_MODEL_TOKEN", "a-secret-that-is-wrong")
    with pytest.raises(OSError) as refused:
        model_client.photo_scores(b"abc", ["a"])
    assert "a-secret-that-is-wrong" not in str(refused.value)
    assert "127.0.0.1" not in str(refused.value)


def test_health_is_open_and_holds_only_words(server):
    status, answer = raw("/health", token=None)
    assert status == 200 and set(answer) == {"photo", "voice"}
    assert set(answer.values()) <= {"loading", "ready", "error"}


# --- what the server refuses to read ---


@pytest.mark.parametrize(
    "body",
    [
        b"not json", b"[1, 2]", {}, {"image": "!!!", "phrases": ["a"]},
        {"image": b64(b"x"), "phrases": []}, {"image": b64(b"x"), "phrases": "a"},
        {"image": b64(b"x"), "phrases": [1]}, {"image": b64(b"x"), "phrases": [""]},
        {"image": b64(b"x"), "phrases": ["a"] * 41}, {"image": b64(b"x"), "phrases": ["a" * 301]},
        {"image": "", "phrases": ["a"]}, {"image": 5, "phrases": ["a"]},
    ],
)
def test_a_photo_request_that_is_not_what_was_agreed_is_refused(server, body):
    assert raw("/photo", body)[0] == 400


@pytest.mark.parametrize(
    "body, code",
    [
        ({"audio": b64(bytes(8)), "language": "fr"}, 422),
        ({"audio": b64(bytes(8)), "language": ["en"]}, 422),
        ({"audio": b64(bytes(8))}, 422),
        ({"audio": b64(bytes(7)), "language": "en"}, 400),  # not whole 16-bit samples
        ({"audio": b64(bytes(speech.SAMPLE_RATE * speech.MAX_SECONDS * 2 + 2)), "language": "en"}, 400),
        ({"audio": "", "language": "en"}, 400),
        ({"audio": "!!!", "language": "en"}, 400),
        (b"not json", 422),
    ],
)
def test_a_voice_request_that_is_not_what_was_agreed_is_refused(server, body, code):
    assert raw("/voice", body)[0] == code


def test_a_body_that_is_too_large_is_refused_before_it_is_read(server, monkeypatch):
    from modelserver import server as models

    monkeypatch.setattr(models, "MAX_BODY", 100)
    assert raw("/photo", {"image": b64(bytes(500)), "phrases": ["a"]})[0] == 413


def test_a_model_that_cannot_run_is_a_clean_503_not_a_crash(server, monkeypatch):
    def broken(image, phrases):
        raise OSError("disk gone")

    monkeypatch.setattr(server, "score", broken)
    status, answer = raw("/photo", {"image": b64(b"x"), "phrases": ["a"]})
    assert status == 503 and "disk gone" not in json.dumps(answer)
    with pytest.raises(OSError):
        model_client.photo_scores(b"x", ["a"])


def test_a_model_still_being_fetched_does_not_hold_up_the_other(server):
    # The voice model is 1.6 GB: while it downloads, a photo must still be answered.
    with server._loading["voice"]:
        assert model_client.photo_scores(b"abcd", ["a"]) == [4.0]


# --- the client when things go wrong ---


def test_a_photo_or_recording_is_never_sent_over_plain_http_to_another_computer(monkeypatch):
    monkeypatch.setenv("FOOD_MODEL_URL", "http://models.example.com")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("a request was made"))
    with pytest.raises(OSError, match="not https"):
        model_client.photo_scores(b"x", ["a"])
    with pytest.raises(OSError, match="not https"):
        model_client.recognise(np.zeros(10, dtype=np.float32), "en")


def test_a_server_that_cannot_be_reached_is_an_oserror(monkeypatch):
    monkeypatch.setenv("FOOD_MODEL_URL", f"http://127.0.0.1:{free_port()}")
    with pytest.raises(OSError):
        model_client.photo_scores(b"x", ["a"])


def test_a_host_that_answers_with_a_web_page_is_an_oserror(monkeypatch):
    class Page(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html>Your Space is starting...</html>")

        def log_message(self, *args):
            pass

    host = http.server.HTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=host.serve_forever, daemon=True).start()
    monkeypatch.setenv("FOOD_MODEL_URL", f"http://127.0.0.1:{host.server_port}")
    try:
        with pytest.raises(OSError, match="agreed way"):
            model_client.photo_scores(b"x", ["a"])
    finally:
        host.shutdown()


def test_scores_that_are_not_one_number_per_phrase_are_refused(server, monkeypatch):
    monkeypatch.setattr(server, "score", lambda image, phrases: [1.0])
    with pytest.raises(OSError, match="other than scores"):
        model_client.photo_scores(b"x", ["a", "b"])


# --- the app picks the server when there is one ---


NO_TORCH = SimpleNamespace(util=SimpleNamespace(find_spec=lambda name: None))


def test_with_a_server_configured_listening_and_scoring_go_to_it(server, monkeypatch):
    monkeypatch.setattr(speech, "importlib", NO_TORCH)  # no PyTorch on this host
    assert speech.installed()
    assert photo_scorer() is model_client.photo_scores


def test_without_one_the_apps_own_models_are_used(monkeypatch):
    monkeypatch.delenv("FOOD_MODEL_URL", raising=False)
    assert not model_client.configured()
    assert photo_scorer() is not model_client.photo_scores
    monkeypatch.setattr(speech, "importlib", NO_TORCH)
    assert not speech.installed()
