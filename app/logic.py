"""Tính toán các ô công thức (tương đương công thức trong file Excel) và kiểm tra đối chiếu.

Quy ước: mọi số liệu đầu vào là số nguyên đồng. Kết quả kiểm tra gồm:
  - severity 'error'   : sai số liệu, phải sửa trước khi gửi kế toán / khóa hồ sơ
  - severity 'warning' : cần rà soát (thiếu giải thích, thiếu tài liệu...)
  - severity 'info'    : thông tin để kế toán lưu ý
"""
from datetime import date

from .schema import CATEGORIES, REQUIRED_ATTACH, ATTACH_TYPES


def num(x):
    if x is None or x == "":
        return 0
    try:
        return int(round(float(x)))
    except (TypeError, ValueError):
        return 0


def _rows(data, form, key):
    return (data.get(form) or {}).get(key) or []


def _date(s):
    if not s:
        return None
    try:
        y, m, d = map(int, str(s)[:10].split("-"))
        return date(y, m, d)
    except ValueError:
        return None


def compute(all_data):
    """all_data: {form_code: data}. Trả về (calc, totals) dùng cho hiển thị và in."""
    info = all_data.get("thong_tin") or {}
    tmdt_duyet = num(info.get("tmdt_duoc_duyet"))
    von_xa = num(info.get("von_xa_tmdt"))
    calc = {}

    # --- Mẫu 04: chi phí theo nhóm ---
    items04 = _rows(all_data, "mau04", "chi_phi")
    calc_rows04 = []
    by_cat = {c: {"tmdt": 0, "qt": 0} for c, _ in CATEGORIES}
    for r in items04:
        t, q = num(r.get("tmdt")), num(r.get("de_nghi"))
        calc_rows04.append({"chenh": q - t})
        if r.get("nhom") in by_cat:
            by_cat[r["nhom"]]["tmdt"] += t
            by_cat[r["nhom"]]["qt"] += q
    tong04_tmdt = sum(v["tmdt"] for v in by_cat.values())
    tong04_qt = sum(v["qt"] for v in by_cat.values())
    summary04 = []
    for c, name in CATEGORIES:
        summary04.append({"nhom": c, "ten": name, "tmdt": by_cat[c]["tmdt"],
                          "qt": by_cat[c]["qt"], "chenh": by_cat[c]["qt"] - by_cat[c]["tmdt"]})
    summary04.append({"nhom": "", "ten": "Tổng cộng", "tmdt": tong04_tmdt, "qt": tong04_qt,
                      "chenh": tong04_qt - tong04_tmdt, "total": True})
    calc["mau04"] = {"chi_phi": calc_rows04, "_mau04": summary04}

    # --- Mẫu 05: tài sản ---
    items05 = _rows(all_data, "mau05", "tai_san")
    calc_rows05, tong05 = [], 0
    for r in items05:
        ng = num(r.get("sl")) * num(r.get("don_gia"))
        tong05 += ng
        calc_rows05.append({"nguyen_gia": ng})
    calc["mau05"] = {"tai_san": calc_rows05, "tong": tong05}

    # --- Mẫu 07: công nợ ---
    items07 = _rows(all_data, "mau07", "cong_no")
    calc_rows07 = []
    qt07 = dgn07 = tra07 = thu07 = 0
    for r in items07:
        q, g = num(r.get("gia_tri_qt")), num(r.get("da_giai_ngan"))
        thu, tra = g - q, q - g
        qt07 += q
        dgn07 += g
        if tra > 0:
            tra07 += tra
        if thu > 0:
            thu07 += thu
        calc_rows07.append({"phai_thu": thu, "phai_tra": tra})
    calc["mau07"] = {"cong_no": calc_rows07, "tong_qt": qt07, "tong_dgn": dgn07,
                     "tong_phai_tra": tra07, "tong_phai_thu": thu07}

    # --- Mẫu 03: đối chiếu giải ngân ---
    rows03 = _rows(all_data, "mau03", "doi_chieu")
    calc_rows03 = []
    tot = {k: 0 for k in ["c_giao", "c_kl", "c_tu", "k_giao", "k_kl", "k_tu"]}
    for r in rows03:
        c_dgn = num(r.get("c_kl")) + num(r.get("c_tu"))
        k_dgn = num(r.get("k_kl")) + num(r.get("k_tu"))
        calc_rows03.append({"c_dagn": c_dgn, "k_dagn": k_dgn, "chenh": k_dgn - c_dgn})
        for k in tot:
            tot[k] += num(r.get(k))
    tot["c_dagn"] = tot["c_kl"] + tot["c_tu"]
    tot["k_dagn"] = tot["k_kl"] + tot["k_tu"]
    tot["chenh"] = tot["k_dagn"] - tot["c_dagn"]
    calc["mau03"] = {"doi_chieu": calc_rows03, "tong": tot}

    # --- Mẫu 01: tổng hợp (theo Mẫu 04, 03, 05, 07) ---
    tinh_tmdt = tmdt_duyet - von_xa
    tinh_row = rows03[0] if len(rows03) > 0 else {}
    xa_row = rows03[1] if len(rows03) > 1 else {}
    calc["mau01"] = {
        "tmdt_tinh": tinh_tmdt,
        "tmdt_xa": von_xa,
        "tmdt_tong": tmdt_duyet,
        "giao_tinh": num(tinh_row.get("c_giao")),
        "giao_xa": num(xa_row.get("c_giao")),
        "giao_tong": tot["c_giao"],
        "dagn_tinh": num(tinh_row.get("c_kl")) + num(tinh_row.get("c_tu")),
        "dagn_xa": num(xa_row.get("c_kl")) + num(xa_row.get("c_tu")),
        "dagn_tong": tot["c_dagn"],
        "nhom": summary04,
        "gia_tri_tai_san": qt07,
    }
    calc["_totals"] = {
        "tmdt_duyet": tmdt_duyet,
        "tmdt_items": tong04_tmdt,
        "qt_items": tong04_qt,
        "qt_cong_no": qt07,
        "tai_san": tong05,
        "dagn_cdt": tot["c_dagn"],
        "dagn_kbnn": tot["k_dagn"],
    }
    return calc


