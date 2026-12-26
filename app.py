"""Campus Complaint System: Flask + XAMPP MySQL (with SQLite support for tests).
Modules: 1) Login  2) Complaints (student)  3) Administration (admin)
"""
import os
import secrets
import sqlite3
from functools import wraps

import pymysql
from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.config["SECRET_KEY"] = secrets.token_hex(16)
app.config["DATABASE"] = os.path.join(BASE, "complaints.db")
app.config["DB_ENGINE"] = os.environ.get("DB_ENGINE", "mysql")
app.config["MYSQL_HOST"] = os.environ.get("MYSQL_HOST", "127.0.0.1")
app.config["MYSQL_PORT"] = int(os.environ.get("MYSQL_PORT", "3306"))
app.config["MYSQL_USER"] = os.environ.get("MYSQL_USER", "root")
app.config["MYSQL_PASSWORD"] = os.environ.get("MYSQL_PASSWORD", "")
app.config["MYSQL_DB"] = os.environ.get("MYSQL_DB", "campus_complaints")

STATUSES = ["Pending", "In Progress", "Resolved", "Rejected"]
# Allowed status changes
NEXT_STATUS = {
    "Pending": ["In Progress", "Rejected"],
    "In Progress": ["Resolved"],
    "Resolved": [],
    "Rejected": [],
}


# ---------- database ----------
class _Row:
    """Row wrapper matching sqlite3.Row dict, attribute, index, and iteration behavior."""

    def __init__(self, columns, values):
        self._vals = values
        self._map = dict(zip(columns, values))

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._vals[key]
        return self._map[key]

    def __getattr__(self, name):
        try:
            return self._map[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def __iter__(self):
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)


class _MySQLCursor:
    """Cursor wrapper that adapts SQLite-style '?' placeholders and returns _Row objects."""

    def __init__(self, cursor):
        self._cur = cursor
        self.lastrowid = cursor.lastrowid

    def _wrap(self, row):
        if row is None:
            return None
        cols = [col[0] for col in self._cur.description]
        return _Row(cols, row)

    def fetchone(self):
        return self._wrap(self._cur.fetchone())

    def fetchall(self):
        if not self._cur.description:
            return []
        cols = [col[0] for col in self._cur.description]
        return [_Row(cols, r) for r in self._cur.fetchall()]


