# Điểm khởi động và cửa sổ chính (src/main.py)

Tệp này là nơi phần mềm bắt đầu chạy và là nơi ghép mọi thành phần lại với nhau: ghi nhật ký, chặn mở hai lần, cấu hình CSDL, đăng nhập, thanh điều hướng, bộ lập lịch, thông báo, khay hệ thống và cập nhật tự động. Bản thân nó hầu như không làm nghiệp vụ. Nó tạo các đối tượng theo đúng thứ tự, nối chúng bằng hàm gọi lại (callback) và dọn dẹp khi thoát.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/main.py`](../../src/main.py) | 1377 | Cửa sổ chính `App`, hàm khởi động `run_app()` và các lệnh dòng lệnh của exe |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

**Các thành phần được giải thích ở tài liệu khác**

| Thành phần | Tài liệu |
|---|---|
| `AppContext`, `UiDispatcher`, đường dẫn dữ liệu, `.env`, nhật ký | [02_core.md](02_core.md) |
| `single_instance`, `ActivationSignal`, `SessionStore` | [03_utils.md](03_utils.md) |
| Giao diện bảng, co giãn theo DPI, lớp trang `BasePage` | [04_gui_ha_tang.md](04_gui_ha_tang.md) |
| `TrayIcon` | [04b_gui_khay_va_man_hinh_cho.md](04b_gui_khay_va_man_hinh_cho.md) |
| `LoginWindow` | [06a_gui_dang_nhap.md](06a_gui_dang_nhap.md) |
| `DatabaseSetupDialog` | [07a_gui_cau_hinh_csdl_lap_lich.md](07a_gui_cau_hinh_csdl_lap_lich.md) |
| `MyDatabase` | [12a_database_service.md](12a_database_service.md) |
| `DatabaseAuthAdapter`, `AuthSession`, `SessionWatcher` | [12b_xac_thuc.md](12b_xac_thuc.md) |
| `NotificationCenter`, `NotificationServerSource` | [12c_dich_vu_thong_bao.md](12c_dich_vu_thong_bao.md) |
| `NotificationStore`, `app_notices` (các thông báo phần mềm tự tạo), `UpdateJournal` | [12f_luu_thong_bao.md](12f_luu_thong_bao.md) |
| `DatabaseSettings`, lệnh `--provision-db` | [14a_cau_hinh_csdl.md](14a_cau_hinh_csdl.md) |
| `UpdateService` | [14b_update_service.md](14b_update_service.md) |
| `JobScheduler`, `ScheduledTaskManager` | [15a_lap_lich.md](15a_lap_lich.md) |
| Các tác vụ dựng sẵn, bộ lập lịch dùng chung | [15b_tac_vu_va_oauth.md](15b_tac_vu_va_oauth.md) |

---

## `src/main.py`

**Vai trò.** Đây là tệp được chạy trực tiếp (`python src/main.py`, hoặc exe sau khi đóng gói). Khối cuối tệp chọn một trong bốn việc: tự kiểm tra bản build, cấp cấu hình CSDL, cấp khóa bí mật, hoặc mở giao diện bằng `run_app()`. Lớp `App` là cửa sổ gốc Tk duy nhất của phần mềm; mọi trang và hộp thoại đều là con của nó. Các trang không import `main.py` mà nhận các dịch vụ chung qua `AppContext`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–83 | Mô tả tác giả; nạp hạ tầng, giao diện, dịch vụ, hằng số |
| Cấu hình cấp module | 85–106 | Logger gốc, giảm nhật ký của thư viện, tên kênh đánh thức cửa sổ |
| `_load_update_service()` | 109–116 | Tạo `UpdateService`, chịu được tệp cấu hình hỏng |
| `App.__init__()` | 118–285 | Tạo cửa sổ và ghép mọi thành phần |
| Icon, bắt lỗi callback, điều hướng, sáng/tối | 287–333 | Các hàm phục vụ khởi tạo |
| Thông báo | 335–465 | Bật/tắt việc lưu thông báo và nguồn máy chủ, bong bóng khay, báo lỗi tác vụ cho người quản lý lịch (`_can_manage_schedule()`), thông báo sau khi đăng nhập (`_add_login_notices()`) |
| Theo dõi phiên đăng nhập | 466–531 | Bật/tắt `SessionWatcher`; phiên bị thu hồi từ máy khác thì tự về màn hình đăng nhập (`_on_session_invalid()`) |
| `_register_scheduled_jobs()` | 533–545 | Đăng ký tác vụ tự động dựng sẵn |
| Đăng xuất | 547–649 | Xóa phiên, hủy trang, quay về màn hình đăng nhập; `confirm=False` khi bị buộc đăng xuất |
| Cập nhật phần mềm | 651–775 | Tải ngầm, giữ ghi chú phát hành, nhắc bản chờ cài quá lâu, khởi động lại khẩn, tìm cửa sổ đang hiện để báo (`_visible_window()`), cài khi thoát |
| Điều hướng | 777–857 | Kiểm tra quyền, tạo trang theo nhu cầu, chuyển trang |
| Đóng ứng dụng | 859–927 | Thuộc tính `closing`, hỏi xác nhận, dọn tài nguyên một lần, thu hồi phiên ngắn |
| Cấu hình CSDL | 929–1025 | Mở hộp thoại, áp thông số mới |
| Đăng nhập | 1027–1147 | Mở cửa sổ đăng nhập, nhận kết quả, mở trang đầu tiên |
| Ẩn/hiện và khay | 1149–1227 | Nút X, thu xuống khay, khôi phục cửa sổ |
| Bắt lỗi toàn cục, báo lỗi khởi động | 1230–1254 | `_install_exception_hooks()`, `_show_fatal_error()` |
| `_discard_broken_window()` | 1257–1273 | Hủy cửa sổ dở dang khi `App.__init__()` lỗi |
| `run_app()` | 1276–1347 | Trình tự khởi động có giao diện |
| Khối `__main__` | 1349–1377 | Chọn lệnh dòng lệnh hay giao diện |

### Dòng 1–14 — Docstring: thông tin tác giả

```python
# ◄ chuỗi tài liệu của module: chỉ để đọc, không ảnh hưởng cách chạy
"""
==============================================================================
Author: Nguyễn Đức Quân
Date: 2025-07-16
Description: Cấu trúc dự án của một phần mềm máy tính xây dựng với ngôn ngữ python.
Version: 0.0.1
Software Name: Tên phần mềm
Software Description: Miêu tả chi tiết về phần mềm
Note: Một số lời nói khác
Khi sử dụng code này, vui lòng tôn trọng chủ sở hữu bằng cách giữ nguyên phần mô tả Author, Date, Description.
Nếu phát hiện các lỗi liên quan đến code, vui lòng liên hệ tác giả để được hỗ trợ, hoặc bạn có thể tự sửa lỗi và đóng góp cho cộng đồng.
Mọi hành vi sao chép, sử dụng lại code này mà không ghi rõ nguồn gốc đều không được chấp nhận. Tác giả sẽ rất tức giận và không làm gì.
=================================================================================
"""
```

`Version: 0.0.1` ở đây chỉ là chữ. Số phiên bản mà cơ chế cập nhật so sánh nằm trong `data/update_information.json`, trường `current_version`.

### Dòng 15–41 — Import: thư viện, hạ tầng, giao diện

```python
from typing import Dict, Optional            # ◄ kiểu dùng để chú thích: từ điển, "có thể là None"
import ctypes                                # ◄ gọi hai hàm Win32 để biết cửa sổ có đang bị hộp thông báo chặn không
import logging                               # ◄ ghi nhật ký
import multiprocessing                       # ◄ chỉ để gọi freeze_support() khi chạy bản exe
import random                                # ◄ tạo khoảng lệch giờ khi kiểm tra cập nhật
import sys                                   # ◄ tham số dòng lệnh, mã thoát, hook bắt lỗi
import threading                             # ◄ luồng thu hồi phiên khi thoát, hook lỗi của luồng nền
import time                                  # ◄ đồng hồ `monotonic()`: tính bản cập nhật đã chờ cài bao lâu
import tkinter                               # ◄ tạo cửa sổ tạm để báo lỗi khi chưa có App
from tkinter import TclError                 # ◄ lỗi Tk ném ra khi widget đã bị hủy hoặc lệnh sai
from tkinter import messagebox               # ◄ hộp thoại hỏi/báo có sẵn của Windows
import customtkinter as ctk    # pip install customtkinter

# Hạ tầng dùng chung
from core.context import AppContext          # ◄ gói dịch vụ chung truyền cho các trang
from core.paths import data_path, user_data_dir    # ◄ nơi đặt tệp dữ liệu ghi được của người dùng
from core.ui_dispatcher import get_dispatcher      # ◄ hàng đợi đưa việc từ luồng nền về giao diện

# Giao diện
from gui import appearance                   # ◄ áp và ghi nhớ chế độ sáng/tối
from gui.db_setup_dialog import DatabaseSetupDialog    # ◄ hộp thoại nhập thông số CSDL
from gui.dpi import flush_pending_scaling, install_smooth_dpi_scaling    # ◄ co giãn khi đổi màn hình
from gui.login_gui import LoginWindow        # ◄ cửa sổ đăng nhập
# ◄ thanh điều hướng, danh sách trang và hàm tạo trang
from gui.navigation import NavItem, NavigationBar, build_logout_item, build_nav_items, create_page
from gui.theme import apply_ttk_theme        # ◄ màu và phông cho các bảng ttk
from gui.top_bar import TopBar               # ◄ thanh trên cùng: tên trang, tài khoản, chuông
from gui.tray_icon import TrayIcon           # ◄ biểu tượng cạnh đồng hồ Windows
```

Các import viết `core...`, `gui...` chứ không phải `src.core...`. Khi chạy `python src/main.py`, Python tự đưa thư mục `src` vào danh sách tìm module, nên tên ngắn dùng được.

### Dòng 43–83 — Import: dịch vụ, hằng số, tiện ích

```python
# Import các module dịch vụ, cơ sở dữ liệu, xác thực, và tiện ích
from schedule_work.builtin_tasks import register_builtin_tasks       # ◄ đăng ký các tác vụ dựng sẵn
from schedule_work.schedule_work import set_default_scheduler        # ◄ đặt bộ lập lịch chung cho mã kiểu cũ
from schedule_work.scheduler import JobScheduler                     # ◄ luồng canh giờ và chạy công việc
from schedule_work.tasks import ScheduledTaskManager                 # ◄ tác vụ Admin bật/tắt, đổi giờ được
from services.auth_adapter import DatabaseAuthAdapter, AuthSession   # ◄ đăng nhập qua CSDL, phiên đăng nhập
from services.database_service import MyDatabase                     # ◄ tầng gọi stored procedure
# ◄ thông số kết nối, hai loại lỗi cấu hình, và hàm hỏi "quản trị viên có khóa cấu hình không"
from services.db_config import (DatabaseConfigError, DatabaseNotConfiguredError, DatabaseSettings,
                                configuration_locked)
# ◄ `app_notices`: các thông báo do phần mềm tự tạo; hai mô-đun còn lại là hai nhóm lệnh quản trị của exe
from services import app_notices, db_machine_config, secret_cli
# ◄ kho thông báo trong bộ nhớ và nguồn lấy thông báo từ Notification Server
from services.notification_service import (Notification, NotificationCenter, NotificationServerSettings,
                                           NotificationServerSource)
from services.notification_store import NotificationStore            # ◄ luồng nền lưu thông báo vào CSDL và nạp lại lúc đăng nhập
# ◄ luồng tự kiểm tra phiên đăng nhập của phần mềm đang mở, và câu báo lý do khi phiên kết thúc
from services.session_watcher import SessionWatcher, session_end_message
# ◄ phía phần mềm chính của cập nhật tự động
from services.update_service import (SELF_TEST_FLAG, UpdateService, apply_on_startup,
                                     load_update_config, pop_skip_update_flag, run_self_test)
from utils.device_info import machine_name                           # ◄ tên máy này, ghi vào thông báo "đã cập nhật"
from utils.secure_session_store import SessionStore, StoreError      # ◄ kho "ghi nhớ đăng nhập" trên đĩa
from utils.constants import (
    ALLOW_DATABASE_SETUP_FROM_LOGIN,    # ◄ có hiện liên kết cấu hình CSDL ở màn hình đăng nhập không
    APP_MUTEX_NAME,                     # ◄ tên nhận diện phiên đang chạy
    CLOSE_BUTTON_ACTION,                # ◄ nút X: "tray" (thu xuống khay) hay "exit" (thoát)
    APP_NAME_SYSTEM,                    # ◄ tên hệ thống của phần mềm, cũng là tiêu đề cửa sổ
    APP_TITLE,                          # ◄ chữ trên đầu thanh điều hướng
    APP_UPDATER,                        # ◄ tên tệp trình cập nhật: Updater.exe
    FILE_PATH,                          # ◄ bảng tên các tệp dữ liệu
    IMAGE,                              # ◄ bảng đường dẫn ảnh
    LOGOUT_NAV,                         # ◄ chữ trên nút đăng xuất
    NOTIFICATION_TOAST_WHEN_HIDDEN,     # ◄ có hiện bong bóng khi cửa sổ đang ẩn không
    PERMISSION,                         # ◄ bảng tên quyền; ở đây dùng quyền Admin làm mặc định cho trang Lập lịch
    SCHEDULE_NAV,                       # ◄ tên trang "Lập lịch" trong từ điển nav_items
    SESSION_DIALOG_RETRY_MS,            # ◄ bị đăng xuất từ xa lúc đang mở hộp thoại: thử lại sau 0,7 giây
    UPDATE_CHECK_INTERVAL_MS,           # ◄ chu kỳ kiểm tra bản mới: 4 giờ
    UPDATE_CHECK_JITTER_MS,             # ◄ độ lệch ngẫu nhiên tối đa: 4 phút
    UPDATE_FIRST_CHECK_MS,              # ◄ chờ trước lần kiểm tra đầu: 1 phút
    UPDATE_FORCE_RESTART_DELAY_MS,      # ◄ thời gian báo trước khi khởi động lại khẩn: 2 phút
    UPDATE_PENDING_NOTICE_HOURS,        # ◄ bản đã tải chờ quá 24 giờ chưa cài thì nhắc người dùng thoát phần mềm
)
from utils.check_running import ActivationSignal, single_instance, AlreadyRunningError    # ◄ chặn mở hai lần
from utils.resource import resource_path     # ◄ đường dẫn tuyệt đối của ảnh kèm chương trình
from logger.logger import setup_logging      # ◄ cấu hình nhật ký theo thư mục ngày
```

Tên biến kết thúc bằng `_MS` có đơn vị mili giây, vì hàm `after()` của Tk nhận mili giây.

### Dòng 85–106 — Logger gốc và các giá trị cấp module

```python
# pylint: disable=pointless-string-statement
# ◄ chuỗi đứng riêng, dùng như chú thích dài; Python bỏ qua nó khi chạy
"""
Cấu hình logging (xem logger/logger.py): log được lưu theo thư mục ngày, tự chuyển thư mục
khi sang ngày mới và tự xóa thư mục cũ. print()/traceback được ghi vào system_out.log.
Đối với file main sẽ dùng: logger = logging.getLogger()
Còn các file khác sẽ dùng: logger = logging.getLogger(__name__) thì sẽ tự động cùng lưu vào 1 file, cùng 1 định dạng như cấu hình ở tệp main.
Lưu ý: setup_logging() được gọi trong run_app() SAU khi kiểm tra single_instance, để lần mở
thứ 2 (bị chặn) không đụng tới thư mục log / system_out.log của phiên đang chạy.
Vì vậy KHÔNG ghi log ở cấp module (lúc import) — khi đó logging chưa được cấu hình.
"""
logger = logging.getLogger()                 # ◄ logger gốc: mọi logger khác chuyển bản ghi về đây
# Chặn log DEBUG không mong muốn từ thư viện PILLOW
# ví dụ: 2020-12-16 15:21:30,829 - DEBUG - PngImagePlugin - STREAM b'PLTE' 41 768
logging.getLogger("PIL").setLevel(logging.WARNING)
# Chặn log của các thư viện OAuth: máy chủ tạm của google_auth_oauthlib ghi nguyên dòng yêu cầu
# "GET /?state=...&code=..." ở mức INFO - tức là ghi MÃ XÁC THỰC của người dùng vào tệp log.
# (requests_oauthlib/oauthlib ở mức DEBUG còn ghi cả token.) Chỉ giữ lại cảnh báo và lỗi.
for _noisy_logger in ("google_auth_oauthlib", "requests_oauthlib", "oauthlib", "urllib3"):
    logging.getLogger(_noisy_logger).setLevel(logging.WARNING)    # ◄ bỏ mức DEBUG và INFO của thư viện này

