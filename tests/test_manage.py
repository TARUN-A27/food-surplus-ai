import csv
import io
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from intake.units import IST
from match.runs import open_batches
from store import auth, manage
from store.db import connect, seed

DATA = Path(__file__).resolve().parent.parent / "data"
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=IST)
LATER = (NOW + timedelta(hours=3)).isoformat()


@pytest.fixture
def conn():
    conn = connect(":memory:")
    seed(conn, DATA, NOW)
    return conn


def count(conn, table, where="1 = 1"):
    return conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()[0]


def make_batch(conn, donor=1, kg=10):
    batch = conn.execute(
        "INSERT INTO batches (donor_id, tier, category, diet, quantity_kg, cooked_at, storage,"
        " feed_check, deadline) VALUES (?, 'people', 'bread', 'veg', ?, ?, 'room', 0, ?)"
        " RETURNING id",
        (donor, kg, NOW.isoformat(), LATER),
    ).fetchone()[0]
    conn.commit()  # a refusal rolls back what is pending, so the setup must not be pending
    return batch


def make_match(conn, status="offered", batch=None, receiver=1, vehicle=None, picked_up=None):
    batch = batch or make_batch(conn)
    match = conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, offered_at, vehicle_id,"
        " pickup_at, deliver_at, picked_up_at) VALUES (?, ?, 4, ?, ?, ?, ?, ?, ?) RETURNING id",
        (batch, receiver, status, NOW.isoformat(), vehicle,
         NOW.isoformat() if vehicle else None, LATER if vehicle else None, picked_up),
    ).fetchone()[0]
    conn.commit()
    return match


DONOR = {"name": "Sample Donor 99", "lat": 12.9, "lon": 77.5}
RECEIVER = {
    "name": "Sample Shelter 99", "type": "ngo", "lat": 12.9, "lon": 77.5, "capacity_kg": 80,
    "opens": "08:00", "closes": "20:00", "accepts_diet": "veg_only",
}
VEHICLE = {
    "name": "Sample Van 99", "capacity_kg": 150, "insulated": 1, "use": "food",
    "start_lat": 12.9, "start_lon": 77.5,
}
NEW = {"donors": DONOR, "receivers": RECEIVER, "vehicles": VEHICLE}


# --- donors, receivers and vehicles ---


@pytest.mark.parametrize("table", list(NEW))
def test_a_row_is_added_with_the_next_id_and_is_there_to_read(conn, table):
    before = count(conn, table)
    row_id = manage.add_row(conn, table, NEW[table])

    assert count(conn, table) == before + 1
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    assert row["name"] == NEW[table]["name"]
    assert all(row[key] == value for key, value in NEW[table].items())


def test_a_name_is_trimmed(conn):
    row_id = manage.add_row(conn, "donors", {**DONOR, "name": "  Kitchen  "})
    assert conn.execute("SELECT name FROM donors WHERE id = ?", (row_id,)).fetchone()[0] == "Kitchen"


@pytest.mark.parametrize(
    "table, change, words",
    [
        ("donors", {"name": ""}, "Name cannot be empty"),
        ("donors", {"name": "   "}, "Name cannot be empty"),
        ("donors", {"name": "x" * 101}, "at most 100 characters"),
        ("donors", {"lat": 91}, "Latitude must be between -90 and 90"),
        ("donors", {"lon": -181}, "Longitude must be between -180 and 180"),
        ("donors", {"lat": float("nan")}, "Latitude must be a number"),
        ("donors", {"lat": "north"}, "Latitude must be a number"),
        ("donors", {"lon": None}, "Longitude must be a number"),
        ("receivers", {"capacity_kg": 0}, "Capacity (kg) must be more than zero"),
        ("receivers", {"capacity_kg": -5}, "Capacity (kg) must be more than zero"),
        ("receivers", {"opens": "8:00"}, "Opens must look like 08:30"),
        ("receivers", {"closes": "24:00"}, "Closes must look like 08:30"),
        ("receivers", {"type": "shop"}, "Choose a value for type"),
        ("receivers", {"opens": "21:00"}, "the opening time must be before the closing time"),
        ("receivers", {"type": "animal_shelter", "accepts_diet": "veg_only"},
         "only NGOs can limit the diet"),
        ("vehicles", {"use": "boat"}, "Choose a value for use"),
        ("vehicles", {"insulated": 2}, "Choose a value for insulated"),
        ("vehicles", {"start_lat": 200}, "Start latitude must be between -90 and 90"),
    ],
)
def test_a_row_that_breaks_a_rule_is_refused_in_words_and_not_added(conn, table, change, words):
    before = count(conn, table)
    with pytest.raises(ValueError) as refused:
        manage.add_row(conn, table, {**NEW[table], **change})
    assert words.lower() in str(refused.value).lower()
    assert count(conn, table) == before


