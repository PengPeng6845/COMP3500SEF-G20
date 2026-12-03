from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .common import get_db, write_event

bp = Blueprint("appointments", __name__, url_prefix="/appointments")

HKT = timezone(timedelta(hours=8))

STATUSES = (
    "REQUESTED",
    "CONFIRMED",
    "CHECKED_IN",
    "IN_SERVICE",
    "COMPLETED",
    "CANCELLED",
    "NO_SHOW",
)

ACTIONS = (
    ("confirm", "Confirm", ("REQUESTED",), "CONFIRMED"),
    ("checkin", "Check in", ("REQUESTED", "CONFIRMED"), "CHECKED_IN"),
    ("start", "Start work", ("CHECKED_IN",), "IN_SERVICE"),
    ("complete", "Complete work", ("IN_SERVICE",), "COMPLETED"),
    ("noshow", "Mark no-show", ("CONFIRMED", "CHECKED_IN"), "NO_SHOW"),
    ("cancel", "Cancel", ("REQUESTED", "CONFIRMED"), "CANCELLED"),
)

ACTION_MAP = {action: (label, allowed, target) for action, label, allowed, target in ACTIONS}

DOCK_EDITABLE = ("REQUESTED", "CONFIRMED", "CHECKED_IN")

OPEN_TICKET = ("WAITING", "CALLED", "IN_SERVICE")

STATUS_CLASSES = {
    "REQUESTED": "pending",
    "CONFIRMED": "confirmed",
    "DOCK_ASSIGNED": "confirmed",
    "CHECKED_IN": "waiting",
    "WAITING": "waiting",
    "CALLED": "called",
    "IN_SERVICE": "active",
    "COMPLETED": "done",
    "DONE": "done",
    "CANCELLED": "cancelled",
    "NO_SHOW": "cancelled",
    "SKIPPED": "cancelled",
    "FREE": "done",
    "BUSY": "active",
}


class ActionError(Exception):
    pass


def now_text():
    return datetime.now(HKT).strftime("%Y-%m-%d %H:%M")


def write_notification(db, appointment_id, kind, channel="in_app"):
    db.execute(
        "INSERT INTO notifications (appointment_id, kind, channel, sent_at) VALUES (?, ?, ?, ?)",
        (appointment_id, kind, channel, now_text()),
    )


def load_appointment(db, appointment_id):
    return db.execute(
        """
        SELECT a.*, c.name AS client_name, c.company, c.contact, c.phone AS client_phone,
               d.code AS dock_code, d.dock_type AS dock_type,
               s.name AS service_name, s.dock_type AS service_dock_type, s.duration_min
        FROM appointments a
        JOIN clients c ON c.id = a.client_id
        JOIN services s ON s.id = a.service_id
        LEFT JOIN docks d ON d.id = a.dock_id
        WHERE a.id = ?
        """,
        (appointment_id,),
    ).fetchone()


def allowed_actions(status):
    return [(action, label) for action, label, allowed, target in ACTIONS if status in allowed]


def open_ticket(db, appointment_id):
    placeholders = ", ".join("?" for _ in OPEN_TICKET)
    return db.execute(
        "SELECT * FROM queue_tickets WHERE appointment_id = ? AND status IN ({}) ORDER BY id DESC LIMIT 1".format(
            placeholders
        ),
        (appointment_id, *OPEN_TICKET),
    ).fetchone()


def next_queue_number(db):
    prefix = "Q{}-".format(datetime.now(HKT).strftime("%m%d"))
    total = db.execute(
        "SELECT COUNT(*) FROM queue_tickets WHERE number LIKE ?", (prefix + "%",)
    ).fetchone()[0]
    return "{}{:02d}".format(prefix, total + 1)


def change_status(db, appointment, action):
    label, allowed, target = ACTION_MAP[action]
    current = appointment["status"]
    if current not in allowed:
        raise ActionError(
            "{} is not allowed while the appointment is {}.".format(
                label, current.replace("_", " ").lower()
            )
        )
    extra = ""
    params = []
    if action == "checkin":
        extra = ", checked_in_at = ?"
        params.append(now_text())
    if action == "complete":
        extra = ", completed_at = ?"
        params.append(now_text())
    cursor = db.execute(
        "UPDATE appointments SET status = ?{} WHERE id = ? AND status = ?".format(extra),
        (target, *params, appointment["id"], current),
    )
    if cursor.rowcount == 0:
        raise ActionError("The appointment was changed elsewhere. Refresh the page and try again.")
    return target


