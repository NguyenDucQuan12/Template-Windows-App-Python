# Trang backup: phần khung chung và các mục nhỏ

Nhóm này gồm gói `gui/backup_page` ở phần khung chung (`__init__`, lớp nền `BackupFrame`) cùng ba mục nhỏ: Kết nối, Database, Logs, và tệp `utils/app_config.py` đọc/ghi cấu hình JSON của trang backup. Các mục lớn hơn (Dashboard, Lịch backup, Restore, Giám sát, quản trị CSDL) nằm ở tài liệu khác. Trang tổng `DatabasePage` (xem tài liệu 07a) tạo các khung con khi người dùng mở lần đầu.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/backup_page/__init__.py`](../../src/gui/backup_page/__init__.py) | 21 | Xuất bảy khung con của trang Cơ sở dữ liệu |
| [`src/gui/backup_page/base.py`](../../src/gui/backup_page/base.py) | 45 | Lớp nền `BackupFrame` cho mọi khung con |
| [`src/gui/backup_page/connection_frame.py`](../../src/gui/backup_page/connection_frame.py) | 288 | Mục "Kết nối": nhập thông số SQL Server, thử kết nối, chọn CSDL đưa vào danh sách backup |
| [`src/gui/backup_page/databases_frame.py`](../../src/gui/backup_page/databases_frame.py) | 33 | Mục "Database": vỏ bọc `DatabaseAdminFrame` |
| [`src/gui/backup_page/logs_frame.py`](../../src/gui/backup_page/logs_frame.py) | 273 | Mục "Logs": lịch sử sao lưu đọc từ msdb của SQL Server |
| [`src/utils/app_config.py`](../../src/utils/app_config.py) | 112 | Đọc/ghi tệp JSON cấu hình của trang backup (mã hóa mật khẩu Task Scheduler) |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/backup_page/__init__.py`

**Vai trò.** Biến thư mục `backup_page` thành gói Python và gom bảy lớp khung con vào một chỗ để `src/gui/database_window.py` chỉ cần viết `from gui.backup_page import (...)`. Tệp không có logic; thêm một khung con mới thì phải thêm cả vào đây.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| import 7 lớp frame | 5–11 | Nhập lớp từ từng tệp con |
| `__all__` | 13–21 | Danh sách tên công khai của gói |

### Dòng 1–4 — Docstring của gói

```python
"""
Các khung con của trang "Cơ sở dữ liệu" (xem gui/database_window.py).
Mỗi khung kế thừa gui.backup_page.base.BackupFrame và nhận (parent, owner_page).
"""
```

Docstring chốt quy ước: mọi khung kế thừa `BackupFrame` (`gui/backup_page/base.py`) và nhận `(parent, owner_page)`.

### Dòng 5–11 — Nhập các lớp khung con

```python
# ◄ tổng quan (`dashboard_frame.py`, ngoài phạm vi tài liệu này)
from .dashboard_frame import DashboardFrame
from .connection_frame import ConnectionFrame    # ◄ mục Kết nối (giải thích ở phần sau của tài liệu này)
from .databases_frame import DatabasesFrame    # ◄ mục Database, vỏ bọc của `DatabaseAdminFrame`
from .schedule_frame import ScheduleFrame    # ◄ mục Lịch backup (`schedule_frame.py`)
from .restore_frame import RestoreFrame    # ◄ mục Restore (`restore_frame.py`)
from .logs_frame import LogsFrame    # ◄ mục Logs: lịch sử sao lưu
from .monitor_frame import MonitorFrame    # ◄ mục Giám sát (`monitor_frame.py`)
```

Dấu chấm đầu (`.dashboard_frame`) là import tương đối: cùng gói `gui.backup_page`. Python nạp cả bảy tệp ngay khi gói được import, nên một lỗi cú pháp ở bất kỳ tệp nào cũng làm hỏng việc mở trang Cơ sở dữ liệu.

### Dòng 13–21 — `__all__`

```python
# ◄ quy định tên nào được xuất khi ai đó viết `from gui.backup_page import *`, đồng thời là danh sách chính thức của gói
__all__ = [
    "DashboardFrame",
    "ConnectionFrame",
    "DatabasesFrame",
    "ScheduleFrame",
    "RestoreFrame",
    "LogsFrame",
    "MonitorFrame",
]
```

**Tóm tắt luồng chạy**
- `database_window.py` import gói -> Python chạy `__init__.py` -> nạp lần lượt bảy tệp khung con.
- `_PAGE_CLASSES` trong `database_window.py` dùng các lớp này để tạo trang con khi người dùng mở mục lần đầu.

**Lưu ý khi sửa tệp này**
- Thêm khung mới: thêm dòng import ở đây, thêm tên vào `__all__`, rồi đăng ký ở `_PAGE_CLASSES`/`_nav_defs` của `database_window.py`.

---

## `src/gui/backup_page/base.py`

**Vai trò.** `BackupFrame` kế thừa `BasePage` (`src/gui/base_page.py`) và bổ sung ba thứ riêng của trang Cơ sở dữ liệu: tham chiếu `self.owner` (trang `DatabasePage` giữ trạng thái chung), thuộc tính `self.sql` (phiên SQL Server dùng chung) và hàm `require_connection()`. Mọi khung trong `gui/backup_page/` kế thừa lớp này; `database_window.py` tạo chúng bằng `page_class(self.content, self)`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `NOT_CONNECTED_MESSAGE` | 13 | Câu nhắc chưa kết nối, dùng chung |
| `BackupFrame.__init__` | 19–22 | Gọi `BasePage` và lưu `owner` |
| `sql`, `loading_anchor()`, `require_connection()` | 24–39 | Truy cập kết nối, nơi hiện màn hình chờ, kiểm tra kết nối |
| `on_connection_changed()`, `on_databases_changed()` | 41–45 | Điểm móc rỗng để lớp con ghi đè |

### Dòng 1–9 — Docstring đầu tệp

```python
"""
Lớp cơ sở cho các khung con của trang "Cơ sở dữ liệu".

Mọi khung con:
- nhận (parent, owner_page) như trước; `self.owner` là DatabasePage chứa state dùng chung;
- truy cập SQL Server qua `self.sql` (services.sql_server_session.SqlServerSession):
  mỗi thao tác mở một connection ngắn hạn trong LUỒNG NỀN rồi tự đóng;
- thừa hưởng từ BasePage: run_async(), ui(), show_loading(), later(), debounce(), cleanup().
"""
```

Nhắc ba quy ước: có `self.owner`; truy cập SQL qua `self.sql` với connection ngắn hạn trong LUỒNG NỀN; các tiện ích nền (`run_async`, `ui`, `later`, `debounce`...) thừa hưởng từ `BasePage`.

### Dòng 10–13 — Import và câu nhắc chưa kết nối

```python
from gui.base_page import BasePage    # ◄ lớp nền chung của mọi trang
# ◄ kiểu của phiên kết nối (để gợi ý kiểu trả về của `sql`)
from services.sql_server_session import SqlServerSession

# ◄ câu dùng ở `require_connection()` và `LogsFrame`; hằng số để mọi nơi hiện cùng một nội dung
NOT_CONNECTED_MESSAGE = "Chưa kết nối SQL Server. Hãy kết nối ở mục \"Kết nối\" trước."
```

### Dòng 16–22 — `BackupFrame.__init__`

```python
class BackupFrame(BasePage):    # ◄ khung con của trang Cơ sở dữ liệu
    """Khung con của trang Cơ sở dữ liệu."""

    def __init__(self, parent, owner_page, **frame_kwargs):
        # ◄ truyền xuống `BasePage`: `db` lấy từ `owner_page.db`, ngữ cảnh ứng dụng từ `owner_page.context`; `getattr` với mặc định `None` phòng khi trang chủ thiếu thuộc tính
        super().__init__(parent, getattr(owner_page, "db", None),
                         # ◄ `**frame_kwargs` cho phép lớp con chuyển thêm tham số cho `CTkFrame`
                         app_context=getattr(owner_page, "context", None), **frame_kwargs)
        # ◄ `DatabasePage`: nơi có cấu hình, tập CSDL đã chọn, phiên kết nối
        self.owner = owner_page   # DatabasePage: cấu hình, danh sách DB đã chọn, phiên kết nối
```

### Dòng 24–39 — `sql`, `loading_anchor()` và `require_connection()`

```python
    @property    # ◄ cho phép dùng `self.sql` như một thuộc tính chỉ đọc
    def sql(self) -> SqlServerSession:
        """Phiên kết nối SQL Server dùng chung của trang Cơ sở dữ liệu."""
        # ◄ không tạo phiên mới: dùng phiên của trang chủ nên mọi mục thấy cùng một kết nối
        return self.owner.sql

    # ◄ `BasePage.loading_anchor` mặc định là cả cửa sổ; ở đây đổi thành vùng nội dung
    def loading_anchor(self):
        """Màn hình chờ nằm giữa vùng nội dung (không che thanh điều hướng)."""
        # ◄ `self.parent` là khung nội dung bên phải, nên màn hình chờ chỉ phủ vùng này, không phủ thanh bên
        return self.parent

    def require_connection(self, notify: bool = True) -> bool:
        """True nếu đã kết nối SQL Server; chưa thì (tùy chọn) nhắc người dùng."""
        # ◄ `is_configured` chỉ đúng sau khi `ConnectionFrame` kết nối thành công
        if self.sql.is_configured:
            return True
        if notify:    # ◄ `notify=True`: hiện hộp thoại nhắc; `False`: im lặng (dùng khi tự nạp dữ liệu)
            self.show_warning("Chưa kết nối", NOT_CONNECTED_MESSAGE)    # ◄ cảnh báo cho người dùng
        return False    # ◄ báo cho nơi gọi biết không được chạy tiếp
```

Điểm đáng chú ý: `loading_anchor()` trả `self.parent`. Màn hình chờ `ModalLoadingPopup` (xem `gui/base_page.py`) nằm giữa widget này; vì `parent` là vùng nội dung chứ không phải cửa sổ, thanh điều hướng chính và thanh bên trái vẫn hiển thị rõ.

### Dòng 41–45 — Hai điểm móc rỗng

