import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from intake.units import IST
from store.db import SCHEMA_VERSION, add_ngo_drivers, connect, open_database, seed, upgrade

DATA = Path(__file__).resolve().parent.parent / "data"
NOW = datetime(2026, 12, 1, 19, 0, tzinfo=IST)


def seeded(data_dir=DATA):
    conn = connect(":memory:")
    seed(conn, data_dir, NOW)
    return conn


def count(conn, table, where="1"):
    return conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {where}").fetchone()[0]


def copy_with(tmp_path, table, line, text):
    """A copy of the sample data with one line (1 is the header) replaced."""
    folder = tmp_path / "data"
    shutil.copytree(DATA, folder, ignore=shutil.ignore_patterns("*.db", "*.py", "__pycache__"))
    path = folder / f"sample_{table}.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[line - 1] = text
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


def test_sample_data_is_loaded():
    conn = seeded()
    assert count(conn, "donors") == 30
    assert count(conn, "receivers", "type = 'ngo'") == 20
    assert count(conn, "receivers", "type = 'animal_shelter'") == 5
    assert count(conn, "receivers", "type = 'compost_unit'") == 3
    assert count(conn, "vehicles") == 28
    assert count(conn, "vehicles", "use = 'waste'") == 2
    assert count(conn, "vehicles", "receiver_id IS NULL") == 8  # shared; the rest are NGOs' own
    assert count(conn, "batches", "status = 'open'") == 15


def test_every_batch_has_a_deadline_still_ahead_of_it():
    batches = seeded().execute("SELECT cooked_at, deadline FROM batches").fetchall()
    for batch in batches:
        assert datetime.fromisoformat(batch["cooked_at"]) <= NOW
        assert datetime.fromisoformat(batch["deadline"]) > NOW


def test_loading_twice_does_not_duplicate():
    conn = seeded()
    seed(conn, DATA, NOW)
    assert count(conn, "donors") == 30


@pytest.mark.parametrize(
    "table, text, reason",
    [
        ("donors", "1,Sample Hotel 1,north,77.5", "cannot store TEXT value in REAL column"),
        ("receivers", "1,Sample Shelter 1,ngo,12.9,77.5,40,22:00,08:00,any", "opens_before_closes"),
        ("vehicles", "1,Sample Van 1,100,1,flying,12.9,77.5", "valid_use"),
        ("batches", "1,1,animals,bread,veg,5,10,room,0", "animals_need_feed_check"),
        ("batches", "1,1,people,scraps,veg,5,10,room,0", "scraps cannot go to people"),
        ("batches", "1,999,people,bread,veg,5,10,room,0", "FOREIGN KEY"),
        ("batches", "1,1,people,bread,veg,5,soon,room,0", "cooked_minutes_ago"),
        ("batches", "1,1,people,bread,veg,5,10,room,0,extra", "too many values"),
    ],
)
def test_a_bad_row_is_named_with_its_reason(tmp_path, table, text, reason):
    folder = copy_with(tmp_path, table, 2, text)
    with pytest.raises(ValueError, match=reason) as error:
        seeded(folder)
    assert f"sample_{table}.csv line 2:" in str(error.value)


def test_a_failed_load_keeps_the_old_data(tmp_path):
    conn = seeded()
    folder = copy_with(tmp_path, "donors", 2, "1,Sample Hotel 1,north,77.5")
    with pytest.raises(ValueError):
        seed(conn, folder, NOW)
    assert count(conn, "donors") == 30


def test_a_wrong_header_is_explained(tmp_path):
    folder = copy_with(tmp_path, "donors", 1, "id,name,lat")
    with pytest.raises(ValueError, match="expected columns id, name, lat, lon"):
        seeded(folder)


def test_a_file_that_is_not_utf8_is_named(tmp_path):
    folder = copy_with(tmp_path, "donors", 2, "1,Sample Hotel 1,12.9,77.5")
    path = folder / "sample_donors.csv"
    # 0xE9 is "é" in the older Windows encoding some spreadsheets still save.
    path.write_bytes(path.read_bytes().replace(b"Sample Hotel 1,", b"Sample Caf\xe9 1,", 1))
    with pytest.raises(ValueError, match="sample_donors.csv: not a readable UTF-8 CSV file"):
        seeded(folder)


def test_a_file_saved_with_a_byte_order_mark_loads(tmp_path):
    folder = copy_with(tmp_path, "donors", 1, "﻿id,name,lat,lon")
    assert count(seeded(folder), "donors") == 30


# --- schema 7: a vehicle can belong to an NGO ---

OLD_COLUMNS = "id, name, capacity_kg, insulated, use, start_lat, start_lon"


