"""A model that loads once, one model at a time (the photo and voice models; `app._warm_models`)."""

import threading

# Shared by every model: two loads running together break the transformers library's lazy
# imports ("cannot import name WhisperForConditionalGeneration").
_LOADING = threading.Lock()


def once(load):
    """`load()`, remembered. A caller that arrives while a model is loading waits for it, then
    finds its own result (or loads it), instead of racing it. A failed load is tried again."""
    result = []

    def loaded():
        if not result:
            with _LOADING:
                if not result:
                    result.append(load())
        return result[0]

    loaded.cache_clear = result.clear
    return loaded