```python
    # ◄ `DatabasePage.notify_connection_changed()` gọi hàm này trên mọi trang con đã tạo
    def on_connection_changed(self) -> None:
        """Được gọi khi người dùng kết nối (lại) tới SQL Server. Lớp con ghi đè nếu cần nạp lại dữ liệu."""

    # ◄ `DatabasePage.notify_databases_changed()` gọi hàm này khi danh sách CSDL được chọn đổi
    def on_databases_changed(self) -> None:
        """Được gọi khi danh sách CSDL được chọn để backup thay đổi. Lớp con ghi đè nếu cần."""
```

Thân hàm chỉ có docstring nên không làm gì: lớp con muốn nạp lại dữ liệu thì ghi đè (ví dụ `LogsFrame.on_connection_changed`).

**Tóm tắt luồng chạy**
- `DatabasePage._get_page` tạo khung con -> `BackupFrame.__init__` gọi `BasePage.__init__` rồi gán `self.owner`.
- Khung con gọi `self.require_connection()` trước mọi thao tác SQL; chưa kết nối thì dừng.
- Khung con dùng `self.sql.query/execute/connect` trong hàm chạy qua `self.run_async(...)`.
- Khi kết nối hoặc danh sách CSDL đổi, `DatabasePage` gọi lại hai hàm điểm móc.

**Lưu ý khi sửa tệp này**
- `self.sql` luôn trỏ tới `owner.sql`, đừng lưu bản sao vào biến riêng vì phiên có thể được `configure`/`clear` lại.
- Lớp con ghi đè `cleanup()` phải gọi `super().cleanup()` (quy ước của `BasePage`).

---

## `src/gui/backup_page/connection_frame.py`

**Vai trò.** `ConnectionFrame` là mục đầu tiên của trang Cơ sở dữ liệu (`DatabasePage.show_page("Connection")` mở nó mặc định). Người dùng chọn ODBC Driver, nhập máy chủ và tài khoản, bấm Kết nối; thành công thì thông số được ghi vào `self.sql` (`SqlServerSession` trong `src/services/sql_server_session.py`) để mọi mục khác dùng chung, rồi nạp danh sách CSDL của máy chủ. Người dùng chọn CSDL và bấm thêm để đưa vào `owner.selected_databases`. Thông số (trừ mật khẩu) được lưu vào cấu hình qua `owner.save_config()`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `_LIST_DATABASES_SQL` | 19–24 | Câu truy vấn liệt kê CSDL người dùng |
| `ConnectionFrame.__init__` | 33–46 | Bố cục chung, tiêu đề, dựng hai khung |
| `_build_login_form()` | 49–110 | Biểu mẫu đăng nhập bên trái |
| `_build_database_list()` | 112–141 | Bảng danh sách CSDL bên phải |
| `_toggle_auth()`, `insert_status()` | 144–157 | Khóa ô tài khoản, ghi trạng thái |
| `_do_connect()` | 159–206 | Kiểm tra đầu vào, lưu cấu hình, thử kết nối nền |
| `_on_connected()`, `_on_connect_failed()` | 208–231 | Kết quả thử kết nối |
| `_refresh_dbs()`, `_on_list_failed()`, `insert_database_into_treeview()` | 233–264 | Nạp danh sách CSDL |
| `_add_selected()` | 266–288 | Thêm CSDL chọn vào danh sách backup |

### Dòng 1–6 — Docstring đầu tệp

```python
"""
Mục "Kết nối": nhập thông số, kiểm tra kết nối tới SQL Server và chọn CSDL đưa vào danh sách backup.

Kết nối thành công thì thông số được ghi vào `owner.sql` (SqlServerSession) để mọi mục khác dùng chung.
Mật khẩu chỉ nằm trong bộ nhớ, không ghi ra tệp cấu hình.
"""
```

Cam kết quan trọng: mật khẩu chỉ nằm trong bộ nhớ, không ghi ra tệp cấu hình.

### Dòng 7–31 — Import, câu truy vấn, hằng số màu và khai báo lớp

```python
import logging    # ◄ thư viện chuẩn: ghi nhật ký
from typing import List    # ◄ gợi ý kiểu

import customtkinter as ctk    # ◄ CustomTkinter

from gui.backup_page.base import BackupFrame    # ◄ lớp nền của khung con
# ◄ `LogBox` hộp văn bản chỉ đọc; `create_table` tạo Treeview; `replace_rows` thay toàn bộ dòng
from gui.widgets import LogBox, create_table, replace_rows
# ◄ `SqlConnectionInfo`: thông số kết nối; `describe_sql_error`: diễn giải lỗi ODBC
from services.sql_server_session import SqlConnectionInfo, describe_sql_error
from utils.utils import get_odbc_drivers_for_sql_server    # ◄ liệt kê ODBC Driver đã cài

logger = logging.getLogger(__name__)    # ◄ logger của tệp

# ◄ câu SQL cố định, không ghép dữ liệu người dùng nên không có nguy cơ chèn mã (SQL injection)
_LIST_DATABASES_SQL = """
    SELECT name, state_desc, recovery_model_desc
    FROM sys.databases
    # ◄ `database_id > 4`: bỏ 4 CSDL hệ thống (master=1, tempdb=2, model=3, msdb=4)
    WHERE database_id > 4  -- Các DB có id <= 4 là DB gốc: master, tempdb, model, msdb
    ORDER BY name ASC
"""

STATUS_PENDING_COLOR = "#f59e0b"    # ◄ màu cam cho trạng thái đang chờ/lỗi
STATUS_OK_COLOR = "#22c55e"    # ◄ màu xanh cho trạng thái đã kết nối


class ConnectionFrame(BackupFrame):    # ◄ khung con, kế thừa `BackupFrame`
    """Khung kết nối SQL Server và danh sách Database của máy chủ."""
```

### Dòng 33–46 — `__init__`: bố cục và dựng hai khung

```python
    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)    # ◄ gọi `BackupFrame.__init__` (gắn `owner`)

        self.grid_rowconfigure(1, weight=1)    # ◄ hàng 1 (hai khung chính) giãn dọc
        self.grid_columnconfigure(1, weight=1)    # ◄ cột 1 (danh sách CSDL) giãn ngang

        # ◄ tiêu đề của mục
        ctk.CTkLabel(self, text="Kết nối SQL Server", font=ctk.CTkFont(size=18, weight="bold"))\
            .grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        self._build_login_form()    # ◄ dựng biểu mẫu đăng nhập (cột 0)
        self._build_database_list()    # ◄ dựng danh sách CSDL (cột 1)

        # Ẩn hiện ô nhập tài khoản đăng nhập SQL Server
        self._toggle_auth()    # ◄ khóa ô tài khoản nếu kiểu đăng nhập đã lưu là Windows
```

### Dòng 48–69 — `_build_login_form()`: chọn ODBC Driver

```python
    # ----------------- dựng giao diện -----------------
    def _build_login_form(self):
        """Frame thông tin đăng nhập bên trái."""
        # ◄ phần cấu hình `connection` đã lưu (luôn có nhờ `load_config`)
        connection = self.owner.settings["connection"]

        login_frame = ctk.CTkFrame(self)    # ◄ khung bên trái
        login_frame.grid(row=1, column=0, padx=16, pady=8, sticky="nsew")
        login_frame.grid_columnconfigure(1, weight=1)    # ◄ cột 1 (ô nhập) giãn
        login_frame.grid_rowconfigure(6, weight=1)    # ◄ hàng 6 (hộp trạng thái) giãn dọc

        # Driver
        # ◄ nhãn ODBC Driver
        ctk.CTkLabel(login_frame, text="ODBC Driver:").grid(row=0, column=0, padx=(12, 8), pady=6, sticky="w")
        # ◄ dùng danh sách đã đọc sẵn ở `DatabasePage`, nếu rỗng thì đọc lại
        drivers = self.owner.odbc_drivers or get_odbc_drivers_for_sql_server()
        # Tạo combobox để người dùng lựa chọn driver
        # ◄ ô xổ xuống chọn driver
        self.cbo_driver = ctk.CTkComboBox(login_frame, values=drivers, width=260)
        self.cbo_driver.grid(row=0, column=1, padx=8, pady=6, sticky="w")
        if drivers:    # ◄ có driver trên máy
            # Ưu tiên driver đã lưu nếu còn cài trên máy; nếu không lấy bản mới nhất
            saved_driver = connection.get("driver")    # ◄ driver đã lưu ở lần trước
            # ◄ dùng driver đã lưu nếu còn cài; không thì lấy phần tử cuối (danh sách sắp theo số phiên bản tăng dần nên là bản mới nhất)
            self.cbo_driver.set(saved_driver if saved_driver in drivers else drivers[-1])
        else:
            self.cbo_driver.set("")    # ◄ không có driver nào: để trống, `_do_connect()` sẽ nhắc cài
```

Danh sách driver do `get_odbc_drivers_for_sql_server()` trong `src/utils/utils.py` trả, sắp theo SỐ phiên bản (17 trước 18), nên `drivers[-1]` đúng là bản mới nhất.

### Dòng 71–89 — Máy chủ và kiểu đăng nhập

```python
        # Server
        ctk.CTkLabel(login_frame, text="Server/Instance:").grid(row=1, column=0, padx=(12, 8), pady=6, sticky="w")
        self.ent_server = ctk.CTkEntry(login_frame, width=260,    # ◄ ô nhập máy chủ/instance
                                       placeholder_text="HOST\\INSTANCE hoặc 10.0.0.5,1433")
        self.ent_server.grid(row=1, column=1, padx=8, pady=6, sticky="w")
        # Nếu có thông tin lưu trữ đăng nhập thì tự động điền vào
        if connection.get("server"):    # ◄ điền sẵn máy chủ đã lưu
            self.ent_server.insert(0, connection["server"])    # ◄ chèn vào đầu ô

        # Auth mode
        ctk.CTkLabel(login_frame, text="Chế độ đăng nhập:").grid(row=2, column=0, padx=(12, 8), pady=6, sticky="w")
        # ◄ kiểu đăng nhập đã lưu, mặc định "sql"
        self.auth_mode = ctk.StringVar(value=connection.get("auth_mode") or "sql")
        # ◄ khung trong suốt chứa hai radio
        auth_mode_frame = ctk.CTkFrame(login_frame, fg_color="transparent")
        auth_mode_frame.grid(row=2, column=1, padx=8, pady=6, sticky="w")
        # Tạo radiobutton, chỉ được lựa chọn 1 trong 2 nút
        # ◄ radio SQL Server
        ctk.CTkRadioButton(auth_mode_frame, text="SQL Server (sa/…)", variable=self.auth_mode,
                           value="sql", command=self._toggle_auth).pack(side="left", padx=(0, 12))
        ctk.CTkRadioButton(auth_mode_frame, text="Windows", variable=self.auth_mode,    # ◄ radio Windows
                           value="windows", command=self._toggle_auth).pack(side="left")
```

