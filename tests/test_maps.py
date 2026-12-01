from ui.maps import view_for

STOPS = [(12.97, 77.59), (12.97, 77.60)]  # (lat, lon), a street apart


def test_the_map_holds_the_whole_road_not_only_the_stops():
    far_round = ((77.59, 12.97), (77.40, 12.80), (77.60, 12.97))  # (lon, lat)
    assert view_for(STOPS, far_round).zoom < view_for(STOPS, ()).zoom


def test_stops_a_door_apart_do_not_fill_the_map_with_one_street():
    assert view_for([(12.97, 77.59), (12.97, 77.59)], ()).zoom <= 15