class _MySQLConnection:
    """Minimal DB connection wrapper compatible with sqlite3 connection usage in app.py."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        cur = self._conn.cursor()
        cur.execute(sql.replace("?", "%s"), params)
        return _MySQLCursor(cur)

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def use_mysql():
    if app.config.get("TESTING"):
        return False
    return app.config.get("DB_ENGINE", "mysql").lower() == "mysql"


def _connect_mysql(database=None):
    kwargs = {
        "host": app.config["MYSQL_HOST"],
        "port": app.config["MYSQL_PORT"],
        "user": app.config["MYSQL_USER"],
        "password": app.config["MYSQL_PASSWORD"],
        "charset": "utf8mb4",
        "autocommit": False,
    }
    if database:
        kwargs["database"] = database
    return pymysql.connect(**kwargs)


def get_db():
    if "db" not in g:
        if use_mysql():
            g.db = _MySQLConnection(_connect_mysql(app.config["MYSQL_DB"]))
        else:
            conn = sqlite3.connect(app.config["DATABASE"])
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the database/tables and add sample accounts the first time."""
    if use_mysql():
        db_name = app.config["MYSQL_DB"]
        root_conn = _connect_mysql()
        try:
            with root_conn.cursor() as cur:
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{db_name}`"
                    " CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
            root_conn.commit()
        finally:
            root_conn.close()

        db = get_db()
        with open(os.path.join(BASE, "schema_mysql.sql"), encoding="utf-8") as f:
            statements = [s.strip() for s in f.read().split(";") if s.strip()]
        for stmt in statements:
            db.execute(stmt)
    else:
        db = get_db()
        with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
            db.executescript(f.read())

    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        users = [("Admin", "admin", "admin123", "admin"),
                 ("Student A", "student1", "student123", "student"),
                 ("Student B", "student2", "student123", "student")]
        for name, login_id, password, role in users:
            db.execute("INSERT INTO users (name, login_id, password_hash, role)"
                       " VALUES (?,?,?,?)",
                       (name, login_id, generate_password_hash(password, method="pbkdf2:sha256"), role))
        for name in ["Classroom", "Laboratory", "Furniture",
                     "Electricity", "Internet"]:
            db.execute("INSERT INTO categories (name) VALUES (?)", (name,))
    db.commit()


# ---------- module 1: login ----------
def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if session["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.before_request
def check_form_token():
    """Reject forms that did not come from this site."""
    if request.method == "POST":
        token = session.get("token")
        if not token or request.form.get("token") != token:
            abort(400)


@app.context_processor
def form_token():
    if "token" not in session:
        session["token"] = secrets.token_hex(16)
    return {"token": session["token"]}


def home_for(role):
    return url_for("all_complaints" if role == "admin" else "my_complaints")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        login_id = request.form.get("login_id", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE login_id = ?",
                                (login_id,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            return redirect(home_for(user["role"]))
        flash("Wrong login ID or password.", "error")
    elif "user_id" in session:
        return redirect(home_for(session["role"]))
    return render_template("login.html")


@app.route("/", methods=["GET", "POST"])
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if "user_id" in session:
        return redirect(home_for(session["role"]))
    name = ""
    login_id = ""
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        login_id = request.form.get("login_id", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        db = get_db()
        if not name or not login_id or not password or not confirm_password:
            flash("Please fill in every field.", "error")
        elif len(name) > 100 or len(login_id) > 100:
            flash("Name or login ID is too long.", "error")
        elif len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
        elif password != confirm_password:
            flash("Passwords do not match.", "error")
        elif db.execute("SELECT id FROM users WHERE login_id = ?",
                        (login_id,)).fetchone():
            flash("That login ID is already taken.", "error")
        else:
            try:
                db.execute(
                    "INSERT INTO users (name, login_id, password_hash, role)"
                    " VALUES (?,?,?,?)",
                    (name, login_id,
                     generate_password_hash(password, method="pbkdf2:sha256"),
                     "student"),
                )
                db.commit()
            except (sqlite3.IntegrityError, pymysql.IntegrityError):
                flash("That login ID is already taken.", "error")
            else:
                flash("Account created successfully. Please log in.", "ok")
                return redirect(url_for("login"))
    return render_template("signup.html", name=name, login_id=login_id)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- module 2: complaints (student) ----------
@app.route("/complaints/new", methods=["GET", "POST"])
@role_required("student")
def new_complaint():
    db = get_db()
    categories = db.execute("SELECT * FROM categories ORDER BY id").fetchall()
    if request.method == "POST":
        category_id = request.form.get("category_id", "")
        location = request.form.get("location", "").strip()
        description = request.form.get("description", "").strip()
        valid_ids = {str(c["id"]) for c in categories}
        if category_id not in valid_ids or not location or not description:
            flash("Please fill in every field.", "error")
        elif len(location) > 100 or len(description) > 500:
            flash("Location or description is too long.", "error")
        else:
            cur = db.execute(
                "INSERT INTO complaints (student_id, category_id, location,"
                " description) VALUES (?,?,?,?)",
                (session["user_id"], category_id, location, description))
            db.execute(
                "INSERT INTO status_history (complaint_id, new_status,"
                " changed_by) VALUES (?,?,?)",
                (cur.lastrowid, "Pending", session["user_id"]))
            db.commit()
            flash("Complaint submitted.", "ok")
            return redirect(url_for("my_complaints"))
    return render_template("new_complaint.html", categories=categories)


@app.route("/complaints")
@role_required("student")
def my_complaints():
    rows = get_db().execute(
        "SELECT c.*, cat.name AS category,"
        " (SELECT remark FROM status_history h WHERE h.complaint_id = c.id"
        "  ORDER BY h.id DESC LIMIT 1) AS remark"
        " FROM complaints c JOIN categories cat ON cat.id = c.category_id"
        " WHERE c.student_id = ? ORDER BY c.id DESC",
        (session["user_id"],)).fetchall()
    counts = {s: 0 for s in STATUSES}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return render_template("my_complaints.html", rows=rows, counts=counts)


# ---------- module 3: administration ----------
def find_complaint(complaint_id):
    row = get_db().execute(
        "SELECT c.*, cat.name AS category, u.name AS student"
        " FROM complaints c JOIN categories cat ON cat.id = c.category_id"
        " JOIN users u ON u.id = c.student_id WHERE c.id = ?",
        (complaint_id,)).fetchone()
    if row is None:
        abort(404)
    return row


@app.route("/admin")
@role_required("admin")
def all_complaints():
    db = get_db()
    selected = request.args.get("status", "All")
    selected_cat = request.args.get("category", "All")
    query = request.args.get("q", "").strip()

    sql = ("SELECT c.*, cat.name AS category, u.name AS student"
           " FROM complaints c JOIN categories cat ON cat.id = c.category_id"
           " JOIN users u ON u.id = c.student_id")
    clauses = []
    values = []
    if selected in STATUSES:
        clauses.append("c.status = ?")
        values.append(selected)
    else:
        selected = "All"

    categories = db.execute("SELECT * FROM categories ORDER BY id").fetchall()
    cat_names = {c["name"] for c in categories}
    if selected_cat in cat_names:
        clauses.append("cat.name = ?")
        values.append(selected_cat)
    else:
        selected_cat = "All"

    if query:
        clauses.append("(CAST(c.id AS CHAR) LIKE ? OR u.name LIKE ? OR c.location LIKE ? OR c.description LIKE ?)")
        like_q = f"%{query}%"
        values.extend([like_q, like_q, like_q, like_q])

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    rows = db.execute(sql + " ORDER BY c.id DESC", tuple(values)).fetchall()
    raw_counts = dict(db.execute(
        "SELECT status, COUNT(*) FROM complaints GROUP BY status").fetchall())
    status_counts = {"All": sum(raw_counts.values())}
    for s in STATUSES:
        status_counts[s] = raw_counts.get(s, 0)

    return render_template(
        "all_complaints.html",
        rows=rows,
        selected=selected,
        selected_cat=selected_cat,
        query=query,
        categories=categories,
        filters=["All"] + STATUSES,
        status_counts=status_counts,
    )


@app.route("/admin/complaints/<int:complaint_id>", methods=["GET", "POST"])
@role_required("admin")
def detail(complaint_id):
    db = get_db()
    complaint = find_complaint(complaint_id)
    if request.method == "POST":
        new_status = request.form.get("status", "")
        remark = request.form.get("remark", "").strip()
        if new_status not in NEXT_STATUS[complaint["status"]]:
            flash("That status change is not allowed.", "error")
        elif not remark:
            flash("Please write a remark.", "error")
        elif len(remark) > 300:
            flash("The remark is too long.", "error")
        else:
            db.execute("UPDATE complaints SET status = ? WHERE id = ?",
                       (new_status, complaint_id))
            db.execute(
                "INSERT INTO status_history (complaint_id, old_status,"
                " new_status, remark, changed_by) VALUES (?,?,?,?,?)",
                (complaint_id, complaint["status"], new_status, remark,
                 session["user_id"]))
            db.commit()
            flash("Status updated.", "ok")
            return redirect(url_for("detail", complaint_id=complaint_id))
    history = db.execute(
        "SELECT h.*, u.name AS who FROM status_history h"
        " JOIN users u ON u.id = h.changed_by"
        " WHERE h.complaint_id = ? ORDER BY h.id DESC",
        (complaint_id,)).fetchall()
    return render_template("detail.html", c=complaint, history=history,
                           choices=NEXT_STATUS[complaint["status"]])


@app.route("/admin/summary")
@role_required("admin")
def summary():
    db = get_db()
    counts = dict(db.execute(
        "SELECT status, COUNT(*) FROM complaints GROUP BY status").fetchall())
    by_status = [(s, counts.get(s, 0)) for s in STATUSES]
    by_category = db.execute(
        "SELECT cat.name, COUNT(c.id) FROM categories cat"
        " LEFT JOIN complaints c ON c.category_id = cat.id"
        " GROUP BY cat.id ORDER BY cat.id").fetchall()
    total = sum(counts.values())
    resolved_rate = round((counts.get("Resolved", 0) / total) * 100) if total else 0
    return render_template("summary.html", by_status=by_status,
                           by_category=by_category, counts=counts,
                           total=total, resolved_rate=resolved_rate)


@app.errorhandler(400)
def bad_request(_e):
    return render_template("error.html", code=400, title="Bad request",
                           message="The form submission was invalid or expired. Please try again."), 400


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, title="Access denied",
                           message="You do not have permission to view this page."), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, title="Page not found",
                           message="The complaint or page you requested could not be found."), 404


_db_ready = False


@app.before_request
def ensure_db_ready():
    global _db_ready
    if not _db_ready and not app.config.get("TESTING"):
        init_db()
        _db_ready = True


if __name__ == "__main__":
    try:
        with app.app_context():
            init_db()
            _db_ready = True
    except pymysql.MySQLError as exc:
        raise SystemExit(
            f"Could not connect to XAMPP MySQL ({app.config['MYSQL_HOST']}:{app.config['MYSQL_PORT']}). "
            "Please start MySQL in XAMPP Control Panel first.\n"
            f"Details: {exc}"
        ) from exc
    app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False)
