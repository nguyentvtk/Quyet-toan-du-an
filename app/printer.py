"""Kết xuất biểu mẫu quyết toán ra HTML khổ A4 để in hoặc lưu PDF (In > Lưu dưới dạng PDF).

Bố cục theo Thông tư 73/2026/TT-BTC (Mẫu 01..07/QTDA). Số liệu lấy từ CSDL, các ô tổng
được tính lại bởi logic.compute(). Hồ sơ chưa khóa sẽ có dấu "BẢN NHÁP".
"""
import html
from datetime import datetime

from . import schema as S
from .logic import summary_for
from .vn import fmt_money, number_to_words

CSS = """
@page { size: A4 portrait; margin: 14mm 14mm 16mm 16mm; }
@page wide { size: A4 landscape; margin: 12mm 12mm 14mm 12mm; }
* { box-sizing: border-box; }
body { font-family: "Times New Roman", Times, serif; font-size: 12.5pt; color:#000; margin:0; }
.page { page-break-after: always; position: relative; }
.page:last-child { page-break-after: auto; }
.wide { page: wide; }
.hdr { display:flex; justify-content:space-between; font-size: 11.5pt; line-height:1.25; }
.hdr .l { text-align:center; width:45%; }
.hdr .r { text-align:center; width:50%; }
.formno { text-align:right; font-size:10.5pt; font-style: italic; margin-top: 4px; }
h1 { text-align:center; font-size: 14pt; margin: 14px 0 4px; font-weight: bold; text-transform: uppercase; }
.sub { text-align:center; font-style: italic; margin-bottom: 10px; }
table { width:100%; border-collapse: collapse; margin: 6px 0 10px; font-size: 11pt; }
th, td { border: 1px solid #000; padding: 3px 5px; vertical-align: top; }
th { text-align:center; font-weight: bold; background:#f2f2f2; }
td.num { text-align:right; white-space:nowrap; }
td.c { text-align:center; }
tr.tot td { font-weight: bold; }
.field { margin: 4px 0; }
.field .k { font-weight: bold; }
.words { font-style: italic; margin: 0 0 6px 18px; }
.sign { display:flex; justify-content:space-between; margin-top: 18px; text-align:center; font-size: 12pt; }
.sign div { width: 45%; }
.sign .d { font-style: italic; font-size: 11pt; }
.sign .n { margin-top: 70px; font-weight: bold; }
.wm { position: fixed; top: 40%; left: 10%; font-size: 90pt; color: rgba(200,0,0,.12);
      transform: rotate(-30deg); font-weight: bold; letter-spacing: 6px; pointer-events:none; }
.note { font-size: 10pt; color:#444; margin-top: 8px; }
.warn { color:#a00; }
.toolbar { position: sticky; top:0; background:#fff; padding:6px 0; border-bottom:1px solid #ccc; margin-bottom:8px; }
@media print { .toolbar, .noprint { display:none !important; } }
@media screen { body { background:#777; } .page { background:#fff; width: 210mm; margin: 12px auto; padding: 12mm 14mm 14mm 16mm; min-height: 297mm; }
  .page.wide { width: 297mm; padding: 10mm 12mm; min-height: 210mm; } }
"""


def _m(v):
    return fmt_money(v)


def _esc(v):
    return html.escape("" if v is None else str(v))


def _date_vn(s):
    if not s:
        return "……/……/………"
    try:
        d = datetime.strptime(str(s)[:10], "%Y-%m-%d")
        return d.strftime("%d/%m/%Y")
    except ValueError:
        return str(s)


def _header(form_no, title, project, status_label_draft):
    o = S.ORG
    return f"""
<div class="hdr"><div class="l"><b>{_esc(o['cap_tren'])}</b><br><b>{_esc(o['don_vi'])}</b></div>
<div class="r"><b>{_esc(o['quoc_hieu'])}</b><br><b>{_esc(o['tieu_ngu'])}</b></div></div>
<div class="formno">{_esc(form_no)}</div>
<h1>{_esc(title)}</h1>
<div class="sub">Dự án: {_esc(project['ten_du_an'])}{(' — Mã số: ' + _esc(project['ma_du_an'])) if project.get('ma_du_an') else ''}</div>
"""