# Tên kênh để lần mở thứ hai yêu cầu phiên đang chạy hiện cửa sổ lên
ACTIVATION_SIGNAL_NAME = APP_MUTEX_NAME + ".Activate"    # ◄ tên event Windows, đi cặp với tên mutex
```

Đặt mức cho các logger thư viện ngay lúc import là an toàn, vì thao tác này không ghi gì ra tệp. Nó có hiệu lực kể cả khi sau này đổi `setup_logging(logging.INFO)` thành `DEBUG`.

### Dòng 109–116 — `_load_update_service()`: tạo dịch vụ cập nhật

```python
def _load_update_service() -> UpdateService:    # ◄ luôn trả về một đối tượng dùng được, không ném lỗi cấu hình
    """Đọc thông tin cập nhật phần mềm từ tệp JSON; tệp lỗi thì bỏ qua việc kiểm tra cập nhật."""
    try:
        config = load_update_config(FILE_PATH["UPDATE_CONFIG"])    # ◄ đọc data\update_information.json; không có tệp thì None
    except (OSError, ValueError) as config_exc:    # ◄ không đọc được tệp, hoặc JSON sai/thiếu trường
        logger.error("Cấu hình cập nhật không hợp lệ; bỏ qua kiểm tra cập nhật", exc_info=config_exc)
        config = None                              # ◄ None làm thuộc tính enabled của dịch vụ thành False
    return UpdateService(config, APP_NAME_SYSTEM, APP_UPDATER)    # ◄ tên phần mềm dùng để đối chiếu với cấu hình
```

Hàm được gọi hai lần trong một lần chạy: ở `run_app()` để cài gói đang chờ, rồi ở `App.__init__()` để dùng lâu dài. Khi chạy từ mã nguồn, `UpdateService.enabled` luôn là `False` nên mọi việc cập nhật tự bỏ qua.

### Dòng 118–153 — `App.__init__()`: tạo cửa sổ và lưới bố cục

```python
class App(ctk.CTk):                    # ◄ kế thừa cửa sổ gốc của CustomTkinter
    """
    Lớp chính của ứng dụng, kế thừa từ ctk.CTk (CustomTkinter)
    Chứa các phương thức và thuộc tính để quản lý giao diện, điều hướng, đăng nhập, và cập nhật phần mềm.
    """
    # ◄ dấu * buộc hai tham số sau phải gọi bằng tên, tránh truyền nhầm thứ tự
    def __init__(self, database_service: Optional[MyDatabase] = None, *,
                 database_settings: Optional[DatabaseSettings] = None,
                 database_problem: Optional[DatabaseConfigError] = None):
        """
        - database_service : dịch vụ CSDL đã tạo từ cấu hình của máy. None = máy chưa có cấu hình hợp lệ,
          khi đó ứng dụng mở hộp thoại "Cấu hình kết nối cơ sở dữ liệu" thay cho màn hình đăng nhập.
        - database_settings: thông số đã đọc được (kể cả khi chưa đủ) để điền sẵn vào hộp thoại.
        - database_problem : lý do cấu hình chưa dùng được, hiển thị trong hộp thoại.
        """
        # Kéo cửa sổ giữa hai màn hình khác tỉ lệ DPI không còn giật: giao diện chỉ được vẽ lại MỘT lần
        # sau khi thả chuột (xem gui/dpi.py). Phải cài trước khi tạo cửa sổ đầu tiên.
        install_smooth_dpi_scaling()   # ◄ thay các hàm co giãn của CustomTkinter bằng bản trong gui/dpi.py
        super().__init__()             # ◄ tạo cửa sổ gốc Tk; từ đây mới tạo được widget

        # Thiết lập thông tin phần mềm: Tên, icon, kích thước
        self.title(APP_NAME_SYSTEM)    # ◄ chữ trên thanh tiêu đề và thanh tác vụ
        self._set_window_icon()        # ◄ icon thiếu thì chỉ ghi nhật ký
        self.geometry("1600x800")      # ◄ rộng x cao ban đầu; CustomTkinter nhân thêm tỉ lệ DPI
        self.withdraw() # Ẩn cửa sổ chính trước khi đăng nhập

        # Giao diện sáng/tối: dùng lại lựa chọn người dùng đã lưu ở lần trước (xem gui/appearance.py).
        # Áp dụng TRƯỚC khi tạo widget để cửa sổ đăng nhập mở ra đã đúng màu, không nháy đổi màu.
        self._ui_settings_path = data_path(FILE_PATH["UI_SETTINGS"], for_write=True)    # ◄ tệp ui_settings.json
        self._appearance_mode = appearance.apply_saved_mode(self._ui_settings_path)     # ◄ "dark", "light" hoặc "system"

        # Bố cục cửa sổ chính (lưới 2 hàng x 2 cột):
        #   cột 0 = thanh điều hướng (chiếm cả 2 hàng) | cột 1, hàng 0 = thanh trên cùng (cao cố định)
        #                                               | cột 1, hàng 1 = trang đang mở (co giãn theo cửa sổ)
        self.grid_rowconfigure(0, weight=0)       # ◄ weight=0: hàng thanh trên cùng không giãn
        self.grid_rowconfigure(1, weight=1)       # ◄ weight=1: hàng trang nhận hết chiều cao thừa
        self.grid_columnconfigure(1, weight=1)    # ◄ cột trang nhận hết chiều rộng thừa
```

`grid` là cách xếp widget theo hàng và cột của Tk. `weight` cho biết khi cửa sổ to ra thì hàng/cột nào được chia phần thừa. Cột 0 không khai báo nên có weight mặc định bằng 0: thanh điều hướng giữ nguyên bề rộng.

### Dòng 155–170 — `App.__init__()`: cờ vòng đời và bộ điều phối giao diện

```python
        # Trạng thái vòng đời
        self._closing = False               # ◄ True khi đã bắt đầu thoát; hầu hết hàm kiểm tra cờ này trước
        self._logout_in_progress = False    # ◄ chống bấm Đăng xuất hai lần
        self._login_generation = 0          # ◄ số thứ tự lượt đăng nhập; tăng lên thì kết quả lượt cũ bị bỏ
        self._login_pending = False         # ◄ đang chờ người dùng đăng nhập
        self._login_window = None           # ◄ cửa sổ đăng nhập đang mở
        self._allow_auto_login = True       # ◄ lượt đăng nhập tới có được dùng phiên đã ghi nhớ không
        self._update_task = None            # ◄ lượt tải bản mới gần nhất, để không chạy chồng
        self._update_handed_off = False     # Đã giao cho Updater cài + mở lại phần mềm
        self._database_dialog = None        # ◄ hộp thoại cấu hình CSDL đang mở
        self._tray_hint_shown = False       # ◄ đã nhắc "vẫn chạy ở khay" trong lần chạy này chưa

        # Bộ điều phối: mọi luồng nền gửi việc cần làm trên giao diện qua self.ui.post(...)
        self.ui = get_dispatcher(self)      # ◄ một hàng đợi duy nhất cho cả cửa sổ gốc
        # Giao diện chung cho các bảng (Treeview) của toàn ứng dụng
        apply_ttk_theme(self)               # ◄ bảng ttk không tự theo màu CustomTkinter nên phải đặt riêng
```

**Vì sao có `_login_generation`.** Kết quả đăng nhập đi qua hàng đợi nên có thể tới muộn, khi cửa sổ đăng nhập đó đã bị thay. Mỗi lượt giữ số riêng. Khi nhận kết quả, `App` so số đó với số hiện tại; khác nhau thì bỏ qua. Nhờ vậy một phiên cũ không thể mở giao diện sau khi người dùng đã đăng xuất.

### Dòng 172–200 — `App.__init__()`: CSDL, xác thực, kho phiên, cập nhật

```python
        # Khởi tạo Database để dùng chung cho các frame, tránh tạo nhiều connection không cần thiết.
        # Thông số kết nối KHÔNG nằm trong mã nguồn: chúng được nạp từ biến môi trường/.env hoặc tệp cấu
        # hình của máy trong %APPDATA% (services/db_config.py). Chưa có cấu hình hợp lệ thì
        # database_service = None và hộp thoại cấu hình sẽ mở ở cuối hàm khởi tạo.
        if database_service is None and database_problem is None:    # ◄ nơi gọi không truyền gì, ví dụ App() khi thử
            database_settings, database_problem = DatabaseSettings.load_draft()    # ◄ đọc cấu hình, trả lỗi thay vì ném
            if database_problem is None:
                database_service = MyDatabase.from_settings(database_settings)     # ◄ cấu hình đủ thì tạo dịch vụ
        self.database_service = database_service              # ◄ None nghĩa là chưa dùng được CSDL
        self._database_settings = database_settings or DatabaseSettings()    # ◄ luôn có giá trị để điền sẵn hộp thoại
        self._database_problem = database_problem             # ◄ lý do để hiển thị cho người dùng
        self.auth_adapter = DatabaseAuthAdapter(self.database_service)       # ◄ App dùng nó để thu hồi token
        try:
            self.session_store = SessionStore()               # ◄ kho phiên ghi nhớ, mã hóa bằng DPAPI của Windows
        except StoreError:
            self.session_store = None                         # ◄ không có kho vẫn đăng nhập được, chỉ không ghi nhớ
        self.update_service = _load_update_service()
        # Nhật ký phiên bản: so bản đang chạy với lần mở trước, để sau khi đăng nhập báo "đã cập nhật lên
        # phiên bản mới" (services/app_notices.py)
        self._update_journal = app_notices.UpdateJournal(    # ◄ so phiên bản và ghi tệp ngay tại đây, trước khi có ai đăng nhập
            # ◄ `for_write=True`: tệp nằm trong thư mục dữ liệu ghi được của người dùng Windows
            data_path(FILE_PATH["UPDATE_JOURNAL"], for_write=True), self.update_service.current_version)
        # ◄ chỉ nằm trong bộ nhớ: mở lại phần mềm là tính lại từ đầu
        self._staged_seen: Dict[str, float] = {}    # phiên bản đã tải -> lúc thấy lần đầu (time.monotonic)
        # Tải ngầm bản mới: lần đầu sau khi mở một lúc, sau đó định kỳ (không cần đăng nhập).
        # Cộng thêm một khoảng ngẫu nhiên để các máy mở cùng giờ không cùng tải một lúc.
        self._force_restart_pending = False                   # ◄ đã hẹn giờ khởi động lại khẩn chưa
        if self.update_service.enabled:                       # ◄ chỉ True ở bản exe có Updater.exe và cấu hình khớp
            logger.info("Cập nhật tự động: bật (phiên bản đang chạy %s)", self.update_service.current_version)
            first_delay = UPDATE_FIRST_CHECK_MS + random.randint(0, UPDATE_CHECK_JITTER_MS)    # ◄ từ 1 đến 5 phút
            self.after(first_delay, self._periodic_update_check)    # ◄ after: Tk gọi hàm này sau số mili giây đã cho
```

`run_app()` luôn truyền sẵn `database_service` hoặc `database_problem`, nên nhánh `load_draft()` ở đây chỉ chạy khi mã khác tạo `App()` không tham số. DPAPI là dịch vụ mã hóa của Windows gắn với tài khoản người dùng: chép tệp sang máy hoặc tài khoản khác thì không giải mã được.

**`UpdateJournal`.** Updater thay tệp xong thì xóa gói chờ cài, nên lần mở sau phần mềm không có gì để biết mình vừa được cập nhật. `UpdateJournal` tự ghi phiên bản đang chạy vào `update_journal.json`; lần mở sau thấy phiên bản lớn hơn bản đã ghi thì nhớ "vừa cập nhật từ bản A lên bản B". Lúc này chưa có thông báo nào: thông báo được tạo sau khi đăng nhập, trong `_add_login_notices()`. Lớp này không bao giờ ném lỗi ra ngoài (tệp hỏng, không ghi được thì chỉ ghi nhật ký), nên không cần `try` ở đây.

### Dòng 202–241 — `App.__init__()`: lập lịch, thông báo, `AppContext`

```python
        # Bộ lập lịch công việc tự động dùng chung cho toàn ứng dụng (một luồng duy nhất)
        self.scheduler = JobScheduler(
            state_path=user_data_dir() / FILE_PATH["SCHEDULER_STATE"],    # ◄ ghi giờ chạy gần nhất để biết lượt bị lỡ
            ui_post=self.ui.post,       # ◄ đường để công việc run_on_ui=True chạy trên luồng giao diện
            name="AppScheduler",        # ◄ tên luồng, dễ nhận ra trong nhật ký
        )
        set_default_scheduler(self.scheduler)    # ◄ mã cũ dùng Schedule_Auto cũng chung bộ lập lịch này

        # Kho thông báo dùng chung: chuông ở thanh trên cùng đọc kho này. Trang nào cũng tự báo được:
        #     self.context.notifications.add("Tiêu đề", "Nội dung", severity="success")
        # Nguồn lấy thông báo từ máy chủ Notification Server chỉ chạy trong lúc có người đăng nhập
        # (xem _start_notifications); chưa cấu hình máy chủ thì chuông vẫn dùng được cho thông báo nội bộ.
        self.notifications = NotificationCenter()    # ◄ kho trong bộ nhớ, có khóa nên luồng nào ghi cũng được
        self._notification_source: Optional[NotificationServerSource] = None    # ◄ luồng lấy từ máy chủ; None = chưa chạy
        # Lưu thông báo của tài khoản đang đăng nhập vào bảng dbo.UserNotifications và nạp lại ở lần đăng nhập
        # sau; cũng chỉ chạy trong lúc có người đăng nhập (xem _start_notifications)
        self._notification_store: Optional[NotificationStore] = None    # ◄ None = chưa ai đăng nhập, hoặc CSDL không hỗ trợ lưu thông báo
        # Bộ theo dõi phiên đăng nhập của chính phần mềm này: chỉ chạy trong lúc có người đăng nhập
        # (xem _start_session_watch). Phiên bị thu hồi từ máy khác -> tự về màn hình đăng nhập.
        self._session_watcher: Optional[SessionWatcher] = None    # ◄ None = chưa ai đăng nhập hoặc không có gì để theo dõi
        # Tác vụ tự động chạy lỗi / bị lỡ giờ -> báo lên chuông (hàm được gọi từ luồng của bộ lập lịch)
        self.scheduler.add_listener(self._on_scheduler_event)

        # Các dịch vụ dùng chung truyền cho những trang có khai báo tham số `app_context`
        self.context = AppContext(
            app=self,
            database=self.database_service,
            scheduler=self.scheduler,
            ui=self.ui,
            get_session=lambda: self.current_auth,    # ◄ truyền hàm, để trang luôn đọc được phiên hiện tại
            notifications=self.notifications,
        )

        # Trình quản lý tác vụ tự động: ghép các tác vụ đã khai báo với lịch do Admin đặt ở trang "Lập lịch"
        self.task_manager = ScheduledTaskManager(
            self.scheduler,
            config_path=data_path(FILE_PATH["SCHEDULED_TASKS"], for_write=True),    # ◄ lịch Admin đã đặt
            app_context=self.context,       # ◄ tác vụ lấy CSDL và App từ đây
        )
        self.context.task_manager = self.task_manager    # ◄ hai đối tượng cần nhau nên gắn chiều còn lại sau
```

`get_session` là hàm `lambda` chứ không phải giá trị, vì lúc này chưa ai đăng nhập. `self.current_auth` được tạo ở khối sau; `lambda` chỉ đọc nó khi được gọi nên không gây lỗi thứ tự.

### Dòng 243–258 — `App.__init__()`: danh sách trang, thanh điều hướng, thanh trên cùng

```python
        # Danh sách các trang được khai báo trong gui/navigation.py (hàm build_nav_items)
        self.nav_items: Dict[str, NavItem] = build_nav_items()    # ◄ tên trang -> khai báo (icon, quyền, lớp trang)
        self.logout_items: Dict[str, NavItem] = {LOGOUT_NAV: build_logout_item()}    # ◄ nút đăng xuất để riêng vì không có trang
        # Kho chứa: nút điều hướng và frame đã tạo (lazy)
        self.nav_buttons: Dict[str, ctk.CTkButton] = {}           # ◄ được gán lại trong create_navigation()
        self.frames: Dict[str, ctk.CTkFrame] = {}   # <== chỉ tạo khi show lần đầu
        self.active_nav: Optional[str] = None       # đang chọn tab nào
        self.permission = None                # quyền hạn hiện tại của người dùng (Admin / User / Guest)
        self.current_auth: Optional[AuthSession] = None           # ◄ phiên đang dùng: email, token, quyền
        self.current_session_token = None                         # ◄ bản sao token của phiên

        # Tạo navigation ứng dụng phía bên trái của phần mềm
        self.create_navigation()
        # Thanh trên cùng: tên trang đang mở, tài khoản đang đăng nhập và chuông thông báo
        self.top_bar = TopBar(self, self.notifications, on_new_notification=self._on_new_notification)
        self.top_bar.grid(row=0, column=1, sticky="ew")           # ◄ "ew": kéo giãn theo chiều ngang
