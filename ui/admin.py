"""The Admin screen: donors, receivers and vehicles, accounts, and clean-up of food.

An admin edits what every other screen reads, so each change is a form the admin submits, and a
removal also needs a tick. Names from the database are drawn with st.text or a table, and the
store's refusals hold none (store/manage.py), so nothing here can be read as Markdown.
"""

from datetime import datetime, time

import streamlit as st

from store import manage, queries
from store.db import LOGIN_ROLES, describe
from ui.common import (
    CATEGORY_LABELS,
    STATUSES,
    TIER_LABELS,
    TIER_OF_RECEIVER,
    card,
    clock,
    quantity,
    sentence,
)

TABS = ["Overview", "Donors", "Receivers", "Vehicles", "Accounts", "Food and matches"]
SHOWN = 200  # rows of one table drawn at once
LISTS = {"donors": queries.donors, "receivers": queries.receivers, "vehicles": queries.vehicles}
NAME_WIDTH = {"Name": st.column_config.TextColumn(width="medium")}
GROUPS = (  # what the overview counts: label, kind prefix, words for each kind after the colon
    ("Donors", "donors", {}),
    ("Receivers", "receivers", {"ngo": "NGO", "animal_shelter": "Shelter", "compost_unit": "Compost"}),
    ("Vehicles", "vehicles", {"food": "Food", "waste": "Waste"}),
    ("Batches", "batches", {key: words[0] for key, words in STATUSES.items()}),
    ("Matches", "matches", {key: words[0] for key, words in STATUSES.items()}),
    ("Accounts", "accounts", {role: role.capitalize() for role in LOGIN_ROLES}),
)


# The file is built in the browser. st.download_button keeps it in the memory of one server, and a
# host that runs several copies of the app (Vercel) answers the browser's request from another one:
# a 404.
_DOWNLOAD = st.components.v2.component(
    "sur_csv_download",
    html='<button type="button"></button>',
    css="""
button { min-height: 44px; padding: 0 1rem; border-radius: 10px; border: 1px solid #111111;
  background: #FFFFFF; color: #111111; font: inherit; font-weight: 500; cursor: pointer;
  touch-action: manipulation; }
button:active { transform: scale(0.98); }
button:focus-visible { outline: 3px solid rgba(17, 17, 17, 0.5); outline-offset: 2px; }
""",
    js="""
export default function (component) {
  const { data, parentElement } = component;
  const button = parentElement.querySelector('button');
  button.textContent = data.label;
  button.onclick = () => {
    const url = URL.createObjectURL(new Blob([data.text], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = data.name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
}
""",
)


def render(conn, now: datetime, me: str | None) -> None:
    """`me` is the signed-in username, or None where the app has no logins."""
    # The note goes inside the open tab, not above the tabs: an element that appears before
    # them moves them, and the browser then forgets which tab was chosen.
    done = st.session_state.pop("admin_done", None)
    # The tabs remember which one is chosen, so a change does not send the admin back to the
    # first, and only the chosen tab is drawn: every tab reads from the database.
    tabs = st.tabs(TABS, key="admin_tab", on_change="rerun")
    screens = (
        lambda: _overview(conn),
        lambda: _master(conn, manage.TABLES["donors"]),
        lambda: _master(conn, manage.TABLES["receivers"]),
        lambda: _master(conn, manage.TABLES["vehicles"]),
        lambda: _accounts(conn, now, me),
        lambda: _food(conn, now),
    )
    for tab, draw in zip(tabs, screens):
        if tab.open:
            with tab:
                if done:
                    st.success(done)
                draw()


def _do(done: str, action, *arguments) -> None:
    """Run a change. A refusal is shown; success redraws the screen with a note."""
    try:
        action(*arguments)
    except ValueError as error:
        st.error(sentence(str(error)))
        return
    st.session_state["admin_done"] = done
    st.rerun()


def _confirmed(sure: bool) -> bool:
    if not sure:
        st.error("Tick the box first")
    return sure


# --- overview ---