def test_an_unknown_table_is_refused_before_any_sql(conn):
    for action in (
        lambda: manage.add_row(conn, "users", {}),
        lambda: manage.change_row(conn, "batches", 1, {}),
        lambda: manage.remove_row(conn, "matches; DROP TABLE donors", 1),
        lambda: manage.locked_columns(conn, "nope", 1),
    ):
        with pytest.raises(ValueError, match="unknown table"):
            action()
    assert count(conn, "donors") == 30


def test_a_row_is_changed_and_the_others_are_not(conn):
    before = [tuple(r) for r in conn.execute("SELECT * FROM donors WHERE id <> 1 ORDER BY id")]
    manage.change_row(conn, "donors", 1, {"name": "Renamed", "lat": 13.0, "lon": 77.7})

    row = conn.execute("SELECT * FROM donors WHERE id = 1").fetchone()
    assert (row["name"], row["lat"], row["lon"]) == ("Renamed", 13.0, 77.7)
    assert before == [tuple(r) for r in conn.execute("SELECT * FROM donors WHERE id <> 1 ORDER BY id")]


def test_changing_a_row_that_does_not_exist_is_refused(conn):
    with pytest.raises(ValueError, match="no such donor"):
        manage.change_row(conn, "donors", 999, DONOR)


def test_a_change_that_breaks_a_rule_is_refused_and_the_row_is_unchanged(conn):
    row_id = manage.add_row(conn, "receivers", RECEIVER)
    with pytest.raises(ValueError, match="opening time must be before"):
        manage.change_row(conn, "receivers", row_id, {**RECEIVER, "opens": "21:00"})
    assert conn.execute("SELECT opens FROM receivers WHERE id = ?", (row_id,)).fetchone()[0] == "08:00"


def test_what_a_receiver_is_cannot_change_but_the_same_value_may_be_sent_again(conn):
    row_id = manage.add_row(conn, "receivers", RECEIVER)
    manage.change_row(conn, "receivers", row_id, {**RECEIVER, "name": "Renamed"})  # type as it was
    with pytest.raises(ValueError, match="Type cannot be changed once the receiver is made"):
        manage.change_row(conn, "receivers", row_id, {**RECEIVER, "type": "compost_unit",
                                                     "accepts_diet": "any"})
    assert manage.locked_columns(conn, "receivers", row_id) == {"type"}


def test_a_vehicles_use_is_fixed_but_its_capacity_is_free_until_a_delivery_is_planned(conn):
    row_id = manage.add_row(conn, "vehicles", VEHICLE)
    assert manage.locked_columns(conn, "vehicles", row_id) == {"use"}
    manage.change_row(conn, "vehicles", row_id, {**VEHICLE, "capacity_kg": 90, "insulated": 0})

    make_match(conn, "accepted", vehicle=row_id)
    assert manage.locked_columns(conn, "vehicles", row_id) == {
        "use", "capacity_kg", "insulated", "receiver_id",
    }
    with pytest.raises(ValueError, match="Capacity .* cannot change while a delivery is planned"):
        manage.change_row(conn, "vehicles", row_id, {**VEHICLE, "capacity_kg": 50, "insulated": 0})
    with pytest.raises(ValueError, match="Insulated cannot change while a delivery is planned"):
        manage.change_row(conn, "vehicles", row_id, {**VEHICLE, "capacity_kg": 90, "insulated": 1})
    # The name and the start place do not touch a planned delivery.
    manage.change_row(
        conn, "vehicles", row_id,
        {**VEHICLE, "capacity_kg": 90, "insulated": 0, "name": "Renamed", "start_lat": 13.0},
    )
    assert conn.execute("SELECT name FROM vehicles WHERE id = ?", (row_id,)).fetchone()[0] == "Renamed"


