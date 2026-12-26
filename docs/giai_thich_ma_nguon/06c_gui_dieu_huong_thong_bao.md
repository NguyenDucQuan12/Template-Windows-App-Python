# Điều hướng, giao diện sáng/tối, thanh trên cùng và chuông thông báo (src/gui, src/utils/constants.py)

Nhóm tệp này dựng phần "khung" bao quanh mọi trang của phần mềm: thanh điều hướng bên trái, thanh trên cùng, chuông thông báo và việc chuyển giao diện sáng/tối. `constants.py` đứng đầu vì nó giữ các tên, đường dẫn và giá trị mặc định mà những tệp còn lại đọc vào. Các trang (Trang chủ, Trò chuyện...) nằm trong khung này nhưng được giải thích ở tài liệu khác.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/utils/constants.py`](../../src/utils/constants.py) | 218 | Tên phần mềm, hành vi mặc định, màu, tên trang, quyền, đường dẫn tệp và ảnh |
| [`src/gui/navigation.py`](../../src/gui/navigation.py) | 250 | Danh sách các trang, hàm tạo trang, thanh điều hướng bên trái |
| [`src/gui/appearance.py`](../../src/gui/appearance.py) | 116 | Áp dụng và ghi nhớ lựa chọn sáng/tối |
| [`src/gui/top_bar.py`](../../src/gui/top_bar.py) | 64 | Thanh trên cùng: tên trang, tài khoản, chuông |
| [`src/gui/notification_bell.py`](../../src/gui/notification_bell.py) | 424 | Nút chuông có huy hiệu số chưa đọc và bảng danh sách thông báo |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: phần sau dấu `# ◄` là lời giải thích của tài liệu, không có trong tệp nguồn. Chú thích `#` thường là chú thích gốc của tác giả.

Hướng dẫn thao tác liên quan: [Thêm trang điều hướng](../HUONG_DAN_THEM_TRANG_DIEU_HUONG.md), [Thông báo](../HUONG_DAN_THONG_BAO.md).

---

## `src/utils/constants.py`

**Vai trò.** Nơi tập trung các giá trị cố định của phần mềm. Tệp không có hàm và không import gì, nên mọi tệp khác import nó mà không lo vòng lặp import. Khi dựng một phần mềm mới từ mẫu này, đây là tệp cần sửa đầu tiên.

Các nơi dùng chính: `src/main.py` (tên, cập nhật, nút X), `src/core/paths.py` (thư mục dữ liệu), `src/gui/navigation.py` (tên trang, quyền, ảnh), `src/schedule_work/builtin_tasks.py` (lịch mặc định), `src/gui/home_window.py` (cột bảng tài khoản).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Tên và thư mục | 4–11 | Danh tính của phần mềm trên máy |
| Cập nhật tự động, mutex | 12–22 | Nhịp tải bản mới; khóa chỉ cho chạy một bản |
| Hành vi giao diện | 24–41 | Nút X, cấu hình CSDL, sáng/tối, thông báo |
| Lưu thông báo, thông báo về cập nhật | 42–50 | Hạn giữ thông báo, chu kỳ hỏi CSDL, thời hạn của hai thông báo về cập nhật |
| Phiên đăng nhập | 52–59 | Chu kỳ kiểm tra phiên, ghi nhịp hoạt động, tự nạp bảng phiên ở trang chủ |
| `SCHEDULE` | 61–81 | Lịch ban đầu của các tác vụ tự động |
| `COLOR` | 83–130 | Bảng màu |
| Tên trang, quyền | 133–147 | Nhãn điều hướng và ba mức quyền |
| `FILE_PATH`, `IMAGE` | 149–197 | Đường dẫn tệp cấu hình và ảnh |
| Google OAuth | 199–205 | Tệp cấu hình và phạm vi xin quyền |
| Cột bảng tài khoản | 208–218 | Thứ tự dữ liệu và thứ tự hiển thị |

### Dòng 1–22 — Tên phần mềm, nhịp cập nhật và mutex

```python
# ◄ docstring của tệp
"""
Các hằng số dùng chung cho ứng dụng.
"""
# Tên app cũng là tên thư mục lưu phiên ghi nhớ đăng nhập: %LOCALAPPDATA%/<APP_NAME_SYSTEM>/Auth
# -> phải RIÊNG cho từng app; đổi tên này thì người dùng phải đăng nhập lại một lần.
APP_NAME_SYSTEM = "DucQuan"    # ◄ tên hệ thống: tiêu đề cửa sổ, tên ở khay, tên thư mục lưu phiên đăng nhập
APP_TITLE = "Nguyễn Đức Quân"    # ◄ tên hiển thị cạnh logo ở thanh điều hướng
APP_FOLDER_LOG = "DucQuan_logs"    # ◄ thư mục log: %APPDATA%\DucQuan_logs\log (xem src/logger/logger.py)
# Thư mục dữ liệu theo máy/người dùng: %APPDATA%/<APP_FOLDER_DATA> (trạng thái lập lịch, cấu hình dự phòng...)
APP_FOLDER_DATA = "DucQuan"    # ◄ thư mục dữ liệu trong %APPDATA% (xem user_data_dir() ở src/core/paths.py)
APP_UPDATER = "Updater.exe"    # ◄ tên tệp exe làm việc thay bản mới, truyền cho UpdateService
# Cập nhật tự động (xem docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md, services/update_service.py):
# lần tải ngầm đầu tiên sau khi mở phần mềm 1 phút (+ ngẫu nhiên tới 4 phút nữa, để hàng trăm máy
# mở lúc đầu giờ không cùng tải một lúc), sau đó cứ 4 giờ một lần.
UPDATE_FIRST_CHECK_MS = 60 * 1000    # ◄ 60 giây × 1000 = 1 phút; đơn vị mili giây vì Tk after() nhận mili giây
UPDATE_CHECK_JITTER_MS = 4 * 60 * 1000    # ◄ khoảng ngẫu nhiên tối đa cộng thêm vào lần đầu: 4 phút
UPDATE_CHECK_INTERVAL_MS = 4 * 60 * 60 * 1000    # ◄ 4 giờ, tính từ lượt kiểm tra trước
# Bản vá khẩn (publish.py --force-restart): báo người dùng rồi chờ chừng này mới tự khởi động lại,
# đủ để lưu dở công việc. Người dùng tự tắt phần mềm trước thì bản mới được cài ngay lúc đó.
UPDATE_FORCE_RESTART_DELAY_MS = 2 * 60 * 1000    # ◄ 2 phút để người dùng lưu việc đang làm
# Tên mutex nhận diện phiên đang chạy. Giữ cố định giữa các lần mở ứng dụng.
# ◄ chuỗi r"..." giữ nguyên dấu \; "Local\" giới hạn mutex trong phiên Windows hiện tại
APP_MUTEX_NAME = r"Local\Quan.SingleInstance"
```

**Mutex là gì.** Mutex là một "khóa có tên" do Windows quản lý. Bản chạy trước giữ khóa này; bản mở sau thấy khóa đã có chủ thì biết phần mềm đang chạy. `src/main.py` dùng nó trong `single_instance(APP_MUTEX_NAME)`, và ghép thêm đuôi `.Activate` để gọi bản đang chạy hiện cửa sổ lên. Tiền tố `Local\` khiến hai tài khoản Windows cùng đăng nhập một máy vẫn chạy được mỗi người một bản.

**Khi dựng phần mềm khác từ mẫu.** Phải đổi cả `APP_NAME_SYSTEM`, `APP_FOLDER_LOG`, `APP_FOLDER_DATA` lẫn `APP_MUTEX_NAME`. Quên đổi mutex thì hai phần mềm khác nhau sẽ chặn nhau: mở cái thứ hai lại hiện cửa sổ của cái thứ nhất.

### Dòng 24–41 — Hành vi cửa sổ, giao diện mặc định và thông báo

```python
# Hành vi khi bấm nút X của cửa sổ chính:
#   "tray": thu xuống khay hệ thống - chương trình VẪN CHẠY NỀN để thực hiện các tác vụ đã lập lịch
#           (thoát hẳn bằng cách bấm chuột phải vào biểu tượng ở khay -> "Đóng chương trình").
#   "exit": hỏi xác nhận rồi thoát hẳn chương trình (các tác vụ đã lập lịch sẽ không chạy khi đã thoát).
CLOSE_BUTTON_ACTION = "tray"    # ◄ App._on_close_button trong src/main.py đọc giá trị này; chỉ "exit" mới thoát hẳn

# Cho phép mở hộp thoại "Cấu hình kết nối CSDL" từ màn hình đăng nhập (đổi máy chủ, đổi mật khẩu kết nối).
# Hộp thoại không bao giờ hiển thị mật khẩu đã lưu. Đặt False nếu chỉ muốn cấu hình ở lần chạy đầu tiên.
ALLOW_DATABASE_SETUP_FROM_LOGIN = True    # ◄ True: màn hình đăng nhập có lối vào hộp thoại cấu hình CSDL

# Giao diện sáng/tối lúc mới cài: "dark", "light" hoặc "system" (theo Windows). Người dùng đổi ở cuối thanh
# điều hướng; lựa chọn được nhớ trong %APPDATA%/<APP_FOLDER_DATA>/data/ui_settings.json (xem gui/appearance.py).
DEFAULT_APPEARANCE_MODE = "dark"    # ◄ chỉ dùng khi chưa có ui_settings.json hoặc tệp đó hỏng (xem src/gui/appearance.py)

# Thông báo (chuông ở thanh trên cùng, xem services/notification_service.py và docs/HUONG_DAN_THONG_BAO.md)
# ◄ ba tham số của chuông: sức chứa của kho, chu kỳ hỏi máy chủ, có hiện bong bóng khi cửa sổ ẩn không
NOTIFICATION_MAX_ITEMS = 200          # Số thông báo tối đa giữ trong bộ nhớ (cũ nhất bị bỏ trước)
NOTIFICATION_POLL_SECONDS = 30        # Chu kỳ hỏi máy chủ Notification Server khi không dùng WebSocket
NOTIFICATION_TOAST_WHEN_HIDDEN = True  # Cửa sổ đang ẩn ở khay hệ thống: hiện bong bóng khi có thông báo mới
```

`NOTIFICATION_POLL_SECONDS` chỉ là giá trị mặc định. `NotificationServerSettings.load()` trong `src/services/notification_service.py` ưu tiên thông số cùng tên khai báo ngoài mã nguồn, và không nhận số nhỏ hơn 5 giây.

### Dòng 42–50 — Hạn giữ thông báo và hai thông báo về cập nhật

```python
NOTIFICATION_KEEP_DAYS = 30           # Thông báo chỉ được giữ chừng này ngày, cả trên chuông lẫn trong bảng    # ◄ một hằng số cho cả hai nơi: kho trong bộ nhớ và việc xóa dòng cũ trong CSDL
                                      # dbo.UserNotifications (services/notification_store.py tự xóa dòng cũ hơn)
NOTIFICATION_DB_POLL_SECONDS = 30     # Chu kỳ phần mềm đang mở hỏi bảng dbo.UserNotifications: thông báo gửi từ máy    # ◄ khác `NOTIFICATION_POLL_SECONDS` ở trên (chu kỳ hỏi Notification Server)
                                      # khác tới chậm nhất sau chừng này giây
# Thông báo về việc cập nhật phần mềm (services/app_notices.py)
UPDATE_NOTICE_DAYS = 7                # Tài khoản đăng nhập trong chừng này ngày sau khi máy cập nhật thì được báo
                                      # "đã cập nhật lên phiên bản mới" (mỗi tài khoản một lần)
UPDATE_PENDING_NOTICE_HOURS = 24      # Bản mới đã tải mà chừng này giờ sau vẫn chưa được cài (vì phần mềm chưa thoát)
                                      # thì nhắc người dùng thoát hẳn phần mềm
```

| Hằng số | Nơi đọc | Đổi giá trị thì |
|---|---|---|
| `NOTIFICATION_KEEP_DAYS` | `NotificationCenter` (bỏ thông báo quá hạn khỏi chuông) và `NotificationStore` (chỉ nạp, và xóa khỏi CSDL, theo hạn này) | Hạn giữ đổi theo ở cả hai nơi. Giảm giá trị thì lần đăng nhập kế tiếp xóa luôn các dòng cũ hơn hạn mới |
| `NOTIFICATION_DB_POLL_SECONDS` | `NotificationStore` | Thông báo do máy khác ghi tới nhanh hơn hoặc chậm hơn; mỗi phần mềm đang mở gửi một truy vấn nhỏ mỗi chu kỳ |
| `UPDATE_NOTICE_DAYS` | `UpdateJournal.applied_update()` trong `src/services/app_notices.py` | Người đăng nhập muộn hơn số ngày này sau khi máy cập nhật thì không còn được báo |
| `UPDATE_PENDING_NOTICE_HOURS` | `App._remind_pending_update()` trong `src/main.py` | Sớm hay muộn hơn mới nhắc người dùng thoát phần mềm để cài bản đã tải |

Chi tiết việc lưu thông báo: [12f_luu_thong_bao.md](12f_luu_thong_bao.md) và [HUONG_DAN_THONG_BAO.md](../HUONG_DAN_THONG_BAO.md), mục 4 và 5.

### Dòng 52–59 — Chu kỳ của phiên đăng nhập: kiểm tra, ghi nhịp, tự nạp lại

```python
# Phiên đăng nhập (services/session_watcher.py, gui/home_sessions.py; xem docs/HUONG_DAN_PHIEN_DANG_NHAP.md)
# ◄ `SessionWatcher` (src/services/session_watcher.py) đọc ba hằng số CHECK, HEARTBEAT, RETRY
SESSION_CHECK_SECONDS = 5             # Chu kỳ phần mềm đang mở hỏi CSDL "phiên của tôi còn dùng được không":
                                      # bị đăng xuất từ xa thì chậm nhất sau chừng này giây là về màn hình đăng nhập
