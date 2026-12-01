# sur⁺

Surplus Food Redistribution Matching (MoFPI), an AI social impact project. Surplus food from kitchens, banquets and events is
matched to NGOs, animal shelters and compost units before it spoils, with pickup
routes and a waste-avoided counter.

## Status

Design approved. On sample data the app covers the whole flow: post surplus, run matching,
accept, give each NGO's driver its pickups from a suggested plan with a map and directions,
confirm received, and count the waste avoided. A typed message
can fill the post form, read by a model on the computer or by word rules. A photo can suggest
the category and veg or non-veg, with the optional photo packages. With the voice packages, a
supplier can say several foods at once in English, Tamil or Hindi and post them after checking. The screens are black,
white and grey ([design.md](design.md)).

- Run it: commands in [skill.md](skill.md)
- What to build: [requirement.md](requirement.md)
- Plan and open questions: [plan.md](plan.md)
- Original idea: [gemini-code-1796016613835.md](gemini-code-1796016613835.md)

## Planned stack

- Python
- OR-Tools (routing) and PuLP (matching)
- Streamlit (UI)

## Planned first build

1. Load donors, receivers and vehicles from CSV (synthetic sample data).
2. Shelf-life lookup by food category, tier and temperature gives an expiry deadline.
3. PuLP assignment: tier, capacity, travel time within shelf-life, diet, thermal fit.
4. OR-Tools pickup-and-delivery plans, which the coordinator accepts for each driver.
5. Streamlit app with Supplier, Receiver and Coordinator interfaces, and a waste-avoided
   counter.