def _total(counts, prefix):
    return sum(n for kind, n in counts.items() if kind == prefix or kind.startswith(prefix + ":"))


def _overview(conn):
    st.title("Overview")
    st.text(f"Working on {describe(conn)}")
    counts = manage.overview(conn)
    with st.container(horizontal=True, key="counts"):
        for label, prefix, _ in GROUPS:
            st.metric(label, f"{_total(counts, prefix):,}", border=True)
    with card("breakdown"):
        st.subheader("What is in it")
        rows = []
        for label, prefix, words in GROUPS:
            parts = [
                f"{words.get(kind, kind)} {counts[f'{prefix}:{kind}']:,}"
                for kind in sorted(words)
                if f"{prefix}:{kind}" in counts
            ]
            rows.append({"Data": label, "Total": _total(counts, prefix), "Of which": " · ".join(parts)})
        st.dataframe(
            rows, hide_index=True,
            column_config={
                "Data": st.column_config.TextColumn(width="small"),
                "Total": st.column_config.NumberColumn(width="small"),
                "Of which": st.column_config.TextColumn(width="large"),
            },
        )
    with card("export"):
        st.subheader("Export")
        st.caption("A CSV file for a spreadsheet. Accounts are never exported.")
        with st.container(horizontal=True):
            for table in manage.EXPORTS:
                _DOWNLOAD(
                    key=f"export_{table}",
                    data={
                        "label": f"{table.capitalize()} (CSV)",
                        "text": manage.export_csv(conn, table),
                        "name": f"sur-{table}.csv",
                    },
                )


# --- donors, receivers and vehicles ---


def _choices(conn, field):
    """Stored value -> words, for a field the person picks from a list."""
    if field.kind != "owner":
        return field.choices
    ngos = {r["id"]: r["name"] for r in queries.receivers(conn) if r["type"] == "ngo"}
    return {None: "Shared", **ngos}


def _words(field, value, choices):
    return value if choices is None else choices[value]


def _input(field, start, choices, key, disabled=False):
    """One input for a field, holding `start` (what the row has) or the field's own default."""
    default = field.default if start is None else start
    if field.kind == "text":
        return st.text_input(
            field.label, value=default or "", max_chars=manage.MAX_NAME, key=key, disabled=disabled
        )
    if field.kind == "number":
        coordinate = field.high is not None
        return st.number_input(
            field.label, value=float(default), min_value=field.low, max_value=field.high,
            step=0.0001 if coordinate else 1.0, format="%.5f" if coordinate else "%.1f",
            key=key, disabled=disabled,
        )
    if choices is not None:
        options = list(choices)
        return st.selectbox(
            field.label, options, index=options.index(default), format_func=choices.get,
            key=key, disabled=disabled,
        )
    shown = st.time_input(
        field.label, value=time.fromisoformat(default), step=60, key=key, disabled=disabled
    )
    return f"{shown:%H:%M}"


def _master(conn, table):
    st.title(table.plural.capitalize())
    rows = LISTS[table.name](conn)
    choices = {f.column: _choices(conn, f) for f in table.fields}
    if rows:
        if len(rows) > SHOWN:
            st.caption(f"Showing {SHOWN} of {len(rows)}.")
        st.dataframe(
            [
                {
                    "ID": row["id"],
                    **{
                        f.label: _words(f, row[f.column], choices[f.column])
                        for f in table.fields
                    },
                }
                for row in rows[:SHOWN]
            ],
            hide_index=True, column_config=NAME_WIDTH,
        )
    else:
        st.info(f"No {table.plural} yet.")
    with st.expander(f"Add a {table.noun}"):
        _add(conn, table, choices)
    if rows:
        with st.expander(f"Change or remove a {table.noun}"):
            _change(conn, table, rows, choices)


def _add(conn, table, choices):
    key = f"add_{table.name}"
    with st.form(key):
        values = {
            f.column: _input(f, None, choices[f.column], f"{key}_{f.column}")
            for f in table.fields
        }
        submitted = st.form_submit_button(f"Add {table.noun}", type="primary", key=f"{key}_submit")
    if submitted:
        _do(f"Added a {table.noun}.", manage.add_row, conn, table.name, values)


