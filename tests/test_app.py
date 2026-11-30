import pytest
from streamlit.testing.v1 import AppTest

TABS = {
    "Supplier": ["Post surplus", "My donations"],
    "Receiver": ["Incoming food", "My needs"],
    "Coordinator": ["Matches", "Routes", "Impact"],
}


@pytest.mark.parametrize("role", list(TABS))
def test_role_shows_its_tabs_and_sample_label(role):
    app = AppTest.from_file("../app.py").run()
    app.sidebar.radio[0].set_value(role).run()

    assert not app.exception
    assert [tab.label for tab in app.tabs] == TABS[role]
    assert "Sample data (synthetic)" in [c.value for c in app.sidebar.caption]
