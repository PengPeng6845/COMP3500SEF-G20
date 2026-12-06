"""
db.py -- Database schema (Harbour LMS / COMP 3500SEF Group 20)

Per requirements v3, this file is the "Database Structure" module:
  1. Tables, column constraints, foreign keys, indexes, triggers (Chapter 6 + 3.8 formats)
  2. Connection and transaction helper functions

Sample data lives in db_seed.py (a separate module); this file only defines the schema.

Usage:
  python db.py                       # (re)create an empty lms.db schema
  from db import get_conn, transaction
  LMS_DB=/path/to/x.db python db.py  # override the database path via env var
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.environ.get(
    "LMS_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "lms.db"),
)

# Enumerated values (3.8.4)
APPT_STATUSES = ("REQUESTED", "CONFIRMED", "CHECKED_IN", "IN_SERVICE",
                 "COMPLETED", "CANCELLED", "NO_SHOW")
TICKET_STATUSES = ("WAITING", "CALLED", "IN_SERVICE", "DONE", "SKIPPED")
DOCK_STATUSES = ("FREE", "BUSY")
DOCK_TYPES = ("DRY", "COLD", "BULK")
USER_ROLES = ("OPERATOR", "SUPERVISOR", "ADMIN")
USER_STATUSES = ("ACTIVE", "SUSPENDED")
NOTIF_KINDS = ("BOOKING_CONFIRMED", "REMINDER", "QUEUE_CALLED",
               "NO_SHOW_WARNING", "RESCHEDULED")
NOTIF_CHANNELS = ("email", "sms", "in_app")


def _in(values):
    """Turn a tuple into a SQL IN list string: ('A', 'B')."""
    return "(" + ", ".join("'%s'" % v for v in values) + ")"


# -- Connection and transaction helpers -----------------------------------
def get_conn():
    """Open a connection (foreign keys enabled, rows accessible like dicts)."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(conn):
    """with transaction(conn) as c: ...  -> commit on success, rollback on error."""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


