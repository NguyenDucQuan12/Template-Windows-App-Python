"""
Các hằng số dùng chung cho ứng dụng.
"""
# Tên app cũng là tên thư mục lưu phiên ghi nhớ đăng nhập: %LOCALAPPDATA%/<APP_NAME_SYSTEM>/Auth
# -> phải RIÊNG cho từng app; đổi tên này thì người dùng phải đăng nhập lại một lần.
APP_NAME_SYSTEM = "DucQuan"
APP_TITLE = "Nguyễn Đức Quân"
APP_FOLDER_LOG = "DucQuan_logs"
# Thư mục dữ liệu theo máy/người dùng: %APPDATA%/<APP_FOLDER_DATA> (trạng thái lập lịch, cấu hình dự phòng...)
APP_FOLDER_DATA = "DucQuan"
APP_UPDATER = "Updater.exe"
# Cập nhật tự động (xem docs/HUONG_DAN_CAP_NHAT_PHAN_MEM.md, services/update_service.py):
# lần tải ngầm đầu tiên sau khi mở phần mềm 1 phút (+ ngẫu nhiên tới 4 phút nữa, để hàng trăm máy
# mở lúc đầu giờ không cùng tải một lúc), sau đó cứ 4 giờ một lần.
UPDATE_FIRST_CHECK_MS = 60 * 1000
UPDATE_CHECK_JITTER_MS = 4 * 60 * 1000
UPDATE_CHECK_INTERVAL_MS = 4 * 60 * 60 * 1000
# Bản vá khẩn (publish.py --force-restart): báo người dùng rồi chờ chừng này mới tự khởi động lại,
# đủ để lưu dở công việc. Người dùng tự tắt phần mềm trước thì bản mới được cài ngay lúc đó.
UPDATE_FORCE_RESTART_DELAY_MS = 2 * 60 * 1000
# Tên mutex nhận diện phiên đang chạy. Giữ cố định giữa các lần mở ứng dụng.
APP_MUTEX_NAME = r"Local\Quan.SingleInstance"

# Hành vi khi bấm nút X của cửa sổ chính:
#   "tray": thu xuống khay hệ thống - chương trình VẪN CHẠY NỀN để thực hiện các tác vụ đã lập lịch
#           (thoát hẳn bằng cách bấm chuột phải vào biểu tượng ở khay -> "Đóng chương trình").
#   "exit": hỏi xác nhận rồi thoát hẳn chương trình (các tác vụ đã lập lịch sẽ không chạy khi đã thoát).
CLOSE_BUTTON_ACTION = "tray"

# Cho phép mở hộp thoại "Cấu hình kết nối CSDL" từ màn hình đăng nhập (đổi máy chủ, đổi mật khẩu kết nối).
# Hộp thoại không bao giờ hiển thị mật khẩu đã lưu. Đặt False nếu chỉ muốn cấu hình ở lần chạy đầu tiên.
ALLOW_DATABASE_SETUP_FROM_LOGIN = True

# Giao diện sáng/tối lúc mới cài: "dark", "light" hoặc "system" (theo Windows). Người dùng đổi ở cuối thanh
# điều hướng; lựa chọn được nhớ trong %APPDATA%/<APP_FOLDER_DATA>/data/ui_settings.json (xem gui/appearance.py).
DEFAULT_APPEARANCE_MODE = "dark"

# Thông báo (chuông ở thanh trên cùng, xem services/notification_service.py và docs/HUONG_DAN_THONG_BAO.md)
NOTIFICATION_MAX_ITEMS = 200          # Số thông báo tối đa giữ trong bộ nhớ (cũ nhất bị bỏ trước)
NOTIFICATION_POLL_SECONDS = 30        # Chu kỳ hỏi máy chủ Notification Server khi không dùng WebSocket
NOTIFICATION_TOAST_WHEN_HIDDEN = True  # Cửa sổ đang ẩn ở khay hệ thống: hiện bong bóng khi có thông báo mới
NOTIFICATION_KEEP_DAYS = 30           # Thông báo chỉ được giữ chừng này ngày, cả trên chuông lẫn trong bảng
                                      # dbo.UserNotifications (services/notification_store.py tự xóa dòng cũ hơn)
NOTIFICATION_DB_POLL_SECONDS = 30     # Chu kỳ phần mềm đang mở hỏi bảng dbo.UserNotifications: thông báo gửi từ máy
                                      # khác tới chậm nhất sau chừng này giây
# Thông báo về việc cập nhật phần mềm (services/app_notices.py)
UPDATE_NOTICE_DAYS = 7                # Tài khoản đăng nhập trong chừng này ngày sau khi máy cập nhật thì được báo
                                      # "đã cập nhật lên phiên bản mới" (mỗi tài khoản một lần)
UPDATE_PENDING_NOTICE_HOURS = 24      # Bản mới đã tải mà chừng này giờ sau vẫn chưa được cài (vì phần mềm chưa thoát)
                                      # thì nhắc người dùng thoát hẳn phần mềm

