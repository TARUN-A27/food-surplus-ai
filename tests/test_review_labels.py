from pathlib import Path

from intake.measure_photos import Photo
from intake.review_labels import build


def test_the_page_shows_each_photo_with_its_label_and_a_save_button():
    photos = [
        Photo(Path("photos/bread/a & b.jpg"), "bread", "veg", 2.5),
        Photo(Path("photos/cooked_meal/<x>.jpg"), "cooked_meal", "non_veg", None),
    ]
    page = build(photos, Path("photos"))

    assert 'src="bread/a%20%26%20b.jpg"' in page  # a path that cannot break the page
    assert "&lt;x&gt;.jpg" in page and "<x>" not in page  # a name is never read as HTML
    assert '<option value="bread" selected>' in page
    assert '<option value="non_veg" selected>' in page
    assert 'data-kg="2.5"' in page and 'data-kg=""' in page  # the kg column is kept as it was
    assert "Download corrected labels.csv" in page
