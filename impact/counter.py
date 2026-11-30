"""What the confirmed deliveries add up to. Only food a receiver confirmed counts."""

import sqlite3
from dataclasses import dataclass

from match.assignment import RECEIVER_FOR_TIER


@dataclass(frozen=True)
class Totals:
    people_kg: float
    animals_kg: float
    compost_kg: float
    deliveries: int

    @property
    def total_kg(self) -> float:
        return self.people_kg + self.animals_kg + self.compost_kg


def totals(conn: sqlite3.Connection) -> Totals:
    # The receiver's type gives the tier: a batch can move down after a delivery.
    rows = conn.execute(
        "SELECT r.type, SUM(m.received_kg) AS kg, COUNT(*) AS deliveries"
        " FROM matches m JOIN receivers r ON r.id = m.receiver_id"
        " WHERE m.status = 'received' GROUP BY r.type"
    ).fetchall()
    kg = {row["type"]: row["kg"] for row in rows}
    return Totals(
        *(kg.get(RECEIVER_FOR_TIER[tier], 0) for tier in ("people", "animals", "compost")),
        deliveries=sum(row["deliveries"] for row in rows),
    )
