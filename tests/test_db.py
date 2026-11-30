import shutil
from datetime import datetime
from pathlib import Path

import pytest

from intake.units import IST
from store.db import connect, seed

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
    assert count(conn, "vehicles") == 8
    assert count(conn, "vehicles", "use = 'waste'") == 2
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