SESSION_HEARTBEAT_SECONDS = 30        # Chu kỳ phần mềm đang mở ghi "tôi đang chạy" (bảng dbo.AuthSessionActivity)
# ◄ `LoginSession.online` (src/gui/home_sessions.py) đọc hằng số này
SESSION_ONLINE_SECONDS = 90           # Có ghi nhịp trong chừng này giây gần đây thì coi là "đang mở phần mềm"
SESSION_RETRY_SECONDS = 30            # Không hỏi được CSDL (mất mạng): thử lại sau chừng này giây, rồi thưa dần
# ◄ `SessionsPanel` (src/gui/home_sessions.py) đọc hằng số này
SESSION_LIST_REFRESH_SECONDS = 20     # Bảng "Phiên đăng nhập" ở trang chủ tự nạp lại sau chừng này giây
# ◄ `App._on_session_invalid()` (src/main.py) đọc hằng số này; đơn vị là MILI GIÂY, năm hằng số trên là giây
SESSION_DIALOG_RETRY_MS = 700         # Bị đăng xuất từ xa lúc đang mở hộp thoại: chờ hộp thoại đóng, thử lại sau chừng này ms
```

Sáu con số này quyết định "đăng xuất từ xa nhanh tới đâu" và "tốn bao nhiêu truy vấn".

| Hằng số | Mặc định | Tăng lên thì | Giảm xuống thì |
|---|---|---|---|
| `SESSION_CHECK_SECONDS` | 5 giây | Người bị đăng xuất từ xa ở lại lâu hơn | Mỗi máy đang mở gửi nhiều truy vấn hơn (5 giây = 12 truy vấn nhẹ mỗi phút mỗi máy) |
| `SESSION_HEARTBEAT_SECONDS` | 30 giây | Ít lệnh ghi hơn; phải tăng `SESSION_ONLINE_SECONDS` theo | Cột "đang mở phần mềm" chính xác hơn, CSDL ghi nhiều hơn |
| `SESSION_ONLINE_SECONDS` | 90 giây | Máy vừa tắt đột ngột còn hiện "đang mở" lâu hơn | Mạng chập chờn làm phiên bị hiện nhầm là "không mở phần mềm" |
| `SESSION_RETRY_SECONDS` | 30 giây | Mất mạng xong, lâu hơn mới kiểm tra lại | Mất mạng thì ghi lỗi vào nhật ký dày hơn |
| `SESSION_LIST_REFRESH_SECONDS` | 20 giây | Bảng ở trang chủ cũ hơn | Trang chủ truy vấn nhiều hơn trong lúc đang mở |
| `SESSION_DIALOG_RETRY_MS` | 700 ms | Đóng hộp thoại xong lâu hơn mới bị đưa ra | Kiểm tra "còn hộp thoại không" dày hơn (rất nhẹ) |

Giữ `SESSION_ONLINE_SECONDS` bằng khoảng ba lần `SESSION_HEARTBEAT_SECONDS`: lỡ hai nhịp liên tiếp vẫn chưa bị coi là đã tắt phần mềm. Hướng dẫn cho người dùng: `docs/HUONG_DAN_PHIEN_DANG_NHAP.md`.

### Dòng 61–81 — `SCHEDULE`: lịch ban đầu của các tác vụ tự động

```python
# Lịch MẶC ĐỊNH của các tác vụ tự động có sẵn (giờ địa phương, định dạng "HH:MM").
# Đây chỉ là giá trị ban đầu: người dùng (Admin) đổi giờ/bật/tắt ở trang "Lập lịch" và thiết lập
# đó được lưu trong data/scheduled_tasks.json. Thêm tác vụ mới: xem schedule_work/builtin_tasks.py.
SCHEDULE = {    # ◄ từ điển này do src/schedule_work/builtin_tasks.py đọc khi khai báo tác vụ
    # Dọn các phiên đăng nhập đã hết hạn/thu hồi quá lâu trong bảng AuthSessions.
    # Mặc định TẮT vì tác vụ này xóa dữ liệu trên CSDL dùng chung: Admin chủ động bật ở trang "Lập lịch"
    # (tài khoản SQL của ứng dụng cần quyền DELETE trên dbo.AuthSessions).
    "SESSION_CLEANUP_ENABLED": False,    # ◄ tắt sẵn vì tác vụ xóa dữ liệu trên CSDL dùng chung
    "SESSION_CLEANUP_TIME": "02:00",    # ◄ 2 giờ sáng, lúc ít người đăng nhập
    # Xóa các thư mục log cũ
    "LOG_CLEANUP_ENABLED": True,    # ◄ bật sẵn: chỉ xóa log cũ trên máy này nên an toàn
    "LOG_CLEANUP_TIME": "00:30",    # ◄ 0 giờ 30
    # Tác vụ "Kiểm tra cập nhật" trên trang Lập lịch. Mặc định TẮT vì phần mềm đã tự tải ngầm định kỳ
    # (UPDATE_CHECK_INTERVAL_MS); chỉ bật khi Admin muốn thêm một giờ kiểm tra cố định.
    "UPDATE_CHECK_ENABLED": False,    # ◄ tắt sẵn để không trùng với việc tải ngầm mỗi 4 giờ
    "UPDATE_CHECK_TIME": "08:00",    # ◄ 8 giờ sáng
    # Gửi email thống kê tài khoản cho quản trị viên (mặc định tắt vì cần nhập người nhận)
    "ACCOUNT_REPORT_TIME": "07:30",    # ◄ chỉ có giờ, không có cờ bật ở đây: tác vụ cần người nhận trước đã
    # Kiểm tra kết nối cơ sở dữ liệu định kỳ (phút) - mặc định tắt
    "DATABASE_HEALTH_INTERVAL_MINUTES": 30,    # ◄ kiểu lặp theo phút, khác các tác vụ trên chạy theo giờ trong ngày
}
```

Sửa các số này không ảnh hưởng tới máy đã lưu lịch riêng. Trang "Lập lịch" ghi lựa chọn của Admin vào `scheduled_tasks.json`, và lựa chọn đó được ưu tiên.

### Dòng 83–107 — `COLOR`: bảng màu (nửa đầu)

```python
# Màu sắc
# ◄ bảng "tên vai trò -> mã màu"; mã dạng #RRGGBB (đỏ, lục, lam viết theo hệ 16), chú thích gốc nêu từng vai trò
COLOR = {
    "PRIMARY_COLOR": "#2c3e50",  # Màu chính
    "SECONDARY_COLOR": "#34495e",  # Màu phụ
    "BACKGROUND_COLOR": "#ecf0f1",  # Màu nền
    "TEXT_COLOR": "#2c3e50",  # Màu chữ
    "BUTTON_COLOR": "#3498db",  # Màu nút
    "DANGER_BUTTON_COLOR": "#e74c3c",  # Màu nút nguy hiểm
    "WARNING_BUTTON_COLOR": "#f1c40f",  # Màu nút cảnh báo
    "INFO_BUTTON_COLOR": "#8e44ad",  # Màu nút thông tin
    "HOVER_COLOR": "#2980b9",  # Màu khi hover
    "ERROR_COLOR": "#e74c3c",  # Màu lỗi
    "SUCCESS_COLOR": "#2ecc71",  # Màu thành công
    "WARNING_COLOR": "#f1c40f",  # Màu cảnh báo
    "INFO_COLOR": "#8e44ad",  # Màu thông tin
    "LIGHT_COLOR": "#ecf0f1",  # Màu sáng
    "DARK_COLOR": "#2c3e50",  # Màu tối
    # ◄ không phải mã màu mà là từ khóa: widget CustomTkinter hiểu là "lấy màu của khung chứa"
    "TRANSPARENT_COLOR": "transparent",  # Trong suốt: từ khóa của CustomTkinter (Tk không hiểu mã 8 chữ số #ffffff00)
    "BORDER_COLOR": "#bdc3c7",  # Màu viền
    "DISABLED_COLOR": "#95a5a6",  # Màu vô hiệu hóa
    "SELECTED_COLOR": "#3498db",  # Màu đã chọn
    "UNSELECTED_COLOR": "#bdc3c7",  # Màu chưa chọn
    "FOCUS_COLOR": "#2980b9",  # Màu khi có focus
    # ◄ nhóm *_BACKGROUND_COLOR: màu nền nhạt đi kèm từng trạng thái
    "ERROR_BACKGROUND_COLOR": "#f8d7da",  # Màu nền
    "SUCCESS_BACKGROUND_COLOR": "#d4edda",  # Màu nền thành công
```

### Dòng 108–130 — `COLOR`: bảng màu (nửa sau)

```python
    # ◄ tiếp nhóm màu nền theo trạng thái
    "WARNING_BACKGROUND_COLOR": "#fff3cd",  # Màu nền cảnh báo
    "INFO_BACKGROUND_COLOR": "#d1c4e9",  # Màu nền thông tin
    "LIGHT_BACKGROUND_COLOR": "#f0f0f0",  # Màu nền sáng
    "DARK_BACKGROUND_COLOR": "#2c3e50",  # Màu nền tối
    "HOVER_BACKGROUND_COLOR": "#ecf0f1",  # Màu nền khi hover
    "SELECTED_BACKGROUND_COLOR": "#3498db",  # Màu nền đã chọn
    "UNSELECTED_BACKGROUND_COLOR": "#bdc3c7",  # Màu nền chưa chọn
    "FOCUS_BACKGROUND_COLOR": "#2980b9",  # Màu nền khi có focus
    "DISABLED_BACKGROUND_COLOR": "#95a5a6",  # Màu nền vô hiệu hóa
    # ◄ nhóm BORDER_*: màu viền theo trạng thái
    "BORDER_LIGHT_COLOR": "#dfe6e9",  # Màu viền sáng
    "BORDER_DARK_COLOR": "#2c3e50",  # Màu viền tối
    "BORDER_HOVER_COLOR": "#3498db",  # Màu viền khi hover
    "BORDER_SELECTED_COLOR": "#2980b9",  # Màu viền đã chọn
    "BORDER_UNSELECTED_COLOR": "#bdc3c7",  # Màu viền chưa chọn
    "BORDER_FOCUS_COLOR": "#2980b9",  # Màu viền khi có focus
    "BORDER_DISABLED_COLOR": "#95a5a6",  # Màu viền vô hiệu hóa
    "BORDER_ERROR_COLOR": "#e74c3c",  # Màu viền lỗi
    "BORDER_SUCCESS_COLOR": "#2ecc71",  # Màu viền thành công
    "BORDER_WARNING_COLOR": "#f1c40f",  # Màu viền cảnh báo
    "BORDER_INFO_COLOR": "#8e44ad",  # Màu viền thông tin
    "BORDER_LIGHT_BACKGROUND_COLOR": "#f0f0f0",  # Màu viền nền sáng
    "BORDER_DARK_BACKGROUND_COLOR": "#2c3e50",  # Màu viền nền tối
}
```

**Phần nào đang được dùng.** Trong `src/`, chỉ sáu khóa được gọi: `DANGER_BUTTON_COLOR`, `WARNING_BUTTON_COLOR`, `ERROR_COLOR`, `SUCCESS_COLOR`, `WARNING_COLOR`, `DISABLED_COLOR` (ở `chat_window.py`, `chat_widgets.py`, `home_window.py`). Các khóa khác là bảng màu dự trữ, đổi giá trị của chúng chưa làm giao diện thay đổi.

**Dùng `TRANSPARENT_COLOR` ở đâu.** Giá trị là từ khóa `"transparent"` của CustomTkinter. Dùng được cho tham số màu của widget CustomTkinter có hỗ trợ từ khóa này, ví dụ `ctk.CTkFrame(parent, fg_color=COLOR["TRANSPARENT_COLOR"])`; widget sẽ lấy màu của khung chứa nó. Widget Tk thuần (`tk.Text`, `tk.Canvas`...) không hiểu từ khóa này và ném `TclError`. Tk cũng không nhận mã màu 8 chữ số kiểu `#ffffff00`, nên đừng đổi lại dạng đó.

Mỗi mã ở đây là một màu duy nhất cho cả hai chế độ. Muốn màu đổi theo sáng/tối thì truyền cặp `(màu_sáng, màu_tối)` như trong `notification_bell.py`.

### Dòng 133–147 — Tên các trang và ba mức quyền

```python
# Các tên của navigation
# ◄ mỗi tên vừa là chữ trên nút, vừa là KHÓA tra trang trong build_nav_items() nên không được trùng nhau
HOME_NAV = "Trang chủ"
CHAT_NAV = "Trò chuyện"
DATABASE_NAV = "Cơ sở dữ liệu"
SCHEDULE_NAV = "Lập lịch"
LOGOUT_NAV = "Đăng xuất"    # ◄ nút đăng xuất, không phải một trang

# Quyền hạn
PERMISSION = {    # ◄ dùng khóa này trong mã thay vì gõ tay chuỗi quyền
    "ADMIN": "Admin",    # ◄ giá trị bên phải phải đúng với chữ lưu trong CSDL (cột Privilege)
    "USER": "User",
    "GUEST": "Guest"
}

LIST_PERMISSION = ["Admin", "User", "Guest"]    # ◄ danh sách để đổ vào ô chọn quyền và để kiểm tra dữ liệu nhập
```

Thêm một mức quyền mới phải sửa cả `PERMISSION` và `LIST_PERMISSION`. `src/services/database_service.py` từ chối quyền không nằm trong `LIST_PERMISSION`. `src/gui/home_window.py` lấy phần tử cuối (`LIST_PERMISSION[-1]`, hiện là `Guest`) làm lựa chọn ban đầu trong ô chọn quyền, nên thứ tự của danh sách cũng có ý nghĩa.

### Dòng 149–169 — `FILE_PATH`: đường dẫn các tệp cấu hình

```python
# Đường dẫn tới các tệp tin
FILE_PATH = {    # ◄ các khóa KHÔNG tính từ cùng một gốc; chú thích gốc nêu gốc của từng nhóm
    # ◄ tệp kiểu cũ; login_gui.py mở nó chỉ để xóa mật khẩu, token còn sót
    "LOGIN_CONFIG": 'src\\config\\login_information.json',
    "UPDATE_CONFIG": "data\\update_information.json",    # ◄ địa chỉ máy chủ cập nhật, main.py đọc lúc khởi động
    # Các đường dẫn dưới tính từ thư mục `data` (xem core.paths.data_path)
    "BACKUP_CONFIG": "backup/scheduler.json",    # ◄ lịch sao lưu của trang Cơ sở dữ liệu
    # Lịch chạy các tác vụ tự động do người dùng thiết lập ở trang "Lập lịch"
    "SCHEDULED_TASKS": "scheduled_tasks.json",    # ◄ ScheduledTaskManager đọc và ghi
    # Thông số kết nối cơ sở dữ liệu của ứng dụng trên máy này, xem services/db_config.py
    # ◄ tên này còn dùng cho bản cấu hình chung cả máy (src/services/db_machine_config.py)
    "DATABASE_CONFIG": "database.json",
    # (Tùy chọn) thông số gửi email trên máy này, xem services/email_service.py
    "EMAIL_CONFIG": "email.json",    # ◄ không bắt buộc phải có tệp này
    # Lựa chọn giao diện của người dùng trên máy này (sáng/tối), xem gui/appearance.py
    "UI_SETTINGS": "ui_settings.json",    # ◄ tệp mà appearance.py ghi
    # Kho khóa bí mật của người dùng trên máy này (mã hóa DPAPI), xem services/secret_store.py
    "SECRETS": "secrets.json",    # ◄ nội dung được mã hóa bằng DPAPI, dịch vụ mã hóa có sẵn của Windows
    # Phiên bản phần mềm đã chạy trên máy này, để báo "đã cập nhật lên phiên bản mới" (services/app_notices.py)
    "UPDATE_JOURNAL": "update_journal.json",    # ◄ `UpdateJournal` đọc và ghi; mỗi người dùng Windows một tệp
    # Tính từ %APPDATA%/<APP_FOLDER_DATA> (xem core.paths.user_data_dir)
    "SCHEDULER_STATE": "scheduler_state.json",    # ◄ bộ lập lịch nhớ lần chạy gần nhất, để biết tác vụ nào bị lỡ giờ
}
```

