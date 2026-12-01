"""The CLIP call behind `intake.photo_classifier.Scorer` (AI-1, zero-shot).

Needs the `photo` extra (`uv sync --extra photo`). The first call downloads the model, about
600 MB, into the local Hugging Face cache; after that it loads from there without using the
network. The photo is read in memory, never saved, and never sent anywhere (NFR-5).
"""

import io
import os

from PIL import Image, ImageOps

from intake.once import once

MODEL = "openai/clip-vit-base-patch32"


def _load_from(**options):
    from transformers import CLIPModel, CLIPProcessor

    model = CLIPModel.from_pretrained(MODEL, **options).eval()
    processor = CLIPProcessor.from_pretrained(MODEL, **options)
    # With its word files missing the processor still loads, and reads every word as unknown.
    if len(processor.tokenizer) < 1000:
        raise OSError("the saved photo model is incomplete")
    return model, processor


@once
def _load():
    # Left on, the library asks the network in the background after loading, even for the saved
    # copy, and fetches the weights a second time.
    os.environ.setdefault("DISABLE_SAFETENSORS_CONVERSION", "1")
    try:  # the saved copy alone: asking the network first stalls a minute when it cannot be reached
        return _load_from(local_files_only=True)
    except (OSError, ValueError):  # not downloaded yet, or only partly
        return _load_from()


def open_photo(image: bytes) -> Image.Image:
    """The photo the right way up: phones often save it sideways, with a rotation tag."""
    try:
        with Image.open(io.BytesIO(image)) as opened:
            return ImageOps.exif_transpose(opened).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("that file is not a readable photo") from None


def image_features(image: bytes) -> list[float]:
    """The photo as CLIP's unit vector of 512 numbers: what a trained classifier learns from."""
    photo = open_photo(image)
    import torch

    model, processor = _load()
    inputs = processor(text=["x"], images=photo, return_tensors="pt", padding=True)
    with torch.no_grad():
        return model(**inputs).image_embeds[0].tolist()


def clip_scores(image: bytes, phrases: list[str]) -> list[float]:
    """CLIP logits for the photo against each phrase: higher is a closer match."""
    photo = open_photo(image)
    import torch

    model, processor = _load()
    inputs = processor(text=phrases, images=photo, return_tensors="pt", padding=True)
    with torch.no_grad():
        return model(**inputs).logits_per_image[0].tolist()
