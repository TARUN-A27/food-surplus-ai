from impact.counter import Totals, totals
from store import queries
from store.db import connect, create_schema

WHEN = "2026-12-01T12:00:00+05:30"


def database():
    conn = connect(":memory:")
    create_schema(conn)
    conn.execute("INSERT INTO donors VALUES (1, 'Sample Donor 1', 12.97, 77.59)")
    for id, type in enumerate(("ngo", "animal_shelter", "compost_unit"), start=1):
        conn.execute(
            "INSERT INTO receivers VALUES (?, ?, ?, 12.97, 77.6, 100, '00:00', '23:59', 'any')",
            (id, f"Sample Receiver {id}", type),
        )
    conn.execute(
        "INSERT INTO batches VALUES (1, 1, 'people', 'bread', 'veg', 100, ?, 'room', 0, ?, 'open')",
        (WHEN, WHEN),
    )
    return conn


def add_match(conn, receiver_id, status, kg, received_at=WHEN):
    conn.execute(
        "INSERT INTO matches (batch_id, receiver_id, quantity_kg, status, received_kg,"
        " offered_at, received_at) VALUES (1, ?, ?, ?, ?, ?, ?)",
        (receiver_id, kg, status, kg if status == "received" else None, WHEN,
         received_at if status == "received" else None),
    )


def test_only_confirmed_deliveries_count_for_the_receivers_tier():
    conn = database()
    add_match(conn, 1, "received", 8)
    add_match(conn, 2, "received", 18)
    add_match(conn, 3, "received", 30)
    add_match(conn, 1, "accepted", 5)
    result = totals(conn)
    assert result == Totals(people_kg=8, animals_kg=18, compost_kg=30, deliveries=3)
    assert result.total_kg == 56


def test_nothing_confirmed_counts_as_zero():
    assert totals(database()) == Totals(0, 0, 0, 0)


def test_screens_get_names_with_each_match():
    conn = database()
    add_match(conn, 2, "received", 18, "2026-12-01T13:00:00+05:30")
    add_match(conn, 1, "received", 8, "2026-12-01T12:30:00+05:30")
    [mine] = queries.matches_for_receiver(conn, 2)
    assert (mine["donor_name"], mine["receiver_name"]) == ("Sample Donor 1", "Sample Receiver 2")
    assert [row["receiver_id"] for row in queries.confirmed_deliveries(conn)] == [1, 2]
    assert [row["id"] for row in queries.donor_batches(conn, 1)] == [1]
    assert len(queries.matches_for_donor(conn, 1)) == len(queries.all_matches(conn)) == 2
