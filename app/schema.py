"""Định nghĩa biểu mẫu, phân quyền nhập liệu và quy trình duyệt.

Cấu trúc dữ liệu của một dự án gồm các "form" (tương ứng sheet trong file Excel gốc).
Mỗi form có các khối: fields (ô đơn) và table (bảng nhiều dòng). Mỗi trường/cột
có danh sách role được phép nhập (roles). Đây là nguồn chân lý cho cả server lẫn giao diện.
"""

ROLES = {
    "admin": "Quản trị hệ thống",
    "ban_qlda": "Ban QLDA / Chủ đầu tư (nhập liệu)",
    "kbnn": "Cơ quan thanh toán KBNN (nhập liệu phần của KBNN)",
    "ke_toan": "Kế toán (kiểm tra, duyệt, kết xuất)",
    "lanh_dao": "Lãnh đạo (xem, in để ký)",
}

ROLE_CDT = ["ban_qlda", "admin"]   # số liệu do Chủ đầu tư nhập
ROLE_KBNN = ["kbnn", "admin"]      # số liệu do KBNN nhập
ROLE_CDT_KBNN = ["ban_qlda", "kbnn", "admin"]

# Nhóm chi phí đầu tư (Mẫu 01 mục II, Mẫu 04)
CATEGORIES = [
    ("I", "Bồi thường, hỗ trợ, tái định cư"),
    ("II", "Xây dựng"),
    ("III", "Thiết bị"),
    ("IV", "Quản lý dự án"),
    ("V", "Tư vấn"),
    ("VI", "Chi phí khác"),
    ("VII", "Dự phòng"),
]

# Loại tài liệu đính kèm
ATTACH_TYPES = {
    "quyet_dinh": "Quyết định (phê duyệt dự án, dự toán, chỉ định thầu...)",
    "hop_dong": "Hợp đồng và phụ lục hợp đồng",
    "bien_ban": "Biên bản nghiệm thu, bàn giao",
    "chung_tu": "Chứng từ thanh toán / xác nhận KBNN",
    "khac": "Khác (file gốc, tài liệu khác)",
}
REQUIRED_ATTACH = ["quyet_dinh", "hop_dong", "bien_ban", "chung_tu"]

STATUSES = {
    "nhap": "Đang nhập liệu",
    "cho_kiem_tra": "Chờ kế toán kiểm tra",
    "da_kiem_tra": "Kế toán đã kiểm tra",
    "khoa": "Đã khóa - trình lãnh đạo ký",
}

# Thông tin cơ quan in trên biểu mẫu (sửa theo đơn vị thực tế)
ORG = {
    "cap_tren": "UBND XÃ TÂN PHÚ",
    "don_vi": "BAN QLDA ĐTXD XÃ",
    "quoc_hieu": "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
    "tieu_ngu": "Độc lập - Tự do - Hạnh phúc",
    "nguoi_lap": "Nguyễn Thị Vân",
    "chu_dau_tu": "Nguyễn Ngọc Nguyên",
}

# Chuyển trạng thái: action -> điều kiện
TRANSITIONS = {
    "gui_kiem_tra": {"label": "Gửi kế toán kiểm tra", "from": ["nhap"], "roles": ["admin", "ban_qlda"], "to": "cho_kiem_tra", "no_error": True, "note": False},
    "xac_nhan": {"label": "Kế toán xác nhận đã kiểm tra", "from": ["cho_kiem_tra"], "roles": ["ke_toan", "admin"], "to": "da_kiem_tra", "no_error": True, "note": False},
    "tra_lai": {"label": "Trả lại để sửa", "from": ["cho_kiem_tra", "da_kiem_tra"], "roles": ["ke_toan", "admin"], "to": "nhap", "no_error": False, "note": True},
    "khoa": {"label": "Khóa hồ sơ, trình lãnh đạo ký", "from": ["da_kiem_tra"], "roles": ["ke_toan", "admin"], "to": "khoa", "no_error": True, "note": False},
    "mo_khoa": {"label": "Mở khóa (ghi rõ lý do)", "from": ["khoa"], "roles": ["admin"], "to": "da_kiem_tra", "no_error": False, "note": True},
}


def f(key, label, type_="text", roles=None, **kw):
    d = {"key": key, "label": label, "type": type_, "roles": roles or ROLE_CDT}
    d.update(kw)
    return d


def col(key, label, type_="text", roles=None, **kw):
    return f(key, label, type_, roles, **kw)


def _cat_options():
    return [{"value": c, "label": f"{c}. {n}"} for c, n in CATEGORIES]


CDT_ROWS_DEFAULT = [
    {"nguon": "tinh", "ten": "Vốn tỉnh SDĐ"},
    {"nguon": "xa", "ten": "Vốn xã SDĐ"},
]

