from __future__ import annotations

import random
import sqlite3
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

HK = timezone(timedelta(hours=8))
SEED = 350020

DOCKS = [
    ("D1-1", "DRY"),
    ("D1-2", "DRY"),
    ("D1-3", "DRY"),
    ("D1-4", "COLD"),
    ("D1-5", "COLD"),
    ("D1-6", "BULK"),
]
SERVICES = [
    ("Standard Unloading", 45, "DRY"),
    ("Express Cross-dock", 30, "DRY"),
    ("Cold Chain Unloading", 60, "COLD"),
    ("Bulk Palletizing", 90, "BULK"),
]
CLIENTS = [
    ("Chan Hiu Tung", "Pearl River Electronics Ltd", "Ms. Chan", "9123 4471"),
    ("Lee Chun Kit", "Harbour Bay Logistics", "Mr. Lee", "6234 1108"),
    ("Cheung Wing Sze", "New Territories Cold Chain", "Ms. Cheung", "9340 2281"),
    ("Wong Chi Keung", "Victoria Bulk Trading", "Mr. Wong", "5128 7740"),
    ("Lau Ka Ho", "Tsing Yi Express", "Mr. Lau", "6651 3092"),
    ("Chow Hoi Lam", "Kwun Tong Hardware", "Ms. Chow", "9782 4415"),
    ("Ng Kai Ming", "Sha Tin Foods", "Mr. Ng", "5430 8861"),
    ("Cheng Wai Yin", "Tuen Mun Building Supplies", "Ms. Cheng", "6127 5503"),
]
USERS = [
    ("operator1", "operator1", "gate.operator@hk-kc.example", "OPERATOR", "ACTIVE", "gate1234"),
    ("operator2", "operator2", "dock.operator@hk-kc.example", "OPERATOR", "ACTIVE", "dock1234"),
    ("supervisor", "supervisor", "supervisor@hk-kc.example", "SUPERVISOR", "ACTIVE", "super1234"),
    ("admin", "admin", "admin@hk-kc.example", "ADMIN", "ACTIVE", "admin1234"),
    ("old", "old", "old.account@hk-kc.example", "OPERATOR", "SUSPENDED", "old1234"),
]
TODAY_PLAN = [
    ("D1-1", 0, "HG2001", "Standard Unloading", "07:40", "08:00", "COMPLETED", "DONE", ""),
    ("D1-6", 3, "VB6600", "Bulk Palletizing", "07:50", "08:00", "COMPLETED", "DONE", ""),
    ("D1-3", 1, "CH4182", "Standard Unloading", "08:00", "08:15", "COMPLETED", "DONE", "late"),
    ("D1-1", 4, "TY2291", "Express Cross-dock", "09:05", "09:30", "CHECKED_IN", "SKIPPED", ""),
    ("D1-2", 5, "KT7350", "Standard Unloading", "09:35", "10:00", "IN_SERVICE", "IN_SERVICE", ""),
    ("D1-4", 2, "CL9012", "Cold Chain Unloading", "09:48", "10:00", "IN_SERVICE", "IN_SERVICE", ""),
    ("D1-5", 6, "ST1568", "Cold Chain Unloading", "10:30", "11:00", "CHECKED_IN", "CALLED", ""),
    ("D1-1", 7, "TM2844", "Standard Unloading", "10:45", "12:00", "CHECKED_IN", "WAITING", ""),
    ("D1-3", 0, "HG8843", "Standard Unloading", "11:00", "12:30", "CHECKED_IN", "WAITING", ""),
    ("D1-6", 3, "VB2290", "Bulk Palletizing", "11:25", "13:00", "CHECKED_IN", "WAITING", ""),
    ("D1-2", 1, "CH1008", "Standard Unloading", None, "08:00", "NO_SHOW", None, ""),
    ("D1-4", 2, "CL5521", "Cold Chain Unloading", None, "13:00", "CONFIRMED", None, "reschedule"),
    ("D1-2", 4, "TY6604", "Express Cross-dock", None, "14:00", "CONFIRMED", None, ""),
    ("D1-5", 6, "ST7730", "Cold Chain Unloading", None, "14:00", "REQUESTED", None, ""),
]
PLACES = [
    "Shenzhen",
    "Dongguan",
    "Guangzhou",
    "Hong Kong International Airport",
    "Kwai Chung",
    "Tuen Mun Pier",
    "Kwun Tong",
    "Sha Tin",
]
GATE, DOCK_OP, SUPER = "operator1", "operator2", "supervisor"
ADMIN = "admin"


def hong_kong_today():
    return datetime.now(HK).date()


