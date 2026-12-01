"""What an admin manages: donors, receivers and vehicles, accounts, and clean-up of food.

Every refusal is a ValueError worded for the person. None holds a stored name, so a screen can
show it as Markdown safely (store/actions.py works the same way). Table and column names in
SQL come only from TABLES below, never from the person.
"""

import csv
import io
import re
import sqlite3
from dataclasses import dataclass
from math import isclose, isfinite

from store import auth
from store.db import LOGIN_ROLES

MAX_NAME = 100
USERNAME = re.compile(r"[a-z0-9][a-z0-9.-]{2,29}")
CLOCK = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")


@dataclass(frozen=True)
class Field:
    column: str
    label: str
    kind: str  # "text", "number", "choice", "clock" or "owner" (an NGO's id, or None)
    choices: dict | None = None  # a choice: stored value -> words
    low: float | None = None  # a number's smallest and largest value
    high: float | None = None
    positive: bool = False  # a number that must be more than zero
    default: object = None  # what a new row starts with
    lock: str | None = None  # "always": fixed once made. "planned": fixed while a delivery is planned


@dataclass(frozen=True)
class Table:
    name: str
    noun: str
    plural: str
    fields: tuple[Field, ...]
    # (table, column, one, many): what can hold a reference to a row, and so keeps it from going
    used_by: tuple[tuple[str, str, str, str], ...]


def _place(prefix: str = "") -> tuple[Field, Field]:
    return (
        Field(f"{prefix}lat", f"{'Start latitude' if prefix else 'Latitude'}", "number",
              low=-90.0, high=90.0, default=12.97),
        Field(f"{prefix}lon", f"{'Start longitude' if prefix else 'Longitude'}", "number",
              low=-180.0, high=180.0, default=77.59),
    )


NAME = Field("name", "Name", "text")
RECEIVER_TYPES = {
    "ngo": "NGO",
    "animal_shelter": "Animal shelter",
    "compost_unit": "Compost or bio-gas unit",
}
DIETS = {"veg_only": "Veg only", "any": "Veg and non-veg"}

TABLES = {
    "donors": Table(
        "donors", "donor", "donors", (NAME, *_place()),
        (("batches", "donor_id", "batch", "batches"),),
    ),
    "receivers": Table(
        "receivers", "receiver", "receivers",
        (
            NAME,
            Field("type", "Type", "choice", RECEIVER_TYPES, default="ngo", lock="always"),
            *_place(),
            Field("capacity_kg", "Capacity (kg)", "number", low=0.0, positive=True, default=100.0),
            Field("opens", "Opens", "clock", default="08:00"),
            Field("closes", "Closes", "clock", default="20:00"),
            Field("accepts_diet", "Diet accepted", "choice", DIETS, default="any"),
        ),
        (
            ("matches", "receiver_id", "offer or delivery", "offers and deliveries"),
            ("vehicles", "receiver_id", "vehicle", "vehicles"),
        ),
    ),
    "vehicles": Table(
        "vehicles", "vehicle", "vehicles",
        (
            NAME,
            Field("capacity_kg", "Capacity (kg)", "number", low=0.0, positive=True,
                  default=100.0, lock="planned"),
            Field("insulated", "Insulated", "choice", {1: "Yes", 0: "No"}, default=1,
                  lock="planned"),
            Field("use", "Use", "choice", {"food": "Food", "waste": "Waste and compost"},
                  default="food", lock="always"),
            Field("receiver_id", "NGO", "owner", lock="planned"),
            *_place("start_"),
        ),
        (("matches", "vehicle_id", "delivery", "deliveries"),),
    ),
}
ACCOUNT_ROLE = {"donors": "supplier", "receivers": "receiver", "vehicles": "driver"}