# Phiên đăng nhập (services/session_watcher.py, gui/home_sessions.py; xem docs/HUONG_DAN_PHIEN_DANG_NHAP.md)
SESSION_CHECK_SECONDS = 5             # Chu kỳ phần mềm đang mở hỏi CSDL "phiên của tôi còn dùng được không":
                                      # bị đăng xuất từ xa thì chậm nhất sau chừng này giây là về màn hình đăng nhập
SESSION_HEARTBEAT_SECONDS = 30        # Chu kỳ phần mềm đang mở ghi "tôi đang chạy" (bảng dbo.AuthSessionActivity)
SESSION_ONLINE_SECONDS = 90           # Có ghi nhịp trong chừng này giây gần đây thì coi là "đang mở phần mềm"
SESSION_RETRY_SECONDS = 30            # Không hỏi được CSDL (mất mạng): thử lại sau chừng này giây, rồi thưa dần
SESSION_LIST_REFRESH_SECONDS = 20     # Bảng "Phiên đăng nhập" ở trang chủ tự nạp lại sau chừng này giây
SESSION_DIALOG_RETRY_MS = 700         # Bị đăng xuất từ xa lúc đang mở hộp thoại: chờ hộp thoại đóng, thử lại sau chừng này ms

# Lịch MẶC ĐỊNH của các tác vụ tự động có sẵn (giờ địa phương, định dạng "HH:MM").
# Đây chỉ là giá trị ban đầu: người dùng (Admin) đổi giờ/bật/tắt ở trang "Lập lịch" và thiết lập
# đó được lưu trong data/scheduled_tasks.json. Thêm tác vụ mới: xem schedule_work/builtin_tasks.py.
SCHEDULE = {
    # Dọn các phiên đăng nhập đã hết hạn/thu hồi quá lâu trong bảng AuthSessions.
    # Mặc định TẮT vì tác vụ này xóa dữ liệu trên CSDL dùng chung: Admin chủ động bật ở trang "Lập lịch"
    # (tài khoản SQL của ứng dụng cần quyền DELETE trên dbo.AuthSessions).
    "SESSION_CLEANUP_ENABLED": False,
    "SESSION_CLEANUP_TIME": "02:00",
    # Xóa các thư mục log cũ
    "LOG_CLEANUP_ENABLED": True,
    "LOG_CLEANUP_TIME": "00:30",
    # Tác vụ "Kiểm tra cập nhật" trên trang Lập lịch. Mặc định TẮT vì phần mềm đã tự tải ngầm định kỳ
    # (UPDATE_CHECK_INTERVAL_MS); chỉ bật khi Admin muốn thêm một giờ kiểm tra cố định.
    "UPDATE_CHECK_ENABLED": False,
    "UPDATE_CHECK_TIME": "08:00",
    # Gửi email thống kê tài khoản cho quản trị viên (mặc định tắt vì cần nhập người nhận)
    "ACCOUNT_REPORT_TIME": "07:30",
    # Kiểm tra kết nối cơ sở dữ liệu định kỳ (phút) - mặc định tắt
    "DATABASE_HEALTH_INTERVAL_MINUTES": 30,
}

# Màu sắc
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
    "TRANSPARENT_COLOR": "transparent",  # Trong suốt: từ khóa của CustomTkinter (Tk không hiểu mã 8 chữ số #ffffff00)
    "BORDER_COLOR": "#bdc3c7",  # Màu viền
    "DISABLED_COLOR": "#95a5a6",  # Màu vô hiệu hóa
    "SELECTED_COLOR": "#3498db",  # Màu đã chọn
    "UNSELECTED_COLOR": "#bdc3c7",  # Màu chưa chọn
    "FOCUS_COLOR": "#2980b9",  # Màu khi có focus
    "ERROR_BACKGROUND_COLOR": "#f8d7da",  # Màu nền
    "SUCCESS_BACKGROUND_COLOR": "#d4edda",  # Màu nền thành công
    "WARNING_BACKGROUND_COLOR": "#fff3cd",  # Màu nền cảnh báo
    "INFO_BACKGROUND_COLOR": "#d1c4e9",  # Màu nền thông tin
    "LIGHT_BACKGROUND_COLOR": "#f0f0f0",  # Màu nền sáng
    "DARK_BACKGROUND_COLOR": "#2c3e50",  # Màu nền tối
    "HOVER_BACKGROUND_COLOR": "#ecf0f1",  # Màu nền khi hover
    "SELECTED_BACKGROUND_COLOR": "#3498db",  # Màu nền đã chọn
    "UNSELECTED_BACKGROUND_COLOR": "#bdc3c7",  # Màu nền chưa chọn
    "FOCUS_BACKGROUND_COLOR": "#2980b9",  # Màu nền khi có focus
    "DISABLED_BACKGROUND_COLOR": "#95a5a6",  # Màu nền vô hiệu hóa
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


