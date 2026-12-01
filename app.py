import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path

import streamlit as st

from intake import clip_scorer, model_client, speech
from intake.units import IST
from match.runs import refresh
from store import cloud, queries
from store.db import DATA_DIR, open_database
from ui import admin, coordinator, driver, login, receiver, style, supplier

# FOOD_DB points the tests (or a second demo) at another database file, or at the Supabase
# database when it is a postgresql:// URL (kept in .env).
DATABASE = os.environ.get("FOOD_DB") or DATA_DIR / "app.db"
# The hosted app sets FOOD_AUTH=on: everyone signs in, and the account fixes the role and who
# it acts for. Left off, the app is the open, localhost-only demo with a role menu.
AUTH = os.environ.get("FOOD_AUTH", "off") == "on"
# What suppliers say is logged on this computer: beside a database file, else in data/.
VOICE_LOG = (
    DATA_DIR / "app.db" if cloud.is_url(DATABASE) else Path(DATABASE)
).with_name("voice_log.jsonl")
if not os.access(VOICE_LOG.parent, os.W_OK):
    # A host that cannot write beside the app (Vercel): /tmp lasts as long as that copy of the app.
    VOICE_LOG = Path(tempfile.gettempdir()) / VOICE_LOG.name
ROLES = ("Supplier", "Receiver", "Driver", "Coordinator", "Admin")


@st.cache_resource
def _warm_models():
    """Load the photo and voice models in the background as the first page opens, so the first
    photo or recording is not the one that waits (the voice model takes over a minute to load).
    Only with FOOD_WARM_MODELS=1, which run-local.ps1 sets. Once per server, not per visitor."""

    def load():
        for loader in (clip_scorer._load, speech._load):
            try:
                loader()
            except Exception:  # noqa: BLE001 - a model that cannot load is reported where it is used
                pass

    threading.Thread(target=load, daemon=True).start()
    return True


def pick(label, rows, key, busy=()):
    """The top bar's picker. It opens on the first of `busy`: where there is something to do."""
    names = {row["id"]: row["name"] for row in rows}
    if not names:
        st.info(f"No {label.lower()}s yet. Load the sample data: uv run python -m store.db")
        st.stop()
    if st.session_state.get(key) not in names:
        st.session_state[key] = next((i for i in busy if i in names), next(iter(names)))
    return who.selectbox(
        label, list(names), format_func=names.get, key=key, width=260,
        label_visibility="collapsed",
    )


st.set_page_config(page_title="sur⁺", layout="wide")
style.inject()
if os.environ.get("FOOD_WARM_MODELS") == "1" and not model_client.configured():
    _warm_models()
# The top bar: the name, the role, then which supplier or receiver.
bar = st.container(
    key="topbar", horizontal=True, vertical_alignment="center",
    horizontal_alignment="distribute",
)
bar.html(style.BRAND, width="content")
if not AUTH:
    role = bar.segmented_control(
        "Role", ROLES, default="Supplier", key="role", required=True, width="content",
        label_visibility="collapsed",
    )
who = bar.container(horizontal=True, vertical_alignment="center", width="content")
now = datetime.now(IST)
try:
    conn = open_database(DATABASE, now)
except ValueError as error:
    st.error(str(error))
    st.stop()

if AUTH:
    account = login.signed_in(conn, now)  # no account: the sign-in page, and the run stops
    role, chosen = account["role"].capitalize(), account["party_id"]
    # st.text: a stored name is never read as Markdown or turned into a link.
    who.text(f"{account['username']} · {account['display']}", width="content")
    if who.button("Sign out", key="sign_out"):
        login.sign_out()
        conn.close()
        st.rerun()
refresh(conn, now)  # lapse unanswered offers and expire old batches before drawing

if not AUTH:  # with logins, who the account acts for is fixed
    if role == "Supplier":
        busy = queries.busy(conn, "donor_id", ("accepted", "offered"))
        chosen = pick("Supplier", queries.donors(conn), "donor", busy)
    elif role == "Receiver":
        busy = queries.busy(conn, "receiver_id", ("offered", "accepted"))
        chosen = pick("Receiver", queries.receivers(conn), "receiver", busy)
    elif role == "Driver":
        busy = queries.busy(conn, "vehicle_id", ("accepted",))
        chosen = pick("Vehicle", queries.vehicles(conn), "vehicle", busy)
who.caption("Sample data (synthetic)", width="content")

if role == "Supplier":
    supplier.render(conn, chosen, now, VOICE_LOG)
elif role == "Receiver":
    receiver.render(conn, chosen, now)
elif role == "Driver":
    driver.render(conn, chosen, now)
elif role == "Admin":
    admin.render(conn, now, account["username"] if AUTH else None)
else:
    coordinator.render(conn, now)
conn.close()
