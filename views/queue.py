
Queue
 · PY
"""角色 C：排隊看板（/queue）。
 
負責 FR-03、FR-04、FR-05 中與排隊有關的部分，對應驗收 T-06、T-07。
所有寫入都在同一個交易內完成；任何一步失敗就整體 rollback。
"""
import sqlite3
 
from flask import Blueprint, flash, redirect, render_template, url_for
 
from .common import get_db, log_event, now_text
 
bp = Blueprint("queue", __name__)
 
ACTOR = "OPERATOR"  # v1 沒有登入，執行者以固定角色代替
 
# 動作 -> (允許的來源狀態, 目標狀態)；表外的轉換一律拒絕（需求 3.5）
TRANSITIONS = {
    "call": ({"WAITING"}, "CALLED"),
    "start": ({"CALLED"}, "IN_SERVICE"),
    "skip": ({"WAITING", "CALLED"}, "SKIPPED"),
    "done": ({"IN_SERVICE"}, "DONE"),
}
 
# 目標狀態 -> 要寫入時間的欄位（欄位名固定，不來自使用者輸入）
TIME_COLUMN = {
    "CALLED": "called_at",
    "IN_SERVICE": "started_at",
    "SKIPPED": "closed_at",
    "DONE": "closed_at",
}
 
# 各狀態可顯示的按鈕；不允許的轉換不顯示（FR-03.3）
BUTTONS = {
    "WAITING": [("call", "Call"), ("skip", "Skip")],
    "CALLED": [("start", "Start"), ("skip", "Skip")],
    "IN_SERVICE": [("done", "Complete")],
}
 
 
def _notify(db, appointment_id, kind, ts):
    db.execute(
        "INSERT INTO notifications(appointment_id, kind, channel, sent_at) "
        "VALUES (?, ?, 'in_app', ?)",
        (appointment_id, kind, ts),
    )
 
 
def _apply(db, ticket_id, action):
    """對一張排隊票執行動作。回傳 (成功與否, 提示訊息)。"""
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
    try:
        # 條件式更新：影響 0 列代表狀態已被別人改過
        cur = db.execute(
            f"UPDATE queue_tickets SET status = ?, {TIME_COLUMN[target]} = ? "
            "WHERE id = ? AND status = ?",
            (target, ts, ticket_id, ticket["status"]),
        )
        if cur.rowcount == 0:
            db.rollback()
            return False, "This ticket was just changed by someone else. Refresh the board."
        log_event(db, "ticket", ticket_id, target, ACTOR, ts, ticket["number"])
 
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
            log_event(db, "appointment", appt_id, "IN_SERVICE", ACTOR, ts)
            log_event(db, "dock", dock_id, "BUSY", ACTOR, ts)
 
        elif action == "done":
            cur = db.execute(
                "UPDATE appointments SET status = 'COMPLETED', completed_at = ? "
                "WHERE id = ? AND status = 'IN_SERVICE'",
                (ts, appt_id),
            )
            if cur.rowcount == 0:
                db.rollback()
                return False, "The appointment is not in IN_SERVICE state."
            log_event(db, "appointment", appt_id, "COMPLETED", ACTOR, ts)
            if dock_id is not None:
                cur = db.execute(
                    "UPDATE docks SET status = 'FREE' WHERE id = ? AND status = 'BUSY'",
                    (dock_id,),
                )
                if cur.rowcount:
                    log_event(db, "dock", dock_id, "FREE", ACTOR, ts)
 
        elif action == "skip":
            _notify(db, appt_id, "NO_SHOW_WARNING", ts)
 
        db.commit()
    except sqlite3.Error:
        db.rollback()
        return False, "Database error. Nothing was changed."
 
    messages = {
        "call": "Called {n}.",
        "start": "Started service for {n}.",
        "skip": "Skipped {n}.",
        "done": "Completed {n}.",
    }
    return True, messages[action].format(n=ticket["number"])
 
 
def _flash_result(result):
    ok, message = result
    flash(message, "success" if ok else "error")
 
 
@bp.route("/queue")
def index():
    db = get_db()
    today = now_text()[:10]
 
    rows = db.execute(
        "SELECT t.id, t.number, t.status, t.issued_at, "
        "       a.ref, a.plate, c.company, s.name AS service, d.code AS dock "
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
    """叫下一台：取當日最早簽到、狀態為 WAITING 的票。"""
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
 
