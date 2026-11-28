"""Xuất biểu mẫu quyết toán ra file Excel (.xlsx), bố cục theo Thông tư 73/2026/TT-BTC.

Mỗi biểu mẫu là một sheet. Các ô tổng và ô tính (chênh lệch, thành tiền, phải thu/trả...)
được ghi dưới dạng CÔNG THỨC Excel để kế toán có thể kiểm tra trực tiếp.
"""
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import schema as S
from .vn import number_to_words

MONEY = "#,##0;[Red]-#,##0"
THIN = Side(style="thin", color="000000")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="E7EBF0")
TOT_FILL = PatternFill("solid", fgColor="F5F7FA")
DRAFT_FONT = Font(bold=True, color="C00000", size=20)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
RIGHT = Alignment(horizontal="right", vertical="top")

WIDE = {"mau03", "mau04", "mau05", "mau07"}
FORM_NO = {
    "mau01": "Mẫu số 01/QTDA", "mau02": "Mẫu số 02/QTDA", "mau03": "Mẫu số 03/QTDA",
    "mau04": "Mẫu số 04/QTDA", "mau05": "Mẫu số 05/QTDA", "mau06": "Mẫu số 06/QTDA",
    "mau07": "Mẫu số 07/QTDA", "thong_tin": "BIA / TỜ TRÌNH",
}
TITLES = {
    "thong_tin": "TỜ TRÌNH PHÊ DUYỆT QUYẾT TOÁN",
    "mau01": "BÁO CÁO TỔNG HỢP QUYẾT TOÁN VỐN ĐẦU TƯ DỰ ÁN HOÀN THÀNH",
    "mau02": "DANH MỤC VĂN BẢN PHÁP LÝ, HỢP ĐỒNG",
    "mau03": "BẢNG ĐỐI CHIẾU SỐ LIỆU",
    "mau04": "CHI TIẾT CHI PHÍ ĐẦU TƯ ĐỀ NGHỊ QUYẾT TOÁN",
    "mau05": "CHI TIẾT GIÁ TRỊ TÀI SẢN HÌNH THÀNH",
    "mau06": "CHI TIẾT VẬT TƯ, VẬT LIỆU, THIẾT BỊ TỒN ĐỌNG",
    "mau07": "TÌNH HÌNH CÔNG NỢ CỦA DỰ ÁN",
}
SHEET_NAMES = {
    "thong_tin": "To trinh", "mau01": "M01", "mau02": "M02", "mau03": "M03",
    "mau04": "M04", "mau05": "M05", "mau06": "M06", "mau07": "M07",
}


