import re

from ui import style


def test_the_strip_escapes_what_it_is_given():
    strip = style.strip("<b>", "Deliver by 18:48")

    assert "&lt;b&gt;" in strip and "<b>" not in strip
    assert "Deliver by 18:48" in strip


def test_icons_are_images_because_inline_svg_is_removed_from_the_page():
    for piece in (style.BRAND, style.strip("20 min left", "Deliver by 18:48")):
        assert "<svg" not in piece
        assert '<img src="data:image/svg+xml;base64,' in piece


def test_the_share_bar_splits_in_proportion():
    bar = style.share_bar([("People", 84), ("Animals", 30), ("Compost", 12)])

    assert re.findall(r"width:([\d.]+)%", bar) == ["66.7", "23.8", "9.5"]
    assert 'aria-label="People 84 kg, Animals 30 kg, Compost 12 kg"' in bar


def test_an_empty_share_bar_has_no_segment():
    bar = style.share_bar([("People", 0), ("Animals", 0), ("Compost", 0)])

    assert "<span" not in bar


def test_a_link_drawn_as_a_button_is_as_easy_to_tap_as_a_button():
    [rule] = [r for r in style._CSS.split("}") if "min-height: 44px; }" in r + "}"
              and "stBaseButton" in r]
    assert 'a[data-testid^="stBaseLinkButton"]' in rule
