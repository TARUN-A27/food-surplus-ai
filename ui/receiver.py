import streamlit as st

TABS = ["Incoming food", "My needs"]


def render() -> None:
    for tab, name in zip(st.tabs(TABS), TABS):
        with tab:
            st.header(name)
