"""
ChannelCaseTracker (CCT)
------------------------
A lightweight case-lookup widget for a life & health insurance agency.
Public search by Case name or Group number; admin-protected daily upload
of the master .xlsx file.

Channel One Strategies — green (#0ace0a) + black + white branding.
"""
import os
import sqlite3
import hashlib
import secrets
import tempfile
from datetime import datetime, date
from pathlib import Path

from flask import (
    Flask, render_template, request, jsonify, redirect, url_for,
    session, flash, send_from_directory
)
from openpyxl import load_workbook
from werkzeug.utils import secure_filename

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = os.environ.get("CCT_DB_PATH", str(BASE_DIR / "cct.db"))
UPLOAD_DIR = Path(os.environ.get("CCT_UPLOAD_DIR", str(BASE_DIR / "uploads")))
UPLOAD_DIR.mkdir(exist_ok=True)

# Admin password: env var in prod. Default only for local dev.
ADMIN_PASSWORD = os.environ.get("CCT_ADMIN_PASSWORD", "changeme-in-prod")
SECRET_KEY = os.environ.get("CCT_SECRET_KEY", secrets.token_hex(32))

ALLOWED_EXTENSIONS = {"xlsx"}
MAX_UPLOAD_MB = 10

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024


# ---------------------------------------------------------------------------
# DB
# ---------------------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            producer TEXT,
            case_name TEXT,
            eligibles INTEGER,
            participants INTEGER,
            participation REAL,
            premium REAL,
            group_number TEXT,
            premium_applied_date TEXT,
            commission_paid_date TEXT,
            need_contracted TEXT,
            date_quote_sent_to_cs TEXT,
            day_of_meeting TEXT,
            status TEXT,
            effective_date TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    # Indexes for fast search on the two searchable fields
    cur.execute("CREATE INDEX IF NOT EXISTS idx_case_name ON cases(case_name)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_group_number ON cases(group_number)")
    conn.commit()
    conn.close()