### Dòng 91–110 — Tên đăng nhập, mật khẩu, nút Kết nối, hộp trạng thái

```python
        # User/Pass
        ctk.CTkLabel(login_frame, text="Username:").grid(row=3, column=0, padx=(12, 8), pady=6, sticky="w")
        # ◄ ô tên đăng nhập
        self.ent_user = ctk.CTkEntry(login_frame, width=260, placeholder_text="sa hoặc user SQL")
        self.ent_user.grid(row=3, column=1, padx=8, pady=6, sticky="w")
        if connection.get("username"):    # ◄ điền sẵn tên đăng nhập đã lưu
            self.ent_user.insert(0, connection["username"])

        ctk.CTkLabel(login_frame, text="Password:").grid(row=4, column=0, padx=(12, 8), pady=6, sticky="w")
        # ◄ ô mật khẩu che bằng dấu *; KHÔNG điền sẵn mật khẩu vì không lưu
        self.ent_pass = ctk.CTkEntry(login_frame, width=260, placeholder_text="••••••••", show="*")
        self.ent_pass.grid(row=4, column=1, padx=8, pady=6, sticky="w")
        # Nhấn Enter ở ô mật khẩu cũng kết nối
        # ◄ nhấn Enter ở ô mật khẩu cũng kết nối
        self.ent_pass.bind("<Return>", lambda _event: self._do_connect())

        # Nút kết nối tới CSDL
        # ◄ nút Kết nối
        self.btn_connect = ctk.CTkButton(login_frame, text="Kết nối", command=self._do_connect)
        self.btn_connect.grid(row=5, column=0, columnspan=2, padx=8, pady=(10, 6), sticky="ew")

        # Textbox hiển thị nội dung kết nối
        # ◄ hộp văn bản chỉ đọc hiện trạng thái (màu cam mặc định)
        self.lbl_status = LogBox(login_frame, width=1, height=1, text_color=STATUS_PENDING_COLOR, wrap="word")
        # ◄ chiếm nốt phần còn lại của cột
        self.lbl_status.grid(row=6, column=0, columnspan=2, padx=8, pady=(4, 12), sticky="nsew")
```

### Dòng 112–141 — `_build_database_list()`: bảng danh sách CSDL

```python
    def _build_database_list(self):
        """Frame chứa danh sách DB bên phải."""
        database_frame = ctk.CTkFrame(self)    # ◄ khung bên phải
        database_frame.grid(row=1, column=1, padx=(0, 16), pady=8, sticky="nsew")
        database_frame.grid_rowconfigure(1, weight=1)
        database_frame.grid_columnconfigure(0, weight=1)

        # ◄ tiêu đề danh sách
        ctk.CTkLabel(database_frame, text="Danh sách Database", font=ctk.CTkFont(weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(12, 8), sticky="w")

        # Treeview hiển thị danh sách Database (cho phép chọn nhiều dòng)
        # ◄ bảng 3 cột (tên, trạng thái, recovery model)
        self.tv, scrollbar = create_table(database_frame, [
            ("name", "Name", 220, "w"),
            ("state", "State", 120, "w"),
            ("recovery", "Recovery", 120, "w"),
        ], selectmode="extended")    # ◄ `extended`: cho chọn nhiều dòng (Ctrl/Shift)
        self.tv.grid(row=1, column=0, sticky="nsew")
        scrollbar.grid(row=1, column=1, sticky="ns")

        # Frame chứa các chức năng
        control_frame = ctk.CTkFrame(database_frame, fg_color="transparent")    # ◄ thanh nút dưới bảng
        control_frame.grid(row=2, column=0, padx=12, pady=8, sticky="ew")
        control_frame.grid_columnconfigure(0, weight=1)
        control_frame.grid_columnconfigure(1, weight=1)
        # ◄ nút Tải lại, khóa cho tới khi kết nối thành công
        self.btn_refresh = ctk.CTkButton(control_frame, text="↻ Tải lại", command=self._refresh_dbs,
                                         state="disabled")
        # ◄ nút thêm CSDL vào danh sách backup, cũng khóa cho tới khi kết nối
        self.btn_add = ctk.CTkButton(control_frame, text="➕ Thêm DB danh sách backup",
                                     command=self._add_selected, state="disabled")
        # ◄ đặt hai nút chia đôi chiều ngang
        self.btn_refresh.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.btn_add.grid(row=0, column=1, padx=(6, 0), sticky="ew")
```

### Dòng 143–157 — `_toggle_auth()` và `insert_status()`

```python
    # ----------------- event handlers -----------------
    def _toggle_auth(self):
        """
        Ẩn hiện ô nhập tài khoản đăng nhập tùy theo chế độ đăng nhập
        """
        # Nếu sử dụng đăng nhập bằng Windows thì khóa 2 ô nhập tài khoản/ mật khẩu
        # ◄ kiểu Windows thì khóa 2 ô, ngược lại mở
        state = "disabled" if self.auth_mode.get() == "windows" else "normal"
        self.ent_user.configure(state=state)    # ◄ ô tên đăng nhập
        self.ent_pass.configure(state=state)    # ◄ ô mật khẩu

    def insert_status(self, text, color=STATUS_PENDING_COLOR):
        """
        Hiển thị nội dung vào textbox trạng thái
        """
        self.lbl_status.set_text(text, color)    # ◄ `LogBox.set_text` gọi được từ mọi luồng; đổi cả màu chữ
```

Hàm `_toggle_auth` cùng tên với hàm trong `db_setup_dialog.py` nhưng khác ở chỗ đây không khóa ô tích "Hiện" (không có ô đó).

### Dòng 159–187 — `_do_connect()` (phần 1): đọc và kiểm tra thông tin nhập

```python
    def _do_connect(self):
        """
        Kết nối tới CSDL
        """
        # Lấy thông tin kết nối tới SQL Server
        driver = self.cbo_driver.get().strip()    # ◄ `.strip()` cắt khoảng trắng đầu/cuối
        server = self.ent_server.get().strip()    # ◄ máy chủ
        mode = self.auth_mode.get()    # ◄ kiểu đăng nhập

        # Chỉ lấy thông tin đăng nhập nếu sử dụng chế độ đăng nhập bằng tài khoản
        # ◄ chỉ lấy tài khoản khi dùng SQL Auth
        user = self.ent_user.get().strip() if mode == "sql" else None
        # ◄ mật khẩu cũng bị `strip()` (xem phần lưu ý bên dưới)
        pwd = self.ent_pass.get().strip() if mode == "sql" else None

        if not driver:    # ◄ chưa chọn driver
            # ◄ nhắc người dùng; lời nhắn có hướng dẫn cài driver
            self.show_warning("Thiếu thông tin", "Chọn ODBC Driver từ danh sách.\n"
                              "Nếu không tìm thấy danh sách driver, vui lòng cài đặt từ trang chủ Microsoft")
            return    # ◄ dừng, không kết nối
        if not server:    # ◄ chưa nhập máy chủ
            self.show_warning("Thiếu thông tin", "Nhập Server/Instance.")
            return
        if mode == "sql" and (not user or not pwd):    # ◄ SQL Auth mà thiếu tài khoản hoặc mật khẩu
            self.show_warning("Thiếu thông tin", "Nhập Username/Password cho SQL Auth.")
            return

        # ◄ gói thông số thành `SqlConnectionInfo`
        info = SqlConnectionInfo(driver=driver, server=server, auth_mode=mode, username=user, password=pwd)

        # Hiển thị quá trình kết nối và khóa không cho bấm nút kết nối nữa
        self.insert_status("Đang kết nối...")    # ◄ hiện "Đang kết nối..."
        self.btn_connect.configure(state="disabled")    # ◄ khóa nút để không bấm liên tiếp
```

`pwd = self.ent_pass.get().strip()` cắt cả khoảng trắng đầu/cuối của mật khẩu. Nếu mật khẩu SQL thật sự có khoảng trắng ở hai đầu thì kết nối sẽ luôn thất bại (xem mục nghi vấn lỗi).

### Dòng 189–206 — `_do_connect()` (phần 2): lưu cấu hình và thử kết nối nền

```python
        # Lưu config kết nối (không lưu password) vào tệp cấu hình
        # ◄ cập nhật phần `connection` trong cấu hình (không gồm mật khẩu)
        self.owner.settings["connection"].update({
            "driver": driver,    # ◄ driver
            "server": server,    # ◄ máy chủ
            "auth_mode": mode,    # ◄ kiểu đăng nhập
            "username": user,    # ◄ tên đăng nhập (`None` nếu dùng Windows)
        })
        # ◄ ghi cấu hình ngay, im lặng; làm TRƯỚC khi biết kết nối có thành công không
        self.owner.save_config(silent=True)

        # Thử kết nối trong luồng nền
        self.run_async(    # ◄ chạy `self.sql.test(info)` ở luồng nền để giao diện không đơ
            self.sql.test, info,    # ◄ hàm chạy nền: thử kết nối, ném `pyodbc.Error` nếu thất bại
            on_success=lambda _result: self._on_connected(info),    # ◄ thành công: ghi nhận thông số
            on_error=self._on_connect_failed,    # ◄ thất bại: diễn giải lỗi
            on_done=lambda: self.btn_connect.configure(state="normal"),    # ◄ luôn mở lại nút Kết nối
            loading=True,    # ◄ `loading=True`: hiện màn hình chờ trong lúc thử
            name="SqlConnect",    # ◄ tên tác vụ
        )
```

