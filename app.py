from datetime import date, datetime
import os
import sqlite3

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "tasks.db")

ALLOWED_CATEGORIES = ["Work", "Personal", "Study", "Shopping", "Other"]
ALLOWED_PRIORITIES = ["High", "Medium", "Low"]
ALLOWED_STATUSES = ["Pending", "Completed"]
ALLOWED_STATUS_FILTERS = ["All", "Pending", "Completed", "Overdue"]
ALLOWED_SORTS = ["newest", "oldest", "due_date"]

SORT_CLAUSES = {
    "newest": "created_at DESC, id DESC",
    "oldest": "created_at ASC, id ASC",
    "due_date": "CASE WHEN due_date IS NULL OR due_date = '' THEN 1 ELSE 0 END ASC, due_date ASC, id DESC",
}

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "taskflow-dev-secret-key")
app.config["DATABASE_PATH"] = os.environ.get("DATABASE_PATH", DEFAULT_DB_PATH)


def get_db_connection():
    """Return a SQLite connection configured with dictionary-style Row access."""
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize the tasks table and safely migrate existing schemas without data loss."""
    conn = get_db_connection()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT 'Other',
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
        ("description", "ALTER TABLE tasks ADD COLUMN description TEXT NOT NULL DEFAULT ''"),
        ("category", "ALTER TABLE tasks ADD COLUMN category TEXT NOT NULL DEFAULT 'Other'"),
        ("priority", "ALTER TABLE tasks ADD COLUMN priority TEXT NOT NULL DEFAULT 'Medium'"),
        ("due_date", "ALTER TABLE tasks ADD COLUMN due_date TEXT"),
        ("status", "ALTER TABLE tasks ADD COLUMN status TEXT NOT NULL DEFAULT 'Pending'"),
        ("created_at", "ALTER TABLE tasks ADD COLUMN created_at TEXT"),
        ("updated_at", "ALTER TABLE tasks ADD COLUMN updated_at TEXT"),
    ]

    for col_name, alter_sql in migrations:
        if col_name not in existing_cols:
            conn.execute(alter_sql)

    # Safely backfill metadata on pre-existing rows while preserving id and task text.
    conn.execute(
        "UPDATE tasks SET created_at = ? WHERE created_at IS NULL OR created_at = ''",
        (now_str,),
    )
    conn.execute(
        "UPDATE tasks SET updated_at = created_at WHERE updated_at IS NULL OR updated_at = ''",
    )
    conn.execute(
        "UPDATE tasks SET status = 'Pending' WHERE status IS NULL OR status = ''",
    )
    conn.execute(
        "UPDATE tasks SET priority = 'Medium' WHERE priority IS NULL OR priority = ''",
    )
    conn.execute(
        "UPDATE tasks SET category = 'Other' WHERE category IS NULL OR category = ''",
    )
    conn.execute(
        "UPDATE tasks SET description = '' WHERE description IS NULL",
    )

    conn.commit()
    conn.close()


def validate_task_form(form):
    """Validate incoming add/edit task form fields and return (cleaned_data, errors)."""
    title = (form.get("task") or "").strip()
    description = (form.get("description") or "").strip()
    category = (form.get("category") or "Other").strip()
    priority = (form.get("priority") or "Medium").strip()
    due_date = (form.get("due_date") or "").strip()
    status = (form.get("status") or "Pending").strip()

    errors = []
    if not title:
        errors.append("Task title is required and cannot be blank.")
    elif len(title) > 200:
        errors.append("Task title must be 200 characters or fewer.")

    if len(description) > 2000:
        errors.append("Description must be 2000 characters or fewer.")

    if category not in ALLOWED_CATEGORIES:
        errors.append("Please choose a valid category.")

    if priority not in ALLOWED_PRIORITIES:
        errors.append("Please choose a valid priority.")

    if status not in ALLOWED_STATUSES:
        errors.append("Please choose a valid status.")

    if due_date:
        try:
            datetime.strptime(due_date, "%Y-%m-%d")
        except ValueError:
            errors.append("Due date must be a valid date (YYYY-MM-DD).")
    else:
        due_date = None

    cleaned = {
        "task": title,
        "description": description,
        "category": category,
        "priority": priority,
        "due_date": due_date,
        "status": status,
    }
    return cleaned, errors


def format_date_label(date_str):
    """Format YYYY-MM-DD into a readable label like 'Dec 02, 2026'."""
    if not date_str:
        return ""
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%b %d, %Y")
    except ValueError:
        return date_str


def format_timestamp_label(ts_str):
    """Format 'YYYY-MM-DD HH:MM:SS' into a readable timestamp."""
    if not ts_str:
        return ""
    try:
        return datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").strftime("%b %d, %Y at %I:%M %p")
    except ValueError:
        return ts_str


def enrich_task(row, today_date):
    """Convert a SQLite row to a dictionary enriched with due-date and status metadata."""
    item = dict(row)
    today_str = today_date.isoformat()
    is_completed = item["status"] == "Completed"
    due_str = item.get("due_date") or ""

    is_overdue = False
    is_due_today = False
    overdue_days = 0

    if due_str and not is_completed:
        if due_str < today_str:
            is_overdue = True
            try:
                parsed_due = datetime.strptime(due_str, "%Y-%m-%d").date()
                overdue_days = (today_date - parsed_due).days
            except ValueError:
                overdue_days = 0
        elif due_str == today_str:
            is_due_today = True

    item["is_completed"] = is_completed
    item["is_overdue"] = is_overdue
    item["is_due_today"] = is_due_today
    item["overdue_days"] = overdue_days
    item["due_date"] = due_str
    item["due_date_display"] = format_date_label(due_str)
    item["created_at_display"] = format_timestamp_label(item.get("created_at"))
    item["updated_at_display"] = format_timestamp_label(item.get("updated_at"))
    return item


def build_redirect_url():
    """Preserve active search, filter, and sort query parameters across POST redirects."""
    params = {}
    mapping = [
        ("q", "filter_q"),
        ("status", "filter_status"),
        ("priority", "filter_priority"),
        ("category", "filter_category"),
        ("sort", "filter_sort"),
    ]
    for query_key, form_key in mapping:
        val = (request.form.get(form_key) or request.args.get(query_key) or "").strip()
        if not val:
            continue
        if query_key in ("status", "priority", "category") and val == "All":
            continue
        if query_key == "sort" and val == "newest":
            continue
        params[query_key] = val

    return url_for("home", **params)


def get_dashboard_stats(conn, today_str):
    """Fetch aggregate task metrics and per-category counts from SQLite."""
    stats_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total,
            COALESCE(SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END), 0) AS completed,
            COALESCE(SUM(CASE WHEN status != 'Completed' THEN 1 ELSE 0 END), 0) AS pending,
            COALESCE(SUM(
                CASE WHEN status != 'Completed' AND due_date IS NOT NULL AND due_date != '' AND due_date < ?
                THEN 1 ELSE 0 END
            ), 0) AS overdue
        FROM tasks
        """,
        (today_str,),
    ).fetchone()

    total = stats_row["total"] or 0
    completed = stats_row["completed"] or 0
    pending = stats_row["pending"] or 0
    overdue = stats_row["overdue"] or 0
    on_track_pending = max(0, pending - overdue)
    completion_pct = round((completed / total) * 100) if total > 0 else 0
    on_track_pct = round((on_track_pending / total) * 100) if total > 0 else 0
    overdue_pct = max(0, 100 - completion_pct - on_track_pct) if total > 0 and overdue > 0 else 0

    category_rows = conn.execute(
        "SELECT category, COUNT(*) AS count FROM tasks GROUP BY category"
    ).fetchall()
    category_counts = {cat: 0 for cat in ALLOWED_CATEGORIES}
    for row in category_rows:
        if row["category"] in category_counts:
            category_counts[row["category"]] = row["count"]

    return {
        "total": total,
        "completed": completed,
        "pending": pending,
        "overdue": overdue,
        "on_track_pending": on_track_pending,
        "completion_pct": completion_pct,
        "on_track_pct": on_track_pct,
        "overdue_pct": overdue_pct,
        "category_counts": category_counts,
    }