# Các tên của navigation
HOME_NAV = "Trang chủ"
CHAT_NAV = "Trò chuyện"
DATABASE_NAV = "Cơ sở dữ liệu"
SCHEDULE_NAV = "Lập lịch"
LOGOUT_NAV = "Đăng xuất"

# Quyền hạn
PERMISSION = {
    "ADMIN": "Admin",
    "USER": "User",
    "GUEST": "Guest"
}

LIST_PERMISSION = ["Admin", "User", "Guest"]

# Đường dẫn tới các tệp tin
FILE_PATH = {
    "LOGIN_CONFIG": 'src\\config\\login_information.json',
    "UPDATE_CONFIG": "data\\update_information.json",
    # Các đường dẫn dưới tính từ thư mục `data` (xem core.paths.data_path)
    "BACKUP_CONFIG": "backup/scheduler.json",
    # Lịch chạy các tác vụ tự động do người dùng thiết lập ở trang "Lập lịch"
    "SCHEDULED_TASKS": "scheduled_tasks.json",
    # Thông số kết nối cơ sở dữ liệu của ứng dụng trên máy này, xem services/db_config.py
    "DATABASE_CONFIG": "database.json",
    # (Tùy chọn) thông số gửi email trên máy này, xem services/email_service.py
    "EMAIL_CONFIG": "email.json",
    # Lựa chọn giao diện của người dùng trên máy này (sáng/tối), xem gui/appearance.py
    "UI_SETTINGS": "ui_settings.json",
    # Kho khóa bí mật của người dùng trên máy này (mã hóa DPAPI), xem services/secret_store.py
    "SECRETS": "secrets.json",
    # Phiên bản phần mềm đã chạy trên máy này, để báo "đã cập nhật lên phiên bản mới" (services/app_notices.py)
    "UPDATE_JOURNAL": "update_journal.json",
    # Tính từ %APPDATA%/<APP_FOLDER_DATA> (xem core.paths.user_data_dir)
    "SCHEDULER_STATE": "scheduler_state.json",
}

# Đường dẫn tới các hình ảnh mặc định
IMAGE = {
    "DEFAULT_IMG": "assets\\images\\default\\not_found_image.png",
    "ICO_IMG": "assets\\images\\ico\\ico.ico",
    "NAVIGATION_LOGO_IMG": "assets\\images\\navigation\\logo_navigation.png",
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
    "LOADING_GIF": "assets\\images\\loading\\loading_gif.gif",
    # Biểu tượng chuông thông báo ở thanh trên cùng (bản đen cho nền sáng, bản trắng cho nền tối)
    "NOTIFICATION_LIGHT_IMG": "assets\\images\\navigation\\notification_light.png",
    "NOTIFICATION_DARK_IMG": "assets\\images\\navigation\\notification_dark.png",
    # Ảnh minh họa ở màn hình đăng nhập: bản nền trắng cho giao diện sáng, bản nền tối cho giao diện tối.
    # LOGIN_BACKGROUND_IMG giữ lại cho mã cũ còn dùng tên này (trỏ tới bản sáng).
    "LOGIN_BACKGROUND_IMG": "assets\\images\\background\\background_login_light.jpg",
    "LOGIN_BACKGROUND_LIGHT_IMG": "assets\\images\\background\\background_login_light.jpg",
    "LOGIN_BACKGROUND_DARK_IMG": "assets\\images\\background\\background_login_dark.jpg",
    "GOOGLE_LOGO_IMG": "assets\\images\\login_img\\google_logo.png",
    "FACEBOOK_LOGO_IMG": "assets\\images\\login_img\\fb_logo.png",
}

# Tệp cấu hình OAuth Google (loại Desktop app), không đưa lên git
GOOGLE_CLIENT_SECRET_FILE = "assets\\config\\google_client_secret.json"
GOOGLE_OAUTH_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]


# Danh sách các cột DỮ LIỆU của bảng tài khoản ở trang chủ (gui/home_window.py điền giá trị đúng thứ tự này).
# Thêm cột mới thì thêm vào CUỐI danh sách để thứ tự các cột cũ không đổi.
ACCOUNT_TABLE_COLUMN_LIST = [
"ID", "Người dùng", "Tài khoản", "Trạng thái", "Ngày kích hoạt", "Quyền hạn", "Phiên bản xác thực",
"Đăng nhập gần nhất"
]
# Các cột được HIỂN THỊ và thứ tự hiển thị. "ID" và "Phiên bản xác thực" là cột ẩn: vẫn có dữ liệu
# (dùng khi thao tác với tài khoản) nhưng không hiện ra cho người dùng.
ACCOUNT_DISPLAY_TABLE_COLUMN_LIST = [
"Người dùng", "Tài khoản", "Trạng thái", "Quyền hạn", "Ngày kích hoạt", "Đăng nhập gần nhất"
]
