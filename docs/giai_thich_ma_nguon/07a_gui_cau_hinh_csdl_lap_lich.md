# Hộp thoại cấu hình CSDL, trang Cơ sở dữ liệu, trang Lập lịch

Nhóm này gồm ba tệp giao diện: hộp thoại nhập thông số kết nối cơ sở dữ liệu của ứng dụng (mở khi máy chưa cấu hình), trang "Cơ sở dữ liệu" có thanh bên trái và các mục MSSQL Backup tạo theo nhu cầu, và trang "Lập lịch" để Admin bật/tắt, đặt giờ các tác vụ tự động. Cả hai trang kế thừa `BasePage` (`src/gui/base_page.py`) nên có sẵn `run_async`, `ui`, `later`, `debounce`, `show_info`...

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/db_setup_dialog.py`](../../src/gui/db_setup_dialog.py) | 383 | Hộp thoại nhập, thử và lưu thông số kết nối CSDL của máy |
| [`src/gui/database_window.py`](../../src/gui/database_window.py) | 295 | Trang "Cơ sở dữ liệu" (MSSQL Backup): thanh bên trái + các trang con tạo theo nhu cầu |
| [`src/gui/schedule_window.py`](../../src/gui/schedule_window.py) | 494 | Trang "Lập lịch": Admin bật/tắt, đặt giờ, chạy thử các tác vụ tự động |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/db_setup_dialog.py`

**Vai trò.** Hộp thoại `DatabaseSetupDialog` cho người dùng nhập máy chủ SQL Server, tên cơ sở dữ liệu, kiểu đăng nhập và mật khẩu, thử kết nối rồi lưu lại. `src/main.py` (hàm `open_database_setup`, dòng 644) tạo hộp thoại này khi máy chưa có cấu hình hoặc cấu hình hỏng, và khi người dùng bấm nút cấu hình ở màn hình đăng nhập. Việc lưu thật sự do `DatabaseSettings.save()` trong `src/services/db_config.py` làm (mật khẩu mã hóa DPAPI); việc thử kết nối đi qua `MyDatabase.from_settings(...).test_connection()` trong `src/services/database_service.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `test_database_settings()` | 45–47 | Hàm thử kết nối mặc định (chạy trong luồng nền) |
| `DatabaseSetupDialog.__init__` | 53–88 | Nhận tham số, tạo trạng thái, gắn phím tắt và hẹn giờ |
| `_build()` | 91–202 | Dựng toàn bộ biểu mẫu bằng lưới (grid) |
| `_set_icon()`, `_bring_to_front()` | 204–228 | Đặt biểu tượng, đưa hộp thoại ra giữa và lên trên cùng |
| `_toggle_auth()`, `_toggle_show()`, `_set_status()`, `_set_busy()` | 231–250 | Các thao tác nhỏ trên giao diện |
| `collect()`, `_read_form()` | 252–295 | Đọc biểu mẫu thành `DatabaseSettings` đã kiểm tra |
| `_run_test()`, `_test()`, `_save()` | 297–348 | Thử kết nối nền, bấm Kiểm tra / Lưu |
| `_commit()`, `_cancel()`, `_finish()`, `destroy()` | 350–383 | Ghi tệp, đóng hộp thoại, dọn hẹn giờ |

### Dòng 1–17 — Docstring đầu tệp: mục đích và nguyên tắc an toàn

```python
"""
Hộp thoại "Cấu hình kết nối cơ sở dữ liệu".

Mục đích: tài khoản/mật khẩu kết nối CSDL KHÔNG nằm trong mã nguồn hay trong tệp exe. Mỗi máy nhập
một lần ở hộp thoại này; thông số được lưu vào %APPDATA%/<APP_FOLDER_DATA>/data/database.json với
mật khẩu mã hóa bằng Windows DPAPI (chỉ đúng tài khoản Windows trên đúng máy này giải mã được).

Hộp thoại tự mở khi:
- máy chưa có cấu hình (lần chạy đầu tiên) hoặc cấu hình hỏng/không giải mã được mật khẩu;
- người dùng bấm "⚙ Cấu hình kết nối CSDL" trên màn hình đăng nhập (đổi máy chủ, đổi mật khẩu).

An toàn:
- Mật khẩu đã lưu KHÔNG bao giờ được điền lại vào ô nhập (không ai xem được nó từ màn hình này).
- Để trống ô mật khẩu chỉ giữ lại mật khẩu cũ khi máy chủ và tên đăng nhập không đổi; đổi máy chủ
  hay tên đăng nhập thì phải nhập mật khẩu - tránh việc mật khẩu đã lưu bị gửi tới một máy chủ khác.
- Việc thử kết nối chạy trong luồng nền nên cửa sổ không bị đơ khi máy chủ không phản hồi.
"""
```

Docstring nói rõ ba cam kết thiết kế: (1) mật khẩu không nằm trong mã hay exe, mỗi máy tự nhập một lần; (2) mật khẩu đã lưu không bao giờ được điền lại vào ô nhập; (3) thử kết nối chạy luồng nền để cửa sổ không đơ. Khi sửa tệp, đừng phá các cam kết này.

### Dòng 18–36 — Import và logger

```python
# ◄ cho phép viết kiểu dữ liệu (Optional, Callable...) như chuỗi, không bị đánh giá ngay lúc nạp tệp
from __future__ import annotations

import logging
# ◄ `replace` tạo bản sao của dataclass với vài trường đổi giá trị (dùng ở `collect()`)
from dataclasses import replace
from pathlib import Path
# ◄ `TclError` là ngoại lệ của Tk khi widget đã bị hủy; `messagebox` là hộp thoại hỏi/báo chuẩn của Windows
from tkinter import TclError, messagebox
from typing import Any, Callable, Dict, Optional

import customtkinter as ctk    # ◄ CustomTkinter: bộ widget hiện đại dựng trên Tkinter

# ◄ bộ điều phối luồng giao diện của cửa sổ (có `tasks` để chạy việc nền)
from core.ui_dispatcher import get_dispatcher
from services.database_service import MyDatabase    # ◄ lớp truy cập CSDL của ứng dụng
# ◄ `DatabaseSettings` là dữ liệu cấu hình; `environment_overrides()` liệt kê biến môi trường đang ghi đè
from services.db_config import DatabaseConfigError, DatabaseSettings, environment_overrides
# ◄ đổi lỗi ODBC khó đọc thành câu tiếng Việt kèm gợi ý
from services.sql_server_session import describe_sql_error
from utils.constants import IMAGE    # ◄ `IMAGE` là từ điển tên ảnh/biểu tượng của ứng dụng
# ◄ tìm tệp tài nguyên đúng cả khi chạy từ mã nguồn lẫn từ exe đóng gói
from utils.resource import resource_path
# ◄ liệt kê các ODBC Driver dành cho SQL Server đang cài trên máy
from utils.utils import get_odbc_drivers_for_sql_server

logger = logging.getLogger(__name__)    # ◄ logger riêng của tệp này, tên lấy từ tên module
```

### Dòng 38–47 — Hằng số màu/nhãn và hàm thử kết nối mặc định

```python
# ◄ nhãn đại diện cho lựa chọn "không chỉ định driver" (để chương trình tự chọn bản mới nhất)
LATEST_DRIVER_LABEL = "(Tự chọn bản mới nhất trên máy)"
# ◄ màu chữ trạng thái thường: cặp (sáng, tối) để CustomTkinter tự chọn theo giao diện
STATUS_INFO_COLOR = ("#1f2937", "#d1d5db")
STATUS_OK_COLOR = ("#15803d", "#22c55e")    # ◄ màu báo thành công
STATUS_ERROR_COLOR = ("#b91c1c", "#f87171")    # ◄ màu báo lỗi
STATUS_WARNING_COLOR = ("#b45309", "#f59e0b")    # ◄ màu cảnh báo (cam)


def test_database_settings(settings: DatabaseSettings) -> Dict[str, Any]:
    """Thử kết nối bằng `settings` (hàm CHẶN - chạy trong luồng nền). Ném lỗi nếu thất bại."""
    # ◄ tạo `MyDatabase` từ thông số rồi chạy `test_connection()`; ném lỗi nếu không vào được máy chủ
    return MyDatabase.from_settings(settings).test_connection()
```

`test_database_settings` là giá trị mặc định của tham số `tester`. Tách thành tham số để bài kiểm thử truyền hàm giả mà không cần máy chủ thật. Hàm này CHẶN (chờ mạng), vì vậy chỉ được gọi qua `self.ui.tasks.submit` trong `_run_test()`.

### Dòng 50–65 — Lớp `DatabaseSetupDialog` và chữ ký `__init__`

```python
class DatabaseSetupDialog(ctk.CTkToplevel):    # ◄ kế thừa `CTkToplevel`: cửa sổ con nằm trên cửa sổ chủ
    """Nhập, kiểm tra và lưu thông số kết nối CSDL của ứng dụng trên máy này."""

    # ◄ dấu `*` buộc mọi tham số phía sau phải truyền theo tên, tránh nhầm thứ tự
    def __init__(self, master, *, settings: DatabaseSettings, message: str = "",
                 # ◄ hàm gọi khi lưu thành công (nhận cấu hình mới)
                 on_saved: Callable[[DatabaseSettings], None],
                 on_cancel: Callable[[], None],    # ◄ hàm gọi khi đóng mà không lưu
                 config_path: Optional[Path] = None,    # ◄ cho phép đổi nơi lưu (dùng khi kiểm thử)
                 # ◄ cho phép thay hàm thử kết nối (dùng khi kiểm thử)
                 tester: Optional[Callable[[DatabaseSettings], Dict[str, Any]]] = None) -> None:
        """
        - settings   : thông số đang có (điền sẵn vào biểu mẫu, trừ mật khẩu).
        - message    : lý do mở hộp thoại (ví dụ "Máy này chưa được cấu hình...").
        - on_saved   : gọi với DatabaseSettings mới sau khi đã lưu thành công.
        - on_cancel  : gọi khi người dùng đóng hộp thoại mà không lưu.
        - config_path: nơi lưu (mặc định là tệp cấu hình của máy trong %APPDATA%).
        - tester     : hàm thử kết nối, thay được bằng hàm giả khi kiểm thử.
        """
```

### Dòng 66–88 — `__init__`: trạng thái, phím tắt, hẹn giờ

```python
        super().__init__(master)    # ◄ khởi tạo cửa sổ con của Tk
        self._base = settings    # ◄ cấu hình đang có, làm gốc để điền sẵn biểu mẫu và để so sánh khi đọc lại
        self._on_saved = on_saved
        self._on_cancel = on_cancel
        # ◄ dùng đường dẫn truyền vào, nếu không thì tệp cấu hình của máy trong %APPDATA%
        self._config_path = Path(config_path) if config_path else DatabaseSettings.local_config_path()
        self._tester = tester or test_database_settings    # ◄ hàm thử kết nối thực sự sẽ gọi
        # ◄ cờ "hộp thoại đã đóng": mọi callback nền kiểm tra cờ này trước khi chạm vào widget
        self._closed = False
        self._busy = False    # ◄ cờ "đang thử kết nối": chặn bấm Lưu/Kiểm tra liên tiếp
        # ◄ có mật khẩu đã lưu hay không (chỉ nhớ có/không, không giữ ở ô nhập)
        self._has_saved_password = bool(settings.password)
        # ◄ bộ điều phối luồng giao diện, dùng để đẩy việc nền ra khỏi luồng Tk
        self.ui = get_dispatcher(self)

        self.title("Cấu hình kết nối cơ sở dữ liệu")
        self.resizable(False, False)
        # ◄ bấm nút X của cửa sổ cũng đi qua `_cancel` để gọi `on_cancel`
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _event: self._cancel())    # ◄ phím Esc = Hủy
        self.bind("<Return>", lambda _event: self._save())    # ◄ phím Enter = Lưu và tiếp tục

        self._build(message)    # ◄ dựng biểu mẫu
        self._toggle_auth()    # ◄ đặt trạng thái ô tên/mật khẩu đúng theo kiểu đăng nhập ban đầu
        # Các hẹn giờ được ghi lại để hủy khi hộp thoại đóng sớm (nếu không, Tk báo "invalid command
        # name" khi tới giờ gọi hàm của một cửa sổ đã bị hủy).
        # CTkToplevel tự đặt icon mặc định sau 200 ms -> đặt icon của ứng dụng sau thời điểm đó.
        # ◄ `after(ms, hàm)` là hẹn giờ của Tk (chạy hàm trên luồng giao diện sau ms mili giây); lưu mã hẹn giờ để hủy ở `destroy()`
        self._timers = [self.after(300, self._set_icon), self.after(80, self._bring_to_front)]