def skip_open_ticket(db, appointment_id):
    ticket = open_ticket(db, appointment_id)
    if ticket is None:
        return None
    db.execute(
        "UPDATE queue_tickets SET status = 'SKIPPED', closed_at = ? WHERE id = ?",
        (now_text(), ticket["id"]),
    )
    return ticket["number"]


def start_work(db, appointment):
    if appointment["dock_id"] is None:
        raise ActionError("Assign a dock before the work can start.")
    change_status(db, appointment, "start")
    ticket = open_ticket(db, appointment["id"])
    if ticket is None:
        raise ActionError("This appointment has no open queue ticket. Check the vehicle in first.")
    updated = db.execute(
        "UPDATE queue_tickets SET status = 'IN_SERVICE', started_at = ? WHERE id = ? AND status IN ('WAITING', 'CALLED')",
        (now_text(), ticket["id"]),
    )
    if updated.rowcount == 0:
        raise ActionError("The queue ticket was changed elsewhere. Refresh the page and try again.")
    claimed = db.execute(
        "UPDATE docks SET status = 'BUSY' WHERE id = ? AND status = 'FREE'",
        (appointment["dock_id"],),
    )
    if claimed.rowcount == 0:
        raise ActionError("Dock {} is already busy.".format(appointment["dock_code"]))
    write_event(
        db,
        "appointment",
        appointment["id"],
        "IN_SERVICE",
        "Work started on dock {} with ticket {}".format(
            appointment["dock_code"], ticket["number"]
        ),
    )


def complete_work(db, appointment):
    change_status(db, appointment, "complete")
    ticket = open_ticket(db, appointment["id"])
    if ticket is not None:
        db.execute(
            "UPDATE queue_tickets SET status = 'DONE', closed_at = ? WHERE id = ?",
            (now_text(), ticket["id"]),
        )
    if appointment["dock_id"] is not None:
        db.execute("UPDATE docks SET status = 'FREE' WHERE id = ?", (appointment["dock_id"],))
    write_event(db, "appointment", appointment["id"], "COMPLETED", "Work completed")


def assign_dock(db, appointment, dock_id):
    if appointment["status"] not in DOCK_EDITABLE:
        raise ActionError(
            "The dock cannot change once the vehicle is {}.".format(
                appointment["status"].replace("_", " ").lower()
            )
        )
    if dock_id is None:
        raise ActionError("Select a dock first.")
    dock = db.execute("SELECT * FROM docks WHERE id = ?", (dock_id,)).fetchone()
    if dock is None:
        raise ActionError("The selected dock does not exist.")
    if dock["warehouse_id"] != appointment["warehouse_id"]:
        raise ActionError("The selected dock belongs to another warehouse.")
    if dock["dock_type"] != appointment["service_dock_type"]:
        raise ActionError(
            "{} needs a {} dock, but {} is a {} dock.".format(
                appointment["service_name"],
                appointment["service_dock_type"],
                dock["code"],
                dock["dock_type"],
            )
        )
    clash = db.execute(
        """
        SELECT ref FROM appointments
        WHERE dock_id = ? AND id <> ?
          AND status IN ('REQUESTED', 'CONFIRMED', 'CHECKED_IN', 'IN_SERVICE')
          AND slot_start < ? AND slot_end > ?
        LIMIT 1
        """,
        (dock_id, appointment["id"], appointment["slot_end"], appointment["slot_start"]),
    ).fetchone()
    if clash is not None:
        raise ActionError(
            "Dock {} is already taken by {} in this slot.".format(dock["code"], clash["ref"])
        )
    updated = db.execute(
        "UPDATE appointments SET dock_id = ? WHERE id = ? AND status = ?",
        (dock_id, appointment["id"], appointment["status"]),
    )
    if updated.rowcount == 0:
        raise ActionError("The appointment was changed elsewhere. Refresh the page and try again.")
    write_event(
        db,
        "appointment",
        appointment["id"],
        "DOCK_ASSIGNED",
        "Dock {} assigned".format(dock["code"]),
    )


