from datetime import datetime, timedelta, timezone

from flask import Blueprint, render_template

from .common import get_db

bp = Blueprint("dashboard", __name__)

GRACE_MINUTES = 15
HONG_KONG_TZ = timezone(timedelta(hours=8))
OPEN_TICKETS = ("WAITING", "CALLED", "IN_SERVICE")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")


def _share(part, whole):
    return round(100 * part / whole) if whole else 0


def _long_date(moment):
    return "%s, %d %s %d" % (
        WEEKDAYS[moment.weekday()],
        moment.day,
        MONTHS[moment.month - 1],
        moment.year,
    )


@bp.route("/")
def index():
    db = get_db()
    now = datetime.now(HONG_KONG_TZ)
    today = now.strftime("%Y-%m-%d")
    tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")
    week_start = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    booked = db.execute(
        "SELECT COUNT(*) AS total FROM appointments"
        " WHERE slot_start >= ? AND slot_start < ?",
        (today, tomorrow),
    ).fetchone()["total"]
    timing = db.execute(
        "SELECT COUNT(*) AS finished,"
        " SUM(CASE WHEN datetime(completed_at) <= datetime(slot_end, ?) THEN 1 ELSE 0 END) AS on_time"
        " FROM appointments WHERE status = 'COMPLETED'"
        " AND completed_at >= ? AND completed_at < ?",
        ("+%d minutes" % GRACE_MINUTES, today, tomorrow),
    ).fetchone()
    queued = db.execute(
        "SELECT COUNT(*) AS total FROM queue_tickets"
        " WHERE status IN (?, ?, ?) AND issued_at >= ? AND issued_at < ?",
        OPEN_TICKETS + (today, tomorrow),
    ).fetchone()["total"]
    docks = db.execute(
        "SELECT COUNT(*) AS total,"
        " SUM(CASE WHEN status = 'BUSY' THEN 1 ELSE 0 END) AS busy"
        " FROM docks"
    ).fetchone()
    schedule = db.execute(
        "SELECT a.ref, a.slot_start, a.plate, a.status, c.company, d.code AS dock"
        " FROM appointments a"
        " JOIN clients c ON c.id = a.client_id"
        " LEFT JOIN docks d ON d.id = a.dock_id"
        " WHERE a.slot_start >= ? AND a.slot_start < ?"
        " ORDER BY a.slot_start, a.id",
        (today, tomorrow),
    ).fetchall()
    events = db.execute(
        "SELECT action, entity, entity_id, actor, ts FROM events"
        " ORDER BY ts DESC, id DESC LIMIT 8"
    ).fetchall()
    history = db.execute(
        "SELECT date(slot_start) AS day, COUNT(*) AS total FROM appointments"
        " WHERE slot_start >= ? AND slot_start < ?"
        " GROUP BY day",
        (week_start, tomorrow),
    ).fetchall()
    volume = {row["day"]: row["total"] for row in history}
    week = []
    for offset in range(6, -1, -1):
        point = now - timedelta(days=offset)
        week.append({
            "label": WEEKDAYS[point.weekday()][:3],
            "total": volume.get(point.strftime("%Y-%m-%d"), 0),
            "today": offset == 0,
        })
    peak = max(point["total"] for point in week)
    for point in week:
        point["pct"] = round(100 * point["total"] / (peak or 1))
    finished = timing["finished"] or 0
    busy = docks["busy"] or 0
    utilization = _share(busy, docks["total"]) if docks["total"] else None
    on_time = _share(timing["on_time"] or 0, finished) if finished else None
    metrics = [
        {"label": "Appointments today", "value": booked, "note": "Scheduled for today"},
        {"label": "Completed today", "value": finished, "note": "Across all bookings"},
        {"label": "Vehicles in queue", "value": queued, "note": "Signed in today, not yet done"},
        {"label": "Dock utilization", "value": ("%d%%" % utilization) if utilization is not None else "—",
         "note": ("%d of %d docks busy" % (busy, docks["total"])) if docks["total"] else "No docks configured"},
        {"label": "On-time completion", "value": ("%d%%" % on_time) if on_time is not None else "—",
         "note": "Within %d minutes of slot end" % GRACE_MINUTES},
    ]
    return render_template(
        "dashboard.html",
        metrics=metrics,
        week=week,
        peak=peak,
        schedule=schedule,
        events=events,
        today_label=_long_date(now),
    )
