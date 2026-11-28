# Webapp quyết toán dự án hoàn thành (TT 73/2026/TT-BTC)

Ứng dụng web nội bộ để:

- **Nhập liệu theo bộ phận**: Ban QLDA nhập Mẫu 02, 04, 05, 07 và phần "Chủ đầu tư" của Mẫu 03; Cơ quan thanh toán (KBNN) chỉ nhập cột của mình trong Mẫu 03. Kế toán chỉ kiểm tra, không sửa số liệu.
- **Nhật ký cập nhật**: mọi thay đổi ghi lại người sửa, thời điểm, mục, giá trị trước/sau; cả thao tác đính kèm, chuyển trạng thái, kết xuất in.
- **Đính kèm tài liệu**: quyết định, hợp đồng, biên bản nghiệm thu, chứng từ KBNN; gắn với biểu mẫu hoặc chung cho hồ sơ.
- **Kiểm tra và cảnh báo**: đối chiếu chéo giữa các biểu mẫu (lỗi phải sửa, cảnh báo cần rà soát, lưu ý).
- **Quy trình duyệt** và **kết xuất biểu mẫu A4** (Mẫu 01–07 + tờ trình) để in hoặc lưu PDF trình lãnh đạo ký. Hồ sơ chưa khóa in kèm dấu "BẢN NHÁP".

Chỉ dùng thư viện chuẩn Python 3 + `openpyxl` (để đọc file Excel gốc). Không cần Node, không cần cài framework.

## Chạy thử

```bash
cd webapp
python3 -m app.server init --dir ..          # tạo CSDL, tài khoản mẫu, nhập 4 file .xlsx ở thư mục cha
python3 -m app.server serve --port 8000      # mở http://127.0.0.1:8000
```

Tài khoản mẫu (mật khẩu `Hsqt@2026` — **đổi trước khi dùng thật**):

| Tài khoản | Vai trò | Quyền |
|---|---|---|
| `admin` | Quản trị | Nhập tất cả, mở khóa hồ sơ |
| `bqlda` | Ban QLDA / Chủ đầu tư | Nhập Mẫu 02, 03 (cột CĐT), 04, 05, 07; tạo dự án; gửi kế toán |
| `kbnn` | Cơ quan thanh toán | Nhập cột KBNN của Mẫu 03 và nhận xét của KBNN |
| `ketoan` | Kế toán | Xem, kiểm tra, xác nhận, trả lại, khóa, kết xuất |
| `lanhdao` | Lãnh đạo | Xem và in để ký |

Thêm người dùng: `python3 -m app.server add-user <tên> <vai_trò> "<họ tên>" <mật_khẩu>`.

Mỗi người tự đổi mật khẩu bằng nút **Đổi mật khẩu** ở góc trên (cần mật khẩu hiện tại, mật khẩu mới ít nhất 8 ký tự). Đổi xong, các phiên đăng nhập khác của tài khoản đó bị đăng xuất. Khi người dùng quên mật khẩu, `admin` bấm **Người dùng → Đặt lại mật khẩu** (phải nhập lại mật khẩu của chính admin để xác nhận); người được đặt lại bị đăng xuất khỏi mọi thiết bị. Cũng trong mục **Người dùng**, admin tạo tài khoản mới (chọn vai trò, đặt mật khẩu ban đầu), sửa họ tên và vai trò (đổi vai trò phải nhập lại mật khẩu admin, có hiệu lực ngay; tên đăng nhập không đổi được), khóa hoặc mở khóa tài khoản; tài khoản bị khóa bị đăng xuất ngay và không đăng nhập được, dữ liệu và nhật ký của họ vẫn giữ nguyên. Admin cũng xóa được tài khoản (phải nhập lại mật khẩu admin, không hoàn tác; số liệu và nhật ký người đó đã nhập vẫn giữ theo tên đăng nhập). Mỗi lần tạo, sửa, khóa, mở khóa, xóa tài khoản, đổi hoặc đặt lại mật khẩu được ghi vào **Nhật ký tài khoản** (ai, lúc nào, tài khoản nào; không lưu mật khẩu), admin xem trong mục Người dùng. Nhật ký này cũng ghi mỗi lần đăng nhập, đăng nhập thất bại và đăng xuất kèm địa chỉ IP; đăng nhập thất bại chỉ ghi tối đa 30 dòng trong 10 phút để người ngoài không làm đầy nhật ký. Phiên hết hạn sau 12 giờ không tạo dòng đăng xuất. Nút **Tải Excel** trên màn hình nhật ký xuất mục đang xem ra file `.xlsx` (tối đa 5.000 dòng gần nhất); mỗi lần xuất cũng được ghi lại.