def _change(conn, table, rows, choices):
    names = {row["id"]: row["name"] for row in rows}
    chosen = st.selectbox(
        f"Which {table.noun}", list(names), format_func=lambda i: f"{i} · {names[i]}",
        key=f"pick_{table.name}",
    )
    current = next(row for row in rows if row["id"] == chosen)
    locked = manage.locked_columns(conn, table.name, chosen)
    key = f"change_{table.name}_{chosen}"
    with st.form(key):
        values = {
            f.column: _input(
                f, current[f.column], choices[f.column], f"{key}_{f.column}", f.column in locked
            )
            for f in table.fields
        }
        saved = st.form_submit_button("Save changes", type="primary", key=f"{key}_submit")
    if locked:
        fixed = ", ".join(f.label for f in table.fields if f.column in locked)
        st.caption(f"Greyed out and fixed for now: {fixed}.")
    if saved:
        _do(f"Saved the {table.noun}.", manage.change_row, conn, table.name, chosen, values)
    st.divider()
    sure = st.checkbox(f"Yes, remove this {table.noun}", key=f"sure_{table.name}_{chosen}")
    if st.button(f"Remove {table.noun}", key=f"remove_{table.name}_{chosen}") and _confirmed(sure):
        _do(f"Removed the {table.noun}.", manage.remove_row, conn, table.name, chosen)


# --- accounts ---


def _status(account, now):
    if account["locked_until"]:
        until = datetime.fromisoformat(account["locked_until"])
        if until > now:
            return f"Locked until {clock(until, now)}"
    return "Active"


def _give_password(action, username, *arguments):
    """Run an action that makes a password, and show it once on the next draw."""
    try:
        password = action(*arguments)
    except ValueError as error:
        st.error(sentence(str(error)))
        return
    st.session_state["admin_password"] = {"username": username, "password": password}
    st.rerun()


def _accounts(conn, now, me):
    st.title("Accounts")
    if shown := st.session_state.pop("admin_password", None):
        st.success(f"New password for {shown['username']}. It is shown only now, so copy it.")
        st.code(shown["password"], language=None)
    listed = manage.accounts(conn)
    if listed:
        st.dataframe(
            [
                {
                    "Username": a["username"], "Role": a["role"].capitalize(),
                    "Acts for": a["party_name"] or "", "Status": _status(a, now),
                }
                for a in listed
            ],
            hide_index=True,
        )
    else:
        st.info("No accounts yet. Make one below, or run: uv run python -m store.auth")
    with st.expander("Make an account"):
        _new_account(conn)
    if listed:
        with st.expander("Change or remove an account"):
            _one_account(conn, [a["username"] for a in listed], me)


def _new_account(conn):
    role = st.selectbox("Role", LOGIN_ROLES, format_func=str.capitalize, key="new_role")
    options = dict(manage.parties(conn, role))
    with st.form("new_account"):
        username = st.text_input("Username", max_chars=30, key="new_username")
        party = None
        if options:
            party = st.selectbox(
                "Acts for", list(options), format_func=lambda i: f"{i} · {options[i]}",
                key=f"new_party_{role}",
            )
        else:
            st.caption(f"A {role} acts for no one.")
        made = st.form_submit_button("Make account", type="primary", key="new_account_submit")
    if made:
        _give_password(
            manage.create_account, username.strip().lower(), conn, username, role, party
        )


def _one_account(conn, usernames, me):
    chosen = st.selectbox("Account", usernames, key="pick_account")
    again, unlock = st.columns(2)
    if again.button("Make a new password", key="reset_password"):
        _give_password(manage.reset_password, chosen, conn, chosen)
    if unlock.button("Unlock", key="unlock_account"):
        _do("Unlocked the account.", manage.unlock_account, conn, chosen)
    st.divider()
    sure = st.checkbox("Yes, remove this account", key=f"sure_account_{chosen}")
    if st.button("Remove account", key="remove_account") and _confirmed(sure):
        _do("Removed the account.", manage.delete_account, conn, chosen, me)


