from intake.feed_check import FEED_CHECK_ITEMS, PACKAGING_ITEM, SAFE_ITEM, missing_ticks


def test_each_tier_needs_its_own_ticks():
    assert missing_ticks("people", []) == [SAFE_ITEM]
    assert missing_ticks("animals", FEED_CHECK_ITEMS) == [PACKAGING_ITEM]
    assert missing_ticks("compost", [PACKAGING_ITEM]) == []


def test_an_unticked_feed_check_item_is_named():
    all_but_the_first = [*FEED_CHECK_ITEMS[1:], PACKAGING_ITEM]
    assert missing_ticks("animals", all_but_the_first) == ["No onion or garlic"]
