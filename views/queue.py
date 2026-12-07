import sqlite3

from flask import Blueprint, flash, redirect, render_template, url_for

from .common import current_actor, get_db, log_event, now_text

bp = Blueprint("queue", __name__)

TRANSITIONS = {
    "call": ({"WAITING"}, "CALLED"),
    "start": ({"CALLED"}, "IN_SERVICE"),
    "skip": ({"WAITING", "CALLED"}, "SKIPPED"),
    "done": ({"IN_SERVICE"}, "DONE"),
}

TIME_COLUMN = {
    "CALLED": "called_at",
    "IN_SERVICE": "started_at",
    "SKIPPED": "closed_at",
    "DONE": "closed_at",
}

BUTTONS = {
    "WAITING": [("call", "Call"), ("skip", "Skip")],
    "CALLED": [("start", "Start"), ("skip", "Skip")],
    "IN_SERVICE": [("done", "Complete")],
}

EVENT_NOTES = {
    "call": "Queue ticket {n} called to the dock",
    "start": "Queue ticket {n} moved into service",
    "skip": "Queue ticket {n} skipped",
    "done": "Queue ticket {n} closed",
}

DONE_MESSAGES = {
    "call": "Called {n}.",
    "start": "Started service for {n}.",
    "skip": "Skipped {n}.",
    "done": "Completed {n}.",
}


def _notify(db, appointment_id, kind, ts):
    db.execute(
        "INSERT INTO notifications(appointment_id, kind, channel, sent_at) "
        "VALUES (?, ?, 'in_app', ?)",
        (appointment_id, kind, ts),
    )


def _dock_code(db, dock_id):
    if dock_id is None:
        return None
    row = db.execute("SELECT code FROM docks WHERE id = ?", (dock_id,)).fetchone()
    return row["code"] if row is not None else None


def _apply(db, ticket_id, action):
    rule = TRANSITIONS.get(action)
    if rule is None:
        return False, "Unknown action."
    allowed, target = rule

    ticket = db.execute(
        "SELECT t.id, t.number, t.status, t.appointment_id, "
        "       a.dock_id, a.status AS appt_status "
        "FROM queue_tickets t JOIN appointments a ON a.id = t.appointment_id "
        "WHERE t.id = ?",
        (ticket_id,),
    ).fetchone()
    if ticket is None:
        return False, "Ticket not found."
    if ticket["status"] not in allowed:
        return False, (
            f"Ticket {ticket['number']} is {ticket['status']} and cannot be "
            "changed this way. Refresh the board."
        )

    dock_id = ticket["dock_id"]
    dock_code = _dock_code(db, dock_id)
    if action == "start":
        if dock_id is None:
            return False, "Assign a dock to this appointment before starting."
        dock = db.execute(
            "SELECT code, status FROM docks WHERE id = ?", (dock_id,)
        ).fetchone()
        if dock is None or dock["status"] != "FREE":
            code = dock["code"] if dock else "?"
            return False, f"Dock {code} is busy. Complete the current job first."

    ts = now_text()
    appt_id = ticket["appointment_id"]
    number = ticket["number"]
    try:
        cur = db.execute(
            f"UPDATE queue_tickets SET status = ?, {TIME_COLUMN[target]} = ? "
            "WHERE id = ? AND status = ?",
            (target, ts, ticket_id, ticket["status"]),
        )
        if cur.rowcount == 0:
            db.rollback()
            return False, "This ticket was just changed by someone else. Refresh the board."
        log_event(
            db, "queue_ticket", ticket_id, target, current_actor(), ts,
            EVENT_NOTES[action].format(n=number),
        )

        if action == "call":
            _notify(db, appt_id, "QUEUE_CALLED", ts)

        elif action == "start":
            cur = db.execute(
                "UPDATE appointments SET status = 'IN_SERVICE' "
                "WHERE id = ? AND status = 'CHECKED_IN'",
                (appt_id,),
            )
            if cur.rowcount == 0:
                db.rollback()
                return False, "The appointment is not in CHECKED_IN state."
            cur = db.execute(
                "UPDATE docks SET status = 'BUSY' WHERE id = ? AND status = 'FREE'",
                (dock_id,),
            )
            if cur.rowcount == 0:
                db.rollback()
                return False, "The dock was just taken. Refresh the board."
            log_event(
                db, "appointment", appt_id, "IN_SERVICE", current_actor(), ts,
                "Work started on dock {} with ticket {}".format(dock_code, number),
            )
            log_event(
                db, "dock", dock_id, "BUSY", current_actor(), ts,
                "Dock {} started work for ticket {}".format(dock_code, number),
            )

        elif action == "done":
            cur = db.execute(
                "UPDATE appointments SET status = 'COMPLETED', completed_at = ? "
                "WHERE id = ? AND status = 'IN_SERVICE'",
                (ts, appt_id),
            )
            if cur.rowcount == 0:
                db.rollback()
                return False, "The appointment is not in IN_SERVICE state."
            log_event(
                db, "appointment", appt_id, "COMPLETED", current_actor(), ts,
                "Work completed for ticket {}".format(number),
            )
            if dock_id is not None:
                cur = db.execute(
                    "UPDATE docks SET status = 'FREE' WHERE id = ? AND status = 'BUSY'",
                    (dock_id,),
                )
                if cur.rowcount:
                    log_event(
                        db, "dock", dock_id, "FREE", current_actor(), ts,
                        "Dock {} released by ticket {}".format(dock_code, number),
                    )

        elif action == "skip":
            _notify(db, appt_id, "NO_SHOW_WARNING", ts)

        db.commit()
    except sqlite3.Error:
        db.rollback()
        return False, "Database error. Nothing was changed."

    return True, DONE_MESSAGES[action].format(n=number)


