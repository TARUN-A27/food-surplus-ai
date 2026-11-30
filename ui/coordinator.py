import streamlit as st

TABS = ["Matches", "Routes", "Impact"]


def render() -> None:
    for tab, name in zip(st.tabs(TABS), TABS):
        with tab:
            st.header(name)