## Quy trình

```
Nhập liệu ──[Gửi kế toán kiểm tra]──> Chờ kế toán kiểm tra ──[Xác nhận]──> Kế toán đã kiểm tra ──[Khóa]──> Đã khóa (trình ký)
     ↑                                       │  (Trả lại, ghi lý do)                 │
     └───────────────────────────────────────┴──────────────────────────────────────┘
                                             Admin có thể mở khóa (ghi lý do)
```

- Chuyển bước **không được** nếu còn lỗi (mức `error`).
- Khi đã khóa, không ai sửa được (trừ mở khóa bởi admin).

## Kiểm tra số liệu (engine `app/logic.py`)

| Mã | Mức | Nội dung |
|---|---|---|
| `TMDT_LECH` | Lỗi | Tổng chi phí Mẫu 04 không khớp TMĐT được duyệt |
| `QT_VUOT_TMDT` | Lỗi | Giá trị đề nghị quyết toán vượt TMĐT |
| `CONG_NO_KHONG_KHOP` | Lỗi | Tổng quyết toán Mẫu 07 không khớp Mẫu 04 |
| `TAI_SAN_KHONG_KHOP` | Lỗi | Giá trị tài sản Mẫu 05 không khớp quyết toán |
| `DOI_CHIEU_GIAI_NGAN` | Lỗi | Giải ngân CĐT khác KBNN |
| `GN_VUOT_GIAO` / `GN_VUOT_QT` | Lỗi | Giải ngân vượt vốn được giao / vượt quyết toán |
| `NGAY_SAI` | Lỗi | Khởi công > hoàn thành > nghiệm thu |
| `VUOT_DU_TOAN` | Cảnh báo | Từng dòng quyết toán vượt dự toán nhưng chưa ghi nguyên nhân |
| `KBNN_CHUA_NHAP`, `THIEU_TAI_LIEU`, `THIEU_GIAI_THICH`, `NGAY_TAI_SAN`... | Cảnh báo | Thiếu số liệu/tài liệu/giải thích |
| `CON_PHAI_TRA` | Lưu ý | Còn phải trả nhà thầu |

Số âm bị từ chối khi lưu. Ô tổng là **công thức tính lại trên máy chủ**, không nhập tay.

## Cấu trúc

```
webapp/
  app/
    schema.py     định nghĩa biểu mẫu, quyền theo ô, quy trình duyệt, thông tin đơn vị in
    logic.py      tính tổng (thay công thức Excel) và bộ kiểm tra đối chiếu
    importer.py   đọc 4 file .xlsx (lấy giá trị ô nhập liệu) vào CSDL
    server.py     HTTP server (stdlib), đăng nhập, API, nhật ký, đính kèm, in
    printer.py    kết xuất HTML A4 cho từng mẫu
    db.py         SQLite
    vn.py         số thành chữ ("Bằng chữ") và định dạng tiền
    static/       giao diện (HTML/CSS/JS thuần)
  data/           CSDL SQLite, file đính kèm (tạo khi chạy)
```

Thêm/sửa biểu mẫu: chỉnh `FORMS` trong `schema.py` (trường, cột, quyền `roles`). Giao diện và API tự theo cấu hình này.

## Ghi chú về 4 file nguồn (đã phân tích)

