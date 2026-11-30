import streamlit as st

from ui import coordinator, receiver, supplier

ROLES = {
    "Supplier": supplier.render,
    "Receiver": receiver.render,
    "Coordinator": coordinator.render,
}

st.set_page_config(page_title="Food Surplus AI")
st.sidebar.title("Food Surplus AI")
role = st.sidebar.radio("Role", list(ROLES))
st.sidebar.caption("Sample data (synthetic)")
ROLES[role]()