def test_a_finished_delivery_does_not_lock_its_vehicle(conn):
    row_id = manage.add_row(conn, "vehicles", VEHICLE)
    make_match(conn, "received", vehicle=row_id)
    assert manage.locked_columns(conn, "vehicles", row_id) == {"use"}


def test_an_unused_row_is_removed(conn):
    for table in NEW:
        row_id = manage.add_row(conn, table, NEW[table])
        manage.remove_row(conn, table, row_id)
        assert count(conn, table, f"id = {row_id}") == 0


def test_a_vehicle_goes_with_its_last_known_position(conn):
    from store import actions

    row_id = manage.add_row(conn, "vehicles", VEHICLE)
    actions.save_position(conn, row_id, 12.9, 77.5, 10, NOW)
    manage.remove_row(conn, "vehicles", row_id)
    assert count(conn, "vehicle_positions", f"vehicle_id = {row_id}") == 0


def test_a_row_with_history_stays_and_the_refusal_counts_it(conn):
    donor = conn.execute("SELECT donor_id FROM batches LIMIT 1").fetchone()[0]
    with pytest.raises(ValueError, match=r"This donor is part of \d+ batch(es)?, so it cannot"):
        manage.remove_row(conn, "donors", donor)
    receiver = make_match(conn, receiver=3) and 3
    with pytest.raises(ValueError, match="This receiver is part of 1 offer or delivery"):
        manage.remove_row(conn, "receivers", receiver)
    van = make_match(conn, "accepted", vehicle=2) and 2
    with pytest.raises(ValueError, match="This vehicle is part of 1 delivery"):
        manage.remove_row(conn, "vehicles", van)
    assert count(conn, "receivers", "id = 3") == 1 and count(conn, "vehicles", "id = 2") == 1


def test_a_row_an_account_acts_for_stays_until_the_account_goes(conn):
    donor = manage.add_row(conn, "donors", DONOR)
    manage.create_account(conn, "kitchen1", "supplier", donor)

    with pytest.raises(ValueError, match="An account acts for this donor"):
        manage.remove_row(conn, "donors", donor)
    assert count(conn, "donors", f"id = {donor}") == 1

    manage.delete_account(conn, "kitchen1", me=None)
    manage.remove_row(conn, "donors", donor)
    assert count(conn, "donors", f"id = {donor}") == 0


def test_removing_a_row_that_does_not_exist_is_refused(conn):
    with pytest.raises(ValueError, match="no such vehicle"):
        manage.remove_row(conn, "vehicles", 999)


def test_refusals_hold_no_stored_name_so_a_name_cannot_inject_markdown(conn):
    row_id = manage.add_row(conn, "donors", {**DONOR, "name": "[click](http://evil.example)"})
    make_batch(conn, donor=row_id)
    with pytest.raises(ValueError) as refused:
        manage.remove_row(conn, "donors", row_id)
    assert "evil" not in str(refused.value) and "[" not in str(refused.value)


def owner(conn, vehicle_id):
    return conn.execute(
        "SELECT receiver_id FROM vehicles WHERE id = ?", (vehicle_id,)
    ).fetchone()[0]


def test_a_vehicle_can_belong_to_an_ngo_and_become_shared_again(conn):
    row_id = manage.add_row(conn, "vehicles", {**VEHICLE, "receiver_id": 2})
    assert owner(conn, row_id) == 2
    manage.change_row(conn, "vehicles", row_id, {**VEHICLE, "receiver_id": None})
    assert owner(conn, row_id) is None


