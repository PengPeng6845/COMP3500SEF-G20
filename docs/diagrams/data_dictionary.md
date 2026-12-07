# Harbour LMS data dictionary (demo data)

The demo data is written by `db_seed.py`. This document describes the columns of the nine tables and the fixed content that the demo database always contains. The table structure follows chapter 6 and section 3.8 of the requirements; `db.py` creates the schema and then calls `seed(conn)`.

## How it is loaded

The tables may be uncommitted or committed; the only requirement is that the nine tables exist and `warehouses` is empty:

```python
from db_seed import seed
seed(conn)
```

`seed` commits on success. When `warehouses` already holds rows it prints a notice, returns `False` and does not seed again. To start over, delete `lms.db` and run `python db.py`.

Randomness comes only from `random.Random(350020)`; the global `random` module is never touched. "Today" is the date in `Asia/Hong_Kong` (UTC+8). On the same day, the same code produces the same rows on every machine. A date can be passed in to reproduce a given day: `seed(conn, date(2026, 12, 4))`.

## What the demo database contains

| Item | Content |
| --- | --- |
| Warehouse | 1: `HK-KC` Kwai Chung Warehouse, Hong Kong |
| Docks | 6: `D1-1` `D1-2` `D1-3` DRY, `D1-4` `D1-5` COLD, `D1-6` BULK. A dock running a job is `BUSY`, the others are `FREE` |
| Services | Standard Unloading 45 min / DRY, Express Cross-dock 30 min / DRY, Cold Chain Unloading 60 min / COLD, Bulk Palletizing 90 min / BULK |
| Clients | 8 companies, listed below |
| Users | Gate operator `operator1`, dock operator `operator2`, supervisor `supervisor` and administrator `admin`, all `ACTIVE`. A fifth operator, `old`, is `SUSPENDED` and has one `SUSPENDED` event |
| History | 21 days before today. Sundays are skipped; on every other day each dock has one job at 08:30 and one at 13:30 |
| Future | 14 days after today. Sundays are skipped; on every other day each dock has one job at 10:00, with status `REQUESTED` or `CONFIRMED` |
| Today | The 14 fixed rows below; no randomness is used |

With 2026-12-04 as today the database holds 302 appointments, 197 queue tickets, 466 notifications and 2625 events. History is roughly 75% on-time completions, 10% late completions (`completed_at` after `slot_end` plus the 15 minute grace) and the rest cancelled or no-show. On another date the weekday layout shifts the history counts; today's scenario never changes.

A service always uses a dock of the same type. Slots on one dock never overlap. Plates are stored in upper case with spaces and hyphens removed. A booking reference is `APT-YYYY-NNNN`; a queue number is `QMMDD-NN`, restarting at 01 every day.

Notifications are written with channel `in_app` only. `BOOKING_CONFIRMED` is written when a booking is confirmed, `QUEUE_CALLED` when a ticket is called, `NO_SHOW_WARNING` on a no-show or a skipped ticket, and `RESCHEDULED` only on today's rescheduled booking. `REMINDER` is reserved for v1.1 and never produced by the demo data. Every status change has a matching row in `events`, which is append-only.

When a table lacks `weight_kg`, `fee`, `origin`, `destination`, `note` or `phone`, the seed skips that column; when the column exists and is required, it is filled. `fee` comes from section 3.8.3 of the requirements and is not part of the ER diagram.

### Clients

| Name | Company | Contact | Phone |
| --- | --- | --- | --- |
| Chan Hiu Tung | Pearl River Electronics Ltd | Ms. Chan | 9123 4471 |
| Lee Chun Kit | Harbour Bay Logistics | Mr. Lee | 6234 1108 |
| Cheung Wing Sze | New Territories Cold Chain | Ms. Cheung | 9340 2281 |
| Wong Chi Keung | Victoria Bulk Trading | Mr. Wong | 5128 7740 |
| Lau Ka Ho | Tsing Yi Express | Mr. Lau | 6651 3092 |
| Chow Hoi Lam | Kwun Tong Hardware | Ms. Chow | 9782 4415 |
| Ng Kai Ming | Sha Tin Foods | Mr. Ng | 5430 8861 |
| Cheng Wai Yin | Tuen Mun Building Supplies | Ms. Cheng | 6127 5503 |

### Today's scenario

The month and day inside a queue number follow "today"; the table shows the numbers for 2026-12-04. Call Next should pick the earliest signed-in `WAITING` ticket: `Q1204-08`, Tuen Mun Building Supplies, `TM2844`, dock `D1-1`. At that moment `D1-2` and `D1-4` are `BUSY`.

