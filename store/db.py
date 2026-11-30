"""The SQLite store: the schema, and loading the sample CSV files.

Build the demo database: uv run python -m store.db
"""

import csv
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from data.make_synthetic import COLUMNS
from intake import shelf_life
from intake.units import IST
from store import cloud


def _one_of(column, values):
    allowed = ", ".join(f"'{value}'" for value in values)
    return f"TEXT NOT NULL CONSTRAINT valid_{column} CHECK ({column} IN ({allowed}))"


def _number(column, rule, name):
    return f"{column} REAL NOT NULL CONSTRAINT {name} CHECK ({rule})"


def _place(prefix=""):
    lat, lon = f"{prefix}lat", f"{prefix}lon"
    return ", ".join(
        (
            _number(lat, f"{lat} BETWEEN -90 AND 90", "valid_lat"),
            _number(lon, f"{lon} BETWEEN -180 AND 180", "valid_lon"),
        )
    )


def _clock(column):
    pattern = "'[0-2][0-9]:[0-5][0-9]'"
    return (
        f"{column} TEXT NOT NULL CONSTRAINT valid_{column} "
        f"CHECK ({column} GLOB {pattern} AND {column} < '24:00')"
    )


NAME = "name TEXT NOT NULL CONSTRAINT named CHECK (name <> '')"

LOGIN_ROLES = ("supplier", "receiver", "driver", "coordinator", "admin")

# Dropped children first, because of the foreign keys.
SCHEMA = (
    "DROP TABLE IF EXISTS users",
    "DROP TABLE IF EXISTS matches",
    "DROP TABLE IF EXISTS batches",
    "DROP TABLE IF EXISTS vehicle_positions",
    "DROP TABLE IF EXISTS vehicles",
    "DROP TABLE IF EXISTS receivers",
    "DROP TABLE IF EXISTS donors",
    f"CREATE TABLE donors (id INTEGER PRIMARY KEY, {NAME}, {_place()}) STRICT",
    f"""CREATE TABLE receivers (
        id INTEGER PRIMARY KEY,
        {NAME},
        type {_one_of("type", ("ngo", "animal_shelter", "compost_unit"))},
        {_place()},
        {_number("capacity_kg", "capacity_kg > 0", "positive_capacity")},
        {_clock("opens")},
        {_clock("closes")},
        accepts_diet {_one_of("accepts_diet", ("veg_only", "any"))},
        -- ponytail: receiving hours cannot cross midnight yet.
        CONSTRAINT opens_before_closes CHECK (opens < closes),
        CONSTRAINT only_ngos_limit_diet CHECK (type = 'ngo' OR accepts_diet = 'any')
    ) STRICT""",
    f"""CREATE TABLE vehicles (
        id INTEGER PRIMARY KEY,
        {NAME},
        {_number("capacity_kg", "capacity_kg > 0", "positive_capacity")},
        insulated INTEGER NOT NULL CONSTRAINT valid_insulated CHECK (insulated IN (0, 1)),
        use {_one_of("use", ("food", "waste"))},
        {_place("start_")}
    ) STRICT""",
    # The latest GPS position a driver's phone sent: one row per vehicle, never a trail.
    f"""CREATE TABLE vehicle_positions (
        vehicle_id INTEGER PRIMARY KEY REFERENCES vehicles (id),
        {_place()},
        {_number("accuracy_m", "accuracy_m >= 0", "valid_accuracy")},
        seen_at TEXT NOT NULL
    ) STRICT""",
    f"""CREATE TABLE batches (
        id INTEGER PRIMARY KEY,
        donor_id INTEGER NOT NULL REFERENCES donors (id),
        tier {_one_of("tier", shelf_life.TIERS)},
        category {_one_of("category", shelf_life.CATEGORIES)},
        diet {_one_of("diet", ("veg", "non_veg"))},
        {_number("quantity_kg", "quantity_kg > 0", "positive_quantity")},
        cooked_at TEXT NOT NULL,
        storage {_one_of("storage", shelf_life.STORAGE)},
        feed_check INTEGER NOT NULL CONSTRAINT valid_feed_check CHECK (feed_check IN (0, 1)),
        deadline TEXT NOT NULL,
        status {_one_of("status", ("open", "done", "expired"))} DEFAULT 'open',
        CONSTRAINT animals_need_feed_check CHECK (tier <> 'animals' OR feed_check = 1)
    ) STRICT""",
    f"""CREATE TABLE matches (
        id INTEGER PRIMARY KEY,
        batch_id INTEGER NOT NULL REFERENCES batches (id),
        receiver_id INTEGER NOT NULL REFERENCES receivers (id),
        {_number("quantity_kg", "quantity_kg > 0", "positive_quantity")},
        status {_one_of(
            "status", ("offered", "accepted", "rejected", "lapsed", "received", "dropped")
        )} DEFAULT 'offered',
        received_kg REAL CONSTRAINT valid_received CHECK (received_kg >= 0),
        offered_at TEXT NOT NULL,
        received_at TEXT,
        vehicle_id INTEGER REFERENCES vehicles (id),
        pickup_at TEXT,
        deliver_at TEXT,
        picked_up_at TEXT
    ) STRICT""",
    # Demo logins for the hosted app (store/auth.py). party_id is the donor, receiver or
    # vehicle the account acts for, so it has no foreign key: it points at three tables.
    f"""CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        username TEXT NOT NULL UNIQUE CONSTRAINT named_user CHECK (username <> ''),
        role {_one_of("role", LOGIN_ROLES)},
        party_id INTEGER,
        password_hash TEXT NOT NULL,
        failed_logins INTEGER NOT NULL DEFAULT 0,
        locked_until TEXT,
        CONSTRAINT party_for_role CHECK ((role IN ('coordinator', 'admin')) = (party_id IS NULL))
    ) STRICT""",
)