class Sheet:
    """Con trỏ dòng đơn giản để viết biểu mẫu từ trên xuống."""

    def __init__(self, ws, ncols, draft):
        self.ws = ws
        self.ncols = ncols
        self.r = 1
        self.draft = draft

    def header(self, code, project):
        from .schema import ORG
        ws, n = self.ws, self.ncols
        half = max(1, n // 2)
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=half)
        ws.merge_cells(start_row=1, start_column=half + 1, end_row=1, end_column=n)
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=half)
        ws.merge_cells(start_row=2, start_column=half + 1, end_row=2, end_column=n)
        ws["A1"] = ORG["cap_tren"]
        ws["A2"] = ORG["don_vi"]
        ws["A1"].font = Font(bold=True)
        ws["A2"].font = Font(bold=True)
        ws.cell(1, half + 1, ORG["quoc_hieu"]).font = Font(bold=True)
        ws.cell(2, half + 1, ORG["tieu_ngu"]).font = Font(bold=True)
        for rr in (1, 2):
            ws.cell(rr, 1).alignment = CENTER
            ws.cell(rr, half + 1).alignment = CENTER
        self.r = 3
        self.line(FORM_NO.get(code, ""), italic=True, align="right")
        self.line(TITLES.get(code, S.FORM_BY_CODE[code]["title"]), bold=True, size=13, center=True, merge=True)
        sub = f"Dự án: {project['ten_du_an']}" + (f" — Mã số: {project['ma_du_an']}" if project.get("ma_du_an") else "")
        self.line(sub, italic=True, center=True, merge=True)
        if self.draft:
            self.line("BẢN NHÁP — CHƯA KHÓA, CHƯA TRÌNH KÝ", bold=True, center=True, merge=True, color="C00000")
        self.r += 1

    def line(self, text, bold=False, italic=False, size=11, center=False, align=None, merge=True, color=None):
        ws = self.ws
        c = ws.cell(self.r, 1, text)
        c.font = Font(bold=bold, italic=italic, size=size, color=color)
        if merge and self.ncols > 1:
            ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=self.ncols)
        c.alignment = Alignment(horizontal="center" if center else (align or "left"), vertical="center", wrap_text=True)
        self.r += 1

    def blank(self, k=1):
        self.r += k

    def title(self, text):
        self.line(text, bold=True)

    def table(self, headers, rows, widths_hint=None, money_cols=(), formula_cols=None, total=None):
        """rows: list các list giá trị hoặc công thức (chuỗi bắt đầu bằng '=').
        formula_cols: {col_index: lambda rownum: formula}. total: list nhãn/giá trị hoặc công thức cho dòng tổng."""
        ws = self.ws
        for j, h in enumerate(headers, start=1):
            c = ws.cell(self.r, j, h)
            c.font = Font(bold=True)
            c.fill = HEAD_FILL
            c.border = BORDER
            c.alignment = CENTER
        self.r += 1
        first = self.r
        for row in rows:
            rn = self.r
            # dòng nhóm (chỉ có nhãn ở cột đầu): gộp trên toàn bộ bảng
            if isinstance(row[0], str) and row[0] and all(v in ("", None) for v in row[1:]):
                ws.merge_cells(start_row=rn, start_column=1, end_row=rn, end_column=len(headers))
                ws.cell(rn, 1, row[0])
                ws.cell(rn, 1).font = Font(bold=True)
                ws.cell(rn, 1).alignment = WRAP
                for j in range(1, len(headers) + 1):
                    ws.cell(rn, j).border = BORDER
                self.r += 1
                continue
            for j, v in enumerate(row, start=1):
                if formula_cols and (j - 1) in formula_cols:
                    v = formula_cols[j - 1](rn)
                c = ws.cell(rn, j, v)
                c.border = BORDER
                c.alignment = WRAP
                if (j - 1) in money_cols:
                    c.number_format = MONEY
                    c.alignment = RIGHT
            self.r += 1
        last = self.r - 1
        if total is not None:
            rn = self.r
            # nhãn "Tổng cộng" gộp các ô trống bên phải để không bị xuống dòng
            k = 1
            while k < len(total) and total[k] in ("", None):
                k += 1
            if isinstance(total[0], str) and k > 1:
                ws.merge_cells(start_row=rn, start_column=1, end_row=rn, end_column=k)
            for j, v in enumerate(total, start=1):
                if isinstance(v, str) and v in ("SUM", "SUMPOS"):
                    col = get_column_letter(j)
                    if last < first:
                        v = 0
                    elif v == "SUM":
                        v = f"=SUM({col}{first}:{col}{last})"
                    else:  # chỉ cộng các dòng dương (khớp cách tính của hệ thống)
                        v = f'=SUMIF({col}{first}:{col}{last},">0")'
                if j <= k and v in ("", None):
                    c = ws.cell(rn, j)  # ô nằm trong vùng gộp: chỉ định dạng, không ghi giá trị
                else:
                    c = ws.cell(rn, j, v)
                c.font = Font(bold=True)
                c.fill = TOT_FILL
                c.border = BORDER
                c.alignment = WRAP
                if (j - 1) in money_cols:
                    c.number_format = MONEY
                    c.alignment = RIGHT
            self.r += 1
        self.r += 1
        return first, last

    def signature(self, left, right_title, right_name, nguoi_lap, date_line=True):
        from .schema import ORG
        ws = self.ws
        half = max(1, self.ncols // 2)
        if date_line:
            ws.cell(self.r, half + 1, "Tân Phú, ngày ….. tháng ….. năm 2026").font = Font(italic=True)
            ws.merge_cells(start_row=self.r, start_column=half + 1, end_row=self.r, end_column=self.ncols)
            ws.cell(self.r, half + 1).alignment = CENTER
            self.r += 1
        ws.cell(self.r, 1, left).font = Font(bold=True)
        ws.cell(self.r, half + 1, right_title).font = Font(bold=True)
        for col in (1, half + 1):
            ws.cell(self.r, col).alignment = CENTER
        ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=half)
        ws.merge_cells(start_row=self.r, start_column=half + 1, end_row=self.r, end_column=self.ncols)
        self.r += 1
        ws.cell(self.r, 1, "(Ký, ghi rõ họ tên)").font = Font(italic=True)
        ws.cell(self.r, half + 1, "(Ký, đóng dấu, ghi rõ họ tên)").font = Font(italic=True)
        for col in (1, half + 1):
            ws.cell(self.r, col).alignment = CENTER
        ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=half)
        ws.merge_cells(start_row=self.r, start_column=half + 1, end_row=self.r, end_column=self.ncols)
        self.r += 3
        ws.cell(self.r, 1, nguoi_lap).font = Font(bold=True)
        ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=half)
        ws.cell(self.r, 1).alignment = CENTER
        ws.cell(self.r, half + 1, right_name).font = Font(bold=True)
        ws.merge_cells(start_row=self.r, start_column=half + 1, end_row=self.r, end_column=self.ncols)
        ws.cell(self.r, half + 1).alignment = CENTER
        self.r += 1