| Slot | Dock | Plate | Company | Service | Booking status | Queue ticket |
| --- | --- | --- | --- | --- | --- | --- |
| 08:00-08:45 | D1-2 | CH1008 | Harbour Bay Logistics | Standard Unloading | NO_SHOW | - |
| 08:00-08:45 | D1-1 | HG2001 | Pearl River Electronics Ltd | Standard Unloading | COMPLETED | Q1204-01 DONE |
| 08:00-09:30 | D1-6 | VB6600 | Victoria Bulk Trading | Bulk Palletizing | COMPLETED | Q1204-02 DONE |
| 08:15-09:00 | D1-3 | CH4182 | Harbour Bay Logistics | Standard Unloading | COMPLETED (late) | Q1204-03 DONE |
| 09:30-10:00 | D1-1 | TY2291 | Tsing Yi Express | Express Cross-dock | CHECKED_IN | Q1204-04 SKIPPED |
| 10:00-10:45 | D1-2 | KT7350 | Kwun Tong Hardware | Standard Unloading | IN_SERVICE | Q1204-05 IN_SERVICE |
| 10:00-11:00 | D1-4 | CL9012 | New Territories Cold Chain | Cold Chain Unloading | IN_SERVICE | Q1204-06 IN_SERVICE |
| 11:00-12:00 | D1-5 | ST1568 | Sha Tin Foods | Cold Chain Unloading | CHECKED_IN | Q1204-07 CALLED |
| 12:00-12:45 | D1-1 | TM2844 | Tuen Mun Building Supplies | Standard Unloading | CHECKED_IN | Q1204-08 WAITING |
| 12:30-13:15 | D1-3 | HG8843 | Pearl River Electronics Ltd | Standard Unloading | CHECKED_IN | Q1204-09 WAITING |
| 13:00-14:30 | D1-6 | VB2290 | Victoria Bulk Trading | Bulk Palletizing | CHECKED_IN | Q1204-10 WAITING |
| 13:00-14:00 | D1-4 | CL5521 | New Territories Cold Chain | Cold Chain Unloading | CONFIRMED (rescheduled) | - |
| 14:00-14:30 | D1-2 | TY6604 | Tsing Yi Express | Express Cross-dock | CONFIRMED | - |
| 14:00-15:00 | D1-5 | ST7730 | Sha Tin Foods | Cold Chain Unloading | REQUESTED | - |

## Tables

Timestamps are stored as text in `yyyy-MM-dd HH:mm` (no seconds, matching the slot check in `db.py`); the time zone is Hong Kong local time and no time zone column is stored. The `id` primary key is assigned by the database and cannot be set by a user.

### warehouses

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| code | TEXT | yes | Warehouse code, unique. Two letters for the region, a hyphen, two letters for the site, upper case, no spaces. Example: `HK-KC` |
| name | TEXT | yes | Warehouse name. Example: Kwai Chung Warehouse |
| city | TEXT | yes | City. Example: Hong Kong |

Version 1 uses a single warehouse.

### docks

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| warehouse_id | INTEGER | yes | Foreign key to warehouses.id. `code` is unique within a warehouse |
| code | TEXT | yes | Dock code, `D` plus the warehouse number, a hyphen and the dock number. Example: `D1-2` |
| dock_type | TEXT | yes | `DRY`, `COLD` or `BULK` |
| status | TEXT | yes | `FREE` when idle, `BUSY` while a job runs. Switched by start work and complete work |

### services

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| name | TEXT | yes | Service name. Example: Standard Unloading |
| duration_min | INTEGER | yes | Default job time, 5 to 480 minutes. `slot_end = slot_start + duration_min` |
| dock_type | TEXT | yes | The assigned dock must have the same type: `DRY`, `COLD` or `BULK` |

### clients

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| name | TEXT | yes | Client name, 1 to 60 characters. Example: Chan Hiu Tung |
| company | TEXT | yes | Company name, 1 to 80 characters. Example: Pearl River Electronics Ltd |
| contact | TEXT | yes | Contact person, 1 to 40 characters. Example: Ms. Chan |
| phone | TEXT | no | 8 to 20 characters with at least 8 digits; spaces, `+`, `-` and brackets are allowed |

### users

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| name | TEXT | yes | Display name, also written to `events.actor` |
| username | TEXT | yes | Lower case, unique sign-in name, 3–40 characters; letters, digits, `.`, `_` and `-` |
| email | TEXT | yes | Contact address, lower case, unique, at most 120 characters. Not used for sign-in |
| password_hash | TEXT | yes | Werkzeug password hash; the plain password is never stored |
| role | TEXT | yes | `OPERATOR`, `SUPERVISOR` or `ADMIN` |
| warehouse_id | INTEGER | yes | Foreign key to warehouses.id |
| status | TEXT | yes | `ACTIVE` or `SUSPENDED`. Suspend and reactivate are done by the administrator and written to events |

Each demo account signs in at `/login` with its username and password; the application
stores only the Werkzeug password hash. `old` is `SUSPENDED` and cannot sign
in; the other four are `ACTIVE`. The suspension event was written by `admin`.