# Raise this when the tables change, so an older database is not used by mistake.
SCHEMA_VERSION = 6
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def connect(target: str | Path):
    """A SQLite file, or the Supabase database when `target` is a postgresql:// URL."""
    if cloud.is_url(target):
        return cloud.connect(str(target))
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def database_file(conn: sqlite3.Connection) -> str:
    """The file this connection has open, so a screen can open its own."""
    return conn.execute("PRAGMA database_list").fetchone()["file"]


def describe(conn) -> str:
    """Which database this is, for a screen: the file's name, or the Supabase host and schema."""
    target = database_file(conn)
    return cloud.describe(target) if cloud.is_url(target) else Path(target).name


def create_schema(conn: sqlite3.Connection) -> None:
    """Drop and recreate every table, empty."""
    for statement in SCHEMA:
        conn.execute(statement)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def open_database(target: str | Path, now: datetime):
    """Open the app's database, loading the sample data if there is none yet.

    On SQLite that is a missing file; on Supabase it is a schema with no version recorded.
    """
    online = cloud.is_url(target)
    new = False if online else not Path(target).exists()  # connecting would create the file
    conn = connect(target)
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if new or (online and version == 0):
        seed(conn, DATA_DIR, now)
    elif version != SCHEMA_VERSION:
        conn.close()
        where = "The Supabase database" if online else Path(target).name
        rebuild = "uv run --extra cloud --env-file .env python -m store.db" if online else (
            "uv run python -m store.db"
        )
        raise ValueError(f"{where} is from an older version. Rebuild it: {rebuild}")
    return conn


def _rows(path, columns):
    try:
        # utf-8-sig: spreadsheets often save CSV files with a byte-order mark.
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if sorted(reader.fieldnames or ()) != sorted(columns):
                raise ValueError(f"{path.name}: expected columns {', '.join(columns)}")
            for row in reader:
                yield reader.line_num, row
    except (UnicodeDecodeError, csv.Error) as error:
        message = f"{path.name}: not a readable UTF-8 CSV file ({error})"
        raise ValueError(message) from None


def _batch(values, now):
    """Turn "cooked this many minutes ago" into a cooked time and a deadline."""
    try:
        minutes = int(values.pop("cooked_minutes_ago"))
    except ValueError:
        raise ValueError("cooked_minutes_ago must be a whole number") from None
    if minutes < 0:
        raise ValueError("cooked_minutes_ago must be 0 or more")
    cooked_at = now - timedelta(minutes=minutes)
    deadline = shelf_life.deadline(
        values["tier"], values["category"], values["storage"], cooked_at
    )
    return {**values, "cooked_at": cooked_at.isoformat(), "deadline": deadline.isoformat()}


def _insert(conn, table, row, now):
    if None in row:
        raise ValueError("too many values")
    values = {column: (value or "").strip() for column, value in row.items()}
    if table == "batches":
        values = _batch(values, now)
    columns = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    conn.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", list(values.values()))


def seed(conn, data_dir: Path, now: datetime) -> None:
    """Rebuild every table from data_dir/sample_*.csv, or change nothing at all."""
    problems = []
    conn.execute("BEGIN")
    try:
        create_schema(conn)
        for table, columns in COLUMNS.items():
            path = data_dir / f"sample_{table}.csv"
            for line, row in _rows(path, columns):
                # A savepoint, so a refused row does not spoil the rows after it on Postgres.
                conn.execute("SAVEPOINT before_row")
                try:
                    _insert(conn, table, row, now)
                except (ValueError, sqlite3.Error) as error:
                    conn.execute("ROLLBACK TO before_row")
                    problems.append(f"{path.name} line {line}: {error}")
                conn.execute("RELEASE before_row")
        if problems:
            raise ValueError("\n".join(problems))
    except BaseException:
        conn.rollback()
        raise
    conn.commit()
    if hasattr(conn, "reset_ids"):  # Postgres: new rows continue after the loaded ids
        conn.reset_ids()
        conn.commit()


def main() -> None:
    """Rebuild FOOD_DB (the Supabase database, when it is a URL) or data/app.db."""
    target = os.environ.get("FOOD_DB") or DATA_DIR / "app.db"
    with closing(connect(target)) as conn:
        seed(conn, DATA_DIR, datetime.now(IST))
        for table in COLUMNS:
            total = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"{table}: {total}")
    print(f"Loaded {cloud.describe(target) if cloud.is_url(target) else target}")


if __name__ == "__main__":
    main()
