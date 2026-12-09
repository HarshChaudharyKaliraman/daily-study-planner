from datetime import date, datetime
import logging
import os
import sqlite3
import sys

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "tasks.db")

ALLOWED_PRIORITIES = ["High", "Medium", "Low"]
ALLOWED_STATUSES = ["Pending", "Completed"]
ALLOWED_FILTERS = ["all", "today", "pending", "completed"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("daily_study_planner")

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "daily-study-planner-secret")
app.config["DATABASE_PATH"] = os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)


def get_db_connection():
    """Return a SQLite connection with dictionary-style row access."""
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize SQLite schema and safely migrate older databases without losing data."""
    conn = get_db_connection()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task TEXT NOT NULL,
            subject TEXT NOT NULL DEFAULT 'General',
            priority TEXT NOT NULL DEFAULT 'Medium',
            due_date TEXT,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT,
            updated_at TEXT
        )
        """
    )

    existing_cols = {
        row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
    }

    migrations = [
        ("subject", "ALTER TABLE tasks ADD COLUMN subject TEXT NOT NULL DEFAULT 'General'"),
        ("priority", "ALTER TABLE tasks ADD COLUMN priority TEXT NOT NULL DEFAULT 'Medium'"),
        ("due_date", "ALTER TABLE tasks ADD COLUMN due_date TEXT"),
        ("status", "ALTER TABLE tasks ADD COLUMN status TEXT NOT NULL DEFAULT 'Pending'"),
        ("created_at", "ALTER TABLE tasks ADD COLUMN created_at TEXT"),
        ("updated_at", "ALTER TABLE tasks ADD COLUMN updated_at TEXT"),
    ]

    for col_name, sql in migrations:
        if col_name not in existing_cols:
            conn.execute(sql)
            logger.info("Migrated database: added column '%s'", col_name)

    conn.execute(
        "UPDATE tasks SET subject = 'General' WHERE subject IS NULL OR subject = ''"
    )
    conn.execute(
        "UPDATE tasks SET priority = 'Medium' WHERE priority IS NULL OR priority = ''"
    )
    conn.execute(
        "UPDATE tasks SET status = 'Pending' WHERE status IS NULL OR status = ''"
    )
    conn.execute(
        "UPDATE tasks SET created_at = ? WHERE created_at IS NULL OR created_at = ''",
        (now_str,),
    )
    conn.execute(
        "UPDATE tasks SET updated_at = created_at WHERE updated_at IS NULL OR updated_at = ''"
    )

    conn.commit()
    conn.close()


def validate_study_task(data, partial=False, existing=None):
    """Validate incoming form or JSON study task data."""
    existing = dict(existing) if existing else {}

    def pick(key, default=""):
        if key in data and data.get(key) is not None:
            return data.get(key)
        if partial and key in existing:
            return existing[key]
        return default

    title = str(pick("task", "")).strip()
    subject = str(pick("subject", "General")).strip() or "General"
    priority = str(pick("priority", "Medium")).strip() or "Medium"
    status = str(pick("status", "Pending")).strip() or "Pending"
    raw_date = pick("due_date", "")
    due_date = str(raw_date).strip() if raw_date is not None else ""

    errors = []
    if not title:
        errors.append("Study topic is required.")
    elif len(title) > 200:
        errors.append("Study topic must be 200 characters or fewer.")

    if len(subject) > 60:
        errors.append("Subject must be 60 characters or fewer.")

    if priority not in ALLOWED_PRIORITIES:
        errors.append("Priority must be High, Medium, or Low.")

    if status not in ALLOWED_STATUSES:
        errors.append("Status must be Pending or Completed.")

    if due_date:
        try:
            datetime.strptime(due_date, "%Y-%m-%d")
        except ValueError:
            errors.append("Study date must be in YYYY-MM-DD format.")
    else:
        due_date = None

    return {
        "task": title,
        "subject": subject,
        "priority": priority,
        "due_date": due_date,
        "status": status,
    }, errors


def format_date_label(date_str):
    if not date_str:
        return ""
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%b %d, %Y")
    except ValueError:
        return date_str


def enrich_task(row, today_str):
    item = dict(row)
    due_str = item.get("due_date") or ""
    is_completed = item.get("status") == "Completed"

    item["subject"] = item.get("subject") or "General"
    item["due_date"] = due_str
    item["due_date_display"] = format_date_label(due_str)
    item["is_completed"] = is_completed
    item["is_today"] = bool(due_str and due_str == today_str)
    item["is_overdue"] = bool(due_str and not is_completed and due_str < today_str)
    return item


