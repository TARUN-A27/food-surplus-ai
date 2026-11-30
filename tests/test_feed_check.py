from intake.feed_check import FEED_CHECK_ITEMS, missing_items


def test_all_items_ticked_passes():
    assert missing_items(FEED_CHECK_ITEMS) == []


def test_an_unticked_item_is_named():
    assert missing_items(FEED_CHECK_ITEMS[1:]) == ["No onion or garlic"]
    assert missing_items([]) == list(FEED_CHECK_ITEMS)