Hệ quả của việc lưu cấu hình trước: máy chủ/tài khoản gõ sai vẫn được ghi vào tệp. Không nguy hiểm (không có mật khẩu) nhưng lần mở sau ô nhập sẽ được điền lại giá trị sai đó.

### Dòng 208–231 — `_on_connected()` và `_on_connect_failed()`

```python
    def _on_connected(self, info: SqlConnectionInfo):
        """Kết nối thành công: ghi nhận thông số dùng chung và nạp danh sách Database."""
        # ◄ `configure` ghi thông số vào phiên dùng chung (có khóa luồng bên trong)
        self.sql.configure(info)
        logger.info("Đã kết nối tới SQL Server %s", info.server)    # ◄ ghi log tên máy chủ

        # Hiển thị trạng thái đã kết nối và kích hoạt các nút chức năng
        self.insert_status("Đã kết nối", color=STATUS_OK_COLOR)    # ◄ đổi trạng thái sang màu xanh
        self.btn_refresh.configure(state="normal")    # ◄ mở nút Tải lại
        self.btn_add.configure(state="normal")    # ◄ mở nút Thêm
        self.show_info("Đã kết nối", "Kết nối tới SQL Server thành công.")    # ◄ hộp thoại báo thành công

        # Báo các mục khác (Database, Restore, Logs...) nạp lại theo máy chủ mới
        # ◄ báo các mục khác (Database, Restore, Logs...) nạp lại theo máy chủ mới
        self.owner.notify_connection_changed()
        # Lấy danh sách Database từ SQL Server
        self._refresh_dbs()    # ◄ nạp danh sách CSDL

    def _on_connect_failed(self, error: BaseException):
        """Kết nối thất bại: quên thông số cũ và hiện lỗi."""
        self.sql.clear()    # ◄ quên thông số kết nối hiện có
        self.btn_refresh.configure(state="disabled")    # ◄ khóa lại nút Tải lại
        self.btn_add.configure(state="disabled")    # ◄ khóa lại nút Thêm
        # Diễn giải lỗi của ODBC thành câu dễ hiểu kèm gợi ý (sai mật khẩu, không thấy máy chủ...)
        # ◄ hiện lỗi đã diễn giải kèm gợi ý
        self.insert_status(f"Không thể kết nối tới SQL Server:\n{describe_sql_error(error)}")
        # ◄ báo các mục khác: chúng sẽ thấy `sql.is_configured` là False
        self.owner.notify_connection_changed()
```

Chú ý `_on_connect_failed` gọi `self.sql.clear()`: một lần kết nối lại thất bại sẽ xóa luôn thông số của kết nối đang chạy tốt trước đó, nên các mục khác (Logs, Restore...) mất kết nối dù máy chủ cũ vẫn dùng được.

### Dòng 233–264 — `_refresh_dbs()`, `_on_list_failed()`, `insert_database_into_treeview()`

```python
    def _refresh_dbs(self):
        """
        Truy vấn danh sách Database và hiển thị lên frame bên phải
        """
        if not self.require_connection():    # ◄ chưa kết nối thì nhắc và dừng
            return
        # Khóa nút Tải lại, không cho click liên tục
        self.btn_refresh.configure(state="disabled")    # ◄ khóa nút Tải lại
        replace_rows(self.tv, [])    # ◄ xóa bảng cũ

        self.run_async(    # ◄ truy vấn ở luồng nền
            # ◄ `self.sql.query` trả các dòng; đổi thành list các tuple để chuyển an toàn sang luồng giao diện
            lambda: [tuple(row) for row in self.sql.query(_LIST_DATABASES_SQL)],
            on_success=self.insert_database_into_treeview,    # ◄ thành công: đổ vào bảng
            on_error=self._on_list_failed,    # ◄ lỗi truy vấn
            on_done=lambda: self.btn_refresh.configure(state="normal"),    # ◄ mở lại nút
            loading=True,    # ◄ màn hình chờ
            name="ListDatabases",    # ◄ tên tác vụ
        )

    def _on_list_failed(self, error: BaseException):
        # ◄ hiện lỗi chi tiết vào hộp trạng thái
        self.insert_status(f"Xảy ra lỗi khi truy vấn thông tin database: \n{error}")
        self.show_error("Lỗi kết nối", "Không thể lấy danh sách database")    # ◄ và hộp thoại lỗi chung

    def insert_database_into_treeview(self, data: List[tuple]):
        """
        Hiển thị danh sách Database lên treeview
        """
        # Nếu không có dữ liệu thì thông báo
        if not data:    # ◄ không có CSDL người dùng
            # ◄ thông báo nhẹ
            self.show_info("Không có dữ liệu", "Không tìm thấy danh sách CSDL từ SQL Server")
            return
        replace_rows(self.tv, data)    # ◄ thay toàn bộ dòng bảng bằng dữ liệu mới
```

### Dòng 266–288 — `_add_selected()`: đưa CSDL vào danh sách backup

```python
    def _add_selected(self):
        """
        Thêm các database đang chọn trong treeview vào danh sách Database sử dụng backup
        """
        # Người dùng có thể chọn nhiều dòng một lúc
        items = self.tv.selection()    # ◄ các dòng đang chọn (có thể nhiều)
        if not items:    # ◄ chưa chọn dòng nào
            self.show_info("Chưa chọn", "Chọn ít nhất một DB.")    # ◄ nhắc người dùng
            return

        added = []    # ◄ danh sách tên CSDL thực sự mới
        for item_id in items:    # ◄ duyệt từng dòng đã chọn
            name = self.tv.item(item_id, "values")[0]    # ◄ cột đầu tiên là tên CSDL
            if self.owner.add_database_for_backup(name):    # ◄ `add_database_for_backup` trả True nếu là mới
                added.append(name)

        # Nếu có database được thêm thì lưu vào tệp cấu hình và báo các mục khác cập nhật danh sách
        if added:    # ◄ có thêm mới
            self.owner.save_config(silent=True)    # ◄ lưu cấu hình ngay (`databases` được cập nhật)
            # ◄ báo các mục khác nạp lại danh sách (`on_databases_changed`)
            self.owner.notify_databases_changed()
            self.show_info("Đã thêm", "\n".join(added))    # ◄ hiện danh sách vừa thêm
        else:
            self.show_info("Thông báo", "Các DB đã có trong danh sách.")    # ◄ không có gì mới
```

**Tóm tắt luồng chạy**
- Mở trang Cơ sở dữ liệu -> `DatabasePage` tạo `ConnectionFrame`; `__init__` dựng biểu mẫu, điền sẵn thông số đã lưu (trừ mật khẩu).
- Bấm Kết nối -> `_do_connect()` kiểm tra đầu vào, lưu cấu hình (không mật khẩu), `run_async(self.sql.test, info, ...)`.
- Thành công -> `_on_connected()`: `sql.configure(info)`, mở nút, `owner.notify_connection_changed()`, `_refresh_dbs()`.
- `_refresh_dbs()` chạy `_LIST_DATABASES_SQL` ở luồng nền rồi đổ vào bảng bên phải.
- Chọn dòng -> `_add_selected()` -> `owner.add_database_for_backup`, `save_config`, `notify_databases_changed()`.

**Lưu ý khi sửa tệp này**
- Đổi truy vấn liệt kê CSDL (dòng 19–24): cột trả về phải khớp ba cột của bảng (`name`, `state`, `recovery`).
- Đừng thêm mật khẩu vào `owner.settings["connection"]`: cấu hình này được ghi ra tệp JSON.
- Mọi lệnh SQL phải chạy qua `run_async`; gọi `self.sql.query` trực tiếp trên luồng giao diện sẽ làm đơ cửa sổ.

---

## `src/gui/backup_page/databases_frame.py`

**Vai trò.** `DatabasesFrame` là khung mỏng: nó chỉ chứa một `DatabaseAdminFrame` (`src/gui/backup_page/database_admin_frame.py`) và chuyển tiếp các sự kiện vòng đời xuống đó. `database_window.py` tạo khung này cho khóa "Databases".

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `DatabasesFrame.__init__` | 16–25 | Tạo và đặt khung quản trị |
| `on_show()` | 27–29 | Chuyển tiếp `on_show` |
| `on_connection_changed()` | 31–33 | Chuyển tiếp `on_connection_changed` |

### Dòng 1–8 — Docstring đầu tệp

```python
# -*- coding: utf-8 -*-
"""
DatabasesFrame
--------------
Mục "Database" của trang Cơ sở dữ liệu. Toàn bộ chức năng quản trị (Recovery Model, kiểm tra thư mục,
dọn tệp backup cũ, orphan users, DBCC CHECKDB) nằm trong DatabaseAdminFrame; khung này chỉ là vỏ bọc
để giữ nguyên cấu trúc điều hướng của trang.
"""
```

Docstring giải thích lý do tồn tại: giữ nguyên cấu trúc điều hướng của trang trong khi toàn bộ chức năng quản trị đã dồn vào `DatabaseAdminFrame`.

### Dòng 9–10 — Import

```python
from gui.backup_page.base import BackupFrame    # ◄ lớp nền của khung con
# ◄ khung quản trị (Recovery Model, kiểm tra thư mục, dọn tệp backup cũ, orphan users, DBCC CHECKDB)
from gui.backup_page.database_admin_frame import DatabaseAdminFrame
```

### Dòng 13–25 — `DatabasesFrame` và `__init__`

```python
class DatabasesFrame(BackupFrame):    # ◄ kế thừa `BackupFrame`
    """Khung quản lý database: chứa DatabaseAdminFrame."""

    def __init__(self, parent, owner_page):
        """
        Args:
            parent: widget cha (CTkFrame/CTk)
            owner_page: DatabasePage (có `sql` là phiên kết nối SQL Server dùng chung)
        """
        super().__init__(parent, owner_page)    # ◄ khởi tạo lớp nền (gắn `owner`)

        # ◄ tạo khung quản trị bên trong; `self` là cha để màn hình chờ nằm gọn trong khung này
        self.admin_frame = DatabaseAdminFrame(self, owner_page)
        self.admin_frame.pack(fill="both", expand=True)    # ◄ đặt khung quản trị đầy toàn bộ vùng
```

