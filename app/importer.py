"""Nhập số liệu từ file Excel quyết toán (mẫu TT73/2026) vào CSDL.

Chỉ lấy GIÁ TRỊ (không lấy công thức) của các ô nhập liệu; các ô tổng hợp được
server tính lại khi hiển thị, nên mọi công thức/số "cứng" trong file gốc sẽ được kiểm tra.
"""
import os
import re
import shutil
import uuid
from datetime import date, datetime

import openpyxl

from .db import now_str
from .schema import FORM_BY_CODE, default_form_data, CATEGORIES

ROMAN = {c for c, _ in CATEGORIES} | {"I", "II", "III", "IV", "V", "VI", "VII"}


def _s(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _n(v):
    if v is None or v == "":
        return 0
    if isinstance(v, (int, float)):
        return int(round(v))
    try:
        return int(round(float(str(v).replace(".", "").replace(",", ""))))
    except ValueError:
        return 0


def _iso_from_text(text):
    """Lấy ngày dd/mm/yyyy (hoặc d/m/yyyy) cuối cùng trong chuỗi."""
    found = re.findall(r"(\d{1,2})/(\d{1,2})/(\d{4})", text or "")
    if not found:
        return ""
    d, m, y = found[-1]
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def _iso_date(v):
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    return _iso_from_text(_s(v))


def _is_stop(ws, r, cols=(1, 2, 6, 7)):
    for c in cols:
        t = _s(ws.cell(r, c).value).upper()
        if "NGƯỜI LẬP" in t or t.startswith("TÂN PHÚ, NGÀY") or "TÂN PHÚ, NGÀY" in t:
            return True
    return False


def _parse_thong_tin(wb):
    tt = wb["TO TRINH"]
    m03 = wb["Mẫu 03"]
    m01 = wb["Mẫu 1"]
    ten_du_an = _s(tt["A8"].value).replace("Dự án:", "").strip()
    tg = _s(tt["D21"].value)
    dates = re.findall(r"(\d{1,2}/\d{1,2}/\d{4})", tg)
    tg_kc = _iso_from_text(dates[0]) if dates else ""
    tg_ht = _iso_from_text(dates[1]) if len(dates) > 1 else ""
    co_quan = _s(m03["C14"].value).split(":", 1)[-1].strip()
    return {
        "ten_du_an": ten_du_an,
        "ma_du_an": _s(m03["C11"].value),
        "ten_cong_trinh": _s(tt["D18"].value),
        "chu_dau_tu": _s(tt["D19"].value),
        "dia_diem": _s(tt["D20"].value),
        "tg_kc": tg_kc,
        "tg_ht": tg_ht,
        "ngay_nghiem_thu": _iso_from_text(_s(tt["B22"].value)),
        "co_quan_tt": co_quan,
        "tmdt_duoc_duyet": _n(tt["D23"].value),
        "von_xa_tmdt": _n(m01["E24"].value),
    }


def _parse_mau01(wb):
    ws = wb["Mẫu 1"]
    out = {"thuan_loi_kho_khan": "", "thay_doi_noi_dung": "", "kien_nghi": ""}
    kien = []
    in_kien = False
    for r in range(50, ws.max_row + 1):
        t = _s(ws.cell(r, 1).value) or _s(ws.cell(r, 2).value)
        if "Thuận lợi" in t:
            out["thuan_loi_kho_khan"] = t.split(":", 1)[-1].strip()
        if t.startswith("3.") and "Kiến nghị" in t:
            in_kien = True
            continue
        if in_kien:
            if _is_stop(ws, r):
                break
            if t:
                kien.append(t)
    out["kien_nghi"] = "\n".join(kien)
    return out


def _parse_mau02(wb):
    ws = wb["Mẫu 2"]
    items, ket_luan, sec = [], "", None
    for r in range(10, ws.max_row + 1):
        if _is_stop(ws, r):
            break
        a = _s(ws.cell(r, 1).value)
        b = _s(ws.cell(r, 2).value)
        if a in ("I", "II", "III"):
            sec = a
            if a == "III":
                for rr in range(r + 1, r + 3):
                    if _s(ws.cell(rr, 2).value):
                        ket_luan = _s(ws.cell(rr, 2).value)
                        break
            continue
        if a.isdigit() and b and sec in ("I", "II"):
            items.append({
                "nhom": sec,
                "noi_dung": b,
                "so_van_ban": _s(ws.cell(r, 6).value),
                "co_quan": _s(ws.cell(r, 8).value),
            })
    return {"van_ban": items, "ket_luan_thanh_tra": ket_luan}


def _find_row(ws, text, start=1, end=None):
    end = end or ws.max_row
    for r in range(start, end + 1):
        for c in (1, 2):
            if text in _s(ws.cell(r, c).value):
                return r
    return None


def _parse_mau03(wb):
    ws = wb["Mẫu 03"]
    lk = _find_row(ws, "Lũy kế")
    rows = []
    for nguon, key in (("tinh", "tỉnh"), ("xa", "xã")):
        rr = None
        for r in range(lk + 1, lk + 6):
            t = _s(ws.cell(r, 2).value).lower()
            if key in t and "chi tiết" not in t and "năm" not in t:
                rr = r
                break
        if rr is None:
            rows.append({"nguon": nguon, "c_giao": 0, "c_kl": 0, "c_tu": 0, "k_giao": 0, "k_kl": 0, "k_tu": 0})
            continue
        rows.append({
            "nguon": nguon,
            "ten": _s(ws.cell(rr, 2).value).lstrip("- ").strip(),
            "c_giao": _n(ws.cell(rr, 3).value),
            "c_kl": _n(ws.cell(rr, 5).value),
            "c_tu": _n(ws.cell(rr, 6).value),
            "k_giao": _n(ws.cell(rr, 7).value),
            "k_kl": _n(ws.cell(rr, 9).value),
            "k_tu": _n(ws.cell(rr, 10).value),
        })
    # Trong file gốc, cột của cơ quan thanh toán (G, I, J) là CÔNG THỨC tham chiếu lại cột
    # chủ đầu tư (vd. G23 = C23), nên không phải số liệu đối chiếu độc lập. Không nhập giá trị đó;
    # KBNN phải tự nhập số liệu thật trên hệ thống.
    for r in rows:
        r["k_giao"] = r["k_kl"] = r["k_tu"] = 0
    # Phần nhận xét, giải thích (văn bản)
    start = _find_row(ws, "II. Nhận xét")
    giai_thich, nhan_xet, sec = [], [], "nx"
    for r in range(start + 1, ws.max_row + 1):
        t = _s(ws.cell(r, 1).value)
        if not t:
            continue
        if t.startswith("Ngày") or "CHỦ ĐẦU TƯ" in t or "THỦ TRƯỞNG" in t:
            break
        if "Giải thích" in t:
            sec = "gt"
            continue
        if "Kiến nghị" in t:
            sec = "nx"
            continue
        if re.match(r"^\d\. ", t):
            # dòng tiêu đề mục (1./2./3.) chỉ dùng để xác định phần, không đưa vào nội dung
            sec = "gt" if "Giải thích" in t else "nx"
            continue
        (giai_thich if sec == "gt" else nhan_xet).append(t)
    return {"doi_chieu": rows, "giai_thich_chenh_lech": "\n".join(giai_thich),
            "nhan_xet_kbnn": "\n".join(nhan_xet)}


def _parse_mau04(wb):
    """Dòng chi tiết nằm dưới mỗi nhóm (I..VII). Nếu nhóm không có dòng chi tiết
    mà chỉ có số tổng trên dòng nhóm (vd. 'Xây dựng' trọn gói) thì lấy chính dòng nhóm làm 1 khoản."""
    ws = wb["Mẫu 04"]
    items = []
    cat, cat_name, cat_vals, cat_children = None, "", None, 0

    def flush():
        if cat is not None and cat_vals is not None and cat_children == 0:
            items.append({"nhom": cat, "noi_dung": cat_name + " (trọn gói)",
                          "tmdt": cat_vals[0], "de_nghi": cat_vals[1], "nguyen_nhan": ""})

    for r in range(11, ws.max_row + 1):
        if _is_stop(ws, r):
            break
        a = _s(ws.cell(r, 1).value)
        b = _s(ws.cell(r, 2).value)
        if a in ROMAN and b:
            flush()
            cat, cat_name = a, b
            d, h = ws.cell(r, 4).value, ws.cell(r, 8).value
            cat_vals = (_n(d), _n(h)) if (d is not None or h is not None) else None
            cat_children = 0
            continue
        if not b or cat is None or b.lower().startswith("tổng"):
            continue
        d, h = ws.cell(r, 4).value, ws.cell(r, 8).value
        if d is None and h is None:
            continue
        cat_children += 1
        items.append({
            "nhom": cat,
            "noi_dung": b,
            "tmdt": _n(d),
            "de_nghi": _n(h),
            "nguyen_nhan": _s(ws.cell(r, 10).value),
        })
    flush()
    return {"chi_phi": items}


def _parse_mau05(wb):
    ws = wb["Mẫu 5"]
    items = []
    for r in range(9, ws.max_row + 1):
        if _is_stop(ws, r):
            break
        ten = _s(ws.cell(r, 2).value)
        if not ten:
            continue
        items.append({
            "ten": ten,
            "dvt": _s(ws.cell(r, 3).value),
            "sl": _n(ws.cell(r, 4).value),
            "don_gia": _n(ws.cell(r, 5).value),
            "ngay_sd": _iso_date(ws.cell(r, 7).value),
            "don_vi_tiep_nhan": _s(ws.cell(r, 8).value),
        })
    return {"tai_san": items}


def _parse_mau07(wb):
    ws = wb["Mẫu 7"]
    items = []
    for r in range(8, ws.max_row + 1):
        if _is_stop(ws, r):
            break
        ten = _s(ws.cell(r, 2).value)
        if not ten or ten.lower().startswith("tổng") or ten.startswith("("):
            continue
        items.append({
            "don_vi": ten.strip(),
            "noi_dung": _s(ws.cell(r, 4).value),
            "gia_tri_qt": _n(ws.cell(r, 6).value),
            "da_giai_ngan": _n(ws.cell(r, 7).value),
            "ghi_chu": _s(ws.cell(r, 10).value),
        })
    return {"cong_no": items}


def import_workbook(db, path, username="import"):
    """Nhập một file .xlsx thành một dự án. Trả về project_id (hoặc None nếu đã tồn tại)."""
    wb = openpyxl.load_workbook(path, data_only=True)
    thong_tin = _parse_thong_tin(wb)
    ma = thong_tin["ma_du_an"]
    if ma and db.one("SELECT id FROM projects WHERE ma_du_an=?", (ma,)):
        return None
    forms = {code: default_form_data(code) for code in FORM_BY_CODE}
    forms["thong_tin"].update(thong_tin)
    forms["mau01"].update(_parse_mau01(wb))
    forms["mau02"].update(_parse_mau02(wb))
    forms["mau03"].update(_parse_mau03(wb))
    forms["mau04"].update(_parse_mau04(wb))
    forms["mau05"].update(_parse_mau05(wb))
    forms["mau07"].update(_parse_mau07(wb))
    pid = db.exec("INSERT INTO projects(ten_du_an, ma_du_an, status, created_at, created_by, updated_at) "
                  "VALUES(?,?,?,?,?,?)",
                  (thong_tin["ten_du_an"], ma, "nhap", now_str(), username, now_str()))
    for code, data in forms.items():
        db.save_form(pid, code, data, username)
    db.add_log(pid, username, "IMPORT", note=f"Nhập số liệu từ file {os.path.basename(path)}")
    return pid


def attach_source_file(db, pid, path, upload_dir, username="import"):
    """Lưu file Excel gốc làm tài liệu đính kèm để đối chiếu về sau."""
    d = os.path.join(upload_dir, str(pid))
    os.makedirs(d, exist_ok=True)
    stored = os.path.join(d, f"{uuid.uuid4().hex}_{os.path.basename(path)}")
    shutil.copy2(path, stored)
    db.exec("INSERT INTO attachments(project_id, form, loai, filename, stored_path, size, uploaded_by, uploaded_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (pid, None, "khac", os.path.basename(path), stored, os.path.getsize(stored), username, now_str()))
