import io
import os
import sys
from types import SimpleNamespace

import pytest
from PIL import Image

from intake.clip_scorer import MODEL, _load, clip_scores, open_photo
from intake.photo_classifier import CATEGORY_PHRASES, suggest

WORDS = 49408  # the words the real model's tokenizer knows


def _model_is_downloaded():
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError:  # the photo extra is not installed
        return False
    return isinstance(try_to_load_from_cache(MODEL, "config.json"), str)


def test_a_file_that_is_not_a_photo_is_refused():
    with pytest.raises(ValueError, match="not a readable photo"):
        clip_scores(b"not an image", ["a phrase"])


def test_a_phone_photo_saved_sideways_is_turned_upright():
    sideways = Image.new("RGB", (40, 20), "orange")
    exif = sideways.getexif()
    exif[0x0112] = 6  # the orientation tag: turn 90 degrees to view
    picture = io.BytesIO()
    sideways.save(picture, "JPEG", exif=exif)
    assert open_photo(picture.getvalue()).size == (20, 40)


@pytest.fixture
def library(monkeypatch):
    """A stand-in for the transformers library, as `_load` sees it.

    `saved` is what the copy on disk gives: its word count, or the error it raises.
    `fetched` is the word count after a normal load, which may use the network.
    `calls` records, for each part asked for, whether only the copy on disk was allowed.
    `background` records whether the library's own background request was left on.
    """
    fake = SimpleNamespace(saved=WORDS, fetched=WORDS, calls=[], background=[])
    switch = "DISABLE_SAFETENSORS_CONVERSION"
    monkeypatch.setenv(switch, "unset")  # so that pytest puts the real value back afterwards
    monkeypatch.delenv(switch)

    class Part:
        def __init__(self, words):
            self.tokenizer = range(words)  # only its length is read

        @classmethod
        def from_pretrained(cls, name, local_files_only=False):
            fake.calls.append(local_files_only)
            fake.background.append(os.environ.get(switch) != "1")
            found = fake.saved if local_files_only else fake.fetched
            if isinstance(found, Exception):
                raise found
            return cls(found)

        def eval(self):  # PyTorch's switch out of training mode, not Python's eval
            return self

    module = SimpleNamespace(CLIPModel=Part, CLIPProcessor=Part)
    monkeypatch.setitem(sys.modules, "transformers", module)
    _load.cache_clear()  # a loaded model is kept, so no stand-in may outlive its test
    yield fake
    _load.cache_clear()


def test_a_saved_model_loads_without_asking_the_network(library):
    _load()
    assert library.calls == [True, True]  # the model and the processor, from disk only


@pytest.mark.parametrize(
    "saved",
    [OSError("a file is missing"), ValueError("half a word list"), 2],
    ids=["file missing", "half a word list", "no words at all"],
)
def test_a_missing_or_half_downloaded_model_is_fetched(library, saved):
    library.saved = saved
    _, processor = _load()
    assert library.calls[0] is True and library.calls[-1] is False
    assert len(processor.tokenizer) == WORDS


def test_loading_leaves_no_request_running_in_the_background(library):
    # Left on, the library asks the network after every load and fetches the weights twice.
    _load()
    assert library.background == [False, False]


def test_a_model_that_cannot_read_words_is_refused(library):
    library.saved = library.fetched = 2  # half downloaded, and no network to finish it
    with pytest.raises(OSError, match="incomplete"):
        _load()


# Runs only where the model is already downloaded, so the suite stays offline by default.
@pytest.mark.skipif(not _model_is_downloaded(), reason="CLIP model not downloaded")
def test_the_real_model_suggests_something_for_a_picture():
    picture = io.BytesIO()
    Image.new("RGB", (64, 64), "orange").save(picture, "PNG")
    got = suggest(picture.getvalue(), clip_scores)
    assert got.category in CATEGORY_PHRASES
    assert 0 < got.category_confidence <= 1 and 0 < got.diet_confidence <= 1
