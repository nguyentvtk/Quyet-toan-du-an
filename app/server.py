"""Máy chủ web (chỉ dùng thư viện chuẩn Python + openpyxl để nhập Excel).

Chạy:
    python3 -m app.server init --dir ..            # tạo CSDL, tài khoản mẫu, nhập 4 file .xlsx
    python3 -m app.server serve --port 8000        # mở http://127.0.0.1:8000
    python3 -m app.server add-user <user> <role> "<họ tên>" <mật khẩu>
"""
import argparse
import glob
import json
import mimetypes
import os
import re
import sys
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

from . import schema as S
from .db import open_db, now_str
from .logic import compute, validate, summarize, summary_for, num
from .printer import render_print
from .importer import import_workbook, attach_source_file

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Trên Vercel chỉ /tmp được ghi (và không bền vững giữa các lần khởi động)
ON_VERCEL = bool(os.environ.get("VERCEL"))
DATA_DIR = "/tmp/quyet_toan_data" if ON_VERCEL else os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "quyet_toan.db")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
STATIC_DIR = os.path.join(BASE_DIR, "app", "static")
# Vercel giới hạn thân request ~4,5MB
MAX_UPLOAD = (4 if ON_VERCEL else 40) * 1024 * 1024

DB_INSTANCE = None


def _db():
    """Trả về CSDL; tự khởi tạo nếu chưa có (cần cho môi trường serverless như Vercel)."""
    global DB_INSTANCE
    if DB_INSTANCE is None:
        init_db()
    return DB_INSTANCE
DEFAULT_USERS = [
    ("admin", "Quản trị hệ thống", "admin"),
    ("bqlda", "Ban QLDA (nhập liệu)", "ban_qlda"),
    ("kbnn", "KBNN (nhập liệu)", "kbnn"),
    ("ketoan", "Kế toán kiểm tra", "ke_toan"),
    ("lanhdao", "Lãnh đạo ký", "lanh_dao"),
]
DEFAULT_PASSWORD = "Hsqt@2026"
ACCOUNT_LOG_EXPORT_MAX = 5000   # số dòng nhật ký tài khoản tối đa trong một file Excel
FAILED_LOGIN_LOG_CAP = 30   # số dòng "đăng nhập thất bại" tối đa ghi trong 10 phút