`"src\\config\\..."` viết hai dấu `\\` vì trong chuỗi Python thường, một dấu `\` mở đầu ký tự đặc biệt. Các đường dẫn dùng `/` cũng chạy đúng trên Windows vì mã đi qua `pathlib`.

### Dòng 171–197 — `IMAGE`: đường dẫn ảnh

```python
# Đường dẫn tới các hình ảnh mặc định
# ◄ tính từ thư mục gốc chứa assets; hàm resource_path() (src/utils/resource.py) đổi sang đường dẫn tuyệt đối
IMAGE = {
    "DEFAULT_IMG": "assets\\images\\default\\not_found_image.png",    # ◄ ảnh thay thế khi một ảnh khác bị thiếu
    "ICO_IMG": "assets\\images\\ico\\ico.ico",    # ◄ biểu tượng cửa sổ và biểu tượng ở khay hệ thống
    "NAVIGATION_LOGO_IMG": "assets\\images\\navigation\\logo_navigation.png",    # ◄ logo ở đầu thanh điều hướng
    # ◄ mỗi trang có một cặp ảnh: LIGHT cho nền sáng, DARK cho nền tối; navigation.py dùng TÊN KHÓA của cặp này
    "HOME_NAVIGATION_LIGHT_IMG": "assets\\images\\navigation\\home_light.png",
    "HOME_NAVIGATION_DARK_IMG": "assets\\images\\navigation\\home_dark.png",
    "CHAT_NAVIGATION_LIGHT_IMG": "assets\\images\\navigation\\chat_light.png",
    "CHAT_NAVIGATION_DARK_IMG": "assets\\images\\navigation\\chat_dark.png",
    "DATABASE_NAVIGATION_LIGHT_IMG": "assets\\images\\navigation\\database_light.png",
    "DATABASE_NAVIGATION_DARK_IMG": "assets\\images\\navigation\\database_dark.png",
    "SCHEDULE_NAVIGATION_LIGHT_IMG": "assets\\images\\navigation\\schedule_light.png",
    "SCHEDULE_NAVIGATION_DARK_IMG": "assets\\images\\navigation\\schedule_dark.png",
    "LOGOUT_LIGHT_IMG": "assets\\images\\navigation\\logout_light.png",
    "LOGOUT_DARK_IMG": "assets\\images\\navigation\\logout_dark.png",
    "LOADING_GIF": "assets\\images\\loading\\loading_gif.gif",    # ◄ ảnh động của màn hình chờ
    # Biểu tượng chuông thông báo ở thanh trên cùng (bản đen cho nền sáng, bản trắng cho nền tối)
    # ◄ cặp ảnh chuông do notification_bell.py nạp
    "NOTIFICATION_LIGHT_IMG": "assets\\images\\navigation\\notification_light.png",
    "NOTIFICATION_DARK_IMG": "assets\\images\\navigation\\notification_dark.png",
    # Ảnh minh họa ở màn hình đăng nhập: bản nền trắng cho giao diện sáng, bản nền tối cho giao diện tối.
    # LOGIN_BACKGROUND_IMG giữ lại cho mã cũ còn dùng tên này (trỏ tới bản sáng).
    "LOGIN_BACKGROUND_IMG": "assets\\images\\background\\background_login_light.jpg",
    "LOGIN_BACKGROUND_LIGHT_IMG": "assets\\images\\background\\background_login_light.jpg",
    "LOGIN_BACKGROUND_DARK_IMG": "assets\\images\\background\\background_login_dark.jpg",
    "GOOGLE_LOGO_IMG": "assets\\images\\login_img\\google_logo.png",    # ◄ logo trên nút đăng nhập Google
    "FACEBOOK_LOGO_IMG": "assets\\images\\login_img\\fb_logo.png",    # ◄ logo trên nút đăng nhập Facebook
}
```

Khi chạy kiểm tra bản mới (`--update-self-test`), `src/main.py` duyệt toàn bộ `IMAGE.values()` để chắc rằng ảnh nào cũng có trong gói. Vì vậy khai báo một ảnh mà quên đặt tệp vào `assets` sẽ bị phát hiện ở bước đó.

### Dòng 199–218 — Google OAuth và cột của bảng tài khoản

```python
# Tệp cấu hình OAuth Google (loại Desktop app), không đưa lên git
# ◄ login_gui.py và home_window.py đọc tệp này khi đăng nhập bằng Google
GOOGLE_CLIENT_SECRET_FILE = "assets\\config\\google_client_secret.json"
# ◄ "scope" là danh sách quyền xin Google: định danh người dùng, địa chỉ email, hồ sơ cơ bản
GOOGLE_OAUTH_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]


# Danh sách các cột DỮ LIỆU của bảng tài khoản ở trang chủ (gui/home_window.py điền giá trị đúng thứ tự này).
# Thêm cột mới thì thêm vào CUỐI danh sách để thứ tự các cột cũ không đổi.
# ◄ thứ tự DỮ LIỆU của một dòng; mã điền giá trị theo đúng thứ tự này
ACCOUNT_TABLE_COLUMN_LIST = [
"ID", "Người dùng", "Tài khoản", "Trạng thái", "Ngày kích hoạt", "Quyền hạn", "Phiên bản xác thực",
"Đăng nhập gần nhất"
]
# Các cột được HIỂN THỊ và thứ tự hiển thị. "ID" và "Phiên bản xác thực" là cột ẩn: vẫn có dữ liệu
# (dùng khi thao tác với tài khoản) nhưng không hiện ra cho người dùng.
# ◄ thứ tự HIỂN THỊ; tên nào không có ở đây là cột ẩn
ACCOUNT_DISPLAY_TABLE_COLUMN_LIST = [
"Người dùng", "Tài khoản", "Trạng thái", "Quyền hạn", "Ngày kích hoạt", "Đăng nhập gần nhất"
]
```

Hai danh sách phải dùng chữ giống hệt nhau. Bảng `Treeview` của Tk tra cột hiển thị theo tên, nên một tên có trong danh sách hiển thị mà không có trong danh sách dữ liệu sẽ gây lỗi khi dựng bảng.

**Tóm tắt luồng chạy**

- Python đọc tệp này một lần, ở lần import đầu tiên; các tệp khác dùng lại giá trị đã đọc.
- `src/main.py` lấy `APP_MUTEX_NAME` để kiểm tra chỉ một bản chạy, rồi đặt tên cửa sổ bằng `APP_NAME_SYSTEM`.
- `src/core/paths.py` ghép `APP_FOLDER_DATA` với `%APPDATA%` thành nơi ghi dữ liệu.
- Khi dựng giao diện, `navigation.py` đọc tên trang, quyền và ảnh; `appearance.py` đọc chế độ mặc định.
- Người dùng đổi lịch hay đổi giao diện thì giá trị được lưu ra tệp JSON, tệp `constants.py` không bị sửa.

**Lưu ý khi sửa tệp này**

- Đổi `APP_NAME_SYSTEM` làm người dùng phải đăng nhập lại; đổi `APP_FOLDER_DATA` làm phần mềm không còn thấy cấu hình đã lưu ở thư mục cũ.
- Sửa xong phải mở lại phần mềm (hoặc đóng gói lại exe) mới có tác dụng.
- Đừng đặt mật khẩu hay khóa bí mật ở đây. Dùng kho bí mật, xem [hướng dẫn khóa bí mật](../HUONG_DAN_KHOA_BI_MAT.md).

---

## `src/gui/navigation.py`

**Vai trò.** Tệp khai báo phần mềm có những trang nào, ai được vào trang nào, và vẽ thanh nút bên trái. `src/main.py` dùng bốn thứ của tệp này: `build_nav_items()` và `build_logout_item()` lấy danh sách lúc khởi động, `NavigationBar` để vẽ thanh, `create_page()` để tạo trang khi người dùng bấm lần đầu. Việc chuyển trang thật sự nằm ở `App.show_nav()` trong `src/main.py`.

Muốn thêm trang, xem hướng dẫn từng bước: [HUONG_DAN_THEM_TRANG_DIEU_HUONG.md](../HUONG_DAN_THEM_TRANG_DIEU_HUONG.md).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `NavItem` | 38–71 | Bản mô tả một mục điều hướng |
| `_load_chat_page()` | 74–77 | Import trang Trò chuyện khi cần |
| `build_nav_items()` | 80–115 | NƠI DUY NHẤT khai báo các trang |
| `build_logout_item()` | 118–126 | Mô tả nút Đăng xuất |
| `PlaceholderPage` | 129–135 | Trang tạm "đang được phát triển" |
| `_accepts_app_context()` | 138–143 | Hỏi xem trang có nhận `app_context` không |
| `create_page()` | 146–159 | Tạo trang từ `NavItem` |
| `NavigationBar` | 162–250 | Thanh nút bên trái |

### Dòng 1–35 — Docstring, import và logger

```python
# ◄ docstring nêu ba bước thêm trang mới
"""
Thanh điều hướng bên trái và DANH SÁCH CÁC TRANG của ứng dụng.

THÊM MỘT TRANG MỚI (xem thêm README mục 3):
  1. Khai báo tên và 2 ảnh icon trong utils/constants.py (ví dụ REPORT_NAV, IMAGE["REPORT_..."]).
  2. Viết lớp giao diện trong thư mục gui/ (nên kế thừa gui.base_page.BasePage).
  3. Thêm một NavItem vào hàm build_nav_items() bên dưới. Không cần sửa main.py.
"""
import inspect    # ◄ đọc danh sách tham số của một hàm lúc đang chạy
import logging    # ◄ ghi log
from dataclasses import dataclass    # ◄ tạo lớp chỉ chứa dữ liệu mà không phải tự viết __init__
# ◄ kiểu dùng để ghi chú tham số; Python không kiểm tra lúc chạy
from typing import Callable, Dict, Optional, Tuple, Type

import customtkinter as ctk    # ◄ bộ widget giao diện, viết tắt là ctk trong cả dự án

from gui.base_page import BasePage    # ◄ lớp cơ sở của mọi trang
from gui.database_window import DatabasePage    # ◄ trang Cơ sở dữ liệu
from gui.dpi import hide_grid_widget, show_grid_widget    # ◄ ẩn/hiện widget mà không bị hiện lại khi đổi DPI
from gui.home_window import HomePage    # ◄ trang Trang chủ
from gui.images import load_ctk_image    # ◄ nạp cặp ảnh sáng/tối
from gui.schedule_window import SchedulePage    # ◄ trang Lập lịch
# ◄ tên trang, quyền và bảng ảnh khai báo ở constants.py
from utils.constants import (
    CHAT_NAV,
    DATABASE_NAV,
    HOME_NAV,
    IMAGE,
    LOGOUT_NAV,
    PERMISSION,
    SCHEDULE_NAV,
)

logger = logging.getLogger(__name__)    # ◄ logger mang tên mô-đun này

# Khai báo type cho lớp Frame (CustomTkinter Frame)
CTkFrameType = ctk.CTkFrame    # ◄ tên gọi tắt dùng trong ghi chú kiểu
```

Các trang import ngay ở đây (`HomePage`, `DatabasePage`, `SchedulePage`) được nạp lúc phần mềm khởi động. Trang Trò chuyện cố ý không có trong danh sách này, xem dòng 74.

### Dòng 38–71 — `NavItem`: bản mô tả một trang

```python
# ◄ decorator tự sinh __init__ từ các trường bên dưới; frozen=True nghĩa là tạo xong không sửa được
@dataclass(frozen=True)
class NavItem:
    # ◄ docstring giải thích từng trường, kèm ví dụ frame_loader
    """
    Cấu trúc dữ liệu cho các mục điều hướng trong ứng dụng
    Attributes:
    - name: Tên hiển thị của mục điều hướng (ví dụ: "Trang chủ", "Trò chuyện", "Cơ sở dữ liệu")
    - icon_light: Tên khóa của ảnh icon chế độ sáng trong IMAGE[...] ở tệp constants.py
    - icon_dark: Tên khóa của ảnh icon chế độ tối trong IMAGE[...] ở tệp constants.py
    - required_permissions: Tuple chứa các quyền được phép truy cập đối với mục này (ví dụ: ("Admin", "User"))
    - frame_class: Lớp frame sẽ được tạo khi người dùng mở mục này lần đầu (lazy loading).
      Nếu chưa có frame, có thể để None -> hiển thị trang "đang được phát triển".
    - frame_loader: (tùy chọn, thay cho frame_class) hàm không tham số trả về lớp frame. Dùng cho
      trang NẶNG để chỉ import khi người dùng mở trang, giúp khởi động nhanh và đỡ tốn bộ nhớ:

          def _load_report_page():
              from gui.report_window import ReportPage    # chỉ import khi cần
              return ReportPage

          NavItem(name=REPORT_NAV, ..., frame_loader=_load_report_page)
    """
    name: str    # ◄ chữ trên nút, đồng thời là khóa tra trang
    icon_light: str    # ◄ TÊN KHÓA trong IMAGE, không phải đường dẫn ảnh
    icon_dark: str    # ◄ như trên, cho nền tối
    required_permissions: Tuple[str, ...]    # ◄ các quyền được vào; "..." nghĩa là bộ dài bao nhiêu cũng được
    frame_class: Optional[Type[CTkFrameType]] = None    # ◄ cách 1: đưa thẳng lớp trang
    frame_loader: Optional[Callable[[], Type[CTkFrameType]]] = None    # ◄ cách 2: đưa hàm trả về lớp trang

    def resolve_frame_class(self) -> Optional[Type[CTkFrameType]]:    # ◄ trả về LỚP, chưa tạo trang
        """Lớp frame của mục này (None nếu mục chưa có giao diện)."""
        # ◄ frame_class được ưu tiên nếu khai báo cả hai
        if self.frame_class is not None:
            return self.frame_class
        if self.frame_loader is not None:
            return self.frame_loader()    # ◄ gọi hàm nạp: tới lúc này trang nặng mới được import
        return None    # ◄ không khai báo gì: create_page() sẽ dùng trang tạm
```

`NavItem` chỉ là dữ liệu. Tách "mô tả trang" khỏi "trang đang mở" giúp phần mềm biết danh sách trang và quyền mà chưa phải tạo giao diện của trang nào.

### Dòng 74–77 — `_load_chat_page()`: import muộn

```python
def _load_chat_page():
    """Trang Trò chuyện (gọi Chatbot qua REST API, xác thực bằng token đăng nhập của app)."""
    # ◄ đặt import trong hàm: chỉ chạy khi hàm được gọi; chú thích pylint để công cụ soát mã không cảnh báo
    from gui.chat_window import ChatPage  # pylint: disable=import-outside-toplevel
    return ChatPage    # ◄ trả về lớp, create_page() sẽ gọi để tạo trang
```

Trang Trò chuyện kéo theo `requests` và client chatbot. Import muộn giúp phần mềm mở nhanh hơn, và người không dùng trang này không tốn bộ nhớ cho nó. Đổi lại, lỗi import chỉ lộ ra khi mở trang. Vì vậy chế độ `--update-self-test` trong `src/main.py` gọi thử mọi `frame_loader`.

### Dòng 80–115 — `build_nav_items()`: danh sách các trang

```python
def build_nav_items() -> Dict[str, NavItem]:
    """
    Khai báo các nút ở mục điều hướng bên trái, khi ấn vào sẽ hiển thị frame tương ứng bên phải.
    Thứ tự khai báo là thứ tự hiển thị; trang đầu tiên người dùng có quyền sẽ được mở sau đăng nhập.
    """
    items = [    # ◄ thứ tự trong danh sách là thứ tự nút từ trên xuống
        # ◄ Trang chủ: chỉ Admin
        NavItem(
            name=HOME_NAV,
            icon_light="HOME_NAVIGATION_LIGHT_IMG",
            icon_dark="HOME_NAVIGATION_DARK_IMG",
            # ◄ dấu phẩy sau phần tử duy nhất là bắt buộc: thiếu nó thì đây là chuỗi, không phải bộ
            required_permissions=(PERMISSION["ADMIN"],),
            frame_class=HomePage,    # ◄ đưa thẳng lớp vì trang đã được import ở đầu tệp
        ),
        # ◄ Trò chuyện: cả ba mức quyền
        NavItem(
            name=CHAT_NAV,
            icon_light="CHAT_NAVIGATION_LIGHT_IMG",
            icon_dark="CHAT_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"], PERMISSION["GUEST"]),
            frame_loader=_load_chat_page,  # chỉ import (requests, client Chatbot) khi mở trang
        ),
        # ◄ Cơ sở dữ liệu: Admin và User
        NavItem(
            name=DATABASE_NAV,
            icon_light="DATABASE_NAVIGATION_LIGHT_IMG",
            icon_dark="DATABASE_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"]),
            frame_class=DatabasePage,
        ),
        # ◄ Lập lịch: chỉ Admin
        NavItem(
            name=SCHEDULE_NAV,
            icon_light="SCHEDULE_NAVIGATION_LIGHT_IMG",
            icon_dark="SCHEDULE_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"],),   # Chỉ Admin được lập lịch tác vụ hệ thống
            frame_class=SchedulePage,
        ),
    ]
    # ◄ đổi thành từ điển tên -> NavItem; từ điển Python giữ nguyên thứ tự thêm vào
    return {item.name: item for item in items}