# Độ rộng cột (ký tự) cho từng biểu mẫu, để bảng dễ đọc khi in
WIDTHS = {
    "mau01": [34, 22, 22, 22],
    "mau02": [8, 50, 30, 30],
    "mau03": [22] + [16] * 9,
    "mau04": [44, 18, 18, 18, 34],
    "mau05": [6, 40, 12, 12, 16, 18, 16, 26],
    "mau06": [10, 36, 10, 12, 16, 18, 26],
    "mau07": [10, 34, 34, 18, 18, 16, 16, 18],
}


def _setup_sheet(ws, code, ncols):
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = "landscape" if code in WIDE else "portrait"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.5
    ws.sheet_view.showGridLines = False
    widths = WIDTHS.get(code)
    for j in range(1, ncols + 1):
        w = widths[j - 1] if widths and j - 1 < len(widths) else 18
        ws.column_dimensions[get_column_letter(j)].width = w


def _sheet_thong_tin(sh, project, forms, calc):
    info = forms["thong_tin"]
    t = calc["_totals"]
    sh.ws.column_dimensions["A"].width = 46
    sh.ws.column_dimensions["B"].width = 60
    rows = [
        ("Chủ đầu tư", info.get("chu_dau_tu")),
        ("1. Tên công trình", info.get("ten_cong_trinh")),
        ("2. Địa điểm xây dựng", info.get("dia_diem")),
        ("3. Thời gian khởi công - hoàn thành", f"{_d(info.get('tg_kc'))} đến {_d(info.get('tg_ht'))}"),
        ("4. Ngày nghiệm thu đưa vào sử dụng", _d(info.get("ngay_nghiem_thu"))),
        ("5. Tổng mức đầu tư được duyệt (đồng)", t["tmdt_duyet"]),
        ("   Bằng chữ", number_to_words(t["tmdt_duyet"])),
        ("6. Giá trị đề nghị quyết toán (đồng)", t["qt_items"]),
        ("   Bằng chữ", number_to_words(t["qt_items"])),
        ("7. Vốn đã giải ngân (đồng)", t["dagn_cdt"]),
    ]
    for k, v in rows:
        sh.ws.cell(sh.r, 1, k).font = Font(bold=True)
        c = sh.ws.cell(sh.r, 2, v)
        c.alignment = WRAP
        if isinstance(v, (int, float)):
            c.number_format = MONEY
        sh.r += 1
    sh.blank()
    sh.signature("NGƯỜI LẬP BIỂU", "CHỦ ĐẦU TƯ", S.ORG["chu_dau_tu"], S.ORG["nguoi_lap"])


