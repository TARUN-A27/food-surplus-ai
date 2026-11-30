import csv
from pathlib import Path

from data.make_synthetic import COLUMNS, write_sample_data

DATA = Path(__file__).resolve().parent.parent / "data"


def rows(folder, table):
    with (folder / f"sample_{table}.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_generator_reproduces_the_committed_files(tmp_path):
    write_sample_data(tmp_path)
    for table in COLUMNS:
        name = f"sample_{table}.csv"
        assert (tmp_path / name).read_text().splitlines() == (DATA / name).read_text().splitlines()


def test_sample_data_has_the_agreed_shape(tmp_path):
    write_sample_data(tmp_path)
    for table in ("donors", "receivers", "vehicles"):
        assert all(row["name"].startswith("Sample ") for row in rows(tmp_path, table))
    batches = rows(tmp_path, "batches")
    assert [row["tier"] for row in batches].count("people") == 10
    assert any(row["diet"] == "non_veg" and row["tier"] == "people" for row in batches)