```

**Trang mở đầu tiên.** Sau khi đăng nhập, `App` mở trang đầu tiên mà người dùng có quyền. Với danh sách hiện tại: Admin vào "Trang chủ", còn User và Guest vào "Trò chuyện".

**Lỗi dấu phẩy.** Nếu viết `required_permissions=(PERMISSION["ADMIN"])`, giá trị là chuỗi `"Admin"`. Phép kiểm tra `permission in "Admin"` khi đó là so chuỗi con: quyền `"Admin"` vẫn đúng, nên lỗi rất khó thấy. Nhưng một quyền rỗng `""` cũng được coi là hợp lệ, và nếu quyền là `None` thì phép kiểm tra ném `TypeError`.

### Dòng 118–126 — `build_logout_item()`: nút Đăng xuất

```python
def build_logout_item() -> NavItem:    # ◄ tách riêng vì đây là hành động, không phải trang
    """Nút đăng xuất ở cuối thanh điều hướng (ai cũng thấy, không có frame)."""
    return NavItem(
        name=LOGOUT_NAV,
        icon_light="LOGOUT_LIGHT_IMG",
        icon_dark="LOGOUT_DARK_IMG",
        # ◄ ai đăng nhập cũng được đăng xuất
        required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"], PERMISSION["GUEST"]),
        frame_class=None,    # ◄ không có trang nào để mở
    )
```

### Dòng 129–135 — `PlaceholderPage`: trang tạm

```python
class PlaceholderPage(BasePage):    # ◄ kế thừa BasePage nên có sẵn on_show, on_hide, cleanup
    """Trang tạm cho mục điều hướng chưa có giao diện."""

    def __init__(self, parent, title: str):
        super().__init__(parent)    # ◄ để lớp cơ sở dựng khung trước rồi mới đặt widget vào
        label = ctk.CTkLabel(self, text=f"{title} đang được phát triển…")    # ◄ ví dụ: "Báo cáo đang được phát triển…"
        # ◄ pack là cách xếp widget nối tiếp; expand + fill="both" cho nhãn chiếm hết trang
        label.pack(expand=True, fill="both", padx=16, pady=16)
```

### Dòng 138–159 — `_accepts_app_context()` và `create_page()`

```python
def _accepts_app_context(frame_class) -> bool:
    """Lớp frame có khai báo tham số `app_context` trong __init__ hay không."""
    try:
        # ◄ lấy danh sách tham số của __init__ rồi xem có tên app_context không
        return "app_context" in inspect.signature(frame_class.__init__).parameters
    except (TypeError, ValueError):    # ◄ lớp viết bằng C có thể không cho đọc tham số
        return False    # ◄ không biết chắc thì coi như không nhận, để không truyền thừa


# ◄ App._ensure_frame() trong main.py gọi ở lần đầu mở trang
def create_page(item: NavItem, parent, database_service, app_context=None) -> CTkFrameType:
    """
    Tạo frame cho mục điều hướng.
    Mọi lớp frame nhận `parent` và `database_service`; lớp nào khai báo thêm `app_context`
    thì được truyền core.context.AppContext (bộ lập lịch, phiên đăng nhập...).
    """
    frame_class = item.resolve_frame_class()    # ◄ tại đây trang nặng được import (nếu dùng frame_loader)
    if frame_class is None:
        # Nếu chưa có UI cho mục này, tạo placeholder nhẹ để tránh lỗi
        return PlaceholderPage(parent, item.name)    # ◄ nút vẫn bấm được, chỉ hiện dòng chữ tạm
    # ◄ hai tham số mà mọi trang đều phải nhận, truyền theo TÊN nên trang phải đặt đúng tên này
    kwargs = {"parent": parent, "database_service": database_service}
    if _accepts_app_context(frame_class):
        # ◄ AppContext: gói các dịch vụ dùng chung (bộ lập lịch, phiên đăng nhập, kho thông báo)
        kwargs["app_context"] = app_context
    return frame_class(**kwargs)    # ◄ dấu ** trải từ điển thành các tham số có tên
```

`_accepts_app_context` chỉ thấy tham số được ghi rõ tên. Trang khai báo `__init__(self, **kwargs)` sẽ không được truyền `app_context`.

`create_page` không bắt lỗi. `App.show_nav()` bắt lỗi thay nó: ghi log, hiện hộp thoại "Không mở được trang" và giữ nguyên trang đang xem. Khung của trang tạo dở vẫn là widget con của cửa sổ (không hiện ra) và không ai hủy nó, nên mỗi lần bấm lại một trang bị lỗi sẽ để thêm một khung như vậy trong bộ nhớ.

### Dòng 162–204 — `NavigationBar.__init__`: dựng thanh bên trái

```python
class NavigationBar(ctk.CTkFrame):
    """
    Thanh navigation bên trái.
    - Tạo icon light/dark cho từng nút
    - Gắn cùng một handler cho mọi nút: on_select(name)
    - Ẩn/hiện nút theo quyền bằng apply_permissions()
    """

    ACTIVE_COLOR = ("gray75", "gray25")    # ◄ cặp (nền sáng, nền tối) của nút đang chọn; CustomTkinter tự lấy màu hợp chế độ

    # ◄ dấu * bắt buộc các tham số sau phải gọi kèm tên, tránh truyền nhầm thứ tự các hàm callback
    def __init__(self, master, *, title: str, items: Dict[str, NavItem], logout_item: NavItem,
                 on_select: Callable[[str], None], on_logout: Callable[[], None],
                 on_appearance_change: Callable[[str], None]):
        # ◄ corner_radius=0: khung vuông góc, áp sát mép cửa sổ
        super().__init__(master, corner_radius=0)
        self.buttons: Dict[str, ctk.CTkButton] = {}    # ◄ tên trang -> nút, để tô màu và ẩn/hiện về sau

        # Logo / tiêu đề
        # ◄ logo dùng chung một ảnh cho cả hai chế độ
        logo_image = self._safe_image(IMAGE["NAVIGATION_LOGO_IMG"], None, (60, 60))
        # ◄ nhãn gồm logo và tên; compound="left" đặt ảnh bên trái chữ
        ctk.CTkLabel(
            self, text=f"  {title}", image=logo_image, compound="left",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).grid(row=0, column=0, padx=20, pady=20)    # ◄ grid xếp widget theo hàng/cột; hàng 0 dành cho logo

        # Dòng bắt đầu cho các nút bấm chuyển sang các tab tương ứng
        row_index = 1    # ◄ hàng 0 đã có logo nên nút bắt đầu từ hàng 1
        for item in items.values():    # ◄ theo đúng thứ tự khai báo trong build_nav_items()
            # ◄ name=item.name chốt tên NGAY LÚC NÀY; thiếu nó thì mọi nút đều mở trang cuối cùng của vòng lặp
            button = self._make_button(item, command=lambda name=item.name: on_select(name))
            # Chưa biết quyền vẫn render; sau login sẽ ẩn/hiện
            button.grid(row=row_index, column=0, sticky="ew")    # ◄ "ew": kéo nút rộng hết chiều ngang của cột
            self.buttons[item.name] = button    # ◄ nhớ nút để set_active() và apply_permissions() dùng
            row_index += 1    # ◄ nút sau xuống hàng kế tiếp

        # Khoảng đệm đẩy các mục còn lại xuống cuối
        self.grid_rowconfigure(row_index, weight=1)    # ◄ hàng trống này nhận toàn bộ chiều cao dư

        # Nút Đăng xuất ở gần đáy (không nằm trong self.buttons: không cần tô sáng/kiểm tra quyền)
        # ◄ on_logout không cần biết tên mục nên truyền thẳng
        self.logout_button = self._make_button(logout_item, command=on_logout)
        self.logout_button.grid(row=row_index + 1, column=0, sticky="ew")    # ◄ nằm dưới khoảng đệm nên luôn ở gần đáy

        # Menu đổi theme
        # ◄ ô chọn chế độ; người dùng chọn xong, CustomTkinter gọi on_appearance_change với chữ vừa chọn
        self.appearance_mode_menu = ctk.CTkOptionMenu(
            self, values=["Dark", "Light", "System"], command=on_appearance_change)
        # ◄ hàng cuối cùng; "s" là bám mép dưới
        self.appearance_mode_menu.grid(row=row_index + 2, column=0, padx=20, pady=20, sticky="s")
```

**Bẫy biến trong vòng lặp.** Hàm `lambda` không chép giá trị của biến bên ngoài mà đọc biến vào lúc chạy. Nếu viết `lambda: on_select(item.name)`, tới khi bấm nút vòng lặp đã xong và `item` là trang cuối. Giá trị mặc định `name=item.name` được tính ngay lúc tạo `lambda`, nên mỗi nút nhớ đúng tên của mình.

Thanh này không tự biết chế độ đang dùng. `App.create_navigation()` gọi `appearance_mode_menu.set(...)` ngay sau khi tạo để ô chọn hiện đúng lựa chọn đã lưu. Ba chữ `Dark/Light/System` viết ở đây phải khớp với `MENU_LABELS` trong `appearance.py`.

### Dòng 206–226 — Nạp ảnh an toàn và tạo nút

```python
    @staticmethod    # ◄ hàm không dùng self, đặt trong lớp cho gọn
    def _safe_image(light: str, dark: Optional[str], size: Tuple[int, int]):
        """Nạp ảnh; ảnh hỏng/thiếu thì bỏ qua thay vì làm sập giao diện."""
        try:
            # ◄ hàm này có nhớ kết quả: cùng ảnh, cùng cỡ thì không đọc lại từ đĩa
            return load_ctk_image(light, dark, size)
        # ◄ ảnh không mở được hoặc sai định dạng
        except (OSError, ValueError) as exc:
            logger.error("Không nạp được ảnh %s: %s", light, exc)
            return None    # ◄ nút vẫn được tạo, chỉ là không có hình

    # ◄ dùng chung cho các nút trang và nút Đăng xuất
    def _make_button(self, item: NavItem, command: Callable[[], None]) -> ctk.CTkButton:
        # Icon tùy chọn theo chế độ tối và sáng
        # ◄ tra đường dẫn từ tên khóa; gõ sai tên khóa sẽ ném KeyError, _safe_image KHÔNG đỡ được
        icon = self._safe_image(IMAGE[item.icon_light], IMAGE[item.icon_dark], (20, 20))
        # ◄ anchor="w" canh trái; nền trong suốt để chỉ nút đang chọn mới có màu nền
        return ctk.CTkButton(
            self,
            corner_radius=0, height=40, border_spacing=10,
            text=item.name, image=icon, anchor="w",
            fg_color="transparent",
            # ◄ các cặp màu xám: gray10 rất tối, gray90 rất sáng
            text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"),
            command=command,    # ◄ việc cần làm khi bấm nút
        )
```

### Dòng 228–250 — Tô sáng, ẩn/hiện theo quyền

```python
    def set_active(self, active: Optional[str]) -> None:    # ◄ App.show_nav() gọi sau mỗi lần đổi trang
        """Tô màu nút đang chọn, các nút khác trong suốt."""
        for name, button in self.buttons.items():
            # ◄ một lượt lặp vừa tô nút mới, vừa bỏ màu của nút cũ
            button.configure(fg_color=self.ACTIVE_COLOR if name == active else "transparent")

    # ◄ can_access là hàm App._user_can_access, nhận tên trang và trả True/False
    def apply_permissions(self, can_access: Callable[[str], bool]) -> Optional[str]:
        """Ẩn/hiện nút theo quyền. Trả về tên mục đầu tiên người dùng được vào (hoặc None)."""
        first_allowed: Optional[str] = None    # ◄ trang sẽ mở ngay sau khi đăng nhập
        for name, button in self.buttons.items():
            if can_access(name):
                # ◄ không làm gì nếu nút chưa từng bị ẩn
                show_grid_widget(button)  # đảm bảo hiển thị (phòng khi đã ẩn trước)
                # ◄ chỉ ghi nhận lần đầu tiên gặp trang được phép
                if first_allowed is None:
                    first_allowed = name
            else:
                # Ẩn nút không đủ quyền. KHÔNG dùng grid_remove(): CustomTkinter sẽ tự hiện lại nút
                # khi cửa sổ sang màn hình có DPI khác (xem gui/dpi.py).
                hide_grid_widget(button)    # ◄ gỡ nút khỏi lưới và nhớ vị trí cũ để hiện lại
        return first_allowed    # ◄ None nghĩa là tài khoản không được vào trang nào

    def hide_all(self) -> None:    # ◄ App.logout() gọi khi đăng xuất
        """Ẩn mọi nút điều hướng (khi đăng xuất)."""
        for button in self.buttons.values():
            hide_grid_widget(button)
```

**Vì sao không dùng `grid_remove()`.** CustomTkinter nhớ lần gọi `grid(...)` gần nhất và gọi lại khi cửa sổ sang màn hình có tỉ lệ khác. Nút ẩn bằng `grid_remove()` vì thế sẽ hiện lại. `hide_grid_widget()` trong `src/gui/dpi.py` dùng `grid_forget()` (xóa cả phần ghi nhớ đó) và tự lưu vị trí vào thuộc tính `_hidden_grid_options`.

**Ẩn nút không phải lớp bảo vệ duy nhất.** `App.show_nav()` kiểm tra lại quyền trước khi mở trang, nên gọi thẳng `show_nav("Lập lịch")` với tài khoản User vẫn bị từ chối.

**Tóm tắt luồng chạy**

- `App.__init__` gọi `build_nav_items()` và `build_logout_item()`, rồi tạo `NavigationBar`. Lúc này chưa trang nào được tạo.
- Đăng nhập xong, `App` gọi `apply_permissions(self._user_can_access)`: nút không đủ quyền bị ẩn, hàm trả về trang đầu tiên được vào.
- `App.show_nav(tên)` kiểm tra quyền, gọi `create_page()` nếu trang chưa có, rồi đặt trang vào hàng 1, cột 1 của cửa sổ.
- `set_active(tên)` tô sáng nút. Lần sau mở lại, trang đã tạo được dùng tiếp.
- Đăng xuất: `App` xóa các trang đã tạo và gọi `hide_all()`.

**Lưu ý khi sửa tệp này**

- Hai trang trùng `name` thì trang khai báo sau đè trang trước, không có cảnh báo.
- `icon_light`, `icon_dark` là tên khóa trong `IMAGE`. Gõ sai khóa làm phần mềm dừng ngay lúc dựng cửa sổ.
- Trang mới phải nhận hai tham số đúng tên `parent` và `database_service`.

---

## `src/gui/appearance.py`

**Vai trò.** Tệp đổi giao diện sáng/tối và nhớ lựa chọn đó cho lần mở sau. `src/main.py` gọi ba hàm: `apply_saved_mode()` ở đầu `App.__init__`, `menu_label()` để ô chọn hiện đúng chữ, và `set_mode()` khi người dùng đổi chế độ. Lựa chọn nằm trong `ui_settings.json` ở thư mục dữ liệu riêng của từng tài khoản Windows. Kiểm thử ở `tests/test_appearance.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng số | 33–36 | Ba chế độ hợp lệ và chữ hiển thị |
| `normalize_mode()` | 39–45 | Đưa mọi giá trị về `dark`, `light` hoặc `system` |
| `menu_label()`, `menu_values()` | 48–55 | Chữ cho ô chọn |
| `settings_path()` | 58–60 | Vị trí tệp lưu |
| `load_mode()` | 63–74 | Đọc lựa chọn, không bao giờ dừng vì tệp hỏng |
| `save_mode()` | 77–95 | Ghi lựa chọn |
| `apply_saved_mode()`, `set_mode()` | 98–111 | Áp dụng lên giao diện |
| `is_dark()` | 114–116 | Đang hiển thị tối hay sáng |

