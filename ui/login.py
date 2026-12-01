"""The sign-in page, shown first when the app runs with logins (FOOD_AUTH=on).

Only the account's username is kept in the session. Its role and what it acts for are read
from the database on every run, so a removed or rebuilt account stops working at once.

A signed cookie (store.auth.remember) keeps the browser signed in when its connection drops and
the next one reaches a server that never saw the sign-in, as on Vercel (which cuts every
connection after 5 minutes on the free plan). It needs a secret in FOOD_SESSION_SECRET or
STREAMLIT_SERVER_COOKIE_SECRET; without one the person signs in again.
"""

from datetime import datetime

import streamlit as st

from store import auth
from ui.common import card, sentence

COOKIE = "sur_session"

# Sets (or, with 0 seconds, clears) the cookie in the browser. It draws nothing.
_JS = """
export default function (component) {
  const { token, seconds } = component.data;
  const secure = location.protocol === 'https:' ? '; Secure' : '';
  document.cookie = 'sur_session=' + token + '; Max-Age=' + seconds + '; Path=/; SameSite=Lax' + secure;
}
"""
_COOKIE = st.components.v2.component(
    "sur_session_cookie", html="<span></span>", css=":host { display: none; }", js=_JS
)


def _set_cookie(token: str, seconds: int) -> None:
    _COOKIE(key="sur_cookie", data={"token": token, "seconds": seconds})


def signed_in(conn, now: datetime) -> dict:
    """The signed-in account. Without one, draw the sign-in page and stop the run."""
    saved = st.session_state.get("account")
    account = saved and auth.find(conn, saved["username"])
    if account:
        if token := st.session_state.pop("new_cookie", None):
            _set_cookie(token, auth.SESSION_HOURS * 3600)
        return account
    st.session_state.pop("account", None)
    if st.session_state.get("signed_out"):
        _set_cookie("", 0)  # this browser chose to leave: forget it
    elif account := auth.recall(conn, st.context.cookies.get(COOKIE, ""), now):
        st.session_state["account"] = {"username": account["username"]}
        return account
    _page(conn, now)
    conn.close()
    st.stop()


def sign_out() -> None:
    st.session_state.pop("account", None)
    st.session_state["signed_out"] = True  # the cookie of this browser must not sign it in again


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
                st.session_state.pop("signed_out", None)
                st.session_state["new_cookie"] = auth.remember(conn, account["username"], now)
                st.rerun()
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            st.caption("There are no accounts yet. Make them: uv run python -m store.auth")
        st.caption("Sample data (synthetic)")
