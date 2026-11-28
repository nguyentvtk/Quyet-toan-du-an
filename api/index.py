"""Điểm vào Vercel (Python serverless). Mọi đường dẫn được rewrite về đây (xem vercel.json).

Vercel đổi đường dẫn thành /api/index, nên đường dẫn gốc được truyền qua query `__route`.
Hàm parse_request khôi phục self.path trước khi app xử lý request.
"""
import os
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import server as _srv  # noqa: E402


class VercelHandler(_srv.Handler):
    def parse_request(self):
        ok = super().parse_request()
        if ok:
            u = urlsplit(self.path)
            pairs = parse_qsl(u.query, keep_blank_values=True)
            route = next((v for k, v in pairs if k == "__route"), None)
            if route is not None:
                rest = [(k, v) for k, v in pairs if k != "__route"]
                if not route.startswith("/"):
                    route = "/" + route
                self.path = route + ("?" + urlencode(rest) if rest else "")
        return ok

    def end_headers(self):  # DEBUG TẠM
        self.send_header("X-Debug-Path", str(getattr(self, "path", "")))
        self.send_header("X-Debug-Raw", str(getattr(self, "raw_requestline", b"")))
        super().end_headers()


_srv.init_db()  # tạo CSDL (/tmp) và tài khoản mẫu nếu chưa có
handler = VercelHandler
