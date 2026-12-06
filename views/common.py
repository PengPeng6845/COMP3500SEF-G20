"""
views/common.py -- Shared blueprint helpers (Harbour LMS / COMP 3500SEF Group 20)

Part of the "Database Structure" module (requirements v3): connection access and
the shared event-writing helper. All blueprints obtain a connection via get_db().

The database path is read from app.config['DATABASE']:
  - app.py sets it to 'lms.db' in normal runs
  - tests/test_app.py sets it to a temporary file, so tests use an isolated database
"""
import sqlite3
from datetime import datetime

from flask import current_app, g


def get_conn(path=None):
    """Open a new connection (foreign keys enabled, rows accessible like dicts)."""
    path = path or current_app.config.get("DATABASE", "lms.db")
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    """Return the request-scoped connection (cached in flask.g, shared per request)."""
    if "db" not in g:
        g.db = get_conn()
    return g.db


def close_db(exc=None):
    """Close the request connection (register via teardown_appcontext, see init_app)."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_app(app):
    """Register close_db on the app teardown; app.py can call common.init_app(app)."""
    app.teardown_appcontext(close_db)


def log_event(conn, entity, entity_id, action, actor, ts=None, note=None):
    """Write one audit event (the events table is append-only, 3.7)."""
    conn.execute(
        "INSERT INTO events(entity, entity_id, action, actor, ts, note) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (entity, entity_id, action, actor,
         ts or datetime.now().strftime("%Y-%m-%d %H:%M"), note),
    )