PROBLEMS = {  # a broken rule in the table (store/db.py) -> words
    "named": "the name cannot be empty",
    "valid_lat": "latitude must be between -90 and 90",
    "valid_lon": "longitude must be between -180 and 180",
    "positive_capacity": "capacity must be more than zero",
    "valid_opens": "the opening time must look like 08:30",
    "valid_closes": "the closing time must look like 20:00",
    "opens_before_closes": "the opening time must be before the closing time",
    "only_ngos_limit_diet": "only NGOs can limit the diet",
    "only_food_vehicles_belong": "only a food vehicle can belong to an NGO",
}
EXPORTS = ("donors", "receivers", "vehicles", "batches", "matches")  # never users: hashes


def _table(name: str) -> Table:
    if name not in TABLES:
        raise ValueError("unknown table")
    return TABLES[name]


def _clean(field: Field, value):
    label = field.label
    if field.kind == "text":
        text = str(value if value is not None else "").strip()
        if not text:
            raise ValueError(f"{label} cannot be empty")
        if len(text) > MAX_NAME:
            raise ValueError(f"{label} can be at most {MAX_NAME} characters")
        return text
    if field.kind == "number":
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be a number") from None
        if not isfinite(number):
            raise ValueError(f"{label} must be a number")
        if field.positive and number <= 0:
            raise ValueError(f"{label} must be more than zero")
        if field.high is not None and not field.low <= number <= field.high:
            raise ValueError(f"{label} must be between {field.low:g} and {field.high:g}")
        return number
    if field.kind == "owner":
        if value is not None and type(value) is not int:
            raise ValueError("Choose an NGO, or Shared")
        return value
    if field.kind == "choice":
        if value not in field.choices:
            raise ValueError(f"Choose a value for {label.lower()}")
        return value
    if not CLOCK.fullmatch(str(value)):
        raise ValueError(f"{label} must look like 08:30")
    return str(value)


def _check_owner(conn, row: dict) -> None:
    """A vehicle that belongs to someone belongs to an NGO, and carries food."""
    if row.get("receiver_id") is None:
        return
    ngo = conn.execute(
        "SELECT 1 FROM receivers WHERE id = ? AND type = 'ngo'", (row["receiver_id"],)
    ).fetchone()
    if ngo is None:
        raise ValueError("Choose an NGO, or Shared")
    if row["use"] != "food":
        raise ValueError("Only a food vehicle can belong to an NGO")


def _problem(error: sqlite3.IntegrityError) -> str:
    text = str(error).lower()
    return next((words for rule, words in PROBLEMS.items() if rule in text), "that is not allowed")


def _same(old, new) -> bool:
    if isinstance(new, float):
        return isclose(float(old), new, abs_tol=1e-9)
    return old == new


def locked_columns(conn, table: str, row_id: int) -> set[str]:
    """The columns of a row that cannot change now."""
    spec = _table(table)
    planned = table == "vehicles" and conn.execute(
        "SELECT COUNT(*) FROM matches WHERE vehicle_id = ? AND status = 'accepted'", (row_id,)
    ).fetchone()[0] > 0
    return {
        f.column for f in spec.fields if f.lock == "always" or (f.lock == "planned" and planned)
    }


def add_row(conn, table: str, values: dict) -> int:
    """Add a donor, receiver or vehicle and return its id."""
    spec = _table(table)
    cleaned = {f.column: _clean(f, values.get(f.column)) for f in spec.fields}
    _check_owner(conn, cleaned)
    marks = ", ".join("?" for _ in cleaned)
    try:
        with conn:
            [row_id] = conn.execute(
                f"INSERT INTO {spec.name} ({', '.join(cleaned)}) VALUES ({marks}) RETURNING id",
                list(cleaned.values()),
            ).fetchone()
    except sqlite3.IntegrityError as error:
        raise ValueError(_problem(error)) from None
    return row_id