### Dòng 27–33 — Chuyển tiếp sự kiện xuống khung quản trị

```python
    def on_show(self):    # ◄ được `DatabasePage.show_page` gọi mỗi khi mục này hiện ra
        """Mục Database được mở: để khung quản trị nạp dữ liệu nếu cần."""
        self.admin_frame.on_show()    # ◄ để khung quản trị nạp dữ liệu nếu cần

    def on_connection_changed(self):    # ◄ được `DatabasePage.notify_connection_changed` gọi
        """Kết nối SQL Server vừa thay đổi: báo cho khung quản trị."""
        self.admin_frame.on_connection_changed()    # ◄ báo khung quản trị nạp lại
```

Chỉ hai sự kiện được chuyển: `on_show` và `on_connection_changed`. Khung này KHÔNG có `on_hide` hay `on_databases_changed` nên `admin_frame` không nhận hai tín hiệu đó từ trang cha. Nếu khung quản trị sau này cần chúng, phải thêm hàm chuyển tiếp tương ứng ở đây.

**Tóm tắt luồng chạy**
- `DatabasePage` tạo `DatabasesFrame` khi người dùng mở mục "Database" lần đầu.
- `__init__` tạo `DatabaseAdminFrame` và pack kín khung.
- Mỗi lần mục được hiện hoặc kết nối đổi, `DatabasesFrame` gọi hàm cùng tên của `admin_frame`.

**Lưu ý khi sửa tệp này**
- Muốn khung quản trị nhận thêm sự kiện của trang cha, thêm hàm chuyển tiếp ở đây (hiện chỉ có `on_show`, `on_connection_changed`).

---

## `src/gui/backup_page/logs_frame.py`

**Vai trò.** `LogsFrame` hiện bảng các bản sao lưu gần nhất, đọc từ `msdb.dbo.backupset` và `msdb.dbo.backupmediafamily` trên máy chủ SQL đã kết nối ở mục "Kết nối". Người dùng lọc theo CSDL và giới hạn số dòng; chọn một dòng thì đường dẫn đầy đủ của các tệp backup hiện ở khung chi tiết. Truy vấn chạy ở luồng nền qua `run_async`; `DatabasePage` tạo khung này lần đầu khi mở mục Logs và gọi `on_show` / `on_connection_changed`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| hằng số và câu SQL | 24–29 | Giá trị mặc định, kích thước lô, truy vấn tên CSDL |
| `__init__` | 40–57 | Trạng thái và bố cục |
| `_build_toolbar()` | 61–78 | Combobox CSDL, giới hạn, nút Làm mới |
| `_build_table()` | 82–105 | Bảng, dòng tóm tắt, khung chi tiết |
| `on_show()`, `on_connection_changed()` | 109–122 | Vòng đời |
| `_load_db_list()` | 126–137 | Nạp danh sách CSDL cho combobox |
| `reload()` | 139–178 | Bắt đầu tải lịch sử ở luồng nền |
| `_query_history()` | 180–246 | Truy vấn msdb (chạy ở luồng nền) |
| `_apply_new_data()`, `_on_select()` | 250–273 | Đổ dữ liệu lên bảng, hiện chi tiết |

### Dòng 1–11 — Docstring đầu tệp

```python
# -*- coding: utf-8 -*-
"""
LogsFrame (msdb) — lịch sử sao lưu
----------------------------------------------------------------
- Query msdb.dbo.backupset/backupmediafamily trong luồng nền (thread).
- Hiển thị bằng bảng Treeview: nhanh và nhẹ kể cả với 1000 dòng.
  (Bản cũ tạo 5 nhãn CustomTkinter cho mỗi dòng: 300 dòng = 1500 widget, 1000 dòng = 5000 widget
  -> mở chậm, tốn bộ nhớ, và đặc biệt rất giật khi đổi kích thước/di chuyển cửa sổ giữa các màn hình.)
- Đường dẫn tệp dài được hiển thị đầy đủ ở khung chi tiết phía dưới khi chọn một dòng.
- Chưa kết nối thì chỉ hiện dòng nhắc, không bật hộp thoại mỗi lần mở trang.
"""
```

Docstring ghi lại lý do dùng Treeview thay cho nhãn CustomTkinter: mỗi dòng tạo 5 nhãn thì 1000 dòng là 5000 widget, mở chậm và giật khi kéo cửa sổ giữa các màn hình DPI khác nhau.

### Dòng 13–29 — Import, hằng số và câu truy vấn tên CSDL

```python
import datetime as dt    # ◄ `dt` dùng để kiểm tra giá trị ngày giờ khi định dạng
import logging    # ◄ ghi nhật ký
from typing import Any, Dict, List, Optional    # ◄ gợi ý kiểu

import customtkinter as ctk    # ◄ CustomTkinter

from gui.backup_page.base import NOT_CONNECTED_MESSAGE, BackupFrame    # ◄ `NOT_CONNECTED_MESSAGE` và lớp nền
from gui.widgets import LogBox, create_table, replace_rows    # ◄ hộp văn bản, tạo bảng, thay dòng bảng

logger = logging.getLogger(__name__)    # ◄ logger của tệp

ALL_DATABASES = "(Tất cả)"    # ◄ mục đầu của combobox: không lọc theo CSDL
LIMIT_CHOICES = ("100", "200", "300", "500", "1000")    # ◄ các giá trị giới hạn số dòng cho người dùng chọn
DEFAULT_LIMIT = 300    # ◄ giới hạn mặc định
# ◄ mỗi lần hỏi tệp backup, tối đa 200 `media_set_id` trong một câu `IN (...)`
_MEDIA_BATCH_SIZE = 200     # số media_set_id tối đa trong một câu IN (...)

# ◄ liệt kê mọi CSDL (kể cả hệ thống) cho combobox
_DATABASE_NAMES_SQL = "SELECT name FROM sys.databases ORDER BY name;"
```

`_MEDIA_BATCH_SIZE` tồn tại vì pyodbc/SQL Server giới hạn số tham số một câu lệnh (khoảng 2100); chia lô 200 giữ an toàn kể cả khi người dùng chọn giới hạn lớn.

### Dòng 32–57 — `LogsFrame` và `__init__`

```python
class LogsFrame(BackupFrame):    # ◄ khung lịch sử sao lưu
    """
    Hiển thị lịch sử backup từ SQL Server (msdb):
      - Lọc DB: (Tất cả) hoặc 1 DB
      - Giới hạn số bản ghi
      - Tải msdb dưới nền (thread)
    """

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)    # ◄ gọi `BackupFrame.__init__`

        # Dữ liệu hiện tại theo mã dòng của bảng (để hiện chi tiết khi chọn)
        # ◄ dòng dữ liệu theo mã dòng của bảng, để hiện chi tiết khi chọn
        self._rows_by_item: Dict[str, Dict[str, Any]] = {}
        self.max_rows = DEFAULT_LIMIT    # ◄ giới hạn số bản ghi đang dùng
        self._needs_reload = True    # ◄ cờ: dữ liệu cần tải lại (lần đầu hoặc sau khi đổi kết nối)
        # ◄ số thứ tự lượt tải; kết quả của lượt cũ bị bỏ qua nếu có lượt mới
        self._load_token = 0        # Bỏ qua kết quả của lượt tải cũ khi người dùng bấm tải liên tiếp

        # ============ Layout: tiêu đề + toolbar, bảng, chi tiết ============
        self.grid_rowconfigure(1, weight=1)    # ◄ hàng 1 (bảng) giãn dọc
        self.grid_columnconfigure(0, weight=1)    # ◄ cột 0 giãn ngang

        # ◄ tiêu đề của mục
        ctk.CTkLabel(self, text="Lịch sử sao lưu (msdb)", font=ctk.CTkFont(size=16, weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        self._build_toolbar()    # ◄ dựng thanh công cụ
        self._build_table()    # ◄ dựng bảng và khung chi tiết
```

### Dòng 59–78 — `_build_toolbar()`

```python
    # ----------------- UI: thanh công cụ -----------------

    def _build_toolbar(self):
        bar = ctk.CTkFrame(self)    # ◄ khung thanh công cụ
        # ◄ đặt ở hàng 0, dính phải; cùng ô với tiêu đề (dính trái) nên hai thứ nằm cùng một hàng
        bar.grid(row=0, column=0, padx=12, pady=(6, 6), sticky="e")

        ctk.CTkLabel(bar, text="CSDL:").grid(row=0, column=0, padx=(8, 6), pady=6, sticky="e")
        # ◄ combobox chọn CSDL, `readonly`: chỉ chọn trong danh sách
        self.cbo_db = ctk.CTkComboBox(bar, values=[ALL_DATABASES], width=240, state="readonly",
                                      # ◄ chọn mục thì tải lại ngay (`command` nhận giá trị chọn nhưng không dùng nên đặt `_value`)
                                      command=lambda _value: self.reload())
        self.cbo_db.set(ALL_DATABASES)    # ◄ mặc định là "(Tất cả)"
        self.cbo_db.grid(row=0, column=1, padx=(0, 8), pady=6, sticky="w")

        ctk.CTkLabel(bar, text="Giới hạn:").grid(row=0, column=2, padx=(16, 6), pady=6, sticky="e")
        # ◄ combobox giới hạn số dòng
        self.cbo_limit = ctk.CTkComboBox(bar, values=list(LIMIT_CHOICES), width=100, state="readonly",
                                         command=lambda _value: self.reload())
        self.cbo_limit.set(str(self.max_rows))    # ◄ hiện giá trị giới hạn hiện tại
        self.cbo_limit.grid(row=0, column=3, padx=(0, 8), pady=6, sticky="w")

        # ◄ nút Làm mới; `notify=True` để chưa kết nối thì hiện hộp thoại nhắc
        self.btn_reload = ctk.CTkButton(bar, text="↻ Làm mới", command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=4, padx=(8, 8), pady=6, sticky="w")
```

### Dòng 80–105 — `_build_table()`: bảng, dòng tóm tắt, khung chi tiết

