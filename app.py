import os
from datetime import datetime
from pathlib import Path

import streamlit as st

from intake.units import IST
from match.runs import refresh
from store import queries
from store.db import DATA_DIR, open_database
from ui import coordinator, receiver, supplier

# FOOD_DB points the tests (or a second demo) at another database file.
DATABASE = Path(os.environ.get("FOOD_DB", DATA_DIR / "app.db"))
ROLES = ("Supplier", "Receiver", "Coordinator")


def pick(label, rows, key):
    names = {row["id"]: row["name"] for row in rows}
    if not names:
        st.info(f"No {label.lower()}s yet. Load the sample data: uv run python -m store.db")
        st.stop()
    return st.sidebar.selectbox(label, list(names), format_func=names.get, key=key)


st.set_page_config(page_title="Food Surplus AI")
st.sidebar.title("Food Surplus AI")
role = st.sidebar.radio("Role", ROLES, key="role")
if role == "Coordinator":
    st.set_page_config(layout="wide")  # its tables need the room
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
st.sidebar.caption("Sample data (synthetic)")

if role == "Supplier":
    supplier.render(conn, chosen, now)
elif role == "Receiver":
    receiver.render(conn, chosen, now)
else:
    coordinator.render(conn, now)
conn.close()
