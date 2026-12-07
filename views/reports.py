from flask import Blueprint, render_template

from .common import get_db, role_required

bp = Blueprint("reports", __name__)

STATUS_ORDER = (
    "REQUESTED",
    "CONFIRMED",
    "CHECKED_IN",
    "IN_SERVICE",
    "COMPLETED",
    "CANCELLED",
    "NO_SHOW",
)
WAIT_MINUTES = "(julianday(q.started_at) - julianday(q.issued_at)) * 1440"


def _share(part, whole):
    return round(100 * part / whole) if whole else 0


@bp.route("/reports")
@role_required("SUPERVISOR", "ADMIN")
def index():
    db = get_db()
    counts = {
        row["status"]: row["total"]
        for row in db.execute("SELECT status, COUNT(*) AS total FROM appointments GROUP BY status")
    }
    total = sum(counts.values())
    completed = counts.get("COMPLETED", 0)
    statuses = [
        {"key": status, "total": counts.get(status, 0), "share": _share(counts.get(status, 0), total)}
        for status in STATUS_ORDER
    ]
    warehouses = [
        dict(row)
        for row in db.execute(
            "SELECT w.id, w.code, w.name, COUNT(a.id) AS total,"
            " SUM(CASE WHEN a.status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed"
            " FROM warehouses w LEFT JOIN appointments a ON a.warehouse_id = w.id"
            " GROUP BY w.id ORDER BY w.code"
        )
    ]
    waits = {
        row["wid"]: row["minutes"]
        for row in db.execute(
            f"SELECT a.warehouse_id AS wid, AVG({WAIT_MINUTES}) AS minutes"
            " FROM queue_tickets q JOIN appointments a ON a.id = q.appointment_id"
            " WHERE q.issued_at IS NOT NULL AND q.started_at IS NOT NULL"
            " GROUP BY a.warehouse_id"
        )
    }
    average = db.execute(
        f"SELECT AVG({WAIT_MINUTES}) AS minutes FROM queue_tickets q"
        " WHERE q.issued_at IS NOT NULL AND q.started_at IS NOT NULL"
    ).fetchone()["minutes"]
    for row in warehouses:
        wait = waits.get(row["id"])
        row["share"] = _share(row["completed"], row["total"])
        row["wait"] = round(wait, 1) if wait is not None else None
    return render_template(
        "reports.html",
        statuses=statuses,
        total=total,
        completed=completed,
        completion=_share(completed, total),
        warehouses=warehouses,
        avg_wait=round(average, 1) if average is not None else None,
    )
