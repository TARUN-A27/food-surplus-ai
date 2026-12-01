"""The photo and voice models behind a small web service, for a host too small to hold them.

The app (intake/model_client.py) sends a photo or a recording here when FOOD_MODEL_URL points at
this service. It runs the same code as the app does on a computer: CLIP for the photo, Whisper
for the voice. Nothing is saved: a request is read in memory and answered.

    MODEL_SERVER_TOKEN=<a long secret> uvicorn modelserver.server:app --port 7860

Every request but /health must carry `Authorization: Bearer <that secret>`. With no secret set the
service answers 503 to everything: it fails closed. Put it behind https (hosts do).
"""

import base64
import binascii
import contextlib
import hmac
import json
import logging
import os
import threading

import numpy as np
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from intake import clip_scorer, speech
from intake.photo_head import photo_scorer

LOG = logging.getLogger(__name__)
MAX_BODY = 20 * 1024 * 1024  # a photo or a recording, as base64 inside JSON
MAX_PHRASES = 40
MAX_PHRASE_CHARS = 300
MAX_PCM_BYTES = speech.SAMPLE_RATE * speech.MAX_SECONDS * 2  # 16-bit samples

# What each request runs. Tests put fakes here.
score = photo_scorer()
recognise = speech.recognise_here

status = {"photo": "loading", "voice": "loading"}
_one_at_a_time = threading.Lock()  # a processor can only run one model at once
# One thread loads (or fetches) a model and the others wait for that model, never for the other one:
# the voice model is 1.6 GB and a photo should not queue behind its download. Always taken before
# _one_at_a_time.
_loading = {"photo": threading.Lock(), "voice": threading.Lock()}


def _warm():
    """Load both models in the background, so the first person does not wait for them."""
    for name, load in (("photo", clip_scorer._load), ("voice", speech._load)):
        try:
            with _loading[name]:
                load()
            status[name] = "ready"
        except Exception:  # noqa: BLE001 - say which model failed, whatever the reason
            LOG.exception("the %s model could not be loaded", name)
            status[name] = "error"


@contextlib.asynccontextmanager
async def lifespan(app):
    threading.Thread(target=_warm, daemon=True).start()
    yield


def _bad(words: str, code: int = 400):
    return JSONResponse({"error": words}, status_code=code)


def _refusal(request: Request):
    """None when the caller may go on, else the answer to give."""
    token = os.environ.get("MODEL_SERVER_TOKEN", "")
    if not token:
        return JSONResponse({"error": "the server has no secret set"}, status_code=503)
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {token}".encode()):
        return JSONResponse({"error": "not allowed"}, status_code=401)
    return None


async def _body(request: Request) -> bytes | None:
    """The whole request body, or None when it is larger than MAX_BODY (reading stops there).

    It is read before any answer, even a refusal: answering while the caller is still sending can
    reset its connection, and a wrong secret would then look like a network fault.
    """
    size, parts = 0, []
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY:
            return None
        parts.append(chunk)
    return b"".join(parts)


def _object(body: bytes) -> dict:
    """The JSON object in a body; {} when it is anything else."""
    try:
        data = json.loads(body)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _bytes(text) -> bytes | None:
    if not isinstance(text, str):
        return None
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        return None


async def health(request: Request):
    return JSONResponse(status)  # words only: loading, ready or error


async def photo(request: Request):
    body = await _body(request)
    if refusal := _refusal(request):
        return refusal
    if body is None:
        return _bad("that is too large", 413)
    data = _object(body)
    image = _bytes(data.get("image"))
    phrases = data.get("phrases")
    if not image or not isinstance(phrases, list) or not 0 < len(phrases) <= MAX_PHRASES or not all(
        isinstance(p, str) and 0 < len(p) <= MAX_PHRASE_CHARS for p in phrases
    ):
        return _bad("send a photo and the phrases to score it against")

    def run():
        with _loading["photo"], _one_at_a_time:
            return score(image, phrases)

    try:
        return JSONResponse({"scores": await run_in_threadpool(run)})
    except ValueError as error:  # an unreadable photo
        return _bad(str(error), 422)
    except OSError:
        LOG.exception("the photo model could not run")
        return JSONResponse({"error": "the photo model could not run"}, status_code=503)


async def voice(request: Request):
    body = await _body(request)
    if refusal := _refusal(request):
        return refusal
    if body is None:
        return _bad("that is too large", 413)
    data = _object(body)
    pcm = _bytes(data.get("audio"))
    language = data.get("language")
    if not isinstance(language, str) or language not in speech.LANGUAGES:
        return _bad("choose English, Tamil or Hindi", 422)
    if not pcm or len(pcm) % 2 or len(pcm) > MAX_PCM_BYTES:
        return _bad("send 16-bit mono sound at 16 kHz, 30 seconds at most")
    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768

    def run():
        with _loading["voice"], _one_at_a_time:
            return recognise(audio, language)

    try:
        return JSONResponse({"text": await run_in_threadpool(run)})
    except ValueError as error:
        return _bad(str(error), 422)
    except (OSError, RuntimeError):
        LOG.exception("the voice model could not run")
        return JSONResponse({"error": "the voice model could not run"}, status_code=503)


app = Starlette(
    routes=[
        Route("/health", health),
        Route("/photo", photo, methods=["POST"]),
        Route("/voice", voice, methods=["POST"]),
    ],
    lifespan=lifespan,
)