def change_row(conn, table: str, row_id: int, values: dict) -> None:
    """Change a row. What would break a delivery in progress is refused."""
    spec = _table(table)
    current = conn.execute(f"SELECT * FROM {spec.name} WHERE id = ?", (row_id,)).fetchone()
    if current is None:
        raise ValueError(f"no such {spec.noun}")
    cleaned = {f.column: _clean(f, values.get(f.column)) for f in spec.fields}
    locked = locked_columns(conn, table, row_id)
    for field in spec.fields:
        if field.column in locked and not _same(current[field.column], cleaned[field.column]):
            if field.lock == "always":
                raise ValueError(
                    f"{field.label} cannot be changed once the {spec.noun} is made. "
                    f"Add a new {spec.noun} instead"
                )
            raise ValueError(
                f"{field.label} cannot change while a delivery is planned for this {spec.noun}"
            )
    _check_owner(conn, cleaned)
    sets = ", ".join(f"{column} = ?" for column in cleaned)
    try:
        with conn:
            conn.execute(
                f"UPDATE {spec.name} SET {sets} WHERE id = ?", [*cleaned.values(), row_id]
            )
    except sqlite3.IntegrityError as error:
        raise ValueError(_problem(error)) from None


def remove_row(conn, table: str, row_id: int) -> None:
    """Remove a row nothing else refers to. A row with history stays: it has no active flag."""
    spec = _table(table)
    if conn.execute(f"SELECT 1 FROM {spec.name} WHERE id = ?", (row_id,)).fetchone() is None:
        raise ValueError(f"no such {spec.noun}")
    for used, column, one, many in spec.used_by:
        [count] = conn.execute(
            f"SELECT COUNT(*) FROM {used} WHERE {column} = ?", (row_id,)
        ).fetchone()
        if count:
            raise ValueError(
                f"This {spec.noun} is part of {count} {one if count == 1 else many}, "
                "so it cannot be removed"
            )
    acting = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role = ? AND party_id = ?",
        (ACCOUNT_ROLE[table], row_id),
    ).fetchone()[0]
    if acting:
        raise ValueError(f"An account acts for this {spec.noun}. Remove the account first")
    with conn:
        if table == "vehicles":  # only its last known position, which is not history
            conn.execute("DELETE FROM vehicle_positions WHERE vehicle_id = ?", (row_id,))
        conn.execute(f"DELETE FROM {spec.name} WHERE id = ?", (row_id,))


def remove_batch(conn, batch_id: int) -> int:
    """Remove a batch and its offers, and return how many offers went with it.

    Food a receiver confirmed is in the waste-avoided total, so that batch stays.
    """
    with conn:
        if conn.execute("SELECT 1 FROM batches WHERE id = ?", (batch_id,)).fetchone() is None:
            raise ValueError("no such batch")
        [received] = conn.execute(
            "SELECT COUNT(*) FROM matches WHERE batch_id = ? AND status = 'received'",
            (batch_id,),
        ).fetchone()
        if received:
            raise ValueError(
                "Food from this batch was received and is in the waste-avoided total, "
                "so the batch stays"
            )
        removed = conn.execute("DELETE FROM matches WHERE batch_id = ?", (batch_id,)).rowcount
        conn.execute("DELETE FROM batches WHERE id = ?", (batch_id,))
    return removed


def drop_match(conn, match_id: int) -> None:
    """Cancel an offer or a delivery that has not happened. The food goes back to its batch."""
    with conn:
        row = conn.execute(
            "SELECT status, picked_up_at FROM matches WHERE id = ?", (match_id,)
        ).fetchone()
        if row is None:
            raise ValueError("no such offer or delivery")
        if row["status"] not in ("offered", "accepted"):
            raise ValueError("Only an offer or an accepted delivery can be dropped")
        if row["picked_up_at"]:
            raise ValueError("The food is already on the van, so the delivery cannot be dropped")
        conn.execute("UPDATE matches SET status = 'dropped' WHERE id = ?", (match_id,))


# --- accounts ---


def accounts(conn) -> list[dict]:
    """Every account, with the name of what it acts for, in role order."""
    rows = conn.execute(
        "SELECT u.username, u.role, u.party_id, u.locked_until,"
        " COALESCE(d.name, r.name, v.name) AS party_name FROM users u"
        " LEFT JOIN donors d ON u.role = 'supplier' AND d.id = u.party_id"
        " LEFT JOIN receivers r ON u.role = 'receiver' AND r.id = u.party_id"
        " LEFT JOIN vehicles v ON u.role = 'driver' AND v.id = u.party_id"
    ).fetchall()
    found = [dict(row) for row in rows]
    return sorted(found, key=lambda a: (LOGIN_ROLES.index(a["role"]), a["username"]))