### Dòng 1–36 — Docstring, import và hằng số

```python
# ◄ docstring: tệp lưu ở đâu, cách gọi, cách viết màu theo cặp sáng/tối
"""
Giao diện sáng / tối: áp dụng và GHI NHỚ lựa chọn của người dùng giữa các lần mở phần mềm.

Trước đây phần mềm luôn mở ở giao diện tối, người thích giao diện sáng phải chọn lại mỗi lần. Giờ lựa chọn
được lưu vào %APPDATA%/<APP_FOLDER_DATA>/data/ui_settings.json:

    {"appearance_mode": "light"}

Giá trị lúc mới cài lấy từ DEFAULT_APPEARANCE_MODE trong utils/constants.py.

Cách dùng (main.py đã gọi sẵn, trang mới không cần làm gì):

    mode = appearance.apply_saved_mode()        # lúc khởi động, trước khi tạo cửa sổ đăng nhập
    appearance.set_mode("Light")                # khi người dùng đổi ở cuối thanh điều hướng

Màu trong mã nguồn: widget CustomTkinter nhận cặp (màu cho nền sáng, màu cho nền tối), ví dụ
fg_color=("#f2f2f2", "#2b2b2b"), nên tự đổi theo chế độ mà không cần viết thêm gì. Ảnh thì dùng
gui.images.load_ctk_image(ảnh_sáng, ảnh_tối, kích_thước).
"""
import json    # ◄ đọc và ghi tệp JSON
import logging    # ◄ ghi log
from pathlib import Path    # ◄ kiểu đường dẫn hướng đối tượng
from typing import Optional    # ◄ ghi chú "có thể là None"

import customtkinter as ctk    # ◄ nơi thật sự đổi màu các widget

from core.paths import data_path    # ◄ đổi tên tệp thành đường dẫn đầy đủ trong %APPDATA%
from utils.constants import DEFAULT_APPEARANCE_MODE, FILE_PATH    # ◄ chế độ lúc mới cài và tên tệp lưu
# ◄ ghi ra tệp tạm rồi mới thay tệp chính, mất điện giữa chừng không làm hỏng tệp cũ
from utils.secure_session_store import atomic_write

logger = logging.getLogger(__name__)    # ◄ logger mang tên mô-đun này

MODES = ("dark", "light", "system")    # ◄ các giá trị hợp lệ, cũng là thứ tự trong ô chọn
# Chữ hiển thị trong ô chọn ở cuối thanh điều hướng
MENU_LABELS = {"dark": "Dark", "light": "Light", "system": "System"}    # ◄ giá trị lưu trong tệp -> chữ người dùng thấy
_SETTING_KEY = "appearance_mode"    # ◄ tên khóa trong tệp JSON; dấu _ đầu tên nghĩa là chỉ dùng trong tệp này
```

### Dòng 39–60 — Chuẩn hóa giá trị và tìm nơi lưu

```python
# ◄ value không ghi kiểu vì có thể nhận bất cứ thứ gì đọc từ JSON
def normalize_mode(value, default: str = DEFAULT_APPEARANCE_MODE) -> str:
    """Đưa "Dark"/" LIGHT "/... về một trong ba giá trị dark, light, system (sai thì dùng `default`)."""
    mode = str(value or "").strip().lower()    # ◄ None thành ""; bỏ khoảng trắng và đổi về chữ thường
    if mode in MODES:    # ◄ hợp lệ thì dùng luôn
        return mode
    fallback = str(default or "").strip().lower()    # ◄ giá trị sai: xét tới giá trị mặc định, cũng chuẩn hóa như trên
    return fallback if fallback in MODES else "dark"    # ◄ cả mặc định cũng sai (constants.py bị gõ nhầm) thì chọn tối


def menu_label(mode: str) -> str:    # ◄ chiều ngược lại: từ giá trị lưu sang chữ hiển thị
    """Chữ tương ứng với chế độ trong ô chọn ("dark" -> "Dark")."""
    return MENU_LABELS[normalize_mode(mode)]    # ◄ chuẩn hóa trước nên không bao giờ KeyError


def menu_values() -> list:    # ◄ hiện chưa nơi nào trong src gọi; NavigationBar đang tự ghi danh sách này
    """Danh sách lựa chọn của ô chọn chế độ, theo thứ tự hiển thị."""
    return [MENU_LABELS[mode] for mode in MODES]    # ◄ ["Dark", "Light", "System"]


def settings_path() -> Path:    # ◄ dùng khi nơi gọi không truyền đường dẫn
    """Tệp lưu lựa chọn giao diện của người dùng trên máy này."""
    # ◄ for_write=True: luôn trả vị trí ghi được và tạo sẵn thư mục
    return data_path(FILE_PATH["UI_SETTINGS"], for_write=True)
```

Ví dụ: `normalize_mode(" LIGHT ")` trả `"light"`; `normalize_mode("xanh")` trả `"dark"` vì đó là mặc định hiện tại.

### Dòng 63–74 — `load_mode()`: đọc lựa chọn đã lưu

```python
def load_mode(path: Optional[Path] = None) -> str:    # ◄ path chỉ truyền khi cần tệp khác mặc định, ví dụ lúc kiểm thử
    """Chế độ đã lưu; chưa lưu hoặc tệp hỏng thì trả giá trị mặc định (không ném lỗi)."""
    path = Path(path) if path else settings_path()    # ◄ nhận cả chuỗi lẫn Path
    try:
        # ◄ utf-8-sig đọc được cả tệp có BOM (ba byte đánh dấu mà Notepad có thể thêm vào đầu tệp)
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)    # ◄ JSON sai cú pháp sẽ ném JSONDecodeError, một loại ValueError
    except FileNotFoundError:    # ◄ lần chạy đầu tiên: bình thường, không ghi log
        return normalize_mode(None)    # ◄ None không hợp lệ nên hàm trả giá trị mặc định
    except (OSError, ValueError) as exc:    # ◄ tệp bị khóa, không có quyền đọc, hoặc nội dung hỏng
        logger.warning("Không đọc được lựa chọn giao diện %s: %s", path, exc)    # ◄ để lại dấu vết trong log
        return normalize_mode(None)    # ◄ vẫn mở phần mềm bình thường
    # ◄ tệp có thể chứa JSON hợp lệ nhưng không phải từ điển, ví dụ []; khi đó cũng dùng mặc định
    return normalize_mode(raw.get(_SETTING_KEY) if isinstance(raw, dict) else None)
```

### Dòng 77–95 — `save_mode()`: ghi lựa chọn

```python
# ◄ trả True/False thay vì ném lỗi: không nhớ được màu không đáng để dừng phần mềm
def save_mode(mode: str, path: Optional[Path] = None) -> bool:
    """Lưu lựa chọn. Trả False nếu không ghi được (đã ghi cảnh báo vào log; phần mềm vẫn chạy bình thường)."""
    path = Path(path) if path else settings_path()    # ◄ như load_mode()
    try:    # ◄ try ngoài: bắt lỗi GHI
        try:    # ◄ try trong: lỗi ĐỌC tệp cũ thì bỏ qua
            with open(path, "r", encoding="utf-8-sig") as stream:
                stored = json.load(stream)    # ◄ lấy nội dung cũ để không làm mất các thiết lập khác
        except (OSError, ValueError):
            stored = {}    # ◄ chưa có tệp hoặc tệp hỏng: bắt đầu lại từ đầu
        # ◄ JSON hợp lệ nhưng không phải từ điển thì cũng bỏ
        if not isinstance(stored, dict):
            stored = {}
        # Giữ lại các thiết lập giao diện khác (nếu sau này thêm vào cùng tệp)
        stored[_SETTING_KEY] = normalize_mode(mode)    # ◄ chỉ thay đúng một khóa, chuẩn hóa trước khi lưu
        path.parent.mkdir(parents=True, exist_ok=True)    # ◄ tạo thư mục nếu chưa có
        # ◄ đổi từ điển thành chữ JSON, rồi thành byte UTF-8; ensure_ascii=False giữ nguyên chữ tiếng Việt
        atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
    except OSError as exc:    # ◄ đĩa đầy, không có quyền ghi, tệp bị khóa...
        logger.warning("Không lưu được lựa chọn giao diện vào %s: %s", path, exc)
        return False    # ◄ set_mode() hiện không dùng kết quả này; kiểm thử thì có
    return True    # ◄ đã ghi xong
```

**Ghi nguyên tử.** `atomic_write()` trong `src/utils/secure_session_store.py` ghi ra tệp tạm cùng thư mục, đẩy dữ liệu xuống đĩa, rồi đổi tên đè lên tệp chính. Vì vậy tệp chính luôn là bản cũ đầy đủ hoặc bản mới đầy đủ, không có trạng thái ghi dở.

### Dòng 98–116 — Áp dụng lên giao diện

```python
# ◄ App.__init__ gọi trước khi tạo widget nên cửa sổ không nháy màu
def apply_saved_mode(path: Optional[Path] = None) -> str:
    """Áp dụng chế độ đã lưu (gọi một lần lúc khởi động). Trả về chế độ vừa áp dụng."""
    mode = load_mode(path)    # ◄ đọc tệp hoặc lấy mặc định
    ctk.set_appearance_mode(mode)    # ◄ áp dụng cho toàn phần mềm, không riêng một cửa sổ
    return mode    # ◄ App giữ lại giá trị này để đặt ô chọn


# ◄ App.change_appearance_mode_event() gọi, truyền chữ "Dark", "Light" hoặc "System"
def set_mode(mode: str, *, remember: bool = True, path: Optional[Path] = None) -> str:
    """Đổi chế độ ngay lập tức và (mặc định) ghi nhớ cho lần mở sau. Trả về chế độ đã chuẩn hóa."""
    mode = normalize_mode(mode)    # ◄ "Light" thành "light"
    ctk.set_appearance_mode(mode)    # ◄ mọi widget CustomTkinter đang mở đổi màu ngay
    if remember:    # ◄ remember=False: chỉ đổi cho lần chạy này
        save_mode(mode, path)    # ◄ ghi thất bại thì màu vẫn đã đổi, chỉ là không được nhớ
    return mode


def is_dark() -> bool:    # ◄ hiện chưa nơi nào trong src gọi, để sẵn cho trang mới
    """Giao diện đang hiển thị là tối hay sáng (đã tính cả chế độ "system")."""
    # ◄ CustomTkinter trả "Dark" hoặc "Light", kể cả khi đang chọn "system"
    return str(ctk.get_appearance_mode()).lower() == "dark"
```

**Tóm tắt luồng chạy**

- Mở phần mềm: `App.__init__` gọi `apply_saved_mode()`, hàm này đọc tệp qua `load_mode()` rồi đổi màu.
- `App.create_navigation()` đặt chữ trong ô chọn bằng `menu_label()`.
- Người dùng chọn "Light": CustomTkinter gọi `change_appearance_mode_event("Light")`, hàm này gọi `set_mode()`.
- `set_mode()` đổi màu trước, sau đó `save_mode()` ghi `{"appearance_mode": "light"}`.

**Lưu ý khi sửa tệp này**

- Thêm thiết lập giao diện khác (ví dụ cỡ chữ) thì có thể lưu chung tệp JSON với một khóa mới. `save_mode()` giữ nguyên các khóa lạ.
- Widget Tk thuần (như `tk.Text` trong bảng thông báo) không tự đổi màu theo chế độ. Phải tự đặt lại màu, xem `_apply_style()` trong `notification_bell.py`.

---

## `src/gui/top_bar.py`

**Vai trò.** Tệp vẽ thanh nằm trên mọi trang: bên trái là tên trang, bên phải là tài khoản đang đăng nhập và chuông. `App.__init__` trong `src/main.py` tạo thanh đúng một lần và đặt ở hàng 0, cột 1 của cửa sổ. Sau đó `App` chỉ gọi ba hàm `set_title()`, `set_user()` và `close_popups()`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `BAR_HEIGHT` | 22 | Chiều cao thanh |
| `TopBar.__init__` | 28–47 | Đặt ba phần: tên trang, tài khoản, chuông |
| `set_title()` | 49–51 | Đổi tên trang |
| `set_user()` | 53–60 | Hiện hoặc ẩn tài khoản |
| `close_popups()` | 62–64 | Đóng bảng thông báo |

### Dòng 1–22 — Docstring, import và chiều cao

```python
# ◄ docstring có hình vẽ bố cục của thanh
"""
Thanh trên cùng của cửa sổ chính, nằm phía trên mọi trang:

    ┌───────────────────────────────────────────────────────────────────────┐
    │ Trang chủ                              quan@example.com · Admin   🔔 3 │
    └───────────────────────────────────────────────────────────────────────┘

- Bên trái: tên trang đang mở.
- Bên phải: tài khoản đang đăng nhập (email + quyền) và chuông thông báo.

Thanh này thuộc về cửa sổ chính (main.py tạo một lần), không thuộc trang nào, nên tài khoản quyền gì,
đang ở trang nào cũng thấy chuông. Trang mới KHÔNG cần làm gì để có thanh này.
"""
from typing import Callable, Optional    # ◄ kiểu dùng để ghi chú tham số

import customtkinter as ctk    # ◄ bộ widget giao diện

from gui.dpi import hide_grid_widget, show_grid_widget    # ◄ ẩn/hiện nhãn tài khoản an toàn khi đổi DPI
from gui.notification_bell import NotificationBell    # ◄ nút chuông, giải thích ở phần sau của tài liệu này
from services.notification_service import Notification, NotificationCenter    # ◄ kiểu của một thông báo và của kho thông báo

# ◄ CustomTkinter nhân số này với tỉ lệ màn hình, ví dụ ở 175% thành khoảng 80 điểm ảnh
BAR_HEIGHT = 46     # Chiều cao ở tỉ lệ 100%
```

### Dòng 25–47 — `TopBar.__init__`: bố cục thanh

```python
class TopBar(ctk.CTkFrame):
    """Thanh tiêu đề trang + tài khoản đang đăng nhập + chuông thông báo."""

    # ◄ center là kho thông báo do App tạo; on_new_notification là App._on_new_notification
    def __init__(self, master, center: NotificationCenter, *,
                 on_new_notification: Optional[Callable[[Notification], None]] = None):
        # ◄ nền trong suốt để hòa với màu cửa sổ
        super().__init__(master, corner_radius=0, height=BAR_HEIGHT, fg_color="transparent")
        # ◄ mặc định khung co theo widget con; tắt đi để giữ chiều cao
        self.grid_propagate(False)              # Giữ chiều cao cố định dù chữ dài/ngắn
        self.grid_columnconfigure(0, weight=1)    # ◄ cột 0 (tên trang) nhận phần rộng dư, đẩy các cột kia sang phải
        self.grid_rowconfigure(0, weight=1)    # ◄ hàng duy nhất cao hết thanh nên nội dung nằm giữa theo chiều dọc

        # ◄ để trống lúc đầu; App.show_nav() điền tên trang
        self.title_label = ctk.CTkLabel(self, text="", anchor="w", font=ctk.CTkFont(size=17, weight="bold"))
        self.title_label.grid(row=0, column=0, sticky="w", padx=(14, 8))    # ◄ padx=(trái, phải)

        # "Thẻ" tài khoản: chỉ hiện sau khi đăng nhập
        # ◄ corner_radius=13 bằng nửa chiều cao 26 nên hai đầu bo tròn
        self.user_label = ctk.CTkLabel(self, text="", corner_radius=13, height=26,
                                       fg_color=("gray82", "gray24"), text_color=("gray10", "gray92"),
                                       font=ctk.CTkFont(size=12))
        self.user_label.grid(row=0, column=1, padx=(0, 6), ipadx=6)    # ◄ ipadx là đệm BÊN TRONG nhãn
        hide_grid_widget(self.user_label)    # ◄ chưa ai đăng nhập nên ẩn; vị trí được nhớ lại để hiện sau

        # ◄ panel_host=master: bảng nổi trên CỬA SỔ CHÍNH; đặt trong thanh cao 46 thì bảng 480 sẽ bị cắt
        self.bell = NotificationBell(self, center, panel_host=master, panel_offset=BAR_HEIGHT + 4,
                                     on_new=on_new_notification)
        self.bell.grid(row=0, column=2, padx=(0, 10))    # ◄ cột ngoài cùng bên phải
```