def _d(s):
    if not s:
        return "……/……/………"
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return str(s)


def _sheet_mau01(sh, project, forms, calc):
    m = forms["mau01"]
    c = calc["mau01"]
    sh.line(f"- Tên dự án: {project['ten_du_an']}; TMĐT được duyệt: {c['tmdt_tong']:,} đồng".replace(",", "."))
    sh.blank()
    sh.title("I. Vốn đầu tư")
    sh.table(["Nguồn vốn", "TMĐT/dự toán được duyệt", "Vốn kế hoạch được giao", "Vốn đã giải ngân"],
             [["Vốn ngân sách tỉnh", c["tmdt_tinh"], c["giao_tinh"], c["dagn_tinh"]],
              ["Vốn ngân sách xã", c["tmdt_xa"], c["giao_xa"], c["dagn_xa"]]],
             money_cols=(1, 2, 3), total=["Tổng cộng", "SUM", "SUM", "SUM"])
    sh.title("II. Chi phí đầu tư (theo Mẫu 04)")
    rows = [[f"{r['nhom']}. {r['ten']}" if r["nhom"] else r["ten"], r["tmdt"], r["qt"], r["chenh"]] for r in c["nhom"][:-1]]
    first = sh.r + 1
    sh.table(["Nhóm chi phí", "TMĐT/dự toán được duyệt", "Giá trị đề nghị QT", "Tăng (+) / giảm (-)"],
             [[r[0], r[1], r[2], f"=C{first + i}-B{first + i}"] for i, r in enumerate(rows)],
             money_cols=(1, 2, 3), total=["Tổng cộng", "SUM", "SUM", "SUM"])
    sh.title("III. Chi phí đầu tư không tính vào giá trị tài sản: 0 đồng")
    sh.title("IV. Giá trị tài sản hình thành")
    sh.table(["Nội dung", "Giá trị (đồng)"], [["Giá trị thực tế theo công nợ (Mẫu 07)", c["gia_tri_tai_san"]]], money_cols=(1,))
    sh.title("V. Thuyết minh báo cáo quyết toán")
    sh.line(f"a) Thuận lợi, khó khăn: {m.get('thuan_loi_kho_khan') or ''}")
    sh.line(f"b) Những thay đổi nội dung so với quyết định đầu tư: {m.get('thay_doi_noi_dung') or ''}")
    sh.line(f"3. Kiến nghị: {m.get('kien_nghi') or ''}")
    sh.blank()
    sh.signature("NGƯỜI LẬP BIỂU", "CHỦ ĐẦU TƯ", S.ORG["chu_dau_tu"], S.ORG["nguoi_lap"])


def _sheet_mau02(sh, project, forms, calc):
    rows = []
    labels = {"I": "I. Các văn bản pháp lý", "II": "II. Hợp đồng, phụ lục hợp đồng"}
    for grp in ("I", "II"):
        rows.append([labels[grp], "", "", ""])
        n = 0
        for r in forms["mau02"]["van_ban"]:
            if r.get("nhom") == grp:
                n += 1
                rows.append([n, r.get("noi_dung"), r.get("so_van_ban"), r.get("co_quan")])
    sh.table(["Số TT", "Nội dung", "Số, ngày, tháng, năm ban hành", "Cơ quan ban hành"], rows)
    sh.line(f"III. Kết luận thanh tra, kiểm toán, điều tra: {forms['mau02'].get('ket_luan_thanh_tra') or 'Không có'}")
    sh.blank()
    sh.signature("NGƯỜI LẬP BIỂU", "CHỦ ĐẦU TƯ", S.ORG["chu_dau_tu"], S.ORG["nguoi_lap"])