@pytest.mark.parametrize(
    "change, words",
    [
        ({"receiver_id": 21}, "Choose an NGO"),  # an animal shelter in the sample data
        ({"receiver_id": 999}, "Choose an NGO"),
        ({"receiver_id": 2, "use": "waste"}, "Only a food vehicle can belong to an NGO"),
    ],
)
def test_a_wrong_owner_is_refused_and_nothing_is_added(conn, change, words):
    before = count(conn, "vehicles")
    with pytest.raises(ValueError, match=words):
        manage.add_row(conn, "vehicles", {**VEHICLE, **change})
    assert count(conn, "vehicles") == before


def test_a_vehicles_ngo_is_fixed_while_a_delivery_is_planned(conn):
    row_id = manage.add_row(conn, "vehicles", {**VEHICLE, "receiver_id": 2})
    make_match(conn, "accepted", receiver=2, vehicle=row_id)
    with pytest.raises(ValueError, match="NGO cannot change while a delivery is planned"):
        manage.change_row(conn, "vehicles", row_id, {**VEHICLE, "receiver_id": None})
    assert owner(conn, row_id) == 2


def test_an_ngo_with_its_own_vehicle_cannot_be_removed(conn):
    ngo = manage.add_row(conn, "receivers", RECEIVER)
    manage.add_row(conn, "vehicles", {**VEHICLE, "receiver_id": ngo})
    with pytest.raises(ValueError, match="This receiver is part of 1 vehicle, so it cannot"):
        manage.remove_row(conn, "receivers", ngo)


# --- clean-up of food ---


def test_a_batch_goes_with_its_offers_and_only_its_own(conn):
    keep, drop = make_batch(conn), make_batch(conn)
    make_match(conn, batch=keep)
    make_match(conn, batch=drop)
    make_match(conn, "rejected", batch=drop)
    batches, matches = count(conn, "batches"), count(conn, "matches")

    assert manage.remove_batch(conn, drop) == 2
    assert count(conn, "batches") == batches - 1 and count(conn, "matches") == matches - 2
    assert count(conn, "matches", f"batch_id = {keep}") == 1


def test_a_batch_with_received_food_stays_because_the_total_counts_it(conn):
    batch = make_batch(conn)
    make_match(conn, "received", batch=batch)
    make_match(conn, "offered", batch=batch)
    with pytest.raises(ValueError, match="in the waste-avoided total"):
        manage.remove_batch(conn, batch)
    assert count(conn, "batches", f"id = {batch}") == 1 and count(conn, "matches", f"batch_id = {batch}") == 2


def test_removing_a_batch_that_does_not_exist_is_refused(conn):
    with pytest.raises(ValueError, match="no such batch"):
        manage.remove_batch(conn, 9999)


@pytest.mark.parametrize("status", ["offered", "accepted"])
def test_an_offer_or_delivery_not_yet_made_is_dropped_and_its_food_is_free_again(conn, status):
    batch = make_batch(conn, kg=10)
    match = make_match(conn, status, batch=batch)
    free = lambda: next(b.kg for b in open_batches(conn) if b.id == batch)  # noqa: E731
    assert free() == pytest.approx(6)

    manage.drop_match(conn, match)

    assert conn.execute("SELECT status FROM matches WHERE id = ?", (match,)).fetchone()[0] == "dropped"
    assert free() == pytest.approx(10)


@pytest.mark.parametrize("status", ["received", "rejected", "lapsed", "dropped"])
def test_a_match_that_is_over_cannot_be_dropped(conn, status):
    match = make_match(conn, status)
    with pytest.raises(ValueError, match="Only an offer or an accepted delivery"):
        manage.drop_match(conn, match)


def test_food_already_on_the_van_cannot_be_dropped(conn):
    match = make_match(conn, "accepted", vehicle=1, picked_up=NOW.isoformat())
    with pytest.raises(ValueError, match="already on the van"):
        manage.drop_match(conn, match)
    assert conn.execute("SELECT status FROM matches WHERE id = ?", (match,)).fetchone()[0] == "accepted"


