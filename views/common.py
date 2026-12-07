import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import abort, current_app, g, session

HKT = timezone(timedelta(hours=8))

ROLES = ("OPERATOR", "SUPERVISOR", "ADMIN")
ROLE_LABELS = {
    "OPERATOR": "Warehouse operator",
    "SUPERVISOR": "Supervisor",
    "ADMIN": "Administrator",
}
DEFAULT_ROLE = "SUPERVISOR"


def current_role():
    return session.get("role", DEFAULT_ROLE)


def role_required(*allowed):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if current_role() not in allowed:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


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

    @app.before_request
    def ensure_role():
        if session.get("role") not in ROLES:
            session["role"] = DEFAULT_ROLE

    @app.context_processor
    def inject_roles():
        return {
            "current_role": current_role(),
            "roles": ROLES,
            "role_labels": ROLE_LABELS,
        }


def log_event(conn, entity, entity_id, action, actor, ts=None, note=None):
    conn.execute(
        "INSERT INTO events(entity, entity_id, action, actor, ts, note) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (entity, entity_id, action, actor, ts or now_text(), note),
    )