```python
    # ----------------- UI: bảng & chi tiết -----------------

    def _build_table(self):
        wrap = ctk.CTkFrame(self)    # ◄ khung chứa bảng
        wrap.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="nsew")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        # ◄ 5 cột: thời gian, CSDL, loại, kích thước, tệp tạo ra
        self.tree, scrollbar = create_table(wrap, [
            ("ts", "THỜI GIAN", 160, "w"),
            ("db", "DATABASE", 180, "w"),
            ("type", "LOẠI", 130, "w"),
            ("size", "KÍCH THƯỚC", 110, "e"),
            ("files", "TỆP TẠO", 520, "w"),
        ], selectmode="browse")    # ◄ `browse`: chọn một dòng một lúc
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        scrollbar.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 6))
        self.tree.bind("<<TreeviewSelect>>", self._on_select)    # ◄ khi chọn dòng thì hiện chi tiết

        # ◄ nhãn tóm tắt (số bản sao lưu hoặc thông báo)
        self.lbl_summary = ctk.CTkLabel(self, text="", anchor="w")
        self.lbl_summary.grid(row=2, column=0, padx=14, pady=(0, 2), sticky="ew")

        # Khung chi tiết: đường dẫn đầy đủ của các tệp thuộc bản backup đang chọn
        # ◄ khung chi tiết đường dẫn đầy đủ (đường dẫn dài bị cắt trong bảng)
        self.detail = LogBox(self, height=90, wrap="word")
        self.detail.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="ew")
        # ◄ nội dung hướng dẫn ban đầu
        self.detail.set_text("Chọn một dòng để xem đầy đủ đường dẫn các tệp backup.")
```

### Dòng 107–122 — Vòng đời: `on_show()` và `on_connection_changed()`

```python
    # ====================== VÒNG ĐỜI =======================

    def on_show(self):    # ◄ được `DatabasePage.show_page` gọi mỗi khi mục Logs hiện
        """Tải dữ liệu ở lần hiển thị đầu tiên hoặc sau khi đổi kết nối."""
        if not self._needs_reload:    # ◄ dữ liệu còn mới (đã tải, kết nối không đổi) thì không tải lại
            return
        if self.sql.is_configured:    # ◄ đã kết nối
            self._load_db_list()    # ◄ nạp combobox CSDL
            self.reload()    # ◄ nạp lịch sử
        else:
            # ◄ chưa kết nối: chỉ hiện dòng nhắc, không bật hộp thoại
            self.lbl_summary.configure(text=NOT_CONNECTED_MESSAGE)

    def on_connection_changed(self):    # ◄ được `DatabasePage.notify_connection_changed` gọi
        self._needs_reload = True    # ◄ đánh dấu cần tải lại
        # ◄ `winfo_ismapped()` cho biết khung đang hiển thị trên màn hình hay không
        if self.winfo_ismapped():
            self.on_show()    # ◄ đang hiển thị thì tải ngay; còn không thì để dành tới lần `on_show` kế tiếp
```

Thiết kế tránh tải thừa: khi mục Logs đang ẩn mà kết nối đổi, chỉ đặt cờ `_needs_reload`, và việc tải thật diễn ra ở lần mở kế tiếp.

### Dòng 124–137 — `_load_db_list()`: nạp combobox CSDL

```python
    # ====================== DATA =======================

    def _load_db_list(self):    # ◄ nạp ở luồng nền
        """Nạp combobox DB từ sys.databases (luồng nền)."""
        def loaded(names: List[str]):    # ◄ hàm chạy khi có kết quả (luồng giao diện)
            values = [ALL_DATABASES] + names    # ◄ mục "(Tất cả)" đứng đầu
            current = self.cbo_db.get()    # ◄ giá trị đang chọn
            self.cbo_db.configure(values=values)    # ◄ đưa danh sách mới vào combobox
            # ◄ giữ lựa chọn cũ nếu vẫn còn trong danh sách, không thì về "(Tất cả)"
            self.cbo_db.set(current if current in values else ALL_DATABASES)

        # ◄ truy vấn lấy cột tên của mỗi dòng ở luồng nền
        self.run_async(lambda: [row[0] for row in self.sql.query(_DATABASE_NAMES_SQL)],
                       on_success=loaded,    # ◄ thành công
                       # ◄ lỗi chỉ ghi cảnh báo, không làm phiền người dùng
                       on_error=lambda error: logger.warning("Không nạp được danh sách CSDL: %s", error),
                       name="LogsDatabaseList")    # ◄ tên tác vụ
```

### Dòng 139–178 — `reload()`: bắt đầu tải lịch sử

```python
    def reload(self, notify: bool = False):
        """
        Tải dữ liệu trong LUỒNG NỀN, xong hiển thị trên luồng giao diện.
        notify=True (người dùng tự bấm): chưa kết nối thì bật hộp thoại nhắc.
        """
        if not self.require_connection(notify=notify):    # ◄ chưa kết nối thì (tùy `notify`) nhắc
            self.lbl_summary.configure(text=NOT_CONNECTED_MESSAGE)    # ◄ hiện câu nhắc ở dòng tóm tắt
            return
        self._needs_reload = False    # ◄ đã hợp lệ để tải nên coi như đã xử lý

        # Lấy limit an toàn
        try:    # ◄ đọc giới hạn từ combobox
            self.max_rows = max(1, min(5000, int(self.cbo_limit.get())))    # ◄ kẹp trong khoảng 1..5000
        except ValueError:    # ◄ giá trị không phải số
            self.max_rows = DEFAULT_LIMIT    # ◄ về mặc định
            self.cbo_limit.set(str(self.max_rows))    # ◄ đặt lại combobox

        # DB filter (None = tất cả)
        selected = (self.cbo_db.get() or "").strip()    # ◄ CSDL đang chọn
        # ◄ `None` nghĩa là không lọc (tất cả)
        db_filter = None if (not selected or selected == ALL_DATABASES) else selected
        limit = self.max_rows    # ◄ nhớ giới hạn cho luồng nền

        self._load_token += 1    # ◄ tăng số lượt
        token = self._load_token    # ◄ lượt của lần gọi này
        self.btn_reload.configure(state="disabled")    # ◄ khóa nút Làm mới
        self.lbl_summary.configure(text="Đang tải dữ liệu...")    # ◄ thông báo đang tải

        def loaded(rows: List[Dict[str, Any]]):    # ◄ hàm khi có kết quả
            if token == self._load_token:    # ◄ chỉ nhận nếu vẫn là lượt mới nhất
                self._apply_new_data(rows)    # ◄ đổ dữ liệu lên bảng

        def failed(error: BaseException):    # ◄ hàm khi lỗi
            if token == self._load_token:    # ◄ chỉ báo lỗi cho lượt mới nhất
                # ◄ nhãn tóm tắt báo lỗi
                self.lbl_summary.configure(text="Không tải được lịch sử sao lưu.")
                self.show_error("Lỗi truy vấn msdb", str(error))    # ◄ hộp thoại lỗi kèm nội dung lỗi

        # ◄ chạy `_query_history` ở luồng nền
        self.run_async(lambda: self._query_history(db_filter, limit),
                       on_success=loaded, on_error=failed,
                       # ◄ luôn mở lại nút Làm mới
                       on_done=lambda: self.btn_reload.configure(state="normal"),
                       name="BackupHistory")    # ◄ tên tác vụ
```

`_load_token` giải quyết tranh chấp: người dùng đổi combobox hai lần liên tiếp tạo hai lượt tải; lượt chậm hơn có thể về sau và ghi đè kết quả của lượt mới. Nhờ so `token == self._load_token` chỉ lượt cuối được hiển thị. Lưu ý `on_done` vẫn mở lại nút Làm mới ngay khi lượt CŨ xong, dù lượt mới có thể còn chạy.

### Dòng 180–203 — `_query_history()` (phần 1): câu SQL lấy bản ghi sao lưu

```python
    def _query_history(self, db_filter: Optional[str], limit: int) -> List[Dict[str, Any]]:
        """
        Luồng nền: Query msdb.dbo.backupset và backupmediafamily trên CÙNG một connection,
        gom dữ liệu vào list dict.
        """
        # ◄ câu SQL dựng bằng f-string; chỉ `limit` (đã ép `int`) và điều kiện cố định được ghép vào
        sql = f"""
SELECT TOP ({int(limit)})    # ◄ `TOP (n)`: n bản ghi gần nhất
    bs.backup_finish_date,
    bs.database_name,
    CASE bs.[type]    # ◄ đổi mã loại backup: D=FULL, I=DIFF, L=LOG
        WHEN 'D' THEN 'FULL'
        WHEN 'I' THEN 'DIFF'
        WHEN 'L' THEN 'LOG'
        ELSE bs.[type]
    END AS backup_type,
    # ◄ kích thước MB: ưu tiên dung lượng nén, không thì dung lượng gốc (chia nguyên nên backup dưới 1 MB hiện 0)
    COALESCE(CAST(bs.compressed_backup_size/1024/1024 AS BIGINT),
             CAST(bs.backup_size/1024/1024 AS BIGINT)) AS size_mb,
    bs.backup_set_id,
    bs.media_set_id,
    bs.is_copy_only    # ◄ cờ COPY_ONLY (không ảnh hưởng chuỗi backup)
FROM msdb.dbo.backupset AS bs
# ◄ lọc theo tên CSDL bằng tham số `?` (an toàn), hoặc `1=1` khi không lọc
WHERE ({'bs.database_name = ?' if db_filter else '1=1'})
ORDER BY bs.backup_finish_date DESC;    # ◄ mới nhất trước
"""
```

Tên CSDL KHÔNG ghép vào chuỗi mà truyền bằng tham số `?` (dòng 204), nên tên có ký tự đặc biệt hay cố ý chèn mã cũng không phá được câu lệnh. `limit` là số nguyên đã qua `int()`.

### Dòng 204–220 — `_query_history()` (phần 2): đọc bản ghi