def _sheet_mau03(sh, project, forms, calc):
    rows = []
    data = forms["mau03"]["doi_chieu"]
    first = sh.r + 2  # sau 2 dòng tiêu đề
    for i, r in enumerate(data):
        rn = first + i
        rows.append([r.get("ten"), r.get("c_giao"), r.get("c_kl"), r.get("c_tu"), f"=C{rn}+D{rn}",
                     r.get("k_giao"), r.get("k_kl"), r.get("k_tu"), f"=G{rn}+H{rn}", f"=I{rn}-E{rn}"])
    cols = ["Nguồn vốn", "CĐT: Được giao", "CĐT: TT KLHT", "CĐT: Tạm ứng", "CĐT: Đã giải ngân",
            "KBNN: Được giao", "KBNN: TT KLHT", "KBNN: Tạm ứng", "KBNN: Đã giải ngân", "Chênh lệch"]
    money = tuple(range(1, 10))
    # tiêu đề 2 tầng
    ws = sh.ws
    ws.cell(sh.r, 2, "Số liệu của chủ đầu tư").font = Font(bold=True)
    ws.merge_cells(start_row=sh.r, start_column=2, end_row=sh.r, end_column=5)
    ws.cell(sh.r, 6, "Số liệu của cơ quan thanh toán").font = Font(bold=True)
    ws.merge_cells(start_row=sh.r, start_column=6, end_row=sh.r, end_column=9)
    for j in range(2, 11):
        ws.cell(sh.r, j).alignment = CENTER
        ws.cell(sh.r, j).fill = HEAD_FILL
    sh.r += 1
    f0, last = sh.table(cols, rows, money_cols=money,
                        total=["Tổng cộng", "SUM", "SUM", "SUM", "SUM", "SUM", "SUM", "SUM", "SUM", "SUM"])
    # sh.table bắt đầu ghi từ hàng header; đảm bảo công thức trỏ đúng dòng dữ liệu
    sh.line("II. Nhận xét, giải thích nguyên nhân chênh lệch, kiến nghị của cơ quan thanh toán:", bold=True)
    sh.line(forms["mau03"].get("nhan_xet_kbnn") or "")
    sh.line("Giải thích nguyên nhân chênh lệch: " + (forms["mau03"].get("giai_thich_chenh_lech") or ""))
    sh.blank()
    sh.signature("CHỦ ĐẦU TƯ", "THỦ TRƯỞNG CƠ QUAN THANH TOÁN", S.ORG["chu_dau_tu"], "")


def _sheet_mau04(sh, project, forms, calc):
    names = dict(S.CATEGORIES)
    cols = ["Nội dung chi phí", "TMĐT / dự toán được duyệt", "Giá trị đề nghị QT", "Tăng (+) / giảm (-)", "Nguyên nhân tăng, giảm"]
    ws = sh.ws
    # ghi tay từng nhóm để có tiêu đề nhóm
    headers = cols
    for j, h in enumerate(headers, start=1):
        c = ws.cell(sh.r, j, h)
        c.font = Font(bold=True); c.fill = HEAD_FILL; c.border = BORDER; c.alignment = CENTER
    sh.r += 1
    first_data = None
    cur = None
    data_rows = []
    for r in forms["mau04"]["chi_phi"]:
        if r.get("nhom") != cur:
            cur = r.get("nhom")
            c = ws.cell(sh.r, 1, f"{cur}. {names.get(cur, '')}")
            c.font = Font(bold=True)
            for j in range(1, 6):
                ws.cell(sh.r, j).border = BORDER
            sh.r += 1
        rn = sh.r
        vals = [r.get("noi_dung"), r.get("tmdt"), r.get("de_nghi"), f"=C{rn}-B{rn}", r.get("nguyen_nhan")]
        for j, v in enumerate(vals, start=1):
            c = ws.cell(rn, j, v)
            c.border = BORDER
            c.alignment = WRAP
            if j in (2, 3, 4):
                c.number_format = MONEY
        data_rows.append(rn)
        sh.r += 1
    if not data_rows:
        sh.r += 1
        return
    # tổng: cộng các dòng dữ liệu (bỏ qua dòng nhóm)
    rn = sh.r
    ws.cell(rn, 1, "Tổng cộng").font = Font(bold=True)
    for j in (2, 3, 4):
        col = get_column_letter(j)
        c = ws.cell(rn, j, "=" + "+".join(f"{col}{x}" for x in data_rows))
        c.number_format = MONEY
        c.font = Font(bold=True)
    for j in range(1, 6):
        ws.cell(rn, j).fill = TOT_FILL
        ws.cell(rn, j).border = BORDER
    sh.r += 2
    sh.signature("NGƯỜI LẬP BIỂU", "CHỦ ĐẦU TƯ", S.ORG["chu_dau_tu"], S.ORG["nguoi_lap"])


