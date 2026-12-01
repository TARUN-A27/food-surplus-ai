"""Hearing a recording. The speech model is a stand-in; sound is made up in the test."""

import io
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from intake import speech
from intake.speech import transcribe


def recording(seconds=2.0, loud=0.2, rate=16000, channels=1):
    times = np.arange(int(seconds * rate)) / rate
    sound = (loud * np.sin(2 * np.pi * 220 * times) * 32767).astype("<i2")
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(np.repeat(sound, channels).tobytes())
    return out.getvalue()


def hears(text="thirty plates of rice"):
    """A stand-in model: it writes `text` and keeps what it was given."""
    seen = []

    def recognise(audio, language):
        seen.append((audio, language))
        return text

    return recognise, seen


def test_the_words_come_back_in_the_chosen_language_with_how_loud_it_was():
    recognise, seen = hears("முப்பது பிளேட் சாதம்")

    heard = transcribe(recording(), "ta", recognise)

    assert (heard.text, heard.language) == ("முப்பது பிளேட் சாதம்", "ta")
    assert 0.1 < heard.loudness < 0.2
    assert [(len(audio), language) for audio, language in seen] == [(32000, "ta")]


def test_a_language_the_app_does_not_offer_is_refused():
    with pytest.raises(ValueError, match="choose English, Tamil or Hindi"):
        transcribe(recording(), "fr", hears()[0])


@pytest.mark.parametrize("quiet", [recording(loud=0.0), recording(loud=0.001), recording(0.5)])
def test_silence_or_a_very_short_recording_is_never_sent_to_the_model(quiet):
    recognise, seen = hears()

    with pytest.raises(ValueError, match="didn't hear anything"):
        transcribe(quiet, "en", recognise)
    assert seen == []


def test_a_model_that_hears_no_words_says_so():
    recognise, _ = hears(text="")

    with pytest.raises(ValueError, match="didn't hear anything"):
        transcribe(recording(), "en", recognise)


@pytest.mark.parametrize("broken", [b"not a sound", recording(rate=44100), b""])
def test_a_recording_that_cannot_be_read_is_refused(broken):
    with pytest.raises(ValueError, match="could not be read"):
        transcribe(broken, "en", hears()[0])


def test_two_channels_are_mixed_and_a_long_recording_is_cut_at_thirty_seconds():
    recognise, seen = hears()

    transcribe(recording(seconds=40, channels=2), "en", recognise)

    assert len(seen[0][0]) == 16000 * 30


def test_the_model_weighs_several_ways_of_hearing_each_sentence(monkeypatch):
    pytest.importorskip("torch")
    asked = {}

    class Processor:
        def __call__(self, audio, **options):
            return SimpleNamespace(input_features="features", attention_mask="mask")

        def batch_decode(self, words, **options):
            return [" 6 litres of curd "]

    class Model:
        def generate(self, features, **options):
            asked.update(options)
            return "words"

    monkeypatch.setattr(speech, "_load", lambda: (Processor(), Model()))

    assert speech.recognise_here(np.zeros(16000, dtype=np.float32), "en") == "6 litres of curd"
    assert (asked["num_beams"], asked["language"], asked["task"]) == (5, "en", "transcribe")