def parties(conn, role: str) -> list[tuple[int, str]]:
    """The (id, name) pairs a role's accounts can act for; none for a role that acts for no one."""
    table = auth.PARTY_TABLE.get(role)
    if not table:
        return []
    return [(row[0], row[1]) for row in conn.execute(f"SELECT id, name FROM {table} ORDER BY id")]


def create_account(conn, username: str, role: str, party_id: int | None = None) -> str:
    """Make an account and return its password, which is not kept anywhere."""
    name = username.strip().lower()
    if not USERNAME.fullmatch(name):
        raise ValueError(
            "A username has 3 to 30 letters, digits, dots or dashes, "
            "and starts with a letter or digit"
        )
    if role not in LOGIN_ROLES:
        raise ValueError("Choose a role")
    table = auth.PARTY_TABLE.get(role)
    if table:
        found = conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (party_id,)).fetchone()
        if found is None:
            raise ValueError("Choose who the account acts for")
    else:
        party_id = None
    password = auth.new_password()
    try:
        with conn:
            conn.execute(
                "INSERT INTO users (username, role, party_id, password_hash) VALUES (?, ?, ?, ?)",
                (name, role, party_id, auth.hash_password(password)),
            )
    except sqlite3.IntegrityError:
        raise ValueError("That username is taken") from None
    return password


def reset_password(conn, username: str) -> str:
    """Give an account a new password, and open it if it was locked."""
    password = auth.new_password()
    with conn:
        changed = conn.execute(
            "UPDATE users SET password_hash = ?, failed_logins = 0, locked_until = NULL"
            " WHERE username = ?",
            (auth.hash_password(password), username),
        ).rowcount
    if not changed:
        raise ValueError("no such account")
    return password


def unlock_account(conn, username: str) -> None:
    with conn:
        changed = conn.execute(
            "UPDATE users SET failed_logins = 0, locked_until = NULL WHERE username = ?",
            (username,),
        ).rowcount
    if not changed:
        raise ValueError("no such account")


def delete_account(conn, username: str, me: str | None) -> None:
    """Remove an account, but not your own, and never the last admin."""
    with conn:
        row = conn.execute("SELECT role FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            raise ValueError("no such account")
        if username == me:
            raise ValueError("You cannot remove the account you are signed in with")
        admins = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0]
        if row["role"] == "admin" and admins <= 1:
            raise ValueError("Keep at least one admin account")
        conn.execute("DELETE FROM users WHERE username = ?", (username,))


# --- what is in the database ---


def overview(conn) -> dict[str, int]:
    """Counts by kind: donors, receivers:ngo, vehicles:food, batches:open, matches:accepted, ..."""
    rows = conn.execute(
        "SELECT 'donors' AS kind, COUNT(*) AS n FROM donors"
        " UNION ALL SELECT 'receivers:' || type, COUNT(*) FROM receivers GROUP BY type"
        " UNION ALL SELECT 'vehicles:' || use, COUNT(*) FROM vehicles GROUP BY use"
        " UNION ALL SELECT 'batches:' || status, COUNT(*) FROM batches GROUP BY status"
        " UNION ALL SELECT 'matches:' || status, COUNT(*) FROM matches GROUP BY status"
        " UNION ALL SELECT 'accounts:' || role, COUNT(*) FROM users GROUP BY role"
    ).fetchall()
    return {row["kind"]: row["n"] for row in rows}


def _safe_cell(value):
    """A text that starts like a spreadsheet formula is made plain text, so a sheet never runs it."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def export_csv(conn, table: str) -> str:
    if table not in EXPORTS:
        raise ValueError("unknown table")
    cursor = conn.execute(f"SELECT * FROM {table} ORDER BY id")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([column[0] for column in cursor.description])
    for row in cursor.fetchall():
        writer.writerow([_safe_cell(value) for value in row])
    return out.getvalue()