```

`self.permission is None` là dấu hiệu "chưa đăng nhập" được dùng khắp tệp. Trong `src/`, `current_session_token` chỉ được gán ở `main.py`; các trang lấy token qua `app_context.session`.

### Dòng 260–285 — `App.__init__()`: khay hệ thống, bộ lập lịch, màn hình đầu tiên

```python
        # Biểu tượng khay hệ thống: thuộc về ứng dụng, không thuộc người dùng đang đăng nhập
        self.tray = TrayIcon(                             # ◄ mới tạo đối tượng; icon hiện khi gọi start()
            name="Quan", title=APP_NAME_SYSTEM, icon_path=resource_path(IMAGE["ICO_IMG"]),
            post=self.ui.post,                            # ◄ menu khay chạy ở luồng khác, phải qua hàng đợi
            on_restore=self.restore_window,               # ◄ mục "Khôi phục"
            on_hide=self.hide_window,                     # ◄ mục "Ẩn"
            on_quit=lambda: self.on_closing(force_close=True),    # ◄ mục "Đóng chương trình": thoát không hỏi
            on_failed=self._on_tray_failed,               # ◄ icon không tạo được hoặc tự dừng
        )

        # Lắng nghe sự kiện đóng cửa sổ (nút X): thu xuống khay hay thoát hẳn tùy CLOSE_BUTTON_ACTION
        self.protocol("WM_DELETE_WINDOW", self._on_close_button)

        # Log thông tin khởi động ứng dụng
        logger.info ("-------------------------- Bắt đầu phiên làm việc mới --------------------------")

        # Đăng ký các công việc tự động hằng ngày rồi khởi động bộ lập lịch
        self._register_scheduled_jobs()
        self.scheduler.start()                            # ◄ chạy từ lúc này, kể cả khi chưa ai đăng nhập

        if self.database_service is None:
            # Máy chưa có cấu hình kết nối CSDL hợp lệ: cấu hình trước, đăng nhập sau
            self.open_database_setup()
        else:
            # Mở cửa sổ đăng nhập
            self.open_window_login()
```

`WM_DELETE_WINDOW` là thông điệp Windows gửi khi người dùng bấm X hoặc Alt+F4. Nếu không đăng ký hàm riêng, Tk sẽ hủy cửa sổ ngay.

Khi cấu hình CSDL bị khóa và đang hỏng, `open_database_setup()` báo lỗi rồi thoát ngay bên trong `__init__()`. Lúc đó `run_app()` vẫn nhận về một `App` nhưng cửa sổ đã bị hủy. Vì vậy `run_app()` xem thuộc tính `closing` ngay sau khi tạo `App`: đã đóng thì trả mã 1 và không gọi `mainloop()` (gọi trên cửa sổ đã hủy sẽ ném `TclError`).

### Dòng 287–333 — Icon, bắt lỗi callback, thanh điều hướng, sáng/tối

```python
    # ------------------------------------------------------------------
    # Khởi tạo
    # ------------------------------------------------------------------
    def _set_window_icon(self):
        """Đặt icon cửa sổ; thiếu/hỏng icon thì bỏ qua chứ không làm sập chương trình."""
        try:
            icon = resource_path(IMAGE["ICO_IMG"])
            self.iconbitmap(icon)                                 # ◄ icon ở góc cửa sổ chính và thanh tác vụ
            # Icon mặc định cho MỌI cửa sổ phụ mở ra sau này (kể cả cửa sổ không kế thừa AppToplevel):
            # không cửa sổ nào của ứng dụng còn mang icon lông vũ của Tk.
            self.iconbitmap(default=icon)                         # ◄ tham số default: áp cho cả các cửa sổ tạo sau
        except (TclError, OSError, TypeError):
            logger.error("Không thể thiết lập icon cho chương trình")

    # ◄ Tk tự gọi hàm này khi một nút bấm, một after()... ném ngoại lệ; ở đây ghi đè để lỗi vào tệp nhật ký
    def report_callback_exception(self, exc, val, tb):
        """Ghi mọi lỗi chưa được xử lý trong callback giao diện vào log (thay vì chỉ in ra stderr)."""
        logger.error("Lỗi chưa được xử lý trong giao diện", exc_info=(exc, val, tb))

    def create_navigation(self):
        """
        Tạo thanh navigation bên trái từ cấu hình self.nav_items (khai báo trong gui/navigation.py).
        - Tự ẩn các nút không đủ quyền (khi đã biết self.permission)
        - Gắn cùng một handler: self.show_nav(name)
        """
        self.navigation_frame = NavigationBar(
            self,
            title=APP_TITLE,
            items=self.nav_items,                             # ◄ mỗi mục thành một nút, theo thứ tự khai báo
            logout_item=self.logout_items[LOGOUT_NAV],
            on_select=self.show_nav,                          # ◄ bấm nút trang: nhận tên trang
            on_logout=self.logout,                            # ◄ bấm Đăng xuất
            on_appearance_change=self.change_appearance_mode_event,    # ◄ chọn Dark/Light/System
        )
        # rowspan=2: thanh điều hướng cao bằng cả thanh trên cùng (hàng 0) lẫn vùng trang (hàng 1)
        self.navigation_frame.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.nav_buttons = self.navigation_frame.buttons      # ◄ lối tắt; bộ kiểm thử giao diện có dùng
        self.logout_button = self.navigation_frame.logout_button
        self.appearance_mode_menu = self.navigation_frame.appearance_mode_menu

        # Ô chọn sáng/tối hiển thị đúng chế độ đã áp dụng lúc khởi động (lựa chọn đã lưu của người dùng)
        self.appearance_mode_menu.set(appearance.menu_label(self._appearance_mode))    # ◄ "dark" thành chữ "Dark"

    def change_appearance_mode_event(self, new_appearance_mode):
        """
        Thay đổi chế độ sáng/tối của chương trình và ghi nhớ cho lần mở sau
        """
        # ◄ đổi màu ngay, ghi vào ui_settings.json, trả về tên chế độ đã chuẩn hóa
        self._appearance_mode = appearance.set_mode(new_appearance_mode, path=self._ui_settings_path)
```

`_set_window_icon()` gọi `iconbitmap()` hai lần với hai nghĩa khác nhau. Lần đầu đặt icon cho riêng cửa sổ chính. Lần hai, với `default=`, bảo Tk dùng icon đó cho mọi cửa sổ phụ chưa có icon riêng, nên hộp thoại nào của ứng dụng cũng mang cùng một icon ngay từ lúc xuất hiện. Các cửa sổ kế thừa `AppToplevel` còn tự đặt icon và chặn việc CustomTkinter đè icon của nó lên sau 200 ms (xem [04_gui_ha_tang.md](04_gui_ha_tang.md)).

Việc ẩn nút theo quyền không diễn ra trong `create_navigation()`. Lúc tạo, mọi nút đều được đặt vào lưới; `login_success()` mới gọi `apply_permissions()`. Người dùng không thấy các nút thừa vì cửa sổ chính đang ẩn.

### Dòng 335–369 — `_start_notifications()`: bật việc lưu thông báo và nguồn từ máy chủ

```python
    # ------------------------------------------------------------------
    # Thông báo (chuông ở thanh trên cùng)
    # ------------------------------------------------------------------
    def _start_notifications(self):
        """
        Sau khi đăng nhập:
        1. Nạp thông báo đã lưu của tài khoản từ CSDL và bắt đầu lưu thông báo mới (NotificationStore).
           CSDL chưa có bảng dbo.UserNotifications thì chuông vẫn chạy, thông báo chỉ nằm trong bộ nhớ.
        2. Bắt đầu lấy thông báo từ máy chủ Notification Server ở luồng nền. Chưa khai báo
           NOTIFICATION_API_URL / tài khoản thì bỏ qua - chuông vẫn nhận thông báo nội bộ.
        Thông số đọc qua services.secret_store nên người dùng cuối không cần biết (xem docs/HUONG_DAN_THONG_BAO.md).
        """
        self._stop_notifications()                  # ◄ chắc chắn không có hai nguồn cùng ghi vào kho
        auth = self.current_auth                    # ◄ phiên vừa đăng nhập; cần email để biết lưu cho tài khoản nào
        try:
            # ◄ `supported()`: dịch vụ CSDL có đủ bốn hàm lưu thông báo không (dịch vụ giả lập trong kiểm thử có thể thiếu)
            if auth is not None and NotificationStore.supported(self.database_service):
                store = NotificationStore(self.notifications, self.database_service, auth.email)    # ◄ mỗi lần đăng nhập là một đối tượng mới
                if store.start():                   # ◄ True là luồng nền đã chạy; nó tự nạp thông báo đã lưu
                    self._notification_store = store    # ◄ giữ lại để dừng khi đăng xuất/thoát
        except Exception: # pylint: disable=broad-except
            logger.exception("Không khởi động được việc lưu thông báo vào CSDL")    # ◄ không `return`: phần nối máy chủ bên dưới vẫn chạy
        try:
            settings = NotificationServerSettings.load()    # ◄ địa chỉ, tài khoản từ .env hoặc kho khóa bí mật
            source = NotificationServerSource(self.notifications, settings)    # ◄ mỗi lần đăng nhập là một đối tượng mới
            started = source.start()                # ◄ False nếu thiếu thông số; True là luồng nền đã chạy
        except Exception: # pylint: disable=broad-except
            # Thông báo là tính năng phụ: lỗi ở đây không được chặn việc đăng nhập
            logger.exception("Không khởi động được nguồn thông báo từ máy chủ")
            return
        if started:
            self._notification_source = source      # ◄ giữ lại để dừng khi đăng xuất/thoát
            logger.info("Thông báo: đang lấy từ máy chủ %s", settings.api_url)
        else:
            logger.info("Thông báo: chưa nối máy chủ (%s); chỉ dùng thông báo trong phần mềm",
                        settings.problem())         # ◄ nêu tên các biến còn thiếu, không ghi giá trị
```

Hàm bật hai luồng nền độc lập, không luồng nào chờ luồng nào:

| Luồng | Việc | Thiếu điều kiện thì |
|---|---|---|
| `NotificationStore` | Nạp thông báo đã lưu của tài khoản, ghi thông báo mới xuống CSDL, hỏi CSDL phần do máy khác ghi | CSDL chưa có bảng `dbo.UserNotifications`: thông báo chỉ nằm trong bộ nhớ, luồng tự thử lại sau 10 phút |
| `NotificationServerSource` | Lấy thông báo từ Notification Server | Chưa khai báo `NOTIFICATION_API_URL` hoặc tài khoản: không chạy |

Hai luồng có thể ghi vào kho theo thứ tự bất kỳ. `NotificationCenter.restore()` và `replace_source(..., keep_missing=True)` được viết để kết quả giống nhau trong cả hai trường hợp: thông báo của máy chủ đã đọc ở lần trước vẫn là đã đọc, và thông báo đã lưu mà máy chủ không còn trả về vẫn nằm trong lịch sử (xem [12c_dich_vu_thong_bao.md](12c_dich_vu_thong_bao.md)).

Đối tượng `NotificationServerSource` đã `stop()` thì không `start()` lại được, và `NotificationStore` cũng vậy, nên mỗi lần đăng nhập phải tạo mới cả hai.

### Dòng 371–389 — `_stop_notifications()`: dừng cả hai luồng

```python
    def _stop_notifications(self, flush_timeout: float = 0.0):    # ◄ `logout()` gọi không tham số; `destroy()` gọi với 1,5 giây
        """
        Dừng lưu thông báo và dừng lấy thông báo từ máy chủ (khi đăng xuất/thoát). Phải gọi TRƯỚC khi xóa kho:
        NotificationStore chụp lại kho lúc dừng để ghi nốt phần chưa lưu ở luồng nền.
        - flush_timeout: số giây chờ việc ghi nốt đó. Đăng xuất thì không chờ (giao diện không khựng); thoát
          phần mềm thì chờ một chút vì luồng nền bị hủy cùng tiến trình.
        """
        # ◄ lấy đối tượng ra và đặt None trong cùng một câu lệnh: gọi lần hai sẽ không làm gì
        store, self._notification_store = self._notification_store, None
        if store is not None:
            try:
                store.stop(timeout=flush_timeout)   # ◄ chụp kho, ra hiệu dừng, chờ tối đa `flush_timeout` giây cho luồng nền ghi nốt
            except Exception: # pylint: disable=broad-except
                logger.exception("Lỗi khi dừng việc lưu thông báo")
        # ◄ cùng cách làm với nguồn máy chủ
        source, self._notification_source = self._notification_source, None
        if source is not None:
            try:
                source.stop(timeout=0)              # ◄ ra hiệu dừng rồi đi tiếp, luồng nền tự kết thúc
            except Exception: # pylint: disable=broad-except
                logger.exception("Lỗi khi dừng nguồn thông báo")
```

**Vì sao phải dừng trước khi xóa kho.** `logout()` gọi `_stop_notifications()` rồi mới gọi `self.notifications.clear()`. Người dùng có thể vừa bấm "đã đọc" rồi đăng xuất ngay, khi luồng nền chưa kịp ghi. `NotificationStore.stop()` chụp lại nội dung kho tại thời điểm được gọi, và luồng nền ghi nốt từ ảnh chụp đó. Xóa kho trước thì ảnh chụp rỗng và thao tác vừa rồi bị mất.

**`flush_timeout`.** Khi đăng xuất, phần mềm vẫn chạy tiếp nên luồng nền cứ việc ghi nốt, giao diện không phải chờ. Khi thoát, luồng nền là luồng daemon và bị hủy cùng tiến trình, nên `destroy()` chờ tối đa 1,5 giây.

`source.stop(timeout=0)` vẫn an toàn: sau lời gọi này, nguồn cũ không ghi thêm được gì vào kho thông báo.

### Dòng 391–406 — `_on_new_notification()`: bong bóng khay

```python
    # ◄ TopBar chuyển hàm này cho chuông; chuông gọi khi kho có thông báo mới
    def _on_new_notification(self, notification: Notification):
        """
        Có thông báo mới (chạy trên luồng giao diện). Cửa sổ đang ẩn ở khay hệ thống hoặc thu nhỏ thì hiện
        bong bóng cạnh biểu tượng khay để người dùng biết; đang mở thì huy hiệu trên chuông là đủ.
        """
        # ◄ không hiện khi đang thoát, khi tính năng bị tắt trong constants.py, hoặc khi chưa đăng nhập
        if self._closing or not NOTIFICATION_TOAST_WHEN_HIDDEN or self.permission is None:
            return
        if notification.read:                   # ◄ `NotificationStore` vừa đưa vào kho một thông báo mà CSDL ghi là đã đọc
            return      # Thông báo đã đọc ở máy khác, chỉ được nạp về cho đủ lịch sử
        try:
            hidden = self.state() in ("withdrawn", "iconic")    # ◄ withdrawn = ẩn hẳn, iconic = thu nhỏ
        except TclError:                        # ◄ cửa sổ vừa bị hủy
            return
        if hidden:
            # ◄ cắt nội dung còn 240 ký tự và tiêu đề còn 60, vì bong bóng Windows có giới hạn độ dài
            self.tray.notify((notification.body or notification.title)[:240], notification.title[:60])

```

Hàm này chạy trên luồng giao diện nên hỏi `self.state()` được. Cửa sổ đang mở thì không hiện bong bóng, vì số trên chuông đã đủ báo.

### Dòng 407–419 — `_on_scheduler_event()`: báo lỗi tác vụ tự động cho đúng người

```python
    def _on_scheduler_event(self, event):       # ◄ JobScheduler gọi sau mỗi lượt chạy, lượt lỡ, lượt bỏ qua
        """
        Bộ lập lịch báo kết quả một công việc (gọi từ LUỒNG NỀN - chỉ ghi vào kho thông báo, kho tự lo
        việc chuyển về luồng giao diện). Chỉ báo khi có vấn đề; chạy thành công thì không làm phiền.
        """
        if not self._can_manage_schedule():     # ◄ người đang dùng máy không quản lý lịch: không đưa vào chuông
            # Người dùng thường (hoặc lúc chưa ai đăng nhập) không xử lý được tác vụ hệ thống, và nội dung
            # lỗi có thể chứa tên máy chủ, đường dẫn... Lỗi vẫn nằm trong tệp log và ở trang Lập lịch.
            return
        # Mỗi tác vụ nhiều nhất một thông báo lỗi và một thông báo lỡ giờ mỗi ngày (xem scheduler_notice)
        notice = app_notices.scheduler_notice(event)    # ◄ None với sự kiện `executed`, `skipped`: chạy tốt thì không báo
        if notice is not None:                  # ◄ chỉ còn hai loại: `error` và `missed`
            notice.add_to(self.notifications)   # ◄ mã thông báo gồm tên tác vụ và ngày: lỗi lặp lại chỉ cập nhật dòng đã có