```

Hai hẹn giờ có lý do cụ thể: `CTkToplevel` tự đặt biểu tượng mặc định sau 200 ms nên biểu tượng của ứng dụng phải đặt sau (300 ms); còn 80 ms là để cửa sổ dựng xong kích thước thật rồi mới căn giữa. Mã hẹn giờ được giữ trong `self._timers` để `destroy()` hủy, nếu không Tk báo lỗi `invalid command name` khi hộp thoại đóng sớm.

### Dòng 90–112 — `_build()`: tiêu đề, lời dẫn và ô chọn ODBC Driver

```python
    # ------------------------------------------------------------------ dựng giao diện
    def _build(self, message: str) -> None:
        settings = self._base    # ◄ viết tắt cho gọn
        body = ctk.CTkFrame(self, corner_radius=0)    # ◄ khung nền chứa mọi thành phần
        body.pack(fill="both", expand=True)
        # ◄ cột 1 (các ô nhập) giãn theo bề ngang; cột 0 (nhãn) giữ nguyên
        body.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(body, text="Kết nối cơ sở dữ liệu của ứng dụng",    # ◄ tiêu đề lớn của hộp thoại
                     font=ctk.CTkFont(size=18, weight="bold"))\
            .grid(row=0, column=0, columnspan=2, padx=20, pady=(18, 4), sticky="w")

        # ◄ nếu có lý do mở (ví dụ "máy chưa cấu hình") thì hiện lý do, không thì câu hướng dẫn chung
        intro = message or "Nhập thông số kết nối tới SQL Server chứa dữ liệu của ứng dụng."
        # ◄ `wraplength` ngắt dòng ở 500 điểm ảnh để câu dài không làm cửa sổ rộng ra
        ctk.CTkLabel(body, text=intro, wraplength=500, justify="left",
                     # ◄ có lý do thì tô màu cảnh báo để người dùng chú ý
                     text_color=STATUS_WARNING_COLOR if message else STATUS_INFO_COLOR)\
            .grid(row=1, column=0, columnspan=2, padx=20, pady=(0, 10), sticky="w")

        # ODBC Driver
        ctk.CTkLabel(body, text="ODBC Driver:").grid(row=2, column=0, padx=(20, 10), pady=6, sticky="w")
        drivers = get_odbc_drivers_for_sql_server()    # ◄ hỏi hệ thống các ODBC Driver đã cài
        # ◄ ô chọn danh sách xổ xuống; mục đầu là nhãn "tự chọn bản mới nhất"
        self.cbo_driver = ctk.CTkComboBox(body, values=[LATEST_DRIVER_LABEL] + drivers, width=330,
                                          # ◄ `readonly`: chỉ chọn được trong danh sách, không gõ tay
                                          state="readonly")
        # ◄ chọn lại driver đã lưu nếu máy còn driver đó, không thì về nhãn tự chọn
        self.cbo_driver.set(settings.driver if settings.driver in drivers else LATEST_DRIVER_LABEL)
        self.cbo_driver.grid(row=2, column=1, padx=(0, 20), pady=6, sticky="w")
```

`self.cbo_driver.get()` sau này trả về nhãn `LATEST_DRIVER_LABEL` thì `collect()` đổi thành `None`, nghĩa là cấu hình không ghim driver nào và lớp CSDL tự chọn bản mới nhất lúc kết nối. Làm vậy để cấu hình vẫn dùng được khi máy được nâng cấp driver.

### Dòng 114–139 — Ô máy chủ, cơ sở dữ liệu và kiểu đăng nhập

```python
        # Máy chủ
        ctk.CTkLabel(body, text="Máy chủ / Instance:")\
            .grid(row=3, column=0, padx=(20, 10), pady=6, sticky="w")
        # ◄ ô nhập tên máy chủ; `\\` trong chuỗi Python là một dấu `\` thật (HOST\INSTANCE)
        self.ent_server = ctk.CTkEntry(body, width=330,
                                       placeholder_text="MAYCHU\\SQLEXPRESS hoặc 10.0.0.5,1433")
        self.ent_server.grid(row=3, column=1, padx=(0, 20), pady=6, sticky="w")
        if settings.server:    # ◄ điền sẵn máy chủ đang có
            self.ent_server.insert(0, settings.server)

        # Cơ sở dữ liệu
        ctk.CTkLabel(body, text="Cơ sở dữ liệu:").grid(row=4, column=0, padx=(20, 10), pady=6, sticky="w")
        # ◄ ô nhập tên cơ sở dữ liệu
        self.ent_database = ctk.CTkEntry(body, width=330, placeholder_text="Tên cơ sở dữ liệu")
        self.ent_database.grid(row=4, column=1, padx=(0, 20), pady=6, sticky="w")
        if settings.database:
            self.ent_database.insert(0, settings.database)    # ◄ điền sẵn tên cơ sở dữ liệu đang có

        # Chế độ đăng nhập
        ctk.CTkLabel(body, text="Đăng nhập bằng:").grid(row=5, column=0, padx=(20, 10), pady=6, sticky="w")
        # ◄ `StringVar` là biến Tk gắn với các nút radio; giá trị lạ về mặc định "sql"
        self.auth_mode = ctk.StringVar(value=settings.auth_mode if settings.auth_mode in ("sql", "windows")
                                       else "sql")
        # ◄ khung trong suốt chứa hai nút radio nằm ngang
        auth_frame = ctk.CTkFrame(body, fg_color="transparent")
        auth_frame.grid(row=5, column=1, padx=(0, 20), pady=6, sticky="w")
        # ◄ radio SQL Server; bấm vào thì gọi `_toggle_auth` để bật/tắt ô tên và mật khẩu
        ctk.CTkRadioButton(auth_frame, text="Tài khoản SQL Server", variable=self.auth_mode,
                           value="sql", command=self._toggle_auth).pack(side="left", padx=(0, 14))
        # ◄ radio Windows (đăng nhập tích hợp, không cần tài khoản/mật khẩu)
        ctk.CTkRadioButton(auth_frame, text="Tài khoản Windows", variable=self.auth_mode,
                           value="windows", command=self._toggle_auth).pack(side="left")
```

### Dòng 141–177 — Tên đăng nhập, mật khẩu, tin cậy chứng chỉ, cảnh báo biến môi trường

```python
        # Tên đăng nhập / mật khẩu
        ctk.CTkLabel(body, text="Tên đăng nhập:").grid(row=6, column=0, padx=(20, 10), pady=6, sticky="w")
        self.ent_user = ctk.CTkEntry(body, width=330, placeholder_text="Tài khoản SQL (quyền tối thiểu)")
        self.ent_user.grid(row=6, column=1, padx=(0, 20), pady=6, sticky="w")
        if settings.username:    # ◄ điền sẵn tên đăng nhập đã lưu (tên đăng nhập không bí mật)
            self.ent_user.insert(0, settings.username)

        ctk.CTkLabel(body, text="Mật khẩu:").grid(row=7, column=0, padx=(20, 10), pady=6, sticky="w")
        password_frame = ctk.CTkFrame(body, fg_color="transparent")
        password_frame.grid(row=7, column=1, padx=(0, 20), pady=6, sticky="w")
        # ◄ Ghi chú gốc của tác giả: mật khẩu đã lưu không được điền lại vào ô
        # Mật khẩu đã lưu không được điền lại vào ô: không ai xem được nó từ màn hình này
        # ◄ gợi ý trong ô trống: nếu đã có mật khẩu lưu thì nói rõ "để trống = giữ mật khẩu cũ"
        placeholder = ("Để trống = giữ mật khẩu đã lưu" if self._has_saved_password
                       else "Mật khẩu của tài khoản SQL")
        # ◄ `show="*"` che ký tự gõ vào
        self.ent_password = ctk.CTkEntry(password_frame, width=240, show="*",
                                         placeholder_text=placeholder)
        self.ent_password.pack(side="left")
        self.show_password = ctk.BooleanVar(value=False)    # ◄ biến Tk đúng/sai cho ô tích "Hiện"
        # ◄ ô tích "Hiện" để xem mật khẩu đang gõ
        self.chk_show = ctk.CTkCheckBox(password_frame, text="Hiện", width=70,
                                        variable=self.show_password, command=self._toggle_show)
        self.chk_show.pack(side="left", padx=(12, 0))

        # Tùy chọn mã hóa đường truyền
        # ◄ ô tích tin cậy chứng chỉ máy chủ (cần khi máy chủ nội bộ dùng chứng chỉ tự ký)
        self.trust_certificate = ctk.BooleanVar(value=bool(settings.trust_server_certificate))
        self.chk_trust = ctk.CTkCheckBox(
            body, text="Tin cậy chứng chỉ của máy chủ (máy chủ nội bộ dùng chứng chỉ tự ký)",
            variable=self.trust_certificate)
        self.chk_trust.grid(row=8, column=0, columnspan=2, padx=20, pady=(8, 4), sticky="w")

        # Biến môi trường / .env đang ghi đè thông số nào thì báo cho người dùng biết
        # ◄ danh sách tên thông số đang bị biến môi trường/tệp .env ghi đè
        overrides = environment_overrides()
        if overrides:    # ◄ chỉ hiện cảnh báo khi có ghi đè thật
            ctk.CTkLabel(
                body, wraplength=500, justify="left", text_color=STATUS_WARNING_COLOR,
                text=("Lưu ý: biến môi trường/tệp .env đang ghi đè " + ", ".join(overrides) + ". "
                      "Ở lần mở chương trình sau, các biến đó vẫn được ưu tiên hơn thông số lưu tại "
                      "đây - hãy sửa hoặc xóa chúng nếu muốn dùng thông số mới."))\
                .grid(row=9, column=0, columnspan=2, padx=20, pady=(4, 0), sticky="w")
```

Cảnh báo ở dòng 170–177 tránh một tình huống khó hiểu: người dùng lưu thông số mới nhưng lần mở sau chương trình vẫn dùng giá trị trong `.env`/biến môi trường vì chúng được ưu tiên cao hơn tệp lưu (xem `src/services/db_config.py`).

### Dòng 179–202 — Dòng trạng thái, các nút và ghi chú nơi lưu

```python
        # Trạng thái
        # ◄ nhãn trạng thái: hiện "Đang kiểm tra...", thành công hoặc lỗi
        self.lbl_status = ctk.CTkLabel(body, text="", wraplength=500, justify="left", anchor="w")
        self.lbl_status.grid(row=10, column=0, columnspan=2, padx=20, pady=(8, 4), sticky="ew")

        # Nút bấm
        buttons = ctk.CTkFrame(body, fg_color="transparent")    # ◄ khung chứa ba nút
        buttons.grid(row=11, column=0, columnspan=2, padx=20, pady=(6, 8), sticky="ew")
        # ◄ cột 0 giãn ra nên nút Kiểm tra dính trái, hai nút còn lại dính phải
        buttons.grid_columnconfigure(0, weight=1)
        # ◄ nút Kiểm tra kết nối (viền, nền trong suốt)
        self.btn_test = ctk.CTkButton(buttons, text="Kiểm tra kết nối", width=150,
                                      fg_color="transparent", border_width=1,
                                      text_color=("gray10", "gray90"), command=self._test)
        self.btn_test.grid(row=0, column=0, sticky="w")
        self.btn_cancel = ctk.CTkButton(buttons, text="Hủy", width=90, fg_color="gray40",    # ◄ nút Hủy
                                        hover_color="gray30", command=self._cancel)
        self.btn_cancel.grid(row=0, column=1, padx=(0, 10))
        # ◄ nút Lưu và tiếp tục
        self.btn_save = ctk.CTkButton(buttons, text="Lưu và tiếp tục", width=150, command=self._save)
        self.btn_save.grid(row=0, column=2)

        ctk.CTkLabel(    # ◄ dòng nhỏ cuối cùng: cho biết tệp lưu ở đâu và mật khẩu được bảo vệ ra sao
            body, wraplength=500, justify="left", text_color="gray55", font=ctk.CTkFont(size=11),
            text=(f"Lưu tại: {self._config_path}\n"
                  "Mật khẩu được mã hóa bằng Windows DPAPI: chỉ tài khoản Windows này trên máy này "
                  "đọc được, không nằm trong mã nguồn hay tệp cài đặt."))\
            .grid(row=12, column=0, columnspan=2, padx=20, pady=(0, 16), sticky="w")
```

### Dòng 204–210 — `_set_icon()`: đặt biểu tượng cửa sổ

```python
    def _set_icon(self) -> None:
        if self._closed:    # ◄ hộp thoại đã đóng thì không làm gì
            return
        try:
            # ◄ `iconbitmap` đặt biểu tượng .ico của cửa sổ
            self.iconbitmap(resource_path(IMAGE["ICO_IMG"]))
        # ◄ thiếu tệp biểu tượng hay widget đã hủy chỉ làm mất biểu tượng, không đáng làm hỏng hộp thoại
        except (TclError, OSError, TypeError):
            pass
