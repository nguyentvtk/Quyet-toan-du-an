"""Lớp CSDL SQLite: người dùng, phiên đăng nhập, dự án, dữ liệu biểu mẫu, đính kèm, nhật ký."""
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL,
    pw_salt TEXT NOT NULL,
    pw_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sessions(
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS projects(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ten_du_an TEXT NOT NULL,
    ma_du_an TEXT,
    status TEXT NOT NULL DEFAULT 'nhap',
    created_at TEXT NOT NULL,
    created_by TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS forms(
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    data TEXT NOT NULL,
    updated_at TEXT,
    updated_by TEXT,
    PRIMARY KEY(project_id, code)
);
CREATE TABLE IF NOT EXISTS attachments(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    form TEXT,
    loai TEXT NOT NULL,
    filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    size INTEGER NOT NULL,
    uploaded_by TEXT,
    uploaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS logs(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    username TEXT,
    action TEXT NOT NULL,
    form TEXT,
    field TEXT,
    old_value TEXT,
    new_value TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS idx_logs_project ON logs(project_id, id);
"""


def now_str():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return salt, h.hex()


class DB:
    def __init__(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self.lock = threading.RLock()

    # ---- helpers ----
    def q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def exec(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    # ---- users & sessions ----
    def create_user(self, username, full_name, role, password):
        salt, h = hash_password(password)
        self.exec("INSERT INTO users(username, full_name, role, pw_salt, pw_hash) VALUES(?,?,?,?,?)",
                  (username, full_name, role, salt, h))

    def check_login(self, username, password):
        u = self.one("SELECT * FROM users WHERE username=? AND active=1", (username,))
        if not u:
            return None
        _, h = hash_password(password, u["pw_salt"])
        if not secrets.compare_digest(h, u["pw_hash"]):
            return None
        return u

    def new_session(self, user_id, hours=12):
        token = secrets.token_urlsafe(32)
        self.exec("INSERT INTO sessions(token, user_id, expires_at) VALUES(?,?,?)",
                  (token, user_id, time.time() + hours * 3600))
        return token

    def user_by_token(self, token):
        if not token:
            return None
        return self.one(
            "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id "
            "WHERE s.token=? AND s.expires_at>? AND u.active=1", (token, time.time()))

    def delete_session(self, token):
        self.exec("DELETE FROM sessions WHERE token=?", (token,))

    # ---- projects & forms ----
    def add_log(self, project_id, username, action, form=None, field=None, old=None, new=None, note=None):
        self.exec("INSERT INTO logs(project_id, ts, username, action, form, field, old_value, new_value, note) "
                  "VALUES(?,?,?,?,?,?,?,?,?)",
                  (project_id, now_str(), username, action, form, field,
                   None if old is None else str(old), None if new is None else str(new), note))

    def get_forms(self, project_id):
        rows = self.q("SELECT code, data FROM forms WHERE project_id=?", (project_id,))
        return {r["code"]: json.loads(r["data"]) for r in rows}

    def save_form(self, project_id, code, data, username):
        self.exec("INSERT INTO forms(project_id, code, data, updated_at, updated_by) VALUES(?,?,?,?,?) "
                  "ON CONFLICT(project_id, code) DO UPDATE SET data=excluded.data, "
                  "updated_at=excluded.updated_at, updated_by=excluded.updated_by",
                  (project_id, code, json.dumps(data, ensure_ascii=False), now_str(), username))
        self.exec("UPDATE projects SET updated_at=? WHERE id=?", (now_str(), project_id))
