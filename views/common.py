import sqlite3
from datetime import datetime, timedelta, timezone

from flask import current_app, g

HKT = timezone(timedelta(hours=8))


def now_text():
    return datetime.now(HKT).strftime("%Y-%m-%d %H:%M")


def get_conn(path=None):
    path = path or current_app.config.get("DATABASE", "lms.db")
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    if "db" not in g:
        g.db = get_conn()
    return g.db


def close_db(exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_app(app):
    app.teardown_appcontext(close_db)


def log_event(conn, entity, entity_id, action, actor, ts=None, note=None):
    conn.execute(
        "INSERT INTO events(entity, entity_id, action, actor, ts, note) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (entity, entity_id, action, actor, ts or now_text(), note),
    )