def get_stats(conn, today_str):
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total,
            COALESCE(SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END), 0) AS completed,
            COALESCE(SUM(CASE WHEN status != 'Completed' THEN 1 ELSE 0 END), 0) AS pending,
            COALESCE(SUM(CASE WHEN due_date = ? THEN 1 ELSE 0 END), 0) AS today
        FROM tasks
        """,
        (today_str,),
    ).fetchone()

    total = row["total"] or 0
    completed = row["completed"] or 0
    pending = row["pending"] or 0
    today_count = row["today"] or 0
    completion_pct = round((completed / total) * 100) if total > 0 else 0

    return {
        "total": total,
        "completed": completed,
        "pending": pending,
        "today": today_count,
        "completion_pct": completion_pct,
    }


def query_tasks(args, today_str):
    active_filter = args.get("filter", "all").strip().lower()
    if active_filter not in ALLOWED_FILTERS:
        active_filter = "all"
    q = args.get("q", "").strip()

    where_clauses = []
    params = []

    if active_filter == "today":
        where_clauses.append("due_date = ?")
        params.append(today_str)
    elif active_filter == "pending":
        where_clauses.append("status != 'Completed'")
    elif active_filter == "completed":
        where_clauses.append("status = 'Completed'")

    if q:
        where_clauses.append("(LOWER(task) LIKE ? OR LOWER(subject) LIKE ?)")
        like_term = f"%{q.lower()}%"
        params.extend([like_term, like_term])

    sql = "SELECT * FROM tasks"
    if where_clauses:
        sql += " WHERE " + " AND ".join(where_clauses)
    sql += " ORDER BY CASE WHEN status = 'Completed' THEN 1 ELSE 0 END ASC, id DESC"

    conn = get_db_connection()
    rows = conn.execute(sql, params).fetchall()
    stats = get_stats(conn, today_str)
    conn.close()

    tasks = [enrich_task(r, today_str) for r in rows]
    return tasks, stats, active_filter, q


def redirect_with_filters():
    params = {}
    f = (request.form.get("current_filter") or request.args.get("filter") or "").strip().lower()
    q = (request.form.get("current_q") or request.args.get("q") or "").strip()
    if f in ALLOWED_FILTERS and f != "all":
        params["filter"] = f
    if q:
        params["q"] = q
    return redirect(url_for("home", **params))


# -------------------- Web Routes --------------------

@app.route("/")
def home():
    today = date.today()
    today_str = today.isoformat()
    tasks, stats, active_filter, q = query_tasks(request.args, today_str)

    return render_template(
        "index.html",
        tasks=tasks,
        stats=stats,
        active_filter=active_filter,
        q=q,
        priorities=ALLOWED_PRIORITIES,
        statuses=ALLOWED_STATUSES,
        today_str=today_str,
        today_label=today.strftime("%A, %b %d, %Y"),
    )


@app.route("/add", methods=["POST"])
def add_task():
    cleaned, errors = validate_study_task(request.form)
    if errors:
        for err in errors:
            flash(err, "error")
        return redirect_with_filters()

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    conn.execute(
        """
        INSERT INTO tasks (task, subject, priority, due_date, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            cleaned["task"],
            cleaned["subject"],
            cleaned["priority"],
            cleaned["due_date"],
            cleaned["status"],
            now_str,
            now_str,
        ),
    )
    conn.commit()
    conn.close()

    logger.info("Added study task '%s' (%s)", cleaned["task"], cleaned["subject"])
    flash(f'Added "{cleaned["task"]}" to your study plan.', "success")
    return redirect_with_filters()


@app.route("/edit/<int:task_id>", methods=["POST"])
def edit_task(task_id):
    conn = get_db_connection()
    existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not existing:
        conn.close()
        flash("Study task not found.", "error")
        return redirect_with_filters()

    cleaned, errors = validate_study_task(request.form)
    if errors:
        conn.close()
        for err in errors:
            flash(err, "error")
        return redirect_with_filters()

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        UPDATE tasks
        SET task = ?, subject = ?, priority = ?, due_date = ?, status = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            cleaned["task"],
            cleaned["subject"],
            cleaned["priority"],
            cleaned["due_date"],
            cleaned["status"],
            now_str,
            task_id,
        ),
    )
    conn.commit()
    conn.close()

    logger.info("Updated study task id=%s", task_id)
    flash(f'Updated "{cleaned["task"]}".', "success")
    return redirect_with_filters()


