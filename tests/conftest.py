import pytest


@pytest.fixture(autouse=True)
def no_road_service(monkeypatch):
    """Tests run offline (NFR-4): screens draw straight lines instead of asking for a road."""
    monkeypatch.setenv("FOOD_ROADS", "off")
