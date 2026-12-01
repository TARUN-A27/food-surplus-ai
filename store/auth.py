"""Logins for the hosted demo: hashed passwords, a lockout, and two demo accounts per role.

The hosted app turns logins on with FOOD_AUTH=on (see app.py). Create the demo accounts, after
loading the sample data, with: uv run python -m store.auth
"""

import hashlib
import hmac
import os
import secrets
from contextlib import closing
from datetime import datetime, timedelta
from math import ceil
from pathlib import Path

from intake.units import IST
from store.db import DATA_DIR, LOGIN_ROLES, open_database

MAX_TRIES = 5  # wrong passwords in a row before the account waits
LOCK_MINUTES = 5
MAX_PASSWORD = 200
SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}  # 16 MiB and about 50 ms a try
# Letters that cannot be mistaken for each other, so a password can be read off a phone.
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
LOGINS_FILE = Path(__file__).resolve().parent.parent / "demo-logins.txt"  # git ignores it
PARTY_TABLE = {"supplier": "donors", "receiver": "receivers", "driver": "vehicles"}
WRONG = "Wrong username or password."


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return f"scrypt${salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, **SCRYPT).hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        kind, salt, digest = stored.split("$")
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
        return kind == "scrypt" and hmac.compare_digest(actual, bytes.fromhex(digest))
    except ValueError:
        return False


# A wrong username takes as long as a wrong password, so timing does not name real accounts.
_DUMMY = hash_password("no such account")


def find(conn, username: str) -> dict | None:
    """The account's role and what it acts for, or None."""
    row = conn.execute(
        "SELECT username, role, party_id FROM users WHERE username = ?", (username,)
    ).fetchone()
    if row is None:
        return None
    table = PARTY_TABLE.get(row["role"])
    shown = row["role"].capitalize()  # a coordinator or admin acts for no one
    if table:
        # table comes from PARTY_TABLE above, never from the person.
        party = conn.execute(f"SELECT name FROM {table} WHERE id = ?", (row["party_id"],))
        shown = (party.fetchone() or [row["username"]])[0]
    return {**dict(row), "display": shown}


def log_in(conn, username: str, password: str, now: datetime) -> dict:
    """The account behind a right username and password; otherwise a ValueError to show."""
    now = now.astimezone(IST)
    name, password = username.strip().lower(), password.strip()
    if not name or not password:
        raise ValueError("Enter a username and a password.")
    row = conn.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()
    if row and row["locked_until"]:
        until = datetime.fromisoformat(row["locked_until"])
        if until > now:
            minutes = ceil((until - now).total_seconds() / 60)
            raise ValueError(f"Too many wrong tries. Try again in {minutes} min.")
    good = len(password) <= MAX_PASSWORD and verify_password(
        password, row["password_hash"] if row else _DUMMY
    )
    if not (row and good):
        if row:
            with conn:
                conn.execute(
                    "UPDATE users SET"
                    " failed_logins = CASE WHEN failed_logins + 1 >= ? THEN 0"
                    "   ELSE failed_logins + 1 END,"
                    " locked_until = CASE WHEN failed_logins + 1 >= ? THEN ?"
                    "   ELSE locked_until END"
                    " WHERE id = ?",
                    (MAX_TRIES, MAX_TRIES,
                     (now + timedelta(minutes=LOCK_MINUTES)).isoformat(), row["id"]),
                )
        raise ValueError(WRONG)
    with conn:
        conn.execute(
            "UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = ?", (row["id"],)
        )
    return find(conn, name)


def new_password() -> str:
    return "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3))


def create_demo_users(conn) -> list[dict]:
    """Replace every account with two per role, and return them with their new passwords.

    Suppliers act for the first two donors, receivers for the first two receivers and drivers
    for the first two food vehicles, NGOs' own ones first. Coordinators and admins act for
    no one.
    """
    parties = {
        "supplier": [r[0] for r in conn.execute("SELECT id FROM donors ORDER BY id LIMIT 2")],
        "receiver": [r[0] for r in conn.execute("SELECT id FROM receivers ORDER BY id LIMIT 2")],
        "driver": [
            r[0] for r in conn.execute(
                "SELECT id FROM vehicles WHERE use = 'food'"
                " ORDER BY receiver_id IS NULL, id LIMIT 2"  # NGOs' own drivers first
            )
        ],
        "coordinator": [None, None],
        "admin": [None, None],
    }
    made = []
    with conn:
        conn.execute("DELETE FROM users")
        for role in LOGIN_ROLES:
            if len(parties[role]) < 2:
                raise ValueError(f"load the sample data first: fewer than 2 for {role}")
            for number, party in enumerate(parties[role], start=1):
                username, password = f"{role}{number}", new_password()
                conn.execute(
                    "INSERT INTO users (username, role, party_id, password_hash)"
                    " VALUES (?, ?, ?, ?)",
                    (username, role, party, hash_password(password)),
                )
                made.append({**find(conn, username), "password": password})
    return made


def describe(accounts: list[dict], where: str) -> str:
    lines = [
        "sur+ demo logins (synthetic data). Keep this file private: git ignores it.",
        f"Made {datetime.now(IST):%d %b %Y %H:%M} for {where}. Rebuilding the database or running",
        "python -m store.auth again replaces every account with new passwords.",
        "",
        f"{'Role':<13}{'Username':<14}{'Password':<16}Acts for",
    ]
    lines += [
        f"{a['role'].capitalize():<13}{a['username']:<14}{a['password']:<16}{a['display']}"
        for a in accounts
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """Make the demo accounts in FOOD_DB (or data/app.db) and save them to demo-logins.txt."""
    target = os.environ.get("FOOD_DB") or DATA_DIR / "app.db"
    with closing(open_database(target, datetime.now(IST))) as conn:
        accounts = create_demo_users(conn)
    where = "the Supabase database" if str(target).startswith("postgres") else str(target)
    LOGINS_FILE.write_text(describe(accounts, where), encoding="utf-8", newline="\n")
    print(f"Made {len(accounts)} demo logins. Saved to {LOGINS_FILE.name} (git ignores it).")


if __name__ == "__main__":
    main()
