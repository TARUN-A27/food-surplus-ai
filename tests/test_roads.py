from http.client import IncompleteRead

import pytest

from route import roads
from route.roads import Road, directions_url, road

A, B, C = (12.97, 77.59), (12.97, 77.60), (12.98, 77.61)


@pytest.fixture(autouse=True)
def roads_on(monkeypatch):
    """These tests use fake answers, so the road service is switched on and never waited for."""
    monkeypatch.delenv("FOOD_ROADS", raising=False)
    monkeypatch.setattr(roads, "sleep", lambda seconds: None)


def answer(legs=((1200.0, 150.0),), line=((77.59, 12.97), (77.60, 12.97))):
    return {
        "code": "Ok",
        "routes": [{
            "legs": [{"distance": metres, "duration": seconds} for metres, seconds in legs],
            "geometry": {"type": "LineString", "coordinates": [list(point) for point in line]},
        }],
    }


def test_only_the_points_are_sent_as_lon_lat_in_order():
    seen = []

    def fetch(url):
        seen.append(url)
        return answer(legs=((1, 1), (1, 1)))

    road([A, B, C], fetch=fetch)

    assert seen == [
        "https://router.project-osrm.org/route/v1/driving/"
        "77.59000,12.97000;77.60000,12.97000;77.61000,12.98000"
        "?overview=full&geometries=geojson&steps=false"
    ]


def test_a_good_answer_gives_the_line_the_distance_and_the_time():
    got = road([A, B], fetch=lambda url: answer(legs=((2400.0, 300.0),)))
    assert got == Road(((77.59, 12.97), (77.60, 12.97)), 2.4, 5.0, ((2.4, 5.0),))


@pytest.mark.parametrize(
    "reply",
    [
        {"code": "NoRoute", "routes": []},
        {"code": "Ok", "routes": []},
        {"code": "Ok"},
        [],
        "nonsense",
        None,
        answer(line=((200.0, 12.97), (77.6, 12.97))),
        answer(line=(("77.59", 12.97), (77.6, 12.97))),
        answer(line=((77.59, 12.97),)),
        answer(legs=((float("nan"), 1.0),)),
        answer(legs=((1.0, 1.0), (1.0, 1.0))),  # two legs for two points
    ],
)
def test_an_answer_that_is_not_the_route_asked_for_gives_nothing(reply):
    assert road([A, B], fetch=lambda url: reply) is None


@pytest.mark.parametrize(
    "error", [TimeoutError(), OSError("certificate"), ValueError("not JSON"), IncompleteRead(b"")]
)
def test_a_service_that_fails_gives_nothing(error):
    def fail(url):
        raise error

    assert road([A, B], fetch=fail) is None


@pytest.mark.parametrize("points", [[], [A], [A, (float("nan"), 77.0)], [A, (91.0, 77.0)]])
def test_nothing_is_asked_without_two_real_places(points):
    assert road(points, fetch=lambda url: pytest.fail("asked")) is None


def test_it_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("FOOD_ROADS", "off")
    assert road([A, B], fetch=lambda url: pytest.fail("asked")) is None


def test_requests_are_at_least_a_second_apart(monkeypatch):
    clock, slept = [100.0], []

    def sleep(seconds):
        slept.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(roads, "monotonic", lambda: clock[0])
    monkeypatch.setattr(roads, "sleep", sleep)
    monkeypatch.setattr(roads, "_last_request", float("-inf"))

    road([A, B], fetch=lambda url: answer())
    clock[0] += 0.25
    road([A, B], fetch=lambda url: answer())

    assert slept == [pytest.approx(0.75)]


def test_the_directions_link_opens_google_maps_driving_to_the_place():
    assert directions_url(12.97, 77.5) == (
        "https://www.google.com/maps/dir/?api=1&destination=12.97000,77.50000&travelmode=driving"
    )
