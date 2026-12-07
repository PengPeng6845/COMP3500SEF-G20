from __future__ import annotations

import os
import sqlite3
import sys
from contextlib import contextmanager

DB_PATH = os.environ.get(
    "LMS_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "lms.db"),
)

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
    return "(" + ", ".join("'%s'" % v for v in values) + ")"


def get_conn(path=None):
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(conn):
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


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
    phone   TEXT CHECK (
                phone IS NULL OR (
                    length(phone) BETWEEN 8 AND 20
                    AND phone NOT GLOB '*[^0-9 +()-]*'
                    AND length(replace(replace(replace(replace(replace(
                        phone, ' ', ''), '-', ''), '+', ''), '(', ''), ')', '')) >= 8
                )
            )
);

CREATE TABLE users (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    username     TEXT NOT NULL UNIQUE
                 CHECK (
                     username = lower(username)
                     AND length(username) BETWEEN 3 AND 40
                     AND username NOT GLOB '*[^a-z0-9._-]*'
                     AND username NOT GLOB '.*'
                     AND username NOT GLOB '*.'
                 ),
    email        TEXT NOT NULL UNIQUE
                 CHECK (
                     email = lower(email)
                     AND length(email) BETWEEN 3 AND 120
                     AND email GLOB '*@*.*'
                     AND email NOT GLOB '*[^a-z0-9._%+@-]*'
                     AND email NOT GLOB '*@*@*'
                     AND email NOT GLOB '@*'
                     AND email NOT GLOB '*@'
                 ),
    password_hash TEXT NOT NULL,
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
                  CHECK (slot_start GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]'
                         AND strftime('%Y-%m-%d %H:%M', slot_start) IS slot_start),
    slot_end      TEXT NOT NULL
                  CHECK (slot_end GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]'
                         AND strftime('%Y-%m-%d %H:%M', slot_end) IS slot_end),
    plate         TEXT NOT NULL
                  CHECK (plate NOT GLOB '*[^A-Z0-9]*' AND length(plate) BETWEEN 4 AND 8),
    weight_kg     REAL NOT NULL
                  CHECK (weight_kg > 0
                         AND abs(weight_kg * 10 - round(weight_kg * 10)) < 0.000001),
    fee           REAL NOT NULL
                  CHECK (fee >= 0
                         AND abs(fee * 100 - round(fee * 100)) < 0.000001),
    origin        TEXT NOT NULL CHECK (length(trim(origin)) BETWEEN 1 AND 60),
    destination   TEXT NOT NULL CHECK (length(trim(destination)) BETWEEN 1 AND 60),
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


def has_schema(path=None):
    target = path or DB_PATH
    if not os.path.exists(target):
        return False
    conn = get_conn(target)
    try:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'warehouses'"
        ).fetchone()
    finally:
        conn.close()
    return row is not None


def init_db(verbose=True):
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


def seed_demo_data(verbose=True):
    import db_seed

    conn = get_conn()
    try:
        filled = conn.execute("SELECT COUNT(*) FROM warehouses").fetchone()[0]
        if filled:
            if verbose:
                print("Demo data already present, database kept:", DB_PATH)
            return False
        db_seed.seed(conn)
    finally:
        conn.close()
    if verbose:
        print("Demo data filled:", DB_PATH)
    return True


def init_or_seed(verbose=True):
    if has_schema():
        if verbose:
            print("Existing database kept:", DB_PATH)
        return seed_demo_data(verbose)
    init_db(verbose=verbose)
    return seed_demo_data(verbose)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--reset" in argv:
        init_db()
        seed_demo_data()
    else:
        init_or_seed()


if __name__ == "__main__":
    main()
