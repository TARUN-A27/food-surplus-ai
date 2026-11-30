"""The CLIP call behind `intake.photo_classifier.Scorer` (AI-1, zero-shot).

Needs the `photo` extra (`uv sync --extra photo`). The first call downloads the model, about
600 MB, into the local Hugging Face cache; after that it runs offline. The photo is read in
memory, never saved, and never sent anywhere (NFR-5).
"""

import io
from functools import cache

from PIL import Image, ImageOps

MODEL = "openai/clip-vit-base-patch32"


@cache
def _load():
    from transformers import CLIPModel, CLIPProcessor

    return CLIPModel.from_pretrained(MODEL).eval(), CLIPProcessor.from_pretrained(MODEL)


def open_photo(image: bytes) -> Image.Image:
    """The photo the right way up: phones often save it sideways, with a rotation tag."""
    try:
        with Image.open(io.BytesIO(image)) as opened:
            return ImageOps.exif_transpose(opened).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValueError("that file is not a readable photo") from None


def clip_scores(image: bytes, phrases: list[str]) -> list[float]:
    """CLIP logits for the photo against each phrase: higher is a closer match."""
    photo = open_photo(image)
    import torch

    model, processor = _load()
    inputs = processor(text=phrases, images=photo, return_tensors="pt", padding=True)
    with torch.no_grad():
        return model(**inputs).logits_per_image[0].tolist()
