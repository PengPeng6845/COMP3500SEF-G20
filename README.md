# Harbour LMS

Logistics Management System for warehouse dock appointments and daily queue operations.

Harbour LMS replaces phone-based dock booking with a single web application: a client
books a slot, the vehicle is checked in at the gate and receives a queue number, the
operator calls it to a free dock, and every status change is appended to an audit trail
that the reports are calculated from.

## Status

| Area | State |
| --- | --- |
| Sign-in and sign-out `/login`, `/logout` | working |
| Operations dashboard `/` | working |
| Appointments list, detail, audit trail, state actions `/appointments` | working |
| Queue board, call next, ticket actions `/queue` | working |
| User management, suspend and restore `/admin` | working |
| Reports `/reports` | working |

Acceptance tests: 16 tests covering T-01 to T-11, all passing.

## Features

- Booking management with unique references in the form `APT-YYYY-NNNN`
- State machine with six actions (confirm, check in, start work, complete, no-show, cancel)
  and nine legal transitions; every other transition is rejected
- Gate check-in that issues a daily queue ticket `QMMDD-NN` in the same transaction
- Dock assignment restricted by warehouse, dock type and slot overlap
- Append-only audit trail on every booking, including the queue ticket events
- Notifications written on confirmation, queue call and no-show
- Dashboard with today's bookings, queue length, dock utilisation and on-time rate
- Reports with status distribution, completion per warehouse and average wait
- Account sign-in for `OPERATOR`, `SUPERVISOR` and `ADMIN`; the role comes from the
  signed-in user record, and navigation plus the admin/report routes are filtered by it.

## Requirements

- Python 3.10 or newer
- Flask 3
- SQLite, included with the Python standard library

## Quick Start

Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

On macOS and Linux:

```bash
python -m venv venv
source venv/bin/activate
```

Install the dependency:

```bash
pip install -r requirements.txt
```

Create the database and fill the demo data:

```bash
python db.py
```

Start the application:

```bash
python app.py
```

Open `http://127.0.0.1:5000`. The app redirects to `/login`; sign in with one of the
demo accounts below.

### Demo accounts

| Role | Username | Password |
| --- | --- | --- |
| Warehouse operator (gate) | `operator1` | `gate1234` |
| Warehouse operator (dock) | `operator2` | `dock1234` |
| Supervisor | `supervisor` | `super1234` |
| Administrator | `admin` | `admin1234` |
| Suspended account (cannot sign in) | `old` | `old1234` |

The demo passwords are generated with `generate_password_hash()` in `db_seed.py`; the
database stores only the hash, never the plain password. Usernames are separate from the
contact email address. Change the demo accounts in `db_seed.py` and run
`python db.py --reset` to rebuild them.

On Windows `start.bat` does the three steps above in one go: it finds Python,
creates the database when `lms.db` is missing, starts the server and opens the
browser. Add `--no-browser` to skip the browser. Close the window or press
Ctrl+C to stop the server.

`python db.py` creates the schema and fills the demo data on the first run. Later runs
keep the existing database. Use `python db.py --reset` to rebuild it from scratch, or
`python db_seed.py` to rebuild and reseed in one step.

## Routes

| Page | URL |
| --- | --- |
| Sign in | `/login` (GET form, POST credentials) |
| Sign out | `/logout` (POST) |
| Operations dashboard | `/` |
| Appointment list | `/appointments` |
| Appointment detail and audit trail | `/appointments/<id>` |
| Appointment actions | `/appointments/<id>/<action>` |
| Queue board | `/queue` |
| Call next vehicle | `/queue/call-next` |
| Queue ticket actions | `/queue/<id>/<action>` |
| User management | `/admin` |
| User actions | `/admin/<id>/<action>` |
| Reports | `/reports` |

Appointment actions are `confirm`, `checkin`, `start`, `complete`, `noshow`, `cancel`
and `dock`. Every action is a POST; anything outside the state machine is refused with a
message and writes nothing.

## Project Structure

```
COMP3500SEF-G20/
|-- app.py                  Application entry, sign-in and sign-out, filters
|-- start.bat               Windows launcher: database, server, browser
|-- db.py                   Schema, indexes, triggers, connection helpers
|-- db_seed.py              Deterministic demo data
|-- requirements.txt        Python dependencies
|-- .gitignore              Excludes lms.db, __pycache__ and virtual environments
|-- README.md               This file
|-- STATUS.txt              Delivery notes
|-- lms.db                  SQLite database, generated and not committed
|-- views/
|   |-- common.py           Connection, event writer, time helpers
|   |-- appointments.py     List, detail, state actions, dock assignment
|   |-- queue.py            Queue board, call next, ticket actions
|   |-- admin.py            User list, suspend and restore
|   |-- dashboard.py        Operations board metrics
|   `-- reports.py          Status, completion and wait statistics
|-- templates/
|   |-- base.html           Shared layout, account panel, navigation, flash messages
|   |-- login.html          Sign-in form
|   |-- dashboard.html      Operations board
|   |-- appointments.html   Booking list with filters
|   |-- appointment.html    Booking detail, actions, audit trail, notifications
|   |-- queue.html          Queue board with three columns
|   |-- admin.html          User management
|   `-- reports.html        Report tables
|-- static/
|   `-- app.css             Shared stylesheet
|-- tests/
|   `-- test_app.py         Acceptance tests T-01 to T-11
`-- docs/
    |-- requirements.md     Functional and non-functional requirements
    |-- design.md           Architecture, state machines, data model
    |-- testing_guide.md    Test strategy and walkthrough
    `-- diagrams/           PlantUML and Mermaid sources plus rendered images
```