```

**Vì sao phải hỏi quyền.** Bộ lập lịch chạy từ lúc mở phần mềm, không phụ thuộc ai đang đăng nhập. Nếu đưa mọi lỗi vào chuông, một người dùng thường, hoặc người đăng nhập sau trên cùng máy, sẽ đọc được lỗi của tác vụ hệ thống (ví dụ sao lưu CSDL hỏng, kèm tên máy chủ) mà không xử lý được. Khi không có người quản lý lịch đang đăng nhập, sự kiện bị bỏ qua chứ không được giữ lại; quản trị viên xem lỗi ở trang Lập lịch hoặc trong tệp log.

`_on_scheduler_event()` không được chạm vào widget nào vì nó chạy ở luồng của bộ lập lịch. `NotificationCenter.add()` có khóa nên gọi từ luồng nào cũng được.

**Không báo lặp.** Nội dung và mã của thông báo do `scheduler_notice()` dựng (`src/services/app_notices.py`). Mã có dạng `scheduler.error.<ngày>.<mã tác vụ>`. Một tác vụ chạy mỗi giờ mà lỗi cả ngày vẫn chỉ có một dòng trên chuông: các lần sau trùng mã nên chỉ cập nhật nội dung, và nếu người dùng đã đọc thì dòng đó vẫn là đã đọc. Sang ngày khác thì là thông báo mới.

### Dòng 421–455 — Thông báo gắn với lần đăng nhập: bản vừa cập nhật, thiết bị mới

```python
    def _add_login_notices(self, auth: AuthSession):    # ◄ `login_success()` gọi ngay sau `_start_notifications()`
        """
        Các thông báo gắn với lần đăng nhập này (danh sách đầy đủ: services/app_notices.py):
        - Máy vừa được cập nhật lên phiên bản mới: mỗi tài khoản được báo một lần.
        - Đăng nhập trên thiết bị mới: hỏi lịch sử đăng nhập ở luồng nền rồi mới báo.
        Lỗi ở đây không được chặn việc đăng nhập.
        """
        try:
            # ◄ None: máy không vừa cập nhật, đã cập nhật quá 7 ngày, hoặc tài khoản này đã được báo
            applied = self._update_journal.applied_update(auth.email)
            if applied is not None:
                # ◄ tên máy nằm trong mã thông báo: một tài khoản dùng hai máy vừa cập nhật thì mỗi máy một dòng
                app_notices.updated_notice(applied, machine_name()).add_to(self.notifications)
                self._update_journal.mark_told(auth.email)    # ◄ ghi vào tệp nhật ký: lần đăng nhập sau không báo lại
        except Exception: # pylint: disable=broad-except
            logger.exception("Không tạo được thông báo về bản cập nhật vừa cài")

        database = self.database_service
        # newly_issued: phiên vừa được tạo (đăng nhập thật), không phải tự đăng nhập lại bằng phiên đã ghi nhớ
        if auth.token and auth.newly_issued and callable(getattr(database, "list_own_login_devices", None)):
            generation = self._login_generation    # ◄ số thứ tự của lần đăng nhập này, để nhận ra kết quả về muộn
            self.ui.tasks.submit(                   # ◄ truy vấn chạy ở luồng nền; kết quả được đưa về luồng giao diện
                database.list_own_login_devices, auth.token,    # ◄ hàm cần chạy và tham số của nó
                on_success=lambda result: self._on_login_devices(generation, result),    # ◄ `generation` là giá trị lúc gửi việc
                on_error=lambda _error: None,       # Không hỏi được thì thôi: đây chỉ là một lời nhắc
                name="LoginDevices",                # ◄ tên việc, để nhận ra trong nhật ký
            )

    def _on_login_devices(self, generation, result):
        """Đã có lịch sử đăng nhập của tài khoản (trên luồng giao diện): máy này là máy mới thì báo."""
        # ◄ đang thoát, đã đăng xuất, hoặc người khác đã đăng nhập trong lúc chờ: bỏ kết quả
        if self._closing or generation != self._login_generation or self.permission is None:
            return
        if not isinstance(result, dict) or not result.get("success"):    # ◄ truy vấn lỗi: không báo gì
            return
        # ◄ None khi máy này đã từng đăng nhập, hoặc đây là lần đăng nhập đầu tiên của tài khoản
        notice = app_notices.new_device_notice(result.get("records") or [])
        if notice is not None:
            notice.add_to(self.notifications)   # ◄ mã cố định theo tên máy: mỗi thiết bị chỉ báo một lần
```

Hai thông báo ở đây đều do `src/services/app_notices.py` dựng nội dung (xem [12f_luu_thong_bao.md](12f_luu_thong_bao.md)); `main.py` chỉ quyết định LÚC NÀO hỏi.

| Thông báo | Điều kiện | Báo lại khi nào |
|---|---|---|
| "Phần mềm đã cập nhật lên phiên bản X" | Máy này vừa chạy bản mới hơn lần mở trước, trong vòng 7 ngày (`UPDATE_NOTICE_DAYS`) | Mỗi tài khoản một lần cho mỗi bản trên mỗi máy |
| "Đăng nhập trên thiết bị mới" | Đăng nhập thật (`auth.newly_issued`), và tên máy chưa có trong lịch sử đăng nhập của tài khoản | Mỗi thiết bị một lần |

**Vì sao chỉ hỏi khi `newly_issued`.** Mở phần mềm bằng phiên đã ghi nhớ không tạo phiên mới: máy đó chắc chắn đã từng đăng nhập, không có gì để báo, nên không cần gửi truy vấn.

**Vì sao cần `generation`.** Truy vấn chạy ở luồng nền và có thể mất vài giây. Trong lúc đó người dùng có thể đăng xuất và người khác đăng nhập. `_login_generation` tăng mỗi khi đăng xuất và mỗi khi màn hình đăng nhập được mở lại; kết quả mang số cũ bị bỏ, nên thông báo của tài khoản trước không lọt vào chuông của tài khoản sau.

**Lỗi không chặn đăng nhập.** Phần thứ nhất nằm trong `try`. Phần thứ hai chỉ gửi việc đi; `on_error` là hàm rỗng vì đây chỉ là một lời nhắc, không hỏi được thì bỏ qua.

### Dòng 457–465 — `_can_manage_schedule()`: ai được xem lỗi của tác vụ tự động

```python
    def _can_manage_schedule(self) -> bool:     # ◄ chỉ đọc thuộc tính, không đụng widget nên luồng nền gọi được
        """
        Người đang đăng nhập có quản lý tác vụ tự động không: là người mở được trang "Lập lịch"
        (app đã bỏ trang đó khỏi thanh điều hướng thì tính là Admin). Gọi được từ luồng nền.
        """
        item = self.nav_items.get(SCHEDULE_NAV)    # ◄ None khi phần mềm dựng từ mẫu đã bỏ trang Lập lịch
        # ◄ lấy đúng danh sách quyền của trang, để đổi quyền ở navigation.py thì chỗ này đổi theo
        allowed = item.required_permissions if item is not None else (PERMISSION["ADMIN"],)
        return self.permission in allowed       # ◄ chưa đăng nhập: permission là None nên trả False

```

Hàm lấy danh sách quyền từ chính mục "Lập lịch" của thanh điều hướng, nên đổi quyền của trang đó trong `src/gui/navigation.py` thì người nhận thông báo lỗi tác vụ đổi theo, không phải sửa ở đây.

### Dòng 466–504 — Theo dõi phiên đăng nhập: bật, tắt, nhận biết hộp thoại đang mở

```python
    # ------------------------------------------------------------------
    # Theo dõi phiên đăng nhập (bị đăng xuất từ xa thì ra ngay)
    # ------------------------------------------------------------------
    def _start_session_watch(self):             # ◄ gọi ở cuối login_success()
        """
        Sau khi đăng nhập: luồng nền định kỳ hỏi CSDL xem phiên của phần mềm này còn hiệu lực không và ghi
        nhịp "đang mở phần mềm" (services/session_watcher.py). Không có token (chưa tạo được phiên) hoặc
        dịch vụ CSDL không hỗ trợ thì bỏ qua.
        """
        self._stop_session_watch()              # ◄ không bao giờ để hai luồng theo dõi cùng chạy
        auth = self.current_auth
        # ◄ token rỗng: đăng nhập được nhưng chưa tạo được phiên trên CSDL, nên không có gì để hỏi
        if auth is None or not auth.token or not SessionWatcher.supported(self.database_service):
            return
        # generation: kết quả của một lượt đăng nhập cũ (đã đăng xuất rồi đăng nhập lại) sẽ bị bỏ qua
        generation = self._login_generation     # ◄ lambda bên dưới "chụp" số này của lượt đăng nhập hiện tại
        watcher = SessionWatcher(
            self.database_service, auth.token, post=self.ui.post,    # ◄ post: đưa lời báo từ luồng nền về luồng giao diện
            on_invalid=lambda state: self._on_session_invalid(generation, state))
        if watcher.start():                     # ◄ tạo luồng nền; lượt kiểm tra đầu chạy ngay
            self._session_watcher = watcher

    def _stop_session_watch(self):
        """Dừng theo dõi phiên (khi đăng xuất/thoát). Không chờ luồng nền."""
        watcher, self._session_watcher = self._session_watcher, None    # ◄ lấy ra và xóa tham chiếu trong một bước
        if watcher is not None:
            watcher.stop()                      # ◄ chỉ bật cờ dừng; lệnh CSDL đang chạy dở cứ chạy nốt rồi bị bỏ qua

    def _has_open_dialog(self) -> bool:
        """
        Cửa sổ chính có đang bị một hộp thoại chặn không: hộp thoại của ứng dụng đang giữ quyền nhập liệu,
        hoặc hộp thông báo của Windows (Windows vô hiệu hóa cửa sổ chủ trong lúc hộp thông báo mở).
        """
        try:
            if self.grab_current() is not None:     # ◄ một cửa sổ của ứng dụng đang giữ grab: hộp thoại modal, màn hình chờ
                return True
            frame = ctypes.windll.user32.GetParent(self.winfo_id())    # ◄ khung cửa sổ thật của Windows bao quanh cửa sổ Tk
            return bool(frame) and not ctypes.windll.user32.IsWindowEnabled(frame)    # ◄ bị vô hiệu hóa = đang có hộp thông báo
        except (AttributeError, OSError, TclError):    # ◄ không phải Windows, hoặc cửa sổ đã bị hủy
            return False
```

**Vì sao cần ba hàm này.** Trước đây phiên đăng nhập chỉ được kiểm tra một lần, lúc tự đăng nhập khi mở phần mềm. Quản trị viên bấm "Đăng xuất mọi thiết bị" thì CSDL ghi phiên đã bị thu hồi, nhưng phần mềm đang mở ở máy kia không biết và người dùng vẫn làm việc tiếp tới khi tắt mở lại. `SessionWatcher` (xem [12b_xac_thuc.md](12b_xac_thuc.md)) là một luồng nền hỏi CSDL theo chu kỳ `SESSION_CHECK_SECONDS` (5 giây); `App` chỉ lo bật nó sau khi đăng nhập, tắt nó khi đăng xuất hoặc thoát, và xử lý lời báo "phiên hết hiệu lực".

`_has_open_dialog()` trả lời câu hỏi "lúc này có hủy các trang được không". Có hai loại hộp thoại:

| Loại | Cách nhận biết | Ví dụ |
|---|---|---|
| Cửa sổ của ứng dụng đang giữ quyền nhập liệu | `grab_current()` khác `None` | Hộp "Tạo tài khoản", ô đổi tên cuộc trò chuyện, màn hình chờ |
| Hộp thông báo của Windows | Khung cửa sổ chính bị vô hiệu hóa (`IsWindowEnabled` trả 0) | `messagebox.askyesno(...)`, `show_info(...)` |

Hộp thông báo của Windows không dùng grab của Tk, nên phải hỏi thẳng Windows. `winfo_id()` trả về cửa sổ con chứa nội dung; `GetParent` lấy khung ngoài cùng, là cửa sổ mà Windows vô hiệu hóa trong lúc hộp thông báo mở.

### Dòng 506–531 — `_on_session_invalid()`: bị đăng xuất từ xa thì về màn hình đăng nhập

```python
    def _on_session_invalid(self, generation, state):    # ◄ state: REVOKED, LOCKED, CHANGED, EXPIRED hoặc MISSING
        """
        Phiên đăng nhập hết hiệu lực trong lúc đang dùng (bị đăng xuất từ xa, tài khoản bị khóa, đổi mật
        khẩu/quyền...): đưa người dùng về màn hình đăng nhập và nói rõ lý do. Chạy trên luồng giao diện.
        """
        if self._closing or generation != self._login_generation or self.permission is None:
            return                              # ◄ đang thoát, hoặc lời báo thuộc về một lượt đăng nhập đã kết thúc
        if self._logout_in_progress or self._has_open_dialog():
            # Đang có hộp thoại chờ người dùng trả lời: hủy các trang lúc này thì đoạn mã đang chờ hộp thoại
            # sẽ chạy tiếp trên widget đã bị hủy. Chờ hộp thoại đóng rồi mới đăng xuất.
            self.after(SESSION_DIALOG_RETRY_MS, self._on_session_invalid, generation, state)    # ◄ gọi lại chính hàm này sau 0,7 giây
            return
        logger.warning("Phiên đăng nhập hết hiệu lực (%s): về màn hình đăng nhập", state)
        self.logout(forget_device=True, confirm=False)    # ◄ không hỏi: người dùng không có quyền chọn ở lại
        if self.permission is not None:     # Không đăng xuất được (phần mềm đang thoát)
            return
        # Báo lý do ở một lượt after riêng: hộp thoại chờ người dùng bấm OK, không được giữ hàng đợi của
        # UiDispatcher (nơi gọi hàm này) trong lúc chờ
        self.after(0, self._show_session_end, state)    # ◄ chạy ngay ở lượt xử lý sự kiện kế tiếp

    def _show_session_end(self, state):
        """Hộp thoại cho người dùng biết vì sao họ vừa bị đưa về màn hình đăng nhập."""
        if self._closing:
            return
        parent = self._login_window if self._login_window is not None else self    # ◄ cửa sổ chính đang ẩn nên gắn vào màn hình đăng nhập
        messagebox.showwarning("Phiên đăng nhập đã kết thúc", session_end_message(state), parent=parent)
```

Trình tự khi quản trị viên thu hồi phiên ở một máy khác:

1. Luồng của `SessionWatcher` hỏi CSDL và nhận trạng thái khác `ACTIVE`. Nó gọi `self.ui.post(...)`, nên `_on_session_invalid()` chạy trên luồng giao diện.
2. Hàm kiểm tra lời báo còn hợp lệ không. `generation` là số của lượt đăng nhập lúc bật theo dõi; người dùng đã đăng xuất rồi đăng nhập lại thì số này đã tăng và lời báo cũ bị bỏ.
3. Đang có hộp thoại mở thì chưa làm gì, hẹn 0,7 giây sau hỏi lại. Lý do: đoạn mã đang chờ hộp thoại (ví dụ `if not self.ask_ok_cancel(...)` trong một trang) sẽ chạy tiếp ngay khi hộp thoại đóng. Nếu các trang đã bị hủy từ trước, đoạn mã đó chạm vào widget không còn tồn tại. Trong lúc chờ, cửa sổ chính vẫn bị hộp thoại chặn nên người dùng không làm được việc gì khác.
4. `logout(confirm=False)` làm đúng những việc của nút Đăng xuất nhưng không hỏi.
5. Hộp thoại báo lý do mở ở một lượt `after` riêng. `_on_session_invalid()` được gọi từ hàng đợi của `UiDispatcher`; nếu mở hộp thoại ngay trong hàm, hàng đợi đó đứng yên cho tới khi người dùng bấm OK và kết quả của các tác vụ nền khác không được giao.

Câu báo lấy theo `state`: bị đăng xuất từ xa, tài khoản bị khóa, mật khẩu hoặc quyền vừa đổi, phiên hết hạn, phiên không còn tồn tại. Mất kết nối CSDL không bao giờ dẫn tới đây, vì `SessionWatcher` chỉ báo khi CSDL trả lời rõ ràng rằng phiên hết hiệu lực.

### Dòng 533–545 — `_register_scheduled_jobs()`: đăng ký tác vụ

```python
    # ------------------------------------------------------------------
    # Công việc tự động hằng ngày
    # ------------------------------------------------------------------
    def _register_scheduled_jobs(self):         # ◄ gọi một lần trong __init__, ngay trước scheduler.start()
        """
        Đăng ký các công việc tự động của ứng dụng.

        - Tác vụ để Admin bật/tắt, đổi giờ ở trang "Lập lịch": khai báo trong
          schedule_work/builtin_tasks.py (hoặc gọi self.task_manager.register(...)).
        - Công việc cố định không cần giao diện: đăng ký thẳng với bộ lập lịch, ví dụ
              self.scheduler.add_daily_job(self.send_daily_report, "07:30", job_id="report.daily")
        """
        register_builtin_tasks(self.task_manager)    # ◄ khai báo các tác vụ dựng sẵn; lịch đã lưu được áp lại
