"""The sign-in page, shown first when the app runs with logins (FOOD_AUTH=on).

Only the account's username is kept in the session. Its role and what it acts for are read
from the database on every run, so a removed or rebuilt account stops working at once.
"""

from datetime import datetime

import streamlit as st

from store import auth
from ui.common import card, sentence


def signed_in(conn, now: datetime) -> dict:
    """The signed-in account. Without one, draw the sign-in page and stop the run."""
    saved = st.session_state.get("account")
    account = saved and auth.find(conn, saved["username"])
    if account:
        return account
    st.session_state.pop("account", None)
    _page(conn, now)
    conn.close()
    st.stop()


def sign_out() -> None:
    st.session_state.pop("account", None)


def _page(conn, now):
    _, middle, _ = st.columns([1, 2, 1])
    with middle, card("login"):
        st.title("Sign in")
        with st.form("login", border=False):
            name = st.text_input("Username", key="login_name", autocomplete="username")
            password = st.text_input(
                "Password", type="password", key="login_password",
                autocomplete="current-password",
            )
            submitted = st.form_submit_button("Sign in", type="primary", key="login_submit")
        if submitted:
            try:
                account = auth.log_in(conn, name, password, now)
            except ValueError as error:
                st.error(sentence(str(error)))
            else:
                st.session_state["account"] = {"username": account["username"]}
                st.rerun()
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            st.caption("There are no accounts yet. Make them: uv run python -m store.auth")
        st.caption("Sample data (synthetic)")