## Data Model

Nine tables: `warehouses`, `docks`, `services`, `clients`, `users`, `appointments`,
`queue_tickets`, `notifications`, `events`.

- Booking states: `REQUESTED`, `CONFIRMED`, `CHECKED_IN`, `IN_SERVICE`, `COMPLETED`,
  `CANCELLED`, `NO_SHOW`
- Queue states: `WAITING`, `CALLED`, `IN_SERVICE`, `DONE`, `SKIPPED`
- Dock states: `FREE`, `BUSY`; dock types: `DRY`, `COLD`, `BULK`
- Roles: `OPERATOR`, `SUPERVISOR`, `ADMIN`; account states: `ACTIVE`, `SUSPENDED`
- Nine legal appointment transitions; every other transition is rejected in code and tested
- Naming: reference `APT-YYYY-NNNN`, queue number `QMMDD-NN`, dock code `D1-2`,
  warehouse code `HK-KC`

`events` is append-only; database triggers reject `UPDATE` and `DELETE` on it. A partial
unique index allows at most one open queue ticket per booking.

`docs/diagrams/data_dictionary.md` documents every column and the demo content.

## Demo Data

`db_seed.py` uses a fixed random seed, so the same day produces the same rows on every
machine.

- 1 warehouse `HK-KC`, 6 docks: three dry, two cold chain, one bulk
- 4 services with their own duration and dock type
- 8 clients and 5 users, one of them suspended
- 21 days of history and 14 days of upcoming bookings, Sundays skipped
- A fixed scenario for today: completed work, two jobs in service, one called ticket,
  three waiting tickets, one no-show, plus confirmed and requested bookings later
- 302 bookings, 197 queue tickets, 466 notifications and 2625 audit events in total

## Running Tests

```bash
python -m unittest tests.test_app -v
```

Single scenario:

```bash
python -m unittest tests.test_app.T04_ConfirmAppointmentTest -v
```

`run_tests.py` runs the whole suite and exits non-zero on failure.

The tests create their own temporary database, so they never touch `lms.db`.

## Configuration

- `db.py` and `app.py` both read the database path from `LMS_DB`, defaulting to
  `lms.db` next to the source files.
- `app.py` uses `LMS_SECRET_KEY` for session signing when set, otherwise a random
  per-process key. Debug mode is off by default; set `LMS_DEBUG=1` for development.
- Timestamps use `Asia/Hong_Kong`; the helper is `now_text()` in `views/common.py`.
- The on-time grace period is 15 minutes, defined in `views/dashboard.py`.

## Troubleshooting

Database in an unexpected state, rebuild it:

```bash
python db.py --reset
```

Port 5000 already in use:

```bash
netstat -ano | findstr :5000
taskkill /PID <process_id> /F
```

`ModuleNotFoundError: flask`, activate the virtual environment and reinstall:

```bash
pip install -r requirements.txt
```

`no such table: appointments`, the database was never created or is in the wrong folder:

```bash
python db.py
```

The server prints `Database is locked` under heavy parallel writes. SQLite serialises
writers by design; version 1 targets a single operator session.

## Team

Coursework for COMP 3500SEF, Group 20. Module ownership follows the requirements
document.

| Member | Module | Files |
| --- | --- | --- |
| A | Database structure | `db.py`, `views/common.py`, ER diagram |
| B | Appointment module | `views/appointments.py`, `templates/appointments.html`, `templates/appointment.html` |
| C | Queue and accounts | `views/queue.py`, `templates/queue.html`, `views/admin.py`, `templates/admin.html` |
| D | Dashboard and reports | `views/dashboard.py`, `views/reports.py`, `templates/dashboard.html`, `templates/reports.html` |
| E | Demo data | `db_seed.py`, data dictionary |
| F | Layout and styling | `templates/base.html`, `static/app.css` |
| G | Entry, tests and delivery | `app.py`, `tests/test_app.py`, `docs/`, `README.md` |

## Documentation

- `docs/requirements.md` functional requirements FR-01 to FR-07
- `docs/design.md` layering, state machines, data model
- `docs/testing_guide.md` test strategy and per-test walkthrough
- `docs/diagrams/` use cases, state machines, ER diagram, data dictionary

## License

Academic project for COMP 3500SEF. All rights reserved.