- Cùng một bộ 9 sheet cho 4 công trình (Đường NĐ.03/NĐ.12, Đường NĐ.19, Nạo vét kênh tiêu Bàu Châu É, Trường TH Tân Hưng). Layout dòng khác nhau giữa các file nên importer tìm theo nội dung, không theo số dòng cố định.
- **Mẫu 04 có số cộng thêm trong công thức**: `=…+308` (ND.03.12) và `=…-587` (ND.19) ở ô tổng. Hai con số này làm tổng chi phí "khớp" TMĐT; webapp báo `TMDT_LECH` (chênh 308 đ và 587 đ). Dự án Nạo vét kênh còn lệch 1 đ.
- **Mẫu 03 cột "cơ quan thanh toán" là công thức tham chiếu lại cột chủ đầu tư** (ví dụ `G23 = C23`) trong cả 4 file. Vì vậy file gốc không có đối chiếu độc lập; webapp không nhập lại giá trị đó và yêu cầu KBNN tự nhập.
- **Mẫu 1 (mục I–II)** của Nạo vét kênh và Trường TH có tổng bằng 0 (chưa lập). Ở ND.03.12 và ND.19 các ô chi phí theo nhóm là số nhập tay, không liên kết với Mẫu 04. Webapp tự tính Mẫu 01 từ dữ liệu gốc.
- **Mẫu 04 của Nạo vét và Trường**: mục "Xây dựng" chỉ có số tổng, không có chi tiết hạng mục. Importer lấy dòng tổng làm một khoản "(trọn gói)".
- Mẫu 07 ND.03.12 có STT đánh sai thứ tự (dòng 16 ghi "3" sau dòng "4"). Còn công nợ "Phải trả" ở cả 4 dự án, webapp ghi nhận ở mức lưu ý.

## Triển khai trên Vercel + Supabase

Bản chạy trên mạng: Vercel (function Python, `api/index.py`, `vercel.json`) + Postgres trên Supabase (`supabase/schema.sql`).

- Khi có đủ 3 biến môi trường `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `APP_DB_KEY`, ứng dụng dùng Supabase; nếu thiếu thì dùng SQLite (trên Vercel là `/tmp`, **không bền**).
- Bảng nằm trong schema `app`, không lộ qua REST. Ứng dụng gọi hàm `public.qt_rpc` kèm khóa `APP_DB_KEY`; CSDL chỉ lưu băm SHA-256 của khóa.
- Khởi tạo dữ liệu từ máy quản trị: đặt 3 biến trên và `INIT_PASSWORD` (mật khẩu ban đầu cho 5 tài khoản), rồi chạy `python3 -m app.server init --dir ..`.
- File đính kèm lưu trong CSDL, tối đa 4MB mỗi file (giới hạn của Vercel).
- Không đưa khóa hay mật khẩu vào repo; thư mục `data/` đã bị loại khỏi git.

## Giới hạn hiện tại

- Kết xuất Excel (`.xlsx`, nút "Excel biểu này" hoặc "Tải Excel toàn bộ hồ sơ") tái tạo bố cục các mẫu theo mẫu gốc nhưng **không phải bản sao từng ô** của file nguồn, vì vị trí dòng khác nhau giữa các dự án. Các ô tổng và cột "Tăng/giảm" được ghi thành công thức để Excel tính lại (Mẫu 04: cộng các dòng chi phí, chênh lệch = đề nghị QT − TMĐT; Mẫu 07: cột phải thu/phải trả chỉ cộng các dòng dương, khớp cách tính của hệ thống).
- Kết xuất HTML A4 để in hoặc "Lưu dưới dạng PDF" từ trình duyệt vẫn có sẵn.
- Mẫu 06 (vật tư tồn đọng) chỉ có cấu trúc nhập, các file hiện không có dữ liệu.
- Chữ ký: để trống, ghi họ tên người lập và chủ đầu tư lấy từ `ORG` trong `schema.py`. Chỉnh cho đúng đơn vị.
- Thư mục `data/` chứa CSDL và bản sao file gốc; cần sao lưu định kỳ.
- Chạy trên máy chủ nội bộ (mặc định `127.0.0.1`). Muốn dùng qua mạng cần HTTPS và đặt sau reverse proxy; phiên đăng nhập hiện lưu trong trình duyệt (localStorage).