@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "All").strip()
    priority_filter = request.args.get("priority", "All").strip()
    category_filter = request.args.get("category", "All").strip()
    sort_by = request.args.get("sort", "newest").strip()

    if status_filter not in ALLOWED_STATUS_FILTERS:
        status_filter = "All"
    if priority_filter not in ["All"] + ALLOWED_PRIORITIES:
        priority_filter = "All"
    if category_filter not in ["All"] + ALLOWED_CATEGORIES:
        category_filter = "All"
    if sort_by not in ALLOWED_SORTS:
        sort_by = "newest"

    today_date = date.today()
    today_str = today_date.isoformat()

    where_clauses = []
    params = []

    if q:
        where_clauses.append("LOWER(task) LIKE ?")
        params.append(f"%{q.lower()}%")

    if status_filter == "Pending":
        where_clauses.append("status != 'Completed'")
    elif status_filter == "Completed":
        where_clauses.append("status = 'Completed'")
    elif status_filter == "Overdue":
        where_clauses.append(
            "status != 'Completed' AND due_date IS NOT NULL AND due_date != '' AND due_date < ?"
        )
        params.append(today_str)

    if priority_filter != "All":
        where_clauses.append("priority = ?")
        params.append(priority_filter)

    if category_filter != "All":
        where_clauses.append("category = ?")
        params.append(category_filter)

    sql = "SELECT * FROM tasks"
    if where_clauses:
        sql += " WHERE " + " AND ".join(where_clauses)
    sql += " ORDER BY " + SORT_CLAUSES[sort_by]

    conn = get_db_connection()
    rows = conn.execute(sql, params).fetchall()
    stats = get_dashboard_stats(conn, today_str)
    conn.close()

    tasks = [enrich_task(row, today_date) for row in rows]
    has_active_filters = any(
        [
            bool(q),
            status_filter != "All",
            priority_filter != "All",
            category_filter != "All",
            sort_by != "newest",
        ]
    )

    filters = {
        "q": q,
        "status": status_filter,
        "priority": priority_filter,
        "category": category_filter,
        "sort": sort_by,
    }

    return render_template(
        "index.html",
        tasks=tasks,
        stats=stats,
        filters=filters,
        has_active_filters=has_active_filters,
        categories=ALLOWED_CATEGORIES,
        priorities=ALLOWED_PRIORITIES,
        statuses=ALLOWED_STATUSES,
        today_str=today_str,
    )