class ApiError(Exception):
    def __init__(self, status, message, extra=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.extra = extra


# ---------------------------------------------------------------- nghiệp vụ

def project_row(pid):
    p = _db().one("SELECT * FROM projects WHERE id=?", (pid,))
    if not p:
        raise ApiError(404, "Không tìm thấy dự án")
    return p


def attachments_of(pid):
    return _db().q(
        "SELECT id, form, loai, filename, size, uploaded_by, uploaded_at FROM attachments "
        "WHERE project_id=? ORDER BY id", (pid,))


def build_checks(pid):
    forms = _db().get_forms(pid)
    for code in S.FORM_BY_CODE:
        forms.setdefault(code, S.default_form_data(code))
    calc = compute(forms)
    types = {a["loai"] for a in attachments_of(pid)}
    warnings = validate(forms, types, calc)
    return forms, calc, warnings


def form_view(code, data, calc):
    fm = S.FORM_BY_CODE[code]
    calc_rows = {}
    if code == "mau04":
        calc_rows["chi_phi"] = calc["mau04"]["chi_phi"]
    elif code == "mau03":
        calc_rows["doi_chieu"] = calc["mau03"]["doi_chieu"]
    elif code == "mau05":
        calc_rows["tai_san"] = calc["mau05"]["tai_san"]
    elif code == "mau07":
        calc_rows["cong_no"] = calc["mau07"]["cong_no"]
    return {"code": code, "title": fm["title"], "data": data,
            "calc_rows": calc_rows, "summary": summary_for(code, calc)}


def permissions_for(role, status):
    """Quyền nhập liệu theo từng trường/cột để giao diện khóa đúng ô."""
    perms = {}
    for code, fm in S.FORM_BY_CODE.items():
        fp = {"fields": {}, "cols": {}, "rows_add": False}
        for blk in fm["blocks"]:
            if blk["kind"] == "fields":
                for fd in blk["fields"]:
                    fp["fields"][fd["key"]] = S.can_edit(role, status, fd["roles"])
            elif blk["kind"] == "table":
                cols = {c["key"]: S.can_edit(role, status, c["roles"]) for c in blk["columns"] if not c.get("calc")}
                fp["cols"][blk["key"]] = cols
                fp["rows_add"] = fp["rows_add"] or (not blk.get("fixed") and any(cols.values()))
        perms[code] = fp
    return perms


def allowed_actions(role, status):
    return [a for a, t in S.TRANSITIONS.items() if S.transition_allowed(a, role, status)]


def project_detail(pid, user):
    p = project_row(pid)
    forms, calc, warnings = build_checks(pid)
    status = p["status"]
    views = {code: form_view(code, forms[code], calc) for code in S.FORM_BY_CODE}
    return {
        "project": {**p, "status_label": S.STATUSES.get(status, status)},
        "forms": views,
        "warnings": warnings,
        "counts": summarize(warnings),
        "attachments": attachments_of(pid),
        "perms": permissions_for(user["role"], status),
        "actions": allowed_actions(user["role"], status),
        "totals": calc["_totals"],
        "mau01": calc["mau01"],
    }


def sanitize_value(fd, value, label):
    t = fd["type"]
    if t == "money":
        if value in (None, ""):
            return 0
        try:
            n = int(round(float(str(value).replace(".", "").replace(",", "")
                                if isinstance(value, str) else value)))
        except ValueError:
            raise ApiError(400, f"'{label}' phải là số")
        if n < 0:
            raise ApiError(400, f"'{label}' không được âm")
        return n
    if t == "number":
        if value in (None, ""):
            return 0
        try:
            n = float(value)
        except (TypeError, ValueError):
            raise ApiError(400, f"'{label}' phải là số")
        if n < 0:
            raise ApiError(400, f"'{label}' không được âm")
        return int(n) if n.is_integer() else n
    if t == "date":
        s = str(value or "").strip()
        if s and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            raise ApiError(400, f"'{label}' phải có dạng ngày hợp lệ")
        return s
    if t == "select":
        s = str(value or "").strip()
        opts = {o["value"] for o in fd.get("options", [])}
        if s and s not in opts:
            raise ApiError(400, f"'{label}' có giá trị không hợp lệ")
        return s
    s = str(value or "").strip()
    if len(s) > 5000:
        raise ApiError(400, f"'{label}' quá dài")
    return s


def fmt_val(v):
    if v is None or v == "":
        return "(trống)"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        from .vn import fmt_money
        return fmt_money(v)
    return str(v)


def sanitize_form(code, incoming, old, role, status):
    """Chuẩn hóa dữ liệu gửi lên, kiểm quyền từng ô và trả về (data mới, danh sách nhật ký)."""
    fm = S.FORM_BY_CODE[code]
    new = {}
    logs = []
    for blk in fm["blocks"]:
        if blk["kind"] == "fields":
            for fd in blk["fields"]:
                key = fd["key"]
                val = sanitize_value(fd, incoming.get(key), fd["label"])
                new[key] = val
                before = old.get(key)
                if fd["type"] == "money":
                    before = num(before)
                if str(before if before is not None else "") != str(val):
                    if not S.can_edit(role, status, fd["roles"]):
                        raise ApiError(403, f"Không có quyền sửa '{fd['label']}'")
                    logs.append({"field": fd["label"], "old": fmt_val(before), "new": fmt_val(val)})
        elif blk["kind"] == "table":
            key = blk["key"]
            cols = blk["columns"]
            old_rows = old.get(key) or []
            in_rows = incoming.get(key) or []
            if blk.get("fixed"):
                if len(in_rows) != len(old_rows):
                    raise ApiError(400, "Không được thêm/xóa dòng của bảng này")
            rows = []
            for i, r in enumerate(in_rows):
                if not isinstance(r, dict):
                    raise ApiError(400, "Dữ liệu dòng không hợp lệ")
                oldr = old_rows[i] if i < len(old_rows) else None
                row = {}
                if blk.get("fixed") and oldr and "nguon" in oldr:
                    row["nguon"] = oldr["nguon"]  # khóa định danh dòng cố định
                label_row = (r.get("noi_dung") or r.get("ten") or r.get("don_vi") or r.get("danh_muc")
                             or (oldr or {}).get("noi_dung") or f"dòng {i + 1}")
                for c in cols:
                    if c.get("calc"):
                        continue
                    val = sanitize_value(c, r.get(c["key"]), c["label"])
                    row[c["key"]] = val
                    if oldr is None:
                        if val not in ("", 0, None) and not S.can_edit(role, status, c["roles"]):
                            raise ApiError(403, f"Không có quyền nhập '{c['label']}'")
                        continue
                    before = oldr.get(c["key"])
                    if c["type"] == "money":
                        before = num(before)
                    if str(before if before is not None else "") != str(val):
                        if not S.can_edit(role, status, c["roles"]):
                            raise ApiError(403, f"Không có quyền sửa '{c['label']}' ở {label_row}")
                        logs.append({"field": f"{blk['label']} / {label_row} / {c['label']}",
                                     "old": fmt_val(before), "new": fmt_val(val)})
                rows.append(row)
            # dòng bị xóa
            if len(old_rows) > len(in_rows) and not blk.get("fixed"):
                for oldr in old_rows[len(in_rows):]:
                    name = oldr.get("noi_dung") or oldr.get("ten") or oldr.get("don_vi") or oldr.get("danh_muc") or "dòng"
                    if not any(S.can_edit(role, status, c["roles"]) for c in cols if not c.get("calc")):
                        raise ApiError(403, "Không có quyền xóa dòng")
                    logs.append({"field": f"{blk['label']}", "old": f"Xóa dòng: {name}", "new": "-"})
            if len(in_rows) > len(old_rows) and not blk.get("fixed"):
                if not any(S.can_edit(role, status, c["roles"]) for c in cols if not c.get("calc")):
                    raise ApiError(403, "Không có quyền thêm dòng")
                logs.append({"field": f"{blk['label']}", "old": "-", "new": f"Thêm {len(in_rows) - len(old_rows)} dòng"})
            new[key] = rows
    return new, logs


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "QuyetToanWeb/1.0"

    def log_message(self, fmt, *args):  # ghi log gọn
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # --- tiện ích ---
    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status, data, ctype, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            from urllib.parse import quote
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 5 * 1024 * 1024:
            raise ApiError(413, "Dữ liệu quá lớn")
        raw = self.rfile.read(n) if n else b"{}"
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            raise ApiError(400, "JSON không hợp lệ")

    def _user(self):
        auth = self.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else ""
        u = _db().user_by_token(token)
        if not u:
            raise ApiError(401, "Chưa đăng nhập hoặc phiên đã hết hạn")
        return u

    def _handle(self, method):
        try:
            parsed = urlparse(self.path)
            path = unquote(parsed.path)
            qs = parse_qs(parsed.query)
            # Trên Vercel mọi request được rewrite về /api/index?__route=<đường dẫn gốc>
            if "__route" in qs:
                path = qs.pop("__route")[0] or "/"
                if not path.startswith("/"):
                    path = "/" + path
            if not path.startswith("/api/"):
                return self._static(path)
            parts = [p for p in path.split("/") if p][1:]  # bỏ 'api'
            result = self._route(method, parts, qs)
            if isinstance(result, tuple) and result[0] == "__raw__":
                _, status, data, ctype, fname = result
                return self._send_bytes(status, data, ctype, fname)
            self._send_json(200, result)
        except ApiError as e:
            payload = {"error": e.message}
            if e.extra is not None:
                payload["detail"] = e.extra
            self._send_json(e.status, payload)
        except Exception as e:  # lỗi bất ngờ
            import traceback
            traceback.print_exc()
            self._send_json(500, {"error": f"Lỗi máy chủ: {e}"})

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    # --- phục vụ file tĩnh ---
    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.normpath(os.path.join(STATIC_DIR, path.lstrip("/")))
        if not full.startswith(STATIC_DIR) or not os.path.isfile(full):
            return self._send_bytes(404, b"Not found", "text/plain; charset=utf-8")
        with open(full, "rb") as fh:
            data = fh.read()
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self._send_bytes(200, data, ctype)

    def _client_note(self):
        """Địa chỉ IP của trình duyệt (qua proxy của Vercel nếu có) để ghi nhật ký đăng nhập."""
        fwd = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        ip = fwd or (self.client_address[0] if self.client_address else "")
        return ("IP " + ip[:45]) if ip else None

    # --- định tuyến API ---
    def _route(self, method, parts, qs):
        if parts == ["login"] and method == "POST":
            body = self._body_json()
            username = (body.get("username") or "").strip()
            u = _db().check_login(username, body.get("password") or "")
            if not u:
                # Giới hạn số dòng ghi để người ngoài không làm đầy nhật ký bằng cách thử liên tục.
                if _db().recent_account_log_count("DANG_NHAP_THAT_BAI", 600) < FAILED_LOGIN_LOG_CAP:
                    name = username[:64] or "(trống)"
                    _db().add_account_log(name, "DANG_NHAP_THAT_BAI", name, self._client_note())
                raise ApiError(401, "Sai tên đăng nhập hoặc mật khẩu")
            token = _db().new_session(u["id"])
            _db().add_account_log(u["username"], "DANG_NHAP", u["username"], self._client_note())
            return {"token": token, "user": _user_out(u)}
        if parts == ["logout"] and method == "POST":
            auth = self.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else ""
            who = _db().user_by_token(token)
            _db().delete_session(token)
            if who:
                _db().add_account_log(who["username"], "DANG_XUAT", who["username"], self._client_note())
            return {"ok": True}
        if parts == ["meta"] and method == "GET":
            return {
                "roles": S.ROLES, "forms": S.FORMS, "statuses": S.STATUSES,
                "transitions": {k: {"label": v.get("label", k), "to": v["to"], "note": v["note"]} for k, v in S.TRANSITIONS.items()},
                "attach_types": S.ATTACH_TYPES, "required_attach": S.REQUIRED_ATTACH,
                "categories": S.CATEGORIES, "org": S.ORG,
            }
        u = self._user()
        if parts == ["me"] and method == "GET":
            return {"user": _user_out(u)}

        if parts == ["password"] and method == "POST":
            body = self._body_json()
            old, new = body.get("old") or "", body.get("new") or ""
            if not _db().check_login(u["username"], old):
                raise ApiError(400, "Mật khẩu hiện tại không đúng")
            if len(new) < 8:
                raise ApiError(400, "Mật khẩu mới phải có ít nhất 8 ký tự")
            if new == old:
                raise ApiError(400, "Mật khẩu mới phải khác mật khẩu hiện tại")
            if new == DEFAULT_PASSWORD:
                raise ApiError(400, "Không dùng mật khẩu mẫu")
            auth = self.headers.get("Authorization", "")
            _db().set_password(u["id"], new, auth[7:] if auth.startswith("Bearer ") else "")
            _db().add_account_log(u["username"], "DOI_MAT_KHAU", u["username"], "Tự đổi mật khẩu")
            return {"ok": True}

        if parts and parts[0] == "users":
            if u["role"] != "admin":
                raise ApiError(403, "Chỉ quản trị mới quản lý người dùng")
            if parts == ["users"] and method == "GET":
                rows = _db().q("SELECT id, username, full_name, role, active FROM users ORDER BY id")
                return {"users": [{**r, "role_label": S.ROLES.get(r["role"], r["role"])} for r in rows]}
            if parts == ["users"] and method == "POST":
                body = self._body_json()
                username = (body.get("username") or "").strip().lower()
                full_name = (body.get("full_name") or "").strip()
                role, new = body.get("role") or "", body.get("password") or ""
                if not re.fullmatch(r"[a-z0-9][a-z0-9_.]{2,31}", username):
                    raise ApiError(400, "Tên đăng nhập gồm 3-32 ký tự: chữ thường không dấu, số, dấu chấm hoặc gạch dưới")
                if not full_name or len(full_name) > 100:
                    raise ApiError(400, "Nhập họ tên (tối đa 100 ký tự)")
                if role not in S.ROLES:
                    raise ApiError(400, "Vai trò không hợp lệ")
                if len(new) < 8:
                    raise ApiError(400, "Mật khẩu phải có ít nhất 8 ký tự")
                if new == DEFAULT_PASSWORD:
                    raise ApiError(400, "Không dùng mật khẩu mẫu")
                if not _db().check_login(u["username"], body.get("admin_password") or ""):
                    raise ApiError(400, "Mật khẩu quản trị không đúng")
                if _db().one("SELECT id FROM users WHERE username=?", (username,)):
                    raise ApiError(400, "Tên đăng nhập đã tồn tại")
                _db().create_user(username, full_name, role, new)
                _db().add_account_log(u["username"], "TAO_TAI_KHOAN", username, S.ROLES[role])
                return {"ok": True}
            if len(parts) == 3 and parts[1].isdigit() and parts[2] == "active" and method == "POST":
                active = 1 if self._body_json().get("active") else 0
                target = _db().one("SELECT * FROM users WHERE id=?", (int(parts[1]),))
                if not target:
                    raise ApiError(404, "Không tìm thấy người dùng")
                if target["id"] == u["id"]:
                    raise ApiError(400, "Không thể khóa tài khoản của chính bạn")
                if int(target["active"]) != active:
                    _db().exec("UPDATE users SET active=? WHERE id=?", (active, target["id"]))
                    if not active:
                        _db().exec("DELETE FROM sessions WHERE user_id=?", (target["id"],))
                    _db().add_account_log(u["username"], "MO_KHOA_TAI_KHOAN" if active else "KHOA_TAI_KHOAN",
                                          target["username"])
                return {"ok": True}
            if len(parts) == 3 and parts[1].isdigit() and parts[2] == "profile" and method == "POST":
                body = self._body_json()
                target = _db().one("SELECT * FROM users WHERE id=?", (int(parts[1]),))
                if not target:
                    raise ApiError(404, "Không tìm thấy người dùng")
                full_name = (body.get("full_name") or "").strip()
                role = body.get("role") or ""
                if not full_name or len(full_name) > 100:
                    raise ApiError(400, "Nhập họ tên (tối đa 100 ký tự)")
                if role not in S.ROLES:
                    raise ApiError(400, "Vai trò không hợp lệ")
                changes = []
                if full_name != target["full_name"]:
                    changes.append(f"Họ tên: {target['full_name']} → {full_name}")
                if role != target["role"]:
                    if target["id"] == u["id"]:
                        raise ApiError(400, "Không thể đổi vai trò của chính bạn")
                    if not _db().check_login(u["username"], body.get("admin_password") or ""):
                        raise ApiError(400, "Mật khẩu quản trị không đúng")
                    changes.append(f"Vai trò: {S.ROLES.get(target['role'], target['role'])} → {S.ROLES[role]}")
                if changes:
                    _db().exec("UPDATE users SET full_name=?, role=? WHERE id=?", (full_name, role, target["id"]))
                    _db().add_account_log(u["username"], "SUA_TAI_KHOAN", target["username"], "; ".join(changes))
                return {"ok": True, "changed": bool(changes)}
            if len(parts) == 3 and parts[1].isdigit() and parts[2] == "delete" and method == "POST":
                body = self._body_json()
                target = _db().one("SELECT * FROM users WHERE id=?", (int(parts[1]),))
                if not target:
                    raise ApiError(404, "Không tìm thấy người dùng")
                if target["id"] == u["id"]:
                    raise ApiError(400, "Không thể xóa tài khoản của chính bạn")
                if not _db().check_login(u["username"], body.get("admin_password") or ""):
                    raise ApiError(400, "Mật khẩu quản trị không đúng")
                _db().exec("DELETE FROM sessions WHERE user_id=?", (target["id"],))
                _db().exec("DELETE FROM users WHERE id=?", (target["id"],))
                _db().add_account_log(u["username"], "XOA_TAI_KHOAN", target["username"],
                                      f"{target['full_name']} · {S.ROLES.get(target['role'], target['role'])}")
                return {"ok": True}
            if parts == ["users", "logs", "export"] and method == "GET":
                from .excel import build_account_log_workbook, ACCOUNT_LOG_KINDS
                kind = (qs.get("kind") or [None])[0]
                kind = kind if kind in ("login", "manage") else None
                logs = _db().account_logs(limit=ACCOUNT_LOG_EXPORT_MAX, kind=kind)
                stamp = now_str()
                data = build_account_log_workbook(logs, kind, u["username"], stamp)
                _db().add_account_log(u["username"], "XUAT_NHAT_KY", None,
                                      f"{ACCOUNT_LOG_KINDS[kind]} · {len(logs)} dòng")
                fname = f"NhatKyTaiKhoan_{kind or 'tat_ca'}_{stamp[:10]}.xlsx"
                return ("__raw__", 200, data,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", fname)
            if parts == ["users", "logs"] and method == "GET":
                return {"logs": _db().account_logs(kind=(qs.get("kind") or [None])[0])}
            if len(parts) == 3 and parts[1].isdigit() and parts[2] == "password" and method == "POST":
                body = self._body_json()
                target = _db().one("SELECT * FROM users WHERE id=?", (int(parts[1]),))
                if not target:
                    raise ApiError(404, "Không tìm thấy người dùng")
                if target["id"] == u["id"]:
                    raise ApiError(400, "Dùng nút Đổi mật khẩu cho tài khoản của chính bạn")
                if not _db().check_login(u["username"], body.get("admin_password") or ""):
                    raise ApiError(400, "Mật khẩu quản trị không đúng")
                new = body.get("new") or ""
                if len(new) < 8:
                    raise ApiError(400, "Mật khẩu mới phải có ít nhất 8 ký tự")
                if new == DEFAULT_PASSWORD:
                    raise ApiError(400, "Không dùng mật khẩu mẫu")
                _db().set_password(target["id"], new)
                _db().add_account_log(u["username"], "DAT_LAI_MAT_KHAU", target["username"],
                                      "Quản trị đặt lại mật khẩu")
                return {"ok": True}
            raise ApiError(404, "Không tìm thấy")

        if parts == ["projects"] and method == "GET":
            out = []
            for p in _db().q("SELECT * FROM projects ORDER BY id"):
                _, _, w = build_checks(p["id"])
                out.append({**p, "status_label": S.STATUSES.get(p["status"]), "counts": summarize(w)})
            return {"projects": out}
        if parts == ["projects"] and method == "POST":
            if u["role"] not in ("admin", "ban_qlda"):
                raise ApiError(403, "Chỉ Ban QLDA hoặc quản trị được tạo dự án")
            body = self._body_json()
            ten = (body.get("ten_du_an") or "").strip()
            if not ten:
                raise ApiError(400, "Thiếu tên dự án")
            pid = _db().exec("INSERT INTO projects(ten_du_an, ma_du_an, status, created_at, created_by, updated_at) "
                                   "VALUES(?,?,?,?,?,?)", (ten, (body.get("ma_du_an") or "").strip(), "nhap", now_str(), u["username"], now_str()))
            for code in S.FORM_BY_CODE:
                _db().save_form(pid, code, S.default_form_data(code), u["username"])
            _db().add_log(pid, u["username"], "TAO_DU_AN", note=ten)
            return project_detail(pid, u)

        if len(parts) == 2 and parts[0] == "attachments" and parts[1].isdigit() and method == "GET":
            a = _db().one("SELECT * FROM attachments WHERE id=?", (int(parts[1]),))
            if not a:
                raise ApiError(404, "Không có tài liệu")
            try:
                data = _db().get_file(a["stored_path"])
            except (OSError, FileNotFoundError):
                raise ApiError(404, "Không tìm thấy nội dung tài liệu")
            ctype = mimetypes.guess_type(a["filename"])[0] or "application/octet-stream"
            return ("__raw__", 200, data, ctype, a["filename"])

        m = re.fullmatch(r"projects/(\d+)(?:/(.*))?", "/".join(parts))
        if not m:
            raise ApiError(404, "Không tìm thấy API")
        pid = int(m.group(1))
        sub = m.group(2) or ""
        project_row(pid)

        if sub == "" and method == "GET":
            return project_detail(pid, u)

        if sub.startswith("forms/") and method == "PUT":
            code = sub.split("/", 1)[1]
            if code not in S.FORM_BY_CODE:
                raise ApiError(404, "Biểu mẫu không tồn tại")
            p = project_row(pid)
            if p["status"] == "khoa" and u["role"] != "admin":
                raise ApiError(423, "Hồ sơ đã khóa, không thể sửa")
            body = self._body_json()
            old = _db().get_forms(pid).get(code) or S.default_form_data(code)
            # quyền từng ô được kiểm tra trong sanitize_form; không đổi gì thì không ghi
            new, logs = sanitize_form(code, body.get("data") or {}, old, u["role"], p["status"])
            if not logs:
                return project_detail(pid, u)
            _db().save_form(pid, code, {**old, **new}, u["username"])
            for lg in logs:
                _db().add_log(pid, u["username"], "SUA", form=code, field=lg["field"], old=lg["old"], new=lg["new"])
            return project_detail(pid, u)

        if sub == "transition" and method == "POST":
            body = self._body_json()
            action = body.get("action")
            t = S.TRANSITIONS.get(action)
            p = project_row(pid)
            if not t or not S.transition_allowed(action, u["role"], p["status"]):
                raise ApiError(403, "Không thực hiện được thao tác này ở trạng thái hiện tại")
            note = (body.get("note") or "").strip()
            if t["note"] and not note:
                raise ApiError(400, "Cần ghi lý do")
            if t["no_error"]:
                _, _, w = build_checks(pid)
                errs = [x for x in w if x["severity"] == "error"]
                if errs:
                    raise ApiError(409, "Hồ sơ còn lỗi số liệu, chưa thể chuyển bước", extra=errs)
            _db().exec("UPDATE projects SET status=?, updated_at=? WHERE id=?", (t["to"], now_str(), pid))
            _db().add_log(pid, u["username"], "CHUYEN_TRANG_THAI", note=f"{action}: {p['status']} -> {t['to']}"
                                + (f" | {note}" if note else ""))
            return project_detail(pid, u)

        if sub == "logs" and method == "GET":
            limit = min(int((qs.get("limit") or ["500"])[0]), 2000)
            rows = _db().q("SELECT * FROM logs WHERE project_id=? ORDER BY id DESC LIMIT ?", (pid, limit))
            return {"logs": rows}

        if sub == "attachments" and method == "POST":
            if u["role"] == "lanh_dao" or project_row(pid)["status"] == "khoa":
                raise ApiError(403, "Không thể đính kèm tài liệu ở trạng thái hiện tại")
            loai = (qs.get("loai") or ["khac"])[0]
            if loai not in S.ATTACH_TYPES:
                raise ApiError(400, "Loại tài liệu không hợp lệ")
            form = (qs.get("form") or [""])[0] or None
            if form and form not in S.FORM_BY_CODE:
                raise ApiError(400, "Biểu mẫu không hợp lệ")
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_UPLOAD:
                raise ApiError(413, f"File rỗng hoặc vượt quá {MAX_UPLOAD // (1024 * 1024)}MB")
            fname = unquote(self.headers.get("X-Filename") or "tai_lieu")
            fname = os.path.basename(fname)[:200] or "tai_lieu"
            data = self.rfile.read(n)
            stored = _db().put_file(pid, fname, data)
            aid = _db().exec(
                "INSERT INTO attachments(project_id, form, loai, filename, stored_path, size, uploaded_by, uploaded_at) "
                "VALUES(?,?,?,?,?,?,?,?)", (pid, form, loai, fname, stored, len(data), u["username"], now_str()))
            _db().add_log(pid, u["username"], "DINH_KEM", form=form, field=S.ATTACH_TYPES[loai], new=fname)
            return project_detail(pid, u)

        m2 = re.fullmatch(r"attachments/(\d+)", sub)
        if m2 and method == "GET":
            a = _db().one("SELECT * FROM attachments WHERE id=? AND project_id=?", (int(m2.group(1)), pid))
            if not a:
                raise ApiError(404, "Không có tài liệu")
            try:
                data = _db().get_file(a["stored_path"])
            except (OSError, FileNotFoundError):
                raise ApiError(404, "Không tìm thấy nội dung tài liệu")
            ctype = mimetypes.guess_type(a["filename"])[0] or "application/octet-stream"
            return ("__raw__", 200, data, ctype, a["filename"])
        if m2 and method == "DELETE":
            a = _db().one("SELECT * FROM attachments WHERE id=? AND project_id=?", (int(m2.group(1)), pid))
            if not a:
                raise ApiError(404, "Không có tài liệu")
            if project_row(pid)["status"] == "khoa":
                raise ApiError(423, "Hồ sơ đã khóa")
            if a["uploaded_by"] != u["username"] and u["role"] not in ("admin", "ke_toan"):
                raise ApiError(403, "Không có quyền xóa tài liệu này")
            _db().exec("DELETE FROM attachments WHERE id=?", (a["id"],))
            _db().del_file(a["stored_path"])
            _db().add_log(pid, u["username"], "XOA_DINH_KEM", new=a["filename"])
            return project_detail(pid, u)

        if sub == "export" and method == "GET":
            from .excel import build_workbook
            code = (qs.get("form") or ["all"])[0]
            if code != "all" and code not in S.FORM_BY_CODE:
                raise ApiError(400, "Biểu mẫu không hợp lệ")
            p = project_row(pid)
            forms, calc, _ = build_checks(pid)
            codes = list(S.FORM_BY_CODE.keys()) if code == "all" else [code]
            data = build_workbook(p, forms, calc, codes)
            _db().add_log(pid, u["username"], "KET_XUAT_EXCEL", form=code,
                                note=f"Xuất Excel ({S.STATUSES.get(p['status'])})")
            fname = f"QuyetToan_{p['ma_du_an'] or pid}_{code}.xlsx"
            return ("__raw__", 200, data,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", fname)

        if sub == "print" and method == "GET":
            code = (qs.get("form") or ["all"])[0]
            if code != "all" and code not in S.FORM_BY_CODE:
                raise ApiError(400, "Biểu mẫu không hợp lệ")
            p = project_row(pid)
            forms, calc, warnings = build_checks(pid)
            html = render_print(p, forms, calc, warnings, code, u["full_name"])
            _db().add_log(pid, u["username"], "KET_XUAT", form=code,
                                note=f"In/kết xuất biểu mẫu ({S.STATUSES.get(p['status'])})")
            return ("__raw__", 200, html.encode("utf-8"), "text/html; charset=utf-8", None)

        raise ApiError(404, "Không tìm thấy API")


def _user_out(u):
    return {"username": u["username"], "full_name": u["full_name"], "role": u["role"],
            "role_label": S.ROLES.get(u["role"], u["role"])}


# ---------------------------------------------------------------- CLI

def init_db(import_dir=None, password=None):
    password = password or os.environ.get("INIT_PASSWORD") or DEFAULT_PASSWORD
    global DB_INSTANCE
    DB_INSTANCE = open_db(DB_PATH, UPLOAD_DIR)
    if not DB_INSTANCE.remote:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
    if ON_VERCEL and DB_INSTANCE.remote:
        return  # CSDL dùng chung đã được khởi tạo từ máy quản trị (lệnh init)
    if not DB_INSTANCE.one("SELECT id FROM users LIMIT 1"):
        for username, name, role in DEFAULT_USERS:
            DB_INSTANCE.create_user(username, name, role, password)
        print("Đã tạo tài khoản mẫu (đổi mật khẩu sau khi triển khai):")
        for username, name, role in DEFAULT_USERS:
            print(f"  {username:10s} {role:10s} mật khẩu: {password}")
    if import_dir:
        for f in sorted(glob.glob(os.path.join(import_dir, "*.xlsx"))):
            pid = import_workbook(DB_INSTANCE, f, "import")
            if pid is None:
                print(f"Bỏ qua (đã có trong CSDL): {os.path.basename(f)}")
                continue
            attach_source_file(DB_INSTANCE, pid, f, UPLOAD_DIR)
            print(f"Đã nhập dự án #{pid}: {os.path.basename(f)}")


def serve(host, port):
    global DB_INSTANCE
    if DB_INSTANCE is None:
        DB_INSTANCE = open_db(DB_PATH, UPLOAD_DIR)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"Quyết toán dự án đang chạy: http://{host}:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(prog="app.server")
    sub = ap.add_subparsers(dest="cmd")
    p_init = sub.add_parser("init", help="tạo CSDL, tài khoản mẫu, nhập file xlsx")
    p_init.add_argument("--dir", help="thư mục chứa file .xlsx")
    p_serve = sub.add_parser("serve", help="chạy web server")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_add = sub.add_parser("add-user", help="thêm người dùng")
    p_add.add_argument("username")
    p_add.add_argument("role", choices=list(S.ROLES))
    p_add.add_argument("full_name")
    p_add.add_argument("password")
    args = ap.parse_args(argv)
    if args.cmd == "init":
        init_db(args.dir)
    elif args.cmd == "add-user":
        init_db()
        DB_INSTANCE.create_user(args.username, args.full_name, args.role, args.password)
        print("Đã tạo người dùng", args.username)
    else:
        init_db()
        serve(args.host if hasattr(args, "host") else "127.0.0.1", getattr(args, "port", 8000))


if __name__ == "__main__":
    main()