### appointments

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| ref | TEXT | yes | Booking reference, unique, immutable. `APT-YYYY-NNNN`, example `APT-2026-0224` |
| client_id | INTEGER | yes | Foreign key to clients.id |
| warehouse_id | INTEGER | yes | Foreign key to warehouses.id |
| dock_id | INTEGER | no | Foreign key to docks.id. Every demo booking has a dock |
| service_id | INTEGER | yes | Foreign key to services.id |
| slot_start | TEXT | yes | Start of the slot |
| slot_end | TEXT | yes | End of the slot. It must not overlap another active booking on the same dock |
| plate | TEXT | yes | Plate, 4 to 8 characters, only `A-Z` and `0-9`. Example: `HG2001` |
| origin | TEXT | yes | Origin, 1 to 60 characters |
| destination | TEXT | yes | Destination, 1 to 60 characters, different from the origin |
| weight_kg | REAL | yes | 0.1 to 30000, at most one decimal |
| status | TEXT | yes | See the booking states below |
| created_at | TEXT | yes | Creation time |
| checked_in_at | TEXT | no | Check-in time. Set for `CHECKED_IN`, `IN_SERVICE` and `COMPLETED` |
| completed_at | TEXT | no | Completion time. Set only for `COMPLETED` |
| note | TEXT | no | At most 200 characters. The rescheduled booking holds "Rescheduled to the current slot" |

`fee` (Hong Kong dollars, at most two decimals) is written only when the table has that column.

Only the transitions below are allowed; anything else is rejected:

| State | Meaning | Can move to |
| --- | --- | --- |
| REQUESTED | Created, not confirmed yet | CONFIRMED, CHECKED_IN, CANCELLED |
| CONFIRMED | Confirmed, waiting for arrival | CHECKED_IN, CANCELLED, NO_SHOW |
| CHECKED_IN | Checked in with a queue ticket | IN_SERVICE, NO_SHOW |
| IN_SERVICE | A job is running, the dock is BUSY | COMPLETED |
| COMPLETED | Finished | - |
| CANCELLED | Cancelled; not allowed after check-in | - |
| NO_SHOW | Grace period expired without arrival | - |

A booking is on time when `completed_at` is no later than `slot_end` plus 15 minutes.

### queue_tickets

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| appointment_id | INTEGER | yes | Foreign key to appointments.id. A booking has at most one open ticket (`WAITING`, `CALLED`, `IN_SERVICE`) |
| number | TEXT | yes | `QMMDD-NN`, example `Q1204-08`. The daily sequence follows check-in order and restarts at 01 every day |
| issued_at | TEXT | yes | Issue time, equal to the booking's `checked_in_at` |
| called_at | TEXT | no | Call time. Set from `CALLED` onwards |
| started_at | TEXT | no | Work start time. Set for `IN_SERVICE` and `DONE` |
| closed_at | TEXT | no | Closing time. For `DONE` it equals `completed_at`; for `SKIPPED` it is the skip time |
| status | TEXT | yes | `WAITING`, `CALLED`, `IN_SERVICE`, `DONE` or `SKIPPED` |

Queue states: `WAITING` to `CALLED` to `IN_SERVICE` to `DONE`. `WAITING` or `CALLED` may move to `SKIPPED`.

### notifications

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| appointment_id | INTEGER | yes | Foreign key to appointments.id |
| kind | TEXT | yes | `BOOKING_CONFIRMED`, `REMINDER`, `QUEUE_CALLED`, `NO_SHOW_WARNING` or `RESCHEDULED` |
| channel | TEXT | yes | `email`, `sms` or `in_app`. Version 1 writes `in_app` only |
| sent_at | TEXT | yes | Write time. There is no manual editing |

### events

| Column | Type | Required | Description |
| --- | --- | --- | --- |
| id | INTEGER | yes | Primary key |
| entity | TEXT | yes | Target type: `appointment`, `queue_ticket`, `dock`, and `user` for account management |
| entity_id | INTEGER | yes | Id of that target |
| action | TEXT | yes | A state name, or an action code such as `DOCK_ASSIGNED` or `RESCHEDULED` |
| actor | TEXT | yes | Name of the person acting. The demo data uses `operator1` (gate), `operator2` (dock) and `supervisor` (confirmation and reschedule) |
| ts | TEXT | yes | Time of the change |
| note | TEXT | no | Description. Examples: dock D1-1 assigned, gate check-in, work completed |

The table is append-only. The audit trail on an appointment page is every row with `entity = 'appointment'` and `entity_id` equal to that booking, ordered by `ts` and `id`.

## Relationships

- Warehouse 1 to N docks, users and bookings
- Client 1 to N bookings
- Service 1 to N bookings
- Dock 1 to N bookings
- Booking 1 to 0..1 open queue ticket; the ticket is kept after it is done or skipped
- Booking 1 to N notifications
- Changes to bookings, queue tickets, docks and users are each 1 to N events
