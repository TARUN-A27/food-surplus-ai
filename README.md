# Surplus Food Redistribution Matching (MoFPI)

AI social impact project. Surplus food from kitchens, banquets and events is
matched to NGOs and shelters before it spoils, with pickup routes and a
waste-avoided counter.

## Status

Brainstorming and spec only. No product code yet.

- Problem and full spec: [gemini-code-1796016613835.md](gemini-code-1796016613835.md)

## Planned stack

- Python
- OR-Tools (routing) and PuLP (matching)
- Streamlit (UI)

## Planned first build (not started)

1. Load donors, NGOs and vehicles from CSV (synthetic sample data).
2. Shelf-life lookup by food category and temperature gives an expiry deadline.
3. PuLP assignment: capacity, travel time within shelf-life, diet, thermal fit.
4. OR-Tools pickup-and-delivery routes for accepted matches.
5. Streamlit app with Supplier, NGO and Coordinator interfaces, and a waste-avoided counter.