```

Khi viết công việc mới, nhớ rằng mặc định nó chạy ở luồng nền. Muốn động tới giao diện thì đặt `run_on_ui=True` hoặc gọi `self.ui.post(...)`.

### Dòng 547–593 — `logout()`: hỏi, xóa phiên trên máy, xóa trạng thái

```python
    # ------------------------------------------------------------------
    # Đăng xuất
    # ------------------------------------------------------------------
    def logout(self, forget_device: bool = True, confirm: bool = True):    # ◄ nút Đăng xuất gọi không tham số: có hỏi, có bỏ ghi nhớ
        """
        Đổi tài khoản trong cùng App; tray thuộc ứng dụng, không thuộc user.
        - forget_device: nếu True thì xóa session_token trong config để lần sau không auto login nữa
        - confirm: True = hỏi người dùng trước (bấm nút Đăng xuất). False = bị buộc đăng xuất vì phiên đã
          hết hiệu lực (_on_session_invalid): không hỏi, và không dừng lại khi không xóa được phiên đã lưu.
        """
        if self._closing or self._logout_in_progress or self.permission is None:
            return                              # ◄ đang thoát, đang đăng xuất dở, hoặc chưa đăng nhập

        self._logout_in_progress = True
        try:
            # ◄ confirm=False (bị buộc đăng xuất): vế đầu sai nên không mở hộp hỏi
            if confirm and not messagebox.askyesno("Đăng xuất", "Đăng xuất và bỏ ghi nhớ tài khoản trên máy này?", parent=self):
                return                          # ◄ khối finally cuối hàm vẫn chạy và gỡ cờ
            # Xóa local trước; không để tài khoản cũ tự đăng nhập khi đổi user.
            if forget_device:
                try:
                    if self.session_store is not None:
                        self.session_store.clear()    # ◄ xóa tệp phiên đã ghi nhớ trên đĩa
                except StoreError:
                    if confirm:
                        # ◄ người dùng tự đăng xuất: xóa không được thì dừng, vì đăng xuất nửa vời sẽ để lại phiên cũ trên máy
                        messagebox.showerror("Đăng xuất", "Không xóa được phiên đã lưu. Kiểm tra quyền thư mục trước khi tiếp tục.", parent=self)
                        return
                    # Bị buộc đăng xuất: phiên đã hết hiệu lực trên CSDL nên tệp ghi nhớ còn sót lại cũng
                    # không tự đăng nhập được nữa. Vẫn đăng xuất.
                    logger.warning("Không xóa được phiên đã lưu trên máy khi bị buộc đăng xuất")

            # Đưa các giá trị về mặc định
            token = self.current_auth.token if self.current_auth else None    # ◄ giữ lại token để thu hồi ở cuối hàm
            # Tăng generation để hủy các luồng đang chạy liên quan đến phiên cũ, xóa quyền hạn
            self._login_generation += 1
            self._allow_auto_login = False      # ◄ màn hình đăng nhập sắp mở không được tự đăng nhập
            self.permission = None              # ◄ từ đây phần mềm ở trạng thái "chưa đăng nhập"
            self.current_auth = None            # ◄ app_context.session cũng thành None
            self.current_session_token = None

            # Thông báo thuộc về phiên vừa kết thúc: dừng nguồn máy chủ và xóa hết để người đăng nhập sau
            # không thấy thông báo của người trước
            self._stop_session_watch()          # ◄ phiên vừa kết thúc thì thôi hỏi CSDL về nó
            self._stop_notifications()
            self.notifications.clear()          # ◄ không tham số: xóa thông báo của mọi nguồn
            self.top_bar.close_popups()         # ◄ đóng bảng thông báo nếu đang mở
            self.top_bar.set_user(None)         # ◄ ẩn thẻ tài khoản
            self.top_bar.set_title("")
```

### Dòng 595–622 — `logout()`: quay lại màn hình đăng nhập, thu hồi token

```python
            # Ẩn cửa sổ chính, xóa các frame và ẩn các nút nav
            self.withdraw()
            self._clear_session_frames()        # ◄ hủy mọi trang: dữ liệu của người trước không còn trên màn hình
            self.navigation_frame.hide_all()

            # Mở lại cửa sổ đăng nhập
            self.open_window_login()
            if token:
                # Thu hồi token trên server trong luồng nền; kết quả trả về luồng giao diện.
                # Bị buộc đăng xuất thì phiên vốn đã hết hiệu lực trên server: không cần báo kết quả thu hồi.
                report = self._on_logout_revoked if confirm else (lambda _success: None)    # ◄ hàm nhận kết quả; bản thứ hai không làm gì
                self.ui.tasks.submit(
                    self.auth_adapter.revoke, token,          # ◄ hàm chạy ở luồng nền và tham số của nó
                    on_success=report,                        # ◄ nhận True/False do revoke() trả về
                    on_error=lambda _error: report(False),    # ◄ có ngoại lệ thì coi như chưa thu hồi
                    name="LogoutRevoke",
                )
        finally:
            self._logout_in_progress = False    # ◄ chạy ở mọi đường ra, kể cả khi có lỗi

    def _on_logout_revoked(self, success):
        """Báo cho người dùng nếu chưa xác nhận được việc thu hồi phiên trên server."""
        if success or self._closing:
            return
        parent = self._login_window if self._login_window is not None else self    # ◄ để hộp thoại nằm trên cửa sổ đang thấy
        messagebox.showwarning("Đăng xuất",
            "Đã xóa phiên trên máy này nhưng chưa xác nhận thu hồi phiên trên server. "
            "Vui lòng kiểm tra kết nối hoặc liên hệ quản trị viên.", parent=parent)
```

Thu hồi trên máy chủ là lời gọi mạng, có thể chậm vài giây khi mất kết nối. Vì vậy màn hình đăng nhập mở ra trước, việc thu hồi chạy sau ở luồng nền.

`logout()` có hai cách gọi:

| | Người dùng bấm Đăng xuất (`confirm=True`) | Bị buộc đăng xuất (`confirm=False`) |
|---|---|---|
| Nơi gọi | Nút Đăng xuất ở thanh điều hướng | `_on_session_invalid()` |
| Hỏi xác nhận | Có | Không |
| Không xóa được phiên đã lưu trên máy | Báo lỗi và dừng lại | Ghi cảnh báo vào nhật ký, vẫn đăng xuất |
| Chưa xác nhận được việc thu hồi trên máy chủ | Báo cho người dùng | Không báo |

Ở cột bên phải, phiên đã hết hiệu lực trên CSDL từ trước. Tệp ghi nhớ còn sót trên máy không tự đăng nhập được nữa, và việc thu hồi thêm một lần không đổi được gì, nên hai lời báo đó chỉ gây rối.

### Dòng 624–649 — `_clear_session_frames()`: hủy mọi trang đã tạo

```python
    def _clear_session_frames(self):            # ◄ dùng khi đăng xuất và khi thoát
        """
        cleanup() của từng Page phải dừng worker/timer trước khi destroy.
        """
        # Lấy danh sách frame hiện có, xóa khỏi self.frames để tránh callback sau khi destroy
        frames = list(self.frames.values())     # ◄ chép ra danh sách riêng trước khi xóa từ điển
        self.frames.clear()

        # Xóa nút nav đang hoạt động
        self.active_nav = None
        # Gọi cleanup() và destroy() cho từng frame
        for frame in frames:
            try:
                cleanup = getattr(frame, "cleanup", None)    # ◄ trang không có hàm cleanup thì bỏ qua
                if callable(cleanup):
                    cleanup()
            except Exception: # pylint: disable=broad-except
                logger.exception("Lỗi cleanup trang %s", type(frame).__name__)
            finally:                            # ◄ cleanup lỗi vẫn phải hủy trang
                try:
                    frame.destroy()
                except Exception: # pylint: disable=broad-except
                    logger.exception("Lỗi hủy trang %s", type(frame).__name__)    # ◄ một trang lỗi không chặn trang khác

        # Cuối cùng cập nhật màu nút nav: không có nút nào được chọn
        self._update_nav_button_colors("")      # ◄ chuỗi rỗng không trùng tên nút nào
```

### Dòng 651–681 — Tải ngầm bản mới theo chu kỳ

```python
    # ------------------------------------------------------------------
    # Cập nhật phần mềm
    # ------------------------------------------------------------------
    # Người dùng không phải thao tác gì (xem services/update_service.py và update_app/README.md):
    # tải ngầm định kỳ -> cài khi phần mềm thoát hoặc lần khởi động sau.
    def _periodic_update_check(self):
        """Tải ngầm bản mới rồi hẹn lượt sau."""
        if self._closing:
            return
        self.get_information_from_server()
        self.after(UPDATE_CHECK_INTERVAL_MS, self._periodic_update_check)    # ◄ tự hẹn lại sau 4 giờ

    def get_information_from_server(self):
        """
        Gọi Updater tải ngầm bản mới (nếu có) trong luồng nền, không làm treo giao diện.
        Tên hàm giữ nguyên vì tác vụ lập lịch "Kiểm tra cập nhật" gọi tới.
        """
        # Bỏ qua nếu đang đóng app, chạy mã nguồn/không có Updater, hoặc cấu hình không khớp phần mềm
        if self._closing or self._update_handed_off or not self.update_service.enabled:
            return

        # Nếu lượt tải trước chưa xong, không tạo lượt mới
        if self._update_task is not None and not self._update_task.done:
            return

        self._update_task = self.ui.tasks.submit(    # ◄ trả về đối tượng theo dõi, có thuộc tính done
            self.update_service.run_stage,           # ◄ chạy Updater.exe stage và chờ nó xong: phải ở luồng nền
            on_success=self._on_update_staged,
            on_error=lambda _error: None,       # Lỗi đã được ghi log, không làm phiền người dùng
            name="UpdateCheck",
        )
```

Hàm có hai nơi gọi: vòng hẹn giờ ở trên và tác vụ `check_for_update()` trong `src/schedule_work/builtin_tasks.py`. Việc kiểm tra `self._update_task.done` giúp hai nơi không cùng mở Updater.

### Dòng 683–694 — `_on_update_staged()`: nhận bản đã tải

```python
    def _on_update_staged(self, staged):
        """Nhận kết quả tải ngầm (trên luồng giao diện)."""
        if self._closing or staged is None:     # ◄ None: không có bản mới đang chờ cài
            return
        self._remember_update_notes(staged)     # ◄ giữ ghi chú phát hành trước, cho cả hai nhánh bên dưới
        if staged.force_restart:                # ◄ người phát hành đã đánh dấu bản vá khẩn
            # Bản vá khẩn: báo trước rồi mới khởi động lại để người dùng kịp lưu công việc.
            # Updater cài xong tự mở lại phần mềm.
            self._schedule_force_restart(staged)
        else:
            logger.info("Bản %s đã tải xong, sẽ cài khi phần mềm thoát", staged.version)
            self._remind_pending_update(staged)    # ◄ bản này đã chờ quá 24 giờ thì nhắc trên chuông
```

Hàm chạy sau MỖI lượt kiểm tra cập nhật (chu kỳ 4 giờ) mà có bản đang chờ cài, không chỉ ở lượt vừa tải xong. Hai hàm phụ bên dưới vì vậy phải chịu được việc bị gọi lặp.

### Dòng 696–712 — Giữ ghi chú phát hành và nhắc bản chờ cài quá lâu

```python
    def _remember_update_notes(self, staged):    # ◄ gọi lặp không sao: nội dung không đổi thì `remember_notes()` không ghi tệp
        """
        Giữ lại ghi chú phát hành của bản đang chờ cài: cài xong Updater xóa gói chờ, lúc đó không còn chỗ nào
        để đọc. Lần mở phần mềm sau dùng ghi chú này cho thông báo "đã cập nhật lên phiên bản mới".
        """
        # ◄ `getattr(..., "")`: đối tượng không có `notes` thì coi như không có ghi chú; tính năng phụ không được làm hỏng việc cập nhật
        self._update_journal.remember_notes(staged.version, getattr(staged, "notes", ""))

    def _remind_pending_update(self, staged):
        """
        Bản mới chỉ được cài khi phần mềm thoát. Phần mềm nằm dưới khay hệ thống nhiều ngày thì bản mới cứ
        chờ mãi: quá UPDATE_PENDING_NOTICE_HOURS giờ kể từ lúc tải xong thì nhắc người đang đăng nhập thoát
        hẳn phần mềm. Hàm được gọi ở mỗi lượt kiểm tra cập nhật; thông báo có mã cố định nên chỉ hiện một dòng.
        """
        # ◄ `setdefault`: lần đầu thấy phiên bản này thì ghi giờ hiện tại, các lần sau trả lại giờ đã ghi
        first_seen = self._staged_seen.setdefault(staged.version, time.monotonic())
        # ◄ chưa ai đăng nhập thì không có chuông để báo; chưa đủ 24 giờ thì chưa nhắc
        if self.permission is None or time.monotonic() - first_seen < UPDATE_PENDING_NOTICE_HOURS * 3600:
            return
        # ◄ thông báo `persist=False` (không ghi vào CSDL); lượt sau trùng mã nên chỉ cập nhật chính dòng đó
        app_notices.pending_update_notice(staged.version).add_to(self.notifications)
```

**Vì sao phải giữ ghi chú phát hành.** Ghi chú ("bản này sửa gì") nằm trong gói đã tải. Updater cài xong thì xóa gói. Lần mở sau, phần mềm biết mình đã lên bản mới nhưng không còn chỗ nào để đọc ghi chú. `remember_notes()` chép ghi chú vào `update_journal.json` ngay khi thấy gói, và `_install_update_on_exit()` chép thêm một lần lúc thoát, phòng khi phần mềm thoát trước lúc `_on_update_staged()` kịp chạy.

**Vì sao nhắc sau 24 giờ.** Bản mới chỉ được cài khi phần mềm thoát. Bấm nút X chỉ thu phần mềm xuống khay, nên có máy chạy nhiều tuần không thoát và bản mới cứ chờ. Thông báo này nói cho người dùng một việc họ làm được: thoát hẳn rồi mở lại. Đồng hồ tính từ lúc lần chạy này thấy gói lần đầu (`time.monotonic()`, không bị ảnh hưởng khi chỉnh giờ máy); mở lại phần mềm thì bản đó đã được cài nên không còn gì để nhắc.

Thông báo dùng `persist=False` vì nó chỉ đúng với lần chạy này của máy này: lưu vào CSDL thì người dùng sẽ thấy nó ở máy khác, nơi bản mới có thể đã được cài.

### Dòng 714–736 — `_schedule_force_restart()`: báo trước rồi khởi động lại khẩn

```python
    def _schedule_force_restart(self, staged):
        """Báo người dùng (bong bóng khay hệ thống) và hẹn giờ khởi động lại để cài bản vá khẩn."""
        if self._force_restart_pending:
            return              # Đã hẹn ở lượt kiểm tra trước
        self._force_restart_pending = True
        minutes = max(1, round(UPDATE_FORCE_RESTART_DELAY_MS / 60000))    # ◄ đổi ra phút để hiển thị, ít nhất là 1
        logger.info("Bản %s yêu cầu khởi động lại: sẽ khởi động lại sau %d phút", staged.version, minutes)
        message = (f"Đã tải bản cập nhật quan trọng {staged.version}. Phần mềm sẽ tự khởi động lại sau "
                   f"{minutes} phút, hãy lưu công việc đang làm.")
        # ◄ thử bong bóng khay trước; notify() trả False khi chưa có icon khay
        if not self.tray.notify(message, APP_NAME_SYSTEM):
            # Chưa có biểu tượng khay: đang ở màn hình đăng nhập hoặc hộp thoại cấu hình CSDL. Lúc đó cửa sổ
            # chính đang ẩn nên hộp thoại phải gắn với cửa sổ ĐANG HIỆN, nếu không người dùng không được báo
            # gì mà phần mềm vẫn tự khởi động lại. Hộp thoại chặn giao diện cho tới khi bấm OK, nhưng đồng
            # hồ vẫn tính từ lúc này.
            parent = self._visible_window()     # ◄ None: mọi cửa sổ đều ẩn, không có chỗ gắn hộp thoại
            if parent is not None:
                def show_notice():              # ◄ hàm lồng nhau, nhớ sẵn message và parent
                    try:
                        messagebox.showinfo("Cập nhật phần mềm", message, parent=parent)
                    except TclError:
                        pass    # Cửa sổ vừa đóng: bỏ qua, phần mềm vẫn khởi động lại đúng hẹn
                self.after(0, show_notice)      # ◄ để hàm này chạy xong (kể cả việc hẹn giờ bên dưới) rồi mới mở hộp thoại
        self.after(UPDATE_FORCE_RESTART_DELAY_MS, self.restart_for_update)    # ◄ hẹn giờ dù có báo được hay không
