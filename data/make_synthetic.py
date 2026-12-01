"""Write the synthetic sample CSV files: uv run python -m data.make_synthetic

Everything here is invented. The same seed gives the same files on every machine.
"""

import csv
import random
from pathlib import Path

# Invented points are scattered around Bengaluru. Change this to move the demo.
CENTRE = (12.9716, 77.5946)

COLUMNS = {
    "donors": ("id", "name", "lat", "lon"),
    "receivers": (
        "id", "name", "type", "lat", "lon", "capacity_kg", "opens", "closes", "accepts_diet",
    ),
    "vehicles": (
        "id", "name", "capacity_kg", "insulated", "use", "start_lat", "start_lon",
        "receiver_id",  # the NGO the driver belongs to; empty for a shared vehicle
    ),
    "batches": (
        "id", "donor_id", "tier", "category", "diet", "quantity_kg",
        "cooked_minutes_ago", "storage", "feed_check",
    ),
}

DONOR_KINDS = ("Hotel", "Caterer", "Hostel", "Canteen", "Banquet Hall")
PEOPLE_FOOD = (
    ("cooked_meal", "veg"), ("cooked_meal", "veg"), ("gravy_dairy", "non_veg"),
    ("cut_fruit", "veg"), ("bread", "veg"), ("cooked_meal", "veg"), ("produce", "veg"),
    ("cooked_meal", "non_veg"), ("gravy_dairy", "veg"), ("bread", "veg"),
)


def _point(rng):
    return tuple(round(value + rng.uniform(-0.08, 0.08), 5) for value in CENTRE)


def _donors(rng):
    return [
        (n, f"Sample {DONOR_KINDS[(n - 1) % len(DONOR_KINDS)]} {n}", *_point(rng))
        for n in range(1, 31)
    ]


def _receivers(rng):
    receivers = []
    for n in range(1, 21):
        kind = "Shelter" if n % 2 else "Community Kitchen"
        # Every tenth NGO receives all day, so a demo loaded at night still has one.
        opens, closes = (
            ("00:00", "23:59")
            if n % 10 == 1
            else (f"{rng.randint(7, 10):02d}:00", f"{rng.randint(20, 23):02d}:00")
        )
        diet = "veg_only" if n % 3 else "any"
        receivers.append(
            (f"Sample {kind} {n}", "ngo", *_point(rng), rng.randint(20, 100), opens, closes, diet)
        )
    for n in range(1, 6):
        receivers.append(
            (f"Sample Gaushala {n}", "animal_shelter", *_point(rng), rng.randint(30, 150),
             "06:00", "20:00", "any")
        )
    for n in range(1, 4):
        receivers.append(
            (f"Sample Compost Unit {n}", "compost_unit", *_point(rng), rng.randint(100, 400),
             "06:00", "22:00", "any")
        )
    return [(number, *row) for number, row in enumerate(receivers, start=1)]


def _vehicles(rng, receivers):
    vans = [
        (n, f"Sample Van {n}", rng.choice((80, 120, 200)), int(n <= 3), "food", *_point(rng), "")
        for n in range(1, 7)
    ]
    trucks = [
        (6 + n, f"Sample Truck {n}", rng.choice((300, 500)), 0, "waste", *_point(rng), "")
        for n in range(1, 3)
    ]
    # Each NGO's own van waits at its door. No random numbers: the batches must not change.
    ngos = [row for row in receivers if row[2] == "ngo"]
    own = [
        (n, f"Sample Van {n}", 120, 1, "food", ngo[3], ngo[4], ngo[0])
        for n, ngo in enumerate(ngos, start=len(vans) + len(trucks) + 1)
    ]
    return vans + trucks + own


def _batches(rng):
    # (tier, category, diet, oldest cooked time in minutes, feed check done)
    plan = [("people", category, diet, 60, 0) for category, diet in PEOPLE_FOOD]
    plan += [("animals", category, "veg", 120, 1) for category in ("bread", "produce", "cooked_meal")]
    plan += [("compost", "scraps", "veg", 300, 0), ("compost", "gravy_dairy", "non_veg", 300, 0)]
    return [
        (number, rng.randint(1, 30), tier, category, diet, rng.randint(5, 60),
         rng.randint(10, oldest), rng.choice(("room", "chilled")), checked)
        for number, (tier, category, diet, oldest, checked) in enumerate(plan, start=1)
    ]


def write_sample_data(data_dir: Path, seed: int = 42) -> None:
    rng = random.Random(seed)
    donors, receivers = _donors(rng), _receivers(rng)
    tables = {
        "donors": donors,
        "receivers": receivers,
        "vehicles": _vehicles(rng, receivers),
        "batches": _batches(rng),
    }
    for table, columns in COLUMNS.items():
        path = data_dir / f"sample_{table}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(columns)
            writer.writerows(tables[table])


if __name__ == "__main__":
    write_sample_data(Path(__file__).resolve().parent)
    print("Wrote data/sample_*.csv")