def _sheet_mau05(sh, project, forms, calc):
    first = sh.r + 1  # dòng dữ liệu đầu tiên (sau dòng tiêu đề)
    rows = []
    for k, r in enumerate(forms["mau05"]["tai_san"]):
        rn = first + k
        rows.append([k + 1, r.get("ten"), r.get("dvt"), r.get("sl"), r.get("don_gia"),
                     f"=D{rn}*E{rn}", _d(r.get("ngay_sd")), r.get("don_vi_tiep_nhan")])
    sh.table(["STT", "Tên tài sản; quy mô, công suất", "ĐVT", "Số lượng", "Giá đơn vị (đồng)",
              "Tổng nguyên giá (đồng)", "Ngày đưa vào sử dụng", "Đơn vị tiếp nhận sử dụng"],
             rows, money_cols=(4, 5), total=["Tổng cộng", "", "", "", "", "SUM", "", ""])
    sh.blank()
    sh.signature("NGƯỜI LẬP BIỂU", "CHỦ ĐẦU TƯ", S.ORG["chu_dau_tu"], S.ORG["nguoi_lap"])


def _sheet_mau06(sh, project, forms, calc):
    rows = [[r.get("nhom"), r.get("danh_muc"), r.get("dvt"), r.get("sl"), r.get("don_gia"),
             r.get("gia_tri_con_lai"), r.get("don_vi_xu_ly")] for r in forms["mau06"]["vat_tu"]]
    if not rows:
        rows = [["", "Không có vật tư, vật liệu, thiết bị tồn đọng", "", "", "", "", ""]]
    sh.table(["Nhóm", "Danh mục", "ĐVT", "Số lượng", "Giá đơn vị (đồng)", "Giá trị còn lại (đồng)", "Đơn vị tiếp nhận / xử lý"],
             rows, money_cols=(4, 5))
    sh.blank()
    sh.signature("NGƯỜI LẬP BIỂU", "CHỦ ĐẦU TƯ", S.ORG["chu_dau_tu"], S.ORG["nguoi_lap"])


def _sheet_mau07(sh, project, forms, calc):
    first = sh.r + 1
    rows = []
    for k, (r, c) in enumerate(zip(forms["mau07"]["cong_no"], calc["mau07"]["cong_no"])):
        rn = first + k
        rows.append([k + 1, r.get("don_vi"), r.get("noi_dung"), r.get("gia_tri_qt"), r.get("da_giai_ngan"),
                     f"=E{rn}-D{rn}", f"=D{rn}-E{rn}", r.get("ghi_chu")])
    sh.table(["STT", "Tên cá nhân, đơn vị thực hiện", "Nội dung công việc, hợp đồng", "Giá trị đề nghị QT (đồng)",
              "Vốn đã giải ngân (đồng)", "Phải thu (đồng)", "Phải trả (đồng)", "Ghi chú"],
             rows, money_cols=(3, 4, 5, 6), total=["Tổng cộng", "", "", "SUM", "SUM", "SUMPOS", "SUMPOS", ""])
    sh.blank()
    sh.signature("NGƯỜI LẬP BIỂU", "CHỦ ĐẦU TƯ", S.ORG["chu_dau_tu"], S.ORG["nguoi_lap"])