def set_meta(key, value):
    conn = get_db()
    conn.execute(
        "INSERT INTO meta(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()
    conn.close()


def get_meta(key, default=None):
    conn = get_db()
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def fmt_date(v):
    """Coerce cell value into an ISO date string or passthrough string."""
    if v is None or v == "":
        return None
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    return str(v).strip()


def fmt_int(v):
    if v is None or v == "":
        return None
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def fmt_float(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fmt_str(v):
    if v is None:
        return None
    s = str(v).strip()
    return s if s else None


def parse_workbook(path):
    """Parse the Quillin Cases-style .xlsx. Returns list of dicts (one per valid case)."""
    wb = load_workbook(path, data_only=True)
    ws = wb.active

    # Skip header row (row 1). For each row, keep it only if Case name is present.
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        # Pad row to 14 columns in case the sheet gets narrower
        row = list(row) + [None] * (14 - len(row))
        (producer, case_name, eligibles, participants, participation, premium,
         group_number, premium_applied_date, commission_paid_date,
         need_contracted, date_quote_sent_to_cs, day_of_meeting,
         status, effective_date) = row[:14]

        case_name = fmt_str(case_name)
        if not case_name:
            # Skip rows without a case name — primary search key
            continue

        rows.append({
            "producer": fmt_str(producer),
            "case_name": case_name,
            "eligibles": fmt_int(eligibles),
            "participants": fmt_int(participants),
            "participation": fmt_float(participation),
            "premium": fmt_float(premium),
            "group_number": fmt_str(group_number),
            "premium_applied_date": fmt_date(premium_applied_date),
            "commission_paid_date": fmt_date(commission_paid_date),
            "need_contracted": fmt_str(need_contracted),
            "date_quote_sent_to_cs": fmt_date(date_quote_sent_to_cs),
            "day_of_meeting": fmt_date(day_of_meeting),
            "status": fmt_str(status),
            "effective_date": fmt_date(effective_date),
        })
    return rows


def replace_cases(rows):
    """Wipe cases table and insert the new rows in a single transaction."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM cases")
    cur.executemany("""
        INSERT INTO cases (
            producer, case_name, eligibles, participants, participation,
            premium, group_number, premium_applied_date, commission_paid_date,
            need_contracted, date_quote_sent_to_cs, day_of_meeting,
            status, effective_date
        ) VALUES (
            :producer, :case_name, :eligibles, :participants, :participation,
            :premium, :group_number, :premium_applied_date, :commission_paid_date,
            :need_contracted, :date_quote_sent_to_cs, :day_of_meeting,
            :status, :effective_date
        )
    """, rows)
    conn.commit()
    conn.close()
    set_meta("last_upload_utc", datetime.utcnow().isoformat(timespec="seconds") + "Z")
    set_meta("last_upload_count", str(len(rows)))


def row_to_dict(row):
    d = dict(row)
    # Pretty-print participation as a percent string the frontend can render
    if d.get("participation") is not None:
        d["participation_pct"] = round(d["participation"] * 100, 1)
    else:
        d["participation_pct"] = None
    return d


# ---------------------------------------------------------------------------
# Public routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    last_upload = get_meta("last_upload_utc")
    count = get_meta("last_upload_count", "0")
    return render_template("search.html",
                           last_upload=last_upload,
                           case_count=count)


@app.route("/api/search")
def api_search():
    """Search by case_name OR group_number (case-insensitive, partial match)."""
    q = (request.args.get("q") or "").strip()
    conn = get_db()
    if not q:
        rows = conn.execute(
            "SELECT * FROM cases ORDER BY case_name COLLATE NOCASE"
        ).fetchall()
    else:
        like = f"%{q}%"
        rows = conn.execute("""
            SELECT * FROM cases
            WHERE case_name LIKE ? COLLATE NOCASE
               OR group_number LIKE ? COLLATE NOCASE
            ORDER BY case_name COLLATE NOCASE
        """, (like, like)).fetchall()
    conn.close()
    return jsonify({
        "count": len(rows),
        "results": [row_to_dict(r) for r in rows],
    })


# ---------------------------------------------------------------------------
# Admin routes
# ---------------------------------------------------------------------------
@app.route("/admin", methods=["GET"])
def admin():
    if not session.get("admin"):
        return render_template("admin_login.html")
    return render_template("admin.html",
                           last_upload=get_meta("last_upload_utc"),
                           case_count=get_meta("last_upload_count", "0"))


@app.route("/admin/login", methods=["POST"])
def admin_login():
    pw = request.form.get("password", "")
    if secrets.compare_digest(pw, ADMIN_PASSWORD):
        session["admin"] = True
        return redirect(url_for("admin"))
    flash("Incorrect password.", "error")
    return redirect(url_for("admin"))


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("admin", None)
    return redirect(url_for("index"))


@app.route("/admin/upload", methods=["POST"])
def admin_upload():
    if not session.get("admin"):
        return jsonify({"ok": False, "error": "Not authorized"}), 401

    f = request.files.get("file")
    if not f or f.filename == "":
        flash("No file selected.", "error")
        return redirect(url_for("admin"))
    if not allowed_file(f.filename):
        flash("Only .xlsx files are supported.", "error")
        return redirect(url_for("admin"))

    filename = secure_filename(f.filename)
    ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    saved_path = UPLOAD_DIR / f"{ts}__{filename}"
    f.save(saved_path)

    try:
        rows = parse_workbook(saved_path)
    except Exception as e:
        flash(f"Failed to parse file: {e}", "error")
        return redirect(url_for("admin"))

    if not rows:
        flash("No valid case rows found in the file. Nothing was changed.", "error")
        return redirect(url_for("admin"))

    replace_cases(rows)
    flash(f"Updated successfully — loaded {len(rows)} cases.", "success")
    return redirect(url_for("admin"))


@app.route("/health")
def health():
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------
init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
