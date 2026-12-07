from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .common import current_actor, get_db, log_event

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

OPTIONAL_COLUMNS = (
    "fee",
    "note",
    "origin",
    "destination",
    "weight_kg",
    "checked_in_at",
    "completed_at",
    "dock_id",
    "dock_code",
)


class ActionError(Exception):
    pass


def now_text():
    return datetime.now(HKT).strftime("%Y-%m-%d %H:%M")


def normalise(text):
    if not text:
        return ""
    cleaned = []
    for char in text:
        code = ord(char)
        if 0xFF01 <= code <= 0xFF5E:
            cleaned.append(chr(code - 0xFEE0))
        elif code == 0x3000:
            cleaned.append(" ")
        elif code in (0x200B, 0x200C, 0x200D, 0xFEFF):
            continue
        elif code < 0x20 or code == 0x7F:
            continue
        else:
            cleaned.append(char)
    return " ".join("".join(cleaned).split())


def normalise_plate(text):
    return normalise(text).replace(" ", "").replace("-", "").upper()


def actor_name():
    return current_actor()


def write_event(db, entity, entity_id, action, note=""):
    log_event(db, entity, entity_id, action, actor_name(), note=note)


def write_notification(db, appointment_id, kind, channel="in_app"):
    db.execute(
        "INSERT INTO notifications (appointment_id, kind, channel, sent_at) VALUES (?, ?, ?, ?)",
        (appointment_id, kind, channel, now_text()),
    )