def _signature(left, right, date_line=True, right_title="CHỦ ĐẦU TƯ"):
    dl = f'<div class="d">Tân Phú, ngày ….. tháng ….. năm 2026</div>' if date_line else ""
    return f"""
<div class="sign"><div><b>{_esc(left)}</b><br><i>(Ký, ghi rõ họ tên)</i><div class="n">{_esc(S.ORG['nguoi_lap'])}</div></div>
<div>{dl}<b>{_esc(right_title)}</b><br><i>(Ký, đóng dấu, ghi rõ họ tên)</i><div class="n">{_esc(S.ORG['chu_dau_tu'])}</div></div></div>
"""


def _table(columns, rows, total_row=None, num_cols=()):
    head = "".join(f"<th>{_esc(c)}</th>" for c in columns)
    body = []
    for r in rows:
        tds = []
        for i, v in enumerate(r):
            cls = "num" if i in num_cols or isinstance(v, (int, float)) else ""
            txt = _m(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else _esc(v)
            tds.append(f'<td class="{cls}">{txt}</td>')
        body.append("<tr>" + "".join(tds) + "</tr>")
    if total_row:
        tds = "".join(f'<td class="num">{_m(v) if isinstance(v, (int, float)) else _esc(v)}</td>' for v in total_row)
        body.append(f'<tr class="tot">{tds}</tr>')
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def _summary_tables(code, calc):
    out = []
    for tb in summary_for(code, calc):
        rows = tb["rows"]
        total = None
        if tb.get("total_last") and rows:
            total = rows[-1]
            rows = rows[:-1]
        out.append(f"<p><b>{_esc(tb['title'])}</b></p>" + _table(tb["columns"], rows, total))
    return "".join(out)


# ---------------------------------------------------------------- từng biểu mẫu

def _page_thong_tin(p, forms, calc):
    info = forms["thong_tin"]
    t = calc["_totals"]
    body = f"""
<p><b>Chủ đầu tư:</b> {_esc(info.get('chu_dau_tu'))}</p>
<div class="field"><span class="k">1. Tên công trình:</span> {_esc(info.get('ten_cong_trinh'))}</div>
<div class="field"><span class="k">2. Địa điểm xây dựng:</span> {_esc(info.get('dia_diem'))}</div>
<div class="field"><span class="k">3. Thời gian KC-HT:</span> {_date_vn(info.get('tg_kc'))} đến {_date_vn(info.get('tg_ht'))}</div>
<div class="field"><span class="k">4. Ngày nghiệm thu đưa vào sử dụng:</span> {_date_vn(info.get('ngay_nghiem_thu'))}</div>
<div class="field"><span class="k">5. Tổng mức đầu tư được duyệt:</span> {_m(t['tmdt_duyet'])} đồng</div>
<div class="words">Bằng chữ: {number_to_words(t['tmdt_duyet'])}</div>
<div class="field"><span class="k">6. Giá trị đề nghị quyết toán:</span> {_m(t['qt_items'])} đồng</div>
<div class="words">Bằng chữ: {number_to_words(t['qt_items'])}</div>
<div class="field"><span class="k">7. Vốn đã giải ngân:</span> {_m(t['dagn_kbnn'])} đồng</div>
"""
    return body


def _page_mau01(p, forms, calc):
    m = forms["mau01"]
    return f"""
<div class="field">- Tên dự án: {_esc(p['ten_du_an'])}; Giá trị tổng mức đầu tư được duyệt: {_m(calc['mau01']['tmdt_tong'])} đồng</div>
<div class="field">- Chủ đầu tư: {_esc(forms['thong_tin'].get('chu_dau_tu'))}</div>
{_summary_tables('mau01', calc)}
<p><b>V. Thuyết minh báo cáo quyết toán</b></p>
<div class="field"><b>a) Thuận lợi, khó khăn:</b> {_esc(m.get('thuan_loi_kho_khan'))}</div>
<div class="field"><b>b) Những thay đổi nội dung so với quyết định đầu tư:</b> {_esc(m.get('thay_doi_noi_dung'))}</div>
<div class="field"><b>3. Kiến nghị:</b> {_esc(m.get('kien_nghi'))}</div>
"""


def _page_mau02(p, forms, calc):
    rows, out = [], []
    labels = {"I": "I. Các văn bản pháp lý", "II": "II. Hợp đồng, phụ lục hợp đồng"}
    stt = 0
    for grp in ("I", "II"):
        rows.append(["<b>" + labels[grp] + "</b>", "", "", ""])
        n = 0
        for r in forms["mau02"]["van_ban"]:
            if r.get("nhom") != grp:
                continue
            n += 1
            rows.append([f"{n}", r.get("noi_dung"), r.get("so_van_ban"), r.get("co_quan")])
    body_rows = []
    for r in rows:
        if r[1] == "":
            body_rows.append(f'<tr><td colspan="4"><b>{r[0]}</b></td></tr>')
        else:
            body_rows.append("<tr>" + "".join(f'<td>{_esc(v)}</td>' for v in r) + "</tr>")
    tbl = ("<table><thead><tr><th style='width:7%'>Số TT</th><th>Nội dung</th><th style='width:24%'>Số, ngày, tháng, năm ban hành</th>"
           "<th style='width:22%'>Cơ quan ban hành</th></tr></thead><tbody>" + "".join(body_rows) + "</tbody></table>")
    return tbl + f"<p><b>III.</b> Kết luận thanh tra, kiểm toán, kiểm tra, điều tra và bản án: {_esc(forms['mau02'].get('ket_luan_thanh_tra'))}</p>"


def _page_mau03(p, forms, calc):
    rows = []
    for r, c in zip(forms["mau03"]["doi_chieu"], calc["mau03"]["doi_chieu"]):
        rows.append([r.get("ten"), r.get("c_giao"), r.get("c_kl"), r.get("c_tu"), c["c_dagn"],
                     r.get("k_giao"), r.get("k_kl"), r.get("k_tu"), c["k_dagn"], c["chenh"]])
    t = calc["mau03"]["tong"]
    tot = ["Tổng cộng", sum(r.get("c_giao") or 0 for r in forms["mau03"]["doi_chieu"]), t["c_kl"], t["c_tu"], t["c_dagn"],
           t["k_giao"], t["k_kl"], t["k_tu"], t["k_dagn"], t["chenh"]]
    head = ("<tr><th rowspan=2>Nguồn vốn</th><th colspan=4>Số liệu của chủ đầu tư</th><th colspan=4>Số liệu của cơ quan thanh toán</th>"
            "<th rowspan=2>Chênh lệch</th></tr>"
            "<tr><th>Được giao</th><th>KLHT</th><th>Tạm ứng</th><th>Đã giải ngân</th>"
            "<th>Được giao</th><th>KLHT</th><th>Tạm ứng</th><th>Đã giải ngân</th></tr>")
    body = "".join("<tr>" + "".join(f'<td class="{"num" if i else ""}">{_m(v) if i else _esc(v)}</td>' for i, v in enumerate(r)) + "</tr>" for r in rows)
    body += '<tr class="tot">' + "".join(f'<td class="num">{_m(v) if i else _esc(v)}</td>' for i, v in enumerate(tot)) + "</tr>"
    tbl = f"<table><thead>{head}</thead><tbody>{body}</tbody></table>"
    return tbl + f"""
<p><b>II. Nhận xét, giải thích nguyên nhân chênh lệch, kiến nghị của cơ quan thanh toán:</b></p>
<div class="field">{_esc(forms['mau03'].get('nhan_xet_kbnn'))}</div>
<div class="field"><b>Giải thích nguyên nhân chênh lệch:</b> {_esc(forms['mau03'].get('giai_thich_chenh_lech'))}</div>
"""


def _page_mau04(p, forms, calc):
    rows = []
    cur = None
    names = dict(S.CATEGORIES)
    for r, c in zip(forms["mau04"]["chi_phi"], calc["mau04"]["chi_phi"]):
        if r.get("nhom") != cur:
            cur = r.get("nhom")
            rows.append(("group", f"{cur}. {names.get(cur, '')}"))
        rows.append(("row", [r.get("noi_dung"), r.get("tmdt"), r.get("de_nghi"), c["chenh"], r.get("nguyen_nhan")]))
    body = ""
    for kind, v in rows:
        if kind == "group":
            body += f'<tr><td colspan="5"><b>{_esc(v)}</b></td></tr>'
        else:
            body += "<tr>" + f"<td>{_esc(v[0])}</td>" + "".join(f'<td class="num">{_m(x)}</td>' for x in v[1:4]) + f"<td>{_esc(v[4])}</td></tr>"
    s = calc["mau04"]["_mau04"][-1]
    body += (f'<tr class="tot"><td>Tổng cộng</td><td class="num">{_m(s["tmdt"])}</td><td class="num">{_m(s["qt"])}</td>'
             f'<td class="num">{_m(s["chenh"])}</td><td></td></tr>')
    tbl = ("<table><thead><tr><th>Nội dung chi phí</th><th>TMĐT / dự toán được duyệt</th><th>Giá trị đề nghị quyết toán</th>"
           "<th>Tăng (+) / giảm (-)</th><th>Nguyên nhân tăng, giảm</th></tr><tr><th>(1)</th><th>(2)</th><th>(3)</th><th>(4)=(3)-(2)</th><th>(5)</th></tr></thead>"
           f"<tbody>{body}</tbody></table>")
    return tbl


def _page_mau05(p, forms, calc):
    rows = []
    for i, (r, c) in enumerate(zip(forms["mau05"]["tai_san"], calc["mau05"]["tai_san"]), start=1):
        rows.append([i, r.get("ten"), r.get("dvt"), r.get("sl"), r.get("don_gia"), c["nguyen_gia"], _date_vn(r.get("ngay_sd")), r.get("don_vi_tiep_nhan")])
    head = ["STT", "Tên tài sản; quy mô, công suất", "ĐVT", "Số lượng", "Giá đơn vị (đ)", "Tổng nguyên giá (đ)", "Ngày đưa vào SD", "Đơn vị tiếp nhận"]
    body = ""
    for r in rows:
        body += "<tr>" + "".join(f'<td class="{"num" if i in (3, 4, 5) else ""}">{_m(v) if i in (4, 5) else _esc(v)}</td>' for i, v in enumerate(r)) + "</tr>"
    body += f'<tr class="tot"><td colspan="5">Tổng cộng</td><td class="num">{_m(calc["mau05"]["tong"])}</td><td colspan="2"></td></tr>'
    return "<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + f"</tr></thead><tbody>{body}</tbody></table>"


def _page_mau06(p, forms, calc):
    head = ["Nhóm", "Danh mục", "ĐVT", "Số lượng", "Giá đơn vị (đ)", "Giá trị còn lại (đ)", "Đơn vị tiếp nhận / xử lý"]
    body = ""
    for r in forms["mau06"]["vat_tu"]:
        body += ("<tr>" + f"<td>{_esc(r.get('nhom'))}</td><td>{_esc(r.get('danh_muc'))}</td><td>{_esc(r.get('dvt'))}</td>"
                 f"<td class='num'>{_m(r.get('sl'))}</td><td class='num'>{_m(r.get('don_gia'))}</td>"
                 f"<td class='num'>{_m(r.get('gia_tri_con_lai'))}</td><td>{_esc(r.get('don_vi_xu_ly'))}</td></tr>")
    if not body:
        body = '<tr><td colspan="7" class="c">Không có vật tư, vật liệu, thiết bị tồn đọng</td></tr>'
    return "<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + f"</tr></thead><tbody>{body}</tbody></table>"


def _page_mau07(p, forms, calc):
    rows = []
    for i, (r, c) in enumerate(zip(forms["mau07"]["cong_no"], calc["mau07"]["cong_no"]), start=1):
        rows.append([i, r.get("don_vi"), r.get("noi_dung"), r.get("gia_tri_qt"), r.get("da_giai_ngan"),
                     c["phai_thu"], c["phai_tra"], r.get("ghi_chu")])
    head = ["STT", "Tên cá nhân, đơn vị thực hiện", "Nội dung công việc, hợp đồng", "Giá trị đề nghị QT (đ)",
            "Vốn đã giải ngân (đ)", "Phải thu (đ)", "Phải trả (đ)", "Ghi chú"]
    body = ""
    for r in rows:
        body += "<tr>" + "".join(f'<td class="{"num" if i in (3, 4, 5, 6) else ""}">{_m(v) if i in (3, 4, 5, 6) else _esc(v)}</td>' for i, v in enumerate(r)) + "</tr>"
    c = calc["mau07"]
    body += (f'<tr class="tot"><td colspan="3">Tổng cộng</td><td class="num">{_m(c["tong_qt"])}</td><td class="num">{_m(c["tong_dgn"])}</td>'
             f'<td class="num">{_m(c["tong_phai_thu"])}</td><td class="num">{_m(c["tong_phai_tra"])}</td><td></td></tr>')
    return "<table><thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + f"</tr></thead><tbody>{body}</tbody></table>"


PAGE_BUILDERS = {
    "thong_tin": (_page_thong_tin, "BIA / TỜ TRÌNH", "", False),
    "mau01": (_page_mau01, "Mẫu số 01/QTDA", "BÁO CÁO TỔNG HỢP QUYẾT TOÁN VỐN ĐẦU TƯ DỰ ÁN HOÀN THÀNH", False),
    "mau02": (_page_mau02, "Mẫu số 02/QTDA", "DANH MỤC VĂN BẢN PHÁP LÝ, HỢP ĐỒNG", False),
    "mau03": (_page_mau03, "Mẫu số 03/QTDA", "BẢNG ĐỐI CHIẾU SỐ LIỆU", True),
    "mau04": (_page_mau04, "Mẫu số 04/QTDA", "CHI TIẾT CHI PHÍ ĐẦU TƯ ĐỀ NGHỊ QUYẾT TOÁN", True),
    "mau05": (_page_mau05, "Mẫu số 05/QTDA", "CHI TIẾT GIÁ TRỊ TÀI SẢN HÌNH THÀNH", True),
    "mau06": (_page_mau06, "Mẫu số 06/QTDA", "CHI TIẾT VẬT TƯ, VẬT LIỆU, THIẾT BỊ TỒN ĐỌNG", False),
    "mau07": (_page_mau07, "Mẫu số 07/QTDA", "TÌNH HÌNH CÔNG NỢ CỦA DỰ ÁN", True),
}


def _sign_for(code):
    if code == "mau03":
        return ('<div class="sign"><div><b>CHỦ ĐẦU TƯ</b><br><i>(Ký, đóng dấu, ghi rõ họ tên)</i><div class="n">'
                + _esc(S.ORG['chu_dau_tu']) + '</div></div><div><b>THỦ TRƯỞNG CƠ QUAN THANH TOÁN</b><br>'
                '<i>(Ký, đóng dấu, ghi rõ họ tên)</i><div class="n">&nbsp;</div></div></div>')
    return _signature("NGƯỜI LẬP BIỂU", "")


def _render_one(code, p, forms, calc, draft):
    fn, form_no, title, wide = PAGE_BUILDERS[code]
    title = title or S.FORM_BY_CODE[code]["title"]
    if code == "thong_tin":
        fm_title = "TỜ TRÌNH PHÊ DUYỆT QUYẾT TOÁN"
        head = _header("", fm_title, p, draft)
        body = _page_thong_tin(p, forms, calc)
        sign = _signature("NGƯỜI LẬP BIỂU", "", right_title="CHỦ ĐẦU TƯ")
        return f'<section class="page{" wide" if wide else ""}">{head}{body}{sign}</section>'
    head = _header(form_no, title, p, draft)
    body = fn(p, forms, calc)
    sign = _sign_for(code) if code != "mau03" else _sign_for("mau03")
    if code == "mau01":
        sign = _signature("NGƯỜI LẬP BIỂU", "")
    return f'<section class="page{" wide" if wide else ""}">{head}{body}{sign}</section>'


def render_print(project, forms, calc, warnings, code, username):
    """Trả về trang HTML hoàn chỉnh. code = 'all' hoặc một mã biểu mẫu."""
    draft = project["status"] != "khoa"
    codes = list(PAGE_BUILDERS.keys()) if code == "all" else [code]
    pages = []
    for c in codes:
        pages.append(_render_one(c, project, forms, calc, draft))
    errs = [w for w in warnings if w["severity"] == "error"]
    status_line = S.STATUSES.get(project["status"], project["status"])
    wm = '<div class="wm">BẢN NHÁP</div>' if draft else ""
    banner = ""
    if errs:
        banner = (f'<div class="noprint warn" style="padding:6px;border:1px solid #a00;margin:6px 0">'
                  f'Hồ sơ còn {len(errs)} lỗi số liệu, cần sửa trước khi trình ký.</div>')
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<title>Quyết toán - {_esc(project['ten_du_an'])}</title><style>{CSS}</style></head><body>
<div class="toolbar noprint"><button onclick="window.print()">In / Lưu PDF</button>
 &nbsp; Trạng thái: <b>{_esc(status_line)}</b> &nbsp; Người kết xuất: {_esc(username)} {banner}</div>
{wm}
{''.join(pages)}
<div class="noprint note">Kết xuất {datetime.now().strftime('%d/%m/%Y %H:%M')}. Ghi chú: bảng 'Bằng chữ' được đọc tự động từ số liệu.</div>
</body></html>"""