FORMS = [
    {
        "code": "thong_tin",
        "title": "Tờ trình & thông tin dự án",
        "print_no": "BIA / TỜ TRÌNH",
        "blocks": [
            {"kind": "fields", "title": "Thông tin dự án", "fields": [
                f("ten_du_an", "Tên dự án"),
                f("ma_du_an", "Mã dự án (Mẫu 03)"),
                f("ten_cong_trinh", "Tên công trình / hạng mục"),
                f("chu_dau_tu", "Chủ đầu tư"),
                f("dia_diem", "Địa điểm xây dựng"),
                f("tg_kc", "Ngày khởi công", "date"),
                f("tg_ht", "Ngày hoàn thành", "date"),
                f("ngay_nghiem_thu", "Ngày nghiệm thu đưa vào sử dụng", "date"),
                f("co_quan_tt", "Cơ quan thanh toán (KBNN)"),
                f("tmdt_duoc_duyet", "Tổng mức đầu tư được duyệt (đồng)", "money"),
                f("von_xa_tmdt", "Trong đó: vốn xã (đồng)", "money"),
            ]},
        ],
    },
    {
        "code": "mau01",
        "title": "Mẫu 01 - Báo cáo tổng hợp quyết toán",
        "print_no": "Mẫu số 01/QTDA",
        "blocks": [
            {"kind": "fields", "title": "Thuyết minh", "fields": [
                f("thuan_loi_kho_khan", "a) Thuận lợi, khó khăn", "textarea"),
                f("thay_doi_noi_dung", "b) Những thay đổi nội dung so với quyết định đầu tư", "textarea"),
                f("kien_nghi", "3) Kiến nghị giải quyết vướng mắc, tồn tại (nếu có)", "textarea"),
            ]},
            {"kind": "summary", "key": "_mau01", "title": "Số liệu tổng hợp (tự tính)"},
        ],
    },
    {
        "code": "mau02",
        "title": "Mẫu 02 - Danh mục văn bản pháp lý & hợp đồng",
        "print_no": "Mẫu số 02/QTDA",
        "blocks": [
            {"kind": "table", "key": "van_ban", "label": "Danh mục văn bản", "columns": [
                col("nhom", "Nhóm", "select", options=[
                    {"value": "I", "label": "I. Văn bản pháp lý"},
                    {"value": "II", "label": "II. Hợp đồng"},
                    {"value": "III", "label": "III. Kết luận thanh tra/kiểm toán"}]),
                col("noi_dung", "Nội dung", "textarea"),
                col("so_van_ban", "Số, ngày, tháng, năm ban hành"),
                col("co_quan", "Cơ quan ban hành / đơn vị ký"),
            ]},
            {"kind": "fields", "title": "Mục III", "fields": [
                f("ket_luan_thanh_tra", "Kết luận thanh tra, kiểm toán, điều tra (ghi 'Không có' nếu không)"),
            ]},
        ],
    },
    {
        "code": "mau03",
        "title": "Mẫu 03 - Bảng đối chiếu số liệu giải ngân",
        "print_no": "Mẫu số 03/QTDA",
        "wide": True,
        "blocks": [
            {"kind": "table", "key": "doi_chieu", "label": "Giải ngân: CĐT nhập cột 'Chủ đầu tư'; KBNN nhập cột 'Cơ quan thanh toán'",
             "fixed": True, "fixed_rows": CDT_ROWS_DEFAULT, "columns": [
                col("ten", "Nguồn vốn", roles=ROLE_CDT),
                col("c_giao", "CĐT: Vốn được giao", "money", ROLE_CDT),
                col("c_kl", "CĐT: Thanh toán KLHT", "money", ROLE_CDT),
                col("c_tu", "CĐT: Tạm ứng", "money", ROLE_CDT),
                col("k_giao", "KBNN: Vốn được giao", "money", ROLE_KBNN),
                col("k_kl", "KBNN: Thanh toán KLHT", "money", ROLE_KBNN),
                col("k_tu", "KBNN: Tạm ứng", "money", ROLE_KBNN),
            ]},
            {"kind": "fields", "title": "Nhận xét & giải thích", "fields": [
                f("giai_thich_chenh_lech", "Giải thích nguyên nhân chênh lệch", "textarea", ROLE_CDT_KBNN),
                f("nhan_xet_kbnn", "Nhận xét, kiến nghị của cơ quan thanh toán", "textarea", ROLE_KBNN),
            ]},
        ],
    },
    {
        "code": "mau04",
        "title": "Mẫu 04 - Chi tiết chi phí đầu tư đề nghị quyết toán",
        "print_no": "Mẫu số 04/QTDA",
        "wide": True,
        "blocks": [
            {"kind": "table", "key": "chi_phi", "label": "Chi tiết chi phí", "columns": [
                col("nhom", "Nhóm chi phí", "select", options=_cat_options()),
                col("noi_dung", "Nội dung chi phí", "textarea"),
                col("tmdt", "TMĐT / dự toán được duyệt", "money"),
                col("de_nghi", "Giá trị đề nghị quyết toán", "money"),
                col("nguyen_nhan", "Nguyên nhân tăng, giảm", "textarea"),
                col("chenh", "Chênh lệch (QT - TMĐT)", "money", calc=True),
            ]},
            {"kind": "summary", "key": "_mau04", "title": "Tổng hợp theo nhóm (tự tính)"},
        ],
    },
    {
        "code": "mau05",
        "title": "Mẫu 05 - Chi tiết giá trị tài sản hình thành",
        "print_no": "Mẫu số 05/QTDA",
        "wide": True,
        "blocks": [
            {"kind": "table", "key": "tai_san", "label": "Tài sản hình thành", "columns": [
                col("ten", "Tên và ký hiệu tài sản; quy mô", "textarea"),
                col("dvt", "Đơn vị tính"),
                col("sl", "Số lượng", "number"),
                col("don_gia", "Giá đơn vị (đồng)", "money"),
                col("nguyen_gia", "Tổng nguyên giá (đồng)", "money", calc=True),
                col("ngay_sd", "Ngày đưa vào sử dụng", "date"),
                col("don_vi_tiep_nhan", "Đơn vị tiếp nhận sử dụng"),
            ]},
        ],
    },
    {
        "code": "mau06",
        "title": "Mẫu 06 - Vật tư, thiết bị tồn đọng",
        "print_no": "Mẫu số 06/QTDA",
        "blocks": [
            {"kind": "table", "key": "vat_tu", "label": "Vật tư, thiết bị tồn đọng", "columns": [
                col("nhom", "Nhóm", "select", options=[
                    {"value": "I", "label": "I. Giao đơn vị tiếp nhận"},
                    {"value": "II", "label": "II. Xử lý theo quy định"}]),
                col("danh_muc", "Danh mục"),
                col("dvt", "Đơn vị tính"),
                col("sl", "Số lượng", "number"),
                col("don_gia", "Giá đơn vị (đồng)", "money"),
                col("gia_tri_con_lai", "Giá trị còn lại (đồng)", "money"),
                col("don_vi_xu_ly", "Đơn vị tiếp nhận / xử lý"),
            ]},
        ],
    },
    {
        "code": "mau07",
        "title": "Mẫu 07 - Tình hình công nợ của dự án",
        "print_no": "Mẫu số 07/QTDA",
        "wide": True,
        "blocks": [
            {"kind": "table", "key": "cong_no", "label": "Công nợ theo nhà thầu / đơn vị", "columns": [
                col("don_vi", "Tên cá nhân, đơn vị thực hiện"),
                col("noi_dung", "Nội dung công việc, hợp đồng", "textarea"),
                col("gia_tri_qt", "Giá trị đề nghị quyết toán", "money"),
                col("da_giai_ngan", "Vốn đã giải ngân", "money"),
                col("phai_thu", "Phải thu (= đã GN - QT)", "money", calc=True),
                col("phai_tra", "Phải trả (= QT - đã GN)", "money", calc=True),
                col("ghi_chu", "Ghi chú"),
            ]},
        ],
    },
]

