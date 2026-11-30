# Phase 3: pickup routes (design)

**Status: approved and built, 2026-11-30.** Extends the
[main design](2026-11-30-food-surplus-matching-design.md). Requirements: FR-9, FR-18, FR-19
and NFR-3 in [requirement.md](../../../requirement.md).

## Intent

Receivers have accepted food, and someone must collect and deliver it before it expires. The
coordinator presses **Plan routes** and gets, for each vehicle, its pickups and drop-offs in
order with times. Suppliers see when their food will be collected.

## Goals

- Every planned drop-off is inside the receiver's receiving hours and before the batch's
  deadline.
- No vehicle carries more than its capacity. Compost travels only in waste vehicles, which
  carry nothing else. Perishable food for people travels only in insulated vehicles.
- When not everything fits: food for people first, then as much food as possible, then less
  driving.
- A planned time never changes in a later run.
- The sample data plans in under 10 s.

## Non-goals

Live traffic, splitting one match across vehicles, the route map (FR-22). Vehicle tracking
and a driver screen were left out here and added later:
[vehicle tracking](2026-12-01-vehicle-tracking-design.md).

## Anti-goals

- A route that breaks a goal above, even to deliver more.
- Moving a time a supplier has already seen.

## Approaches

| Approach | Trade-off | Pick |
|---|---|---|
| Keep planned stops: a later run only adds work after each vehicle's last planned stop | Times stay true; may drop food that a fresh plan could fit | **Picked by the user** |
| Replan everything on each run | Better routes, but times move, even for a vehicle on the road | No |

The solver is OR-Tools routing (pickup and delivery). It is already a dependency, and a trial
solve ran on this machine.

## How it works

1. A run plans the accepted matches that have no vehicle yet.
2. A vehicle with a planned stop still ahead starts at its last planned stop, 5 minutes after
   it. Any other vehicle starts at its base, now. It starts empty.
3. Each match is one pickup at the donor and one drop-off at the receiver, on the same
   vehicle. Loading and unloading take 5 minutes each *(my estimate, unverified)*.
4. Travel time is the one matching uses: straight line at 25 km/h.
5. A match that no vehicle could serve (too late, too far, too big for one vehicle, no
   suitable vehicle, or no room before the deadline) is marked `dropped` and listed for the
   coordinator (FR-19). Its food returns to the batch for the next matching run, and is not
   offered to the same receiver again (FR-17).
6. A match that could be served, but whose receiver does not open within 3 hours, **waits**
   for a later run and is listed as waiting, so no vehicle is tied up overnight *(my call)*.
7. A match the search finds no room for also waits, if a later opening before its deadline
   could still serve it *(my call)*.
8. The vehicle, pickup time and drop-off time are saved on the match. These are three new
   database columns, so an older database file must be rebuilt.

## Screens

- **Coordinator, Routes:** a Plan routes button; one table per vehicle (time, pick up or drop
  off, place, food, quantity, deliver by); the waiting and dropped matches; "Nothing accepted
  yet." when there is nothing to show. A stop leaves the table once its delivery is confirmed.
- **Supplier, My donations:** "Pickup 14:10, Sample Van 2" on each planned match, and "not
  planned yet" on an open batch with none.

## Known limits

- Nothing tracks vehicles: planned times are assumed to happen, and a vehicle that has
  finished its stops is assumed to be back at its base.
- New work only follows a vehicle's last planned stop. It never fills an earlier gap.
- The search is a quick method that favours people's food; it does not prove its plan is the
  best.

## Left to the builder

- `route/routing.py` plans from plain records with no database, like `match/assignment.py`;
  a second small module reads and writes the store, like `match/runs.py`.
- The search stops after 8 s at the latest.
- The 3-hour and 5-minute values are named constants.

## Done when

Tests show every planned route meets the goals above; the sample data plans in under 10 s;
suppliers see pickup times; `requirement.md`, `design.md`, `plan.md` and `README.md` match.