```

**Tình huống ở màn hình đăng nhập.** Bản vá khẩn có thể tải xong khi chưa ai đăng nhập. Lúc đó icon khay chưa có và cửa sổ chính đang `withdrawn`, nên hộp thoại được gắn với cửa sổ đăng nhập hoặc hộp thoại cấu hình CSDL. Người dùng luôn biết trước vì sao phần mềm sắp tự đóng.

### Dòng 738–775 — Tìm cửa sổ đang hiện, giao việc cho Updater, cài khi thoát

```python
    def _visible_window(self):                  # ◄ _schedule_force_restart() dùng để chọn cửa sổ cha cho hộp thoại
        """
        Cửa sổ đang hiện trên màn hình để gắn hộp thoại: hộp thoại cấu hình CSDL / màn hình đăng nhập nếu đang
        mở, không thì cửa sổ chính. Trả None khi mọi cửa sổ đang ẩn (chương trình nằm dưới khay hệ thống).
        """
        for window in (self._database_dialog, self._login_window, self):    # ◄ xét cửa sổ con trước, cửa sổ chính sau cùng
            if window is None:                  # ◄ cửa sổ đó hiện không mở
                continue
            try:
                if window.winfo_exists() and window.state() != "withdrawn":    # ◄ còn tồn tại và không bị ẩn
                    return window
            except TclError:                    # ◄ cửa sổ bị hủy đúng lúc đang hỏi: xét cửa sổ kế tiếp
                continue
        return None

    def restart_for_update(self):
        """Giao cho Updater cài bản đã tải rồi mở lại phần mềm; phần mềm này thoát ngay."""
        if self._closing or self._update_handed_off:
            return
        # ◄ truyền lại tham số dòng lệnh để phần mềm mở lại giống lần này
        if self.update_service.spawn_apply(relaunch=True, app_args=sys.argv[1:]):
            self._update_handed_off = True      # ◄ để lúc thoát không gọi Updater thêm lần nữa
            self.on_closing(force_close=True)   # ◄ Updater đang chờ tiến trình này kết thúc
        else:                                   # ◄ spawn_apply() trả False: không mở được Updater
            # Không giao được cho Updater (lý do đã nằm trong log): bỏ cờ để lượt kiểm tra cập nhật kế tiếp
            # báo và hẹn lại, thay vì im lặng mãi tới khi người dùng tự thoát phần mềm.
            self._force_restart_pending = False

    def _install_update_on_exit(self):
        """Phần mềm đang thoát mà có bản mới đã tải: Updater cài sau khi phần mềm tắt hẳn."""
        if self._update_handed_off:
            return
        try:
            staged = self.update_service.staged_update()    # ◄ gói đang chờ cài, None nếu không có
            if staged is not None:
                self._remember_update_notes(staged)    # ◄ lần mở sau cần ghi chú này cho thông báo "đã cập nhật"
                self._update_handed_off = self.update_service.spawn_apply(relaunch=False)    # ◄ cài xong không tự mở lại
        except Exception: # pylint: disable=broad-except
            logger.exception("Không giao được việc cài bản mới khi thoát")    # ◄ lỗi cập nhật không được chặn việc thoát
```

**Khi Updater không nhận việc.** `spawn_apply()` trả `False` (ví dụ không mở được `Updater.exe`) thì phần mềm vẫn chạy tiếp và cờ `_force_restart_pending` được hạ xuống. Lượt kiểm tra cập nhật kế tiếp (chu kỳ 4 giờ) sẽ báo và hẹn khởi động lại lần nữa. Nếu người dùng thoát trước đó, `_install_update_on_exit()` thử giao gói chờ thêm một lần.

### Dòng 777–812 — Quyền truy cập, tạo trang theo nhu cầu, gọi hook của trang

```python
    # ------------------------------------------------------------------
    # Điều hướng
    # ------------------------------------------------------------------
    def _user_can_access(self, nav_name: str) -> bool:
        """
        Lấy ra quyền hạn của người dùng với navigation hiện tại
        """
        item = self.nav_items.get(nav_name)
        if not item:                            # ◄ tên trang không tồn tại: coi như không có quyền
            return False
        return getattr(self, "permission", None) in item.required_permissions    # ◄ chưa đăng nhập là None, không nằm trong danh sách

    def _ensure_frame(self, nav_name: str):
        """
        Khởi tạo frame nếu chưa có (lazy).
        Chỉ hiển thị khi người dùng click vào nó, còn chưa click thì chưa khởi tạo
        """
        if nav_name in self.frames:             # ◄ đã mở trang này trong phiên: dùng lại, giữ nguyên nội dung
            return
        # Mọi frame nhận (parent, database_service); frame nào khai báo thêm `app_context` thì được truyền self.context
        self.frames[nav_name] = create_page(    # ◄ chỉ ghi vào từ điển khi tạo thành công
            self.nav_items[nav_name], self, self.database_service, self.context)

    def _update_nav_button_colors(self, active: str):
        """Tô màu nút đang chọn, các nút khác trong suốt."""
        self.navigation_frame.set_active(active)

    @staticmethod                               # ◄ hàm không dùng self, đặt trong lớp cho gần nơi dùng
    def _call_page_hook(frame, hook_name: str):
        """Gọi on_show/on_hide của trang nếu trang có khai báo; lỗi trong hook không làm hỏng điều hướng."""
        hook = getattr(frame, hook_name, None)  # ◄ tìm hàm theo tên, không có thì None
        if callable(hook):
            try:
                hook()
            except Exception: # pylint: disable=broad-except
                logger.exception("Lỗi %s của trang %s", hook_name, type(frame).__name__)
```

"Lazy" nghĩa là chỉ tạo khi cần. Người dùng không mở trang Cơ sở dữ liệu thì trang đó không tốn thời gian dựng hay bộ nhớ.

Kiểm tra quyền ở đây chỉ quyết định trang nào mở được trên giao diện. Quyền thật sự với dữ liệu phải do stored procedure trên SQL Server kiểm tra.

### Dòng 814–857 — `show_nav()` và `denied_function()`: chuyển trang

```python
    def show_nav(self, nav_name: str):
        """Handler duy nhất khi bấm bất kỳ nút nav nào."""
        # Kiểm tra quyền hạn người dùng
        if not self._user_can_access(nav_name):    # ◄ chốt thứ hai, phòng khi nút chưa được ẩn hoặc mã khác gọi thẳng
            logger.warning("Người dùng không có quyền truy cập vào %s", nav_name)
            return self.denied_function()

        # Đang ở đúng trang này rồi thì không cần vẽ lại
        if nav_name == self.active_nav and nav_name in self.frames:
            return None

        # Đảm bảo frame đã tồn tại. Tạo trang lỗi thì giữ nguyên trang đang xem.
        try:
            self._ensure_frame(nav_name)        # ◄ làm trước khi ẩn trang cũ, để lỗi không để lại vùng trống
        except Exception: # pylint: disable=broad-except
            logger.exception("Không tạo được trang %s", nav_name)
            messagebox.showerror("Lỗi", f"Không mở được trang \"{nav_name}\".\nXem tệp log để biết chi tiết.", parent=self)
            return None

        # Ẩn frame cũ nếu có
        previous = self.frames.get(self.active_nav) if self.active_nav else None
        if previous is not None:
            previous.grid_forget()              # ◄ gỡ khỏi lưới chứ không hủy: quay lại trang vẫn còn dữ liệu
            self._call_page_hook(previous, "on_hide")    # ◄ trang cũ có dịp tạm dừng việc đang làm định kỳ

        # Hiển thị frame. Nếu vừa đổi màn hình (DPI) mà trang này còn đang chờ co giãn ở nền thì
        # hoàn tất ngay để trang không hiện lên với tỉ lệ cũ.
        flush_pending_scaling(self)
        frame = self.frames[nav_name]
        # Hàng 1: ngay dưới thanh trên cùng (hàng 0)
        frame.grid(row=1, column=1, sticky="nsew")    # ◄ "nsew": kéo giãn đủ bốn phía
        self.active_nav = nav_name
        self.top_bar.set_title(nav_name)
        self.top_bar.close_popups()             # ◄ bảng thông báo đang mở sẽ che trang mới
        self._update_nav_button_colors(nav_name)
        self._call_page_hook(frame, "on_show")  # ◄ gọi sau khi trang đã được đặt vào lưới
        logger.info("Người dùng đã truy cập vào %s", nav_name)
        return None

    def denied_function(self):
        """
        Hiển thị thông báo từ chối truy cập khi người dùng không có quyền truy cập vào chức năng.
        """
        messagebox.showwarning("Từ chối truy cập", "Bạn không có quyền truy cập vào chức năng này!", parent=self)
```

Trang tự khai báo `on_show()` và `on_hide()` nếu cần, ví dụ nạp lại dữ liệu khi hiện và ngừng hẹn giờ khi ẩn. Không khai báo thì `App` bỏ qua.

### Dòng 859–877 — `closing` và `on_closing()`: hỏi rồi thoát

```python
    # ------------------------------------------------------------------
    # Đóng ứng dụng
    # ------------------------------------------------------------------
    @property                                   # ◄ đọc như thuộc tính (app.closing), không cần dấu ngoặc
    def closing(self) -> bool:                  # ◄ run_app() hỏi ngay sau khi tạo App
        """Ứng dụng đang hoặc đã đóng (destroy() đã được gọi)."""
        return self._closing

    def on_closing(self, force_close=False):
        """
        Đóng ứng dụng, hỏi xác nhận nếu không phải force_close.
        """
        if self._closing:
            return
        if not force_close and not messagebox.askokcancel(
                "Đóng ứng dụng", "Bạn có chắc chắn muốn thoát không?", parent=self):
            return                              # ◄ người dùng chọn Hủy
        self.destroy()

```

`closing` cho mã bên ngoài lớp đọc trạng thái thoát mà không phải chạm vào biến nội bộ `_closing`.

### Dòng 878–915 — `destroy()`: dọn dẹp một lần

```python
    def destroy(self):                          # ◄ ghi đè destroy() của Tk nên không thể thoát mà quên dọn dẹp
        """
        Mọi đường thoát (kể cả callback cũ) đều dọn tài nguyên một lần.
        """
        if self._closing:                       # ◄ run_app() luôn gọi destroy() lần nữa; lần hai dừng ở đây
            return
        self._closing = True
        self._login_generation += 1             # ◄ vô hiệu mọi kết quả đăng nhập còn trên đường tới
        self._login_pending = False
        # Phiên ngắn (không chọn ghi nhớ) chỉ sống trong lần chạy này: thu hồi trên CSDL trước khi thoát
        self._revoke_unremembered_session(self.current_auth)
        self.permission = None
        self.current_auth = None
        self.current_session_token = None

        # Dừng luồng theo dõi phiên và các luồng thông báo trước khi hủy giao diện. Chờ tối đa 1,5 giây để
        # thông báo chưa kịp lưu (vừa tới, vừa bấm "đã đọc") được ghi nốt xuống CSDL.
        self._stop_session_watch()              # ◄ luồng daemon: bật cờ dừng là đủ, không chờ nó
        self._stop_notifications(flush_timeout=1.5)    # ◄ chờ tối đa 1,5 giây cho luồng lưu thông báo ghi nốt
        self._clear_session_frames()            # ◄ cleanup() rồi hủy từng trang
        self._destroy_login_window()
        dialog, self._database_dialog = self._database_dialog, None    # ◄ hộp thoại cấu hình CSDL, nếu đang mở
        if dialog is not None:
            try:
                dialog.destroy()
            except TclError:
                pass
        # Dừng bộ lập lịch: chờ tối đa 2 giây cho công việc đang chạy dở
        try:
            self.scheduler.shutdown(wait=True, timeout=2.0)
        except Exception: # pylint: disable=broad-except
            logger.exception("Lỗi khi dừng bộ lập lịch")
        self.tray.stop()                        # ◄ gỡ icon khỏi khay, chờ luồng của nó tối đa 2 giây
        self.ui.stop()                          # ◄ bỏ các lời gọi còn trong hàng đợi giao diện
        # Có bản mới đã tải sẵn -> Updater cài ngay sau khi phần mềm tắt hẳn
        self._install_update_on_exit()
        logger.info("Kết thúc chương trình %s", APP_NAME_SYSTEM)
        super().destroy()                       # ◄ hủy cửa sổ gốc; mainloop() ở run_app() kết thúc
```

**Thứ tự dọn dẹp.** Thu hồi phiên phải làm trước khi xóa `current_auth`, vì cần token. Các trang phải `cleanup()` khi hàng đợi giao diện vẫn còn. `super().destroy()` đứng cuối vì sau đó mọi lệnh Tk đều lỗi.

Các bước chờ cộng lại có thể mất vài giây: tối đa 3 giây thu hồi phiên, 1,5 giây ghi nốt thông báo, khoảng 2 giây cho bộ lập lịch và 2 giây cho khay. Trong lúc đó cửa sổ đứng yên. Công việc tự động chạy ở luồng nền quá 2 giây thì không được chờ tiếp.

### Dòng 917–927 — `_revoke_unremembered_session()`: thu hồi phiên ngắn

```python
    def _revoke_unremembered_session(self, auth: Optional[AuthSession]) -> None:
        """
        Thu hồi token của phiên KHÔNG ghi nhớ khi thoát app (chờ tối đa 3 giây, lỗi thì bỏ qua:
        token vẫn tự hết hạn sau SESSION_DAYS). Phiên ghi nhớ giữ nguyên để lần sau tự đăng nhập.
        """
        if auth is None or auth.remembered or not auth.token:    # ◄ chưa đăng nhập, phiên cần giữ, hoặc không có token
            return
        worker = threading.Thread(target=self.auth_adapter.revoke, args=(auth.token,),
                                  name="ExitRevoke", daemon=True)    # ◄ daemon: luồng này không giữ tiến trình lại
        worker.start()
        worker.join(timeout=3.0)                # ◄ chờ xong hoặc hết 3 giây rồi thoát tiếp
```

Không gọi thẳng `revoke()` trên luồng giao diện vì khi mất mạng, lời gọi CSDL có thể chờ lâu hơn nhiều. Luồng riêng cộng với `join(timeout=...)` đặt được giới hạn 3 giây.

### Dòng 929–963 — `open_database_setup()`: điều kiện mở và trường hợp bị khóa

```python
    # ------------------------------------------------------------------
    # Cấu hình kết nối cơ sở dữ liệu (thông số chỉ lưu trên máy, không nằm trong mã nguồn)
    # ------------------------------------------------------------------
    def open_database_setup(self):
        """
        Mở hộp thoại "Cấu hình kết nối cơ sở dữ liệu".
        Được gọi khi máy chưa có cấu hình hợp lệ (lần chạy đầu tiên) hoặc khi người dùng bấm liên kết
        cấu hình trên màn hình đăng nhập. Chỉ dùng khi CHƯA đăng nhập.
        """
        if self._closing or self.permission is not None:    # ◄ đã đăng nhập thì không cho đổi CSDL giữa chừng
            return
        if self._database_dialog is not None:   # ◄ hộp thoại đang mở: đưa lên trước, không tạo cái thứ hai
            try:
                self._database_dialog.lift()
                self._database_dialog.focus_force()
            except TclError:
                pass
            return

        # Đóng màn hình đăng nhập (nếu đang mở) để không có hai cửa sổ cùng chờ nhập liệu
        self._login_generation += 1             # ◄ kết quả đăng nhập của lượt vừa đóng sẽ bị bỏ
        self._login_pending = False
        self._destroy_login_window()

        problem = self._database_problem        # ◄ lỗi cấu hình đọc được lúc khởi động; None nếu đang dùng tốt
        if configuration_locked():
            # Cấu hình nhúng trong exe / cấu hình chung của máy đã KHÓA (--lock): người dùng không sửa
            # được (tệp của họ bị bỏ qua), nên báo lỗi để liên hệ quản trị viên thay vì mở hộp thoại.
            messagebox.showerror(
                "Cấu hình kết nối",
                "Kết nối cơ sở dữ liệu do quản trị viên thiết lập sẵn trong phần mềm"
                + (f" và hiện chưa dùng được:\n{problem}" if problem else ".")
                + "\n\nHãy liên hệ quản trị viên.", parent=self)
            self._on_database_setup_cancelled()    # ◄ có CSDL thì về đăng nhập, chưa có thì thoát
            return