FORM_BY_CODE = {fm["code"]: fm for fm in FORMS}


def default_form_data(code):
    """Dữ liệu mặc định cho một form khi tạo dự án mới."""
    fm = FORM_BY_CODE[code]
    data = {}
    for blk in fm["blocks"]:
        if blk["kind"] == "fields":
            for fd in blk["fields"]:
                data[fd["key"]] = None if fd["type"] == "money" else ""
        elif blk["kind"] == "table":
            if blk.get("fixed"):
                rows = []
                for r in blk["fixed_rows"]:
                    row = {c["key"]: (0 if c["type"] == "money" else "") for c in blk["columns"]}
                    row.update(r)
                    rows.append(row)
                data[blk["key"]] = rows
            else:
                data[blk["key"]] = []
    return data


def column_roles(code, table_key, col_key):
    fm = FORM_BY_CODE[code]
    for blk in fm["blocks"]:
        if blk["kind"] == "table" and blk["key"] == table_key:
            for c in blk["columns"]:
                if c["key"] == col_key:
                    return c["roles"]
    return None


def field_roles(code, key):
    fm = FORM_BY_CODE[code]
    for blk in fm["blocks"]:
        if blk["kind"] == "fields":
            for fd in blk["fields"]:
                if fd["key"] == key:
                    return fd["roles"]
    return None


def can_edit(role, status, roles):
    """Quyền nhập liệu một ô/trường dựa trên vai trò, trạng thái và danh sách roles."""
    if status == "khoa":
        return False
    if role == "admin":
        return True
    if status != "nhap":
        return False
    return role in (roles or [])


def transition_allowed(action, role, status):
    t = TRANSITIONS.get(action)
    if not t:
        return False
    return status in t["from"] and role in t["roles"]