def test_dropping_a_match_that_does_not_exist_is_refused(conn):
    with pytest.raises(ValueError, match="no such offer or delivery"):
        manage.drop_match(conn, 9999)


# --- accounts ---


def test_a_new_account_gets_a_password_that_works_and_only_its_hash_is_kept(conn):
    password = manage.create_account(conn, "  Kitchen.One ", "supplier", 3)

    me = auth.log_in(conn, "kitchen.one", password, NOW)
    assert (me["role"], me["party_id"]) == ("supplier", 3)
    stored = conn.execute("SELECT password_hash FROM users WHERE username = 'kitchen.one'").fetchone()[0]
    assert password not in stored


@pytest.mark.parametrize("role", ["coordinator", "admin"])
def test_a_coordinator_or_admin_acts_for_no_one_whatever_is_sent(conn, role):
    manage.create_account(conn, "boss1", role, 5)
    assert conn.execute("SELECT party_id FROM users WHERE username = 'boss1'").fetchone()[0] is None


@pytest.mark.parametrize("role, party", [("supplier", None), ("supplier", 9999), ("driver", 0), ("receiver", None)])
def test_an_account_for_a_donor_receiver_or_vehicle_needs_one_that_exists(conn, role, party):
    with pytest.raises(ValueError, match="Choose who the account acts for"):
        manage.create_account(conn, "someone", role, party)
    assert count(conn, "users") == 0


def test_an_account_needs_a_real_role(conn):
    with pytest.raises(ValueError, match="Choose a role"):
        manage.create_account(conn, "someone", "owner", None)


@pytest.mark.parametrize("name", ["ab", "-abc", ".abc", "a b c", "x" * 31, "<script>", "naïve", "", "a_b_c"])
def test_a_username_that_is_not_plain_is_refused(conn, name):
    with pytest.raises(ValueError, match="3 to 30 letters, digits, dots or dashes"):
        manage.create_account(conn, name, "coordinator")


def test_a_username_is_taken_whatever_its_case(conn):
    manage.create_account(conn, "boss1", "admin")
    with pytest.raises(ValueError, match="That username is taken"):
        manage.create_account(conn, "BOSS1", "coordinator")


def test_a_reset_password_replaces_the_old_one_and_opens_a_locked_account(conn):
    old = manage.create_account(conn, "boss1", "admin")
    for _ in range(auth.MAX_TRIES):
        with pytest.raises(ValueError):
            auth.log_in(conn, "boss1", "wrong-pass", NOW)
    with pytest.raises(ValueError, match="Too many wrong tries"):
        auth.log_in(conn, "boss1", old, NOW)

    new = manage.reset_password(conn, "boss1")

    assert new != old
    assert auth.log_in(conn, "boss1", new, NOW)["role"] == "admin"
    conn.execute("UPDATE users SET failed_logins = 0")
    with pytest.raises(ValueError, match=auth.WRONG):
        auth.log_in(conn, "boss1", old, NOW)


def test_unlocking_clears_a_lock_and_the_count(conn):
    password = manage.create_account(conn, "boss1", "admin")
    for _ in range(auth.MAX_TRIES):
        with pytest.raises(ValueError):
            auth.log_in(conn, "boss1", "wrong-pass", NOW)
    manage.unlock_account(conn, "boss1")
    assert auth.log_in(conn, "boss1", password, NOW)["username"] == "boss1"


@pytest.mark.parametrize("action", [manage.reset_password, manage.unlock_account])
def test_an_account_that_does_not_exist_cannot_be_reset_or_unlocked(conn, action):
    with pytest.raises(ValueError, match="no such account"):
        action(conn, "nobody")


def test_you_cannot_remove_the_account_you_are_signed_in_with(conn):
    manage.create_account(conn, "boss1", "admin")
    manage.create_account(conn, "boss2", "admin")
    with pytest.raises(ValueError, match="signed in with"):
        manage.delete_account(conn, "boss1", me="boss1")
    manage.delete_account(conn, "boss1", me="boss2")
    assert count(conn, "users", "username = 'boss1'") == 0


