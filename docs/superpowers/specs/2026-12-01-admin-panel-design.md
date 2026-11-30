# Phase 10: the Admin panel (design)

**Status: built, 2026-12-01. Used in a browser on the Supabase database (adding and removing a
donor, the tabs, a phone-width screen) and on the open local demo (making an account). Not tried
on a real phone.** Requirements: FR-34 to FR-36 in [requirement.md](../../../requirement.md).

## Intent

Managing the data meant editing CSV files or typing SQL. An admin needs to add a supplier, take
out a mistake, make a login and see what the database holds, from the app itself.

## Decisions

| Question | Choice | Why |
|---|---|---|
| Who | A new role, **Admin**, with demo logins `admin1` and `admin2` (schema 6) | The hosted app signs people in (see [hosting and logins](2026-12-01-hosting-and-login-design.md)); an admin is one more role. In the open local demo it is in the role menu like the others. |
| What it manages | Donors, receivers and vehicles; accounts; removing a batch; dropping an offer or delivery; what the database holds, with a CSV export | "Overall data". |
| One form per table? | No: one set of forms, built from a spec in `store/manage.py` | Donors, receivers and vehicles share add, change and remove. The database's own rules still do the checking; the spec only draws the inputs and words the refusals. |
| Tabs | Overview, Donors, Receivers, Vehicles, Accounts, Food and matches. The chosen tab is remembered and only it is drawn | Every tab reads the database, and on Supabase six tabs on every click is slow. It also keeps the admin on the tab after a change. |
| A reset to the sample data | Not in the panel | It would wipe every account, including the admin's own. `python -m store.db` stays on the command line. |
| An audit log, and importing a CSV | Not built | A shared admin login would not name a person, and `python -m store.db` already loads CSV files. |

## What each tab does

- **Overview:** counts of donors, receivers, vehicles, batches, matches and accounts, what is
  in each (by type, status or role), which database this is (the file, or the Supabase host
  and schema, never the password) and a CSV download for each data table. Accounts are never
  exported.
- **Donors, Receivers, Vehicles:** the rows in a table, then **Add** and **Change or remove**.
  A change is a form with a Save button. A removal needs a tick, then a button.
- **Accounts:** every account with its role, what it acts for and whether it is locked. Make an
  account (the app makes the password and shows it once), give an account a new password,
  unlock it, remove it.
- **Food and matches:** batches and offers, newest first. Remove a batch with its offers. Drop
  an offer or a delivery that has not happened.

## Rules that protect deliveries

A change that would break a match is refused, in words, and the row is left as it was.

- A receiver's **type** and a vehicle's **use** are fixed once made: moving a receiver between
  tiers, or a van between food and compost, would break matches already made. Add a new one.
- While a delivery is planned for a vehicle, its **capacity** and **insulation** are fixed. Its
  name and start place can change. The screen greys these fields out and names them.
- A donor, receiver or vehicle that is part of a batch, offer or delivery cannot be removed,
  and nor can one an account acts for. There is no "inactive" flag yet.
- A batch with food a receiver confirmed stays: the waste-avoided total counts it.
- A delivery whose food is already on the van cannot be dropped.
- You cannot remove the account you are signed in with, or the last admin.

## Safety

- Table and column names in SQL come only from the spec in `store/manage.py`; every value is
  bound, never joined into the SQL.
- A refusal holds no stored name, so a name such as `**x** [y](http://z)` cannot become
  Markdown or a link. Names are drawn in tables, pickers and `st.text`.
- Passwords are made by the app, shown once and kept only as a salted hash. Usernames are
  limited to letters, digits, dots and dashes.
- A CSV cell that starts like a spreadsheet formula (`=`, `+`, `-`, `@`) is exported as plain
  text, so a sheet never runs it.
- The screen is reached only through an Admin account when logins are on. Like the other
  screens, the functions behind it do not check who calls them.

## Limits

- No log of who changed what. `admin1` and `admin2` are shared demo logins, so a log would not
  name a person anyway.
- One row is changed at a time. There is no import and no bulk edit.
- A row with history cannot be retired, only left alone, until there is an inactive flag.
- The demo admin logins can change and delete everything the app holds: give them only to
  people who may.
- A phone-width screen was checked in a browser (five roles fit in one row at 375 px).