def seed(conn: sqlite3.Connection, today=None) -> bool:
    conn.execute("PRAGMA foreign_keys = ON")
    missing = [
        name
        for name in (
            "warehouses", "docks", "services", "clients", "users",
            "appointments", "queue_tickets", "notifications", "events",
        )
        if name not in _tables(conn)
    ]
    if missing:
        raise RuntimeError(
            "db_seed needs an existing schema; missing tables: " + ", ".join(missing)
        )
    if conn.execute("SELECT COUNT(*) FROM warehouses").fetchone()[0]:
        print("Demo data already present, nothing seeded")
        return False

    rng = random.Random(SEED)
    today = today or hong_kong_today()
    used_plates = {row[2] for row in TODAY_PLAN}
    ctx = {
        "conn": conn,
        "rng": rng,
        "today": today,
        "used": used_plates,
        "seq": 1,
        "docks": {},
        "services": {},
        "clients": [],
        "plans": [],
    }
    _masters(ctx)
    for delta in range(21, 0, -1):
        _day(ctx, today - timedelta(days=delta), future=False)
    _today(ctx)
    for delta in range(1, 15):
        _day(ctx, today + timedelta(days=delta), future=True)
    _assign_numbers(ctx["plans"])
    _flush(ctx)
    _refresh_dock_status(conn)
    conn.commit()
    return True


def _masters(ctx):
    conn = ctx["conn"]
    wh = _insert(conn, "warehouses", {
        "code": "HK-KC",
        "name": "Kwai Chung Warehouse",
        "city": "Hong Kong",
    })
    ctx["warehouse_id"] = wh
    for code, dock_type in DOCKS:
        ctx["docks"][code] = _insert(conn, "docks", {
            "warehouse_id": wh,
            "code": code,
            "dock_type": dock_type,
            "status": "FREE",
        })
    for name, duration, dock_type in SERVICES:
        ctx["services"][name] = {
            "id": _insert(conn, "services", {
                "name": name,
                "duration_min": duration,
                "dock_type": dock_type,
            }),
            "name": name,
            "duration_min": duration,
            "dock_type": dock_type,
        }
    for name, company, contact, phone in CLIENTS:
        ctx["clients"].append(_insert(conn, "clients", {
            "name": name,
            "company": company,
            "contact": contact,
            "phone": phone,
        }))
    for username, name, email, role, status, password in USERS:
        user_id = _insert(conn, "users", {
            "username": username,
            "name": name,
            "email": email,
            "password_hash": generate_password_hash(password),
            "role": role,
            "warehouse_id": wh,
            "status": status,
        })
        if status == "SUSPENDED":
            _insert(conn, "events", {
                "entity": "user",
                "entity_id": user_id,
                "action": "SUSPENDED",
                "actor": ADMIN,
                "ts": _fmt(_at(ctx["today"], "08:00") - timedelta(days=10)),
                "note": "Account suspended",
            })


def _day(ctx, day, future: bool):
    if day.weekday() == 6:
        return
    starts = ("10:00",) if future else ("08:30", "13:30")
    for code, _dock_type in DOCKS:
        options = [
            svc for svc in ctx["services"].values()
            if svc["dock_type"] == dict(DOCKS)[code]
        ]
        for start in starts:
            service = ctx["rng"].choice(options)
            _schedule(ctx, day, code, service["name"], start, future=future)


def _today(ctx):
    for code, client, plate, service, arrive, start, status, queue, flag in TODAY_PLAN:
        _schedule(
            ctx, ctx["today"], code, service, start,
            status=status, queue=queue, arrive=arrive, flag=flag,
            client_index=client, plate=plate,
        )


