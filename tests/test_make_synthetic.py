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


def test_each_ngo_has_one_insulated_van_of_its_own_at_its_door(tmp_path):
    write_sample_data(tmp_path)
    own = [row for row in rows(tmp_path, "vehicles") if row["receiver_id"]]
    ngos = {row["id"]: row for row in rows(tmp_path, "receivers") if row["type"] == "ngo"}
    assert sorted((van["receiver_id"] for van in own), key=int) == sorted(ngos, key=int)
    for van in own:
        ngo = ngos[van["receiver_id"]]
        assert (van["use"], van["insulated"], van["capacity_kg"]) == ("food", "1", "120")
        assert (van["start_lat"], van["start_lon"]) == (ngo["lat"], ngo["lon"])


def test_the_first_eight_vehicles_are_shared(tmp_path):
    write_sample_data(tmp_path)
    shared = [row["id"] for row in rows(tmp_path, "vehicles") if not row["receiver_id"]]
    assert shared == [str(number) for number in range(1, 9)]
