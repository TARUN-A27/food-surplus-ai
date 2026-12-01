import threading
import time

import pytest

from intake.once import once


def test_threads_asking_together_load_once_and_all_get_the_model():
    calls = []

    @once
    def load():
        calls.append(1)
        time.sleep(0.2)
        return "model"

    results = []
    threads = [threading.Thread(target=lambda: results.append(load())) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert calls == [1]
    assert results == ["model"] * 4


def test_a_loaded_model_is_not_held_up_by_another_still_loading():
    @once
    def photo():
        return "photo model"

    @once
    def voice():
        time.sleep(0.5)
        return "voice model"

    assert photo() == "photo model"
    loading = threading.Thread(target=voice)
    loading.start()
    time.sleep(0.1)
    started = time.monotonic()
    assert photo() == "photo model"
    assert time.monotonic() - started < 0.2
    loading.join()


def test_a_load_that_failed_is_tried_again_and_cache_clear_forgets():
    attempts = []

    @once
    def load():
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("not downloaded yet")
        return "model"

    with pytest.raises(OSError):
        load()
    assert load() == "model"
    assert load() == "model"
    assert len(attempts) == 2
    load.cache_clear()
    assert load() == "model"
    assert len(attempts) == 3