def _schedule(
    ctx, day, dock_code, service_name, start, *,
    future=False, status=None, queue=None, arrive=None, flag="",
    client_index=None, plate=None,
):
    rng = ctx["rng"]
    service = ctx["services"][service_name]
    slot_start = _at(day, start)
    slot_end = slot_start + timedelta(minutes=service["duration_min"])
    if status is None:
        status, queue, flag = _past_or_future(rng, future)
    created = _at(day, "09:00") - timedelta(days=rng.randrange(1, 4), hours=rng.randrange(1, 6))
    if future:
        created = _at(ctx["today"], "09:00") - timedelta(days=rng.randrange(0, 3), hours=rng.randrange(1, 8))
    confirmed = created + timedelta(minutes=40)
    checkin = _at(day, arrive) if arrive else None
    if status == "NO_SHOW":
        mark_ts = slot_start + timedelta(minutes=20)
    elif status == "CANCELLED":
        mark_ts = created + timedelta(hours=3)
    else:
        mark_ts = None

    called = started = closed = completed = None
    if queue == "SKIPPED" and checkin:
        closed = checkin + timedelta(minutes=20)
    elif queue in ("CALLED", "IN_SERVICE", "DONE") and checkin:
        called = checkin + timedelta(minutes=12)
    if queue in ("IN_SERVICE", "DONE"):
        started = slot_start + timedelta(minutes=5)
        if called and started <= called:
            started = called + timedelta(minutes=5)
    if queue == "DONE":
        extra = 35 if flag == "late" else -4
        completed = slot_end + timedelta(minutes=extra)
        closed = completed
        if started and completed <= started:
            completed = started + timedelta(minutes=20)
            closed = completed
    if not future and queue == "DONE" and arrive is None:
        checkin, called, started, completed, closed = _history_times(
            rng, slot_start, slot_end, flag == "late"
        )
        created = slot_start - timedelta(days=rng.randrange(1, 4), hours=2)
        confirmed = created + timedelta(hours=1)

    client_id = ctx["clients"][client_index] if client_index is not None else rng.choice(ctx["clients"])
    plate = plate or _plate(rng, ctx["used"])
    origin = rng.choice(PLACES)
    destination = rng.choice([p for p in PLACES if p != origin])
    note = "Rescheduled to the current slot" if flag == "reschedule" else None
    ref = f"APT-{day.year}-{ctx['seq']:04d}"
    ctx["seq"] += 1

    events, notices = _audit(
        ctx["docks"][dock_code], dock_code, status, queue, flag,
        created, confirmed, checkin, called, started, completed, closed, mark_ts,
    )
    ctx["plans"].append({
        "appt": {
            "ref": ref,
            "client_id": client_id,
            "warehouse_id": ctx["warehouse_id"],
            "dock_id": ctx["docks"][dock_code],
            "service_id": service["id"],
            "slot_start": _fmt(slot_start),
            "slot_end": _fmt(slot_end),
            "plate": plate,
            "status": status,
            "created_at": _fmt(created),
            "checked_in_at": _fmt(checkin),
            "completed_at": _fmt(completed),
            "weight_kg": round(rng.randrange(2000, 180001) / 10, 1),
            "fee": round(rng.randrange(40000, 320001) / 100, 2),
            "origin": origin,
            "destination": destination,
            "note": note,
        },
        "queue": None if not queue else {
            "number": "",
            "issued_at": _fmt(checkin),
            "called_at": _fmt(called),
            "started_at": _fmt(started),
            "closed_at": _fmt(closed),
            "status": queue,
        },
        "events": events,
        "notices": notices,
    })


def _past_or_future(rng, future: bool):
    if future:
        return ("CONFIRMED" if rng.random() < 0.6 else "REQUESTED"), None, ""
    roll = rng.randrange(100)
    if roll < 75:
        return "COMPLETED", "DONE", ""
    if roll < 85:
        return "COMPLETED", "DONE", "late"
    if roll < 93:
        return "CANCELLED", None, ""
    return "NO_SHOW", None, ""


def _history_times(rng, slot_start, slot_end, late: bool):
    checkin = slot_start - timedelta(minutes=20 + rng.randrange(0, 10))
    called = checkin + timedelta(minutes=6 + rng.randrange(0, 5))
    started = slot_start + timedelta(minutes=2 + rng.randrange(0, 6))
    if late:
        completed = slot_end + timedelta(minutes=20 + rng.randrange(0, 21))
    else:
        completed = slot_end - timedelta(minutes=1 + rng.randrange(0, 6))
    return checkin, called, started, completed, completed