@app.route("/add", methods=["POST"])
def add_task():
    cleaned, errors = validate_task_form(request.form)
    if errors:
        for err in errors:
            flash(err, "error")
        return redirect(build_redirect_url())

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    conn.execute(
        """
        INSERT INTO tasks (task, description, category, priority, due_date, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            cleaned["task"],
            cleaned["description"],
            cleaned["category"],
            cleaned["priority"],
            cleaned["due_date"],
            cleaned["status"],
            now_str,
            now_str,
        ),
    )
    conn.commit()
    conn.close()

    flash(f'Task "{cleaned["task"]}" added successfully.', "success")
    return redirect(build_redirect_url())


@app.route("/edit/<int:task_id>", methods=["POST"])
def edit_task(task_id):
    cleaned, errors = validate_task_form(request.form)
    if errors:
        for err in errors:
            flash(err, "error")
        return redirect(build_redirect_url())

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    existing = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not existing:
        conn.close()
        flash("Task not found.", "error")
        return redirect(build_redirect_url())

    conn.execute(
        """
        UPDATE tasks
        SET task = ?, description = ?, category = ?, priority = ?, due_date = ?, status = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            cleaned["task"],
            cleaned["description"],
            cleaned["category"],
            cleaned["priority"],
            cleaned["due_date"],
            cleaned["status"],
            now_str,
            task_id,
        ),
    )
    conn.commit()
    conn.close()

    flash(f'Task "{cleaned["task"]}" updated successfully.', "success")
    return redirect(build_redirect_url())


@app.route("/toggle/<int:task_id>", methods=["POST"])
def toggle_task(task_id):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    row = conn.execute("SELECT id, task, status FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        conn.close()
        flash("Task not found.", "error")
        return redirect(build_redirect_url())

    new_status = "Pending" if row["status"] == "Completed" else "Completed"
    conn.execute(
        "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
        (new_status, now_str, task_id),
    )
    conn.commit()
    conn.close()

    flash(f'Task "{row["task"]}" marked as {new_status.lower()}.', "success")
    return redirect(build_redirect_url())


@app.route("/delete/<int:task_id>", methods=["POST", "GET"])
def delete_task(task_id):
    conn = get_db_connection()
    row = conn.execute("SELECT id, task FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        conn.close()
        flash("Task not found.", "error")
        return redirect(build_redirect_url())

    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()

    flash(f'Task "{row["task"]}" deleted.', "success")
    return redirect(build_redirect_url())


@app.route("/api/tasks/<int:task_id>")
def get_task_detail(task_id):
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Task not found"}), 404
    return jsonify(enrich_task(row, date.today()))


@app.route("/health")
def health_check():
    return jsonify({"status": "ok"}), 200


# Ensure schema initialization and migrations run even under WSGI/Flask CLI imports.
init_db()

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=False)