# --- food and matches ---


def _food(conn, now):
    st.title("Food and matches")
    batches = list(reversed(queries.batches(conn)))  # newest first
    matches = queries.all_matches(conn)  # newest first already
    with card("batches"):
        st.subheader("Batches")
        if batches:
            if len(batches) > SHOWN:
                st.caption(f"Showing the newest {SHOWN} of {len(batches)}.")
            st.dataframe(
                [
                    {
                        "ID": b["id"], "Supplier": b["donor_name"],
                        "Food": CATEGORY_LABELS[b["category"]], "For": TIER_LABELS[b["tier"]],
                        "Quantity": quantity(b["quantity_kg"], b["tier"]),
                        "Status": STATUSES[b["status"]][0],
                        "Deliver by": clock(datetime.fromisoformat(b["deadline"]), now),
                    }
                    for b in batches[:SHOWN]
                ],
                hide_index=True, column_config={"Supplier": NAME_WIDTH["Name"]},
            )
        else:
            st.caption("No batches yet.")
        with st.expander("Remove a batch"):
            _remove_batch(conn, batches, matches)
    with card("matches"):
        st.subheader("Offers and deliveries")
        if matches:
            if len(matches) > SHOWN:
                st.caption(f"Showing the newest {SHOWN} of {len(matches)}.")
            st.dataframe(
                [
                    {
                        "ID": m["id"], "Food": CATEGORY_LABELS[m["category"]],
                        "From": m["donor_name"], "To": m["receiver_name"],
                        "Quantity": quantity(
                            m["quantity_kg"], TIER_OF_RECEIVER[m["receiver_type"]]
                        ),
                        "Status": STATUSES[m["status"]][0], "Vehicle": m["vehicle_name"] or "",
                    }
                    for m in matches[:SHOWN]
                ],
                hide_index=True,
                column_config={k: NAME_WIDTH["Name"] for k in ("From", "To", "Vehicle")},
            )
        else:
            st.caption("Nothing offered yet.")
        with st.expander("Drop an offer or delivery"):
            _drop_match(conn, matches)


def _remove_batch(conn, batches, matches):
    if not batches:
        st.caption("There are no batches.")
        return
    labels = {
        b["id"]: f"{b['id']} · {b['donor_name']} · {CATEGORY_LABELS[b['category']]}"
        f" · {STATUSES[b['status']][0]}"
        for b in batches
    }
    chosen = st.selectbox(
        "Which batch", list(labels), format_func=labels.get, key="pick_batch"
    )
    offers = [m for m in matches if m["batch_id"] == chosen]
    st.caption(
        f"{len(offers)} offer{'' if len(offers) == 1 else 's'} or deliver"
        f"{'y' if len(offers) == 1 else 'ies'} go with it."
    )
    if any(m["status"] == "received" for m in offers):
        st.caption("Food from it was received and is in the waste-avoided total, so it stays.")
    sure = st.checkbox("Yes, remove this batch and its offers", key=f"sure_batch_{chosen}")
    if st.button("Remove batch", key="remove_batch") and _confirmed(sure):
        _do("Removed the batch.", manage.remove_batch, conn, chosen)


def _drop_match(conn, matches):
    open_ones = [m for m in matches if m["status"] in ("offered", "accepted")]
    if not open_ones:
        st.caption("There is no open offer or delivery.")
        return
    labels = {
        m["id"]: f"{m['id']} · {m['donor_name']} to {m['receiver_name']}"
        f" · {STATUSES[m['status']][0]}"
        for m in open_ones
    }
    chosen = st.selectbox("Which one", list(labels), format_func=labels.get, key="pick_match")
    st.caption("The food goes back to its batch, and is not offered to the same receiver again.")
    sure = st.checkbox("Yes, drop it", key=f"sure_match_{chosen}")
    if st.button("Drop it", key="drop_match") and _confirmed(sure):
        _do("Dropped the offer or delivery.", manage.drop_match, conn, chosen)