`panel_offset=BAR_HEIGHT + 4` đặt mép trên của bảng thấp hơn thanh 4 điểm, để bảng không che chuông.

### Dòng 49–64 — Ba hàm mà `App` gọi

```python
    def set_title(self, title: str) -> None:    # ◄ App.show_nav() gọi với tên trang; khi đăng xuất gọi với chuỗi rỗng
        """Đổi tên trang hiển thị bên trái."""
        self.title_label.configure(text=title or "")    # ◄ None được đổi thành chuỗi rỗng

    # ◄ gọi sau khi đăng nhập, và gọi với None khi đăng xuất
    def set_user(self, email: Optional[str], permission: Optional[str] = None) -> None:
        """Hiện tài khoản đang đăng nhập; email rỗng/None (đã đăng xuất) thì ẩn."""
        # ◄ None hoặc chuỗi rỗng đều nghĩa là không có ai đăng nhập
        if not email:
            self.user_label.configure(text="")    # ◄ xóa chữ cũ để địa chỉ người trước không còn trong widget
            hide_grid_widget(self.user_label)    # ◄ gỡ nhãn khỏi lưới
            return    # ◄ xong việc, không chạy phần hiện nhãn
        # ◄ có quyền thì ghi "email  ·  quyền", không có thì chỉ ghi email
        self.user_label.configure(text=f"{email}  ·  {permission}" if permission else str(email))
        show_grid_widget(self.user_label)    # ◄ đặt nhãn lại đúng vị trí đã nhớ

    def close_popups(self) -> None:    # ◄ App gọi khi đổi trang, đăng xuất và thu cửa sổ xuống khay
        """Đóng bảng thông báo đang mở (gọi khi đổi trang, đăng xuất, thu cửa sổ xuống khay)."""
        self.bell.close_panel()    # ◄ không làm gì nếu bảng đang đóng
```

**Tóm tắt luồng chạy**

- `App.__init__` tạo `TopBar`; nhãn tài khoản ẩn, chuông bắt đầu nghe kho thông báo.
- Đăng nhập xong: `App` gọi `set_user(email, quyền)`, nhãn hiện ra.
- Mỗi lần đổi trang: `App.show_nav()` gọi `set_title(tên)` và `close_popups()`.
- Đăng xuất: `App` xóa kho thông báo, rồi gọi `close_popups()`, `set_user(None)`, `set_title("")`.

**Lưu ý khi sửa tệp này**

- Thêm nút mới thì dùng cột mới và chuyển chuông sang cột sau cùng. Không đặt `weight` cho các cột này, nếu không chúng sẽ giãn ra.
- Đổi `BAR_HEIGHT` thì vị trí bảng thông báo tự đổi theo. Nút chuông cao 36 trong khung cao 38, nên đừng đặt thanh thấp hơn mức đó.

---

## `src/gui/notification_bell.py`

**Vai trò.** Tệp gồm hai widget. `NotificationBell` là nút chuông kèm huy hiệu đỏ ghi số chưa đọc. `NotificationPanel` là bảng danh sách mở ra khi bấm chuông. Cả hai chỉ đọc kho `NotificationCenter` của `src/services/notification_service.py`; việc duy nhất chúng ghi ngược lại là "đã đọc".

Kho có thể bị thay đổi từ luồng nền (bộ lập lịch, nguồn lấy từ máy chủ). Tk chỉ cho luồng giao diện chạm vào widget, nên chuông chuyển mọi sự kiện về luồng đó qua `UiDispatcher` (`src/core/ui_dispatcher.py`).

`TopBar` tạo chuông. Hướng dẫn gửi thông báo từ trang của bạn và nối máy chủ: [HUONG_DAN_THONG_BAO.md](../HUONG_DAN_THONG_BAO.md). Kiểm thử ở `tests/test_gui_notifications.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng số | 40–67 | Kích thước, màu, chữ trạng thái |
| `format_when()` | 70–84 | Thời điểm dạng "5 phút trước" |
| `badge_text()` | 87–91 | Chữ trên huy hiệu |
| `NotificationPanel` | 94–258 | Bảng danh sách |
| – `_apply_style()` | 148–172 | Phông và màu theo DPI, theo chế độ |
| – `render()` | 193–235 | Vẽ lại danh sách |
| `NotificationBell` | 261–424 | Nút chuông, huy hiệu, mở/đóng bảng |
| – `_on_center_event()`, `_handle_event()` | 327–342 | Nhận sự kiện từ kho |
| – `open_panel()`, `close_panel()` | 373–393 | Mở/đóng bảng |
| – `destroy()` | 411–424 | Ngừng nghe và dọn dẹp |

### Dòng 1–38 — Docstring và import

```python
# ◄ docstring nêu bốn quyết định thiết kế của tệp
"""
Chuông thông báo: nút có số chưa đọc và bảng danh sách thông báo nổi ngay trong cửa sổ chính.

    bell = NotificationBell(top_bar, center, panel_host=app)

- `center` là services.notification_service.NotificationCenter (kho thông báo dùng chung). Chuông chỉ ĐỌC
  kho; thông báo đến từ đâu (trang trong phần mềm tự báo, hay máy chủ Notification Server) chuông không
  cần biết.
- Kho gọi lại từ luồng nền, nên mọi thay đổi được chuyển về luồng giao diện qua UiDispatcher rồi mới vẽ.
- Bảng thông báo là một khung đặt đè lên trang (place + lift), không phải cửa sổ riêng: không tranh tiêu
  điểm bàn phím, co giãn theo DPI cùng cửa sổ chính và tự đóng khi bấm ra ngoài hoặc nhấn Esc.
- Danh sách vẽ trong MỘT ô văn bản (tk.Text) bằng các thẻ định dạng: mở tức thì dù có vài trăm thông báo
  (mỗi thông báo một cụm widget riêng thì mở bảng mất cả giây).
"""
import logging    # ◄ ghi log
import tkinter    # ◄ cần tkinter.Text; CustomTkinter không có ô văn bản nhẹ tương đương
from datetime import datetime, timedelta    # ◄ tính "bao lâu trước"
from tkinter import TclError    # ◄ lỗi Tk ném ra, thường gặp khi widget đã bị hủy
from typing import Callable, Dict, List, Optional, Tuple    # ◄ kiểu dùng để ghi chú

import customtkinter as ctk    # ◄ bộ widget giao diện

from core.ui_dispatcher import get_dispatcher    # ◄ lấy hàng đợi chuyển việc về luồng giao diện
from gui.dpi import get_scaling    # ◄ hỏi tỉ lệ DPI hiện tại, ví dụ 1.75
from gui.images import load_ctk_image    # ◄ nạp cặp ảnh chuông sáng/tối
# ◄ tên sự kiện, năm trạng thái kết nối, và hai lớp dữ liệu của kho thông báo
from services.notification_service import (
    EVENT_ADDED,
    STATUS_CONNECTING,
    STATUS_ERROR,
    STATUS_OFF,
    STATUS_POLLING,
    STATUS_REALTIME,
    Notification,
    NotificationCenter,
)
from utils.constants import IMAGE    # ◄ đường dẫn ảnh

logger = logging.getLogger(__name__)    # ◄ logger mang tên mô-đun này
```

### Dòng 40–67 — Kích thước, màu và chữ trạng thái

```python
# ◄ bốn số điều khiển kích thước bảng, số mục mỗi lượt và ngưỡng của huy hiệu
PANEL_WIDTH = 400           # Kích thước bảng ở tỉ lệ 100%
PANEL_HEIGHT = 480
PAGE_SIZE = 50              # Số thông báo vẽ mỗi lượt; bấm "Hiện thêm" để xem các thông báo cũ hơn
MAX_BADGE = 99              # Quá số này thì huy hiệu ghi "99+"

# Màu theo cặp (giao diện sáng, giao diện tối)
# ◄ mỗi hằng là cặp (sáng, tối): nền bảng, viền, chữ chưa đọc, chữ đã đọc, chữ phụ, nền khi rê chuột, chữ liên kết
PANEL_COLOR = ("#ffffff", "#2b2b2b")
PANEL_BORDER = ("#c9c9c9", "#4a4a4a")
TEXT_COLOR = ("#1f1f1f", "#ececec")
READ_COLOR = ("#5c5c5c", "#a8a8a8")
META_COLOR = ("#7a7a7a", "#909090")
HOVER_COLOR = ("#eef3f9", "#383838")
LINK_COLOR = ("#1a6fd4", "#6cb0ff")
BADGE_COLOR = "#e5484d"    # ◄ một màu đỏ cho cả hai chế độ
# ◄ màu dấu tròn theo mức độ; đủ năm mức trong SEVERITIES của notification_service.py
SEVERITY_COLORS: Dict[str, Tuple[str, str]] = {
    "info": ("#2f7fe0", "#66aaff"),
    "success": ("#1f9d55", "#4cd08a"),
    "warning": ("#c77700", "#f5b83d"),
    "error": ("#d43d3d", "#ff7b7b"),
    "critical": ("#b3261e", "#ff6b6b"),
}
# ◄ trạng thái kết nối -> câu hiện dưới tiêu đề bảng
STATUS_TEXT = {
    STATUS_OFF: "Thông báo trong phần mềm (chưa nối máy chủ thông báo)",
    STATUS_CONNECTING: "Đang kết nối máy chủ thông báo…",
    STATUS_REALTIME: "Đã nối máy chủ thông báo - nhận tức thời",
    STATUS_POLLING: "Đã nối máy chủ thông báo - tự hỏi định kỳ",
    STATUS_ERROR: "Chưa lấy được thông báo từ máy chủ",
}
```

Kho luôn đổi mức độ lạ thành `"info"`, nên việc tra màu theo mức độ không gặp khóa thiếu. Thêm mức độ mới thì phải sửa cả `SEVERITIES` lẫn `SEVERITY_COLORS`.

### Dòng 70–91 — Hai hàm định dạng chữ

```python
# ◄ tham số now để kiểm thử đặt được giờ cố định
def format_when(moment: Optional[datetime], now: Optional[datetime] = None) -> str:
    """Thời điểm dạng dễ đọc: "Vừa xong", "5 phút trước", "Hôm qua 08:30", "03/01/2026 14:05"."""
    # ◄ thông báo không kèm thời điểm thì để trống
    if moment is None:
        return ""
    now = now or datetime.now()    # ◄ dùng giờ máy khi không truyền now
    seconds = (now - moment).total_seconds()    # ◄ có thể âm nếu thời điểm nằm ở tương lai
    # ◄ dưới một phút, gồm cả số âm
    if seconds < 60:
        return "Vừa xong"           # Kể cả khi đồng hồ hai máy lệch nhau làm thời điểm nằm ở tương lai gần
    # ◄ dưới một giờ; // là chia lấy phần nguyên
    if seconds < 3600:
        return f"{int(seconds // 60)} phút trước"
    # ◄ cùng ngày: ghi số giờ
    if moment.date() == now.date():
        return f"{int(seconds // 3600)} giờ trước"
    # ◄ đúng ngày hôm qua theo lịch, không phải "24 giờ trước"
    if moment.date() == (now - timedelta(days=1)).date():
        return f"Hôm qua {moment:%H:%M}"
    # ◄ cũ hơn: ghi đủ ngày giờ, ví dụ 03/01/2026 14:05
    return f"{moment:%d/%m/%Y %H:%M}"


def badge_text(count: int) -> str:    # ◄ tách thành hàm riêng để kiểm thử không cần giao diện
    """Chữ trên huy hiệu: "" khi không có thông báo chưa đọc, "99+" khi quá nhiều."""
    # ◄ chuỗi rỗng là tín hiệu để ẩn huy hiệu
    if count <= 0:
        return ""
    return str(count) if count <= MAX_BADGE else f"{MAX_BADGE}+"    # ◄ 99 vẫn hiện "99"; từ 100 trở lên hiện "99+"
```

Bảng chỉ tính lại chữ "5 phút trước" khi vẽ lại. Nếu để bảng mở mà không có thông báo mới, chữ này đứng yên.

### Dòng 94–135 — `NotificationPanel.__init__`: dựng bảng

```python
class NotificationPanel(ctk.CTkFrame):    # ◄ kế thừa khung CustomTkinter
    """Bảng danh sách thông báo (khung nổi). Tạo một lần, ẩn/hiện bằng place()."""

    # ◄ on_close do chuông truyền vào, là NotificationBell.close_panel
    def __init__(self, master, center: NotificationCenter, *, on_close: Callable[[], None]):
        # ◄ kích thước, góc bo, nền và viền của bảng
        super().__init__(master, width=PANEL_WIDTH, height=PANEL_HEIGHT, corner_radius=10,
                         fg_color=PANEL_COLOR, border_width=1, border_color=PANEL_BORDER)
        self._center = center    # ◄ kho thông báo, chỉ đọc
        self._limit = PAGE_SIZE    # ◄ số mục đang cho hiện, tăng khi bấm "Hiện thêm"
        self._items: List[Notification] = []    # ◄ các mục đã vẽ ở lần gần nhất
        self._hover_tag: Optional[str] = None    # ◄ tên thẻ của mục đang được tô nền
        # Giữ đúng kích thước đã khai báo, không co theo nội dung
        self.grid_propagate(False)    # ◄ tắt việc khung tự co theo nội dung
        self.grid_columnconfigure(0, weight=1)    # ◄ ô danh sách chiếm hết chiều ngang, thanh cuộn chỉ vừa đủ rộng
        self.grid_rowconfigure(2, weight=1)    # ◄ hàng 2 (danh sách) nhận chiều cao dư

        # ◄ khung con chứa tiêu đề và hai nút
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 0))
        header.grid_columnconfigure(0, weight=1)    # ◄ tiêu đề giãn ra, đẩy hai nút sang phải
        # ◄ chữ tiêu đề của bảng
        ctk.CTkLabel(header, text="Thông báo", anchor="w",
                     font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, sticky="w")
        # ◄ bấm nút là gọi thẳng kho; kho phát sự kiện, chuông nhận rồi vẽ lại bảng
        self.read_all_button = ctk.CTkButton(
            header, text="Đánh dấu đã đọc tất cả", width=150, height=26,
            fg_color="transparent", border_width=1, text_color=("gray10", "gray90"),
            hover_color=("gray85", "gray30"), command=self._center.mark_all_read)
        self.read_all_button.grid(row=0, column=1, padx=(8, 4))
        # ◄ nút đóng bảng
        ctk.CTkButton(header, text="✕", width=28, height=26, fg_color="transparent",
                      text_color=("gray10", "gray90"), hover_color=("gray85", "gray30"),
                      command=on_close).grid(row=0, column=2)

        # ◄ dòng trạng thái máy chủ; wraplength cho chữ dài tự xuống dòng
        self.status_label = ctk.CTkLabel(self, text="", anchor="w", font=ctk.CTkFont(size=11),
                                         text_color=META_COLOR, wraplength=PANEL_WIDTH - 30, justify="left")
        self.status_label.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(2, 4))

        # Ô văn bản thuần Tk: cỡ chữ và màu tự đặt theo DPI / chế độ sáng tối (xem _apply_style)
        # ◄ state="disabled": người dùng không gõ được; takefocus=0: phím Tab bỏ qua ô này
        self.text = tkinter.Text(self, wrap="word", borderwidth=0, highlightthickness=0, cursor="arrow",
                                 takefocus=0, state="disabled", padx=10, pady=4, spacing1=0, spacing3=0)
        self.text.grid(row=2, column=0, sticky="nsew", padx=(6, 0), pady=(0, 8))    # ◄ "nsew": kéo giãn theo cả bốn phía
        self.scrollbar = ctk.CTkScrollbar(self, command=self.text.yview)    # ◄ kéo thanh cuộn thì ô văn bản cuộn theo
        self.scrollbar.grid(row=2, column=1, sticky="ns", padx=(0, 4), pady=(0, 8))
        # ◄ chiều ngược lại: cuộn ô văn bản thì thanh cuộn chạy theo
        self.text.configure(yscrollcommand=self.scrollbar.set)
        self.text.bind("<Leave>", lambda _event: self._set_hover(None))    # ◄ chuột rời danh sách thì bỏ tô nền
        self._apply_style()    # ◄ đặt phông và màu lần đầu
