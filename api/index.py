"""Điểm vào Vercel (Python serverless). Mọi đường dẫn được rewrite về đây (xem vercel.json).
Đường dẫn gốc nằm trong query `__route`; Handler tự khôi phục và tự khởi tạo CSDL khi cần."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.server import Handler as handler  # noqa: E402,F401