@app.route("/toggle/<int:task_id>", methods=["POST"])
def toggle_task(task_id):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    row = conn.execute("SELECT id, task, status FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        conn.close()
        flash("Study task not found.", "error")
        return redirect_with_filters()

    new_status = "Pending" if row["status"] == "Completed" else "Completed"
    conn.execute(
        "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
        (new_status, now_str, task_id),
    )
    conn.commit()
    conn.close()

    logger.info("Toggled study task id=%s to %s", task_id, new_status)
    flash(f'Marked "{row["task"]}" as {new_status.lower()}.', "success")
    return redirect_with_filters()


@app.route("/delete/<int:task_id>", methods=["POST", "GET"])
def delete_task(task_id):
    conn = get_db_connection()
    row = conn.execute("SELECT id, task FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        conn.close()
        flash("Study task not found.", "error")
        return redirect_with_filters()

    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()

    logger.info("Deleted study task id=%s", task_id)
    flash(f'Removed "{row["task"]}".', "success")
    return redirect_with_filters()


# -------------------- REST API Routes (for Postman) --------------------

@app.route("/api/tasks", methods=["GET"])
def api_list_tasks():
    today_str = date.today().isoformat()
    tasks, _, active_filter, q = query_tasks(request.args, today_str)
    return jsonify({"count": len(tasks), "filter": active_filter, "q": q, "tasks": tasks}), 200


@app.route("/api/tasks", methods=["POST"])
def api_create_task():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be valid JSON."}), 400

    cleaned, errors = validate_study_task(payload)
    if errors:
        return jsonify({"errors": errors}), 400

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    cursor = conn.execute(
        """
        INSERT INTO tasks (task, subject, priority, due_date, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            cleaned["task"],
            cleaned["subject"],
            cleaned["priority"],
            cleaned["due_date"],
            cleaned["status"],
            now_str,
            now_str,
        ),
    )
    new_id = cursor.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (new_id,)).fetchone()
    conn.close()

    return jsonify(
        {
            "message": "Study task created.",
            "task": enrich_task(row, date.today().isoformat()),
        }
    ), 201


@app.route("/api/tasks/<int:task_id>", methods=["GET"])
def api_get_task(task_id):
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Study task not found."}), 404
    return jsonify(enrich_task(row, date.today().isoformat())), 200


@app.route("/api/tasks/<int:task_id>", methods=["PUT", "PATCH"])
def api_update_task(task_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be valid JSON."}), 400

    conn = get_db_connection()
    existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Study task not found."}), 404

    cleaned, errors = validate_study_task(
        payload, partial=(request.method == "PATCH"), existing=existing
    )
    if errors:
        conn.close()
        return jsonify({"errors": errors}), 400

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        UPDATE tasks
        SET task = ?, subject = ?, priority = ?, due_date = ?, status = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            cleaned["task"],
            cleaned["subject"],
            cleaned["priority"],
            cleaned["due_date"],
            cleaned["status"],
            now_str,
            task_id,
        ),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()

    return jsonify(
        {
            "message": "Study task updated.",
            "task": enrich_task(updated, date.today().isoformat()),
        }
    ), 200


@app.route("/api/tasks/<int:task_id>/toggle", methods=["PATCH", "POST"])
def api_toggle_task(task_id):
    conn = get_db_connection()
    existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Study task not found."}), 404

    new_status = "Pending" if existing["status"] == "Completed" else "Completed"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
        (new_status, now_str, task_id),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()

    return jsonify(
        {
            "message": f"Study task marked as {new_status.lower()}.",
            "task": enrich_task(updated, date.today().isoformat()),
        }
    ), 200


@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def api_delete_task(task_id):
    conn = get_db_connection()
    existing = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Study task not found."}), 404

    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Study task deleted.", "id": task_id}), 200


@app.route("/api/stats", methods=["GET"])
def api_stats():
    conn = get_db_connection()
    stats = get_stats(conn, date.today().isoformat())
    conn.close()
    return jsonify(stats), 200


@app.route("/health")
def health_check():
    try:
        conn = get_db_connection()
        conn.execute("SELECT 1").fetchone()
        conn.close()
        return jsonify({"status": "ok", "service": "daily-study-planner"}), 200
    except sqlite3.Error as exc:
        logger.error("Health check error: %s", exc)
        return jsonify({"status": "error"}), 500


init_db()

if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