def load_appointment(db, appointment_id):
    return db.execute(
        """
        SELECT a.*,
               c.name AS client_name, c.company, c.contact, c.phone AS client_phone,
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


def as_dict(row):
    if row is None:
        return None
    data = dict(row)
    for column in OPTIONAL_COLUMNS:
        data.setdefault(column, None)
    return data


def allowed_actions(status, ticket=None):
    actions = []
    for action, label, allowed, target in ACTIONS:
        if status not in allowed:
            continue
        if action == "start" and (ticket is None or ticket["status"] != "CALLED"):
            continue
        actions.append((action, label))
    return actions


def open_ticket(db, appointment_id):
    placeholders = ", ".join("?" for _ in OPEN_TICKET)
    return db.execute(
        "SELECT * FROM queue_tickets WHERE appointment_id = ? AND status IN ({}) ORDER BY id DESC LIMIT 1".format(
            placeholders
        ),
        (appointment_id, *OPEN_TICKET),
    ).fetchone()


def latest_ticket(db, appointment_id):
    return db.execute(
        "SELECT * FROM queue_tickets WHERE appointment_id = ? ORDER BY id DESC LIMIT 1",
        (appointment_id,),
    ).fetchone()


def ticket_ids(db, appointment_id):
    return [
        row["id"]
        for row in db.execute(
            "SELECT id FROM queue_tickets WHERE appointment_id = ?", (appointment_id,)
        ).fetchall()
    ]


def audit_trail(db, appointment_id, tickets):
    conditions = ["(entity = 'appointment' AND entity_id = ?)"]
    params = [appointment_id]
    if tickets:
        placeholders = ", ".join("?" for _ in tickets)
        conditions.append("(entity = 'queue_ticket' AND entity_id IN ({}))".format(placeholders))
        params.extend(tickets)
    return db.execute(
        "SELECT * FROM events WHERE {} ORDER BY ts ASC, id ASC".format(" OR ".join(conditions)),
        params,
    ).fetchall()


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
    write_event(
        db,
        "queue_ticket",
        ticket["id"],
        "SKIPPED",
        "Ticket {} skipped at the gate".format(ticket["number"]),
    )
    return ticket["number"]


def start_work(db, appointment):
    if appointment["dock_id"] is None:
        raise ActionError("Assign a dock before the work can start.")
    ticket = open_ticket(db, appointment["id"])
    if ticket is None:
        raise ActionError("This appointment has no open queue ticket. Check the vehicle in first.")
    if ticket["status"] != "CALLED":
        raise ActionError(
            "Ticket {} is {}. Call it to the dock before starting work.".format(
                ticket["number"], ticket["status"].lower()
            )
        )
    claimed = db.execute(
        "UPDATE docks SET status = 'BUSY' WHERE id = ? AND status = 'FREE'",
        (appointment["dock_id"],),
    )
    if claimed.rowcount == 0:
        raise ActionError("Dock {} is already busy.".format(appointment["dock_code"]))
    change_status(db, appointment, "start")
    updated = db.execute(
        "UPDATE queue_tickets SET status = 'IN_SERVICE', started_at = ? WHERE id = ? AND status = 'CALLED'",
        (now_text(), ticket["id"]),
    )
    if updated.rowcount == 0:
        raise ActionError("The queue ticket was changed elsewhere. Refresh the page and try again.")
    write_event(
        db,
        "appointment",
        appointment["id"],
        "IN_SERVICE",
        "Work started on dock {} with ticket {}".format(
            appointment["dock_code"], ticket["number"]
        ),
    )
    write_event(
        db,
        "queue_ticket",
        ticket["id"],
        "IN_SERVICE",
        "Ticket {} moved to the dock".format(ticket["number"]),
    )
    write_event(
        db,
        "dock",
        appointment["dock_id"],
        "BUSY",
        "Dock {} started work for {}".format(appointment["dock_code"], appointment["ref"]),
    )


def complete_work(db, appointment):
    ticket = open_ticket(db, appointment["id"])
    change_status(db, appointment, "complete")
    if ticket is not None:
        db.execute(
            "UPDATE queue_tickets SET status = 'DONE', closed_at = ? WHERE id = ?",
            (now_text(), ticket["id"]),
        )
        write_event(
            db,
            "queue_ticket",
            ticket["id"],
            "DONE",
            "Ticket {} closed".format(ticket["number"]),
        )
    if appointment["dock_id"] is not None:
        db.execute("UPDATE docks SET status = 'FREE' WHERE id = ?", (appointment["dock_id"],))
        write_event(
            db,
            "dock",
            appointment["dock_id"],
            "FREE",
            "Dock {} released by {}".format(appointment["dock_code"], appointment["ref"]),
        )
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
        db.execute("BEGIN IMMEDIATE")
        change_status(db, appointment, action)
        number = next_queue_number(db)
        cursor = db.execute(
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
        write_event(
            db,
            "queue_ticket",
            cursor.lastrowid,
            "WAITING",
            "Ticket {} issued at the gate".format(number),
        )
    elif action == "start":
        start_work(db, appointment)
    elif action == "complete":
        complete_work(db, appointment)


@bp.route("", strict_slashes=False)
def index():
    db = get_db()
    status = normalise(request.args.get("status")).upper()
    keyword = normalise(request.args.get("q"))
    if status not in STATUSES:
        status = ""

    query = """
        SELECT a.id, a.ref, a.plate, a.status, a.slot_start, a.slot_end, a.dock_id,
               c.name AS client_name, c.company,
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
        plate = normalise_plate(keyword)
        query += (
            " AND (a.ref LIKE ? OR a.plate LIKE ? OR a.plate = ?"
            " OR c.company LIKE ? OR c.name LIKE ?)"
        )
        params.extend([like, like, plate, like, like])
    query += " ORDER BY a.slot_start DESC, a.id DESC"

    rows = db.execute(query, params).fetchall()
    appointments = [as_dict(row) for row in rows]
    return render_template(
        "appointments.html",
        appointments=appointments,
        statuses=STATUSES,
        current_status=status,
        keyword=keyword,
    )


@bp.route("/<int:appointment_id>")
def detail(appointment_id):
    db = get_db()
    appointment = as_dict(load_appointment(db, appointment_id))
    if appointment is None:
        abort(404)
    tickets = ticket_ids(db, appointment_id)
    events = audit_trail(db, appointment_id, tickets)
    notifications = db.execute(
        "SELECT * FROM notifications WHERE appointment_id = ? ORDER BY sent_at DESC, id DESC",
        (appointment_id,),
    ).fetchall()
    ticket = latest_ticket(db, appointment_id)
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
        actions=allowed_actions(appointment["status"], ticket),
        dock_editable=appointment["status"] in DOCK_EDITABLE,
    )


@bp.route("/<int:appointment_id>/<action>", methods=["POST"])
def act(appointment_id, action):
    db = get_db()
    appointment = as_dict(load_appointment(db, appointment_id))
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