```

**Vì sao vẽ bằng một ô văn bản.** Tạo vài widget cho mỗi thông báo thì 200 thông báo thành hàng trăm widget và mở bảng rất chậm. `tk.Text` cho phép gắn "thẻ" (tag) lên từng đoạn chữ; mỗi thẻ mang phông, màu và cả sự kiện chuột riêng. Cả danh sách vì thế chỉ là một widget.

### Dòng 137–146 — Chọn màu và phông

```python
    # ------------------------------------------------------------ định dạng
    def _color(self, pair: Tuple[str, str]) -> str:    # ◄ tk.Text không hiểu cặp màu, nên phải tự chọn một trong hai
        """Chọn màu theo chế độ sáng/tối đang hiển thị."""
        # ◄ phần tử 1 là màu cho nền tối, phần tử 0 cho nền sáng
        return pair[1] if str(ctk.get_appearance_mode()).lower() == "dark" else pair[0]

    def _font(self, pixels: float, weight: str = "normal") -> tuple:    # ◄ pixels là cỡ ở tỉ lệ 100%
        """Phông chữ theo ĐIỂM ẢNH (cỡ âm) để khớp tỉ lệ DPI của màn hình đang chứa cửa sổ."""
        # ◄ dùng cùng phông với CustomTkinter; không đọc được thì dùng Segoe UI
        family = ctk.ThemeManager.theme.get("CTkFont", {}).get("family", "Segoe UI")
        # ◄ số âm: Tk hiểu là điểm ảnh, không phải point; max(9, ...) giữ chữ không quá nhỏ
        size = -max(9, round(pixels * get_scaling(self)))
        # ◄ Tk nhận phông dạng bộ (tên, cỡ) hoặc (tên, cỡ, kiểu đậm)
        return (family, size) if weight == "normal" else (family, size, weight)
```

### Dòng 148–172 — `_apply_style()`: đặt phông và màu cho các thẻ

```python
    def _apply_style(self) -> None:
        """Đặt lại phông chữ và màu của ô văn bản theo DPI và chế độ sáng/tối hiện tại."""
        scaling = get_scaling(self)    # ◄ ví dụ 1.0 ở màn hình 100%
        indent = round(20 * scaling)    # ◄ lề trái của nội dung, để chữ thẳng hàng sau dấu tròn
        # ◄ màu bôi đen trùng màu rê chuột, để lỡ kéo chuột cũng không thấy vệt xanh
        self.text.configure(background=self._color(PANEL_COLOR), foreground=self._color(TEXT_COLOR),
                            font=self._font(13), selectbackground=self._color(HOVER_COLOR),
                            selectforeground=self._color(TEXT_COLOR), inactiveselectbackground=self._color(HOVER_COLOR))
        # ◄ tiêu đề chưa đọc: đậm; lmargin2 là lề từ dòng thứ hai trở đi khi chữ xuống dòng
        self.text.tag_configure("title_unread", font=self._font(13.5, "bold"), foreground=self._color(TEXT_COLOR),
                                lmargin2=indent)
        # ◄ tiêu đề đã đọc: chữ thường, màu nhạt hơn
        self.text.tag_configure("title_read", font=self._font(13.5), foreground=self._color(READ_COLOR),
                                lmargin2=indent)
        # ◄ nội dung; lmargin1 là lề của dòng đầu, spacing1 là khoảng trống phía trên
        self.text.tag_configure("body", font=self._font(12.5), foreground=self._color(READ_COLOR),
                                lmargin1=indent, lmargin2=indent, spacing1=round(2 * scaling))
        # ◄ dòng thời gian
        self.text.tag_configure("meta", font=self._font(11), foreground=self._color(META_COLOR),
                                lmargin1=indent, lmargin2=indent, spacing1=round(2 * scaling))
        self.text.tag_configure("gap", font=self._font(5))    # ◄ dòng trống cỡ chữ 5, làm khoảng cách giữa hai thông báo
        self.text.tag_configure("dot_read", foreground=self._color(META_COLOR))    # ◄ dấu tròn rỗng của thông báo đã đọc
        # ◄ câu "Chưa có thông báo nào.", canh giữa và cách đỉnh 60 điểm
        self.text.tag_configure("empty", font=self._font(13), foreground=self._color(META_COLOR),
                                justify="center", spacing1=round(60 * scaling))
        # ◄ dòng "Hiện thêm..." có màu như liên kết
        self.text.tag_configure("more", font=self._font(12.5), foreground=self._color(LINK_COLOR),
                                justify="center", spacing1=round(4 * scaling), spacing3=round(8 * scaling))
        self.text.tag_configure("hover", background=self._color(HOVER_COLOR))    # ◄ nền của mục đang rê chuột
        # ◄ tạo năm thẻ dot_info, dot_success... cho dấu tròn theo mức độ
        for severity, pair in SEVERITY_COLORS.items():
            self.text.tag_configure(f"dot_{severity}", foreground=self._color(pair))
        self.text.tag_raise("hover")    # ◄ đưa thẻ hover lên trên cùng để nền của nó thắng các thẻ khác
```

### Dòng 174–184 — Nghe thay đổi DPI và chế độ sáng/tối

```python
    # ◄ ghi đè hàm nội bộ của CustomTkinter; *args, **kwargs chuyển nguyên tham số cho lớp cha
    def _set_scaling(self, *args, **kwargs):
        """CustomTkinter gọi khi cửa sổ đổi tỉ lệ DPI: đặt lại cỡ chữ của ô văn bản."""
        super()._set_scaling(*args, **kwargs)    # ◄ phần khung vẫn do lớp cha co giãn
        # ◄ lớp cha có thể gọi hàm này trước khi __init__ tạo xong ô văn bản
        if hasattr(self, "text"):
            self._apply_style()

    # ◄ cùng cách làm, cho việc đổi sáng/tối
    def _set_appearance_mode(self, mode_string):
        """CustomTkinter gọi khi đổi chế độ sáng/tối: đặt lại màu của ô văn bản."""
        super()._set_appearance_mode(mode_string)    # ◄ lớp cha đổi màu khung
        # ◄ như trên
        if hasattr(self, "text"):
            self._apply_style()
```

Hai hàm này là phần "tự làm" thay cho CustomTkinter, vì `tk.Text` không thuộc thư viện đó. Tên bắt đầu bằng `_` nghĩa là hàm nội bộ. Nâng phiên bản CustomTkinter thì nên chạy lại `tests/test_gui_notifications.py`.

### Dòng 186–214 — `reset_view()` và phần đầu của `render()`

```python
    # ------------------------------------------------------------ vẽ danh sách
    def reset_view(self) -> None:    # ◄ open_panel() gọi mỗi lần mở
        """Về đầu danh sách và chỉ hiện lượt đầu tiên (gọi mỗi lần mở bảng)."""
        self._limit = PAGE_SIZE    # ◄ bỏ các lượt "Hiện thêm" của lần mở trước
        self.render()    # ◄ vẽ lại danh sách
        self.text.yview_moveto(0.0)    # ◄ cuộn lên đầu, 0.0 là 0%

    def render(self) -> None:    # ◄ chỉ chạy trên luồng giao diện
        """Vẽ lại danh sách từ kho thông báo."""
        items = self._center.items()    # ◄ kho trả bản sao đã sắp mới nhất trước, nên không lo luồng khác sửa giữa chừng
        self._items = items[:self._limit]    # ◄ chỉ lấy số mục được phép hiện
        state, detail = self._center.status    # ◄ ví dụ ("error", "không kết nối được")
        status = STATUS_TEXT.get(state, "")    # ◄ trạng thái lạ thì để trống
        # ◄ chỉ khi lỗi mới ghi thêm nguyên nhân
        if state == STATUS_ERROR and detail:
            status = f"{status}: {detail}"
        self.status_label.configure(text=status)    # ◄ cập nhật dòng trạng thái
        # ◄ hết thông báo chưa đọc thì nút mờ đi
        self.read_all_button.configure(state="normal" if self._center.unread_count else "disabled")

        # Nhớ chỗ đang xem theo DÒNG ở mép trên khung nhìn, không theo tỉ lệ: bấm "Hiện thêm" làm danh sách
        # dài ra, cùng một tỉ lệ sẽ rơi vào chỗ khác hẳn và người dùng bị nhảy cóc qua hàng chục thông báo.
        at_top = self.text.yview()[0] <= 0.0    # ◄ yview() trả tỉ lệ (đầu, cuối) của phần đang nhìn thấy; 0.0 là đang ở đầu
        top_index = self.text.index("@0,0")    # ◄ "@0,0" là điểm góc trên trái; index() đổi thành "dòng.ký_tự", ví dụ "181.0"
        self._hover_tag = None    # ◄ các thẻ cũ sắp bị xóa nên bỏ luôn ghi nhớ
        text = self.text    # ◄ tên ngắn cho dễ đọc
        # ◄ ô đang khóa thì lệnh insert/delete của mã cũng không có tác dụng, nên phải mở khóa
        text.configure(state="normal")
        text.delete("1.0", "end")    # ◄ "1.0" là dòng 1, ký tự 0
        # ◄ xóa thẻ của từng mục ở lần vẽ trước, nếu không thẻ và sự kiện cũ tích lại
        for tag in text.tag_names():
            if tag.startswith("item_"):
                text.tag_delete(tag)
```

### Dòng 215–242 — Phần sau của `render()` và "Hiện thêm"

```python
        # ◄ kho trống: hiện một câu thay cho danh sách
        if not items:
            text.insert("end", "Chưa có thông báo nào.", ("empty",))
        now = datetime.now()    # ◄ một mốc giờ chung cho cả lượt vẽ
        # ◄ mỗi vòng lặp vẽ một thông báo
        for index, item in enumerate(self._items):
            tag = f"item_{index}"    # ◄ thẻ riêng của mục, dùng cho bấm và rê chuột
            dot_tag = "dot_read" if item.read else f"dot_{item.severity}"    # ◄ đã đọc thì dấu xám, chưa đọc thì theo mức độ
            title_tag = "title_read" if item.read else "title_unread"    # ◄ đậm hay thường
            # ◄ tròn đặc là chưa đọc, tròn rỗng là đã đọc; đoạn chữ mang nhiều thẻ cùng lúc
            text.insert("end", "●  " if not item.read else "○  ", (tag, dot_tag, title_tag))
            text.insert("end", item.title + "\n", (tag, title_tag))    # ◄ dòng tiêu đề
            # ◄ thông báo có thể không có nội dung
            if item.body:
                text.insert("end", item.body.strip() + "\n", (tag, "body"))
            # ◄ dòng thời gian
            text.insert("end", format_when(item.created_at, now) + "\n", (tag, "meta"))
            text.insert("end", "\n", ("gap",))    # ◄ khoảng cách, không mang thẻ của mục nên bấm vào không có tác dụng
            # ◄ target=item chốt đúng thông báo của vòng lặp này (cùng cách làm với nút điều hướng)
            text.tag_bind(tag, "<Button-1>", lambda _event, target=item: self._on_item_click(target))
            # ◄ chuột đi vào vùng chữ của mục thì tô nền
            text.tag_bind(tag, "<Enter>", lambda _event, name=tag: self._set_hover(name))
        hidden = len(items) - len(self._items)    # ◄ số thông báo chưa được vẽ
        # ◄ còn mục cũ hơn thì thêm dòng bấm để xem tiếp
        if hidden > 0:
            text.insert("end", f"Hiện thêm {min(hidden, PAGE_SIZE)} thông báo cũ hơn…\n", ("more",))
            # ◄ bấm dòng này để nới giới hạn
            text.tag_bind("more", "<Button-1>", lambda _event: self._show_more())
        text.configure(state="disabled")    # ◄ khóa lại, người dùng không sửa được
        if at_top:
            text.yview_moveto(0.0)      # Đang ở đầu danh sách thì ở lại đầu (thông báo mới hiện ngay)
        else:
            text.yview(top_index)       # Đưa đúng dòng cũ về mép trên khung nhìn

    def _show_more(self) -> None:    # ◄ chạy khi bấm "Hiện thêm"
        self._limit += PAGE_SIZE    # ◄ thêm 50 mục
        self.render()    # ◄ vẽ lại toàn bộ với giới hạn mới
```

**Vì sao nhớ theo dòng.** Ví dụ đang hiện 50 mục và đỉnh khung ở mục 45. Bấm "Hiện thêm" thành 100 mục thì các mục cũ vẫn nằm ở đúng số dòng cũ, vì mục mới được nối vào cuối. Đưa `top_index` về mép trên nên người dùng vẫn ở mục 45 và đọc tiếp được mục 51. Nếu nhớ theo tỉ lệ (0,9), khung sẽ nhảy tới khoảng mục 90.

**Giới hạn còn lại.** Khi người dùng đang cuộn ở giữa mà có thông báo mới, mục mới chèn vào ĐẦU danh sách và đẩy các mục cũ xuống. Số dòng được giữ nguyên nên nội dung trong khung lùi đi đúng bằng số dòng của mục vừa thêm. Ở đầu danh sách thì không có chuyện này: khung ở lại đầu và mục mới hiện ngay.

### Dòng 244–258 — Rê chuột và bấm vào thông báo

```python
    def _set_hover(self, tag: Optional[str]) -> None:    # ◄ None nghĩa là không mục nào được tô
        """Tô nền thông báo đang nằm dưới con trỏ chuột."""
        # ◄ vẫn ở mục cũ thì thôi, tránh làm lại khi chuột chỉ nhích nhẹ
        if tag == self._hover_tag:
            return
        self.text.tag_remove("hover", "1.0", "end")    # ◄ bỏ nền của mục trước
        self._hover_tag = tag    # ◄ nhớ mục mới
        if tag is not None:
            # ◄ các cặp vị trí đầu/cuối của đoạn chữ mang thẻ này
            ranges = self.text.tag_ranges(tag)
            # ◄ rỗng khi mục vừa bị xóa do vẽ lại
            if ranges:
                self.text.tag_add("hover", ranges[0], ranges[-1])    # ◄ tô từ đầu đoạn thứ nhất tới cuối đoạn sau cùng

    def _on_item_click(self, item: Notification) -> None:    # ◄ item là bản chụp lúc vẽ
        """Bấm vào một thông báo: đánh dấu đã đọc (kho sẽ báo lại và bảng tự vẽ lại)."""
        # ◄ đã đọc rồi thì không gọi kho
        if not item.read:
            self._center.mark_read(item.notification_id, item.source)    # ◄ gửi cả nguồn vì hai nguồn có thể trùng mã