```

### Dòng 964–982 — `open_database_setup()`: chọn lời nhắc và mở hộp thoại

```python
        if isinstance(problem, DatabaseNotConfiguredError):    # ◄ máy mới, chưa từng cấu hình: lời nhắc hướng dẫn
            message = ("Máy này chưa được cấu hình kết nối cơ sở dữ liệu. Hãy nhập thông số do quản trị "
                       "viên cung cấp (chỉ cần làm một lần).")
        elif problem is not None:               # ◄ có cấu hình nhưng sai: nêu lý do cụ thể
            message = f"Cấu hình kết nối hiện tại chưa dùng được: {problem}"
        else:                                   # ◄ người dùng chủ động mở để đổi thông số
            message = ""
        try:
            self._database_dialog = DatabaseSetupDialog(
                self,
                settings=self._database_settings,           # ◄ điền sẵn những gì đã đọc được
                message=message,
                on_saved=self._on_database_configured,      # ◄ đã lưu thành công, nhận thông số mới
                on_cancel=self._on_database_setup_cancelled,    # ◄ đóng mà không lưu
            )
        except Exception: # pylint: disable=broad-except
            logger.exception("Không mở được hộp thoại cấu hình kết nối cơ sở dữ liệu")
            self._database_dialog = None
            self._on_database_setup_cancelled()    # ◄ không để phần mềm chạy mà không có cửa sổ nào
```

`DatabaseNotConfiguredError` là lớp con của `DatabaseConfigError`, nên phải xét trước. Đảo hai nhánh thì người dùng máy mới sẽ thấy lời báo lỗi thay cho lời hướng dẫn.

### Dòng 984–1025 — Áp thông số mới, hủy cấu hình, yêu cầu từ màn hình đăng nhập

```python
    def _on_database_configured(self, settings: DatabaseSettings):
        """Người dùng đã lưu thông số kết nối mới: tạo lại dịch vụ CSDL rồi mở màn hình đăng nhập."""
        self._database_dialog = None            # ◄ hộp thoại đã tự đóng trước khi gọi hàm này
        if self._closing:
            return
        try:
            database = MyDatabase.from_settings(settings)
        except Exception as exc: # pylint: disable=broad-except
            logger.exception("Không khởi tạo được dịch vụ cơ sở dữ liệu từ thông số vừa lưu")
            messagebox.showerror("Cấu hình kết nối", f"Không dùng được thông số vừa lưu:\n{exc}", parent=self)
            self._database_settings = settings  # ◄ giữ những gì vừa nhập để người dùng chỉ sửa chỗ sai
            self._database_problem = DatabaseConfigError(str(exc))
            self.open_database_setup()          # ◄ mở lại hộp thoại kèm lý do
            return
        self._apply_database(database, settings)
        logger.info("Đã áp dụng cấu hình kết nối cơ sở dữ liệu mới (máy chủ %s)", settings.server)
        # Cấu hình vừa đổi: cho phép thử tự đăng nhập lại bằng phiên đã ghi nhớ
        self._allow_auto_login = True
        self.open_window_login()

    def _on_database_setup_cancelled(self):
        """Đóng hộp thoại cấu hình mà không lưu: chưa có CSDL thì không thể dùng tiếp chương trình."""
        self._database_dialog = None
        if self._closing:
            return
        if self.database_service is None:
            self.on_closing(force_close=True)   # ◄ không hỏi lại, vì không có gì để dùng tiếp
        else:
            self.open_window_login()            # ◄ vẫn dùng cấu hình cũ

    def _apply_database(self, database, settings: DatabaseSettings):
        """Đổi dịch vụ CSDL dùng chung ở mọi nơi đang giữ tham chiếu tới nó."""
        self.database_service = database
        self._database_settings = settings
        self._database_problem = None
        self.auth_adapter = DatabaseAuthAdapter(database)    # ◄ adapter cũ giữ dịch vụ cũ nên phải tạo mới
        self.context.database = database        # ◄ tác vụ tự động đọc CSDL từ context

    def _request_database_setup(self, generation):
        """Liên kết "Cấu hình kết nối CSDL" trên màn hình đăng nhập (bỏ qua nếu thuộc lượt đăng nhập cũ)."""
        if generation == self._login_generation and self._login_pending:
            self.open_database_setup()
```

`_apply_database()` không phải cập nhật trang nào. Hàm chỉ chạy khi chưa đăng nhập, lúc đó `self.frames` đang rỗng; các trang tạo sau sẽ nhận dịch vụ mới. Nếu bạn thêm một đối tượng sống lâu có giữ `database_service`, hãy cập nhật nó trong hàm này.

### Dòng 1027–1060 — Đóng cửa sổ đăng nhập; mở lại cửa sổ đang có

```python
    # ------------------------------------------------------------------
    # Đăng nhập
    # ------------------------------------------------------------------
    def _destroy_login_window(self):
        """
        Đóng cửa sổ đăng nhập nếu đang mở, và đặt self._login_window = None.
        """
        window, self._login_window = self._login_window, None
        if window is not None:
            try:
                if window.winfo_exists():       # ◄ cửa sổ có thể đã tự hủy sau khi đăng nhập xong
                    window.destroy()
            except TclError:
                pass

    def open_window_login(self):
        """
        Mở cửa sổ đăng nhập nếu chưa có, hoặc đưa lên trước nếu đang mở.
        """
        if self._closing:
            return
        if self.database_service is None:
            # Chưa có kết nối CSDL thì chưa thể đăng nhập: quay về bước cấu hình
            self.open_database_setup()
            return
        if self._login_pending:                 # ◄ đang có lượt đăng nhập: không tạo cửa sổ thứ hai
            if self._login_window is not None:
                try:
                    self._login_window.deiconify()      # ◄ hiện lại nếu đang ẩn hoặc thu nhỏ
                    self._login_window.lift()           # ◄ đưa lên trên các cửa sổ khác
                    self._login_window.focus_force()    # ◄ nhận bàn phím ngay
                except TclError:
                    pass
            return
```

### Dòng 1062–1097 — Tạo `LoginWindow` và nhận kết quả

```python
        self._login_generation += 1
        generation = self._login_generation     # ◄ bản sao cục bộ: các lambda bên dưới giữ đúng số của lượt này
        self._login_pending = True

        # Callback chỉ đưa việc vào hàng đợi giao diện: an toàn cả khi LoginWindow gọi từ worker.
        try:
            self._login_window = LoginWindow(
                self,
                lambda auth: self.ui.post(self._on_login_result, generation, auth),    # ◄ đăng nhập thành công
                lambda: self.ui.post(self._on_login_closed, generation),               # ◄ người dùng đóng cửa sổ
                software_name=APP_NAME_SYSTEM,
                auto_login=self._allow_auto_login,           # ◄ True thì thử phiên đã ghi nhớ trước
                session_store=self.session_store,
                database_service=self.database_service,
                # Ẩn liên kết "⚙ Cấu hình kết nối CSDL" khi quản trị viên đã khóa cấu hình chung của máy
                on_configure_database=(
                    (lambda: self.ui.post(self._request_database_setup, generation))
                    if ALLOW_DATABASE_SETUP_FROM_LOGIN
                    and not configuration_locked() else None),
            )
            # LoginWindow có thể đã khởi tạo store khi main chưa khởi tạo được.
            self.session_store = self._login_window.store
            self._allow_auto_login = False      # ◄ chỉ tự đăng nhập một lần; các lượt sau phải nhập tay
        except Exception:
            self._login_pending = False         # ◄ gỡ cờ để lần gọi sau còn mở lại được
            raise                               # ◄ ném tiếp cho nơi gọi, không giấu lỗi

    def _on_login_result(self, generation, auth):
        """Kết quả đăng nhập từ LoginWindow; bỏ qua nếu thuộc một lượt đăng nhập cũ."""
        if generation == self._login_generation and self._login_pending:
            self.login_success(auth)

    def _on_login_closed(self, generation):
        """Người dùng đóng cửa sổ đăng nhập khi chưa đăng nhập."""
        if generation == self._login_generation and self._login_pending:
            self.close_login_window()
```

`self.ui.post(hàm, tham số...)` chỉ xếp hàng. `LoginWindow` gọi callback xong rồi tự hủy; `login_success()` chạy ở nhịp kiểm tra hàng đợi sau đó. Nhờ vậy cửa sổ đăng nhập không bị hủy ngay giữa lúc hàm của nó còn đang chạy.

### Dòng 1099–1147 — `login_success()` và `close_login_window()`

```python
    def login_success(self, auth):
        """
        Sau khi đăng nhập:
        - Lưu quyền
        - Gọi kiểm tra cập nhật
        - Ẩn/hiện các nút nav theo quyền
        - Mặc định mở tab hợp lệ đầu tiên
        """
        if self._closing or not self._login_pending:    # ◄ không còn chờ đăng nhập thì bỏ qua lời gọi thừa
            return

        # Đánh dấu đăng nhập thành công và hủy cửa sổ đăng nhập
        self._login_pending = False
        self._destroy_login_window()

        # Không trả về thông tin phiên đăng nhập thì báo lỗi
        if not isinstance(auth, AuthSession):   # ◄ chặn lỗi lập trình khi thay LoginWindow bằng bản khác
            raise TypeError("LoginWindow phải trả AuthSession")

        self.current_auth = auth                # ◄ từ đây app_context.session có giá trị
        self.current_session_token = auth.token
        self.permission = auth.permission       # ◄ chuyển phần mềm sang trạng thái "đã đăng nhập"
        # Thanh trên cùng: hiện tài khoản vừa đăng nhập; bắt đầu lấy thông báo từ máy chủ (nếu đã cấu hình)
        self.top_bar.set_user(auth.email, auth.permission)
        self._start_notifications()             # ◄ nạp thông báo đã lưu, bắt đầu lưu thông báo mới, nối máy chủ thông báo
        self._add_login_notices(auth)           # ◄ "đã cập nhật lên phiên bản mới", "đăng nhập trên thiết bị mới"
        # Từ lúc này phần mềm tự kiểm tra phiên của mình: bị đăng xuất từ xa thì về màn hình đăng nhập ngay
        self._start_session_watch()             # ◄ không có token (chưa tạo được phiên) thì hàm tự bỏ qua
        self.deiconify()                        # ◄ hiện cửa sổ chính đã ẩn từ lúc khởi tạo
        # Tạo tray_icon cho phần mềm nếu đã login thành công
        self.create_tray_icon()
        # Cập nhật phần mềm chạy ngầm định kỳ từ lúc mở ứng dụng (xem _periodic_update_check)

        # Ẩn/hiện nút theo quyền
        first_allowed = self.navigation_frame.apply_permissions(self._user_can_access)    # ◄ trả về trang đầu tiên được vào

        # Mặc định mở tab đầu tiên mà người dùng được vào
        if first_allowed:
            self.show_nav(first_allowed)
        else:
            # Không có quyền vào mục nào -> thoát
            self.denied_function()
            self.on_closing(force_close=True)

    def close_login_window(self):
        """
        Xử lý khi cửa sổ đăng nhập bị đóng mà chưa đăng nhập thành công.
        """
        self.on_closing(force_close=True)       # ◄ đóng màn hình đăng nhập nghĩa là thoát phần mềm
```

Dòng "Gọi kiểm tra cập nhật" trong docstring là mô tả cũ. Hiện việc này do `_periodic_update_check()` làm từ lúc mở phần mềm, không phụ thuộc đăng nhập.

Ví dụ với danh sách trang hiện tại: Admin được đưa vào Trang chủ, còn User và Guest vào trang Trò chuyện, vì Trang chủ chỉ dành cho Admin.

### Dòng 1149–1191 — Nút X và thu xuống khay

```python
    # ------------------------------------------------------------------
    # Ẩn/hiện cửa sổ và khay hệ thống
    # ------------------------------------------------------------------
    def on_quit(self):
        """
        Gọi khi người dùng chọn "Đóng chương trình" từ tray icon.
        """
        self.ui.post(self.on_closing, True)     # ◄ True là force_close: thoát không hỏi

    def _on_close_button(self):
        """
        Người dùng bấm nút X của cửa sổ chính.
        - CLOSE_BUTTON_ACTION = "tray": thu xuống khay hệ thống; chương trình VẪN CHẠY NỀN để thực hiện
          các tác vụ đã lập lịch (vẫn thấy tiến trình trong Task Manager - đây là chủ ý).
        - CLOSE_BUTTON_ACTION = "exit": hỏi xác nhận rồi thoát hẳn.
        """
        if CLOSE_BUTTON_ACTION == "exit":
            self.on_closing()
        else:                                   # ◄ mọi giá trị khác "exit" đều được hiểu là "tray"
            self.hide_window()

    def hide_window(self):
        """
        Ẩn cửa sổ chính, nếu chưa có tray icon thì tạo tray icon trước.
        """
        if self._closing:
            return
        if self.permission is None:             # ◄ bấm "Ẩn" ở khay khi chưa đăng nhập: đưa màn hình đăng nhập lên
            self.open_window_login()
            return
        # Không ẩn app khi chưa có icon để mở lại.
        if not self.tray.ready:
            self.create_tray_icon()             # ◄ cửa sổ vẫn mở; người dùng bấm X lần nữa khi icon đã có
            return
        self.top_bar.close_popups()
        self.withdraw()                         # ◄ biến mất cả khỏi thanh tác vụ, chỉ còn icon khay
        # Lần đầu thu xuống khay trong phiên: nhắc rằng chương trình vẫn đang chạy và cách thoát hẳn
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.notify(
                f"{APP_NAME_SYSTEM} vẫn đang chạy ở khay hệ thống để thực hiện các tác vụ đã lập lịch. "
                "Muốn thoát hẳn: bấm chuột phải vào biểu tượng rồi chọn \"Đóng chương trình\".",
                APP_NAME_SYSTEM)
```

Menu khay hiện không đi qua `on_quit()`: `TrayIcon` được giao thẳng một `lambda` gọi `on_closing(force_close=True)` và tự đưa nó qua `ui.post`. `on_quit()` chỉ còn được `quit_app_from_tray_icon()` ở khối dưới gọi.

### Dòng 1193–1227 — Khôi phục cửa sổ, tạo icon khay, khay bị lỗi

```python
    def restore_window(self):
        """
        Khôi phục cửa sổ chính (từ khay hệ thống, hoặc khi người dùng mở chương trình lần thứ hai).
        Chưa đăng nhập thì đưa cửa sổ đăng nhập lên trước.
        """
        if self._closing:
            return
        if self.permission is None:             # ◄ không bao giờ hiện cửa sổ chính khi chưa đăng nhập
            self.open_window_login()
            return
        self.deiconify()
        self.lift()
        try:
            self.focus_force()
        except TclError:
            pass

    def quit_app_from_tray_icon(self):          # ◄ tên cũ; trong src không còn nơi nào gọi
        """
        Gọi khi người dùng chọn "Đóng chương trình" từ tray icon.
        """
        self.on_quit()

    def create_tray_icon(self):
        """Gọi nhiều lần vẫn chỉ có một icon/thread hoạt động."""
        if self._closing:
            return
        self.tray.start()                       # ◄ TrayIcon tự bỏ qua nếu luồng của nó đang chạy

    def _on_tray_failed(self):
        """Không chạy được biểu tượng khay: giữ cửa sổ mở để người dùng không mất chương trình."""
        if self._closing:
            return
        self.restore_window()                   # ◄ cửa sổ có thể đang ẩn, không còn icon thì không mở lại được
        messagebox.showwarning("Khay hệ thống", "Không thể chạy biểu tượng khay. Cửa sổ được giữ mở.", parent=self)
