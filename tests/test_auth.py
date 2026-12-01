import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from intake.units import IST
from store import auth
from store.db import seed, connect

DATA = Path(__file__).resolve().parent.parent / "data"
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=IST)


@pytest.fixture
def conn():
    conn = connect(":memory:")
    seed(conn, DATA, NOW)
    return conn


@pytest.fixture
def accounts(conn):
    return {a["username"]: a for a in auth.create_demo_users(conn)}


def test_a_password_checks_against_its_hash_and_nothing_else():
    stored = auth.hash_password("abcd-efgh-jkmn")
    assert auth.verify_password("abcd-efgh-jkmn", stored)
    assert not auth.verify_password("abcd-efgh-jkmm", stored)
    assert not auth.verify_password("", stored)


def test_two_hashes_of_one_password_differ_and_hide_it():
    first, second = auth.hash_password("same-pass"), auth.hash_password("same-pass")
    assert first != second
    assert "same-pass" not in first
    assert first.startswith("scrypt$")


@pytest.mark.parametrize("stored", ["", "plain", "scrypt$zz$zz", "md5$00$00", "scrypt$00"])
def test_a_stored_value_that_is_not_a_hash_never_matches(stored):
    assert not auth.verify_password("anything", stored)


def test_there_are_two_demo_accounts_for_each_role(accounts):
    assert sorted(accounts) == [
        "admin1", "admin2", "coordinator1", "coordinator2", "driver1", "driver2",
        "receiver1", "receiver2", "supplier1", "supplier2",
    ]
    assert {a["role"] for a in accounts.values()} == set(auth.LOGIN_ROLES)


def test_each_account_acts_for_a_different_party_of_its_role(accounts):
    assert accounts["supplier1"]["party_id"] != accounts["supplier2"]["party_id"]
    assert accounts["supplier1"]["display"].startswith("Sample ")
    assert accounts["coordinator1"]["party_id"] is None
    assert accounts["coordinator1"]["display"] == "Coordinator"
    assert accounts["admin1"]["party_id"] is None
    assert accounts["admin1"]["display"] == "Admin"
    assert accounts["driver1"]["display"].startswith("Sample Van")


def test_demo_passwords_are_readable_and_all_different(accounts):
    passwords = [a["password"] for a in accounts.values()]
    assert len(set(passwords)) == 10
    assert all(re.fullmatch(r"[a-z2-9]{4}(-[a-z2-9]{4}){2}", p) for p in passwords)
    assert not set("ilo01") & set("".join(passwords))


def test_only_hashes_are_stored(conn, accounts):
    stored = " ".join(r[0] for r in conn.execute("SELECT password_hash FROM users"))
    assert not any(a["password"] in stored for a in accounts.values())


def test_making_the_accounts_again_replaces_them_with_new_passwords(conn, accounts):
    again = {a["username"]: a for a in auth.create_demo_users(conn)}
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 10
    assert again["supplier1"]["password"] != accounts["supplier1"]["password"]
    with pytest.raises(ValueError):
        auth.log_in(conn, "supplier1", accounts["supplier1"]["password"], NOW)


def test_the_right_password_logs_in_and_the_name_is_not_case_sensitive(conn, accounts):
    me = auth.log_in(conn, "  Supplier1 ", accounts["supplier1"]["password"] + " ", NOW)
    assert (me["username"], me["role"]) == ("supplier1", "supplier")
    assert me["party_id"] == accounts["supplier1"]["party_id"]


def test_one_accounts_password_does_not_open_another(conn, accounts):
    with pytest.raises(ValueError, match=auth.WRONG):
        auth.log_in(conn, "supplier2", accounts["supplier1"]["password"], NOW)


def test_a_wrong_name_and_a_wrong_password_give_the_same_answer(conn, accounts):
    messages = set()
    for name, password in (("nobody", "x-y-z"), ("supplier1", "wrong-pass")):
        with pytest.raises(ValueError) as refused:
            auth.log_in(conn, name, password, NOW)
        messages.add(str(refused.value))
    assert messages == {auth.WRONG}