```

Bảng không tự sửa màu của mục vừa bấm. Kho đổi trạng thái, phát sự kiện `EVENT_READ`, chuông nhận và vẽ lại bảng. Nhờ một chiều duy nhất này, bảng và huy hiệu luôn khớp với kho.

### Dòng 261–305 — `NotificationBell.__init__`: dựng nút chuông

```python
class NotificationBell(ctk.CTkFrame):
    # ◄ docstring giải thích từng tham số
    """
    Nút chuông kèm huy hiệu số thông báo chưa đọc. Bấm để mở/đóng bảng thông báo.

    - master      : nơi đặt nút (thanh trên cùng).
    - center      : kho thông báo dùng chung.
    - panel_host  : widget mà bảng nổi lên trên (thường là cửa sổ chính). Mặc định: cửa sổ chứa nút.
    - panel_offset: khoảng cách (ở tỉ lệ 100%) từ mép trên của panel_host tới bảng.
    - on_new      : hàm nhận Notification mỗi khi có thông báo MỚI (ví dụ để hiện bong bóng ở khay hệ thống).
    """

    # ◄ các tham số sau dấu * phải gọi kèm tên
    def __init__(self, master, center: NotificationCenter, *, panel_host=None, panel_offset: int = 50,
                 on_new: Optional[Callable[[Notification], None]] = None):
        super().__init__(master, fg_color="transparent", width=44, height=38)    # ◄ khung nhỏ chứa nút và huy hiệu
        self._center = center    # ◄ kho thông báo dùng chung
        # ◄ không truyền thì lấy cửa sổ đang chứa nút
        self._panel_host = panel_host if panel_host is not None else self.winfo_toplevel()
        self._panel_offset = panel_offset    # ◄ khoảng cách từ mép trên, chưa nhân tỉ lệ DPI
        self._on_new = on_new    # ◄ hàm báo cho App khi có thông báo mới
        self._panel: Optional[NotificationPanel] = None    # ◄ chưa tạo bảng; tạo ở lần mở đầu tiên
        self._panel_open = False    # ◄ bảng đang đóng
        self._render_pending = False    # ◄ chưa có lượt vẽ nào đang hẹn
        self._alive = True    # ◄ chuyển thành False khi chuông bị hủy
        self._dispatcher = get_dispatcher(self)    # ◄ phải lấy ngay ở đây vì đang ở luồng giao diện

        try:
            # ◄ cặp ảnh chuông, cỡ 22×22
            image = load_ctk_image(IMAGE["NOTIFICATION_LIGHT_IMG"], IMAGE["NOTIFICATION_DARK_IMG"], (22, 22))
        except (OSError, ValueError) as exc:    # ◄ cùng cách phòng lỗi với thanh điều hướng
            logger.error("Không nạp được ảnh chuông thông báo: %s", exc)
            image = None    # ◄ sẽ dùng ký tự chuông thay cho ảnh
        # ◄ nút nền trong suốt, bấm thì mở hoặc đóng bảng
        self.button = ctk.CTkButton(
            self, text="" if image is not None else "🔔", image=image, width=38, height=36, corner_radius=8,
            fg_color="transparent", hover_color=("gray80", "gray28"), text_color=("gray10", "gray90"),
            command=self.toggle_panel)
        self.button.place(relx=0.5, rely=0.5, anchor="center")    # ◄ place đặt theo tỉ lệ: 0.5, 0.5 là chính giữa khung
        # ◄ huy hiệu mới được tạo, chưa đặt lên màn hình
        self.badge = ctk.CTkLabel(self, text="", width=18, height=16, corner_radius=8, fg_color=BADGE_COLOR,
                                  text_color="white", font=ctk.CTkFont(size=10, weight="bold"))

        # Kho gọi lại từ luồng bất kỳ -> chỉ xếp việc vào hàng đợi của luồng giao diện
        # ◄ subscribe trả về hàm hủy đăng ký, giữ lại cho destroy()
        self._unsubscribe = center.subscribe(self._on_center_event)
        # Bấm ra ngoài bảng hoặc nhấn Esc thì đóng bảng. Gắn MỘT lần và không gỡ: với Python <= 3.12,
        # unbind() gỡ luôn cả hàm của nơi khác gắn cùng sự kiện, nên hàm xử lý tự kiểm tra còn sống hay không.
        root = self.winfo_toplevel()    # ◄ cửa sổ chính
        # ◄ add="+": gắn THÊM, không thay các hàm khác đang nghe cùng sự kiện
        root.bind("<Button-1>", self._on_root_click, add="+")
        root.bind("<Escape>", self._on_escape, add="+")    # ◄ phím Esc
        self._refresh_badge()    # ◄ kho có thể đã có thông báo từ trước
```

Sự kiện chuột của mọi widget con đều đi tiếp lên cửa sổ chứa nó. Gắn `<Button-1>` ở cửa sổ gốc vì vậy bắt được mọi cú bấm trong cửa sổ chính.

### Dòng 307–324 — Thuộc tính trạng thái

```python
    # ------------------------------------------------------------ trạng thái
    # ◄ @property cho phép viết bell.panel_open như một biến chỉ đọc
    @property
    def panel_open(self) -> bool:
        """Bảng thông báo đang mở hay không."""
        return self._panel_open

    # ◄ nơi khác lấy được bảng mà không chạm vào biến nội bộ
    @property
    def panel(self) -> Optional[NotificationPanel]:
        """Bảng thông báo (None nếu chưa mở lần nào)."""
        return self._panel

    def _exists(self) -> bool:    # ◄ câu hỏi "còn được phép chạm vào widget không"
        # ◄ đã gọi destroy()
        if not self._alive:
            return False
        try:
            return bool(self.winfo_exists())    # ◄ hỏi Tk xem widget còn tồn tại không
        except TclError:    # ◄ cả cửa sổ đã bị hủy thì câu hỏi trên cũng gây lỗi
            return False    # ◄ coi như không còn
```

### Dòng 326–363 — Nhận sự kiện từ kho và cập nhật huy hiệu

```python
    # ------------------------------------------------------------ nhận sự kiện từ kho
    # ◄ kho gọi hàm này trên luồng nào thay đổi kho
    def _on_center_event(self, event: str, notification: Optional[Notification]) -> None:
        """Chạy trên luồng vừa thay đổi kho (có thể là luồng nền): KHÔNG chạm vào widget ở đây."""
        self._dispatcher.post(self._handle_event, event, notification)    # ◄ chỉ xếp việc vào hàng đợi rồi trả về ngay

    # ◄ tới đây mới được chạm vào widget
    def _handle_event(self, event: str, notification: Optional[Notification]) -> None:
        """Chạy trên luồng giao diện."""
        # ◄ chuông có thể đã bị hủy trong lúc sự kiện nằm chờ
        if not self._exists():
            return
        self._refresh_badge()    # ◄ số chưa đọc có thể đã đổi
        # ◄ bảng đóng thì không cần vẽ, lúc mở sẽ vẽ
        if self._panel_open:
            self._request_render()
        # ◄ chỉ sự kiện "thêm mới" mới báo cho App; đọc hay đồng bộ lại thì không
        if event == EVENT_ADDED and notification is not None and self._on_new is not None:
            try:
                self._on_new(notification)    # ◄ App._on_new_notification: hiện bong bóng ở khay nếu cửa sổ đang ẩn
            # ◄ lỗi trong hàm của nơi khác không được làm hỏng chuông
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi khi báo có thông báo mới")

    def _request_render(self) -> None:    # ◄ gộp nhiều sự kiện thành một lượt vẽ
        """Gom nhiều thay đổi liên tiếp thành một lần vẽ lại bảng."""
        # ◄ đã hẹn rồi thì thôi
        if self._render_pending:
            return
        self._render_pending = True    # ◄ đánh dấu đã hẹn
        self.after(60, self._render_now)    # ◄ after: Tk hẹn gọi hàm sau 60 mili giây, không chặn giao diện

    def _render_now(self) -> None:
        self._render_pending = False    # ◄ cho phép hẹn lượt sau
        # ◄ trong 60 mili giây đó bảng có thể đã đóng
        if self._exists() and self._panel_open and self._panel is not None:
            self._panel.render()

    def _refresh_badge(self) -> None:    # ◄ gọi sau mỗi sự kiện
        text = badge_text(self._center.unread_count)    # ◄ gồm cả số chưa đọc trên máy chủ chưa tải về
        if text:
            # ◄ một chữ số thì tròn; nhiều chữ số thì rộng thêm 6 điểm cho mỗi ký tự
            self.badge.configure(text=text, width=18 if len(text) < 2 else 16 + 6 * len(text))
            self.badge.place(relx=1.0, rely=0.0, anchor="ne", x=0, y=0)    # ◄ góc trên bên phải của khung chuông
            self.badge.lift()    # ◄ đưa lên trên để nút không che huy hiệu
        else:
            self.badge.place_forget()    # ◄ không còn thông báo chưa đọc thì gỡ huy hiệu
```

**Vì sao không vẽ thẳng từ luồng nền.** Gọi widget từ luồng khác có thể làm treo hoặc sập phần mềm. `self._dispatcher.post(...)` chỉ đưa lời gọi vào một hàng đợi. Luồng giao diện mở hàng đợi này theo nhịp vài chục mili giây và chạy lời gọi ở đó.

### Dòng 365–393 — Mở và đóng bảng

```python
    # ------------------------------------------------------------ mở / đóng bảng
    def toggle_panel(self) -> None:    # ◄ gắn với nút chuông
        """Mở bảng nếu đang đóng, đóng nếu đang mở."""
        # ◄ một nút làm cả hai việc
        if self._panel_open:
            self.close_panel()
        else:
            self.open_panel()

    def open_panel(self) -> None:    # ◄ toggle_panel() hoặc mã khác gọi
        """Hiện bảng thông báo ở góc trên bên phải của cửa sổ, ngay dưới thanh trên cùng."""
        # ◄ chuông đã hủy, hoặc bảng đang mở sẵn
        if not self._exists() or self._panel_open:
            return
        # ◄ tạo ở lần đầu, các lần sau dùng lại
        if self._panel is None:
            self._panel = NotificationPanel(self._panel_host, self._center, on_close=self.close_panel)
        self._panel_open = True    # ◄ đặt trước khi vẽ để các sự kiện đến sau biết bảng đang mở
        # ◄ bám góc trên bên phải của cửa sổ, lùi vào 10 điểm và xuống dưới thanh trên cùng
        self._panel.place(relx=1.0, rely=0.0, anchor="ne", x=-10, y=self._panel_offset)
        self._panel.lift()    # ◄ nổi lên trên trang đang xem
        self._panel.reset_view()    # ◄ vẽ danh sách và về đầu

    def close_panel(self) -> None:    # ◄ gọi được nhiều lần, không gây lỗi
        """Ẩn bảng thông báo."""
        # ◄ đang đóng thì không làm gì
        if not self._panel_open:
            return
        self._panel_open = False    # ◄ đổi cờ trước, lượt vẽ đang hẹn sẽ tự bỏ qua
        if self._panel is not None:
            try:
                # ◄ chỉ ẩn, không hủy; lần mở sau hiện nhanh hơn
                self._panel.place_forget()
            except TclError:    # ◄ cửa sổ đang bị hủy: bỏ qua
                pass
```

### Dòng 395–408 — Bấm ra ngoài hoặc nhấn Esc thì đóng

```python
    def _on_root_click(self, event) -> None:    # ◄ chạy ở mọi cú bấm chuột trái trong cửa sổ
        """Bấm chuột ở nơi khác (không phải bảng, không phải nút chuông) thì đóng bảng."""
        # ◄ phần lớn cú bấm dừng ngay ở đây vì bảng đang đóng
        if not self._panel_open or not self._exists():
            return
        target = str(getattr(event, "widget", ""))    # ◄ đường dẫn Tk của widget được bấm, dạng ".!topbar.!notificationbell"
        for owner in (self._panel, self):    # ◄ hai vùng không được tính là "bên ngoài"
            path = str(owner)    # ◄ đường dẫn của bảng hoặc của chuông
            # ◄ đúng widget đó hoặc con cháu của nó; thêm "." để ".!frame" không khớp nhầm ".!frame2"
            if target == path or target.startswith(path + "."):
                return
        self.close_panel()    # ◄ bấm ở nơi khác

    def _on_escape(self, _event=None) -> None:    # ◄ _event=None: gọi được cả khi không có sự kiện
        # ◄ chỉ đóng khi đang mở
        if self._panel_open and self._exists():
            self.close_panel()
```

Phải loại trừ cả nút chuông. Một cú bấm chạy hàm của nút trước (`toggle_panel()` mở bảng), rồi mới tới hàm gắn ở cửa sổ gốc. Không loại trừ thì hàm thứ hai thấy bảng đang mở và đóng ngay, bấm chuông sẽ như không có tác dụng.

### Dòng 410–424 — `destroy()`: dọn dẹp

```python
    # ------------------------------------------------------------ dọn dẹp
    def destroy(self):    # ◄ Tk gọi khi hủy widget
        """Ngừng nghe kho thông báo rồi hủy nút và bảng."""
        self._alive = False    # ◄ mọi hàm kiểm tra _exists() sẽ dừng từ đây
        self._panel_open = False    # ◄ lượt vẽ đang hẹn không còn tác dụng
        # ◄ lấy ra và đặt None trong một dòng: gọi destroy() hai lần cũng chỉ hủy đăng ký một lần
        unsubscribe, self._unsubscribe = self._unsubscribe, None
        if unsubscribe is not None:
            unsubscribe()    # ◄ không hủy đăng ký thì kho giữ chuông mãi trong bộ nhớ
        panel, self._panel = self._panel, None    # ◄ cùng cách làm với bảng
        # ◄ bảng là con của cửa sổ chính, không phải của chuông, nên phải tự hủy
        if panel is not None:
            try:
                panel.destroy()
            except TclError:    # ◄ cửa sổ chính có thể đã hủy bảng trước
                pass
        super().destroy()    # ◄ cuối cùng để lớp cha hủy khung, nút và huy hiệu
```

**Tóm tắt luồng chạy**

- `TopBar` tạo `NotificationBell`; chuông đăng ký nghe kho và vẽ huy hiệu lần đầu.
- Một nơi bất kỳ gọi `notifications.add(...)`, có thể từ luồng nền. Kho gọi `_on_center_event()` ngay trên luồng đó.
- Hàm này xếp `_handle_event()` vào hàng đợi. Luồng giao diện chạy nó: cập nhật huy hiệu, hẹn vẽ lại nếu bảng đang mở, báo cho `App`.
- `App._on_new_notification()` hiện bong bóng ở khay nếu cửa sổ đang ẩn hoặc thu nhỏ.
- Bấm chuông: `open_panel()` tạo bảng nếu chưa có, đặt lên cửa sổ và gọi `reset_view()`.
- Bấm một thông báo: kho đánh dấu đã đọc, phát sự kiện, huy hiệu giảm và bảng vẽ lại.
- Bấm ra ngoài, nhấn Esc, đổi trang, đăng xuất hoặc thu xuống khay: `close_panel()`.

**Lưu ý khi sửa tệp này**

- Không chạm vào widget trong `_on_center_event()`. Việc mới đặt trong `_handle_event()`.
- Thêm loại chữ mới vào bảng thì khai báo thẻ trong `_apply_style()`, để cỡ chữ và màu đổi đúng theo DPI và chế độ.
- Thẻ riêng của từng thông báo phải bắt đầu bằng `item_`, vì `render()` dựa vào tiền tố này để xóa thẻ cũ.
- Giữ `add="+"` khi gắn sự kiện vào cửa sổ chính. Thiếu nó sẽ gỡ mất hàm xử lý của nơi khác.
