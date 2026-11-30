import streamlit as st

TABS = ["Post surplus", "My donations"]


def render() -> None:
    for tab, name in zip(st.tabs(TABS), TABS):
        with tab:
            st.header(name)