def perform(db, appointment, action):
    if action == "confirm":
        change_status(db, appointment, action)
        write_event(db, "appointment", appointment["id"], "CONFIRMED", "Booking confirmed")
        write_notification(db, appointment["id"], "BOOKING_CONFIRMED")
    elif action == "cancel":
        change_status(db, appointment, action)
        write_event(db, "appointment", appointment["id"], "CANCELLED", "Booking cancelled")
    elif action == "noshow":
        change_status(db, appointment, action)
        number = skip_open_ticket(db, appointment["id"])
        note = "No-show recorded at the gate"
        if number is not None:
            note = "{} and ticket {} skipped".format(note, number)
        write_event(db, "appointment", appointment["id"], "NO_SHOW", note)
        write_notification(db, appointment["id"], "NO_SHOW_WARNING")
    elif action == "checkin":
        change_status(db, appointment, action)
        number = next_queue_number(db)
        db.execute(
            "INSERT INTO queue_tickets (appointment_id, number, issued_at, status) VALUES (?, ?, ?, 'WAITING')",
            (appointment["id"], number, now_text()),
        )
        write_event(
            db,
            "appointment",
            appointment["id"],
            "CHECKED_IN",
            "Gate check-in, queue ticket {} issued".format(number),
        )
    elif action == "start":
        start_work(db, appointment)
    elif action == "complete":
        complete_work(db, appointment)


@bp.route("/")
def index():
    db = get_db()
    status = (request.args.get("status") or "").strip().upper()
    keyword = (request.args.get("q") or "").strip()
    if status not in STATUSES:
        status = ""

    query = """
        SELECT a.*, c.name AS client_name, c.company,
               d.code AS dock_code, s.name AS service_name
        FROM appointments a
        JOIN clients c ON c.id = a.client_id
        JOIN services s ON s.id = a.service_id
        LEFT JOIN docks d ON d.id = a.dock_id
        WHERE 1 = 1
    """
    params = []
    if status:
        query += " AND a.status = ?"
        params.append(status)
    if keyword:
        like = "%{}%".format(keyword)
        plate = keyword.replace(" ", "").replace("-", "").upper()
        query += (
            " AND (a.ref LIKE ? OR a.plate LIKE ? OR a.plate = ?"
            " OR c.company LIKE ? OR c.name LIKE ?)"
        )
        params.extend([like, like, plate, like, like])
    query += " ORDER BY a.slot_start DESC, a.id DESC"

    appointments = db.execute(query, params).fetchall()
    return render_template(
        "appointments.html",
        appointments=appointments,
        statuses=STATUSES,
        status_classes=STATUS_CLASSES,
        current_status=status,
        keyword=keyword,
    )


@bp.route("/<int:appointment_id>")
def detail(appointment_id):
    db = get_db()
    appointment = load_appointment(db, appointment_id)
    if appointment is None:
        abort(404)
    events = db.execute(
        "SELECT * FROM events WHERE entity = 'appointment' AND entity_id = ? ORDER BY ts ASC, id ASC",
        (appointment_id,),
    ).fetchall()
    notifications = db.execute(
        "SELECT * FROM notifications WHERE appointment_id = ? ORDER BY sent_at DESC, id DESC",
        (appointment_id,),
    ).fetchall()
    ticket = db.execute(
        "SELECT * FROM queue_tickets WHERE appointment_id = ? ORDER BY id DESC LIMIT 1",
        (appointment_id,),
    ).fetchone()
    docks = db.execute(
        "SELECT * FROM docks WHERE warehouse_id = ? ORDER BY code",
        (appointment["warehouse_id"],),
    ).fetchall()
    return render_template(
        "appointment.html",
        appointment=appointment,
        events=events,
        notifications=notifications,
        ticket=ticket,
        docks=docks,
        actions=allowed_actions(appointment["status"]),
        status_classes=STATUS_CLASSES,
        dock_editable=appointment["status"] in DOCK_EDITABLE,
    )


@bp.route("/<int:appointment_id>/<action>", methods=["POST"])
def act(appointment_id, action):
    db = get_db()
    appointment = load_appointment(db, appointment_id)
    if appointment is None:
        abort(404)
    if action != "dock" and action not in ACTION_MAP:
        abort(404)
    try:
        with db:
            if action == "dock":
                assign_dock(db, appointment, request.form.get("dock_id", type=int))
            else:
                perform(db, appointment, action)
    except ActionError as error:
        flash(str(error), "error")
        return redirect(url_for("appointments.detail", appointment_id=appointment_id))
    flash("Appointment {} updated.".format(appointment["ref"]), "success")
    return redirect(url_for("appointments.detail", appointment_id=appointment_id))
