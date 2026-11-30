import os
from datetime import datetime
from pathlib import Path

import streamlit as st

from intake.units import IST
from match.runs import refresh
from store import cloud, queries
from store.db import DATA_DIR, open_database
from ui import coordinator, driver, receiver, style, supplier

# FOOD_DB points the tests (or a second demo) at another database file, or at the Supabase
# database when it is a postgresql:// URL (kept in .env).
DATABASE = os.environ.get("FOOD_DB") or DATA_DIR / "app.db"
# What suppliers say is logged on this computer: beside a database file, else in data/.
VOICE_LOG = (
    DATA_DIR / "app.db" if cloud.is_url(DATABASE) else Path(DATABASE)
).with_name("voice_log.jsonl")
ROLES = ("Supplier", "Receiver", "Driver", "Coordinator")


def pick(label, rows, key):
    names = {row["id"]: row["name"] for row in rows}
    if not names:
        st.info(f"No {label.lower()}s yet. Load the sample data: uv run python -m store.db")
        st.stop()
    return who.selectbox(
        label, list(names), format_func=names.get, key=key, width=260,
        label_visibility="collapsed",
    )


st.set_page_config(page_title="sur⁺", layout="wide")
style.inject()
# The top bar: the name, the role, then which supplier or receiver.
bar = st.container(
    key="topbar", horizontal=True, vertical_alignment="center",
    horizontal_alignment="distribute",
)
bar.html(style.BRAND, width="content")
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
refresh(conn, now)  # lapse unanswered offers and expire old batches before drawing

if role == "Supplier":
    chosen = pick("Supplier", queries.donors(conn), "donor")
elif role == "Receiver":
    chosen = pick("Receiver", queries.receivers(conn), "receiver")
elif role == "Driver":
    chosen = pick("Vehicle", queries.vehicles(conn), "vehicle")
who.caption("Sample data (synthetic)", width="content")

if role == "Supplier":
    supplier.render(conn, chosen, now, VOICE_LOG)
elif role == "Receiver":
    receiver.render(conn, chosen, now)
elif role == "Driver":
    driver.render(conn, chosen, now)
else:
    coordinator.render(conn, now)
conn.close()