def _vnd(x):
    from .vn import fmt_money
    return fmt_money(x) + " đ"


def validate(all_data, attach_types, calc):
    """Trả về danh sách cảnh báo: {code, severity, form, message}."""
    out = []

    def add(code, sev, form, msg):
        out.append({"code": code, "severity": sev, "form": form, "message": msg})

    info = all_data.get("thong_tin") or {}
    t = calc["_totals"]
    tmdt = t["tmdt_duyet"]

    # Thông tin bắt buộc
    for key, label in [("ten_du_an", "Tên dự án"), ("ma_du_an", "Mã dự án"), ("tmdt_duoc_duyet", "TMĐT được duyệt")]:
        if not info.get(key):
            add("THIEU_THONG_TIN", "error" if key == "tmdt_duoc_duyet" else "warning", "thong_tin",
                f"Chưa nhập '{label}'.")

    # Ngày tháng
    kc, ht, nt = _date(info.get("tg_kc")), _date(info.get("tg_ht")), _date(info.get("ngay_nghiem_thu"))
    if kc and ht and kc > ht:
        add("NGAY_SAI", "error", "thong_tin", "Ngày khởi công sau ngày hoàn thành.")
    if ht and nt and ht > nt:
        add("NGAY_SAI", "error", "thong_tin", "Ngày hoàn thành sau ngày nghiệm thu đưa vào sử dụng.")
    if not nt:
        add("THIEU_THONG_TIN", "warning", "thong_tin", "Chưa nhập ngày nghiệm thu đưa vào sử dụng.")

    # Mẫu 04 vs TMĐT được duyệt
    if tmdt <= 0:
        add("TMDT_THIEU", "warning", "thong_tin", "TMĐT được duyệt bằng 0 hoặc chưa nhập.")
    elif t["tmdt_items"] != tmdt:
        add("TMDT_LECH", "error", "mau04",
            f"Tổng chi phí Mẫu 04 ({_vnd(t['tmdt_items'])}) không khớp TMĐT được duyệt "
            f"({_vnd(tmdt)}), chênh lệch {_vnd(t['tmdt_items'] - tmdt)}. "
            "Kiểm tra lại từng dòng chi phí hoặc số liệu quyết định phê duyệt.")

    # Mẫu 04 từng dòng
    for i, r in enumerate(_rows(all_data, "mau04", "chi_phi"), start=1):
        name = f"dòng {i} ({r.get('noi_dung') or 'chưa đặt tên'})"
        tt, qt = num(r.get("tmdt")), num(r.get("de_nghi"))
        if not r.get("noi_dung"):
            add("THIEU_NOI_DUNG", "warning", "mau04", f"Mẫu 04 {name}: chưa có nội dung chi phí.")
        if qt > 0 and tt == 0:
            add("MUC_KHONG_CO_DU_TOAN", "warning", "mau04", f"Mẫu 04 {name}: có giá trị quyết toán nhưng không có TMĐT/dự toán.")
        if tt > 0 and qt > tt and not (r.get("nguyen_nhan") or "").strip():
            add("VUOT_DU_TOAN", "warning", "mau04",
                f"Mẫu 04 {name}: quyết toán vượt dự toán {_vnd(qt - tt)} nhưng chưa ghi nguyên nhân.")

    # Quyết toán không được vượt TMĐT
    if tmdt > 0 and t["qt_items"] > tmdt:
        add("QT_VUOT_TMDT", "error", "mau04",
            f"Tổng giá trị đề nghị quyết toán ({_vnd(t['qt_items'])}) vượt TMĐT được duyệt ({_vnd(tmdt)}).")

    # Mẫu 07 khớp với Mẫu 04 và Mẫu 05
    if t["qt_cong_no"] != t["qt_items"]:
        add("CONG_NO_KHONG_KHOP", "error", "mau07",
            f"Tổng giá trị quyết toán Mẫu 07 ({_vnd(t['qt_cong_no'])}) không khớp Mẫu 04 ({_vnd(t['qt_items'])}).")
    if t["tai_san"] != t["qt_cong_no"]:
        add("TAI_SAN_KHONG_KHOP", "error", "mau05",
            f"Giá trị tài sản Mẫu 05 ({_vnd(t['tai_san'])}) không khớp giá trị quyết toán ({_vnd(t['qt_cong_no'])}).")

    for i, r in enumerate(_rows(all_data, "mau05", "tai_san"), start=1):
        if nt and _date(r.get("ngay_sd")) and _date(r.get("ngay_sd")) != nt:
            add("NGAY_TAI_SAN", "warning", "mau05",
                f"Mẫu 05 dòng {i}: ngày đưa vào sử dụng khác ngày nghiệm thu trong thông tin dự án.")

    # Mẫu 07: thanh toán vượt quyết toán; còn phải trả
    for i, (r, c) in enumerate(zip(_rows(all_data, "mau07", "cong_no"), calc["mau07"]["cong_no"]), start=1):
        if num(r.get("da_giai_ngan")) > num(r.get("gia_tri_qt")):
            add("GN_VUOT_QT", "error", "mau07",
                f"Mẫu 07 dòng {i} ({r.get('don_vi') or ''}): đã giải ngân vượt giá trị quyết toán {_vnd(c['phai_thu'])}.")
        if c["phai_tra"] > 0:
            add("CON_PHAI_TRA", "info", "mau07",
                f"Mẫu 07 dòng {i} ({r.get('don_vi') or ''}): còn phải trả {_vnd(c['phai_tra'])}.")

    # Mẫu 03: đối chiếu CĐT với KBNN
    rows03 = _rows(all_data, "mau03", "doi_chieu")
    calc03 = calc["mau03"]["doi_chieu"]
    kbnn_nhap = any(num(r.get(k)) for r in rows03 for k in ("k_giao", "k_kl", "k_tu"))
    if not kbnn_nhap:
        add("KBNN_CHUA_NHAP", "warning", "mau03", "Cơ quan thanh toán (KBNN) chưa nhập số liệu đối chiếu.")
    for r, c in zip(rows03, calc03):
        nm = r.get("ten") or "nguồn vốn"
        if num(r.get("c_kl")) + num(r.get("c_tu")) > num(r.get("c_giao")):
            add("GN_VUOT_GIAO", "error", "mau03", f"Mẫu 03 ({nm}): CĐT giải ngân vượt vốn được giao.")
        if kbnn_nhap and num(r.get("k_kl")) + num(r.get("k_tu")) > num(r.get("k_giao")):
            add("GN_VUOT_GIAO", "error", "mau03", f"Mẫu 03 ({nm}): KBNN giải ngân vượt vốn được giao.")
        if kbnn_nhap and c["chenh"] != 0:
            add("DOI_CHIEU_GIAI_NGAN", "error", "mau03",
                f"Mẫu 03 ({nm}): giải ngân CĐT {_vnd(c['c_dagn'])} khác KBNN {_vnd(c['k_dagn'])}, "
                f"chênh lệch {_vnd(c['chenh'])}.")
        if kbnn_nhap and num(r.get("c_giao")) != num(r.get("k_giao")):
            add("DOI_CHIEU_GIAO", "warning", "mau03", f"Mẫu 03 ({nm}): vốn được giao CĐT và KBNN không khớp.")
    tot03 = calc["mau03"]["tong"]
    if kbnn_nhap and tot03["chenh"] != 0 and not (all_data.get("mau03") or {}).get("giai_thich_chenh_lech", "").strip():
        add("THIEU_GIAI_THICH", "warning", "mau03", "Có chênh lệch giải ngân nhưng chưa ghi giải thích nguyên nhân.")
    if tot03["c_dagn"] != calc["mau07"]["tong_dgn"]:
        add("GN_KHONG_KHOP_CONG_NO", "warning", "mau07",
            f"Vốn đã giải ngân Mẫu 07 ({_vnd(calc['mau07']['tong_dgn'])}) khác Mẫu 03 ({_vnd(tot03['c_dagn'])}).")
    if tmdt and tot03["c_giao"] > tmdt:
        add("GIAO_VUOT_TMDT", "warning", "mau03", "Tổng vốn được giao vượt TMĐT được duyệt.")

    # Mẫu 02: văn bản
    for i, r in enumerate(_rows(all_data, "mau02", "van_ban"), start=1):
        if not (r.get("so_van_ban") or "").strip():
            add("THIEU_VAN_BAN", "warning", "mau02", f"Mẫu 02 dòng {i} ({r.get('noi_dung') or ''}): thiếu số, ngày văn bản.")

    # Tài liệu đính kèm
    for ty in REQUIRED_ATTACH:
        if ty not in attach_types:
            add("THIEU_TAI_LIEU", "warning", "dinh_kem",
                f"Chưa đính kèm tài liệu loại: {ATTACH_TYPES[ty]}.")

    return out


