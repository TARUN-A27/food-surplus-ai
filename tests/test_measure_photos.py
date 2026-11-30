from pathlib import Path

import pytest

from intake.measure_photos import Photo, load_labels, measure, report, select
from intake.photo_classifier import CATEGORY_PHRASES, DIET_PHRASES, FOOD_PHRASES, SIZE_PHRASES


def reads_the_file(image, phrases):
    """A stand-in for CLIP: each fake photo holds the words 'category diet size' it should see."""
    if image == b"broken":
        raise ValueError("that file is not a readable photo")
    if image == b"unsure":
        return [0.0] * len(phrases)
    if image == b"notfood":
        return [10.0 if p == FOOD_PHRASES["not_food"] else 0.0 for p in phrases]
    category, diet, size = image.decode().split()
    favoured = {
        CATEGORY_PHRASES[category], DIET_PHRASES[diet], SIZE_PHRASES[size], FOOD_PHRASES["food"]
    }
    return [10.0 if p in favoured else 0.0 for p in phrases]


@pytest.fixture
def labels(tmp_path):
    """Four photos: a right one, a confidently wrong one, an unsure wrong one, a right one."""
    photos = {
        "a.jpg": b"bread veg small",  # right; 2 kg fits a small guess
        "b.jpg": b"gravy_dairy veg small",  # wrong twice, and sure; 10 kg does not fit small
        "c.jpg": b"unsure",  # a toss-up, so it falls to the first phrases: wrong, but flagged
        "d.jpg": b"gravy_dairy veg large",  # right
    }
    for name, content in photos.items():
        (tmp_path / name).write_bytes(content)
    path = tmp_path / "labels.csv"
    path.write_text(
        "file,category,diet,kg\n"
        "a.jpg,bread,veg,2\n"
        "b.jpg,cooked_meal,non_veg,10\n"
        "c.jpg,bread,veg,\n"
        "d.jpg,gravy_dairy,veg,\n"
    )
    return path


def test_the_report_gives_the_measured_numbers(labels):
    text = report(*measure(load_labels(labels), reads_the_file))

    assert "Photos scored: 4" in text
    assert "Category top-1 accuracy: 2 of 4 (50%)" in text
    assert "Diet accuracy: 3 of 4 (75%)" in text
    assert "Flagged for review (confidence under 75%): 1 of 4 (25%)" in text
    assert "Wrong and not flagged: 1 of 4 (25%)" in text
    assert "cooked_meal -> gravy_dairy: 1" in text
    assert "b.jpg: category cooked_meal -> gravy_dairy (100%)" in text
    assert "fits the guessed range for 1 of 2 photos" in text
    assert "Fewer than the 50 food photos the plan asks for" in text


def test_an_unreadable_photo_is_reported_and_the_rest_are_scored(labels):
    (labels.parent / "a.jpg").write_bytes(b"broken")
    scored, unreadable = measure(load_labels(labels), reads_the_file)

    assert len(scored) == 3
    assert unreadable == ["a.jpg: that file is not a readable photo"]
    assert "1 unreadable" in report(scored, unreadable)


def test_every_bad_line_is_named_at_once(tmp_path):
    (tmp_path / "ok.jpg").write_bytes(b"x")
    path = tmp_path / "labels.csv"
    path.write_text(
        "file,category,diet,kg\n"
        "ok.jpg,pizza,veg,\n"
        "ok.jpg,bread,maybe,\n"
        "ok.jpg,bread,veg,-3\n"
        "gone.jpg,bread,veg,\n"
    )
    with pytest.raises(ValueError) as error:
        load_labels(path)

    lines = str(error.value).splitlines()
    assert len(lines) == 4
    assert "labels.csv line 2: unknown category 'pizza'" in lines[0]
    assert "line 3: unknown diet 'maybe'" in lines[1]
    assert "line 4: kg must be a number above 0" in lines[2]
    assert "line 5: no photo at gone.jpg" in lines[3]


def test_a_file_without_the_needed_columns_is_refused(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("name,kind\na.jpg,bread\n")

    with pytest.raises(ValueError, match="needs the columns file, category, diet"):
        load_labels(path)


def test_the_two_halves_split_every_category_and_diet_without_overlap():
    photos = [Photo(Path(f"{i:02d}.jpg"), "bread", "veg", None) for i in range(1, 6)]
    photos += [Photo(Path(f"{i:02d}.jpg"), "bread", "non_veg", None) for i in range(6, 9)]
    tune, test = select(photos, "tune"), select(photos, "test")

    assert [p.file.name for p in tune] == ["01.jpg", "02.jpg", "03.jpg", "06.jpg", "07.jpg"]
    assert [p.file.name for p in test] == ["04.jpg", "05.jpg", "08.jpg"]


def test_the_report_scores_the_not_food_check_apart_from_the_food_accuracy(tmp_path):
    photos = {
        "a.jpg": b"bread veg small",  # food, called food
        "f.jpg": b"notfood",  # food, wrongly called not food
        "n1.jpg": b"notfood",  # not food, caught
        "n2.jpg": b"bread veg small",  # not food, missed
    }
    for name, content in photos.items():
        (tmp_path / name).write_bytes(content)
    path = tmp_path / "labels.csv"
    path.write_text(
        "file,category,diet,kg\n"
        "a.jpg,bread,veg,\n"
        "f.jpg,bread,veg,\n"
        "n1.jpg,not_food,,\n"
        "n2.jpg,not_food,,\n"
    )
    text = report(*measure(load_labels(path), reads_the_file))

    assert "Photos scored: 4" in text
    assert "Category top-1 accuracy: 1 of 2 (50%)" in text  # only the two food photos count here
    assert "Not food caught: 1 of 2 (50%)" in text
    assert "Food photos wrongly called not food: 1 of 2 (50%)" in text