```python
        params = (db_filter,) if db_filter else ()    # ◄ có lọc thì một tham số, không thì không có
        result: List[Dict[str, Any]] = []    # ◄ danh sách dict kết quả
        # ◄ mở connection ngắn hạn (ngữ cảnh `with` tự đóng); `query_timeout=60` giây
        with self.sql.connect(query_timeout=60) as conn:
            cursor = conn.cursor()    # ◄ con trỏ thực thi câu lệnh
            try:    # ◄ `try ... finally` để chắc chắn đóng con trỏ
                # 1) Lấy bản ghi backup
                cursor.execute(sql, params)    # ◄ chạy câu truy vấn
                # ◄ giải nén từng dòng thành các biến
                for finish, database, backup_type, size_mb, _set_id, media_set_id, copy_only in cursor.fetchall():
                    result.append({
                        "ts": finish,    # ◄ thời điểm hoàn tất
                        "db": database,    # ◄ tên CSDL
                        "type": backup_type,    # ◄ FULL/DIFF/LOG
                        "size_mb": int(size_mb or 0),    # ◄ kích thước MB, `None` thành 0
                        "media_set_id": int(media_set_id or 0),    # ◄ mã tập phương tiện, nối sang bảng tệp
                        "is_copy_only": bool(copy_only),    # ◄ cờ COPY_ONLY
                        "files": [],    # ◄ tệp sẽ điền ở bước sau
                    })
```

### Dòng 222–246 — `_query_history()` (phần 3): lấy tệp theo lô và gắn vào kết quả

```python
                # 2) Lấy tệp cho tất cả media_set_id, chia lô để câu lệnh không quá dài
                files_map: Dict[int, List[str]] = {}    # ◄ bản đồ `media_set_id` -> danh sách đường dẫn tệp
                # ◄ tập các `media_set_id` duy nhất, sắp xếp
                media_ids = sorted({row["media_set_id"] for row in result})
                # ◄ duyệt từng lô tối đa 200 phần tử
                for start in range(0, len(media_ids), _MEDIA_BATCH_SIZE):
                    chunk = media_ids[start:start + _MEDIA_BATCH_SIZE]    # ◄ cắt một lô
                    # ◄ tạo dãy `?,?,?...` đúng bằng số phần tử của lô
                    placeholders = ",".join("?" * len(chunk))
                    try:    # ◄ mỗi lô có `try` riêng
                        cursor.execute(f"""    # ◄ tham số hóa danh sách `IN`
SELECT media_set_id, physical_device_name, family_sequence_number
FROM msdb.dbo.backupmediafamily
WHERE media_set_id IN ({placeholders})
ORDER BY media_set_id, family_sequence_number;
""", tuple(chunk))
                        # ◄ gom đường dẫn theo `media_set_id`; `setdefault` tạo danh sách rỗng khi lần đầu
                        for media_id, path, _sequence in cursor.fetchall():
                            files_map.setdefault(int(media_id or 0), []).append(str(path))
                    # ◄ lỗi một lô không làm hỏng cả truy vấn
                    except Exception as error:  # pylint: disable=broad-except
                        # Không fail toàn bộ: lô này chỉ thiếu thông tin tệp
                        # ◄ chỉ ghi cảnh báo
                        logger.warning("Không đọc được danh sách tệp backup: %s", error)
            finally:
                cursor.close()    # ◄ đóng con trỏ

        # 3) Gắn files vào result
        for row in result:    # ◄ gắn danh sách tệp vào từng dòng kết quả
            row["files"] = files_map.get(row["media_set_id"], [])    # ◄ không có tệp thì danh sách rỗng
        return result    # ◄ trả danh sách cho `on_success`
```

Hai truy vấn dùng chung một connection để không mất thời gian mở lại. Nếu một lô bị lỗi, các dòng của lô đó hiện "(không rõ thiết bị/đường dẫn)" thay vì làm hỏng cả bảng.

### Dòng 248–273 — Hiển thị: `_apply_new_data()` và `_on_select()`

```python
    # ================== HIỂN THỊ ====================

    def _apply_new_data(self, rows: List[Dict[str, Any]]):
        """Đưa dữ liệu mới lên bảng (luồng giao diện)."""    # ◄ chạy ở luồng giao diện
        self._rows_by_item.clear()    # ◄ xóa bản đồ dòng cũ
        replace_rows(self.tree, [])    # ◄ xóa các dòng cũ của bảng
        for row in rows:    # ◄ duyệt từng bản ghi
            moment = row["ts"]    # ◄ thời điểm hoàn tất
            # ◄ định dạng ngày giờ nếu đúng kiểu `datetime`, không thì chuyển thành chuỗi
            moment_text = (moment.strftime("%Y-%m-%d %H:%M:%S") if isinstance(moment, dt.datetime)
                           else str(moment or ""))
            # ◄ loại backup, kèm "(COPY_ONLY)" nếu có cờ
            type_text = f"{row['type']}{' (COPY_ONLY)' if row['is_copy_only'] else ''}"
            # ◄ nối đường dẫn tệp bằng "; ", rỗng thì hiện câu "không rõ"
            files_text = "; ".join(row["files"]) or "(không rõ thiết bị/đường dẫn)"
            item_id = self.tree.insert("", "end", values=(    # ◄ chèn dòng, giữ mã dòng để tra cứu
                moment_text, row["db"], type_text, f"{row['size_mb']:,} MB", files_text))
            self._rows_by_item[item_id] = row    # ◄ nhớ dữ liệu của dòng theo mã dòng

        # ◄ cập nhật dòng tóm tắt
        self.lbl_summary.configure(text=f"{len(rows)} bản sao lưu gần nhất (giới hạn {self.max_rows}).")
        # ◄ đặt lại khung chi tiết
        self.detail.set_text("Chọn một dòng để xem đầy đủ đường dẫn các tệp backup.")

    def _on_select(self, _event=None):    # ◄ khi người dùng chọn dòng
        selection = self.tree.selection()    # ◄ danh sách dòng đang chọn
        row = self._rows_by_item.get(selection[0]) if selection else None    # ◄ tra dữ liệu của dòng chọn
        if row is None:    # ◄ không có thì thôi
            return
        files = row["files"] or ["(không rõ thiết bị/đường dẫn)"]    # ◄ danh sách tệp, hoặc câu "không rõ"
        self.detail.set_text("\n".join(files))    # ◄ mỗi tệp một dòng trong khung chi tiết
```

**Tóm tắt luồng chạy**
- `DatabasePage.show_page("Logs")` tạo `LogsFrame` rồi gọi `on_show()`.
- Đã kết nối thì `on_show()` gọi `_load_db_list()` (nền) và `reload()`; chưa thì chỉ hiện câu nhắc.
- `reload()` đọc giới hạn và CSDL, tăng `_load_token`, chạy `_query_history()` ở luồng nền.
- `_query_history()` lấy bản ghi từ `backupset`, rồi tệp từ `backupmediafamily` theo lô.
- Kết quả về luồng giao diện -> `_apply_new_data()` (nếu còn là lượt mới nhất); chọn dòng -> `_on_select()`.

**Lưu ý khi sửa tệp này**
- Thêm cột: sửa đồng thời danh sách cột ở `_build_table()`, câu SQL, `result.append(...)` và `insert(... values=...)` ở `_apply_new_data()`.
- Đừng ghép tên CSDL vào chuỗi SQL; giữ cách dùng tham số `?` như hiện tại.
- `_query_history()` chạy ở luồng nền: không được chạm widget trong đó.

---

## `src/utils/app_config.py`

**Vai trò.** Cung cấp `load_config()` và `save_config()` cho `DatabasePage` (`src/gui/database_window.py`, dòng 80 và 276), đọc/ghi tệp `backup/scheduler.json` trong thư mục dữ liệu. Tệp lưu thông số kết nối (không có mật khẩu kết nối), danh sách CSDL được chọn, thư mục backup, lịch và cấu hình riêng từng CSDL. Chỉ các trường mật khẩu `pass`/`sql_pass` trong `per_db.<DB>.scheduler` được mã hóa bằng Windows DPAPI (`utils/secret_box.py`) khi ghi; ghi tệp theo kiểu nguyên tử bằng `atomic_write` của `utils/secure_session_store.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `DEFAULT_CONFIG` | 23–40 | Cấu trúc cấu hình mặc định |
| `_SECRET_FIELDS`, `_SECRET_PURPOSE` | 43–45 | Tên trường bí mật và "mục đích" mã hóa |
| `_transform_secrets()` | 48–64 | Mã hóa/giải mã các trường bí mật tại chỗ |
| `ensure_parent()` | 67–71 | Tạo thư mục cha (hiện không nơi nào gọi) |
| `load_config()` | 74–103 | Đọc, hợp nhất với mặc định, giải mã |
| `save_config()` | 106–112 | Mã hóa bản sao rồi ghi nguyên tử |

### Dòng 1–10 — Docstring đầu tệp

```python
# -*- coding: utf-8 -*-
"""
Tiện ích đọc/ghi JSON cấu hình dùng chung cho GUI
- Lưu trữ các thông số: server, driver, auth_mode, username (không lưu password kết nối),
  danh sách DB được chọn, thư mục backup, lịch backup (FULL/DIFF/LOG) v.v.
- Thiết kế "an toàn": nếu file chưa tồn tại -> trả về mặc định; nếu lỗi -> ghi log và trả mặc định.
- Ghi tệp theo kiểu "nguyên tử" (ghi tệp tạm rồi thay thế) nên mất điện giữa chừng không làm hỏng cấu hình.
- Mật khẩu của Task Scheduler (`per_db.<DB>.scheduler.pass / sql_pass`) được mã hóa bằng Windows DPAPI
  trước khi ghi ra đĩa; trong bộ nhớ vẫn là chuỗi thường để giao diện sử dụng.
"""
```

Ba cam kết: không lưu mật khẩu kết nối; có lỗi thì trả cấu hình mặc định (không làm sập giao diện); ghi nguyên tử.

### Dòng 11–21 — Import và logger

```python
import copy    # ◄ `deepcopy` tạo bản sao độc lập hoàn toàn của từ điển lồng nhau
import json    # ◄ đọc/ghi JSON
import logging    # ◄ ghi nhật ký
import os    # ◄ đường dẫn tệp kiểu cũ (`os.path`)
from pathlib import Path    # ◄ kiểu đường dẫn hướng đối tượng, dùng khi gọi `atomic_write`
from typing import Any, Dict, Optional    # ◄ gợi ý kiểu