def old_database(tmp_path, version=6):
    """The sample data as schema 6 held it: vehicles with no owner column."""
    path = tmp_path / "old.db"
    conn = connect(path)
    seed(conn, DATA, NOW)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.executescript(
        f"""CREATE TABLE kept AS SELECT {OLD_COLUMNS} FROM vehicles;
        DROP TABLE vehicles;
        CREATE TABLE vehicles (id INTEGER PRIMARY KEY, name TEXT NOT NULL,
          capacity_kg REAL NOT NULL, insulated INTEGER NOT NULL, use TEXT NOT NULL,
          start_lat REAL NOT NULL, start_lon REAL NOT NULL) STRICT;
        INSERT INTO vehicles SELECT {OLD_COLUMNS} FROM kept;
        DROP TABLE kept;
        PRAGMA user_version = {version};"""
    )
    conn.commit()
    conn.close()
    return path


def vans(conn):
    return [tuple(row) for row in conn.execute(f"SELECT {OLD_COLUMNS} FROM vehicles ORDER BY id")]


def test_upgrading_a_version_6_database_adds_an_empty_owner_and_keeps_every_row(tmp_path):
    conn = connect(old_database(tmp_path))
    before = vans(conn), count(conn, "batches"), count(conn, "receivers")

    assert upgrade(conn) is True

    assert (vans(conn), count(conn, "batches"), count(conn, "receivers")) == before
    assert count(conn, "vehicles", "receiver_id IS NULL") == 28
    assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 7
    assert upgrade(conn) is False  # already done


def test_only_a_version_6_database_can_be_upgraded(tmp_path):
    conn = connect(old_database(tmp_path, version=5))
    with pytest.raises(ValueError, match="cannot be upgraded"):
        upgrade(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 5


def test_an_older_database_names_the_upgrade_that_keeps_its_data(tmp_path):
    with pytest.raises(ValueError, match="Upgrade it, which keeps your data: .*store.db --upgrade"):
        open_database(old_database(tmp_path), NOW)


def test_a_database_too_old_to_upgrade_says_to_rebuild(tmp_path):
    with pytest.raises(ValueError, match="Rebuild it: uv run python -m store.db$"):
        open_database(old_database(tmp_path, version=5), NOW)


def test_a_newer_database_says_to_get_the_latest_code(tmp_path):
    path = old_database(tmp_path, version=SCHEMA_VERSION + 1)
    with pytest.raises(ValueError, match="newer version of the app. Pull the latest code"):
        open_database(path, NOW)


@pytest.mark.parametrize("make", ["new", "upgraded"])
def test_only_a_food_vehicle_can_belong_to_a_receiver_that_exists(tmp_path, make):
    if make == "new":
        conn = seeded()
    else:
        conn = connect(old_database(tmp_path))
        upgrade(conn)
    conn.execute("UPDATE vehicles SET receiver_id = 1 WHERE id = 1")  # van 1 carries food
    with pytest.raises(sqlite3.IntegrityError, match="only_food_vehicles_belong"):
        conn.execute("UPDATE vehicles SET receiver_id = 1 WHERE id = 7")  # a waste truck
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        conn.execute("UPDATE vehicles SET receiver_id = 999 WHERE id = 2")


def test_each_ngo_without_a_driver_gets_a_sample_van_at_its_door_once(tmp_path):
    conn = connect(old_database(tmp_path))
    upgrade(conn)
    conn.execute("UPDATE vehicles SET receiver_id = NULL")  # as a real older database is
    conn.execute("UPDATE vehicles SET receiver_id = 3 WHERE id = 1")
    conn.commit()
    before = count(conn, "vehicles")

    assert add_ngo_drivers(conn) == 19  # every NGO but the one that has its own

    assert count(conn, "vehicles") == before + 19
    added = conn.execute(
        "SELECT v.name, v.id, v.use, v.insulated, v.capacity_kg, v.start_lat, r.lat, r.type"
        " FROM vehicles v JOIN receivers r ON r.id = v.receiver_id WHERE v.id > ?", (before,)
    ).fetchall()
    assert all(row["name"] == f"Sample Van {row['id']}" and row["type"] == "ngo" for row in added)
    assert all((row["use"], row["insulated"], row["capacity_kg"]) == ("food", 1, 120)
               for row in added)
    assert all(row["start_lat"] == row["lat"] for row in added)
    assert add_ngo_drivers(conn) == 0


def test_ngo_drivers_are_added_only_to_an_upgraded_database(tmp_path):
    conn = connect(old_database(tmp_path))
    with pytest.raises(ValueError, match="--upgrade"):
        add_ngo_drivers(conn)
