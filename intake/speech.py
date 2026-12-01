"""What a supplier says, turned into text on this computer (voice intake design).

Needs the `voice` extra (`uv sync --extra voice`). The first use downloads the model, about
1.6 GB, into the local Hugging Face cache; after that it loads from there without using the
network. The recording is read in memory, never saved and never sent anywhere. It runs on the
processor, so the graphics card stays free for the model that reads the text.
"""

import importlib.util
import io
import os
import wave
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from intake import model_client
from intake.once import once

MODEL = "openai/whisper-large-v3-turbo"
REVISION = "41f01f3fe87f28c78e2fbf8b568835947dd65ed9"
# The languages a supplier can choose, by their own names.
LANGUAGES = {"en": "English", "ta": "Tamil", "hi": "Hindi"}
OWN_NAMES = {"en": "English", "ta": "தமிழ்", "hi": "हिन्दी"}
SAMPLE_RATE = 16_000
MAX_SECONDS = 30  # one listening window of the model
SILENCE = 0.005  # loudness (root mean square, 1 is loudest) under which nothing was said
NOTHING = "I didn't hear anything. Record again, close to the microphone."


@dataclass(frozen=True)
class Heard:
    text: str
    language: str  # a key of LANGUAGES, as the supplier chose
    loudness: float = 0.0  # root mean square, 1 is loudest


def installed() -> bool:
    """Whether words can be recognised: here, or on the model server."""
    return model_client.configured() or all(
        importlib.util.find_spec(name) for name in ("torch", "transformers")
    )


def _samples(recording):
    """A browser recording (16-bit WAV at 16 kHz) as mono floats between -1 and 1."""
    try:
        with wave.open(io.BytesIO(recording)) as sound:
            if sound.getsampwidth() != 2 or sound.getframerate() != SAMPLE_RATE:
                raise ValueError("not the recorder's format")
            frames = np.frombuffer(sound.readframes(sound.getnframes()), dtype="<i2")
            mono = frames.reshape(-1, sound.getnchannels()).mean(axis=1)
    except (wave.Error, EOFError, ValueError):
        raise ValueError("that recording could not be read") from None
    return (mono / 32768).astype(np.float32)


def _load_from(**options):
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    processor = WhisperProcessor.from_pretrained(MODEL, revision=REVISION, **options)
    model = WhisperForConditionalGeneration.from_pretrained(MODEL, revision=REVISION, **options)
    # A half-downloaded copy can load without its word list and hear nonsense.
    if len(processor.tokenizer) < 50_000:
        raise OSError("the saved voice model is incomplete")
    return processor, model.float().eval()


@once
def _load():
    # Left on, the library asks the network in the background even for the saved copy.
    os.environ.setdefault("DISABLE_SAFETENSORS_CONVERSION", "1")
    try:  # the saved copy alone: asking the network first stalls when it cannot be reached
        return _load_from(local_files_only=True)
    except (OSError, ValueError):  # not downloaded yet, or only partly
        return _load_from()


def _recognise(audio, language):
    """The words in the audio, written in `language`: on the model server when there is one."""
    if model_client.configured():
        return model_client.recognise(audio, language)
    return recognise_here(audio, language)


def recognise_here(audio, language):
    """The same, with the model loaded in this process (the model server calls this)."""
    import torch

    processor, model = _load()
    features = processor(
        audio, sampling_rate=SAMPLE_RATE, return_tensors="pt", return_attention_mask=True
    )
    with torch.no_grad():
        words = model.generate(
            features.input_features, attention_mask=features.attention_mask,
            language=language, task="transcribe",
            num_beams=5,  # weigh five ways of hearing it: slower, with fewer wrong words
            max_new_tokens=440,  # thirty seconds of Tamil takes many tokens; the limit is 448
        )
    return processor.batch_decode(words, skip_special_tokens=True)[0].strip()


def transcribe(
    recording: bytes, language: str,
    recognise: Callable[[np.ndarray, str], str] | None = None,
) -> Heard:
    """The words in a recording, in the language the supplier chose. A ValueError says what to
    tell the person."""
    if language not in LANGUAGES:
        raise ValueError("choose English, Tamil or Hindi")
    audio = _samples(recording)[: SAMPLE_RATE * MAX_SECONDS]
    loudness = float(np.sqrt(np.mean(audio**2))) if len(audio) else 0.0
    # The model "hears" words in silence, so quiet or very short sound never reaches it.
    if len(audio) < SAMPLE_RATE or loudness < SILENCE:
        raise ValueError(NOTHING)
    text = (recognise or _recognise)(audio, language)
    if not text:
        raise ValueError(NOTHING)
    return Heard(text, language, round(loudness, 4))
