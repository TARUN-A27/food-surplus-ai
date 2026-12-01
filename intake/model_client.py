"""The photo and voice models on another computer: the model server (`modelserver/server.py`).

A host such as Vercel cannot hold PyTorch and the two models, so the app sends a photo or a
recording to the server instead of loading them itself. Set FOOD_MODEL_URL (its https address)
and FOOD_MODEL_TOKEN (the secret both sides share). Both travel over https, are read in memory
there and are not saved. Without FOOD_MODEL_URL nothing here is used.

A problem with the file itself raises ValueError, with words for the person; a server that cannot
be reached or does not answer properly raises OSError, which the screens already treat as "the
model could not load".
"""

import base64
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request

import numpy as np

LOG = logging.getLogger(__name__)
PHOTO_SECONDS = 90  # the first photo may wait for the server to load its model
VOICE_SECONDS = 150
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def configured() -> bool:
    return bool(os.environ.get("FOOD_MODEL_URL", "").strip())


def _address(path: str) -> str:
    base = os.environ["FOOD_MODEL_URL"].strip().rstrip("/")
    parts = urllib.parse.urlsplit(base)
    # A photo or a recording must not cross the internet unprotected.
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in LOCAL_HOSTS):
        LOG.warning("FOOD_MODEL_URL must be an https address")
        raise OSError("the model server address is not https")
    return base + path


def _words(error: urllib.error.HTTPError) -> str:
    """What the server said was wrong with the file, if it said it in the agreed way."""
    try:
        said = json.loads(error.read(2000)).get("error")
    except (ValueError, AttributeError, OSError):
        return ""
    return said if isinstance(said, str) else ""


def _post(path: str, body: dict, seconds: int) -> dict:
    request = urllib.request.Request(
        _address(path), data=json.dumps(body).encode(), method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ.get("FOOD_MODEL_TOKEN", ""),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=seconds) as reply:
            answer = json.loads(reply.read())
    except urllib.error.HTTPError as error:
        words = _words(error)
        if error.code in (400, 413, 422) and words:
            raise ValueError(words) from None
        LOG.warning("the model server answered %s for %s", error.code, path)
        raise OSError(f"the model server answered {error.code}") from None
    except ValueError:  # a host that is still waking up answers with a web page, not JSON
        raise OSError("the model server did not answer in the agreed way") from None
    if not isinstance(answer, dict):
        raise OSError("the model server did not answer in the agreed way")
    return answer


def photo_scores(image: bytes, phrases: list[str]) -> list[float]:
    """The same answer as `intake.clip_scorer.clip_scores`, worked out on the server."""
    answer = _post(
        "/photo", {"image": base64.b64encode(image).decode(), "phrases": phrases}, PHOTO_SECONDS
    )
    scores = answer.get("scores")
    if (
        not isinstance(scores, list) or len(scores) != len(phrases)
        or not all(isinstance(s, (int, float)) and not isinstance(s, bool) for s in scores)
    ):
        raise OSError("the model server sent back something other than scores")
    return [float(s) for s in scores]


def recognise(audio: np.ndarray, language: str) -> str:
    """The same answer as `intake.speech.recognise_here`, worked out on the server."""
    pcm = np.clip(np.round(audio * 32768), -32768, 32767).astype("<i2").tobytes()
    answer = _post(
        "/voice", {"audio": base64.b64encode(pcm).decode(), "language": language}, VOICE_SECONDS
    )
    text = answer.get("text")
    if not isinstance(text, str):
        raise OSError("the model server sent back something other than text")
    return text