@pytest.mark.parametrize("name, password", [("", "abc"), ("supplier1", ""), ("  ", "  ")])
def test_an_empty_name_or_password_asks_for_both(conn, accounts, name, password):
    with pytest.raises(ValueError, match="Enter a username and a password"):
        auth.log_in(conn, name, password, NOW)


def test_a_huge_password_is_refused_without_hashing_it(conn, accounts):
    with pytest.raises(ValueError, match=auth.WRONG):
        auth.log_in(conn, "supplier1", "a" * 100_000, NOW)


def fail(conn, times, now=NOW):
    for _ in range(times):
        with pytest.raises(ValueError, match=auth.WRONG):
            auth.log_in(conn, "driver1", "wrong-pass", now)


def test_five_wrong_tries_lock_the_account_even_for_the_right_password(conn, accounts):
    fail(conn, auth.MAX_TRIES)
    with pytest.raises(ValueError, match=r"Too many wrong tries. Try again in 5 min."):
        auth.log_in(conn, "driver1", accounts["driver1"]["password"], NOW)


def test_the_lock_names_the_minutes_left_and_ends(conn, accounts):
    fail(conn, auth.MAX_TRIES)
    with pytest.raises(ValueError, match="in 2 min"):
        auth.log_in(conn, "driver1", accounts["driver1"]["password"], NOW + timedelta(minutes=3))
    later = NOW + timedelta(minutes=auth.LOCK_MINUTES, seconds=1)
    assert auth.log_in(conn, "driver1", accounts["driver1"]["password"], later)["role"] == "driver"


def test_four_wrong_tries_do_not_lock_and_a_good_login_clears_them(conn, accounts):
    fail(conn, auth.MAX_TRIES - 1)
    auth.log_in(conn, "driver1", accounts["driver1"]["password"], NOW)
    fail(conn, auth.MAX_TRIES - 1)  # the count started again, so this is still allowed
    assert auth.log_in(conn, "driver1", accounts["driver1"]["password"], NOW)


def test_one_locked_account_does_not_lock_the_others(conn, accounts):
    fail(conn, auth.MAX_TRIES)
    assert auth.log_in(conn, "driver2", accounts["driver2"]["password"], NOW)["role"] == "driver"


def test_a_wrong_name_locks_nothing(conn, accounts):
    for _ in range(auth.MAX_TRIES + 2):
        with pytest.raises(ValueError, match=auth.WRONG):
            auth.log_in(conn, "nobody", "x-y-z", NOW)
    assert conn.execute("SELECT COUNT(*) FROM users WHERE locked_until IS NOT NULL").fetchone()[0] == 0


def test_find_gives_nothing_for_an_unknown_name(conn, accounts):
    assert auth.find(conn, "nobody") is None


def test_the_table_refuses_a_coordinator_with_a_party_and_others_without(conn):
    for role, party in (("coordinator", 1), ("admin", 1), ("supplier", None), ("manager", 1)):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO users (username, role, party_id, password_hash) VALUES ('x', ?, ?, 'h')",
                (role, party),
            )


def test_two_accounts_cannot_share_a_name(conn, accounts):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO users (username, role, party_id, password_hash)"
            " VALUES ('supplier1', 'coordinator', NULL, 'h')"
        )


def test_the_accounts_need_the_sample_data_first():
    empty = connect(":memory:")
    from store.db import create_schema
    create_schema(empty)
    with pytest.raises(ValueError, match="load the sample data first"):
        auth.create_demo_users(empty)


def test_the_saved_file_lists_every_login_and_is_not_tracked(accounts):
    text = auth.describe(list(accounts.values()), "a test")
    for account in accounts.values():
        assert account["username"] in text and account["password"] in text
    ignored = (Path(__file__).resolve().parent.parent / ".gitignore").read_text()
    assert auth.LOGINS_FILE.name in ignored.splitlines()


def test_demo_drivers_drive_vans_that_belong_to_ngos(conn, accounts):
    for name in ("driver1", "driver2"):
        [owner] = conn.execute(
            "SELECT receiver_id FROM vehicles WHERE id = ?", (accounts[name]["party_id"],)
        ).fetchone()
        assert owner is not None