def _audit(
    dock_id, dock_code, status, queue, flag,
    created, confirmed, checkin, called, started, completed, closed, mark_ts,
):
    events, notices = [], []

    def ev(entity, entity_id, action, actor, ts, text):
        events.append((entity, entity_id, action, actor, _fmt(ts), text))

    def note_ok(kind, ts):
        notices.append((kind, _fmt(ts)))

    ev("appointment", None, "REQUESTED", SUPER, created, "Booking created")
    ev("appointment", None, "DOCK_ASSIGNED", DOCK_OP, created + timedelta(minutes=10), f"Dock {dock_code} assigned")
    if status in ("REQUESTED", "CANCELLED"):
        if status == "CANCELLED":
            ev("appointment", None, "CANCELLED", GATE, mark_ts, "Booking cancelled")
        return events, notices

    ev("appointment", None, "CONFIRMED", SUPER, confirmed, "Booking confirmed")
    note_ok("BOOKING_CONFIRMED", confirmed)
    if flag == "reschedule":
        moved = confirmed + timedelta(minutes=30)
        ev("appointment", None, "RESCHEDULED", SUPER, moved, "Rescheduled to the current slot")
        note_ok("RESCHEDULED", moved)
    if status == "NO_SHOW":
        ev("appointment", None, "NO_SHOW", GATE, mark_ts, "No arrival within the grace period")
        note_ok("NO_SHOW_WARNING", mark_ts)
        return events, notices
    if status == "CONFIRMED":
        return events, notices

    ev("appointment", None, "CHECKED_IN", GATE, checkin, "Gate check-in")
    ev("queue_ticket", None, "WAITING", GATE, checkin, "Queue ticket issued")
    if queue == "SKIPPED":
        ev("queue_ticket", None, "SKIPPED", GATE, closed, "Queue ticket skipped")
        note_ok("NO_SHOW_WARNING", closed)
        return events, notices
    if queue == "WAITING":
        return events, notices

    ev("queue_ticket", None, "CALLED", GATE, called, "Called to the dock")
    note_ok("QUEUE_CALLED", called)
    if queue == "CALLED":
        return events, notices

    ev("appointment", None, "IN_SERVICE", DOCK_OP, started, "Work started")
    ev("queue_ticket", None, "IN_SERVICE", DOCK_OP, started, "Work started")
    ev("dock", dock_id, "BUSY", DOCK_OP, started, f"Dock {dock_code} work started")
    if queue == "IN_SERVICE":
        return events, notices

    ev("appointment", None, "COMPLETED", DOCK_OP, completed, "Work completed")
    ev("queue_ticket", None, "DONE", DOCK_OP, completed, "Work completed")
    ev("dock", dock_id, "FREE", DOCK_OP, completed, f"Dock {dock_code} released")
    return events, notices


def _assign_numbers(plans):
    queued = [plan for plan in plans if plan["queue"]]
    queued.sort(key=lambda plan: (plan["queue"]["issued_at"], plan["appt"]["ref"]))
    counts = {}
    for plan in queued:
        issued = plan["queue"]["issued_at"]
        day = issued[:10]
        counts[day] = counts.get(day, 0) + 1
        plan["queue"]["number"] = f"Q{day[5:7]}{day[8:10]}-{counts[day]:02d}"


def _flush(ctx):
    conn = ctx["conn"]
    for plan in ctx["plans"]:
        appt_id = _insert(conn, "appointments", plan["appt"])
        ticket_id = None
        if plan["queue"]:
            ticket_id = _insert(conn, "queue_tickets", {
                "appointment_id": appt_id,
                **plan["queue"],
            })
        for entity, entity_id, action, actor, ts, text in plan["events"]:
            if entity == "appointment":
                entity_id = appt_id
            elif entity == "queue_ticket":
                entity_id = ticket_id
            _insert(conn, "events", {
                "entity": entity,
                "entity_id": entity_id,
                "action": action,
                "actor": actor,
                "ts": ts,
                "note": text,
            })
        for kind, sent_at in plan["notices"]:
            _insert(conn, "notifications", {
                "appointment_id": appt_id,
                "kind": kind,
                "channel": "in_app",
                "sent_at": sent_at,
            })


def _refresh_dock_status(conn):
    conn.execute("UPDATE docks SET status = 'FREE'")
    conn.execute(
        """
        UPDATE docks SET status = 'BUSY'
        WHERE id IN (SELECT dock_id FROM appointments WHERE status = 'IN_SERVICE')
        """
    )


def _plate(rng, used: set):
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    while True:
        plate = "".join(rng.choice(alphabet) for _ in range(2))
        plate += f"{rng.randrange(0, 10000):04d}"
        if plate not in used:
            used.add(plate)
            return plate


def _at(day, hm: str) -> datetime:
    hour, minute = map(int, hm.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute)


def _fmt(value):
    if value is None:
        return None
    return value.strftime("%Y-%m-%d %H:%M")


def _tables(conn):
    return {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _cols(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _insert(conn, table, row: dict):
    cols = _cols(conn, table)
    use = [(key, value) for key, value in row.items() if key in cols]
    if not use:
        raise RuntimeError(f"table {table} has no writable column")
    names = ", ".join(key for key, _ in use)
    marks = ", ".join("?" for _ in use)
    cur = conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})",
        [value for _, value in use],
    )
    return cur.lastrowid


def main():
    import db

    db.init_db(verbose=False)
    conn = db.get_conn()
    try:
        seed(conn)
    finally:
        conn.close()
    print("Demo data seeded:", db.DB_PATH)
    conn = db.get_conn()
    try:
        for table in (
            "warehouses", "docks", "services", "clients", "users",
            "appointments", "queue_tickets", "notifications", "events",
        ):
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"  {table}: {count}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