BUILDERS = {
    "thong_tin": _sheet_thong_tin, "mau01": _sheet_mau01, "mau02": _sheet_mau02, "mau03": _sheet_mau03,
    "mau04": _sheet_mau04, "mau05": _sheet_mau05, "mau06": _sheet_mau06, "mau07": _sheet_mau07,
}
NCOLS = {"thong_tin": 2, "mau01": 4, "mau02": 4, "mau03": 10, "mau04": 5, "mau05": 8, "mau06": 7, "mau07": 8}


def build_workbook(project, forms, calc, codes):
    """Trả về bytes của file .xlsx gồm một sheet cho mỗi biểu mẫu trong codes."""
    wb = Workbook()
    wb.remove(wb.active)
    draft = project["status"] != "khoa"
    for code in codes:
        ws = wb.create_sheet(SHEET_NAMES[code])
        ncols = NCOLS[code]
        _setup_sheet(ws, code, ncols)
        sh = Sheet(ws, ncols, draft)
        sh.header(code, project)
        BUILDERS[code](sh, project, forms, calc)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- nhật ký tài khoản

ACCOUNT_ACTIONS = {
    "DOI_MAT_KHAU": "Tự đổi mật khẩu", "DAT_LAI_MAT_KHAU": "Quản trị đặt lại mật khẩu",
    "TAO_TAI_KHOAN": "Tạo tài khoản", "SUA_TAI_KHOAN": "Sửa tài khoản",
    "KHOA_TAI_KHOAN": "Khóa tài khoản", "MO_KHOA_TAI_KHOAN": "Mở khóa tài khoản",
    "XOA_TAI_KHOAN": "Xóa tài khoản", "XUAT_NHAT_KY": "Xuất nhật ký ra Excel",
    "DANG_NHAP": "Đăng nhập", "DANG_NHAP_THAT_BAI": "Đăng nhập thất bại", "DANG_XUAT": "Đăng xuất",
}
ACCOUNT_LOG_KINDS = {"login": "Đăng nhập", "manage": "Quản lý tài khoản", None: "Tất cả"}


def build_account_log_workbook(logs, kind, exported_by, exported_at):
    """Trả về bytes file .xlsx chứa nhật ký tài khoản (logs: mới nhất trước)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Nhật ký tài khoản"
    heads = [("STT", 6), ("Thời điểm", 20), ("Người thực hiện", 22), ("Thao tác", 28),
             ("Tài khoản", 22), ("Chi tiết", 60)]
    ws.cell(1, 1, "NHẬT KÝ TÀI KHOẢN").font = Font(bold=True, size=14)
    ws.cell(2, 1, f"Phạm vi: {ACCOUNT_LOG_KINDS.get(kind, 'Tất cả')} · Số dòng: {len(logs)} · "
                  f"Xuất lúc {exported_at} (giờ Việt Nam) bởi {exported_by}")
    thin = Side(style="thin", color="999999")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for j, (label, width) in enumerate(heads, 1):
        c = ws.cell(4, j, label)
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDE3F0")
        c.border = border
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(j)].width = width
    for i, lg in enumerate(logs, 1):
        row = [i, lg.get("ts"), lg.get("username"), ACCOUNT_ACTIONS.get(lg.get("action"), lg.get("action")),
               lg.get("target"), lg.get("note")]
        for j, v in enumerate(row, 1):
            c = ws.cell(4 + i, j, v if j == 1 else ("" if v is None else str(v)))
            if j > 1:
                c.data_type = "s"   # luôn là văn bản: tên đăng nhập do người ngoài gõ không được thành công thức
            c.border = border
            c.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "A5"
    if logs:
        ws.auto_filter.ref = f"A4:F{4 + len(logs)}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