from utils.secret_box import protect_text, unprotect_text    # ◄ mã hóa/giải mã chuỗi bằng DPAPI
from utils.secure_session_store import atomic_write    # ◄ ghi tệp nguyên tử (tệp tạm + `os.replace`)

logger = logging.getLogger(__name__)    # ◄ logger của tệp
```

### Dòng 23–45 — `DEFAULT_CONFIG` và các hằng số về bí mật

```python
# ◄ cấu hình mặc định; luôn `deepcopy` trước khi dùng để không sửa nhầm bản gốc
DEFAULT_CONFIG: Dict[str, Any] = {
    "connection": {    # ◄ thông số kết nối (không có mật khẩu)
        "driver": None,    # ◄ tên ODBC Driver đã chọn
        "server": None,    # ◄ máy chủ/instance
        "auth_mode": "sql",   # hoặc "windows"    # ◄ kiểu đăng nhập
        "username": None,    # ◄ tên đăng nhập
    },
    "storage": {    # ◄ nơi lưu backup
        # ◄ thư mục trên máy SQL Server, không phải máy chạy ứng dụng
        "backup_dir": None,    # thư mục lưu trên máy SQL Server (ổ cục bộ/UNC)
    },
    "databases": [],            # danh sách DB được chọn backup    # ◄ tập CSDL được chọn để backup
    "schedule": {    # ◄ lịch backup mặc định dạng cron (phút giờ ngày tháng thứ)
        "full": "0 0 * * 0",     # Chủ nhật 00:00 (CRON)    # ◄ FULL mỗi Chủ nhật 00:00
        "diff": "30 0 * * 1-6",   # T2-T7 00:30    # ◄ DIFF thứ Hai-thứ Bảy 00:30
        "log":  "*/15 * * * *",   # mỗi 15 phút    # ◄ LOG mỗi 15 phút
    },
    # ◄ cấu hình riêng từng CSDL (thư mục, lịch, Task Scheduler)
    "per_db": {},               # cấu hình riêng cho từng DB (thư mục, lịch, Task Scheduler)
}

# Các trường bí mật trong per_db.<DB>.scheduler cần mã hóa khi ghi ra đĩa
# ◄ hai trường mật khẩu cần mã hóa: `pass` (Windows) và `sql_pass` (SQL)
_SECRET_FIELDS = ("pass", "sql_pass")
# Mục đích mã hóa (xem utils/secret_box.py)
# ◄ nhãn "mục đích" làm khóa phụ cho DPAPI: dữ liệu mã hóa với nhãn này chỉ giải được với cùng nhãn
_SECRET_PURPOSE = "BackupConfig"
```

### Dòng 48–64 — `_transform_secrets()`: mã hóa/giải mã tại chỗ

```python
# ◄ `encrypt` chỉ được truyền theo tên (dấu `*`); sửa trực tiếp `config`
def _transform_secrets(config: Dict[str, Any], *, encrypt: bool) -> None:
    """Mã hóa/giải mã tại chỗ các trường bí mật trong nhánh per_db."""
    per_db = config.get("per_db")    # ◄ nhánh `per_db`
    if not isinstance(per_db, dict):    # ◄ không phải từ điển (cấu hình hỏng) thì bỏ qua
        return
    for db_config in per_db.values():    # ◄ duyệt cấu hình từng CSDL
        # ◄ lấy nhánh `scheduler` nếu `db_config` là từ điển
        scheduler = db_config.get("scheduler") if isinstance(db_config, dict) else None
        if not isinstance(scheduler, dict):    # ◄ không có thì sang CSDL khác
            continue
        for field in _SECRET_FIELDS:    # ◄ lần lượt `pass` và `sql_pass`
            value = scheduler.get(field)    # ◄ giá trị hiện có
            if not isinstance(value, str) or not value:    # ◄ bỏ qua nếu không phải chuỗi hoặc rỗng
                continue
            if encrypt:    # ◄ đang ghi: chuyển thành chuỗi mã hóa có tiền tố
                # ◄ `protect_text` trả lại chuỗi gốc nếu không mã hóa được (và ghi cảnh báo)
                scheduler[field] = protect_text(value, _SECRET_PURPOSE)
            else:
                # ◄ đang đọc: giải mã; không giải được (đổi máy/tài khoản) thì thành chuỗi rỗng
                scheduler[field] = unprotect_text(value, _SECRET_PURPOSE)
```

Hai hệ quả đáng biết (xem `utils/secret_box.py`): `protect_text` không báo lỗi khi DPAPI hỏng mà lưu mật khẩu DẠNG THƯỜNG, chỉ ghi cảnh báo vào log; còn `unprotect_text` trả `""` khi không giải mã được, và nếu sau đó người dùng bấm lưu cấu hình thì mật khẩu rỗng đó ghi đè giá trị mã hóa cũ.

### Dòng 67–71 — `ensure_parent()`

```python
def ensure_parent(path: str) -> None:
    """Đảm bảo thư mục cha tồn tại trước khi ghi file."""
    d = os.path.dirname(os.path.abspath(path))    # ◄ thư mục chứa tệp (đường dẫn tuyệt đối)
    if d and not os.path.exists(d):    # ◄ chưa có thì tạo
        os.makedirs(d, exist_ok=True)    # ◄ `exist_ok=True`: không lỗi nếu đã có (tránh tranh chấp)
```

Hàm này hiện không được nơi nào trong `src` gọi (`atomic_write` tự tạo thư mục cha). Giữ lại cho mã cũ.

### Dòng 74–103 — `load_config()`: đọc và hợp nhất với mặc định

```python
def load_config(path: Optional[str]) -> Dict[str, Any]:
    """Đọc JSON config nếu có; nếu không có/ lỗi -> trả về bản sao của DEFAULT_CONFIG."""
    config = copy.deepcopy(DEFAULT_CONFIG)    # ◄ bản sao của mặc định làm nền
    if not path or not os.path.exists(path):    # ◄ không có đường dẫn hoặc tệp chưa tồn tại: trả mặc định
        return config

    try:    # ◄ có tệp thì thử đọc
        with open(path, "r", encoding="utf-8") as f:    # ◄ mở bằng UTF-8, tiếng Việt không bị lỗi mã hóa
            # ◄ `json.load` ném `JSONDecodeError` (là con của `ValueError`) khi tệp hỏng
            data = json.load(f)
        if not isinstance(data, dict):    # ◄ gốc JSON phải là một object
            raise ValueError("Tệp cấu hình phải là một JSON object")
    except (OSError, ValueError) as exc:    # ◄ tệp không mở được hoặc JSON sai
        # ◄ ghi log rồi dùng mặc định
        logger.error("Không đọc được tệp cấu hình %s, dùng cấu hình mặc định: %s", path, exc)
        return config    # ◄ trả mặc định

    # Hợp nhất với mặc định để không bao giờ thiếu key
    for key, value in data.items():    # ◄ chép mọi khóa của tệp lên cấu hình (kể cả khóa lạ)
        config[key] = value
    for section in ("connection", "storage", "schedule"):    # ◄ ba nhánh cần có đủ khóa con
        merged = copy.deepcopy(DEFAULT_CONFIG[section])    # ◄ bản mặc định của nhánh
        # ◄ nếu tệp có nhánh này và là từ điển thì ghi đè từng khóa lên
        if isinstance(config.get(section), dict):
            merged.update(config[section])
        config[section] = merged    # ◄ đưa kết quả hợp nhất vào cấu hình
    if not isinstance(config.get("databases"), list):    # ◄ `databases` phải là danh sách
        config["databases"] = []    # ◄ không thì đặt lại rỗng
    if not isinstance(config.get("per_db"), dict):    # ◄ `per_db` phải là từ điển
        config["per_db"] = {}

    _transform_secrets(config, encrypt=False)    # ◄ giải mã các trường bí mật tại chỗ
    return config    # ◄ trả cấu hình đầy đủ
```

### Dòng 106–112 — `save_config()`: mã hóa bản sao rồi ghi nguyên tử

```python
def save_config(path: str, data: Dict[str, Any]) -> None:
    """Ghi JSON config ra đĩa (tạo thư mục nếu cần). Ném OSError nếu không ghi được."""
    # ◄ Ghi chú gốc: mã hóa trên BẢN SAO để dữ liệu trong bộ nhớ vẫn là chuỗi thường
    # Mã hóa trên BẢN SAO để dữ liệu đang dùng trong bộ nhớ vẫn là chuỗi thường
    to_store = copy.deepcopy(data)    # ◄ bản sao sâu của dữ liệu
    _transform_secrets(to_store, encrypt=True)    # ◄ mã hóa các trường bí mật của bản sao
    # ◄ JSON UTF-8 có thụt lề, giữ nguyên tiếng Việt (`ensure_ascii=False`)
    payload = json.dumps(to_store, ensure_ascii=False, indent=2).encode("utf-8")
    # ◄ ghi tệp tạm cùng thư mục rồi `os.replace`: mất điện giữa chừng không để lại tệp dở dang
    atomic_write(Path(path), payload)
```

`save_config` ném `OSError` khi không ghi được; `DatabasePage.save_config` bắt lỗi này và hiện hộp thoại. Nếu `data` chứa giá trị mà JSON không mã hóa được (ví dụ `datetime`), `json.dumps` ném `TypeError`, không phải `OSError`, và lỗi đó sẽ không được `DatabasePage` bắt.

**Tóm tắt luồng chạy**
- `DatabasePage.__init__` gọi `load_config(đường_dẫn)`: đọc JSON, hợp nhất với `DEFAULT_CONFIG`, giải mã mật khẩu Task Scheduler.
- Các khung con sửa trực tiếp `owner.settings` (kết nối, `databases`, `per_db`...).
- `DatabasePage.save_config()` gọi `save_config(đường_dẫn_ghi, settings)`: sao chép, mã hóa bản sao, `atomic_write`.

**Lưu ý khi sửa tệp này**
- Thêm trường cấu hình mới: thêm vào `DEFAULT_CONFIG`; nếu là nhánh cấp một dạng từ điển cần giá trị mặc định cho từng khóa con thì thêm tên nhánh vào vòng lặp ở dòng 92.
- Trường bí mật mới phải thêm vào `_SECRET_FIELDS`, nếu không sẽ nằm trần trong tệp JSON.

---
