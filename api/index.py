"""Điểm vào Vercel (Python serverless). Mọi đường dẫn được rewrite về đây (xem vercel.json)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import server as _srv  # noqa: E402

_srv.init_db()  # tạo CSDL (/tmp) và tài khoản mẫu nếu chưa có
handler = _srv.Handler
