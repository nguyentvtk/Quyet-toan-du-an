"""Lớp CSDL: người dùng, phiên đăng nhập, dự án, dữ liệu biểu mẫu, đính kèm, nhật ký.

Hai chế độ: SQLite (máy cục bộ) và Postgres trên Supabase qua HTTPS (khi có biến môi trường
SUPABASE_URL, SUPABASE_ANON_KEY, APP_DB_KEY) — dùng cho môi trường serverless như Vercel."""
import base64
import hashlib
import http.client
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from urllib.parse import urlparse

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
CREATE TABLE IF NOT EXISTS account_logs(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    username TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT,
    note TEXT
);
"""


def now_str():
    """Giờ Việt Nam (UTC+7), không phụ thuộc múi giờ của máy chủ."""
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + 7 * 3600))


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return salt, h.hex()


class BaseDB:
    """Phần dùng chung; lớp con cài đặt q(), exec() và lưu file."""
    remote = False

    def one(self, sql, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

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

    def set_password(self, user_id, password, keep_token=None):
        """Đổi mật khẩu và hủy các phiên đăng nhập khác của người dùng."""
        salt, h = hash_password(password)
        self.exec("UPDATE users SET pw_salt=?, pw_hash=? WHERE id=?", (salt, h, user_id))
        self.exec("DELETE FROM sessions WHERE user_id=? AND token<>?", (user_id, keep_token or ""))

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

    # ---- nhật ký tài khoản (không gắn với dự án) ----
    def add_account_log(self, username, action, target=None, note=None):
        self.exec("INSERT INTO account_logs(ts, username, action, target, note) VALUES(?,?,?,?,?)",
                  (now_str(), username, action, target, note))

    def account_logs(self, limit=200, kind=None):
        """kind: 'login' = đăng nhập/đăng xuất, 'manage' = quản lý tài khoản, None = tất cả."""
        where, args = "", []
        if kind in ("login", "manage"):
            where = "WHERE action %s ? " % ("LIKE" if kind == "login" else "NOT LIKE")
            args.append("DANG_%")
        return self.q("SELECT id, ts, username, action, target, note FROM account_logs "
                      + where + "ORDER BY id DESC LIMIT ?", (*args, int(limit)))

    def recent_account_log_count(self, action, seconds):
        since = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() + 7 * 3600 - seconds))
        row = self.one("SELECT COUNT(*) AS n FROM account_logs WHERE action=? AND ts>=?", (action, since))
        return int(row["n"]) if row else 0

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


class DB(BaseDB):
    """SQLite + file đính kèm trên đĩa (chạy cục bộ)."""

    def __init__(self, path, upload_dir=None):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self.lock = threading.RLock()
        self.upload_dir = upload_dir or os.path.join(os.path.dirname(os.path.abspath(path)), "uploads")

    def q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def exec(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    def put_file(self, project_id, filename, data):
        d = os.path.join(self.upload_dir, str(project_id))
        os.makedirs(d, exist_ok=True)
        stored = os.path.join(d, f"{uuid.uuid4().hex}_{filename}")
        with open(stored, "wb") as fh:
            fh.write(data)
        return stored

    def get_file(self, stored):
        with open(stored, "rb") as fh:
            return fh.read()

    def del_file(self, stored):
        try:
            os.remove(stored)
        except OSError:
            pass


def _lit(v):
    """Chuyển giá trị Python thành hằng SQL an toàn (Postgres, standard_conforming_strings=on)."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("\x00", "").replace("'", "''") + "'"


_ID_TABLES = re.compile(r"^\s*INSERT\s+INTO\s+(users|projects|attachments|logs)\b", re.I)


class RemoteDB(BaseDB):
    """Postgres trên Supabase, gọi hàm public.qt_rpc qua HTTPS (xem supabase/schema.sql).
    File đính kèm lưu trong bảng app.blobs (base64)."""
    remote = True

    def __init__(self, url, anon_key, app_key):
        u = urlparse(url)
        self.host = u.netloc
        self.anon = anon_key
        self.key = app_key
        self.lock = threading.RLock()
        self.conn = None

    def _bind(self, sql, args):
        parts = sql.split("?")
        if len(parts) - 1 != len(args):
            raise ValueError("Số tham số SQL không khớp")
        out = [parts[0]]
        for a, rest in zip(args, parts[1:]):
            out.append(_lit(a))
            out.append(rest)
        return "".join(out)

    def _call(self, mode, sql):
        body = json.dumps({"p_key": self.key, "p_mode": mode, "p_sql": sql}).encode("utf-8")
        headers = {"Content-Type": "application/json", "apikey": self.anon,
                   "Authorization": "Bearer " + self.anon}
        last = None
        with self.lock:
            for _ in range(2):  # thử lại 1 lần nếu kết nối giữ sẵn đã đóng
                try:
                    if self.conn is None:
                        self.conn = http.client.HTTPSConnection(self.host, timeout=25)
                    self.conn.request("POST", "/rest/v1/rpc/qt_rpc", body=body, headers=headers)
                    resp = self.conn.getresponse()
                    raw = resp.read()
                    if resp.status >= 400:
                        raise RuntimeError(f"CSDL trả lỗi {resp.status}: {raw[:300].decode('utf-8', 'replace')}")
                    return json.loads(raw.decode("utf-8")) if raw else []
                except (http.client.HTTPException, OSError) as e:
                    last = e
                    try:
                        self.conn.close()
                    except Exception:
                        pass
                    self.conn = None
        raise RuntimeError(f"Không kết nối được CSDL: {last}")

    def q(self, sql, args=()):
        return self._call("q", self._bind(sql, args)) or []

    def exec(self, sql, args=()):
        bound = self._bind(sql, args)
        if _ID_TABLES.match(bound):
            rows = self._call("q", bound + " RETURNING id")
            return rows[0]["id"] if rows else None
        self._call("x", bound)
        return None

    def put_file(self, project_id, filename, data):
        key = "blob:" + uuid.uuid4().hex
        self.exec("INSERT INTO blobs(key, project_id, data) VALUES(?,?,?)",
                  (key, project_id, base64.b64encode(data).decode("ascii")))
        return key

    def get_file(self, stored):
        r = self.one("SELECT data FROM blobs WHERE key=?", (stored,))
        if not r:
            raise FileNotFoundError(stored)
        return base64.b64decode(r["data"])

    def del_file(self, stored):
        self.exec("DELETE FROM blobs WHERE key=?", (stored,))


def open_db(path, upload_dir=None):
    """Chọn CSDL theo môi trường: Supabase nếu đủ biến môi trường, ngược lại SQLite."""
    url, anon, key = (os.environ.get(k, "").strip() for k in ("SUPABASE_URL", "SUPABASE_ANON_KEY", "APP_DB_KEY"))
    if url and anon and key:
        return RemoteDB(url, anon, key)
    return DB(path, upload_dir)
