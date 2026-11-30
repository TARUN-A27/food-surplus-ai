import io

import pytest
from PIL import Image

from intake.clip_scorer import MODEL, clip_scores, open_photo
from intake.photo_classifier import CATEGORY_PHRASES, suggest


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


# Runs only where the model is already downloaded, so the suite stays offline by default.
@pytest.mark.skipif(not _model_is_downloaded(), reason="CLIP model not downloaded")
def test_the_real_model_suggests_something_for_a_picture():
    picture = io.BytesIO()
    Image.new("RGB", (64, 64), "orange").save(picture, "PNG")
    got = suggest(picture.getvalue(), clip_scores)
    assert got.category in CATEGORY_PHRASES
    assert 0 < got.category_confidence <= 1 and 0 < got.diet_confidence <= 1
