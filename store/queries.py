"""What the screens read. Rows can be used by column name."""

import sqlite3

# Every match with the names and places a screen shows.
MATCHES = (
    "SELECT m.*, b.tier, b.category, b.diet, b.deadline, b.status AS batch_status,"
    " b.donor_id, d.name AS donor_name, d.lat AS donor_lat, d.lon AS donor_lon,"
    " r.name AS receiver_name, r.type AS receiver_type,"
    " r.lat AS receiver_lat, r.lon AS receiver_lon, v.name AS vehicle_name"
    " FROM matches m"
    " JOIN batches b ON b.id = m.batch_id"
    " JOIN donors d ON d.id = b.donor_id"
    " JOIN receivers r ON r.id = m.receiver_id"
    " LEFT JOIN vehicles v ON v.id = m.vehicle_id"
)


def _all(conn, sql, *values) -> list[sqlite3.Row]:
    return conn.execute(sql, values).fetchall()


def donors(conn):
    return _all(conn, "SELECT * FROM donors ORDER BY id")


def receivers(conn):
    return _all(conn, "SELECT * FROM receivers ORDER BY id")


def receiver(conn, receiver_id):
    return conn.execute("SELECT * FROM receivers WHERE id = ?", (receiver_id,)).fetchone()


def vehicles(conn):
    return _all(conn, "SELECT * FROM vehicles ORDER BY id")


def vehicle(conn, vehicle_id):
    return conn.execute("SELECT * FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()


def position(conn, vehicle_id):
    """A vehicle's latest GPS position, or None when its driver is not sharing."""
    return conn.execute(
        "SELECT * FROM vehicle_positions WHERE vehicle_id = ?", (vehicle_id,)
    ).fetchone()


def match(conn, match_id):
    return conn.execute(f"{MATCHES} WHERE m.id = ?", (match_id,)).fetchone()


def matches_for_vehicle(conn, vehicle_id):
    """The vehicle's accepted matches in planned order."""
    return _all(
        conn,
        f"{MATCHES} WHERE m.vehicle_id = ? AND m.status = 'accepted' ORDER BY m.pickup_at, m.id",
        vehicle_id,
    )


def batches(conn):
    """Every batch with its donor's name."""
    return _all(
        conn,
        "SELECT b.*, d.name AS donor_name FROM batches b"
        " JOIN donors d ON d.id = b.donor_id ORDER BY b.id",
    )


def donor_batches(conn, donor_id):
    """Open batches first, so a long history never hides one; newest first within each."""
    return _all(
        conn,
        "SELECT * FROM batches WHERE donor_id = ? ORDER BY status != 'open', id DESC",
        donor_id,
    )


def matches_for_donor(conn, donor_id):
    return _all(conn, f"{MATCHES} WHERE b.donor_id = ? ORDER BY m.id", donor_id)


def matches_for_receiver(conn, receiver_id):
    return _all(conn, f"{MATCHES} WHERE m.receiver_id = ? ORDER BY m.id", receiver_id)


def all_matches(conn):
    return _all(conn, f"{MATCHES} ORDER BY m.id DESC")


# Where each side of a match keeps its id.
_PARTIES = {"donor_id": "b.donor_id", "receiver_id": "m.receiver_id", "vehicle_id": "m.vehicle_id"}


def busy(conn, party, statuses) -> list[int]:
    """The donors, receivers or vehicles that have a match in one of these statuses: those of
    the first status first."""
    column = _PARTIES[party]
    found = []
    for status in statuses:
        rows = _all(
            conn,
            f"SELECT DISTINCT {column} AS id FROM matches m JOIN batches b ON b.id = m.batch_id"
            f" WHERE m.status = ? AND {column} IS NOT NULL ORDER BY id",
            status,
        )
        found += [row["id"] for row in rows if row["id"] not in found]
    return found


def confirmed_deliveries(conn):
    return _all(conn, f"{MATCHES} WHERE m.status = 'received' ORDER BY m.received_at")