def test_the_last_admin_cannot_be_removed_even_by_someone_else(conn):
    manage.create_account(conn, "boss1", "admin")
    manage.create_account(conn, "desk1", "coordinator")
    with pytest.raises(ValueError, match="Keep at least one admin"):
        manage.delete_account(conn, "boss1", me="desk1")
    manage.delete_account(conn, "desk1", me="boss1")  # a coordinator may go


def test_removing_an_account_that_does_not_exist_is_refused(conn):
    with pytest.raises(ValueError, match="no such account"):
        manage.delete_account(conn, "nobody", me=None)


def test_the_account_list_names_who_each_acts_for_in_role_order(conn):
    manage.create_account(conn, "kitchen1", "supplier", 1)
    manage.create_account(conn, "van1", "driver", 1)
    manage.create_account(conn, "boss1", "admin")
    manage.create_account(conn, "desk1", "coordinator")

    listed = manage.accounts(conn)

    assert [a["username"] for a in listed] == ["kitchen1", "van1", "desk1", "boss1"]
    assert listed[0]["party_name"] == "Sample Hotel 1" and listed[1]["party_name"] == "Sample Van 1"
    assert listed[2]["party_name"] is None


def test_the_parties_an_account_can_act_for_are_the_rows_of_its_role(conn):
    assert len(manage.parties(conn, "supplier")) == 30
    assert manage.parties(conn, "driver")[0] == (1, "Sample Van 1")
    assert manage.parties(conn, "admin") == [] and manage.parties(conn, "coordinator") == []


# --- what is in the database ---


def test_the_overview_counts_each_kind(conn):
    make_match(conn, "accepted")
    manage.create_account(conn, "boss1", "admin")
    counts = manage.overview(conn)

    assert counts["donors"] == 30
    assert counts["receivers:ngo"] == 20 and counts["receivers:animal_shelter"] == 5
    assert (counts["vehicles:food"], counts["vehicles:waste"]) == (26, 2)
    assert counts["batches:open"] == 16 and counts["matches:accepted"] == 1
    assert counts["accounts:admin"] == 1
    assert "matches:received" not in counts


def test_the_overview_of_an_empty_database_is_zero_donors_and_nothing_else():
    from store.db import create_schema
    empty = connect(":memory:")
    create_schema(empty)
    assert manage.overview(empty) == {"donors": 0}


def rows(text):
    return list(csv.reader(io.StringIO(text)))


def test_an_export_has_a_header_and_every_row(conn):
    parsed = rows(manage.export_csv(conn, "donors"))
    assert parsed[0] == ["id", "name", "lat", "lon"]
    assert len(parsed) == 31 and parsed[1][1] == "Sample Hotel 1"


def test_an_export_of_an_empty_table_still_has_its_header(conn):
    assert rows(manage.export_csv(conn, "matches"))[0][:3] == ["id", "batch_id", "receiver_id"]
    assert len(rows(manage.export_csv(conn, "matches"))) == 1


@pytest.mark.parametrize("table", ["users", "vehicle_positions", "sqlite_master", "donors; DROP TABLE x"])
def test_only_the_data_tables_can_be_exported_never_the_password_hashes(conn, table):
    with pytest.raises(ValueError, match="unknown table"):
        manage.export_csv(conn, table)


@pytest.mark.parametrize("name", ["=1+1", "+cmd", "-2+3", "@SUM(A1)"])
def test_a_name_that_looks_like_a_formula_is_exported_as_plain_text(conn, name):
    manage.add_row(conn, "donors", {**DONOR, "name": name})
    exported = rows(manage.export_csv(conn, "donors"))[-1]
    assert exported[1] == "'" + name


def test_numbers_are_not_touched_by_the_formula_guard(conn):
    manage.add_row(conn, "donors", {**DONOR, "lat": -12.5})
    assert rows(manage.export_csv(conn, "donors"))[-1][2] == "-12.5"