```

### Dòng 212–228 — `_bring_to_front()`: căn giữa, đưa lên trên, lấy quyền nhập liệu

```python
    def _bring_to_front(self) -> None:
        """Đưa hộp thoại ra giữa màn hình, lên trên cùng và giữ quyền nhập liệu."""
        if self._closed:
            return
        try:
            self.update_idletasks()    # ◄ ép Tk tính xong kích thước thật trước khi đo
            width, height = self.winfo_width(), self.winfo_height()    # ◄ đọc kích thước hiện tại của cửa sổ
            # ◄ toạ độ x để căn giữa ngang; `max(0, ...)` không cho âm
            x = max(0, (self.winfo_screenwidth() - width) // 2)
            # ◄ toạ độ y đặt ở 1/3 chiều cao màn hình cho dễ nhìn
            y = max(0, (self.winfo_screenheight() - height) // 3)
            self.geometry(f"+{x}+{y}")    # ◄ đặt vị trí cửa sổ
            self.deiconify()    # ◄ bỏ trạng thái thu nhỏ/ẩn nếu có
            self.lift()    # ◄ đưa lên trên các cửa sổ khác
            self.focus_force()    # ◄ giành tiêu điểm bàn phím
            # ◄ `grab_set` biến hộp thoại thành "modal": cửa sổ chính không nhận chuột/phím cho tới khi đóng
            self.grab_set()
            # ◄ đặt con trỏ vào ô máy chủ nếu còn trống, ngược lại vào ô mật khẩu
            (self.ent_server if not self.ent_server.get() else self.ent_password).focus_set()
        except TclError:    # ◄ widget có thể đã bị hủy giữa chừng; bỏ qua
            pass
```

Luồng gọi: hẹn giờ 80 ms ở `__init__` -> hàm này. `grab_set()` thất bại nếu cửa sổ chưa hiển thị nên việc gọi sau `deiconify()`/`lift()` là có chủ ý.

### Dòng 230–250 — Các thao tác nhỏ: bật/tắt ô, hiện mật khẩu, trạng thái, bận

```python
    # ------------------------------------------------------------------ xử lý sự kiện
    def _toggle_auth(self) -> None:
        """Đăng nhập bằng tài khoản Windows thì không cần tên đăng nhập/mật khẩu."""
        # ◄ kiểu SQL thì cho nhập, kiểu Windows thì khóa
        state = "normal" if self.auth_mode.get() == "sql" else "disabled"
        self.ent_user.configure(state=state)    # ◄ ô tên đăng nhập
        self.ent_password.configure(state=state)    # ◄ ô mật khẩu
        self.chk_show.configure(state=state)    # ◄ ô tích "Hiện" cũng khóa theo

    def _toggle_show(self) -> None:
        # ◄ đổi giữa hiện chữ thường và che bằng dấu *
        self.ent_password.configure(show="" if self.show_password.get() else "*")

    def _set_status(self, text: str, color=STATUS_INFO_COLOR) -> None:
        self.lbl_status.configure(text=text, text_color=color)    # ◄ đổi chữ và màu của dòng trạng thái

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy    # ◄ nhớ trạng thái bận để `_test`/`_save` từ chối bấm trùng
        if self._closed:    # ◄ hộp thoại đã đóng thì không còn nút để đổi
            return      # Hộp thoại vừa đóng (lưu xong): không còn nút nào để đổi trạng thái
        state = "disabled" if busy else "normal"    # ◄ bận thì khóa nút, rảnh thì mở lại
        for button in (self.btn_test, self.btn_save):    # ◄ hai nút gây ra việc thử kết nối
            button.configure(state=state)
```

### Dòng 252–288 — `collect()`: đọc và kiểm tra biểu mẫu

```python
    def collect(self) -> DatabaseSettings:
        """Đọc biểu mẫu thành DatabaseSettings đã kiểm tra. Ném DatabaseConfigError nếu thiếu/sai."""
        base = self._base    # ◄ cấu hình gốc
        driver = self.cbo_driver.get().strip()    # ◄ driver đang chọn (có thể là nhãn "tự chọn")
        server = self.ent_server.get().strip()
        database = self.ent_database.get().strip()
        mode = self.auth_mode.get()
        # ◄ kiểu Windows thì bỏ qua tên đăng nhập
        username = self.ent_user.get().strip() if mode == "sql" else ""
        password = self.ent_password.get() if mode == "sql" else ""    # ◄ kiểu Windows thì bỏ qua mật khẩu

        if not server:    # ◄ thiếu máy chủ thì báo lỗi bằng `DatabaseConfigError`
            raise DatabaseConfigError("Hãy nhập tên máy chủ SQL Server.")
        if not database:
            raise DatabaseConfigError("Hãy nhập tên cơ sở dữ liệu.")
        if mode == "sql" and not username:    # ◄ kiểu SQL mà thiếu tên đăng nhập
            raise DatabaseConfigError("Hãy nhập tên đăng nhập SQL Server.")
        # ◄ kiểu SQL mà ô mật khẩu để trống: có thể giữ mật khẩu cũ, nhưng chỉ khi đúng cùng đích
        if mode == "sql" and not password:
            # ◄ `casefold()` so sánh không phân biệt hoa/thường tên máy chủ
            same_target = (server.casefold() == (base.server or "").casefold()
                           and username == (base.username or ""))
            # ◄ có mật khẩu cũ và vẫn cùng máy chủ + tên đăng nhập thì dùng lại mật khẩu cũ
            if self._has_saved_password and same_target:
                password = base.password or ""
            # ◄ đã đổi máy chủ hoặc tên đăng nhập thì BẮT BUỘC nhập lại, không gửi mật khẩu cũ sang nơi khác
            elif self._has_saved_password:
                raise DatabaseConfigError(
                    "Bạn đã đổi máy chủ hoặc tên đăng nhập: hãy nhập mật khẩu của tài khoản SQL.")
            else:    # ◄ chưa từng có mật khẩu thì phải nhập
                raise DatabaseConfigError("Hãy nhập mật khẩu của tài khoản SQL.")

        return replace(    # ◄ `replace` tạo bản sao cấu hình gốc với các trường mới
            base,
            server=server,
            database=database,
            auth_mode=mode,
            username=username or None,    # ◄ `None` thay cho chuỗi rỗng để cấu hình sạch
            password=password or None,
            # ◄ nhãn "tự chọn" hoặc trống -> `None` (không ghim driver)
            driver=None if not driver or driver == LATEST_DRIVER_LABEL else driver,
            trust_server_certificate=bool(self.trust_certificate.get()),
        # ◄ `.validated()` kiểm tra lần cuối (ví dụ chế độ đăng nhập hợp lệ); ném `DatabaseConfigError` nếu sai
        ).validated()
```

Đây là chỗ giữ cam kết an toàn thứ hai của docstring: mật khẩu cũ chỉ được dùng lại khi `server` (không phân biệt hoa/thường) và `username` đều không đổi. Ví dụ: đã lưu `MAY1\SQLEXPRESS` + `app_user`; đổi sang `MAY2` mà để trống mật khẩu sẽ bị từ chối với thông báo "Bạn đã đổi máy chủ...".

### Dòng 290–324 — `_read_form()` và `_run_test()`: thử kết nối trong luồng nền

```python
    def _read_form(self) -> Optional[DatabaseSettings]:
        try:
            return self.collect()    # ◄ đọc biểu mẫu; lỗi hợp lệ hóa là chuyện bình thường của người dùng
        except DatabaseConfigError as error:
            self._set_status(str(error), STATUS_ERROR_COLOR)    # ◄ hiện lỗi đỏ trên dòng trạng thái
            return None    # ◄ trả `None` để nơi gọi dừng

    def _run_test(self, settings: DatabaseSettings,
                  on_ok: Optional[Callable[[], None]] = None,
                  on_failed: Optional[Callable[[str], None]] = None) -> None:
        """Thử kết nối trong luồng nền; kết quả hiện ở dòng trạng thái."""
        self._set_busy(True)    # ◄ khóa nút, đánh dấu bận
        self._set_status("Đang kiểm tra kết nối...")

        # ◄ hàm chạy khi thử thành công (trên luồng giao diện)
        def succeeded(info: Dict[str, Any]) -> None:
            self._set_status(    # ◄ hiện thông tin máy chủ/CSDL/đăng nhập/phiên bản màu xanh
                f"Kết nối thành công: máy chủ {info.get('server')}, cơ sở dữ liệu {info.get('database')}, "
                f"đăng nhập {info.get('login')} (SQL Server {info.get('version')}).", STATUS_OK_COLOR)
            if on_ok is not None:    # ◄ nếu nơi gọi truyền `on_ok` (ví dụ lưu) thì chạy tiếp
                on_ok()

        def failed(error: BaseException) -> None:    # ◄ hàm chạy khi thử thất bại
            explanation = describe_sql_error(error)    # ◄ đổi lỗi ODBC thành câu dễ hiểu
            self._set_status("Không kết nối được: " + explanation, STATUS_ERROR_COLOR)
            # ◄ nếu nơi gọi truyền `on_failed` (ví dụ hỏi "vẫn lưu?") thì chạy tiếp
            if on_failed is not None:
                on_failed(explanation)

        # ◄ đẩy việc thử kết nối sang luồng nền; các callback tự quay về luồng giao diện
        self.ui.tasks.submit(
            self._tester, settings,
            on_success=succeeded, on_error=failed,
            on_done=lambda: self._set_busy(False),    # ◄ `on_done` luôn chạy cuối cùng: mở lại các nút
            # ◄ `guard`: hộp thoại đã đóng thì bỏ qua mọi callback, không chạm widget đã hủy
            guard=lambda: not self._closed,
            name="DatabaseSetupTest",    # ◄ tên tác vụ để ghi log/chẩn đoán
            # ◄ không ghi traceback vì lỗi kết nối ở đây là thông tin cho người dùng
            log_errors=False,       # Lỗi kết nối ở đây là thông tin cho người dùng, không phải lỗi phần mềm
        )
```

`_tester` có thể chạy tới hết thời gian chờ đăng nhập của ODBC (vài giây đến hàng chục giây) nên bắt buộc ở luồng nền; nếu chạy thẳng trên luồng Tk thì cửa sổ "Not responding". `on_success`/`on_error` chỉ chạy một trong hai, `on_done` chạy sau cùng.

### Dòng 326–348 — `_test()` và `_save()`

```python
    def _test(self) -> None:
        if self._busy or self._closed:    # ◄ đang bận hoặc đã đóng thì bỏ qua lần bấm
            return
        settings = self._read_form()    # ◄ đọc biểu mẫu; sai thì dừng (lỗi đã hiện)
        if settings is not None:
            self._run_test(settings)    # ◄ chỉ thử kết nối, không lưu

    def _save(self) -> None:
        """Thử kết nối rồi lưu; kết nối thất bại thì hỏi lại trước khi lưu."""
        if self._busy or self._closed:
            return
        settings = self._read_form()
        if settings is None:
            return

        def ask_save_anyway(explanation: str) -> None:    # ◄ hàm chạy khi thử thất bại lúc đang Lưu
            # ◄ `askyesno` hỏi Có/Không; `default="no"` để Enter không vô tình chọn Có
            if messagebox.askyesno(
                    "Kết nối thất bại",
                    f"{explanation}\n\nVẫn lưu thông số này? (Chương trình sẽ chưa đăng nhập được "
                    "cho tới khi kết nối được tới cơ sở dữ liệu.)", parent=self, default="no"):
                self._commit(settings)    # ◄ người dùng chọn "Có": lưu dù chưa kết nối được

        # ◄ thử kết nối: thành công -> `_commit`; thất bại -> hỏi có vẫn lưu không
        self._run_test(settings, on_ok=lambda: self._commit(settings), on_failed=ask_save_anyway)
```

Thiết kế "hỏi lại" cho phép cài máy khi máy chủ SQL tạm thời chưa bật: Admin vẫn lưu được thông số, chỉ là đăng nhập sẽ chưa được. Lưu ý lambda ở dòng 348 và hàm lồng ở 341 bắt biến `settings` của lần bấm đó, không bị đổi nếu người dùng sửa biểu mẫu trong lúc đang thử (nút đã bị khóa nên gần như không xảy ra).

### Dòng 350–383 — `_commit()`, `_cancel()`, `_finish()`, `destroy()`

```python
    def _commit(self, settings: DatabaseSettings) -> None:
        try:
            # ◄ `settings.save(...)` ghi `database.json` (mật khẩu mã hóa DPAPI) và trả đường dẫn đã ghi
            path = settings.save(self._config_path)
        except (OSError, DatabaseConfigError) as error:    # ◄ lỗi ghi đĩa hoặc cấu hình không hợp lệ
            # ◄ ghi log để chẩn đoán
            logger.error("Không lưu được cấu hình kết nối cơ sở dữ liệu: %s", error)
            messagebox.showerror("Cấu hình kết nối",    # ◄ báo người dùng, hộp thoại vẫn mở để họ thử lại
                                 f"Không lưu được thông số vào:\n{self._config_path}\n\n{error}",
                                 parent=self)
            return
        # ◄ ghi log đường dẫn (không ghi mật khẩu)
        logger.info("Đã lưu cấu hình kết nối cơ sở dữ liệu vào %s", path)
        self._finish(lambda: self._on_saved(settings))    # ◄ đóng hộp thoại rồi báo `on_saved(settings)`

    def _cancel(self) -> None:
        if not self._closed:    # ◄ đóng mà không lưu thì gọi `on_cancel`
            self._finish(self._on_cancel)

    def _finish(self, callback: Callable[[], None]) -> None:
        self._closed = True    # ◄ đánh dấu đóng ngay để các callback nền đang chờ không chạm widget
        try:
            self.grab_release()    # ◄ nhả quyền modal
        except TclError:
            pass
        self.destroy()    # ◄ hủy cửa sổ Tk
        callback()    # ◄ gọi callback cuối cùng (có thể mở màn hình đăng nhập)

    def destroy(self):    # ◄ ghi đè `destroy` của Tk để dọn hẹn giờ trước
        """Đánh dấu đã đóng để kết quả thử kết nối còn đang chạy không chạm vào widget đã hủy."""
        # ◄ đặt cờ đóng cả khi `destroy()` được gọi từ nơi khác (ví dụ cửa sổ chủ đóng)
        self._closed = True
        # ◄ `getattr(..., ())`: phòng khi `destroy` chạy trước khi `_timers` được tạo (lỗi trong `__init__`)
        for timer in getattr(self, "_timers", ()):
            try:
                self.after_cancel(timer)    # ◄ hủy từng hẹn giờ chưa tới
            except (TclError, ValueError):
                pass
        super().destroy()    # ◄ gọi `destroy` gốc của Tk
```

`_finish` đặt `_closed = True` TRƯỚC khi hủy cửa sổ và gọi callback SAU khi hủy: nhờ vậy `on_saved` của `main.py` có thể mở ngay cửa sổ khác mà không còn hộp thoại modal cũ. `_set_busy()` được `on_done` gọi muộn hơn cả `destroy`, nhưng đã có cờ `_closed` chặn nên không ném lỗi.

**Tóm tắt luồng chạy**
- `main.py` tạo `DatabaseSetupDialog(...)`; `__init__` dựng biểu mẫu, gắn Esc/Enter và hẹn hai việc (căn giữa 80 ms, đặt biểu tượng 300 ms).
- Người dùng nhập, bấm "Kiểm tra kết nối" -> `_test()` -> `_read_form()` -> `collect()` -> `_run_test()` đẩy `MyDatabase.from_settings(...).test_connection()` sang luồng nền.
- Kết quả quay lại luồng giao diện qua `succeeded`/`failed`, hiện trên `lbl_status`, rồi `on_done` mở lại nút.
- Bấm "Lưu và tiếp tục" -> `_save()` thử kết nối; thành công thì `_commit()`, thất bại thì hỏi "vẫn lưu?".
- `_commit()` gọi `settings.save(...)`; xong thì `_finish(on_saved)` hủy hộp thoại rồi báo `main.py` (`_on_database_configured`).
- Hủy/Esc/nút X -> `_cancel()` -> `_finish(on_cancel)`.

**Lưu ý khi sửa tệp này**
- Mọi callback chạm widget phải kiểm tra `self._closed` (như `_set_busy`, `_set_icon`) vì kết quả nền có thể về sau khi hộp thoại đã đóng.
- Thêm trường cấu hình mới: sửa `DatabaseSettings` trong `src/services/db_config.py`, thêm ô ở `_build()` và đưa vào `replace(...)` ở `collect()`.
- Không điền mật khẩu đã lưu vào ô nhập (cam kết an toàn ở docstring).

---

## `src/gui/database_window.py`

**Vai trò.** Lớp `DatabasePage` là trang tổng của mục "Cơ sở dữ liệu" trên thanh điều hướng chính. `src/gui/navigation.py` (dòng 105) khai báo `frame_class=DatabasePage` cho Admin và User. Trang giữ trạng thái dùng chung cho mọi trang con trong `src/gui/backup_page/`: phiên kết nối SQL Server (`self.sql`), cấu hình JSON (`self.settings`) và tập CSDL được chọn (`self.selected_databases`). Các trang con (`BackupFrame`) tự tạo ở lần mở đầu tiên (lazy-load) rồi được giữ lại. Đọc/ghi tệp cấu hình đi qua `src/utils/app_config.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `_PAGE_CLASSES` | 50–58 | Bảng khóa trang -> lớp frame con |
| `DatabasePage.__init__` | 70–95 | Khởi tạo trạng thái chung, bố cục 1x2, mở trang Kết nối |
| `connection_string`, `notify_*`, `_call` | 100–123 | Chuỗi kết nối và phát tín hiệu cho các trang con |
| `_build_sidebar()` | 128–161 | Thanh bên trái với các nút điều hướng |
| `_build_content()`, `_get_page()` | 166–193 | Vùng nội dung và tạo trang con theo nhu cầu |
| `show_page()` | 195–232 | Chuyển trang, ẩn trang cũ, tô nút đang chọn |
| `on_show()`, `on_hide()` | 234–244 | Chuyển tiếp vòng đời xuống trang con đang hiện |
| `add_database_for_backup()`, `timestamp_str()`, `save_config()` | 249–285 | Tiện ích dùng chung cho trang con |
| khối `__main__` | 288–295 | Chạy thử trang độc lập |

### Dòng 1–13 — Docstring đầu tệp

```python
# -*- coding: utf-8 -*-
"""
DatabasePage (lazy-load)
- Trang tổng: sidebar bên trái + vùng nội dung bên phải.
- Khởi tạo trang con theo nhu cầu (lazy-load) => khởi động nhanh, tiết kiệm tài nguyên.
- Giữ state chia sẻ: phiên kết nối SQL Server, danh sách DB được chọn, cấu hình JSON.
- Tích hợp lưu/đọc cấu hình qua utils.app_config (data/backup/scheduler.json).

Cấu trúc kết nối:
- `self.sql` (SqlServerSession) là NƠI DUY NHẤT giữ thông số kết nối tới máy chủ SQL mà người dùng
  nhập ở mục "Kết nối". Các trang con gọi `self.sql.query(...)` / `self.sql.execute(...)` /
  `with self.sql.connect() as conn:` trong luồng nền; mỗi thao tác dùng một connection ngắn hạn.
"""
```

Docstring nhấn mạnh quy ước kết nối: `self.sql` là nơi duy nhất giữ thông số kết nối SQL do người dùng nhập ở mục "Kết nối". Trang con mở connection ngắn hạn mỗi thao tác, trong luồng nền.

### Dòng 15–47 — Import và đường dẫn cấu hình

```python
import logging    # ◄ thư viện chuẩn: ghi nhật ký
from typing import Optional, Dict, Any, Set    # ◄ các kiểu dữ liệu để gợi ý
from datetime import datetime    # ◄ lấy giờ hiện tại để đóng dấu tên tệp backup
import customtkinter as ctk    # ◄ CustomTkinter: bộ widget

# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
import os,sys    # ◄ `os`, `sys` dùng để thêm thư mục `src` vào đường dẫn tìm module khi chạy tệp trực tiếp
# ◄ thư mục `src` = thư mục cha của thư mục `gui`
PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# ◄ thêm vào `sys.path` để `from gui...` import được khi chạy `python src/gui/database_window.py`
sys.path.append(PROJECT_DIR)

# ◄ `data_path` cho biết tệp trong thư mục `data` (bản người dùng hay bản mặc định)
from core.paths import data_path
from gui.base_page import BasePage    # ◄ lớp nền của mọi trang (run_async, ui, show_info...)
# ◄ `flush_pending_scaling` hoàn tất việc co giãn theo DPI trước khi hiện trang
from gui.dpi import flush_pending_scaling
# Các frame con
from gui.backup_page import (    # ◄ nhập 7 lớp frame con từ gói `gui.backup_page`
    DashboardFrame,
    ConnectionFrame,
    DatabasesFrame,
    ScheduleFrame,
    RestoreFrame,
    LogsFrame,
    MonitorFrame,
)
# ◄ lớp CSDL chính của ứng dụng (chỉ để khai báo kiểu tham số)
from services.database_service import MyDatabase
from services.sql_server_session import SqlServerSession    # ◄ phiên kết nối SQL Server dùng chung của trang
from utils.app_config import load_config, save_config    # ◄ đọc/ghi JSON cấu hình riêng của trang backup
# ◄ `FILE_PATH` chứa tên tệp tài nguyên; `BACKUP_CONFIG` là "backup/scheduler.json"
from utils.constants import FILE_PATH
from utils.utils import get_odbc_drivers_for_sql_server    # ◄ liệt kê ODBC Driver đã cài

logger = logging.getLogger(__name__)    # ◄ logger của tệp

# Tệp cấu hình của trang (tính từ thư mục data); giữ tên CONFIG_PATH để tương thích
# ◄ đường dẫn tương đối kiểu cũ; tên được giữ để mã cũ còn dùng (hiện trang tự dùng `data_path`)
CONFIG_PATH = "data/" + FILE_PATH["BACKUP_CONFIG"]
```

Dòng 21–23 là một mẹo chạy thử: thêm `src` vào `sys.path` ngay cả khi module được import bình thường. Việc này vô hại nhưng làm `sys.path` có thêm một mục lặp lại; không cần sửa. `CONFIG_PATH` (dòng 47) hiện không còn được dùng trong tệp; nếu muốn dọn dẹp hãy tìm trước xem tệp nào khác còn nhập nó.

### Dòng 49–58 — `_PAGE_CLASSES`: khóa trang -> lớp frame

```python
# Lớp frame tương ứng với từng mục của sidebar (tạo khi người dùng mở lần đầu)
_PAGE_CLASSES = {    # ◄ từ điển tra cứu để `_get_page()` biết tạo lớp nào cho khóa nào
    "Connection": ConnectionFrame,    # ◄ mục "Kết nối": nhập thông số, kiểm tra kết nối
    "Dashboard": DashboardFrame,    # ◄ Dashboard tổng quan
    "Monitor": MonitorFrame,    # ◄ Giám sát
    "Databases": DatabasesFrame,    # ◄ quản trị từng CSDL (bọc `DatabaseAdminFrame`)
    "Schedule": ScheduleFrame,    # ◄ Lịch backup
    "Restore": RestoreFrame,    # ◄ Restore
    "Logs": LogsFrame,    # ◄ Logs: lịch sử sao lưu
}
```

Muốn thêm một mục mới cho trang này: tạo lớp kế thừa `BackupFrame`, xuất ra trong `gui/backup_page/__init__.py`, thêm vào `_PAGE_CLASSES` và thêm một dòng vào `_nav_defs` ở `_build_sidebar()`.

### Dòng 61–95 — `DatabasePage` và `__init__`

```python
class DatabasePage(BasePage):    # ◄ kế thừa `BasePage` nên có `run_async`, `ui`, `later`, `show_error`...
    """
    Trang tổng điều khiển MSSQL Backup:
      - Sidebar các mục: Kết nối / Dashboard / Giám sát / Database / Lịch Backup / Restore / Logs
      - Content hiển thị page tương ứng (tạo/lưu page theo lazy-load)
      - State dùng chung giữa các page thông qua self: phiên kết nối, cấu hình, danh sách DB...
    """
    ACTIVE_COLOR = ("gray75", "gray25")    # ◄ màu của nút điều hướng đang chọn (cặp sáng/tối)

    # ◄ `database_service` và `app_context` được truyền cho `BasePage` (thành `self.db`, `self.context`)
    def __init__(self, parent, database_service: MyDatabase = None, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)    # ◄ gọi `BasePage.__init__`

        # Danh sách driver ODBC khả dụng (đọc một lần)
        # ◄ danh sách ODBC Driver đọc một lần, để mục Kết nối dùng lại
        self.odbc_drivers = get_odbc_drivers_for_sql_server()

        # Phiên kết nối tới máy chủ SQL do người dùng nhập ở mục "Kết nối"
        # ◄ phiên kết nối SQL Server; chưa cấu hình cho tới khi người dùng kết nối thành công
        self.sql = SqlServerSession()

        # Đọc cấu hình JSON: bản người dùng đã lưu, nếu chưa có thì bản mặc định đi kèm chương trình
        # ◄ đọc cấu hình JSON; thiếu tệp hoặc lỗi thì nhận bản mặc định (`DEFAULT_CONFIG`)
        self.settings: Dict[str, Any] = load_config(str(data_path(FILE_PATH["BACKUP_CONFIG"])))

        # Tập hợp DB đã chọn để backup (đồng bộ từ cấu hình)
        self.selected_databases: Set[str] = {    # ◄ tập (set) tên CSDL được chọn để backup, lấy từ cấu hình
            # ◄ lọc bỏ phần tử không phải chuỗi để cấu hình hỏng không làm sập
            name for name in self.settings.get("databases", []) if isinstance(name, str)}

        # ------------------------- BỐ CỤC 1x2 -------------------------
        # Cột 0: sidebar, cột 1: content
        self.grid_rowconfigure(0, weight=1)    # ◄ hàng 0 giãn theo chiều dọc
        # ◄ cột 1 (vùng nội dung) giãn theo chiều ngang, cột 0 (thanh bên) giữ cố định
        self.grid_columnconfigure(1, weight=1)

        self._build_sidebar()    # ◄ dựng thanh bên
        self._build_content()    # ◄ dựng vùng nội dung

        # Mặc định mở trang Kết nối khi vào màn hình chính
        self.show_page("Connection")    # ◄ mặc định vào mục Kết nối
```

`load_config` luôn trả về cấu trúc đầy đủ (có `connection`, `databases`, `per_db`...), nên các trang con có thể truy cập `self.owner.settings["connection"]` mà không sợ thiếu khóa.

### Dòng 97–123 — Kết nối: `connection_string` và các hàm thông báo

```python
    # ======================================================================
    # Kết nối
    # ======================================================================
    @property    # ◄ `@property` cho phép đọc `page.connection_string` như một thuộc tính
    def connection_string(self) -> Optional[str]:
        """Chuỗi kết nối hiện tại (None nếu chưa kết nối). Giữ lại để tương thích mã cũ."""
        info = self.sql.info    # ◄ thông số kết nối hiện tại, hoặc `None` nếu chưa kết nối
        return info.connection_string() if info is not None else None    # ◄ trả chuỗi kết nối hoặc `None`

    def notify_connection_changed(self):    # ◄ khi kết nối đổi, báo cho mọi trang con ĐÃ được tạo
        """Báo cho các trang con đã tạo biết kết nối vừa thay đổi (để nạp lại dữ liệu)."""
        for page in self.pages.values():    # ◄ `self.pages` là kho trang đã tạo (trang chưa mở thì chưa có)
            self._call(page, "on_connection_changed")    # ◄ gọi hàm `on_connection_changed` của trang nếu có

    def notify_databases_changed(self):    # ◄ khi tập CSDL được chọn đổi, báo cho các trang con
        """Báo cho các trang con đã tạo biết danh sách CSDL được chọn vừa thay đổi."""
        for page in self.pages.values():
            self._call(page, "on_databases_changed")

    @staticmethod    # ◄ `@staticmethod`: hàm không cần `self`
    def _call(page, hook_name: str):
        hook = getattr(page, hook_name, None)    # ◄ lấy hàm theo tên nếu trang có
        if callable(hook):    # ◄ chỉ gọi khi thật sự là hàm
            try:
                hook()
            # ◄ bắt mọi lỗi của một trang con để lỗi ở trang này không chặn thông báo cho trang khác
            except Exception:  # pylint: disable=broad-except
                # ◄ ghi log kèm traceback
                logger.exception("Lỗi %s của trang %s", hook_name, type(page).__name__)
```

Thiết kế "phát tín hiệu": trang con ghi đè `on_connection_changed`/`on_databases_changed` (khai báo rỗng trong `BackupFrame`) để tự nạp lại dữ liệu. `ConnectionFrame` gọi `owner.notify_connection_changed()` sau khi kết nối đổi.

### Dòng 125–161 — `_build_sidebar()`: thanh bên trái

```python
    # ======================================================================
    # Sidebar (bên trái)
    # ======================================================================
    def _build_sidebar(self):
        """Tạo sidebar với danh sách nút điều hướng."""
        self.sidebar = ctk.CTkFrame(self)    # ◄ khung chứa thanh bên
        self.sidebar.grid(row=0, column=0, sticky="nsew")    # ◄ đặt ở cột 0, giãn đủ bốn hướng (`nsew`)
        self.sidebar.grid_columnconfigure(0, weight=1)    # ◄ cột 0 của thanh bên giãn để nút rộng bằng thanh

        # Tiêu đề khu vực
        ctk.CTkLabel(    # ◄ tiêu đề "MSSQL Backup" ở đầu thanh bên
            self.sidebar,
            text="MSSQL Backup",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).grid(row=0, column=0, padx=20, pady=(20, 10))

        # Danh sách các page: (text hiển thị, key nội bộ)
        self._nav_defs = [    # ◄ danh sách (nhãn hiển thị, khóa nội bộ) theo thứ tự nút từ trên xuống
            ("Kết nối", "Connection"),    # ◄ khóa phải trùng với khóa trong `_PAGE_CLASSES`
            ("Dashboard", "Dashboard"),
            ("Giám sát", "Monitor"),
            ("Database", "Databases"),
            ("Lịch Backup", "Schedule"),
            ("Restore", "Restore"),
            ("Logs", "Logs"),
        ]

        # Tạo các nút điều hướng theo danh sách trên
        self.nav_buttons: Dict[str, ctk.CTkButton] = {}    # ◄ từ khóa -> nút, để tô màu nút đang chọn
        # ◄ `enumerate(..., start=1)`: hàng 0 là tiêu đề nên nút bắt đầu từ hàng 1
        for idx, (text, key) in enumerate(self._nav_defs, start=1):
            # ◄ nút nền trong suốt khi chưa chọn
            btn = ctk.CTkButton(self.sidebar, text=text, fg_color="transparent",
                                # ◄ `k=key` chốt giá trị của vòng lặp hiện tại; thiếu nó mọi nút sẽ mở trang cuối cùng
                                command=lambda k=key: self.show_page(k))
            btn.grid(row=idx, column=0, padx=20, pady=6, sticky="ew")    # ◄ đặt nút vào lưới
            self.nav_buttons[key] = btn    # ◄ nhớ nút theo khóa

        # Khoảng trống giãn ở cuối
        # ◄ hàng cuối giãn để đẩy các nút lên trên
        self.sidebar.grid_rowconfigure(len(self._nav_defs) + 1, weight=1)
```

### Dòng 163–193 — `_build_content()` và `_get_page()`: tạo trang con theo nhu cầu

```python
    # ======================================================================
    # Content (vùng chính, lazy-load)
    # ======================================================================
    def _build_content(self):
        """Khởi tạo vùng nội dung và kho chứa trang con (lazy)."""
        self.content = ctk.CTkFrame(self)    # ◄ khung vùng nội dung bên phải
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        # Lưu các frame đã tạo để tái sử dụng (key -> frame)
        self.pages: Dict[str, ctk.CTkFrame] = {}    # ◄ kho các trang con đã tạo (khóa -> frame)
        self.active_key: Optional[str] = None  # page hiện đang hiển thị    # ◄ khóa trang đang hiển thị

    def _get_page(self, key: str) -> Optional[ctk.CTkFrame]:
        """
        Lấy (hoặc tạo) frame theo key. Chỉ tạo khi lần đầu gọi -> lazy-load.
        """
        if key in self.pages:    # ◄ đã tạo rồi thì dùng lại
            return self.pages[key]

        page_class = _PAGE_CLASSES.get(key)    # ◄ tìm lớp theo khóa
        if page_class is None:    # ◄ khóa không có trong bảng
            # Không có key hợp lệ -> trả None
            logger.warning("Yêu cầu trang không hợp lệ: %s", key)    # ◄ ghi cảnh báo
            return None

        # Ghi vào kho để tái sử dụng; trang chỉ được đưa lên lưới trong show_page()
        # ◄ tạo trang con: nhận (frame cha = vùng nội dung, trang chủ = `self`)
        page = page_class(self.content, self)
        self.pages[key] = page    # ◄ cất vào kho để lần sau dùng lại, không tạo lại
        return page
```

Lazy-load giúp khởi động nhanh: chỉ mục "Kết nối" được tạo lúc đầu; mục như Restore/Logs chỉ được tạo khi bấm. Hệ quả: `notify_*` chỉ chạm các trang đã tạo, còn trang tạo sau phải tự đọc trạng thái hiện tại (ví dụ `LogsFrame.on_show` kiểm tra `sql.is_configured`).

### Dòng 195–232 — `show_page()`: chuyển trang

```python
    def show_page(self, key: str):
        """
        Hiển thị trang theo key:
          - Lấy/tạo trang yêu cầu
          - Ẩn trang hiện tại
          - Hiện trang mới và cập nhật màu nút điều hướng
        """
        # ◄ đã đang hiện đúng trang này rồi thì không làm gì
        if key == self.active_key and key in self.pages:
            return
        try:    # ◄ bắt lỗi khi tạo trang con để một trang hỏng không làm sập cả ứng dụng
            page = self._get_page(key)    # ◄ lấy hoặc tạo trang
        except Exception:  # pylint: disable=broad-except
            logger.exception("Không tạo được trang %s", key)    # ◄ ghi lỗi kèm traceback
            # ◄ hộp thoại báo người dùng xem log
            self.show_error("Lỗi", f"Không mở được mục \"{key}\".\nXem tệp log để biết chi tiết.")
            return
        if not page:
            return

        # ◄ Ghi chú gốc: dùng grid_forget thay grid_remove vì CustomTkinter tự hiện lại widget bị grid_remove khi đổi DPI
        # Ẩn trang cũ (nếu có). Dùng grid_forget thay cho grid_remove: CustomTkinter tự hiện lại
        # widget ẩn bằng grid_remove khi cửa sổ sang màn hình có DPI khác (xem gui/dpi.py).
        # ◄ trang đang hiện (nếu có)
        previous = self.pages.get(self.active_key) if self.active_key else None
        if previous is not None:
            previous.grid_forget()    # ◄ có trang cũ thì ẩn nó
            self._call(previous, "on_hide")    # ◄ báo trang cũ `on_hide`
            if self.active_key in self.nav_buttons:
                # Màu nút cũ về trong suốt
                # ◄ trả màu nút cũ về trong suốt
                self.nav_buttons[self.active_key].configure(fg_color="transparent")

        # Hiện trang mới (hoàn tất việc co giãn theo DPI còn chờ ở nền trước khi trang lộ ra)
        # ◄ hoàn tất việc co giãn DPI còn chờ ở nền trước khi trang mới lộ ra (tránh nhấp nháy)
        flush_pending_scaling(self)
        page.grid(row=0, column=0, sticky="nsew")    # ◄ đặt trang mới vào ô (0, 0) của vùng nội dung
        self.active_key = key    # ◄ ghi nhớ trang đang hiện
        if key in self.nav_buttons:
            # Đánh dấu nút đang chọn
            self.nav_buttons[key].configure(fg_color=self.ACTIVE_COLOR)    # ◄ tô nút đang chọn
        self._call(page, "on_show")    # ◄ báo trang mới `on_show`

        logger.info("Đã chuyển sang trang: %s", key)    # ◄ ghi log chuyển trang
```

### Dòng 234–244 — `on_show()` và `on_hide()` của chính `DatabasePage`

```python
    def on_show(self):    # ◄ được `main.py`/điều hướng gọi khi mục "Cơ sở dữ liệu" được mở lại
        """Trang Cơ sở dữ liệu được mở lại từ thanh điều hướng chính: báo cho trang con đang hiện."""
        page = self.pages.get(self.active_key) if self.active_key else None    # ◄ trang con đang hiện
        if page is not None:
            self._call(page, "on_show")    # ◄ có thì báo `on_show` cho nó

    def on_hide(self):    # ◄ được gọi khi người dùng rời sang mục khác của ứng dụng
        """Người dùng chuyển sang mục khác của ứng dụng: báo cho trang con đang hiện."""
        page = self.pages.get(self.active_key) if self.active_key else None
        if page is not None:
            self._call(page, "on_hide")
```

Hai hàm này là cầu nối vòng đời: `on_show`/`on_hide` của trang cha chuyển tiếp xuống trang con ĐANG HIỆN, nên ví dụ `LogsFrame.on_show` mới được gọi lại khi quay về trang này.

### Dòng 246–285 — Tiện ích dùng chung: thêm CSDL, nhãn thời gian, lưu cấu hình

```python
    # ======================================================================
    # Tiện ích chia sẻ cho các frame con
    # ======================================================================
    # ◄ thêm tên CSDL vào danh sách backup; trả `True` nếu là mới
    def add_database_for_backup(self, name: str) -> bool:
        """
        Thêm DB vào danh sách backup (set) và trả True nếu là phần tử mới
        (False nếu đã tồn tại).
        """
        if name in self.selected_databases:    # ◄ đã có rồi
            return False
        self.selected_databases.add(name)    # ◄ thêm vào tập
        return True

    def timestamp_str(self) -> str:    # ◄ chuỗi dấu thời gian cho tên tệp backup
        """Chuỗi timestamp ngắn để đóng dấu tên file backup (YYYYMMDD_HHMMSS)."""
        return datetime.now().strftime("%Y%m%d_%H%M%S")    # ◄ ví dụ `20261225_143005`

    # ◄ ghi cấu hình ra đĩa; `silent=True` thì không hiện thông báo
    def save_config(self, silent: bool = False) -> bool:
        """
        Ghi state hiện tại vào file JSON cấu hình:
          - connection (được cập nhật từ ConnectionFrame, không gồm mật khẩu kết nối)
          - databases (từ self.selected_databases)
          - per_db (thư mục, lịch, Task Scheduler - mật khẩu được mã hóa bằng DPAPI khi ghi)
        Trả True nếu ghi thành công.
        """
        # Đồng bộ danh sách DB được chọn về mảng có thứ tự
        # ◄ đồng bộ tập đã chọn về danh sách có thứ tự (tập không có thứ tự nên phải sắp xếp)
        self.settings["databases"] = sorted(self.selected_databases)

        # ◄ `for_write=True`: luôn là vị trí ghi được trong %APPDATA% (bản cài sẵn trong thư mục chương trình có thể chỉ đọc)
        target = data_path(FILE_PATH["BACKUP_CONFIG"], for_write=True)
        try:
            # ◄ ghi nguyên tử, mã hóa mật khẩu Task Scheduler bằng DPAPI (xem `utils/app_config.py`)
            save_config(str(target), self.settings)
        except OSError as error:    # ◄ không ghi được (đĩa đầy, bị khóa, không quyền)
            logger.error("Không lưu được cấu hình %s: %s", target, error)    # ◄ ghi log
            # ◄ báo lỗi cho người dùng
            self.show_error("Cấu hình", f"Không lưu được cấu hình vào:\n{target}\n\n{error}")
            return False    # ◄ trả `False` để nơi gọi biết chưa lưu

        if not silent:    # ◄ chỉ hiện thông báo nếu không im lặng
            # Thông báo nhẹ cho người dùng
            self.show_info("Cấu hình", f"Đã lưu cấu hình vào {target}")    # ◄ thông báo nhẹ kèm đường dẫn
        return True    # ◄ trả `True` khi thành công
```

`save_config` được `ConnectionFrame`, `ScheduleFrame` gọi với `silent=True` sau mỗi thay đổi. Đọc cấu hình (dòng 80) dùng `data_path(..., for_write=False)` còn ghi dùng `for_write=True`, nên lần đầu có thể đọc bản mặc định đi kèm chương trình rồi ghi ra bản riêng trong %APPDATA%.

### Dòng 288–295 — Khối chạy thử độc lập

```python
if __name__ == "__main__":    # ◄ chỉ chạy khi mở tệp trực tiếp, không chạy khi được import
    ctk.set_appearance_mode("dark")    # ◄ đặt giao diện tối
    root = ctk.CTk()    # ◄ cửa sổ gốc tạm
    root.geometry("1200x720")
    root.title("DatabasePage — Demo")
    demo_page = DatabasePage(root, database_service=None)    # ◄ tạo trang không cần dịch vụ CSDL
    demo_page.pack(fill="both", expand=True)    # ◄ đặt trang đầy cửa sổ
    root.mainloop()    # ◄ chạy vòng lặp sự kiện của Tk
```

**Tóm tắt luồng chạy**
- `navigation.py` tạo `DatabasePage(parent, database_service, app_context=...)` khi người dùng bấm mục "Cơ sở dữ liệu".
- `__init__` đọc cấu hình JSON, tạo `SqlServerSession`, dựng thanh bên + vùng nội dung rồi `show_page("Connection")`.
- `show_page` gọi `_get_page` để tạo trang con lần đầu, ẩn trang cũ (`on_hide`), hiện trang mới (`on_show`), tô nút.
- Khi `ConnectionFrame` kết nối thành công, nó gọi `notify_connection_changed()`; các trang đã tạo tự nạp lại.
- Mỗi lần người dùng đổi danh sách CSDL hoặc lịch, trang con gọi `save_config(silent=True)` để ghi `backup/scheduler.json`.

**Lưu ý khi sửa tệp này**
- Thêm/bớt mục: sửa đồng thời `_PAGE_CLASSES`, `_nav_defs` và `gui/backup_page/__init__.py`; khóa trong ba nơi phải trùng.
- Đừng dùng `grid_remove()` để ẩn trang (xem comment dòng 213): sẽ bị CustomTkinter hiện lại khi cửa sổ đổi màn hình DPI.
- Một trang con ném lỗi trong `on_show`/`on_hide` không làm hỏng trang khác nhờ `_call()`, nhưng lỗi chỉ nằm trong log.

---

## `src/gui/schedule_window.py`

**Vai trò.** Lớp `SchedulePage` là giao diện của bộ lập lịch tác vụ. `src/gui/navigation.py` (dòng 112) chỉ cho Admin thấy mục này. Trang không tự xử lý lịch: nó đọc trạng thái từ `ScheduledTaskManager` (`src/schedule_work/tasks.py`), lấy được qua `app_context.task_manager` do `src/main.py` tạo, rồi gọi `update()`, `run_now()` khi người dùng bấm nút. Tác vụ khai báo ở `src/schedule_work/builtin_tasks.py` tự hiện trong bảng; tham số riêng của từng tác vụ (`TaskParameter`) được trang dựng thành ô nhập động.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `_format_moment()`, `_result_text()` | 46–62 | Định dạng thời điểm và cột "Kết quả" |
| `SchedulePage.__init__` | 68–85 | Khởi tạo trạng thái và dựng giao diện |
| `_build_header/_table/_actions/_editor` | 90–199 | Dựng tiêu đề, bảng, nút, khung chỉnh sửa |
| `on_show`, `on_hide`, `cleanup`, `_tick` | 204–237 | Vòng đời: đăng ký nghe và tự làm mới 5 giây |
| `refresh()`, `_on_select()`, `_update_action_buttons()` | 242–308 | Đồng bộ bảng và nút theo trạng thái tác vụ |
| `_load_editor()`, `_apply_spec()`, `_update_field_visibility()` | 322–390 | Đưa thiết lập của tác vụ lên khung chỉnh sửa |
| `_read_spec()` | 392–413 | Đọc lịch từ các ô nhập |
| `_save()`, `_toggle()`, `_run_now()` | 418–469 | Các thao tác của người dùng |
| khối `__main__` | 472–494 | Chạy thử độc lập với bộ lập lịch giả |

### Dòng 1–12 — Docstring đầu tệp

```python
"""
Trang "Lập lịch": quản lý các tác vụ tự động của ứng dụng (dành cho Admin).

- Bảng liệt kê tác vụ: lịch chạy, lần chạy kế tiếp, lần chạy gần nhất, kết quả, trạng thái bật/tắt.
- Khung thiết lập: bật/tắt, chọn kiểu lịch (hằng ngày / hằng tuần / hằng tháng / theo chu kỳ),
  giờ chạy, và các tham số riêng của từng tác vụ (ví dụ email người nhận).
- "Chạy ngay" để thử tác vụ mà không phải chờ tới giờ.

Trang chỉ là giao diện: toàn bộ xử lý nằm ở schedule_work/tasks.py (ScheduledTaskManager) và
schedule_work/scheduler.py (JobScheduler). Tác vụ mới được khai báo trong
schedule_work/builtin_tasks.py sẽ tự xuất hiện ở đây.
"""
```

Docstring nhắc: trang chỉ là giao diện, logic nằm ở `schedule_work/tasks.py` (`ScheduledTaskManager`) và `schedule_work/scheduler.py` (`JobScheduler`).

### Dòng 13–43 — Import, hằng số và bảng tra nhãn kiểu lịch

```python
import logging    # ◄ thư viện chuẩn: ghi nhật ký
from datetime import datetime    # ◄ kiểu thời gian để định dạng "lần chạy kế tiếp"
from typing import Dict, List, Optional    # ◄ các kiểu để gợi ý

import customtkinter as ctk    # ◄ CustomTkinter

# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
# import os,sys
# PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(PROJECT_DIR)

from gui.base_page import BasePage    # ◄ lớp nền của trang (run_async, ui, debounce...)
# ◄ hàm ẩn/hiện widget lưới không bị CustomTkinter tự hiện lại khi đổi DPI
from gui.dpi import hide_grid_widget, show_grid_widget
from gui.theme import MISSING_VALUE_FOREGROUND    # ◄ màu chữ cho giá trị lỗi/thiếu
from gui.widgets import create_table    # ◄ hàm tạo bảng Treeview kèm thanh cuộn
# ◄ nhập từ bộ quản lý tác vụ: nhãn kiểu lịch, danh sách kiểu, nhãn thứ, quản lý, lỗi, đặc tả lịch, trạng thái
from schedule_work.tasks import (
    KIND_LABELS,
    SCHEDULE_KINDS,
    WEEKDAY_LABELS,
    ScheduledTaskManager,
    ScheduleError,
    ScheduleSpec,
    TaskStatus,
)

logger = logging.getLogger(__name__)    # ◄ logger của tệp

# ◄ chu kỳ tự làm mới bảng khi trang đang hiển thị
# Chu kỳ tự làm mới bảng khi trang đang hiển thị (mili giây)
REFRESH_INTERVAL_MS = 5000    # ◄ 5000 ms = 5 giây
_DATETIME_FORMAT = "%d/%m/%Y %H:%M"    # ◄ định dạng ngày giờ hiển thị, ví dụ `25/12/2026 07:30`
# ◄ bảng ngược: nhãn tiếng Việt -> khóa kiểu lịch ("daily"...), để đổi giá trị menu về mã nội bộ
_KIND_BY_LABEL = {label: kind for kind, label in KIND_LABELS.items()}
```

### Dòng 46–62 — `_format_moment()` và `_result_text()`

```python
def _format_moment(moment: Optional[datetime], empty: str) -> str:
    # ◄ có thời điểm thì định dạng, không thì dùng chuỗi thay thế `empty`
    return moment.strftime(_DATETIME_FORMAT) if moment is not None else empty


def _result_text(status: TaskStatus) -> str:
    """Nội dung cột "Kết quả" của một tác vụ."""
    if status.running:    # ◄ tác vụ đang chạy dở
        return "Đang chạy…"
    if status.last_status == "ok":    # ◄ lần chạy gần nhất thành công
        # ◄ hiện dấu ✓ kèm thông điệp của tác vụ (hoặc "Hoàn tất")
        return f"✓ {status.last_message or 'Hoàn tất'}"
    if status.last_status == "error":    # ◄ lần gần nhất lỗi
        return f"✗ {status.last_message or 'Thất bại'}"
    if status.last_status == "missed":    # ◄ "bỏ lỡ": máy tắt/ứng dụng đóng đúng giờ chạy
        return "Bỏ lỡ (ứng dụng không chạy lúc tới giờ)"
    # ◄ "bỏ qua": lượt trước còn đang chạy nên lượt này không chạy chồng
    if status.last_status == "skipped":
        return "Bỏ qua (lượt trước chưa xong)"
    return ""    # ◄ chưa chạy lần nào -> ô trống
```

Các giá trị `last_status` (`never | ok | error | missed | skipped`) được định nghĩa ở `TaskStatus` trong `schedule_work/tasks.py`. Trạng thái "never" rơi xuống `return ""`.

### Dòng 65–85 — `SchedulePage.__init__`

```python
class SchedulePage(BasePage):    # ◄ kế thừa `BasePage`
    """Giao diện lập lịch tự động cho các tác vụ của ứng dụng."""

    # ◄ cùng chữ ký với các trang khác để `navigation.py` tạo thống nhất
    def __init__(self, parent, database_service=None, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)    # ◄ gọi `BasePage.__init__`

        # ◄ lấy bộ quản lý tác vụ từ ngữ cảnh ứng dụng; chạy độc lập (không có) thì `None`
        self._manager: Optional[ScheduledTaskManager] = getattr(app_context, "task_manager", None)
        self._selected_key: Optional[str] = None    # ◄ khóa tác vụ đang chọn trong bảng
        self._listening = False    # ◄ đã đăng ký nghe thay đổi từ bộ quản lý chưa (tránh đăng ký hai lần)
        # ◄ ô nhập tham số riêng của tác vụ: khóa tham số -> ô nhập
        self._param_entries: Dict[str, ctk.CTkEntry] = {}
        self._weekday_vars: List[ctk.BooleanVar] = []    # ◄ các biến tích chọn thứ trong tuần (T2..CN)

        self.grid_columnconfigure(0, weight=1)    # ◄ cột 0 giãn ngang
        self.grid_rowconfigure(1, weight=1)    # ◄ hàng 1 (bảng) giãn dọc

        self._build_header()    # ◄ dựng tiêu đề
        self._build_table()    # ◄ dựng bảng
        self._build_actions()    # ◄ dựng thanh nút
        self._build_editor()    # ◄ dựng khung chỉnh sửa
        self._load_editor(None)    # ◄ chưa chọn tác vụ nào: khung chỉnh sửa ở trạng thái khóa
        self.refresh()    # ◄ nạp dữ liệu bảng lần đầu
```

### Dòng 87–99 — `_build_header()`: tiêu đề và lời giải thích

```python
    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")    # ◄ khung trong suốt chứa hai nhãn
        header.grid(row=0, column=0, padx=16, pady=(16, 6), sticky="ew")    # ◄ đặt hàng 0 của trang
        ctk.CTkLabel(header, text="Lập lịch tác vụ tự động",    # ◄ tiêu đề lớn
                     font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(    # ◄ lời giải thích: tác vụ chạy khi ứng dụng đang mở, lỡ giờ sẽ chạy bù ở lần mở sau
            header, justify="left", anchor="w", text_color=("gray30", "gray70"),
            text="Tác vụ chạy khi ứng dụng đang mở (kể cả lúc ẩn dưới khay hệ thống). "
                 "Nếu lỡ giờ do tắt máy/đóng ứng dụng, tác vụ được chạy bù ở lần mở kế tiếp.",
        ).pack(anchor="w")
```

### Dòng 101–119 — `_build_table()`: bảng tác vụ

```python
    def _build_table(self):
        wrap = ctk.CTkFrame(self)    # ◄ khung viền chứa bảng
        wrap.grid(row=1, column=0, padx=16, pady=6, sticky="nsew")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        # ◄ `create_table` trả (Treeview, thanh cuộn); mỗi cột là (mã, tiêu đề, độ rộng, căn lề)
        self.tree, scrollbar = create_table(wrap, [
            ("title", "Tác vụ", 240, "w"),
            ("schedule", "Lịch chạy", 200, "w"),
            ("next", "Lần chạy kế tiếp", 140, "center"),
            ("last", "Lần chạy gần nhất", 140, "center"),
            ("result", "Kết quả", 320, "w"),
            ("state", "Trạng thái", 80, "center"),
        # ◄ `selectmode="browse"`: chỉ chọn được một dòng; `height=7`: hiện khoảng 7 dòng
        ], selectmode="browse", height=7)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)    # ◄ đặt bảng vào lưới
        scrollbar.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 6))    # ◄ đặt thanh cuộn bên phải bảng
        # ◄ thẻ "error": tô dòng tác vụ lỗi
        self.tree.tag_configure("error", foreground=MISSING_VALUE_FOREGROUND)
        # ◄ thẻ "disabled": tô xám tác vụ đang tắt
        self.tree.tag_configure("disabled", foreground="#808080")
        # ◄ khi người dùng chọn một dòng thì gọi `_on_select`
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
```

### Dòng 121–128 — `_build_actions()`: thanh nút

```python
    def _build_actions(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, padx=16, pady=(0, 6), sticky="ew")
        # ◄ nút Làm mới
        ctk.CTkButton(bar, text="↻ Làm mới", width=110, command=self.refresh).pack(side="left")
        # ◄ nút Chạy ngay; giữ tham chiếu để khóa/mở theo trạng thái
        self.run_button = ctk.CTkButton(bar, text="▶ Chạy ngay", width=120, command=self._run_now)
        self.run_button.pack(side="left", padx=8)
        # ◄ nút Bật/Tắt; chữ nút đổi theo tác vụ đang chọn
        self.toggle_button = ctk.CTkButton(bar, text="Bật / Tắt", width=110, command=self._toggle)
        self.toggle_button.pack(side="left")
```

### Dòng 130–154 — `_build_editor()`: tiêu đề, bật/tắt và kiểu lịch

```python
    def _build_editor(self):
        editor = ctk.CTkFrame(self)    # ◄ khung chỉnh sửa dưới bảng
        editor.grid(row=3, column=0, padx=16, pady=(0, 16), sticky="ew")
        editor.grid_columnconfigure(0, weight=1)
        self.editor = editor    # ◄ giữ tham chiếu để các hàm khác dùng

        self.editor_title = ctk.CTkLabel(editor, text="", anchor="w",    # ◄ tên tác vụ đang chọn
                                         font=ctk.CTkFont(size=15, weight="bold"))
        self.editor_title.grid(row=0, column=0, padx=12, pady=(10, 0), sticky="ew")
        # ◄ mô tả tác vụ (ngắt dòng ở 900 điểm ảnh)
        self.editor_description = ctk.CTkLabel(editor, text="", anchor="w", justify="left",
                                               wraplength=900, text_color=("gray30", "gray70"))
        self.editor_description.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")

        # Hàng 2: bật/tắt + kiểu lịch
        # ◄ hàng chứa công tắc bật/tắt và menu kiểu lịch
        row_kind = ctk.CTkFrame(editor, fg_color="transparent")
        row_kind.grid(row=2, column=0, padx=12, pady=4, sticky="w")
        self.enabled_var = ctk.BooleanVar(value=False)    # ◄ biến Tk đúng/sai của công tắc
        # ◄ công tắc "Bật tác vụ này"
        self.enabled_switch = ctk.CTkSwitch(row_kind, text="Bật tác vụ này", variable=self.enabled_var)
        self.enabled_switch.pack(side="left", padx=(0, 24))
        ctk.CTkLabel(row_kind, text="Kiểu lịch:").pack(side="left", padx=(0, 6))
        self.kind_var = ctk.StringVar(value=KIND_LABELS["daily"])    # ◄ biến Tk giữ nhãn kiểu lịch đang chọn
        # ◄ menu xổ xuống các kiểu lịch (hằng ngày, hằng tuần, hằng tháng, theo chu kỳ)
        self.kind_menu = ctk.CTkOptionMenu(
            row_kind, values=[KIND_LABELS[kind] for kind in SCHEDULE_KINDS],
            # ◄ đổi kiểu lịch thì cập nhật ô nào được hiện
            variable=self.kind_var, width=170, command=lambda _value: self._update_field_visibility())
        self.kind_menu.pack(side="left")
```

### Dòng 156–187 — `_build_editor()`: giờ chạy, thứ, ngày và chu kỳ

```python
        # Hàng 3: giờ chạy (hằng ngày / hằng tuần / hằng tháng)
        # ◄ hàng giờ chạy (dùng cho hằng ngày/tuần/tháng)
        self.row_time = ctk.CTkFrame(editor, fg_color="transparent")
        self.row_time.grid(row=3, column=0, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.row_time, text="Giờ chạy (HH:MM):").pack(side="left", padx=(0, 6))
        # ◄ ô giờ định dạng HH:MM
        self.time_entry = ctk.CTkEntry(self.row_time, width=90, placeholder_text="07:30")
        self.time_entry.pack(side="left")

        # Hàng 4: thứ trong tuần (hằng tuần)
        self.row_weekdays = ctk.CTkFrame(editor, fg_color="transparent")    # ◄ hàng thứ trong tuần
        self.row_weekdays.grid(row=4, column=0, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.row_weekdays, text="Chạy vào:").pack(side="left", padx=(0, 6))
        for label in WEEKDAY_LABELS:    # ◄ một ô tích cho mỗi thứ (`WEEKDAY_LABELS`)
            variable = ctk.BooleanVar(value=False)
            self._weekday_vars.append(variable)    # ◄ lưu biến theo đúng thứ tự để chỉ số 0..6 khớp với thứ
            ctk.CTkCheckBox(self.row_weekdays, text=label, variable=variable, width=20)\
                .pack(side="left", padx=(0, 10))

        # Hàng 5: ngày trong tháng (hằng tháng)
        self.row_day = ctk.CTkFrame(editor, fg_color="transparent")    # ◄ hàng ngày trong tháng
        self.row_day.grid(row=5, column=0, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.row_day, text="Ngày trong tháng (1-31):").pack(side="left", padx=(0, 6))
        self.day_entry = ctk.CTkEntry(self.row_day, width=70, placeholder_text="1")    # ◄ ô ngày 1–31
        self.day_entry.pack(side="left")
        # ◄ ghi chú: tháng thiếu ngày này thì chạy vào ngày cuối tháng
        ctk.CTkLabel(self.row_day, text="  (tháng không có ngày này thì chạy vào ngày cuối tháng)",
                     text_color=("gray30", "gray70")).pack(side="left")

        # Hàng 6: chu kỳ (lặp theo chu kỳ)
        self.row_interval = ctk.CTkFrame(editor, fg_color="transparent")    # ◄ hàng chu kỳ (phút)
        self.row_interval.grid(row=6, column=0, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.row_interval, text="Lặp lại sau mỗi (phút):").pack(side="left", padx=(0, 6))
        # ◄ ô số phút giữa hai lần chạy
        self.interval_entry = ctk.CTkEntry(self.row_interval, width=90, placeholder_text="60")
        self.interval_entry.pack(side="left")
```

Mỗi hàng (`row_time`, `row_weekdays`, `row_day`, `row_interval`) được lưu thành thuộc tính để `_update_field_visibility()` ẩn/hiện theo kiểu lịch.

### Dòng 189–199 — `_build_editor()`: tham số riêng, nút Lưu và dòng thông báo

```python
        # Hàng 7: tham số riêng của tác vụ (tạo động theo tác vụ đang chọn)
        # ◄ khung chứa ô nhập tham số, được dựng lại mỗi khi chọn tác vụ khác
        self.params_frame = ctk.CTkFrame(editor, fg_color="transparent")
        self.params_frame.grid(row=7, column=0, padx=12, pady=4, sticky="w")

        # Hàng 8: lưu + dòng trạng thái
        row_save = ctk.CTkFrame(editor, fg_color="transparent")    # ◄ hàng chứa nút Lưu và thông báo
        row_save.grid(row=8, column=0, padx=12, pady=(6, 12), sticky="ew")
        # ◄ nút Lưu thiết lập
        self.save_button = ctk.CTkButton(row_save, text="💾 Lưu thiết lập", width=150, command=self._save)
        self.save_button.pack(side="left")
        # ◄ dòng thông báo kết quả (xanh = tốt, đỏ = lỗi)
        self.message_label = ctk.CTkLabel(row_save, text="", anchor="w")
        self.message_label.pack(side="left", padx=12)
```

### Dòng 201–237 — Vòng đời: `on_show`, `on_hide`, `cleanup` và làm mới định kỳ

```python
    # ------------------------------------------------------------------
    # Vòng đời trang
    # ------------------------------------------------------------------
    def on_show(self):    # ◄ được điều hướng gọi mỗi khi trang hiện ra
        """Trang được hiển thị: nghe thay đổi trạng thái tác vụ và tự làm mới định kỳ."""
        # ◄ đã có bộ quản lý và chưa đăng ký thì đăng ký
        if self._manager is not None and not self._listening:
            # ◄ `add_listener`: bộ quản lý sẽ gọi `_on_task_changed` khi một tác vụ bắt đầu/kết thúc
            self._manager.add_listener(self._on_task_changed)
            self._listening = True    # ◄ nhớ là đã đăng ký
        self.refresh()    # ◄ làm mới bảng ngay
        self._schedule_tick()    # ◄ hẹn lần làm mới định kỳ kế tiếp

    def on_hide(self):    # ◄ được gọi khi trang bị ẩn
        """Trang bị ẩn: ngừng làm mới để không tốn CPU khi không ai nhìn."""
        self._stop_listening()    # ◄ gỡ đăng ký lắng nghe
        self.cancel_debounce("tick")    # ◄ hủy hẹn giờ làm mới định kỳ
        self.cancel_debounce("refresh")    # ◄ hủy làm mới đang chờ do thay đổi tác vụ

    def cleanup(self):    # ◄ gọi khi trang bị hủy
        """Gỡ đăng ký khỏi trình quản lý tác vụ trước khi trang bị hủy."""
        self._stop_listening()
        super().cleanup()    # ◄ gọi `cleanup` của lớp cha

    def _stop_listening(self):    # ◄ gỡ đăng ký an toàn: chỉ khi đang đăng ký
        if self._manager is not None and self._listening:
            # ◄ `remove_listener`: bộ quản lý ngừng gọi trang này
            self._manager.remove_listener(self._on_task_changed)
        self._listening = False

    def _schedule_tick(self):    # ◄ đặt hẹn giờ "tick" sau 5 giây
        # ◄ `debounce` hủy hẹn giờ cũ cùng khóa nên không bao giờ có hai hẹn giờ chồng nhau
        self.debounce("tick", REFRESH_INTERVAL_MS, self._tick)

    def _tick(self):
        self.refresh()    # ◄ làm mới bảng
        self._schedule_tick()    # ◄ hẹn lần kế tiếp (vòng lặp tự gọi)

    def _on_task_changed(self, _key: str):    # ◄ hàm lắng nghe, bộ quản lý gọi từ LUỒNG NỀN của bộ lập lịch
        """Được gọi từ luồng nền khi một tác vụ bắt đầu/kết thúc -> làm mới bảng trên luồng giao diện."""
        # ◄ `self.ui(...)` đưa việc về luồng giao diện; `debounce("refresh", 150, ...)` gộp nhiều thay đổi dồn dập thành một lần làm mới
        self.ui(self.debounce, "refresh", 150, self.refresh)
```

Điểm quan trọng về luồng: `_on_task_changed` chạy trên luồng của bộ lập lịch, tuyệt đối không được chạm widget ở đó, vì vậy chỉ gọi `self.ui(...)`. Nếu quên gỡ đăng ký thì bộ quản lý giữ tham chiếu tới trang đã hủy; vì thế `cleanup()` gọi `_stop_listening()`. `on_hide` cũng hủy hai hẹn giờ để trang không tốn CPU khi ẩn.

### Dòng 239–254 — `refresh()` (phần 1): kiểm tra và lấy trạng thái

```python
    # ------------------------------------------------------------------
    # Bảng tác vụ
    # ------------------------------------------------------------------
    def refresh(self):    # ◄ cập nhật bảng, giữ nguyên dòng đang chọn
        """Cập nhật bảng theo trạng thái hiện tại (giữ nguyên dòng đang chọn)."""
        if not self.is_alive:    # ◄ trang đã hủy thì bỏ qua
            return
        if self._manager is None:    # ◄ chưa có bộ lập lịch (chạy độc lập)
            # ◄ hiện thông báo lỗi trong khung chỉnh sửa
            self._set_message("Chưa có bộ lập lịch (trang đang chạy độc lập).", error=True)
            return
        try:
            statuses = self._manager.statuses()    # ◄ danh sách `TaskStatus` của mọi tác vụ đã đăng ký
        # ◄ bắt rộng vì lỗi đọc trạng thái không được làm sập vòng làm mới
        except Exception as error:  # pylint: disable=broad-except
            logger.exception("Không đọc được trạng thái tác vụ tự động")    # ◄ ghi log kèm traceback
            self._set_message(f"Không đọc được trạng thái tác vụ: {error}", error=True)
            return
```

### Dòng 256–284 — `refresh()` (phần 2): đồng bộ các dòng của bảng

```python
        existing = set(self.tree.get_children())    # ◄ khóa các dòng đang có trong bảng
        wanted = set()    # ◄ khóa các tác vụ hiện có
        for index, status in enumerate(statuses):    # ◄ duyệt theo thứ tự của bộ quản lý
            wanted.add(status.key)
            values = (    # ◄ các giá trị theo thứ tự cột
                status.title,
                status.schedule_text,
                # ◄ lần chạy kế tiếp chỉ có nghĩa khi tác vụ đang bật
                _format_moment(status.next_run, "—") if status.enabled else "—",
                # ◄ lần chạy gần nhất, "Chưa chạy" nếu chưa có
                _format_moment(status.last_run, "Chưa chạy"),
                _result_text(status),    # ◄ cột kết quả
                "Bật" if status.enabled else "Tắt",
            )
            # ◄ tác vụ lỗi (không còn chạy) thì tô thẻ "error"
            if status.last_status == "error" and not status.running:
                tags = ("error",)
            elif not status.enabled:    # ◄ tác vụ tắt thì tô xám
                tags = ("disabled",)
            else:
                tags = ()
            if status.key in existing:    # ◄ dòng đã có thì cập nhật tại chỗ (không làm mất lựa chọn)
                self.tree.item(status.key, values=values, tags=tags)
                self.tree.move(status.key, "", index)    # ◄ đưa dòng về đúng thứ tự
            else:
                # ◄ dòng mới thì chèn với `iid` = khóa tác vụ
                self.tree.insert("", index, iid=status.key, values=values, tags=tags)
        for key in existing - wanted:    # ◄ xóa dòng của tác vụ đã bị gỡ khỏi bộ quản lý
            self.tree.delete(key)

        # ◄ tác vụ đang chọn đã biến mất thì xóa khung chỉnh sửa
        if self._selected_key is not None and self._selected_key not in wanted:
            self._load_editor(None)
        self._update_action_buttons()    # ◄ khóa/mở các nút theo tác vụ đang chọn
```

Cập nhật tại chỗ (`tree.item`) thay vì xóa hết rồi chèn lại để dòng đang chọn và vị trí cuộn không bị mất mỗi 5 giây. `iid=status.key` làm khóa của dòng nên `_on_select` đọc được khóa tác vụ từ `tree.selection()`.

### Dòng 286–308 — `_on_select()`, `_selected_status()`, `_update_action_buttons()`

```python
    def _on_select(self, _event=None):
        selection = self.tree.selection()    # ◄ danh sách các dòng đang chọn
        key = selection[0] if selection else None    # ◄ khóa tác vụ chọn (hoặc `None`)
        # ◄ chỉ nạp lại khung chỉnh sửa khi chọn tác vụ khác, tránh mất nội dung đang gõ
        if key != self._selected_key:
            self._load_editor(key)
        self._update_action_buttons()

    def _selected_status(self) -> Optional[TaskStatus]:
        if self._manager is None or self._selected_key is None:    # ◄ không có bộ quản lý hoặc chưa chọn
            return None
        try:
            return self._manager.status(self._selected_key)    # ◄ lấy trạng thái một tác vụ
        except KeyError:    # ◄ tác vụ đã bị gỡ
            return None

    def _update_action_buttons(self):
        status = self._selected_status()
        state = "normal" if status is not None else "disabled"    # ◄ có tác vụ thì mở nút, không thì khóa
        # ◄ khóa nút "Chạy ngay" nếu không có tác vụ hoặc đang chạy dở
        self.run_button.configure(state="disabled" if (status is None or status.running) else "normal")
        self.toggle_button.configure(    # ◄ nút Bật/Tắt đổi chữ theo trạng thái bật/tắt hiện tại
            state=state,
            text="Bật / Tắt" if status is None else ("Tắt tác vụ" if status.enabled else "Bật tác vụ"))
        self.save_button.configure(state=state)    # ◄ nút Lưu
```

### Dòng 310–320 — Thông báo và ô nhập

```python
    # ------------------------------------------------------------------
    # Khung thiết lập
    # ------------------------------------------------------------------
    def _set_message(self, text: str, error: bool = False):
        # ◄ tô xanh khi thành công, đỏ khi lỗi
        self.message_label.configure(text=text, text_color=("#b91c1c", "#f87171") if error
                                     else ("#15803d", "#4ade80"))

    def _set_entry(self, entry: ctk.CTkEntry, value: str):
        entry.delete(0, "end")    # ◄ xóa rồi điền lại nội dung ô nhập
        if value:    # ◄ chỉ điền khi có giá trị (để ô trống hiện placeholder)
            entry.insert(0, value)
```

### Dòng 322–353 — `_load_editor()`: đưa thiết lập tác vụ lên khung chỉnh sửa

```python
    def _load_editor(self, key: Optional[str]):
        """Đưa thiết lập của tác vụ `key` lên khung chỉnh sửa (None = chưa chọn tác vụ)."""
        self._selected_key = key    # ◄ nhớ tác vụ đang chọn
        status = self._selected_status()    # ◄ lấy trạng thái của nó
        self._set_message("")    # ◄ xóa thông báo cũ

        for child in self.params_frame.winfo_children():    # ◄ xóa các ô tham số của tác vụ trước
            child.destroy()    # ◄ hủy widget cũ
        self._param_entries.clear()    # ◄ quên các ô nhập cũ

        if status is None:    # ◄ chưa chọn tác vụ (hoặc đã biến mất)
            self._selected_key = None    # ◄ đặt lại khóa
            # ◄ nhắc người dùng chọn một tác vụ
            self.editor_title.configure(text="Chọn một tác vụ trong bảng để thiết lập lịch")
            self.editor_description.configure(text="")
            self.enabled_var.set(False)    # ◄ tắt công tắc
            self._apply_spec(ScheduleSpec())    # ◄ điền lịch mặc định
            self._set_form_state("disabled")    # ◄ khóa toàn bộ biểu mẫu
            return

        self._set_form_state("normal")    # ◄ có tác vụ thì mở khóa biểu mẫu
        self.editor_title.configure(text=status.title)    # ◄ tên tác vụ
        self.editor_description.configure(text=status.description)    # ◄ mô tả
        self.enabled_var.set(status.enabled)    # ◄ đưa trạng thái bật/tắt lên công tắc
        self._apply_spec(status.schedule)    # ◄ đưa lịch lên các ô

        # ◄ một dòng cho mỗi tham số mà tác vụ khai báo
        for row, parameter in enumerate(status.parameters):
            # ◄ nhãn tham số, thêm dấu * nếu bắt buộc
            label = parameter.label + (" *" if parameter.required else "") + ":"
            ctk.CTkLabel(self.params_frame, text=label).grid(row=row, column=0, padx=(0, 6), pady=3, sticky="e")
            # ◄ ô nhập với gợi ý mẫu `placeholder`
            entry = ctk.CTkEntry(self.params_frame, width=320, placeholder_text=parameter.placeholder)
            entry.grid(row=row, column=1, pady=3, sticky="w")
            self._set_entry(entry, status.params.get(parameter.key, ""))    # ◄ điền giá trị đã lưu
            self._param_entries[parameter.key] = entry    # ◄ ghi nhớ ô theo khóa tham số để `_save()` đọc
```

### Dòng 355–390 — `_set_form_state()`, `_apply_spec()`, `_update_field_visibility()`

```python
    def _set_form_state(self, state: str):
        # ◄ các ô chính của biểu mẫu
        for widget in (self.enabled_switch, self.kind_menu, self.time_entry, self.day_entry,
                       self.interval_entry):
            widget.configure(state=state)    # ◄ đặt trạng thái normal/disabled
        for child in self.row_weekdays.winfo_children():    # ◄ các ô tích thứ trong tuần
            if isinstance(child, ctk.CTkCheckBox):
                child.configure(state=state)

    def _apply_spec(self, spec: ScheduleSpec):
        """Hiển thị một lịch lên các ô nhập."""
        # ◄ hiện nhãn tiếng Việt của kiểu lịch
        self.kind_var.set(KIND_LABELS.get(spec.kind, KIND_LABELS["daily"]))
        # ◄ ô nhập phải ở "normal" mới sửa được nội dung (ô đang khóa sẽ bỏ qua `insert`)
        # Ô nhập phải ở trạng thái "normal" mới sửa được nội dung
        for entry in (self.time_entry, self.day_entry, self.interval_entry):
            entry.configure(state="normal")
        self._set_entry(self.time_entry, spec.time)    # ◄ giờ chạy
        self._set_entry(self.day_entry, str(spec.day))    # ◄ ngày trong tháng
        self._set_entry(self.interval_entry, str(spec.interval_minutes))    # ◄ chu kỳ phút
        # ◄ đánh dấu các thứ có trong lịch (chỉ số 0..6)
        for index, variable in enumerate(self._weekday_vars):
            variable.set(index in spec.weekdays)
        self._update_field_visibility()    # ◄ hiện đúng hàng theo kiểu lịch

    def _update_field_visibility(self):
        """Chỉ hiện những ô phù hợp với kiểu lịch đang chọn."""
        kind = _KIND_BY_LABEL.get(self.kind_var.get(), "daily")    # ◄ nhãn -> khóa kiểu lịch
        visible = {    # ◄ bảng: hàng nào được hiện với kiểu lịch này
            self.row_time: kind in ("daily", "weekly", "monthly"),
            self.row_weekdays: kind == "weekly",
            self.row_day: kind == "monthly",
            self.row_interval: kind == "interval",
        }
        for row, show in visible.items():    # ◄ duyệt từng hàng
            # ◄ Ghi chú gốc: không dùng grid_remove() vì CustomTkinter tự hiện lại widget khi đổi DPI
            # Không dùng grid_remove(): CustomTkinter tự hiện lại widget khi đổi DPI (xem gui/dpi.py)
            if show:
                show_grid_widget(row)    # ◄ hiện hàng (đặt lại đúng vị trí đã nhớ)
            else:
                hide_grid_widget(row)    # ◄ ẩn hàng
```

### Dòng 392–413 — `_read_spec()`: đọc lịch từ các ô nhập

```python
    def _read_spec(self) -> ScheduleSpec:
        """Đọc lịch từ các ô nhập. Ném ScheduleError nếu người dùng nhập sai."""
        kind = _KIND_BY_LABEL.get(self.kind_var.get(), "daily")    # ◄ khóa kiểu lịch từ nhãn đang chọn
        current = self._selected_status()    # ◄ tác vụ đang chọn
        # ◄ lịch hiện có làm giá trị dự phòng khi ô để trống
        base = current.schedule if current is not None else ScheduleSpec()

        # ◄ hàm lồng: đọc một số nguyên từ ô nhập
        def read_int(entry: ctk.CTkEntry, fallback: int, label: str) -> int:
            text = entry.get().strip()
            if not text:    # ◄ ô trống thì dùng giá trị dự phòng
                return fallback
            try:
                return int(text)    # ◄ chuyển sang số nguyên
            except ValueError as exc:    # ◄ không phải số
                # ◄ ném `ScheduleError` với thông điệp thân thiện; `from exc` giữ nguyên nguyên nhân gốc
                raise ScheduleError(f"{label} phải là số nguyên") from exc

        return ScheduleSpec(    # ◄ dựng lịch mới
            kind=kind,
            time=self.time_entry.get().strip() or base.time,    # ◄ giờ để trống thì giữ giờ cũ
            # ◄ các thứ được tích, dạng bộ (tuple) chỉ số
            weekdays=tuple(index for index, variable in enumerate(self._weekday_vars) if variable.get()),
            day=read_int(self.day_entry, base.day, "Ngày trong tháng"),
            interval_minutes=read_int(self.interval_entry, base.interval_minutes, "Chu kỳ"),
        # ◄ `.normalized()` kiểm tra và chuẩn hóa (giờ hợp lệ, ngày 1–31, chu kỳ tối thiểu...), ném `ScheduleError` nếu sai
        ).normalized()
```

`ScheduleSpec` là dataclass bất biến nên `normalized()` trả bản mới đã chuẩn hóa; xem `schedule_work/tasks.py` để biết các giới hạn chính xác.

### Dòng 415–436 — `_save()`: lưu thiết lập và áp dụng ngay

```python
    # ------------------------------------------------------------------
    # Thao tác
    # ------------------------------------------------------------------
    def _save(self):    # ◄ gắn với nút "Lưu thiết lập"
        """Lưu thiết lập của tác vụ đang chọn và áp dụng ngay."""
        # ◄ không có bộ quản lý hoặc chưa chọn thì không làm gì
        if self._manager is None or self._selected_key is None:
            return
        try:
            spec = self._read_spec()    # ◄ đọc lịch (có thể ném `ScheduleError`)
            # ◄ đọc các tham số riêng, cắt khoảng trắng
            params = {key: entry.get().strip() for key, entry in self._param_entries.items()}
            # ◄ `update` ghi vào tệp thiết lập và đăng ký/hủy công việc với bộ lập lịch
            self._manager.update(self._selected_key, enabled=bool(self.enabled_var.get()),
                                 schedule=spec, params=params)
        except ScheduleError as error:    # ◄ nhập sai (giờ, ngày, thiếu tham số bắt buộc...)
            self._set_message(str(error), error=True)    # ◄ hiện lỗi màu đỏ
            return
        except OSError as error:    # ◄ không ghi được tệp thiết lập
            logger.exception("Không lưu được thiết lập tác vụ tự động")    # ◄ ghi log kèm traceback
            self._set_message(f"Không lưu được thiết lập: {error}", error=True)
            return
        self._apply_spec(spec)    # ◄ hiển thị lịch đã chuẩn hóa lên các ô
        self._set_message(f"Đã lưu lúc {datetime.now().strftime('%H:%M:%S')}")    # ◄ thông báo kèm giờ lưu
        self.refresh()    # ◄ làm mới bảng
```

Nếu `update()` thành công một phần (ví dụ ghi tệp được nhưng lỗi sau đó) thì giao diện chỉ phản ánh lại ở lần `refresh()` kế tiếp, vì dữ liệu hiển thị luôn lấy từ bộ quản lý chứ không giữ riêng trong trang.

### Dòng 438–453 — `_toggle()`: bật/tắt nhanh

```python
    def _toggle(self):
        """Bật/tắt nhanh tác vụ đang chọn (giữ nguyên lịch và tham số đã lưu)."""
        status = self._selected_status()    # ◄ trạng thái hiện tại của tác vụ
        if self._manager is None or status is None:    # ◄ không có thì dừng
            return
        try:
            # ◄ chỉ đổi cờ bật/tắt, giữ nguyên lịch và tham số đã lưu
            self._manager.update(status.key, enabled=not status.enabled)
        except ScheduleError as error:    # ◄ thiếu tham số bắt buộc... thì không bật được
            self._set_message(str(error), error=True)
            return
        except OSError as error:    # ◄ không ghi được tệp
            self._set_message(f"Không lưu được thiết lập: {error}", error=True)
            return
        self.enabled_var.set(not status.enabled)    # ◄ đồng bộ công tắc trên khung chỉnh sửa
        # ◄ thông báo; `status` là ảnh chụp trước khi đổi nên điều kiện đảo
        self._set_message("Đã bật tác vụ" if not status.enabled else "Đã tắt tác vụ")
        self.refresh()    # ◄ làm mới bảng
```

### Dòng 455–469 — `_run_now()`: chạy thử ngay

```python
    def _run_now(self):
        """Chạy thử tác vụ đang chọn ngay lập tức (trong luồng nền của bộ lập lịch)."""
        status = self._selected_status()    # ◄ trạng thái tác vụ đang chọn
        if self._manager is None or status is None:
            return
        try:
            # ◄ `run_now` đưa tác vụ vào luồng nền của bộ lập lịch; trả `True` nếu đã bắt đầu
            started = self._manager.run_now(status.key)
        except KeyError:    # ◄ tác vụ đã bị gỡ trong lúc chờ
            self.refresh()    # ◄ làm mới để bảng phản ánh
            return
        if started:    # ◄ đã bắt đầu
            # ◄ thông báo, kết quả sẽ hiện ở cột Kết quả khi xong
            self._set_message(f"Đang chạy \"{status.title}\"… kết quả sẽ hiện trong bảng")
        else:
            # ◄ đang chạy dở thì báo lỗi, không chạy chồng
            self._set_message("Tác vụ đang chạy dở, vui lòng chờ lượt này kết thúc", error=True)
        self.refresh()    # ◄ làm mới để hiện trạng thái "Đang chạy…"
```

Việc chạy diễn ra ở luồng nền của `JobScheduler`; khi bắt đầu và kết thúc, bộ quản lý phát sự kiện tới `_on_task_changed` nên bảng tự cập nhật.

### Dòng 472–494 — Khối chạy thử độc lập

```python
if __name__ == "__main__":    # ◄ chỉ chạy khi mở tệp trực tiếp
    # Chạy thử độc lập: python src/gui/schedule_window.py (cần mở comment sys.path ở đầu tệp)
    # ◄ `SimpleNamespace` dựng nhanh một đối tượng giả có thuộc tính `task_manager`
    from types import SimpleNamespace

    from gui.theme import apply_ttk_theme    # ◄ áp giao diện cho bảng
    from schedule_work.builtin_tasks import register_builtin_tasks    # ◄ khai báo các tác vụ có sẵn
    from schedule_work.scheduler import JobScheduler    # ◄ bộ lập lịch thật

    root = ctk.CTk()    # ◄ cửa sổ gốc
    root.title("Test chức năng lập lịch")
    root.geometry("1200x720")
    apply_ttk_theme(root)

    demo_scheduler = JobScheduler()    # ◄ tạo bộ lập lịch
    demo_manager = ScheduledTaskManager(demo_scheduler)    # ◄ tạo bộ quản lý tác vụ
    register_builtin_tasks(demo_manager)    # ◄ đăng ký các tác vụ có sẵn
    demo_scheduler.start()    # ◄ khởi động luồng lập lịch

    # ◄ tạo trang với ngữ cảnh giả
    page = SchedulePage(root, None, app_context=SimpleNamespace(task_manager=demo_manager))
    page.pack(fill="both", expand=True)
    page.on_show()    # ◄ gọi tay `on_show` vì không có điều hướng
    root.mainloop()    # ◄ vòng lặp sự kiện
    demo_scheduler.shutdown()    # ◄ tắt bộ lập lịch khi đóng cửa sổ
```

**Tóm tắt luồng chạy**
- `main.py` tạo `ScheduledTaskManager` gắn vào `app_context.task_manager`; `navigation.py` tạo `SchedulePage` cho Admin.
- `__init__` dựng giao diện rồi `refresh()` lần đầu; khung chỉnh sửa bị khóa cho tới khi chọn tác vụ.
- `on_show` đăng ký `_on_task_changed` với bộ quản lý và bật vòng làm mới 5 giây (`_tick`).
- Chọn một dòng -> `_on_select` -> `_load_editor(key)` dựng các ô tham số theo `status.parameters`.
- Bấm Lưu -> `_read_spec()` + đọc tham số -> `manager.update(...)` -> `refresh()`; bấm Chạy ngay -> `manager.run_now(key)`.
- Tác vụ bắt đầu/kết thúc ở luồng nền -> `_on_task_changed` -> `self.ui(debounce refresh)` cập nhật bảng.
- `on_hide`/`cleanup` gỡ đăng ký nghe và hủy hẹn giờ.

**Lưu ý khi sửa tệp này**
- `_on_task_changed` chạy ở luồng nền: chỉ được gọi `self.ui(...)`, đừng chạm widget trực tiếp.
- Thêm kiểu lịch mới: thêm vào `KIND_LABELS`/`SCHEDULE_KINDS` ở `tasks.py` rồi cập nhật `_update_field_visibility()` và `_read_spec()` cho khớp.
- Ẩn/hiện hàng phải dùng `hide_grid_widget`/`show_grid_widget`, không dùng `grid_remove()`.

---