def _flash_result(result):
    ok, message = result
    flash(message, "success" if ok else "error")


@bp.route("/queue")
def index():
    db = get_db()
    today = now_text()[:10]

    rows = db.execute(
        "SELECT t.id, t.number, t.status, t.issued_at, "
        "       a.id AS appointment_id, a.ref, a.plate, "
        "       c.company, s.name AS service, d.code AS dock "
        "FROM queue_tickets t "
        "JOIN appointments a ON a.id = t.appointment_id "
        "LEFT JOIN clients c ON c.id = a.client_id "
        "LEFT JOIN services s ON s.id = a.service_id "
        "LEFT JOIN docks d ON d.id = a.dock_id "
        "WHERE substr(t.issued_at, 1, 10) = ? "
        "  AND t.status IN ('WAITING', 'CALLED', 'IN_SERVICE') "
        "ORDER BY t.issued_at, t.id",
        (today,),
    ).fetchall()
    columns = {"WAITING": [], "CALLED": [], "IN_SERVICE": []}
    for row in rows:
        columns[row["status"]].append(row)

    docks = db.execute(
        "SELECT d.code, d.dock_type, d.status, w.code AS warehouse "
        "FROM docks d JOIN warehouses w ON w.id = d.warehouse_id "
        "ORDER BY w.code, d.code"
    ).fetchall()

    done_today = db.execute(
        "SELECT COUNT(*) FROM queue_tickets "
        "WHERE status = 'DONE' AND substr(closed_at, 1, 10) = ?",
        (today,),
    ).fetchone()[0]

    return render_template(
        "queue.html",
        columns=columns,
        docks=docks,
        done_today=done_today,
        buttons=BUTTONS,
    )


@bp.post("/queue/call-next")
def call_next():
    db = get_db()
    today = now_text()[:10]
    ticket = db.execute(
        "SELECT id FROM queue_tickets "
        "WHERE status = 'WAITING' AND substr(issued_at, 1, 10) = ? "
        "ORDER BY issued_at, id LIMIT 1",
        (today,),
    ).fetchone()
    if ticket is None:
        flash("No vehicles are waiting.", "error")
    else:
        _flash_result(_apply(db, ticket["id"], "call"))
    return redirect(url_for("queue.index"))


@bp.post("/queue/<int:ticket_id>/<action>")
def ticket_action(ticket_id, action):
    _flash_result(_apply(get_db(), ticket_id, action))
    return redirect(url_for("queue.index"))