def summarize(warnings):
    counts = {"error": 0, "warning": 0, "info": 0}
    for w in warnings:
        counts[w["severity"]] = counts.get(w["severity"], 0) + 1
    return counts


def summary_for(code, calc):
    """Bảng tổng hợp tự tính của từng biểu mẫu, dùng để hiển thị và in.
    Trả về list {title, columns, rows, total_last}."""
    if code == "mau01":
        c = calc["mau01"]
        return [
            {"title": "I. Vốn đầu tư", "columns": ["Nguồn vốn", "TMĐT/dự toán được duyệt", "Vốn kế hoạch được giao", "Vốn đã giải ngân"],
             "rows": [["Vốn ngân sách tỉnh", c["tmdt_tinh"], c["giao_tinh"], c["dagn_tinh"]],
                      ["Vốn ngân sách xã", c["tmdt_xa"], c["giao_xa"], c["dagn_xa"]],
                      ["Tổng cộng", c["tmdt_tong"], c["giao_tong"], c["dagn_tong"]]], "total_last": True},
            {"title": "II. Chi phí đầu tư (theo Mẫu 04)", "columns": ["Nhóm chi phí", "TMĐT/dự toán được duyệt", "Giá trị đề nghị QT", "Tăng (+) / giảm (-)"],
             "rows": [[f"{r['nhom']}. {r['ten']}", r["tmdt"], r["qt"], r["chenh"]] for r in c["nhom"][:-1]] +
                     [[r["ten"], r["tmdt"], r["qt"], r["chenh"]] for r in c["nhom"][-1:]], "total_last": True},
            {"title": "IV. Giá trị tài sản hình thành", "columns": ["Nội dung", "Giá trị (đồng)"],
             "rows": [["Giá trị thực tế theo công nợ (Mẫu 07)", c["gia_tri_tai_san"]]]},
        ]
    if code == "mau04":
        return [{"title": "Tổng hợp theo nhóm chi phí", "columns": ["Nhóm", "TMĐT/dự toán", "Đề nghị QT", "Chênh lệch"],
                 "rows": [([f"{r['nhom']}. {r['ten']}" if r["nhom"] else r["ten"], r["tmdt"], r["qt"], r["chenh"]]) for r in calc["mau04"]["_mau04"]],
                 "total_last": True}]
    if code == "mau03":
        t = calc["mau03"]["tong"]
        rows = [[(r.get("ten") or ""), r["c_dagn"], r["k_dagn"], r["chenh"]] for r in calc["mau03"]["doi_chieu"]]
        rows.append(["Tổng cộng", t["c_dagn"], t["k_dagn"], t["chenh"]])
        return [{"title": "Đối chiếu giải ngân", "columns": ["Nguồn vốn", "CĐT: đã giải ngân", "KBNN: đã giải ngân", "Chênh lệch"],
                 "rows": rows, "total_last": True}]
    if code == "mau05":
        return [{"title": "Tổng cộng", "columns": ["Nội dung", "Giá trị (đồng)"],
                 "rows": [["Tổng nguyên giá tài sản", calc["mau05"]["tong"]]]}]
    if code == "mau07":
        c = calc["mau07"]
        return [{"title": "Tổng cộng", "columns": ["Giá trị QT", "Đã giải ngân", "Phải thu", "Phải trả"],
                 "rows": [[c["tong_qt"], c["tong_dgn"], c["tong_phai_thu"], c["tong_phai_tra"]]]}]
    return []
