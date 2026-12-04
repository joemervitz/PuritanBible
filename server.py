"""Puritan Bible — server-side storage API (SQLite + Flask)."""
import hashlib
import json
import os
import secrets
import sqlite3
import time
from functools import wraps

from flask import Flask, request, jsonify, send_from_directory

DB_PATH = os.path.join(os.path.dirname(__file__), "bible.db")
STATIC_DIR = os.path.dirname(__file__)

app = Flask(__name__)

# ── Database ────────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tokens (
            token TEXT PRIMARY KEY,
            username TEXT NOT NULL REFERENCES users(username),
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS user_data (
            username TEXT PRIMARY KEY REFERENCES users(username),
            highlights TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '[]',
            updated_at REAL NOT NULL
        );
    """)
    conn.commit()
    conn.close()

init_db()

# ── Auth helpers ────────────────────────────────────────────────────────────

def hash_password(password):
    """Simple SHA-256 hash (not bcrypt — this is a personal Bible app, not a bank)."""
    return hashlib.sha256(password.encode()).hexdigest()

def get_current_user():
    """Extract username from Authorization: Bearer <token> header."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth[7:]
    conn = get_db()
    row = conn.execute("SELECT username FROM tokens WHERE token = ?", (token,)).fetchone()
    conn.close()
    return row["username"] if row else None

def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"error": "Not authenticated"}), 401
        request._user = user
        return f(*args, **kwargs)
    return decorated

# ── Static files ────────────────────────────────────────────────────────────

@app.route("/")
def serve_index():
    return send_from_directory(STATIC_DIR, "index.html")

# Only these files are public. Serving the whole directory would expose
# bible.db (usernames + password hashes) and the server source.
PUBLIC_FILES = {"headings.json", "favicon.svg", "favicon-16.png", "favicon-32.png"}

@app.route("/<path:filename>")
def serve_static(filename):
    if filename not in PUBLIC_FILES:
        return jsonify({"error": "Not found"}), 404
    return send_from_directory(STATIC_DIR, filename)

# ── Auth endpoints ──────────────────────────────────────────────────────────

@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(force=True)
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if len(username) < 3:
        return jsonify({"error": "Username must be at least 3 characters"}), 400
    if len(password) < 4:
        return jsonify({"error": "Password must be at least 4 characters"}), 400

    conn = get_db()
    existing = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": "Username already taken"}), 409

    pw_hash = hash_password(password)
    now = time.time()
    conn.execute("INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                 (username, pw_hash, now))
    conn.execute("INSERT INTO user_data (username, highlights, notes, updated_at) VALUES (?, '[]', '[]', ?)",
                 (username, now))

    token = secrets.token_hex(32)
    conn.execute("INSERT INTO tokens (token, username, created_at) VALUES (?, ?, ?)",
                 (token, username, now))
    conn.commit()
    conn.close()

    return jsonify({"token": token, "username": username})

@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True)
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    conn = get_db()
    row = conn.execute("SELECT password_hash FROM users WHERE username = ?", (username,)).fetchone()
    if not row or row["password_hash"] != hash_password(password):
        conn.close()
        return jsonify({"error": "Invalid username or password"}), 401

    token = secrets.token_hex(32)
    conn.execute("INSERT INTO tokens (token, username, created_at) VALUES (?, ?, ?)",
                 (token, username, time.time()))
    conn.commit()
    conn.close()

    return jsonify({"token": token, "username": username})

# ── Data endpoints ──────────────────────────────────────────────────────────

@app.route("/api/data")
@require_auth
def api_get_data():
    conn = get_db()
    row = conn.execute("SELECT highlights, notes FROM user_data WHERE username = ?",
                       (request._user,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"highlights": [], "notes": []})
    return jsonify({
        "highlights": json.loads(row["highlights"]),
        "notes": json.loads(row["notes"]),
    })

@app.route("/api/data", methods=["POST"])
@require_auth
def api_save_data():
    data = request.get_json(force=True)
    highlights = json.dumps(data.get("highlights", []))
    notes = json.dumps(data.get("notes", []))
    conn = get_db()
    conn.execute("""INSERT INTO user_data (username, highlights, notes, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(username) DO UPDATE SET
                        highlights = excluded.highlights,
                        notes = excluded.notes,
                        updated_at = excluded.updated_at""",
                 (request._user, highlights, notes, time.time()))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})

# ── Run ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8183, debug=False)
