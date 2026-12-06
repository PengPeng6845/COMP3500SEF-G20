"""角色 C：使用者管理（/admin）。

負責 FR-07.1、FR-07.2，對應驗收 T-08。
"""
import sqlite3

from flask import Blueprint, flash, redirect, render_template, url_for

from .common import get_db, log_event, now_text

bp = Blueprint("admin", __name__)

ACTOR = "ADMIN"  # v1 沒有登入，執行者以固定角色代替

ROLES = ("OPERATOR", "SUPERVISOR", "ADMIN")

# 動作 -> (來源狀態, 目標狀態)
STATUS_ACTIONS = {
    "suspend": ("ACTIVE", "SUSPENDED"),
    "restore": ("SUSPENDED", "ACTIVE"),
}


@bp.route("/admin")
def index():
    db = get_db()
    users = db.execute(
        "SELECT u.id, u.name, u.email, u.role, u.status, w.code AS warehouse "
        "FROM users u LEFT JOIN warehouses w ON w.id = u.warehouse_id "
        "ORDER BY u.id"
    ).fetchall()

    counts = {role: 0 for role in ROLES}
    for row in db.execute("SELECT role, COUNT(*) AS n FROM users GROUP BY role"):
        counts[row["role"]] = row["n"]

    return render_template("admin.html", users=users, role_counts=counts)


@bp.post("/admin/<int:user_id>/<action>")
def change_status(user_id, action):
    rule = STATUS_ACTIONS.get(action)
    if rule is None:
        flash("Unknown action.", "error")
        return redirect(url_for("admin.index"))
    source, target = rule

    db = get_db()
    user = db.execute(
        "SELECT id, name FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if user is None:
        flash("User not found.", "error")
        return redirect(url_for("admin.index"))

    try:
        # 條件式更新：狀態已被改過則影響 0 列
        cur = db.execute(
            "UPDATE users SET status = ? WHERE id = ? AND status = ?",
            (target, user_id, source),
        )
        if cur.rowcount == 0:
            db.rollback()
            flash(
                f"{user['name']} is no longer {source}. Refresh the page.",
                "error",
            )
            return redirect(url_for("admin.index"))
        log_event(db, "user", user_id, target, ACTOR, now_text(), user["name"])
        db.commit()
    except sqlite3.Error:
        db.rollback()
        flash("Database error. Nothing was changed.", "error")
        return redirect(url_for("admin.index"))

    verb = "Suspended" if target == "SUSPENDED" else "Restored"
    flash(f"{verb} {user['name']}.", "success")
    return redirect(url_for("admin.index"))
