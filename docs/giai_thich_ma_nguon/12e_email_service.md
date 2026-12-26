# Dịch vụ gửi email (src/services/email_service.py)

Tệp này lo toàn bộ việc gửi thư của phần mềm qua giao thức SMTP: đọc cấu hình hộp thư từ nhiều nguồn, kết nối và mã hóa
đường truyền, dựng nội dung thư, đính kèm tệp, thử lại khi mạng chập chờn, và đổi lỗi kỹ thuật thành câu tiếng Việt.
Trong phần mềm hiện tại, nó gửi mã OTP quên mật khẩu và báo cáo thống kê tài khoản theo lịch. **SMTP** (Simple Mail
Transfer Protocol) là giao thức mà chương trình dùng để nộp thư cho máy chủ mail; máy chủ mail lo phần chuyển thư đi tiếp.

> Tệp này được giải thích theo từng hàm, không chép nguyên văn mã (máy của chủ dự án có hook riêng tư không cho
> công cụ kiểm tra đọc tệp). Số dòng khớp với mã nguồn ngày 2026-12-26.

Hướng dẫn sử dụng (chọn cách cấp mật khẩu, cấu hình máy chủ, gửi thư thử) nằm ở
[`HUONG_DAN_GUI_EMAIL.md`](../HUONG_DAN_GUI_EMAIL.md) và [`HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md);
tài liệu này chỉ giải thích mã.

---

## `src/services/email_service.py`

**Vai trò.** Hai nơi trong phần mềm dùng tệp này, và cả hai đều dùng lớp `InternalEmailSender`:

- `src/gui/login_gui.py`: tạo một `InternalEmailSender` khi mở cửa sổ đăng nhập, hạ `max_attempts` xuống 2, rồi gọi
  `send_email_for_password_reset()` với `wait=True` trong luồng nền "Authentication" để gửi mã OTP.
- `src/schedule_work/builtin_tasks.py`: tác vụ `send_account_report()` gọi `configuration_problem()` để dừng sớm nếu chưa
  cấu hình, rồi gọi `deliver()` để gửi báo cáo. Nơi này import muộn, chỉ khi tác vụ thật sự chạy.

Tệp dựa vào bốn module nội bộ: `core/env.py` (nạp `.env`, giải mã giá trị bí mật), `core/paths.py` (tìm thư mục dữ liệu),
`utils/secret_box.py` (đọc JSON có trường mã hóa) và `services/secret_store.py` (kho khóa bí mật). Phần SMTP và dựng thư
dùng thư viện chuẩn `smtplib` và `email`. Tệp này **không** gửi qua SQL Server Database Mail (tính năng để chính máy chủ
SQL gửi thư); đó là phương án thay thế, mô tả ở mục 2 của `HUONG_DAN_GUI_EMAIL.md`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring đầu tệp | 1–48 | Mô tả các nguồn cấu hình, lệnh kiểm tra, các quyết định thiết kế |
| Import, `logger` | 49–77 | Nạp thư viện và module nội bộ |
| `MAX_RETRY_ATTEMPTS`, `RETRY_DELAYS_SECONDS`, `DEFAULT_TIMEOUT_SECONDS`, `DEFAULT_MAX_ATTACHMENT_MB` | 79–82 | Giới hạn thử lại, thời gian chờ, dung lượng |
| `SUPPORTED_SERVICES`, `SUPPORTED_SECURITY`, `_SERVICE_PRESETS` | 83–90 | Giá trị được phép; máy chủ và cổng chuẩn |
| `_SECRET_PURPOSE`, `_SECRET_FIELDS`, `_EMAIL_PATTERN`, `_ADDRESS_SEPARATORS` | 91–94 | Mã hóa mật khẩu trong tệp; kiểm tra và tách địa chỉ |
| `AddressList`, `PathList` | 96–97 | Tên kiểu dùng trong chữ ký hàm |
| `EmailError` | 100–105 | Lỗi có câu tiếng Việt và cờ "thử lại được" |
| `EmailResult` | 108–118 | Kết quả gửi một thư |
| `EmailSettings` (các trường) | 121–136 | Bộ thông số gửi thư, không sửa được sau khi tạo |
| `EmailSettings.load()` | 138–163 | Gộp cấu hình từ các nguồn |
| `EmailSettings._build()` | 165–204 | Ép kiểu, điền giá trị chuẩn |
| `EmailSettings.with_overrides()` | 206–216 | Tạo bản sao có thay vài thông số |
| `login_name`, `effective_security()` | 218–230 | Tên đăng nhập; kiểu mã hóa thực tế |
| `EmailSettings.problem()` | 232–255 | Nêu điều còn thiếu hoặc sai |
| `EmailSettings.describe()` | 257–262 | Mô tả cấu hình, không có mật khẩu |
| `_EMAIL_ENVIRONMENT_NAMES`, `_EMAIL_FILE_FIELDS`, `_to_number()` | 265–287 | Bảng tên biến; ép số |
| `_to_flag()` | 290–299 | Ép giá trị bật/tắt |
| `_read_email_environment()` | 302–315 | Đọc nguồn biến môi trường |
| `_read_email_secret_store()` | 318–334 | Đọc nguồn kho khóa bí mật |
| `_read_email_file()` | 337–353 | Đọc nguồn `email.json` |
| `_MailQueue` | 356–391 | Hàng đợi và luồng nền gửi thư |
| `_mail_queue` | 394 | Đối tượng hàng đợi dùng chung |
| `InternalEmailSender` | 396–1075 | Lớp gửi thư (chi tiết ở các dòng dưới) |
| `__init__()` | 410–448 | Nạp cấu hình, tạo chữ ký mặc định |
| `is_configured`, `configuration_problem()` | 450–460 | Hỏi tình trạng cấu hình |
| `_tls_context()` | 462–473 | Tạo ngữ cảnh mã hóa TLS |
| `_open_connection()` | 475–529 | Kết nối, mã hóa, đăng nhập |
| `_close_connection()` | 531–540 | Đóng kết nối an toàn |
| `connect_to_email_server()` | 542–552 | Bản cũ: trả kết nối hoặc `None` |
| `test_connection()` | 554–569 | Thử kết nối mà không gửi thư |
| `_translate_error()` | 571–656 | Đổi lỗi thư viện thành `EmailError` |
| `is_valid_email()` | 658–666 | Kiểm tra dạng địa chỉ |
| `parse_addresses()` | 668–697 | Chuẩn hóa danh sách địa chỉ |
| `attach_file()` | 699–750 | Đính kèm một tệp |
| `build_message()` | 752–804 | Dựng thư hoàn chỉnh |
| `_send_once()` | 806–816 | Một lượt kết nối và gửi |
| `deliver()` | 818–862 | Gửi đồng bộ, có thử lại |
| `send_email()` | 864–877 | Như trên, chỉ trả `True`/`False` |
| `send_email_async()` | 879–906 | Xếp thư vào hàng đợi |
| `_notify()` | 908–918 | Gọi callback an toàn |
| `_send_template()` | 920–933 | Đường chung của các mẫu thư |
| `send_mail_alert()` | 935–960 | Mẫu: cảnh báo chặn truy cập |
| `send_email_for_new_account()` | 962–980 | Mẫu: tạo tài khoản |
| `send_mail_for_activate_account()` | 982–1006 | Mẫu: kích hoạt tài khoản |
| `send_email_for_password_reset()` | 1008–1030 | Mẫu: mã OTP |
| `send_mail_on_startup()` | 1032–1052 | Mẫu: máy chủ khởi động |
| `send_mail_on_shutdown()` | 1054–1075 | Mẫu: máy chủ dừng |
| `_TAG_HIDDEN`, `_TAG_LIST_ITEM`, `_TAG_CELL`, `_TAG_BREAK`, `_TAG_ANY`, `_BODY_END` | 1078–1087 | Biểu thức chính quy xử lý HTML |
| `_esc()` | 1090–1092 | Thoát ký tự HTML |
| `_local_hostname()` | 1095–1104 | Tên máy dùng khi chào máy chủ |
| `_smtp_text()` | 1107–1111 | Làm gọn câu trả lời của máy chủ |
| `_as_path_list()` | 1114–1120 | Chuẩn hóa danh sách đường dẫn |
| `_merge_signature()` | 1123–1131 | Chèn chữ ký vào HTML |
| `_html_to_text()` | 1134–1148 | Đổi HTML thành văn bản thuần |
| `_main()` | 1151–1174 | Lệnh kiểm tra cấu hình |
| Khối chạy trực tiếp | 1177–1178 | Gọi `_main()` khi chạy như chương trình |

---

## Phần 1. Mở đầu tệp và các kiểu dữ liệu

### Dòng 1–48 — Docstring: tài liệu cấu hình ngay trong mã

- Dòng 4–30: liệt kê bốn nguồn cấu hình, nguồn trên ghi đè nguồn dưới:
  1. Biến môi trường hoặc tệp `.env` cạnh chương trình.
  2. Tệp `email.json` của từng máy trong `%APPDATA%`.
  3. Kho khóa bí mật (`services/secret_store.py`).
  4. Tệp `data/email.json` đi kèm chương trình, không được chứa mật khẩu.
- Dòng 12–13: với Gmail, `PASSWORD_EMAIL_SENDER` phải là **App Password** ("mật khẩu ứng dụng"): chuỗi 16 ký tự Google cấp
  riêng cho một phần mềm sau khi bật Xác minh 2 bước. Gmail không nhận mật khẩu tài khoản thường qua SMTP.
- Dòng 25: **DPAPI** là dịch vụ mã hóa có sẵn của Windows; dữ liệu mã hóa theo tài khoản nào, trên máy nào thì chỉ giải mã
  được ở đó.
- Dòng 32–36: hai lệnh kiểm tra từ dòng lệnh, xử lý bởi `_main()` ở dòng 1151.
- Dòng 38–47: các quyết định thiết kế đáng nhớ: kiểm tra chứng chỉ máy chủ, không gửi mật khẩu qua đường truyền không mã
  hóa, chỉ thử lại lỗi tạm thời, một luồng nền duy nhất. Từng điều được giải thích ở hàm tương ứng bên dưới.

Docstring là văn bản, không chạy. Khi thêm một biến cấu hình, hãy cập nhật cả ở đây, trong `.env.example` và trong
`_EMAIL_ENVIRONMENT_NAMES` (dòng 265).

### Dòng 49–97 — Import và hằng số

- Dòng 49: cho phép viết chú thích kiểu tự do vì Python không tính chúng lúc nạp tệp.
- Dòng 51–69: thư viện chuẩn. Những cái đáng chú ý:
  - `smtplib` nói chuyện với máy chủ mail; `ssl` lo phần mã hóa; `socket` cho lỗi mạng và tên máy.
  - `queue` và `threading` phục vụ gửi nền. **Luồng** (thread) là một dòng thực thi chạy song song trong cùng chương trình.
  - `EmailMessage`, `Address`, `formatdate`, `make_msgid` dựng thư đúng chuẩn, kể cả tên có dấu tiếng Việt.
  - `mimetypes` đoán loại tệp đính kèm từ đuôi tệp.
- Dòng 71–74: các module nội bộ. `services/secret_store.py` không có ở đây vì được nhập muộn ở dòng 326.
- Dòng 77: `logger` mang tên module, ghi vào hệ thống log chung của phần mềm.
- Dòng 79–80: tối đa 3 lần thử; chờ 2 giây trước lần thứ hai và 6 giây trước lần thứ ba. Chờ tăng dần để máy chủ đang bận có
  thời gian hồi lại.
- Dòng 81: thời hạn chờ mặc định 20 giây. Đây là thời hạn cho **mỗi thao tác mạng**, không phải cho cả lượt gửi.
- Dòng 82: tổng dung lượng đính kèm mặc định 25 MB. Xem lưu ý về Base64 ở phần `attach_file()`.
- Dòng 83–84: các giá trị hợp lệ của dịch vụ và kiểu mã hóa; `problem()` dùng để kiểm tra.
- Dòng 86–90: `_SERVICE_PRESETS` cho biết máy chủ và cổng chuẩn của Gmail và Outlook, đều là cổng 587. Nhờ bảng này người dùng
  Gmail chỉ cần khai báo địa chỉ và mật khẩu. `internal` không có trong bảng vì mỗi công ty một máy chủ khác.
- Dòng 91–92: `_SECRET_PURPOSE` là nhãn mục đích đưa vào DPAPI; chuỗi mã hóa cho mục đích khác (ví dụ cho `.env`) không giải mã
  được trong `email.json`, và ngược lại. `_SECRET_FIELDS` nói trường nào cần mã hóa: chỉ `password`.
- Dòng 93: `_EMAIL_PATTERN` kiểm tra dạng địa chỉ: chỉ chữ cái không dấu, số và vài ký hiệu; tên miền phải có ít nhất một dấu
  chấm.
- Dòng 94: `_ADDRESS_SEPARATORS` cho phép ngăn cách nhiều địa chỉ bằng chấm phẩy hoặc phẩy.
- Dòng 96–97: `AddressList` và `PathList` là tên gọi tắt cho kiểu "một chuỗi, một danh sách, hoặc `None`".

### Dòng 100–105 — `EmailError`: lỗi có câu tiếng Việt

- Dòng 103–104: nhận câu thông báo và chuyển cho lớp `Exception`, nên `str(lỗi)` cho ra đúng câu đó.
- Dòng 105: `retryable` cho biết lỗi có tạm thời hay không. Mặc định là `False`: khi không chắc thì không thử lại, tránh gửi đi
  gửi lại một yêu cầu chắc chắn hỏng. `deliver()` đọc cờ này ở dòng 850.

### Dòng 108–118 — `EmailResult`: kết quả gửi một thư

- Dòng 108: `dataclass(frozen=True)` tự sinh hàm khởi tạo và cấm sửa giá trị sau khi tạo.
- Dòng 112: `success` là `True` khi máy chủ mail **đã nhận** thư. Điều này không bảo đảm thư vào hộp thư đến; nó vẫn có thể bị
  trả lại sau hoặc rơi vào thư rác.
- Dòng 113: `error` chứa lý do khi thất bại.
- Dòng 114: `refused` ghi những người nhận bị từ chối trong khi những người khác vẫn nhận được. Dùng `default_factory` để mỗi
  kết quả có từ điển riêng.
- Dòng 115: `attempts` là số lần đã thử; bằng 0 nếu hỏng ngay từ khâu dựng thư.
- Dòng 117–118: `__bool__()` cho phép viết `if result:` thay vì `if result.success:`. Nhờ vậy `login_gui.py` dùng được
  `if not sent:`.

### Dòng 121–136 — `EmailSettings`: bộ thông số

- Dòng 121: cũng là `dataclass` không sửa được. Nhiều luồng đọc cùng một đối tượng mà không cần khóa, vì không ai đổi được nó.
- Dòng 125–126: dịch vụ (mặc định `internal`) và địa chỉ gửi.
- Dòng 127: mật khẩu có `repr=False`, nên khi in cả đối tượng ra log thì mật khẩu không hiện.
- Dòng 128–130: máy chủ, cổng, kiểu mã hóa. Cổng 0 nghĩa là chưa đặt.
- Dòng 131–132: tên đăng nhập (nếu khác địa chỉ gửi) và tên hiển thị của người gửi.
- Dòng 133: `verify_tls` mặc định bật, tức là có kiểm tra chứng chỉ máy chủ.
- Dòng 134–135: thời hạn chờ và giới hạn đính kèm, lấy từ hằng số ở đầu tệp.
- Dòng 136: `config_problem` gom các lỗi gặp lúc đọc cấu hình. Lỗi được cất lại thay vì ném ra, để cửa sổ đăng nhập vẫn mở được
  dù cấu hình email sai.

---

## Phần 2. Nạp và kiểm tra cấu hình

### Dòng 138–163 — `load()`: gộp cấu hình từ các nguồn

Chữ ký: `load(cls, environ=None, config_path=None)`. Trả về một `EmailSettings`. Hai tham số chủ yếu để kiểm thử: truyền một
từ điển biến môi trường giả, hoặc một tệp cấu hình cụ thể.

Ý chính: bắt đầu bằng từ điển rỗng, rồi `update()` từ nguồn **yếu nhất** tới nguồn **mạnh nhất**. Nguồn đọc sau ghi đè nguồn đọc
trước, nên thứ tự các lệnh trong mã ngược với thứ tự ưu tiên trong docstring.

- Dòng 146–147: `problems` gom lỗi, `values` gom thông số.
- Dòng 148–149: có `config_path` thì chỉ đọc tệp đó, bỏ qua tệp đi kèm, tệp của máy và kho khóa.
- Dòng 151: vị trí tệp của máy trong `%APPDATA%`. `for_write=True` khiến `data_path()` luôn trả về vị trí ghi được và tạo sẵn
  thư mục cha; điều này cần vì tệp có thể được ghi lại để mã hóa mật khẩu.
- Dòng 152–154: tìm bản đi kèm chương trình. Phép so sánh `normcase` tránh đọc cùng một tệp hai lần khi hai vị trí trùng nhau
  (đường dẫn Windows không phân biệt hoa thường).
- Dòng 157: đọc kho khóa bí mật, chen giữa tệp đi kèm và tệp của máy.
- Dòng 158: đọc tệp của máy. Máy cần cấu hình riêng ghi đè được khóa nhúng trong exe.
- Dòng 159–161: không truyền `environ` thì nạp `.env` vào môi trường rồi dùng `os.environ`. `load_env_files()` chỉ đọc đĩa ở lần
  gọi đầu tiên, nên sửa `.env` xong phải mở lại phần mềm.
- Dòng 162: biến môi trường đọc cuối cùng, nên mạnh nhất.
- Dòng 163: chuyển sang `_build()` để ép kiểu.

**Gộp theo từng trường.** Các nguồn không thay thế nhau trọn gói. Ví dụ exe nhúng sẵn cấu hình Gmail, còn `email.json` của một máy
chỉ ghi `service` là `internal`: các trường không ghi lại (mật khẩu, máy chủ, cổng, người gửi) vẫn lấy từ exe. Khi chuyển một máy
sang máy chủ khác, hãy ghi đủ các trường. Muốn bỏ mật khẩu, ghi `password` là chuỗi rỗng trong `email.json`; đặt biến rỗng trong
`.env` không có tác dụng, vì giá trị trống ở đó bị bỏ qua (dòng 306).

**Lỗi ở một nguồn chặn tất cả.** `problems` được giữ lại kể cả khi nguồn mạnh hơn đã cung cấp giá trị đúng. Ví dụ `email.json`
chép từ máy khác không giải mã được mật khẩu, còn `.env` có mật khẩu đúng: chương trình vẫn báo cấu hình không hợp lệ. Cách xử lý
là sửa hoặc xóa nguồn hỏng.

### Dòng 165–204 — `_build()`: ép kiểu và điền giá trị chuẩn

Đầu vào là từ điển thô (giá trị có thể là chuỗi, số, `None`) và danh sách `problems`. Đầu ra là `EmailSettings`.

- Dòng 168–170: hàm con `text()` lấy một trường dạng chuỗi đã bỏ khoảng trắng hai đầu; `None` thành chuỗi rỗng.
- Dòng 172–173: dịch vụ và kiểu mã hóa đổi về chữ thường; trống thì dùng `internal` và `auto`.
- Dòng 174–175: lấy máy chủ; ép cổng về số nguyên bằng `_to_number()`.
- Dòng 176–179: với Gmail hoặc Outlook, chỉ điền máy chủ và cổng chuẩn khi chưa khai báo.
- Dòng 180–181: máy chủ nội bộ không ghi cổng thì dùng 25, cổng truyền thống của **relay nội bộ** (máy chủ chuyển tiếp nhận thư
  từ máy trong mạng công ty, thường không hỏi mật khẩu).
- Dòng 182: mật khẩu đổi thành chuỗi nhưng **không** cắt khoảng trắng, vì khoảng trắng có thể là một phần của mật khẩu.
- Dòng 183–185: riêng Gmail thì bỏ mọi dấu cách. Google hiển thị App Password thành 4 nhóm; người dùng chép nguyên vẫn chạy.
- Dòng 186 và 196: `verify_tls` không khai báo thì là `True`; có thì ép bằng `_to_flag()`.
- Dòng 197–202: ép thời hạn chờ và dung lượng. Phần `or` ở cuối khiến giá trị 0 cũng quay về mặc định, nên không tắt được hai
  giới hạn này bằng cách ghi 0. Thời hạn 0 sẽ làm kết nối hỏng ngay.
- Dòng 203: nối các lỗi thành một câu, ngăn cách bằng chấm phẩy.

### Dòng 206–216 — `with_overrides()`: bản sao có thay vài thông số

Chữ ký: `with_overrides(self, **overrides)`. Dùng khi truyền tham số trực tiếp cho `InternalEmailSender`.

- Dòng 208–210: chép mọi trường hiện có, trừ `config_problem`, vào từ điển.
- Dòng 211–213: đổi dịch vụ mà không chỉ định máy chủ hay cổng thì xóa cả hai, để `_build()` điền giá trị chuẩn của dịch vụ mới.
  Nếu không, chuyển từ `internal` sang `gmail` sẽ vẫn gọi máy chủ cũ. Hệ quả: truyền `service="internal"` một mình cũng xóa máy
  chủ đang cấu hình, dù dịch vụ không đổi; hãy truyền kèm máy chủ.
- Dòng 214–216: áp thay đổi rồi gọi lại `_build()` để kiểm tra và ép kiểu như thường. Lỗi cấu hình cũ được giữ lại, nên ghi đè
  mật khẩu không xóa được lỗi "không giải mã được mật khẩu" của tệp.

### Dòng 218–230 — `login_name` và `effective_security()`

- Dòng 219–222: `login_name` là thuộc tính chỉ đọc: dùng tên đăng nhập riêng nếu có, không thì dùng địa chỉ gửi. Vài máy chủ nội
  bộ đăng nhập bằng tên tài khoản miền thay vì địa chỉ mail.
- Dòng 224–230: `effective_security()` đổi `auto` thành cách làm cụ thể. Có hai kiểu mã hóa SMTP:
  - **SSL ngầm**: đường truyền được mã hóa ngay từ đầu, theo lệ dùng cổng 465.
  - **STARTTLS**: bắt đầu không mã hóa, rồi hai bên nâng cấp lên TLS bằng lệnh `STARTTLS`; theo lệ dùng cổng 587 hoặc 25.
- Dòng 227–228: cổng 465 thì trả `ssl`.
- Dòng 229: Gmail và Outlook trả `starttls`, nghĩa là **bắt buộc**: máy chủ không hỗ trợ thì dừng. Máy chủ nội bộ trả `auto`:
  dùng STARTTLS nếu có, không có thì đi tiếp không mã hóa.
- Dòng 230: người dùng chọn rõ kiểu nào thì giữ kiểu đó.

### Dòng 232–255 — `problem()`: nêu điều còn thiếu hoặc sai

Trả `None` nếu gửi được, ngược lại trả một câu. Hàm chỉ xem dữ liệu, không gọi mạng, nên gọi được trên luồng giao diện.

- Dòng 234–235: lỗi lúc đọc cấu hình được báo trước tiên.
- Dòng 236–240: dịch vụ và kiểu mã hóa phải nằm trong danh sách được phép.
- Dòng 241–252: gom **mọi** thông số còn thiếu vào một câu, để người dùng sửa một lần. Mật khẩu chỉ bắt buộc với Gmail và Outlook
  (dòng 248); relay nội bộ thường không cần. Cổng phải nằm trong khoảng 1–65535.
- Dòng 253–254: địa chỉ gửi phải đúng dạng.
- Dòng 255: mọi thứ ổn.

Hàm này không biết mật khẩu có đúng không. Muốn biết phải gọi `test_connection()`.

### Dòng 257–262 — `describe()`: mô tả cấu hình để hiển thị

Trả một dòng gồm dịch vụ, máy chủ, cổng, kiểu mã hóa, người gửi và việc có kiểm tra chứng chỉ không. Mật khẩu chỉ hiện là "đã đặt"
hoặc "không có" (dòng 261). Khi thêm trường bí mật mới, đừng đưa giá trị của nó vào đây, vì chuỗi này được in ra màn hình.

### Dòng 265–287 — Bảng tên biến và `_to_number()`

- Dòng 265–270: `_EMAIL_ENVIRONMENT_NAMES` nối tên biến môi trường với tên trường. Bảng này dùng chung cho cả `.env` và kho khóa
  bí mật, nên hai nơi luôn cùng tên.
- Dòng 271: `_EMAIL_FILE_FIELDS` lấy các tên trường từ bảng trên; đó là các khóa được phép trong `email.json`.
- Dòng 274–287: `_to_number(value, kind, default, label, problems)` ép giá trị về `int` hoặc `float`:
  - Dòng 276–277: trống thì dùng mặc định, không phải lỗi.
  - Dòng 279–280: chặn `true`/`false` trong JSON. Python coi `True` là số 1, nên phải chặn riêng, nếu không cổng thành 1.
  - Dòng 281–284: ép kiểu; số âm bị coi là sai.
  - Dòng 285–287: sai thì ghi vào `problems` kèm nhãn dễ hiểu và trả mặc định. Không ném lỗi.

### Dòng 290–299 — `_to_flag()`: ép giá trị bật/tắt

- Dòng 291–292: đã là `True`/`False` (từ JSON) thì trả luôn.
- Dòng 293–297: nhận nhiều cách viết quen thuộc như 1, true, yes, on và 0, false, no, off, không phân biệt hoa thường.
- Dòng 298–299: giá trị lạ thì ghi lỗi và trả mặc định. Với `verify_tls`, mặc định là bật, nên gõ sai không vô tình tắt việc kiểm
  tra chứng chỉ.

### Dòng 302–315 — `_read_email_environment()`: nguồn biến môi trường

- Đầu vào: từ điển biến môi trường và danh sách `problems`. Đầu ra: từ điển theo tên trường.
- Dòng 304–307: duyệt bảng tên biến; biến không có hoặc trống thì bỏ qua, để nguồn yếu hơn còn tác dụng.
- Dòng 308–309: riêng mật khẩu đi qua `decode_secret()`: chuỗi bắt đầu bằng `dpapi:` được giải mã, chuỗi thường giữ nguyên.
- Dòng 310–313: không giải mã được (thường do chép `.env` từ máy khác) thì ghi lỗi kèm cách tạo lại, và bỏ qua giá trị đó.
- Dòng 314–315: ghi giá trị vào kết quả. Các trường khác chưa ép kiểu; `_build()` làm việc đó.

### Dòng 318–334 — `_read_email_secret_store()`: nguồn kho khóa bí mật

- Kho khóa cho phép người phát hành nhúng sẵn thông số vào exe hoặc cấp cho từng máy. Cách làm và mức an toàn xem
  [`HUONG_DAN_KHOA_BI_MAT.md`](../HUONG_DAN_KHOA_BI_MAT.md).
- Dòng 325–326: nhập `get_secret` bên trong hàm, vì kho khóa kéo theo module DPAPI và cấu hình CSDL mà lúc nạp tệp chưa cần.
- Dòng 329–333: hỏi kho theo từng tên biến, chỉ lấy giá trị không rỗng.
- Dòng 331: `include_env=False` buộc `get_secret()` bỏ qua biến môi trường. Nếu không, giá trị trong `.env` sẽ lọt vào ở mức ưu
  tiên thấp và làm rối thứ tự. `get_secret()` khi đó tìm trong kho của người dùng, kho của máy, rồi khóa nhúng trong exe.
- Không có xử lý lỗi ở đây vì `get_secret()` tự bỏ qua nguồn hỏng và ghi cảnh báo.

### Dòng 337–353 — `_read_email_file()`: nguồn `email.json`

Chữ ký: `_read_email_file(path, problems, *, shipped)`. `shipped=True` là tệp đi kèm chương trình.

- Dòng 339–341: gọi `load_protected_json()`:
  - Tệp của máy: giải mã `password`; nếu mật khẩu đang ở dạng thường thì **ghi lại tệp** với bản đã mã hóa. Vì vậy sau lần chạy đầu
    bạn sẽ thấy mật khẩu trong tệp biến thành chuỗi `dpapi:...`.
  - Tệp đi kèm: không có trường bí mật nào và không ghi lại, vì tệp có thể nằm trong thư mục chỉ đọc.
  - Tệp không tồn tại thì nhận về từ điển rỗng, không phải lỗi.
- Dòng 342–345: mật khẩu mã hóa không giải mã được. Lỗi này phải bắt **trước** `ValueError` vì `SecretUnavailableError` là lớp con
  của nó. Hàm trả từ điển rỗng, tức bỏ luôn các trường khác trong tệp.
- Dòng 346–348: tệp không mở được hoặc JSON sai cú pháp.
- Dòng 349–352: tệp đi kèm mà có mật khẩu thì bỏ mật khẩu và ghi cảnh báo. Tệp này có thể vào exe hoặc lên git, nên coi như lộ.
- Dòng 353: chỉ giữ các khóa có trong `_EMAIL_FILE_FIELDS`; khóa lạ bị bỏ qua mà không báo. Gõ sai tên khóa thì thông số đơn giản
  là không có tác dụng.

---

## Phần 3. Hàng đợi gửi nền

### Dòng 356–376 — `_MailQueue`: khởi tạo và `submit()`

**Hàng đợi** (queue) là danh sách việc: luồng này bỏ việc vào, luồng kia lấy ra làm lần lượt theo thứ tự. Lớp này giữ một hàng đợi
và đúng một luồng gửi thư, để không mở hàng chục kết nối cùng lúc (máy chủ mail thường giới hạn số kết nối đồng thời).

- Dòng 362: luồng tự nghỉ sau 30 giây không có thư.
- Dòng 364–367: tạo hàng đợi, một **khóa** (`threading.Lock`: mỗi lúc chỉ một luồng được vào đoạn mã được khóa) và chỗ giữ luồng.
  Chưa tạo luồng ở đây, nên việc import tệp không sinh luồng nào.
- Dòng 369–376: `submit(job)` nhận một hàm không tham số.
  - Dòng 371: bỏ việc vào hàng đợi **trước** khi xét luồng. Thứ tự này quan trọng, xem phần dưới.
  - Dòng 372–376: trong khóa, chưa có luồng hoặc luồng đã chết thì tạo luồng mới tên `SendEmail`. Nhờ khóa, hai nơi gọi cùng lúc
    không tạo hai luồng.
  - Dòng 374–375: `daemon=True` nghĩa là khi chương trình thoát, luồng bị cắt ngay. Phần mềm đóng nhanh, nhưng thư còn trong hàng
    đợi sẽ mất.

### Dòng 378–394 — `_run()` và đối tượng `_mail_queue`

- Dòng 379–381: lặp mãi, mỗi vòng chờ việc tối đa 30 giây.
- Dòng 382–387: hết 30 giây không có việc thì vào khóa và kiểm tra **lần nữa** xem hàng đợi có rỗng không. Rỗng thì xóa tham chiếu
  luồng và kết thúc; không rỗng thì quay lại làm tiếp.
- Vì sao không mất thư: `submit()` bỏ việc vào trước rồi mới lấy khóa. Nếu việc vào trước lần kiểm tra ở dòng 384 thì luồng thấy
  và làm tiếp. Nếu vào sau, `submit()` phải chờ khóa, rồi thấy luồng là `None` và tạo luồng mới.
- Dòng 388–391: chạy việc; mọi lỗi được ghi log kèm dấu vết. Một thư hỏng không được phép giết luồng gửi của các thư sau.
- Dòng 394: một đối tượng duy nhất cho cả chương trình. Mọi `InternalEmailSender` dùng chung hàng đợi này.

Vì chỉ có một luồng, một thư chậm làm các thư sau phải chờ. Máy chủ không phản hồi với cấu hình mặc định có thể giữ luồng khoảng
68 giây cho mỗi thư: ba lần 20 giây cộng hai khoảng chờ.

---

## Phần 4. Lớp `InternalEmailSender`: khởi tạo và kết nối

### Dòng 396–409 — Khai báo lớp

Docstring tóm tắt ba cách gửi: `deliver()` (gửi ngay, có lý do lỗi), `send_email()` (gửi ngay, chỉ `True`/`False`) và
`send_email_async()` (xếp hàng). Dòng 408 nhắc điều quan trọng nhất: `deliver()` và `send_email()` **chặn** theo mạng, nên không gọi
trên luồng giao diện, nếu không cửa sổ sẽ đơ.

Tên lớp có chữ "Internal" nhưng lớp dùng được cho cả Gmail và Outlook.

### Dòng 410–448 — `__init__()`: nạp cấu hình

Chữ ký: `__init__(self, email=None, password=None, smtp_host=None, smtp_port=None, email_service=None, *, settings=None)`.
Không truyền gì thì dùng cấu hình của máy, như `login_gui.py` và `builtin_tasks.py` đang làm.

- Dòng 415–425: gom các tham số khác `None` vào `overrides` theo tên trường. Chuỗi rỗng vẫn được tính là "có truyền".
- Dòng 426: có `settings` thì dùng luôn (tiện cho kiểm thử), không thì gọi `EmailSettings.load()`.
- Dòng 427: chỉ tạo bản sao khi có gì để ghi đè.
- Dòng 429–434: các thuộc tính cũ (`email`, `password`, ...) giữ lại để mã cũ đọc được. Chúng chỉ là bản sao: gán
  `sender.password` sau khi tạo **không** đổi mật khẩu dùng để gửi, vì mọi hàm đọc từ `self.settings`.
- Dòng 435–436: `max_attempts` để là thuộc tính thường, nên nơi gọi chỉnh được. `login_gui.py` đặt 2, vì người dùng đang ngồi chờ và
  màn hình đăng nhập chỉ chờ tối đa 45 giây.
- Dòng 438–448: `signature_email` là chữ ký HTML mặc định, có câu chào và tên người phát triển. Đổi chữ ký cho cả phần mềm thì sửa
  ở đây.

Hàm này không gọi mạng, nhưng có đọc đĩa và giải mã. Cấu hình chỉ được đọc lúc tạo đối tượng, nên sửa `email.json` khi cửa sổ đăng
nhập đang mở sẽ chưa có tác dụng.

### Dòng 450–460 — `is_configured` và `configuration_problem()`

- Dòng 453–456: thuộc tính `is_configured` là `True` khi `problem()` không có gì để nói.
- Dòng 458–460: `configuration_problem()` trả câu mô tả. Hai nơi gọi trong phần mềm đều dùng hàm này **trước** khi làm việc khác: màn
  hình đăng nhập không tạo mã OTP mà người dùng sẽ không bao giờ nhận được, tác vụ báo cáo không truy vấn CSDL vô ích.

### Dòng 462–473 — `_tls_context()`: cách kiểm tra máy chủ

- Dòng 467: `create_default_context()` tạo ngữ cảnh TLS có kiểm tra chứng chỉ **và** tên máy chủ. Chứng chỉ là giấy tờ chứng minh máy
  chủ đúng là máy chủ mình định gọi; không kiểm tra thì kẻ đứng giữa đường truyền có thể giả làm máy chủ mail để lấy mật khẩu.
- Dòng 468–472: `SMTP_VERIFY_TLS=0` thì tắt cả hai kiểm tra. Đường truyền vẫn mã hóa, nhưng không biết chắc đang nói chuyện với ai.
  Phải tắt `check_hostname` trước rồi mới đặt được `CERT_NONE`; đảo thứ tự thì Python ném `ValueError`.
- Chỉ dùng tùy chọn này với máy chủ nội bộ có chứng chỉ tự ký. Không dùng với Gmail hay Outlook.

### Dòng 475–509 — `_open_connection()`, phần 1: kết nối và mã hóa

Trả về một kết nối `smtplib.SMTP` sẵn sàng gửi. Ném lỗi nếu hỏng ở bất kỳ bước nào. Nơi gọi phải đóng kết nối.

- Dòng 480–483: cấu hình chưa đủ thì ném `EmailError` ngay, không gọi mạng.
- Dòng 485–486: lấy kiểu mã hóa thực tế; đặt `server` là `None` để phần dọn dẹp ở dòng 524 biết đã có kết nối hay chưa.
- Dòng 491–494: kiểu `ssl` dùng `SMTP_SSL`, mã hóa ngay từ đầu.
- Dòng 495–497: các kiểu khác dùng `SMTP` thường, sẽ nâng cấp sau.
- Cả hai trường hợp đều truyền:
  - `timeout`: không có nó, một máy chủ im lặng sẽ treo luồng gửi vô hạn.
  - `local_hostname`: lấy từ `_local_hostname()` đã nhớ sẵn. Không truyền thì `smtplib` tra tên máy ở mỗi kết nối, trên Windows có
    thể mất gần một giây.
- Dòng 498: gửi lời chào **EHLO**; máy chủ trả về danh sách tính năng nó hỗ trợ (STARTTLS, AUTH, ...).
- Dòng 500: `encrypted` theo dõi đường truyền đã mã hóa hay chưa, để quyết định có được gửi mật khẩu không.
- Dòng 501–505: máy chủ có STARTTLS thì nâng cấp, rồi chào lại. Phải chào lại vì danh sách tính năng nhận trước khi mã hóa không đáng
  tin, và nhiều máy chủ chỉ công bố AUTH sau khi đã mã hóa.
- Dòng 506–509: bắt buộc STARTTLS mà máy chủ không có thì dừng, kèm gợi ý kiểm tra cổng. Kiểu `auto` thì đi tiếp không mã hóa.

Với `auto`, máy chủ nội bộ **có** STARTTLS nhưng dùng chứng chỉ tự ký thì kết nối thất bại, không lùi về đường không mã hóa. Cách xử
lý là cài chứng chỉ gốc của công ty, hoặc đặt `SMTP_VERIFY_TLS=0`.

### Dòng 511–529 — `_open_connection()`, phần 2: đăng nhập và dọn dẹp

- Dòng 512: không có mật khẩu thì không đăng nhập. Đây là trường hợp relay nội bộ.
- Dòng 513–514: máy chủ nội bộ không công bố AUTH thì bỏ qua mật khẩu và ghi log mức debug. Nhờ vậy cấu hình thừa mật khẩu vẫn gửi
  được qua relay.
- Dòng 515–519: đường truyền chưa mã hóa thì **từ chối gửi mật khẩu**, trừ khi người cấu hình chủ động chọn `none`. Câu báo lỗi nêu cả
  hai cách sửa.
- Dòng 521: đăng nhập. `smtplib` thử lần lượt các kiểu máy chủ hỗ trợ: CRAM-MD5, PLAIN, LOGIN.
- Dòng 523–529: có lỗi gì, kể cả Ctrl+C (`BaseException`), cũng đóng kết nối rồi ném lại lỗi gốc. Không có đoạn này thì mỗi lần đăng
  nhập sai sẽ bỏ lại một kết nối mở. Dùng `close()` thay vì `quit()` vì không cần chào tạm biệt lịch sự khi đang có lỗi.

Lưu ý: `smtplib` đổi tên đăng nhập và mật khẩu sang ASCII. Mật khẩu có dấu tiếng Việt gây `UnicodeEncodeError`, và người dùng chỉ thấy
câu "Lỗi không mong muốn" ở dòng 656. Hãy dùng mật khẩu hộp thư không dấu.

### Dòng 531–540 — `_close_connection()`: đóng kết nối

- Phương thức tĩnh, chỉ cần kết nối.
- Dòng 534–535: `quit()` gửi lệnh tạm biệt đúng chuẩn.
- Dòng 536–540: máy chủ đã ngắt trước thì `quit()` lỗi; khi đó đóng thẳng và bỏ qua lỗi. Thư đã gửi xong không được biến thành thất
  bại chỉ vì lời tạm biệt bị hỏng.

### Dòng 542–552 — `connect_to_email_server()`: hàm của bản cũ

- Trả kết nối đã đăng nhập, hoặc `None` nếu lỗi; lý do nằm trong log (dòng 551).
- Nơi gọi phải tự gọi `quit()`. Mã mới nên dùng `deliver()`, vì hàm đó tự đóng kết nối và trả lý do lỗi. Hai nơi đang dùng tệp này
  không gọi tới hàm này.

### Dòng 554–569 — `test_connection()`: thử mà không gửi thư

- Trả về cặp (thành công hay không, câu mô tả).
- Dòng 559–562: mở kết nối; lỗi thì đổi sang câu tiếng Việt và trả về, không ném.
- Dòng 563–568: gửi lệnh `NOOP` (không làm gì) để xem kết nối còn sống, rồi luôn đóng kết nối. Lỗi của `NOOP` bị bỏ qua, vì đăng nhập
  thành công đã đủ để kết luận cấu hình đúng.
- Dòng 569: câu thành công kèm `describe()`, không có mật khẩu.
- Hàm chặn theo mạng. Nếu làm nút "Thử kết nối" thì gọi nó trong luồng nền.

---

## Phần 5. Đổi lỗi thư viện thành câu tiếng Việt

### Dòng 571–606 — `_translate_error()`, phần 1: đăng nhập, người nhận, người gửi

Đầu vào là một lỗi bất kỳ, đầu ra luôn là `EmailError`. Hàm **trả về** lỗi chứ không ném. Mỗi nhánh quyết định hai việc: câu hiển thị
và cờ `retryable`.

Quy ước SMTP cần nhớ: mã 4xx là lỗi tạm thời (thử lại có ích), mã 5xx là lỗi vĩnh viễn.

- Dòng 576–577: đã là `EmailError` thì giữ nguyên.
- Dòng 578–580: chuẩn bị phần chữ dùng lại nhiều lần: địa chỉ máy chủ và gợi ý cặp cổng/kiểu mã hóa.
- Dòng 582–593: sai đăng nhập, gợi ý riêng cho từng dịch vụ:
  - Gmail: phải dùng App Password.
  - Outlook: nhiều tổ chức tắt SMTP AUTH, cần quản trị viên bật cho hộp thư.
  - Nội bộ: kiểm tra tên đăng nhập và mật khẩu.
  - Không bao giờ thử lại; đăng nhập sai nhiều lần có thể làm hộp thư bị khóa.
- Dòng 595–600: **mọi** người nhận bị từ chối. Câu lỗi liệt kê từng địa chỉ và lý do. Chỉ thử lại khi tất cả đều là mã 4xx.
- Dòng 602–606: địa chỉ gửi bị từ chối, thường vì `EMAIL_SENDER` không khớp tài khoản đăng nhập.

### Dòng 608–656 — `_translate_error()`, phần 2: các lỗi còn lại

**Thứ tự các nhánh rất quan trọng.** Các lớp lỗi kế thừa nhau: lỗi của `smtplib` là lớp con của `OSError`, lỗi chứng chỉ là lớp con
của `SSLError`. Nhánh cụ thể phải đứng trước nhánh chung, nếu không nó không bao giờ được chạy.

- Dòng 608–609: máy chủ không có tính năng được yêu cầu; không thử lại.
- Dòng 611–620: máy chủ trả một mã lỗi khác. Thư quá lớn (mã 552, 523, hoặc câu trả lời có nhắc kích thước) thì gợi ý giảm đính kèm.
  Chỉ thử lại với mã 4xx.
- Dòng 622–624: máy chủ ngắt giữa chừng; thử lại được. `smtplib` cũng đổi lỗi **hết thời gian chờ** xảy ra sau khi đã kết nối thành
  loại này, nên câu "ngắt kết nối giữa chừng" đôi khi có nghĩa là máy chủ quá chậm.
- Dòng 626–630: không xác minh được chứng chỉ; không thử lại, vì chứng chỉ không tự đúng lên. Gợi ý `SMTP_VERIFY_TLS=0` cho máy chủ
  nội bộ.
- Dòng 632–635: lỗi mã hóa khác, thường do cổng và kiểu mã hóa không khớp. Chỉ thử lại khi đường truyền bị đóng đột ngột.
- Dòng 637–639: không tra được tên máy chủ (DNS); thử lại được vì có thể chỉ là mất mạng thoáng qua.
- Dòng 641–644: hết thời gian chờ, chủ yếu ở bước mở kết nối.
- Dòng 646–648: máy chủ từ chối kết nối; thử lại được vì dịch vụ mail có thể đang khởi động lại.
- Dòng 650–654: lỗi SMTP còn lại (không thử lại) và lỗi mạng còn lại (thử lại).
- Dòng 656: lưới đỡ cuối cho lỗi không lường trước; không thử lại.

---

## Phần 6. Địa chỉ, đính kèm và nội dung thư

### Dòng 658–666 — `is_valid_email()`: kiểm tra dạng địa chỉ

- Trả `True` khi giá trị là chuỗi, dài không quá 254 ký tự (giới hạn thực tế của địa chỉ email) và khớp `_EMAIL_PATTERN`.
- Hàm chỉ kiểm tra **hình thức**, không biết hộp thư có tồn tại không. Biểu thức cũng không bắt được vài lỗi hiếm như hai dấu chấm
  liền nhau trước ký hiệu `@`.

### Dòng 668–697 — `parse_addresses()`: chuẩn hóa danh sách địa chỉ

Chữ ký: `parse_addresses(self, value, label="người nhận")`. Nhận chuỗi, danh sách hoặc `None`; trả danh sách sạch. `label` chỉ để câu
lỗi nói rõ là người nhận, CC hay BCC.

- Dòng 673–674: `None` thành danh sách rỗng.
- Dòng 675–681: chuỗi thì bọc thành danh sách một phần tử; kiểu khác thì thử duyệt. Không duyệt được (ví dụ một con số) thì ném
  `EmailError`. `from None` giấu lỗi gốc cho log gọn.
- Dòng 683–687: chuẩn bị danh sách kết quả và tập đã gặp; phần tử không phải chuỗi thì báo lỗi.
- Dòng 688–691: tách theo chấm phẩy hoặc phẩy, bỏ đoạn trống, nên dấu phân cách thừa ở cuối không gây lỗi.
- Dòng 692–693: **một** địa chỉ sai làm hỏng cả lời gọi. Đây là lựa chọn có chủ ý: thà báo lỗi còn hơn âm thầm bỏ một người nhận.
- Dòng 694–696: bỏ địa chỉ trùng, không phân biệt hoa thường, giữ thứ tự ban đầu.

Dạng "Tên hiển thị <địa chỉ>" không được chấp nhận; chỉ truyền địa chỉ trần.

### Dòng 699–732 — `attach_file()`, phần 1: kiểm tra và đọc tệp

Chữ ký: `attach_file(self, msg, attachment_path, used_bytes=0)`. Trả số byte đã đính kèm; 0 nghĩa là tệp bị bỏ qua (hoặc tệp rỗng).

Nguyên tắc của hàm: tệp có vấn đề thì **bỏ qua tệp, vẫn gửi thư**, và ghi log.

- Dòng 710–712: đổi đường dẫn thành chuỗi, lấy tên tệp để người nhận thấy tên chứ không thấy cả đường dẫn trên máy gửi.
- Dòng 714–716: tệp không tồn tại thì cảnh báo và trả 0.
- Dòng 718–726: kiểm tra dung lượng **trước** khi đọc, để không nạp một tệp vài GB vào bộ nhớ. Giới hạn áp cho tổng các tệp nhờ
  `used_bytes`.
- Dòng 727–732: đọc tệp; không đọc được (đang bị khóa, thiếu quyền) thì ghi lỗi và trả 0.

Hai hệ quả cần biết:

- Người gọi không biết tệp bị bỏ: `EmailResult.success` vẫn là `True` và không có trường nào nói về đính kèm. Nếu tệp là phần quan
  trọng nhất của thư, hãy tự kiểm tra tệp trước khi gọi.
- Giới hạn tính trên dung lượng **gốc**, trong khi thư mang tệp ở dạng **Base64** (cách viết dữ liệu nhị phân bằng chữ cái, phình thêm
  khoảng 37%). Tệp 20 MB thành khoảng 27 MB trên đường truyền và có thể bị Gmail từ chối dù qua được bước kiểm tra. Muốn chắc, đặt
  `EMAIL_MAX_ATTACHMENT_MB` khoảng 18.

### Dòng 734–750 — `attach_file()`, phần 2: khai báo loại tệp

**MIME** là chuẩn mô tả loại nội dung (ví dụ `text/plain`, `application/pdf`) để trình đọc thư biết cách mở.

- Dòng 734–736: đoán loại từ đuôi tệp. Không đoán được, hoặc tệp đang nén kiểu `.gz`, thì dùng loại chung "dữ liệu nhị phân".
- Dòng 737: tách thành phần chính và phần phụ, vì `add_attachment()` nhận hai phần riêng.
- Dòng 738–746: tệp văn bản phải khai báo bảng mã, nếu không tiếng Việt có thể hiện sai. Đọc thử bằng UTF-8: được thì khai báo UTF-8;
  không được (tệp mã cũ) thì gửi như dữ liệu nhị phân để giữ nguyên từng byte.
- Dòng 747–749: đính kèm. Truyền tên tệp qua tham số để thư viện tự mã hóa tên có dấu.
- Dòng 750: trả số byte để cộng dồn.

### Dòng 752–791 — `build_message()`, phần 1: tiêu đề và nội dung

Trả về cặp (thư, danh sách mọi người nhận). Ném `EmailError` nếu cấu hình thiếu hoặc địa chỉ sai.

- Dòng 759–762: kiểm tra cấu hình trước.
- Dòng 764–768: chuẩn hóa ba danh sách; phải có ít nhất một người nhận chính.
- Dòng 770–774: tạo thư và ghi người gửi. Có tên hiển thị thì dùng `Address`, lớp này tự mã hóa tên có dấu.
- Dòng 775–777: ghi người nhận và CC vào phần đầu thư. BCC cố ý **không** ghi.
- Dòng 778–779: ép tiêu đề về một dòng. Đây là lớp chống **chèn header**: nếu tiêu đề chứa ký tự xuống dòng từ dữ liệu người dùng nhập,
  kẻ xấu có thể thêm dòng đầu thư giả. Tiêu đề trống được thay bằng một câu mặc định.
- Dòng 780–782: ngày gửi và mã thư duy nhất. Thiếu chúng thì thư dễ bị coi là thư rác. Tên miền của mã thư lấy từ địa chỉ gửi, nên
  không lộ tên máy người dùng ở chỗ này.
- Dòng 783–785: đánh dấu thư tự động, để hộp thư đang bật "vắng mặt" không trả lời lại.
- Dòng 787–791: thư gồm hai bản của cùng nội dung, gọi là **multipart/alternative**: bản văn bản thuần và bản HTML. Trình đọc thư chọn
  bản tốt nhất nó hiển thị được. Bản thuần sinh tự động bằng `_html_to_text()`. Kiểu mã hóa `quoted-printable` giữ thư ở dạng ASCII
  nên đi qua được cả máy chủ cũ.

Mã thư được tạo một lần khi dựng thư, nên các lần thử lại dùng **cùng** `Message-ID`.

### Dòng 793–804 — `build_message()`, phần 2: đính kèm và danh sách nhận

- Dòng 794–796: đính kèm từng tệp, cộng dồn dung lượng. Tệp vượt giới hạn bị bỏ, nhưng tệp nhỏ hơn phía sau vẫn có thể được nhận.
- Dòng 798–803: gộp người nhận, CC và BCC, bỏ trùng. Danh sách này đưa cho máy chủ ở lệnh giao thư, tách biệt với phần đầu thư; đó là
  cách BCC nhận được thư mà người khác không thấy.
- Dòng 804: trả cặp kết quả.

---

## Phần 7. Gửi thư

### Dòng 806–816 — `_send_once()`: một lượt gửi

- Dòng 811: mở một kết nối mới. Mỗi lượt gửi dùng kết nối riêng, đơn giản và không lo kết nối cũ đã chết.
- Dòng 813: gửi thư. Giá trị trả về là từ điển những người nhận bị từ chối; rỗng nghĩa là mọi người đều được nhận. Nếu **tất cả** bị từ
  chối, `smtplib` ném lỗi thay vì trả về.
- Dòng 814–816: luôn đóng kết nối, kể cả khi lỗi.

### Dòng 818–838 — `deliver()`, phần 1: dựng thư

Chữ ký: `deliver(self, to_email, subject, body, signature="", attachment_path=None, cc_email=None, bcc_email=None)`. Trả
`EmailResult`, không ném ngoại lệ thông thường.

- Dòng 830–832: dựng thư **một lần**, ngoài vòng thử lại. Dữ liệu sai thì thử lại cũng vô ích, và tệp đính kèm không phải đọc lại.
- Dòng 833–835: lỗi đã có câu tiếng Việt (cấu hình, địa chỉ) thì ghi log một dòng.
- Dòng 836–838: lỗi bất ngờ thì ghi log kèm dấu vết đầy đủ, và trả kết quả thất bại.

### Dòng 840–862 — `deliver()`, phần 2: gửi và thử lại

- Dòng 840–842: chuỗi người nhận để ghi log; lỗi mặc định; số lần thử tối thiểu là 1 dù ai đó đặt 0.
- Dòng 843–845: vòng lặp thử gửi.
- Dòng 846–849: đổi lỗi sang `EmailError` và ghi log kèm số lần thử.
- Dòng 850–851: lỗi vĩnh viễn hoặc hết lượt thì trả thất bại ngay, không chờ thêm.
- Dòng 852–854: chờ rồi thử lại. Phép tính chỉ số lấy 2 giây sau lần đầu, 6 giây sau lần hai, và giữ 6 giây nếu có thêm lần nữa.
- Dòng 856–859: thư đã đi nhưng có người bị từ chối: ghi cảnh báo và đưa vào `refused`.
- Dòng 860–861: ghi log thành công và trả kết quả.
- Dòng 862: về lý thuyết không chạy tới, vì vòng lặp luôn trả về bên trong. Giữ lại để hàm luôn có giá trị trả về.

**Khả năng gửi trùng.** Nếu máy chủ đã nhận trọn thư nhưng câu xác nhận tới quá muộn hoặc bị mất, chương trình coi là mất kết nối và
gửi lại. Người nhận có thể thấy hai thư giống nhau. Đây là đánh đổi của mọi cơ chế thử lại: thà trùng còn hơn mất. `Message-ID` giống
nhau giúp một số hệ thống mail tự bỏ bản trùng.

**Thời gian chờ thật.** Thời hạn 20 giây tính cho từng thao tác. Chỉ riêng việc không kết nối được, với hai lần thử, đã mất khoảng 42
giây. Máy chủ kết nối được nhưng trả lời chậm ở nhiều bước có thể kéo dài hơn, vượt mốc 45 giây của màn hình đăng nhập.

### Dòng 864–877 — `send_email()`: bản trả `True`/`False`

Gọi `deliver()` với đúng các tham số đó rồi chỉ lấy `success`. Hàm giữ lại cho mã cũ. Docstring ghi "tối đa 3 lần", nhưng con số thật là
`max_attempts`. Mã mới nên gọi `deliver()` để có lý do thất bại và danh sách bị từ chối.

### Dòng 879–906 — `send_email_async()`: xếp thư vào hàng đợi

Trả về ngay, không chặn. `True` nghĩa là "đã nhận để gửi", **không** phải "đã gửi xong". Kết quả thật tới qua `callback`.

- Dòng 888–893: kiểm tra nhanh cấu hình và người nhận chính. CC, BCC và tệp đính kèm chưa được kiểm tra ở bước này.
- Dòng 895–902: hàm con `run()` là việc đưa vào hàng đợi. Nó nhớ các tham số và gọi `deliver()` khi tới lượt.
- Dòng 904–906: thư chắc chắn hỏng vẫn vào hàng đợi, để lỗi được ghi log và callback được gọi như mọi thư khác. Nơi gọi chỉ cần xử lý
  kết quả ở một chỗ.

Ba điều cần nhớ khi dùng:

- Tệp đính kèm được đọc **lúc gửi**, không phải lúc xếp hàng. Xóa tệp tạm ngay sau lời gọi thì thư đi không có tệp. Hãy xóa trong
  callback.
- Truyền danh sách hoặc chuỗi cho `to_email`, đừng truyền generator. Dòng 891 đã duyệt hết generator, nên khi `deliver()` chạy thì
  không còn địa chỉ nào.
- Hai nơi đang dùng tệp này đều gửi đồng bộ; đường gửi nền hiện chưa có nơi nào trong `src/` gọi tới.

### Dòng 908–918 — `_notify()`: gọi callback an toàn

- Dòng 914–916: có callback thì gọi với địa chỉ nhận và kết quả.
- Dòng 917–918: callback lỗi thì ghi log, không làm hỏng luồng gửi thư.
- Với thư gửi nền, callback chạy trong luồng `SendEmail`. Không được sửa giao diện trực tiếp từ đó, vì thư viện giao diện Tk chỉ an toàn
  trên luồng chính; hãy bỏ kết quả vào hàng đợi để luồng giao diện lấy ra.

### Dòng 920–933 — `_send_template()`: đường chung của các mẫu thư

- Dòng 927–930: `wait=False` (mặc định) thì xếp hàng, trả `True`/`False`.
- Dòng 931–933: `wait=True` thì gửi ngay, gọi callback nếu có, trả `EmailResult`.
- Cả hai đường đều gắn `signature_email`.

Kiểu trả về khác nhau theo `wait`, nhưng cả hai đều dùng được trong `if`. Chỉ đọc `.error` khi đã truyền `wait=True`.

---

## Phần 8. Các mẫu thư

Sáu hàm có cùng khuôn: tạo tiêu đề, tạo thân HTML, gọi `_send_template()`. Màu sắc viết thẳng trong thẻ HTML vì nhiều trình đọc thư bỏ
qua tệp hoặc khối kiểu dáng riêng. Tên tệp đính kèm, `callback` và `wait` có cùng ý nghĩa ở mọi mẫu.

### Dòng 935–960 — `send_mail_alert()`: cảnh báo chặn truy cập

- Dòng 935–940: chú thích chung cho cả nhóm. Quy tắc bắt buộc: **mọi** giá trị chèn vào HTML phải qua `_esc()`, vì tên người dùng hay
  User-Agent là dữ liệu do người ngoài nhập. Không thoát ký tự thì họ chèn được liên kết giả vào thư của hệ thống.
- Dòng 941: nhận tiêu đề sẵn từ nơi gọi, cùng IP, lý do, đường dẫn, User-Agent và thời gian chặn.
- Dòng 945–958: thân thư. User-Agent trống thì hiện dấu gạch ngang.
- Dòng 959–960: gửi qua đường chung.

### Dòng 962–980 — `send_email_for_new_account()`: tạo tài khoản

- Báo tài khoản đã tạo và cần nhà phát triển kích hoạt.
- Dòng 963–965: docstring nói "thông báo tài khoản và mật khẩu", nhưng thư **không** chứa mật khẩu. Nên giữ như vậy: hộp thư không phải nơi
  an toàn để lưu mật khẩu.
- Dòng 966: tên phần mềm trong tiêu đề không cần `_esc()`, vì tiêu đề là chữ thường chứ không phải HTML; việc chống xuống dòng do dòng 779
  lo.

### Dòng 982–1006 — `send_mail_for_activate_account()`: kích hoạt tài khoản

- Dòng 982: ngoài tên và phần mềm, nhận thêm tên đăng nhập và email để liệt kê trong thư.
- Dòng 986–1004: tiêu đề và thân thư; phần cuối nhắc người nhận liên hệ nếu họ không yêu cầu.
- Câu chữ có nhắc "trang web", dấu vết của bản dùng cho máy chủ web. Sửa lại nếu muốn đúng với phần mềm Windows.

### Dòng 1008–1030 — `send_email_for_password_reset()`: mã OTP

**OTP** là mã dùng một lần. Đây là mẫu duy nhất phần mềm hiện đang gọi.

- Dòng 1011: khuyên dùng `wait=True` để biết chắc thư đã đi trước khi báo cho người dùng. `login_gui.py` làm đúng như vậy.
- Dòng 1013–1028: tiêu đề và thân thư có mã OTP.
- Dòng 1024: thời hạn "10 phút" viết thẳng trong thư. Thời hạn thật đặt ở `login_gui.py` dòng 950. Đổi một nơi thì phải đổi cả hai.
- Mã OTP chỉ nằm trong thân thư; tệp này không ghi nó vào log.

### Dòng 1032–1052 — `send_mail_on_startup()`: máy chủ khởi động

- Dòng 1036–1037: tính thời gian trong thân hàm. Nếu đặt làm giá trị mặc định ở chữ ký thì Python chỉ tính một lần lúc nạp tệp, và mọi thư
  mang cùng một giờ.
- Dòng 1038–1052: tiêu đề, thân thư và lời gọi đường chung; không có đính kèm hay callback.
- Mẫu viết cho máy chủ FastAPI, chưa nơi nào trong `src/` gọi tới.

### Dòng 1054–1075 — `send_mail_on_shutdown()`: máy chủ dừng

- Giống mẫu trên, đổi nội dung.
- Dòng 1057–1058: phải dùng `wait=True` khi chương trình sắp thoát. Luồng gửi nền là `daemon`, thư còn trong hàng đợi sẽ mất cùng tiến
  trình.

---

## Phần 9. Hàm phụ trợ và lệnh kiểm tra

### Dòng 1078–1087 — Biểu thức chính quy xử lý HTML

Các biểu thức được biên dịch một lần lúc nạp tệp; chúng đứng sau lớp nhưng vẫn dùng được, vì chỉ được tra khi hàm chạy.

- Dòng 1082: `_TAG_HIDDEN` khớp cả khối kiểu dáng, mã lệnh và phần đầu trang, gồm nội dung bên trong.
- Dòng 1083–1084: `_TAG_LIST_ITEM` khớp đầu mục danh sách; `_TAG_CELL` khớp cuối ô bảng.
- Dòng 1085: `_TAG_BREAK` khớp những thẻ cần xuống dòng.
- Dòng 1086: `_TAG_ANY` khớp mọi thẻ còn lại.
- Dòng 1087: `_BODY_END` khớp thẻ đóng thân trang, để biết chèn chữ ký vào đâu.

### Dòng 1090–1092 — `_esc()`: thoát ký tự HTML

Đổi `<`, `>`, `&` và dấu nháy thành dạng an toàn. `None` thành chuỗi rỗng, nên thư không hiện chữ "None". `quote=True` khiến giá trị an
toàn cả khi đặt trong thuộc tính của thẻ. Không dùng hàm này cho `body` đã là HTML hoàn chỉnh, vì thẻ sẽ hiện ra thành chữ.

### Dòng 1095–1104 — `_local_hostname()`: tên máy khi chào máy chủ

- Dòng 1095: `lru_cache(maxsize=1)` nhớ kết quả cho cả tiến trình; các lần sau trả ngay.
- Dòng 1099–1101: có tên đầy đủ (có dấu chấm) thì dùng tên đó.
- Dòng 1102: không có thì dùng địa chỉ IP trong ngoặc vuông, dạng được chuẩn SMTP cho phép.
- Dòng 1103–1104: tra không được thì dùng địa chỉ máy cục bộ.
- Kết quả được nhớ luôn, nên máy đổi mạng giữa chừng vẫn dùng giá trị cũ tới khi mở lại phần mềm.

### Dòng 1107–1111 — `_smtp_text()`: làm gọn câu trả lời của máy chủ

`smtplib` trả câu trả lời dạng byte. Hàm giải mã UTF-8 (ký tự lạ thay bằng dấu thế, không ném lỗi) rồi gộp nhiều dòng thành một, để log và
hộp thoại dễ đọc.

### Dòng 1114–1120 — `_as_path_list()`: chuẩn hóa danh sách đường dẫn

- Dòng 1116–1117: `None` hoặc chuỗi rỗng thành danh sách rỗng.
- Dòng 1118–1119: một đường dẫn thì bọc thành danh sách. Phải xét riêng chuỗi, vì duyệt một chuỗi sẽ ra từng ký tự.
- Dòng 1120: danh sách thì bỏ các phần tử trống.

### Dòng 1123–1131 — `_merge_signature()`: ghép chữ ký

- Dòng 1125–1126: không có chữ ký thì giữ nguyên.
- Dòng 1127–1129: thân thư không có thẻ đóng thân trang thì nối chữ ký vào cuối.
- Dòng 1130–1131: có thì chèn ngay trước thẻ đóng **cuối cùng**. Nối sau khi trang đã đóng là HTML sai, và một số trình đọc thư bỏ phần đó.

### Dòng 1134–1148 — `_html_to_text()`: bản văn bản thuần

- Dòng 1136: bỏ các khối không hiển thị trước, để mã kiểu dáng không lọt vào chữ.
- Dòng 1137–1139: mục danh sách thành gạch đầu dòng, cuối ô bảng thành dấu cách, thẻ ngắt đoạn thành xuống dòng.
- Dòng 1140: bỏ thẻ còn lại, **rồi mới** đổi các ký hiệu như `&lt;` về ký tự thật. Làm ngược lại thì chữ người dùng nhập có thể bị nhầm
  là thẻ và bị xóa.
- Dòng 1141–1147: gọn khoảng trắng từng dòng, giữ tối đa một dòng trống giữa các đoạn.
- Dòng 1148: nối lại và bỏ khoảng trắng hai đầu.

Đây là bộ chuyển đổi đơn giản, đủ cho các mẫu trong phần mềm. Địa chỉ của liên kết không được giữ, chỉ còn chữ của liên kết.

### Dòng 1151–1174 — `_main()`: lệnh kiểm tra cấu hình

Trả mã thoát: 0 là thành công, 1 là thất bại. Chạy từ thư mục `src` bằng `python -m services.email_service`.

- Dòng 1153: nhập `argparse` bên trong hàm, vì phần mềm chính không cần nó.
- Dòng 1155–1158: tham số duy nhất `--to` là địa chỉ nhận thư thử.
- Dòng 1159: bật log ra màn hình để thấy chi tiết lỗi.
- Dòng 1161–1166: in cấu hình (không có mật khẩu), thử kết nối; hỏng thì dừng với mã 1.
- Dòng 1167–1173: có `--to` thì gửi một thư thử và in kết quả.
- Dòng 1174: chỉ thử kết nối thì trả 0.

### Dòng 1177–1178 — Chạy như chương trình

Chỉ khi chạy trực tiếp tệp mới gọi `_main()`; import từ nơi khác thì không. `SystemExit` chuyển mã trả về thành mã thoát của tiến trình, để
tệp lệnh tự động biết thành công hay thất bại.

---

**Tóm tắt luồng chạy** (ví dụ mã OTP quên mật khẩu)

- Mở cửa sổ đăng nhập: `InternalEmailSender()` gọi `EmailSettings.load()`, gộp tệp đi kèm, kho khóa, `email.json` của máy và biến môi
  trường.
- Người dùng bấm lấy mã: luồng nền gọi `configuration_problem()`; cấu hình thiếu thì dừng trước khi tạo mã.
- `send_email_for_password_reset()` tạo HTML, thoát ký tự các giá trị chèn vào, rồi gọi `_send_template()` với `wait=True`.
- `deliver()` gọi `build_message()`: kiểm tra địa chỉ, ghi đầu thư, ghép chữ ký, tạo bản thuần và bản HTML, đính kèm tệp nếu có.
- `_send_once()` gọi `_open_connection()`: kết nối, bật TLS, kiểm tra chứng chỉ, đăng nhập; sau đó gửi thư và đóng kết nối.
- Có lỗi thì `_translate_error()` đổi thành câu tiếng Việt; lỗi tạm thời được chờ rồi thử lại, lỗi vĩnh viễn dừng ngay.
- `EmailResult` trở về nơi gọi; màn hình đăng nhập báo đã gửi, hoặc báo thất bại (lý do chi tiết nằm trong log).
- Với `wait=False`, các bước từ `deliver()` trở đi chạy trong luồng `SendEmail`, và kết quả tới qua callback.

**Lưu ý khi sửa tệp này**

- Thêm mẫu thư mới: chép khuôn một mẫu có sẵn, cho mọi giá trị qua `_esc()`, và kết thúc bằng `_send_template()`.
- Thêm một thông số cấu hình: sửa `_EMAIL_ENVIRONMENT_NAMES`, trường trong `EmailSettings`, `_build()`, danh sách ở `with_overrides()` và
  `.env.example`. Quên `with_overrides()` thì thông số bị mất mỗi khi có tham số ghi đè.
- Thêm nhánh vào `_translate_error()`: đặt lớp lỗi cụ thể trước lớp chung, và chỉ đặt `retryable=True` khi thử lại thật sự có ích.
- Không ghi mật khẩu, mã OTP hay thân thư vào log. Địa chỉ người nhận hiện đã được ghi vào log, nên hãy coi tệp log là dữ liệu cần bảo vệ.
- Sau khi sửa, chạy `tests/test_email_service.py`; bộ kiểm thử này dùng máy chủ SMTP giả trên chính máy mình, không gửi thư thật.
