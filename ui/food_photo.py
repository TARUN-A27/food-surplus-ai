"""The optional photo of one food, on the posting form and on each food card (FR-4, FR-28).

A photo only suggests. It is read once, never saved, and a person decides.
"""

import base64
import binascii
import hashlib
import importlib.util
import math
from dataclasses import dataclass

import streamlit as st

from intake import model_client
from intake.photo_classifier import CONFIDENCE, suggest
from intake.photo_head import photo_scorer
from intake.units import kg_to_meals, meals_to_kg
from ui.common import CATEGORY_LABELS, DIET_LABELS, kilograms, sentence

# The photo model: the classifier trained on public photos if intake/photo_head.json is there,
# else the zero-shot phrases. A test swaps this for a stand-in.
score_photo = photo_scorer()


def _model_installed():
    """Whether a photo can be read: here, or on the model server."""
    return model_client.configured() or all(
        importlib.util.find_spec(name) for name in ("torch", "transformers")
    )


@dataclass(frozen=True)
class _Picked:
    """A photo chosen with the picker below, shaped like what st.file_uploader returns."""

    file_id: str
    data: bytes

    def getvalue(self):
        return self.data


# On a host that runs several copies of the app (Vercel), a file uploader loses the file: it is kept
# in the memory of the copy that got the upload, and the page may run on another. So there the
# browser shrinks the photo (the model looks at 224 pixels, so 1024 is plenty) and sends it over
# the page's own connection.
_PICKER = st.components.v2.component(
    "sur_photo_picker",
    html=(
        '<label class="pick"><input type="file" accept="image/jpeg,image/png">'
        "<span>Choose or take a photo</span></label><p role=\"status\"></p>"
    ),
    css="""
:host { display: block; }
.pick { position: relative; display: inline-flex; align-items: center; min-height: 44px;
  padding: 0 1rem; border-radius: 10px; border: 1px solid #111111; background: #FFFFFF;
  color: #111111; font: inherit; font-weight: 500; cursor: pointer; touch-action: manipulation; }
.pick input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
.pick:focus-within { outline: 3px solid rgba(17, 17, 17, 0.5); outline-offset: 2px; }
p { margin: 0.5rem 0 0; font-size: 0.875rem; color: #55585C; }
""",
    js="""
export default function (component) {
  const { parentElement, setTriggerValue } = component;
  const input = parentElement.querySelector('input');
  const status = parentElement.querySelector('p');
  input.onchange = async () => {
    const file = input.files[0];
    if (!file) return;
    status.textContent = 'Reading the photo...';
    try {
      const picture = await createImageBitmap(file, { imageOrientation: 'from-image' });
      const scale = Math.min(1, 1024 / Math.max(picture.width, picture.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(picture.width * scale));
      canvas.height = Math.max(1, Math.round(picture.height * scale));
      canvas.getContext('2d').drawImage(picture, 0, 0, canvas.width, canvas.height);
      const data = canvas.toDataURL('image/jpeg', 0.85).split(',')[1];
      setTriggerValue('photo', { name: file.name, data });
      status.textContent = file.name;
    } catch (error) {
      status.textContent = 'That file could not be read as a photo.';
    }
    input.value = '';
  };
}
""",
)
MAX_PICKED = 12_000_000  # characters of base64, about 9 MB


def _decode(text):
    if not isinstance(text, str) or len(text) > MAX_PICKED:
        return None
    try:
        return base64.b64decode(text, validate=True) or None
    except (binascii.Error, ValueError):
        return None


def _chosen(key):
    """The photo the supplier chose, or None."""
    if not model_client.configured():
        return st.file_uploader(
            "Photo of the food (optional)", type=["jpg", "jpeg", "png"], key=key
        )
    state = st.session_state
    sent = _PICKER(key=f"{key}_picker", on_photo_change=lambda: None).photo
    if isinstance(sent, dict) and (data := _decode(sent.get("data"))):
        state[f"{key}_picked"] = _Picked(hashlib.sha256(data).hexdigest(), data)
    if state.get(f"{key}_picked") and st.button("Remove the photo", key=f"{key}_remove"):
        state.pop(f"{key}_picked")
        st.rerun()  # so the button goes too
    return state.get(f"{key}_picked")


def read(key="photo"):
    """The photo box named `key`, read once per upload. Returns (suggestion, is_new)."""
    if not _model_installed():
        st.caption("Photo suggestions are off. To turn them on: uv sync --extra photo")
        return None, False
    photo = _chosen(key)
    st.caption(
        "Food photos only. The photo is sent to the model server, read there and not saved."
        if model_client.configured()
        else "Food photos only. The photo is read on this computer and not saved."
    )
    state = st.session_state
    if photo is None:
        state.pop(f"{key}_seen", None)
        return None, False
    fresh = photo.file_id != state.get(f"{key}_seen")
    if fresh:  # score each upload once, not on every rerun
        with st.spinner("Looking at the photo. The first one can take a minute."):
            try:
                state[f"{key}_result"] = suggest(photo.getvalue(), score_photo)
            except ValueError as error:
                state[f"{key}_result"] = sentence(str(error))
            except OSError:  # the model could not be downloaded or opened
                state[f"{key}_result"] = "The photo model could not load. Fill in the form by hand."
        state[f"{key}_seen"] = photo.file_id
    result = state[f"{key}_result"]
    if isinstance(result, str):
        st.error(result)
        return None, False
    if not result.looks_like_food:  # nothing it guessed about a non-food photo is worth showing
        st.warning("This does not look like food. Upload a photo of the food, or fill in the form yourself.")
        return None, False
    st.markdown(f"**Photo guess:** {CATEGORY_LABELS[result.category]}, {DIET_LABELS[result.diet]}")
    st.caption(
        f"Confidence: category {result.category_confidence:.0%}, diet {result.diet_confidence:.0%}."
        " A suggestion only: you decide."
    )
    if result.needs_review:
        st.warning("Not sure about this photo. Check the category and diet yourself.")
    if result.size_confidence >= CONFIDENCE:
        st.caption(f"Size guess: about {_kg_range(*result.kg_range, in_meals=False)}.")
    return result, fresh


def _kg_range(low, high, in_meals):
    if math.isinf(high):
        kg, meals = f"{kilograms(low)} or more", f"{kg_to_meals(low)} meals or more"
    else:
        kg = f"{low:g} to {kilograms(high)}"
        meals = f"{kg_to_meals(low)} to {kg_to_meals(high)} meals"
    return f"{kg} ({meals})" if in_meals else kg


def check_diet(suggestion, diet):
    """Warn when veg is chosen but the photo is sure the food is not. It never changes a choice."""
    if diet == "veg" and suggestion.diet_detail.value == "non_veg":
        st.warning("The photo looks non-veg, but veg is chosen. Check the diet.")


def check_size(suggestion, amount, in_meals):
    """Warn when the typed quantity is far from the photo's rough size. It never blocks."""
    kg = meals_to_kg(amount) if in_meals else amount
    low, high = suggestion.kg_range
    if suggestion.size_confidence < CONFIDENCE or low <= kg <= high:
        return
    typed = f"{amount:g} meals ({kilograms(kg)})" if in_meals else kilograms(kg)
    fits = _kg_range(low, high, in_meals)
    # The size guess cannot be measured (plan.md): show its range and ask for another photo or a
    # check, but never tell the person what quantity to enter.
    st.warning(
        f"The photo suggests about {fits}, but you entered {typed}."
        " Upload a different photo, or check the quantity."
    )