# -- Tables --------------------------------------------------------------
SCHEMA = f"""
PRAGMA foreign_keys = ON;

CREATE TABLE warehouses (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE CHECK (code GLOB '[A-Z][A-Z]-[A-Z][A-Z]'),
    name TEXT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE docks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    code         TEXT NOT NULL
                 CHECK (code GLOB 'D[0-9]*-[0-9]*'
                        AND code NOT GLOB 'D*[^0-9-]*'
                        AND code NOT GLOB '*-*-*'),
    dock_type    TEXT NOT NULL CHECK (dock_type IN {_in(DOCK_TYPES)}),
    status       TEXT NOT NULL DEFAULT 'FREE' CHECK (status IN {_in(DOCK_STATUSES)}),
    UNIQUE (warehouse_id, code)
);

CREATE TABLE services (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE,
    duration_min INTEGER NOT NULL CHECK (duration_min BETWEEN 5 AND 480),
    dock_type    TEXT NOT NULL CHECK (dock_type IN {_in(DOCK_TYPES)})
);

CREATE TABLE clients (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
    company TEXT NOT NULL CHECK (length(company) BETWEEN 1 AND 80),
    contact TEXT NOT NULL CHECK (length(contact) BETWEEN 1 AND 40),
    phone   TEXT CHECK (phone IS NULL OR length(phone) BETWEEN 8 AND 20)
);

CREATE TABLE users (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    email        TEXT NOT NULL UNIQUE
                 CHECK (email = lower(email) AND email GLOB '*@*' AND length(email) <= 120),
    role         TEXT NOT NULL CHECK (role IN {_in(USER_ROLES)}),
    warehouse_id INTEGER REFERENCES warehouses(id),
    status       TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN {_in(USER_STATUSES)})
);

CREATE TABLE appointments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ref           TEXT NOT NULL UNIQUE
                  CHECK (ref GLOB 'APT-[0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]'),
    client_id     INTEGER NOT NULL REFERENCES clients(id),
    warehouse_id  INTEGER NOT NULL REFERENCES warehouses(id),
    dock_id       INTEGER REFERENCES docks(id),
    service_id    INTEGER NOT NULL REFERENCES services(id),
    slot_start    TEXT NOT NULL
                  CHECK (slot_start GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]'),
    slot_end      TEXT NOT NULL
                  CHECK (slot_end GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]'),
    plate         TEXT NOT NULL
                  CHECK (plate NOT GLOB '*[^A-Z0-9]*' AND length(plate) BETWEEN 4 AND 8),
    weight_kg     REAL CHECK (weight_kg IS NULL OR (weight_kg >= 0.1 AND weight_kg <= 30000)),
    fee           REAL CHECK (fee IS NULL OR (fee >= 0 AND fee <= 999999)),
    origin        TEXT,
    destination   TEXT,
    note          TEXT CHECK (note IS NULL OR length(note) <= 200),
    status        TEXT NOT NULL DEFAULT 'REQUESTED' CHECK (status IN {_in(APPT_STATUSES)}),
    created_at    TEXT NOT NULL,
    checked_in_at TEXT,
    completed_at  TEXT,
    CHECK (slot_end > slot_start)
);

CREATE TABLE queue_tickets (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER NOT NULL REFERENCES appointments(id),
    number         TEXT NOT NULL UNIQUE
                   CHECK (number GLOB 'Q[0-9][0-9][0-9][0-9]-[0-9][0-9]'),
    issued_at      TEXT NOT NULL,
    called_at      TEXT,
    started_at     TEXT,
    closed_at      TEXT,
    status         TEXT NOT NULL DEFAULT 'WAITING' CHECK (status IN {_in(TICKET_STATUSES)})
);

CREATE TABLE notifications (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER NOT NULL REFERENCES appointments(id),
    kind           TEXT NOT NULL CHECK (kind IN {_in(NOTIF_KINDS)}),
    channel        TEXT NOT NULL DEFAULT 'in_app' CHECK (channel IN {_in(NOTIF_CHANNELS)}),
    sent_at        TEXT NOT NULL
);

CREATE TABLE events (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    entity    TEXT NOT NULL,
    entity_id INTEGER NOT NULL,
    action    TEXT NOT NULL,
    actor     TEXT NOT NULL,
    ts        TEXT NOT NULL,
    note      TEXT
);

-- General indexes
CREATE INDEX ix_appt_status  ON appointments(status);
CREATE INDEX ix_appt_slot    ON appointments(slot_start);
CREATE INDEX ix_appt_plate   ON appointments(plate);
CREATE INDEX ix_appt_client  ON appointments(client_id);
CREATE INDEX ix_ticket_status ON queue_tickets(status);
CREATE INDEX ix_events_entity ON events(entity, entity_id, ts);
CREATE INDEX ix_notif_appt   ON notifications(appointment_id);

-- At most one OPEN queue ticket per appointment (WAITING / CALLED / IN_SERVICE)
CREATE UNIQUE INDEX ux_ticket_open
    ON queue_tickets(appointment_id)
    WHERE status IN ('WAITING', 'CALLED', 'IN_SERVICE');

-- events is append-only (3.7): block UPDATE / DELETE via triggers
CREATE TRIGGER trg_events_no_update
BEFORE UPDATE ON events
BEGIN
    SELECT RAISE(ABORT, 'events is append-only: UPDATE not allowed');
END;

CREATE TRIGGER trg_events_no_delete
BEFORE DELETE ON events
BEGIN
    SELECT RAISE(ABORT, 'events is append-only: DELETE not allowed');
END;
"""


def init_db(verbose=True):
    """(Re)create the database schema (deletes any existing file). Run db_seed.py for sample data."""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
    if verbose:
        print("Database schema created:", DB_PATH)


if __name__ == "__main__":
    init_db()