```

### Dòng 1230–1254 — Bắt lỗi toàn cục và báo lỗi khi chưa có cửa sổ

```python
def _install_exception_hooks():
    """Ghi vào log mọi lỗi chưa được bắt ở luồng chính và các luồng nền."""
    def log_unhandled(exc_type, exc_value, exc_traceback):    # ◄ ba phần của một ngoại lệ: loại, giá trị, vết gọi
        logger.critical("Lỗi chưa được xử lý", exc_info=(exc_type, exc_value, exc_traceback))

    def log_thread_error(args):                 # ◄ luồng nền truyền một đối tượng gói sẵn các phần trên
        if args.exc_type is SystemExit:         # ◄ sys.exit() trong luồng là kết thúc bình thường
            return
        thread_name = args.thread.name if args.thread is not None else "?"    # ◄ biết lỗi ở luồng nào
        logger.error("Lỗi chưa được xử lý trong luồng %s", thread_name,
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = log_unhandled              # ◄ Python gọi khi luồng chính chết vì ngoại lệ
    threading.excepthook = log_thread_error     # ◄ Python gọi khi một luồng threading chết vì ngoại lệ


def _show_fatal_error(message: str):
    """Báo lỗi nghiêm trọng lúc khởi động (khi chưa có cửa sổ chính)."""
    try:
        root = tkinter.Tk()                     # ◄ cửa sổ gốc tạm, vì hộp thoại cần một cửa sổ cha
        root.withdraw()                         # ◄ chỉ cho thấy hộp thoại, không thấy cửa sổ trống
        messagebox.showerror(APP_NAME_SYSTEM, message, parent=root)
        root.destroy()
    except Exception: # pylint: disable=broad-except
        logger.exception("Không hiển thị được hộp thoại báo lỗi khởi động")
```

Có ba lưới bắt lỗi, mỗi lưới lo một nơi: `report_callback_exception()` cho hàm do Tk gọi, `sys.excepthook` cho luồng chính, `threading.excepthook` cho luồng nền. Hai hook ở đây chỉ ghi nhật ký; người dùng không thấy hộp thoại nào.

### Dòng 1257–1273 — `_discard_broken_window()`: hủy cửa sổ dở dang

```python
def _discard_broken_window():                   # ◄ run_app() gọi khi App(...) ném ngoại lệ
    """
    App.__init__() lỗi giữa chừng: hủy cửa sổ dở dang để nó không nằm trơ trên màn hình cạnh hộp thoại báo
    lỗi, và để bộ lập lịch (nếu đã chạy) dừng lại.
    """
    # ◄ tkinter tự nhớ cửa sổ gốc đầu tiên ở biến này; phải lấy ở đây vì App(...) lỗi nên run_app() không có biến app
    root = getattr(tkinter, "_default_root", None)
    if root is None:                            # ◄ lỗi trước cả lúc tạo cửa sổ: không có gì để hủy
        return
    try:
        root.destroy()              # App.destroy(): dọn đầy đủ nếu lỗi xảy ra ở cuối __init__
    except Exception: # pylint: disable=broad-except
        # Lỗi xảy ra sớm nên App.destroy() thiếu thứ để dọn: hủy thẳng cửa sổ bằng lớp cơ sở
        logger.debug("Không dọn được cửa sổ dở dang theo cách đầy đủ, hủy trực tiếp", exc_info=True)
        try:
            # ◄ gọi destroy() của lớp cơ sở, bỏ qua bản ghi đè trong App vừa lỗi
            (ctk.CTk if isinstance(root, ctk.CTk) else tkinter.Tk).destroy(root)
        except Exception: # pylint: disable=broad-except
            logger.debug("Không hủy được cửa sổ dở dang", exc_info=True)    # ◄ đành để lại; chương trình sắp kết thúc
```

Hủy cửa sổ cũ trước còn để `_show_fatal_error()` tạo được cửa sổ gốc tạm của riêng nó.

### Dòng 1276–1295 — `run_app()`: chặn mở hai lần, cài bản mới đang chờ

```python
def run_app():
    """
    Kiểm tra xem ứng dụng đã chạy chưa, nếu đã chạy thì không mở lại.
    Nếu chưa chạy thì mở ứng dụng.
    """
    # Cờ nội bộ do Updater thêm vào; gỡ khỏi sys.argv để không truyền tiếp cho lần mở lại sau
    skip_update = pop_skip_update_flag(sys.argv)
    try:
        # APP_MUTEX_NAME giống như ID của ứng dụng, nếu mở 1 ID 2 lần là bị chặn
        with single_instance(APP_MUTEX_NAME):   # ◄ giữ mutex tới khi khối with kết thúc; đã có thì ném AlreadyRunningError
            # Chỉ cấu hình logging khi chắc chắn đây là phiên duy nhất.
            # Đổi thành logging.DEBUG khi cần xem log chi tiết.
            setup_logging(logging.INFO)
            _install_exception_hooks()

            # Có bản mới đã tải sẵn (ví dụ lần trước máy bị tắt ngang) -> cài trước khi mở giao diện.
            # Updater chờ tiến trình này thoát, cài xong tự mở lại phần mềm. Khi Updater cài lỗi, nó
            # mở lại phần mềm kèm --skip-update để không lặp lại vòng này.
            if apply_on_startup(_load_update_service(), sys.argv[1:], skip=skip_update):
                return 0                        # ◄ đã giao cho Updater; phải thoát ngay để nó thay được tệp
```

Mutex là một đối tượng có tên do Windows quản lý, dùng ở đây như tấm biển "đang có người". Tên bắt đầu bằng `Local\` nên chỉ có tác dụng trong một phiên đăng nhập Windows: hai người dùng trên cùng máy vẫn mở được mỗi người một bản. Khi tiến trình chết đột ngột, Windows tự gỡ mutex nên không có chuyện kẹt lại.

### Dòng 1297–1316 — `run_app()`: đọc cấu hình CSDL

```python
            # Thông số kết nối CSDL không nằm trong mã nguồn. Thứ tự nạp (services/db_config.py):
            #   biến môi trường/.env  >  tệp của máy trong %APPDATA%  >  tệp mặc định đi kèm chương trình
            # Chưa có cấu hình hợp lệ (lần chạy đầu tiên, đổi máy, mật khẩu không giải mã được...) thì
            # ứng dụng mở hộp thoại "Cấu hình kết nối cơ sở dữ liệu" thay cho màn hình đăng nhập.
            database_settings, database_problem = DatabaseSettings.load_draft()    # ◄ .env cũng được nạp ở đây, trừ khi cấu hình bị khóa
            database_service = None
            if database_problem is None:
                try:
                    database_service = MyDatabase.from_settings(database_settings)
                except Exception as exc: # pylint: disable=broad-except
                    # Lỗi không sửa được bằng hộp thoại cấu hình (ví dụ máy chưa cài ODBC Driver)
                    logger.exception("Không khởi tạo được dịch vụ cơ sở dữ liệu")
                    _show_fatal_error(
                        "Không thể khởi động phần mềm.\n"
                        f"{exc}\n\n"
                        "Hãy kiểm tra ODBC Driver for SQL Server và cấu hình kết nối cơ sở dữ liệu.")
                    return 1                    # ◄ mã thoát khác 0: khởi động thất bại
            else:
                logger.warning("Chưa có cấu hình kết nối cơ sở dữ liệu dùng được: %s", database_problem)

```

Chú thích gốc chỉ nêu ba nguồn cấu hình. `load_draft()` còn đọc cấu hình chung của máy (`--provision-db`) và cấu hình nhúng trong exe; thứ tự đầy đủ xem [14a_cau_hinh_csdl.md](14a_cau_hinh_csdl.md).

`main.py` không gọi thẳng hàm nạp `.env`. `load_env_files()` trong `src/core/env.py` được `load_draft()` gọi khi cấu hình không bị quản trị viên khóa, và cũng được gọi khi có mã đọc biến môi trường lần đầu qua `core.env`.

### Dòng 1317–1347 — `run_app()`: tạo `App`, chạy vòng lặp giao diện

```python
            try:
                app = App(database_service, database_settings=database_settings,    # ◄ dựng cửa sổ chính và mọi dịch vụ
                          database_problem=database_problem)
            except Exception as exc: # pylint: disable=broad-except
                # Lỗi khi dựng cửa sổ chính (thiếu tệp ảnh, một thành phần giao diện lỗi...). Không bắt ở đây
                # thì chương trình tắt im lặng: người dùng nhấp đúp mà không thấy gì, chỉ có dòng trong log.
                logger.exception("Không khởi tạo được cửa sổ chính")
                _discard_broken_window()        # ◄ hủy cửa sổ dở dang trước khi hiện hộp thoại lỗi
                _show_fatal_error(
                    "Không thể khởi động phần mềm.\n"
                    f"{type(exc).__name__}: {exc}\n\n"
                    "Chi tiết nằm trong tệp log. Hãy liên hệ bộ phận IT.")
                return 1                        # ◄ mã thoát khác 0: khởi động thất bại
            if app.closing:                     # ◄ App tự đóng ngay trong __init__()
                # Ứng dụng đã tự đóng ngay trong lúc khởi tạo: cấu hình CSDL bị khóa mà không dùng được
                # (người dùng đã được báo bằng hộp thoại). Cửa sổ không còn nên không chạy vòng lặp sự kiện.
                return 1
            # Lắng nghe yêu cầu "hiện cửa sổ" từ lần mở chương trình thứ hai
            activation = ActivationSignal(ACTIVATION_SIGNAL_NAME)
            activation.listen(lambda: app.ui.post(app.restore_window))    # ◄ callback ở luồng nền nên phải qua hàng đợi
            try:
                app.mainloop()                  # ◄ đứng ở đây suốt thời gian phần mềm chạy
            finally:
                activation.close()              # ◄ dừng luồng lắng nghe, trả lại handle cho Windows
                app.destroy()                   # ◄ đã dọn rồi thì không làm gì; chưa dọn (có lỗi) thì dọn ở đây
    except AlreadyRunningError as exc:
        # Phiên khác đang chạy (thường đang ẩn dưới khay hệ thống): yêu cầu nó hiện cửa sổ lên
        if not ActivationSignal.notify(ACTIVATION_SIGNAL_NAME):    # ◄ False: phiên kia chưa tạo xong kênh báo hiệu
            print(exc)
        return 0                                # ◄ mở lần hai không phải lỗi nên mã thoát vẫn là 0
    return 0
```

Hai lối ra bằng mã 1 ở đây khác nhau ở chỗ ai báo cho người dùng. `App(...)` ném lỗi thì `run_app()` phải tự hiện hộp thoại. `app.closing` là `True` thì `open_database_setup()` đã báo rồi, nên chỉ cần thoát lặng lẽ.

### Dòng 1349–1377 — Khối `__main__`: chọn việc theo tham số dòng lệnh

```python
# Ví dụ chạy thử:
if __name__ == "__main__":                      # ◄ chỉ đúng khi tệp được chạy trực tiếp, không đúng khi bị import
    multiprocessing.freeze_support()            # ◄ bản exe cần dòng này để tiến trình con không mở thêm phần mềm
    # Lệnh quản trị cấu hình kết nối dùng chung cho cả máy (không mở giao diện), ví dụ:
    #   DucQuan.exe --provision-db D:\db_provision.json --lock      (cần Run as administrator)
    #   DucQuan.exe --show-machine-db  |  DucQuan.exe --remove-machine-db
    # Xem services/db_machine_config.py.
    # Updater chạy thử bản mới ngay sau khi thay tệp (xem services/update_service.py): chỉ kiểm tra
    # mọi module/trang/ảnh nạp được rồi thoát, KHÔNG mở giao diện, không chạm CSDL.
    if SELF_TEST_FLAG in sys.argv[1:]:          # ◄ --update-self-test; xét đầu tiên, trước cả mutex
        sys.exit(run_self_test(                 # ◄ mã 0 = đạt, 1 = thiếu tài nguyên hoặc trang không nạp được
            resources=[path for path in IMAGE.values() if isinstance(path, str)],    # ◄ mọi ảnh khai báo trong constants.py
            loaders=[item.frame_loader for item in build_nav_items().values() if item.frame_loader]))    # ◄ các trang nạp muộn
    if db_machine_config.wants_cli(sys.argv[1:]):    # ◄ có một trong ba lệnh cấu hình CSDL của máy
        # redirect_std=False: kết quả phải hiện trên cửa sổ dòng lệnh, không chỉ trong tệp log
        setup_logging(logging.INFO, redirect_std=False)
        sys.exit(db_machine_config.run_cli(sys.argv[1:]))    # ◄ chạy lệnh rồi thoát với mã kết quả của nó
    # Lệnh quản trị kho khóa bí mật dùng chung cho cả máy (mật khẩu email, tài khoản dịch vụ...), ví dụ:
    #   DucQuan.exe --provision-secrets D:\secrets_provision.json --delete-source   (cần Run as administrator)
    #   DucQuan.exe --show-machine-secrets  |  DucQuan.exe --remove-machine-secrets
    # Xem services/secret_cli.py và docs/HUONG_DAN_KHOA_BI_MAT.md.
    if secret_cli.wants_cli(sys.argv[1:]):      # ◄ có một trong ba lệnh kho khóa bí mật
        setup_logging(logging.INFO, redirect_std=False)
        sys.exit(secret_cli.run_cli(sys.argv[1:]))
    # Tắt hỗ trợ HIGH DPI của customtkinter, tuy nhiên nếu kích thước màn hình lớn hơn 100% khiến giao diện bị mờ
    # chức năng này tự động bật, và có thể làm co giãn kích thước theo độ phân giải màn hình, cũng gây ra lỗi chữ bé hơn trong các treeview được đặt vào frame
    # ctk.deactivate_automatic_dpi_awareness()
    # Kiểm tra xem ứng dụng đã chạy chưa, nếu đã chạy thì không mở lại
    sys.exit(run_app())                         # ◄ không có lệnh nào: mở giao diện; giá trị trả về là mã thoát
```

Ba nhánh dòng lệnh đều đứng trước `run_app()` nên không đụng tới mutex. Quản trị viên cấp cấu hình được cả khi phần mềm đang mở; phần mềm đang mở chỉ thấy cấu hình mới ở lần khởi động sau. Khi chạy từ mã nguồn, thay `DucQuan.exe` bằng `python src/main.py`.

**Tóm tắt luồng chạy**

- Khối `__main__` xét ba nhóm lệnh dòng lệnh; không có lệnh nào thì gọi `run_app()`.
- `run_app()` giữ mutex, bật nhật ký, cài gói cập nhật đang chờ (nếu có thì thoát ngay), đọc cấu hình CSDL rồi tạo `App`. Dựng `App` lỗi, hoặc `App` tự đóng ngay lúc khởi tạo, thì trả 1 và không chạy `mainloop()`.
- `App.__init__()` tạo cửa sổ ẩn, dịch vụ, bộ lập lịch, thông báo, thanh điều hướng và khay; sau đó mở màn hình đăng nhập hoặc hộp thoại cấu hình CSDL.
- Đăng nhập xong: `LoginWindow` → `ui.post` → `_on_login_result()` → `login_success()` → hiện cửa sổ, bật nguồn thông báo và icon khay → `show_nav()` mở trang đầu tiên có quyền.
- Bấm nút trang: `show_nav()` kiểm tra quyền, tạo trang nếu chưa có, ẩn trang cũ, hiện trang mới.
- Đăng xuất: xóa phiên trên máy, dừng thông báo, hủy mọi trang, mở lại màn hình đăng nhập, thu hồi token ở luồng nền.
- Nút X mặc định chỉ ẩn cửa sổ; phần mềm và bộ lập lịch vẫn chạy. Mở exe lần nữa sẽ gọi `restore_window()` ở phiên đang chạy.
- Thoát hẳn: `on_closing()` → `destroy()` dọn từng phần → Updater cài bản mới nếu có → `mainloop()` kết thúc → `run_app()` trả 0.

**Lưu ý khi sửa tệp này**

- Thứ tự trong `App.__init__()` có ràng buộc: `self.ui` phải có trước bộ lập lịch và khay; `self.notifications` trước `TopBar`; `self.context` trước `ScheduledTaskManager`.
- Hàm gọi từ luồng nền (bộ lập lịch, khay, `ActivationSignal`) không được chạm vào widget. Hãy đưa việc qua `self.ui.post(...)`.
- Thêm tài nguyên cần dọn (luồng, kết nối, cửa sổ) thì dọn trong `destroy()`, trước `super().destroy()`, và bọc `try/except` để một lỗi không chặn các bước sau.
- Thêm trang mới thì sửa `src/gui/navigation.py`, không cần sửa tệp này.
