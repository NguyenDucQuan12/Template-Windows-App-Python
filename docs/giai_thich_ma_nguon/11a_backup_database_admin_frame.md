# Trang backup: mục Quản trị CSDL

Tài liệu này giải thích tệp giao diện của mục "Database" trong trang sao lưu SQL Server (trang `DatabasePage`). Mục này gồm một thanh bên với năm công cụ quản trị: đổi Recovery Model hàng loạt, kiểm tra quyền ghi thư mục backup, dọn tệp backup quá hạn, dò orphan users và chạy DBCC CHECKDB. Mọi thao tác nặng chạy ở luồng nền, kết quả được đưa về luồng giao diện để ghi log.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/backup_page/database_admin_frame.py`](../../src/gui/backup_page/database_admin_frame.py) | 820 | Khung quản trị CSDL gồm 5 module con (Recovery Model, thư mục backup, Retention, Orphan Users, CHECKDB) |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/backup_page/database_admin_frame.py`

**Vai trò.** Định nghĩa `DatabaseAdminFrame` (vỏ có thanh bên + vùng nội dung) và năm lớp module con kế thừa `_AdminModule`. Tệp `src/gui/backup_page/databases_frame.py` (lớp `DatabasesFrame`) tạo `DatabaseAdminFrame(self, owner_page)`; `DatabasesFrame` lại do `DatabasePage` (`src/gui/database_window.py`, từ điển `_PAGE_CLASSES`, khóa `"Databases"`) tạo lười khi người dùng bấm mục "Database" lần đầu. Mọi lớp ở đây kế thừa `BackupFrame` (`src/gui/backup_page/base.py`) và qua đó là `BasePage` (`src/gui/base_page.py`), nên có sẵn `run_async()`, `show_warning()`, `ask_ok_cancel()`, `require_connection()` và thuộc tính `self.sql` (một `SqlServerSession`, xem `11b_sql_agent_va_phien_sql.md`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng SQL `_USER_DATABASES_SQL`, `_RECOVERY_OVERVIEW_SQL`, `_ORPHAN_USERS_SQL` | 32–66 | Câu T-SQL dùng chung |
| `_now_iso`, `_format_moment`, `_normalize_directory` | 69–82 | Hàm tiện ích nhỏ |
| `DatabaseAdminFrame` | 89–181 | Thanh bên, nạp lười module, chuyển tiếp sự kiện |
| `_AdminModule` | 184–193 | Lớp cơ sở của các module |
| `RecoveryModelFrame` | 200–365 | Đổi Recovery Model hàng loạt |
| `FolderPermissionFrame` | 372–478 | Thử ghi tệp backup của DB `model` |
| `RetentionCleanupFrame` | 485–625 | Xóa tệp backup quá hạn (có Dry-Run) |
| `OrphanUsersFrame` | 632–716 | Dò và sinh script cho orphan users |
| `CheckDBFrame` | 723–820 | Chạy DBCC CHECKDB |

### Dòng 1–14 — Docstring đầu tệp

```python
# -*- coding: utf-8 -*-
"""  # ◄ Tên lớp chính của tệp; phần dưới mô tả thiết kế
DatabaseAdminFrame
-------------------------------------------------------------------------------
- Sidebar: Recovery Model / Kiểm tra thư mục / Retention / Orphan Users / DBCC CHECKDB
- Content: mỗi mục là 1 sub-frame, lazy-load.
# ◄ Quy tắc cốt lõi: Tkinter không an toàn khi gọi từ luồng nền
- Tất cả thao tác nặng chạy nền (thread) để UI không đơ; kết quả luôn được đưa về luồng giao diện
  (bản cũ ghi log/chèn dòng vào bảng trực tiếp từ luồng nền - Tkinter không cho phép điều đó).
# ◄ Nguồn kết nối là `owner.sql`, mỗi thao tác một connection ngắn hạn
- Kết nối lấy từ `owner.sql` (SqlServerSession): mỗi thao tác mở một connection ngắn hạn.
  Bản cũ dùng `owner.conn` - thuộc tính không bao giờ được gán nên mọi chức năng ở đây luôn báo
  "chưa kết nối".
# ◄ Phát sự kiện cho Dashboard là tùy chọn, không có thì bỏ qua
- (Tuỳ chọn) Nếu owner có hàm emit_dashboard_event(ev:dict) thì sẽ phát sự kiện realtime;
  còn nếu không có, sẽ bỏ qua (không lỗi).
"""
```

**Vì sao viết như vậy.** Đoạn docstring ghi lại hai lỗi của bản cũ (ghi UI từ luồng nền; dùng `owner.conn` không bao giờ được gán). Khi sửa tệp, giữ nguyên hai quy tắc đó: không đụng widget từ luồng nền, và luôn lấy kết nối qua `self.sql`.

### Dòng 16–31 — Import và logger

```python
import datetime as dt  # ◄ Module chuẩn: thời gian, dùng cho `_now_iso` và `_format_moment`
import logging  # ◄ Ghi log lỗi ra tệp log của phần mềm
import os  # ◄ Dùng `os.getpid`, `os.walk`, `os.remove`, `os.stat`
import re  # ◄ Biểu thức chính quy: kiểm tra dạng của đuôi tệp ở mục dọn tệp sao lưu cũ
import time  # ◄ `time.time()` cho tên tệp test và mốc cắt retention
from tkinter import filedialog  # ◄ Hộp thoại chọn thư mục của Tk
from typing import Any, Callable, Dict, List, Tuple  # ◄ Chỉ dùng để khai báo kiểu, không ảnh hưởng chạy

import customtkinter as ctk  # ◄ Thư viện giao diện CustomTkinter (viết tắt `ctk`)

# ◄ Lớp cơ sở và thông báo "chưa kết nối" dùng chung cho mọi khung của trang backup
from gui.backup_page.base import NOT_CONNECTED_MESSAGE, BackupFrame
# ◄ Hàm xử lý DPI: module ẩn có thể còn chờ co giãn (xem `src/gui/dpi.py`)
from gui.dpi import flush_pending_scaling
# ◄ Hộp log an toàn đa luồng, hàm dựng bảng và hàm thay toàn bộ dòng của bảng
from gui.widgets import LogBox, create_table, replace_rows
# ◄ Hằng và hàm thoát ký tự SQL dùng khi ghép tên CSDL vào câu lệnh
from services.sql_server_session import SYSTEM_DATABASES, quote_identifier, quote_literal

logger = logging.getLogger(__name__)  # ◄ Logger riêng của module, tên theo đường dẫn module
```

### Dòng 33–59 — Hằng T-SQL: danh sách CSDL người dùng và tổng quan Recovery Model

```python
# ◄ CSDL người dùng có `database_id` > 4 (bỏ master=1, tempdb=2, model=3, msdb=4)
_USER_DATABASES_SQL = "SELECT name FROM sys.databases WHERE database_id > 4 ORDER BY name;"

_RECOVERY_OVERVIEW_SQL = r"""  # ◄ Chuỗi thô `r"""` để không phải thoát ký tự `\`
-- ◄ `;WITH` có dấu chấm phẩy đứng đầu để lệnh trước đó (nếu có) luôn được kết thúc; mở CTE đầu tiên
;WITH size_cte AS (
  -- ◄ Tổng dung lượng mọi tệp của CSDL; `size` tính theo trang 8 KB nên nhân 8 rồi chia 1024 ra MB
  SELECT database_id, CAST(SUM(size)*8.0/1024 AS DECIMAL(18,1)) AS size_mb
  FROM sys.master_files GROUP BY database_id  -- ◄ Gom theo `database_id` để mỗi CSDL còn một dòng
),
last_full AS (  -- ◄ CTE lấy thời điểm kết thúc backup FULL gần nhất từ lịch sử trong msdb
  SELECT database_name, MAX(backup_finish_date) AS last_full
  -- ◄ `type = 'D'` là backup đầy đủ (Database) trong bảng `msdb.dbo.backupset`
  FROM msdb.dbo.backupset WHERE type = 'D' GROUP BY database_name
),
last_diff AS (  -- ◄ CTE backup chênh lệch (DIFF)
  SELECT database_name, MAX(backup_finish_date) AS last_diff
  -- ◄ `type = 'I'` là backup differential (Incremental)
  FROM msdb.dbo.backupset WHERE type = 'I' GROUP BY database_name
),
last_log AS (  -- ◄ CTE backup nhật ký giao dịch (LOG)
  SELECT database_name, MAX(backup_finish_date) AS last_log
  FROM msdb.dbo.backupset WHERE type = 'L' GROUP BY database_name  -- ◄ `type = 'L'` là backup Log
)
-- ◄ Cột kết quả, đúng thứ tự mà `RecoveryModelFrame._reload` giải nén thành 7 biến
SELECT d.name, d.state_desc, d.recovery_model_desc, s.size_mb, f.last_full, i.last_diff, l.last_log
FROM sys.databases d  -- ◄ Bảng gốc: mọi CSDL kể cả CSDL hệ thống
-- ◄ LEFT JOIN để CSDL chưa có dữ liệu vẫn hiện (cột trống = NULL)
LEFT JOIN size_cte s ON s.database_id = d.database_id
-- ◄ Nối theo tên CSDL vì `backupset` lưu tên chứ không lưu id
LEFT JOIN last_full f ON f.database_name = d.name
LEFT JOIN last_diff i ON i.database_name = d.name
LEFT JOIN last_log l ON l.database_name = d.name
ORDER BY d.name;
"""
```

**Ý nghĩa SQL.** Câu `_RECOVERY_OVERVIEW_SQL` trả mỗi CSDL một dòng: tên, trạng thái (`ONLINE`, `OFFLINE`...), Recovery Model hiện tại, dung lượng (MB) và ba mốc thời gian backup gần nhất. Giá trị `NULL` ở cột backup nghĩa là chưa từng có backup loại đó. Lưu ý `backupset` tính cả backup `COPY_ONLY`, nên bản backup thử của DB `model` ở module kiểm tra thư mục cũng làm cột FULL của `model` đổi mốc.

### Dòng 61–67 — Hằng T-SQL: dò orphan users

```python
_ORPHAN_USERS_SQL = r"""
SELECT dp.name AS db_user  -- ◄ Tên các user bên trong CSDL đang kết nối
-- ◄ Bảng user của CSDL hiện tại (do đó phải mở connection thẳng vào từng CSDL)
FROM sys.database_principals dp
-- ◄ Nối theo SID với login cấp máy chủ; không khớp nghĩa là login không còn tồn tại
LEFT JOIN sys.server_principals sp ON dp.sid = sp.sid
-- ◄ Chỉ lấy user kiểu SQL (`S`) và Windows (`U`), bỏ các user hệ thống (`principal_id` <= 4) và dòng có login tương ứng
WHERE dp.type IN ('S','U') AND dp.principal_id > 4 AND sp.sid IS NULL
ORDER BY dp.name;
"""
```

**Ý nghĩa SQL.** "Orphan user" là user nằm trong CSDL nhưng SID của nó không trùng login nào ở máy chủ (thường sau khi restore CSDL sang máy khác). Điều kiện `sp.sid IS NULL` của LEFT JOIN chính là phép "không có login khớp". Lưu ý: user tạo bằng `CREATE USER ... WITHOUT LOGIN` cũng có SID không khớp login nên bị liệt kê, dù không phải orphan thật.

### Dòng 70–83 — Ba hàm tiện ích

```python
def _now_iso() -> str:  # ◄ Hàm trả thời điểm hiện tại dạng chuỗi
    # ◄ ISO 8601 cắt đến giây, ví dụ `2026-12-25T08:30:00`; dùng làm trường `ts` của sự kiện dashboard
    return dt.datetime.now().isoformat(timespec="seconds")


def _format_moment(value: Any) -> str:  # ◄ Đổi giá trị ngày giờ từ SQL (hoặc `None`) thành chuỗi hiển thị
    # ◄ Chỉ định dạng khi đúng là `datetime`; `None` (chưa có backup) thành chuỗi rỗng
    return value.strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, dt.datetime) else ""


def _normalize_directory(path: str) -> str:  # ◄ Chuẩn hóa thư mục để nối tên tệp vào cuối
    """Bảo đảm đường dẫn thư mục kết thúc bằng dấu phân cách."""
    path = (path or "").strip()  # ◄ `or ""` chịu được `None`; `strip()` bỏ khoảng trắng thừa
    if path and not path.endswith(("\\", "/")):  # ◄ Thêm `\` ở cuối nếu chưa có `\` hoặc `/`
        path += "\\"  # ◄ Thêm dấu phân cách kiểu Windows
    return path
```

### Dòng 86–111 — `normalize_extensions()`: chuẩn hóa đuôi tệp cho việc dọn tệp cũ

```python
# Một đuôi tệp hợp lệ: dấu chấm rồi chữ/số/gạch (".bak", ".trn", ".tar-gz"...)
_EXTENSION_PATTERN = re.compile(r"\.[a-z0-9_-]+")  # ◄ `\.` = đúng một dấu chấm; `[a-z0-9_-]+` = một hay nhiều chữ thường, số, `_`, `-`


def normalize_extensions(text: str) -> Tuple[str, ...]:  # ◄ Nhận chuỗi người dùng gõ, trả bộ (tuple) đuôi tệp đã chuẩn hóa
    """
    Đổi chuỗi người dùng gõ ("bak, .DIF ,*.trn") thành bộ đuôi tệp chuẩn (".bak", ".dif", ".trn").

    Luôn có dấu chấm ở đầu: so đuôi thô "bak" sẽ khớp cả tệp không phải bản sao lưu (ví dụ "ghichu_bak"),
    mà thao tác dọn dẹp là XÓA VĨNH VIỄN. Có một mục không hợp lệ (rỗng sau khi bỏ "*", chứa khoảng trắng,
    dấu "\\"...) thì trả về bộ rỗng để nơi gọi báo lỗi, không đoán ý người dùng.
    """
    extensions: List[str] = []  # ◄ Kết quả, giữ đúng thứ tự người dùng gõ
    for item in (text or "").split(","):  # ◄ `or ""` chịu được `None`; tách theo dấu phẩy
        item = item.strip().lower()  # ◄ Bỏ khoảng trắng hai đầu, đổi chữ thường (Windows không phân biệt hoa/thường)
        if not item:  # ◄ Mục rỗng (hai dấu phẩy liền nhau) thì bỏ qua
            continue
        if item.startswith("*"):  # ◄ Người dùng quen gõ "*.bak": bỏ dấu sao ở đầu
            item = item[1:]
        if not item.startswith("."):  # ◄ Gõ "bak" thì tự thêm dấu chấm thành ".bak"
            item = "." + item
        if not _EXTENSION_PATTERN.fullmatch(item):  # ◄ `fullmatch`: TOÀN BỘ chuỗi phải đúng dạng, không chỉ phần đầu
            return ()  # ◄ Một mục sai là từ chối tất cả: thà báo lỗi còn hơn xóa nhầm
        if item not in extensions:  # ◄ Bỏ mục trùng
            extensions.append(item)
    return tuple(extensions)  # ◄ `str.endswith` nhận tuple, không nhận list
```

**Vì sao cần hàm này.** Việc dọn dẹp gọi `os.remove` (xóa hẳn, không qua Thùng rác) với mọi tệp có tên kết thúc
bằng một trong các đuôi. Bản cũ so thẳng chuỗi người dùng gõ: gõ `bak` (thiếu dấu chấm) thì tệp tên
`ghichu_bak` cũng bị coi là bản sao lưu. Nay mỗi đuôi luôn bắt đầu bằng dấu chấm và chỉ gồm chữ, số, `_`, `-`.

### Dòng 114–144 — Lớp `DatabaseAdminFrame`: khởi tạo và bố cục

```python
# =====================================================================
# Frame chính
# =====================================================================

class DatabaseAdminFrame(BackupFrame):  # ◄ Khung chính, kế thừa `BackupFrame`
    """
    Khung quản trị CSDL:
    - Bên trái: Sidebar chọn module
    - Bên phải: Content hiển thị module (lazy-load)
    """

    def __init__(self, parent, owner_page):  # ◄ Hàm dựng nhận widget cha và trang `DatabasePage` sở hữu
        """
        Args:
            parent: widget cha
            owner_page: DatabasePage (có `sql` là SqlServerSession dùng chung)
        """
        # ◄ Gọi `BackupFrame.__init__`: gắn `self.owner = owner_page` và lấy dịch vụ DB
        super().__init__(parent, owner_page)

        # Layout 1x2
        self.grid_rowconfigure(0, weight=1)  # ◄ Lưới 1 hàng x 2 cột; hàng 0 co giãn theo chiều cao
        # ◄ Cột 1 (nội dung) chiếm phần rộng còn lại; cột 0 (thanh bên) giữ kích thước tự nhiên
        self.grid_columnconfigure(1, weight=1)

        # Sidebar
        self.sidebar = ctk.CTkFrame(self)  # ◄ Thanh bên đặt ở cột 0 (dòng kế tiếp)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(10, weight=1)  # ◄ Hàng 10 co giãn để đẩy các nút lên trên

        # ◄ Nhãn tiêu đề của thanh bên
        ctk.CTkLabel(self.sidebar, text="Quản trị CSDL", font=ctk.CTkFont(size=18, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 8)
        )
```

### Dòng 145–168 — Danh sách module, nút điều hướng và vùng nội dung

```python
        # ◄ Danh sách (khóa, chữ nút, lớp dựng module); kiểu được khai báo để IDE hiểu
        module_buttons: List[Tuple[str, str, Callable[[Any, Any], ctk.CTkFrame]]] = [
            # ◄ Mỗi phần tử gắn một lớp con ở phần dưới của tệp
            ("recovery", "♻ Recovery Model", RecoveryModelFrame),
            ("perm", "🗂 Kiểm tra thư mục", FolderPermissionFrame),
            ("retention", "🧹 Retention cleanup", RetentionCleanupFrame),
            ("orphan", "👤 Orphan users", OrphanUsersFrame),
            ("checkdb", "🩺 DBCC CHECKDB", CheckDBFrame),
        ]
        # ◄ Từ điển khóa -> lớp dựng; module chỉ được tạo khi cần (nạp lười)
        self._factories: Dict[str, Callable[[Any, Any], ctk.CTkFrame]] = {}
        # ◄ `enumerate(..., start=1)` đánh số hàng từ 1 vì hàng 0 là tiêu đề
        for index, (key, text, factory) in enumerate(module_buttons, start=1):
            self._factories[key] = factory  # ◄ Lưu lớp dựng theo khóa
            # ◄ `lambda k=key: ...` gán giá trị `key` ngay lúc tạo; nếu không, mọi nút sẽ gọi module cuối cùng (lỗi closure trong vòng lặp)
            ctk.CTkButton(self.sidebar, text=text, command=lambda k=key: self._show_module(k))\
                .grid(row=index, column=0, padx=12, pady=6, sticky="ew")

        # Content holder
        self.content = ctk.CTkFrame(self)  # ◄ Vùng nội dung bên phải
        self.content.grid(row=0, column=1, sticky="nsew")  # ◄ Đặt ở cột 1
        self.content.grid_rowconfigure(0, weight=1)  # ◄ Một ô duy nhất chứa module đang hiển thị
        self.content.grid_columnconfigure(0, weight=1)

        self._modules: Dict[str, ctk.CTkFrame] = {}  # ◄ Từ điển khóa -> module đã tạo
        self._active_module: str = ""  # ◄ Khóa module đang hiển thị, rỗng nghĩa là chưa có

        # Mặc định mở Recovery
        self._show_module("recovery")  # ◄ Mở sẵn Recovery Model khi vào mục này
```

**Vì sao viết như vậy.** Thanh bên chỉ lưu "nhà máy" (lớp), không dựng sẵn năm module: tránh mở kết nối hay dựng 5 bảng khi người dùng chỉ xem một mục. Dấu `\` cuối dòng 126 nối lệnh `.grid(...)` ở dòng 127.

### Dòng 170–181 — `emit_event()`: phát sự kiện cho Dashboard

```python
    # ---------------- helpers ----------------
    # ◄ Các module gọi hàm này qua `self.admin.emit_event({...})`
    def emit_event(self, event: Dict[str, Any]):
        """
        (Tuỳ chọn) Phát sự kiện ra trang chủ/Dashboard nếu owner có hàm emit_dashboard_event().
        Gọi trên luồng giao diện. Nếu owner không có hàm đó thì bỏ qua.
        """
        # ◄ Lấy hàm `emit_dashboard_event` của `DatabasePage` nếu có; không có thì `None`, không lỗi
        handler = getattr(self.owner, "emit_dashboard_event", None)
        if callable(handler):  # ◄ Chỉ gọi khi thật sự gọi được
            try:
                handler(event)  # ◄ Gọi hàm xử lý với sự kiện
            # ◄ Lỗi của người nghe sự kiện không được làm hỏng thao tác quản trị đã xong
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi khi phát sự kiện dashboard")  # ◄ Ghi vết lỗi kèm traceback
```

### Dòng 183–197 — `_show_module()`: nạp lười và chuyển module

```python
    def _show_module(self, key: str):
        """Lazy-load subframe, hiển thị duy nhất 1 module."""
        if key == self._active_module:  # ◄ Bấm lại mục đang mở thì không làm gì
            return
        # ◄ Module đang hiển thị trước đó (None ở lần đầu)
        previous = self._modules.get(self._active_module)
        if previous is not None:
            previous.grid_forget()  # ◄ Gỡ khỏi lưới nhưng không hủy, giữ nguyên trạng thái
            previous.on_hide()  # ◄ Báo cho module cũ biết nó bị ẩn (`BasePage.on_hide`)
        if key not in self._modules:  # ◄ Chưa tạo thì tạo bằng lớp dựng
            # ◄ Lớp dựng nhận (widget cha = vùng nội dung, khung admin)
            self._modules[key] = self._factories[key](self.content, self)
        module = self._modules[key]
        # ◄ Cho phép co giãn DPI đang chờ của module ẩn chạy xong trước khi hiện (xem `src/gui/dpi.py`)
        flush_pending_scaling(self)     # Xem gui/dpi.py: module đang ẩn có thể còn chờ co giãn
        module.grid(row=0, column=0, sticky="nsew")  # ◄ Đặt module vào ô duy nhất
        self._active_module = key  # ◄ Ghi nhớ module đang hiển thị
        module.on_show()  # ◄ Gọi `on_show` để module tự nạp dữ liệu nếu cần
```

### Dòng 199–210 — Chuyển tiếp `on_show` và `on_connection_changed`

```python
    def on_show(self):  # ◄ Được `DatabasesFrame.on_show` gọi khi người dùng mở mục Database
        """Mục Database được mở: báo cho module đang hiển thị."""
        module = self._modules.get(self._active_module)
        if module is not None:  # ◄ Chỉ báo cho module đang hiện
            module.on_show()

    # ◄ Được `DatabasesFrame.on_connection_changed` gọi khi `DatabasePage.notify_connection_changed()` chạy
    def on_connection_changed(self):
        """Kết nối SQL Server vừa thay đổi: các module nạp lại dữ liệu ở lần hiển thị kế tiếp."""
        for module in self._modules.values():  # ◄ Báo cho MỌI module đã tạo để chúng đánh dấu cần nạp lại
            module.on_connection_changed()
        if self.winfo_ismapped():  # ◄ `winfo_ismapped()` đúng khi khung đang hiện trên màn hình
            self.on_show()  # ◄ Đang hiện thì nạp lại ngay, nếu ẩn thì chờ lần `on_show` kế tiếp
```

### Dòng 213–222 — `_AdminModule`: lớp cơ sở của module

```python
class _AdminModule(BackupFrame):  # ◄ Lớp cơ sở của 5 module
    """Lớp cơ sở của các module quản trị: dùng chung kết nối của DatabasePage qua khung admin."""

    def __init__(self, parent, admin: DatabaseAdminFrame):
        # ◄ `parent` là vùng nội dung; trang chủ sở hữu lấy từ khung admin
        super().__init__(parent, admin.owner)
        self.admin = admin  # ◄ Giữ tham chiếu khung admin để phát sự kiện
        # ◄ Cờ "cần nạp dữ liệu": đúng ở lần hiển thị đầu hoặc sau khi đổi kết nối
        self._needs_reload = True   # Nạp dữ liệu ở lần hiển thị đầu tiên / sau khi đổi kết nối

    def on_connection_changed(self):  # ◄ Ghi đè hook của `BackupFrame`
        # ◄ Chỉ đánh dấu cần nạp lại, việc nạp thật chạy ở lần `on_show` tiếp theo
        self._needs_reload = True
```

### Dòng 225–268 — `RecoveryModelFrame`: giao diện thanh công cụ

```python
# =====================================================================
# Module: Recovery Model
# =====================================================================

class RecoveryModelFrame(_AdminModule):  # ◄ Module đổi Recovery Model
    """
    Đổi Recovery Model hàng loạt (SIMPLE/FULL/BULK_LOGGED).
    - Liệt kê DB + trạng thái + size + thời điểm backup gần nhất.
    - Chọn nhiều DB -> sinh Script hoặc Thực thi.
    - Cảnh báo khi chuyển về SIMPLE (phá chain log).
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):
        super().__init__(parent, admin)  # ◄ Dựng module qua lớp cơ sở
        # ◄ Bản sao danh sách DB đã tải, dùng để lọc không cần gọi lại SQL
        self._rows: List[Dict[str, Any]] = []

        self.grid_rowconfigure(2, weight=1)  # ◄ Hàng 2 (bảng) co giãn
        self.grid_columnconfigure(0, weight=1)  # ◄ Cột 0 co giãn

        # ◄ Tiêu đề module
        ctk.CTkLabel(self, text="Recovery Model", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )

        tool = ctk.CTkFrame(self)  # ◄ Thanh công cụ
        # ◄ Dải rộng hai cột (cột 1 là thanh cuộn của bảng)
        tool.grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 6), sticky="ew")
        tool.grid_columnconfigure(5, weight=1)  # ◄ Cột 5 co giãn để nút "Thực thi" dạt phải

        self.ent_search = ctk.CTkEntry(tool, width=220, placeholder_text="Tìm DB…")  # ◄ Ô tìm tên DB
        self.ent_search.grid(row=0, column=0, padx=(8, 6), pady=6)
        # ◄ Enter trong ô tìm cũng lọc (`lambda _event` bỏ tham số sự kiện)
        self.ent_search.bind("<Return>", lambda _event: self._apply_filter())
        # ◄ Nút lọc
        ctk.CTkButton(tool, text="Lọc", command=self._apply_filter).grid(row=0, column=1, padx=4, pady=6)
        # ◄ Nút nạp lại từ máy chủ
        self.btn_reload = ctk.CTkButton(tool, text="↻ Nạp lại", command=self._reload)
        self.btn_reload.grid(row=0, column=2, padx=4, pady=6)

        # ◄ Hộp chọn mô hình đích; `readonly` để chỉ chọn trong danh sách
        self.cmb_model = ctk.CTkComboBox(tool, values=["SIMPLE", "FULL", "BULK_LOGGED"], width=160,
                                         state="readonly")
        self.cmb_model.set("SIMPLE")  # ◄ Mặc định SIMPLE
        self.cmb_model.grid(row=0, column=3, padx=8, pady=6)

        # ◄ "Sinh Script" chỉ hiển thị lệnh, không chạy (`_apply(False)`)
        ctk.CTkButton(tool, text="Sinh Script", command=lambda: self._apply(False))\
            .grid(row=0, column=4, padx=4, pady=6)
        # ◄ Nút "Thực thi" màu xanh lá, giữ tham chiếu để khóa lúc đang chạy
        self.btn_execute = ctk.CTkButton(tool, text="Thực thi", fg_color="#22c55e", hover_color="#16a34a",
                                         # ◄ `_apply(True)` thực thi thật
                                         command=lambda: self._apply(True))
        self.btn_execute.grid(row=0, column=5, padx=8, pady=6, sticky="e")
```

### Dòng 270–285 — Bảng danh sách DB và hộp log

```python
        # Bảng
        # ◄ `create_table` trả bảng `Treeview` và thanh cuộn; mỗi bộ ba là (id cột, tiêu đề, độ rộng, căn lề)
        self.tree, scrollbar = create_table(self, [
            ("name", "Database", 200, "w"),
            ("state", "Trạng thái", 110, "center"),
            ("recovery", "Recovery", 120, "center"),
            ("size_mb", "Size (MB)", 90, "e"),
            ("last_full", "FULL", 140, "center"),
            ("last_diff", "DIFF", 140, "center"),
            ("last_log", "LOG", 140, "center"),
        ], selectmode="extended")  # ◄ `extended` cho chọn nhiều dòng bằng Ctrl/Shift
        self.tree.grid(row=2, column=0, padx=(12, 0), pady=(0, 8), sticky="nsew")  # ◄ Bảng đặt ở hàng 2
        scrollbar.grid(row=2, column=1, sticky="ns", pady=(0, 8), padx=(0, 12))  # ◄ Thanh cuộn cạnh bảng

        # Log
        self.txt = LogBox(self, height=140)  # ◄ Hộp log nhiều dòng, ghi được từ luồng nền
        self.txt.grid(row=3, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="nsew")
```

### Dòng 287–293 — `on_show()`: nạp ở lần hiển thị đầu

```python
    def on_show(self):
        """Nạp danh sách ở lần hiển thị đầu tiên hoặc sau khi đổi kết nối."""
        if self._needs_reload:  # ◄ Chỉ nạp khi chưa nạp hoặc vừa đổi kết nối
            if self.sql.is_configured:  # ◄ `is_configured` đúng khi đã kết nối thành công ở mục "Kết nối"
                self._reload()  # ◄ Có kết nối thì nạp luôn
            else:
                # ◄ Chưa có thì hiện lời nhắc trong log, không bật hộp thoại (tránh làm phiền khi chỉ mở mục)
                self.txt.set_text(NOT_CONNECTED_MESSAGE)
```

### Dòng 295–323 — `_reload()`: tải danh sách DB trong luồng nền

```python
    def _reload(self):
        if not self.require_connection():  # ◄ Chưa kết nối thì hiện cảnh báo và dừng
            return
        self._needs_reload = False  # ◄ Đã bắt đầu nạp nên bỏ cờ cần nạp
        self.txt.write("Đang tải danh sách DB ...")  # ◄ Báo trạng thái trong log
        self.btn_reload.configure(state="disabled")  # ◄ Khóa nút để không bấm chồng

        def work() -> List[Dict[str, Any]]:  # ◄ Hàm chạy ở luồng nền (không được đụng widget)
            rows = []
            # ◄ Giải nén 7 cột đúng thứ tự `SELECT` của `_RECOVERY_OVERVIEW_SQL`
            for name, state, recovery, size_mb, last_full, last_diff, last_log in \
                    self.sql.query(_RECOVERY_OVERVIEW_SQL):  # ◄ Chạy truy vấn bằng một connection ngắn hạn
                rows.append({  # ◄ Mỗi hàng thành một từ điển để dễ lọc
                    "name": name, "state": state, "recovery": recovery,
                    "size_mb": float(size_mb or 0.0),  # ◄ `size_mb` có thể `NULL` -> `or 0.0`
                    "last_full": _format_moment(last_full),
                    "last_diff": _format_moment(last_diff),
                    "last_log": _format_moment(last_log),
                })
            return rows  # ◄ Trả danh sách về cho `loaded` (chạy ở luồng giao diện)

        def loaded(rows: List[Dict[str, Any]]):  # ◄ Callback thành công
            self._rows = rows  # ◄ Lưu bản sao
            self._apply_filter()  # ◄ Hiển thị theo bộ lọc hiện tại
            self.txt.write(f"Đã tải {len(rows)} DB.")  # ◄ Ghi số DB đã tải

        # ◄ `run_async` chạy `work` ở luồng nền rồi gọi các callback ở luồng giao diện
        self.run_async(work, on_success=loaded,
                       on_error=lambda error: self.txt.write(f"[LỖI] {error}"),  # ◄ Lỗi thì ghi vào log
                       # ◄ Dù thành công hay lỗi đều mở khóa nút
                       on_done=lambda: self.btn_reload.configure(state="normal"),
                       name="RecoveryOverview")  # ◄ Tên luồng, để dễ tìm trong log
```

### Dòng 325–339 — Lọc bảng và lấy các DB đã chọn

```python
    def _apply_filter(self):
        # ◄ Từ khóa lọc: bỏ khoảng trắng, đổi chữ thường
        key = (self.ent_search.get() or "").strip().lower()
        replace_rows(self.tree, [  # ◄ Thay toàn bộ dòng của bảng
            # ◄ Định dạng dung lượng có dấu phân cách nghìn và 1 số thập phân
            (row["name"], row["state"], row["recovery"], f'{row["size_mb"]:,.1f}',
             row["last_full"], row["last_diff"], row["last_log"])
            # ◄ Điều kiện lọc: khóa rỗng thì lấy hết; không thì tên chứa khóa (không phân biệt hoa thường)
            for row in self._rows if not key or key in row["name"].lower()
        ])

    def _selected_dbs(self) -> List[str]:  # ◄ Trả tên các DB đang được chọn
        names = []
        for item_id in self.tree.selection():  # ◄ `selection()` trả các mã dòng được chọn
            value = self.tree.set(item_id, "name")  # ◄ `tree.set(item, "name")` lấy giá trị ô ở cột `name`
            if value:
                names.append(value)
        return names
```

### Dòng 341–364 — `_apply()`: kiểm tra đầu vào và sinh script

```python
    def _apply(self, do_change: bool):  # ◄ `do_change=False` chỉ sinh script, `True` thực thi
        target = self.cmb_model.get().strip().upper()  # ◄ Đọc mô hình đích và chuẩn hóa chữ hoa
        # ◄ Phòng thủ: hộp chọn là `readonly` nhưng vẫn kiểm tra lại giá trị
        if target not in ("SIMPLE", "FULL", "BULK_LOGGED"):
            self.show_warning("Sai dữ liệu", "Recovery Model phải là SIMPLE, FULL hoặc BULK_LOGGED.")
            return
        # ◄ Loại các CSDL hệ thống (master/model/msdb/tempdb) khỏi danh sách đổi
        databases = [name for name in self._selected_dbs() if name not in SYSTEM_DATABASES]
        if not databases:
            self.show_info("Chưa chọn", "Chọn ít nhất 1 DB (không gồm master/model/msdb/tempdb).")
            return
        # ◄ Chỉ khi thực thi thật mới bắt buộc phải có kết nối
        if do_change and not self.require_connection():
            return
        # ◄ Chuyển về SIMPLE phá chuỗi LOG backup nên hỏi xác nhận trước (cả khi chỉ sinh script)
        if target == "SIMPLE" and not self.ask_ok_cancel(
                "Cảnh báo", "Đổi về SIMPLE sẽ phá chuỗi LOG. Tiếp tục?"):
            return

        # ◄ Mỗi DB một lệnh `ALTER DATABASE [tên] SET RECOVERY <mô hình>;`; `quote_identifier` bọc tên trong `[]` để tên lạ không phá câu lệnh
        scripts = [f"ALTER DATABASE {quote_identifier(name)} SET RECOVERY {target};" for name in databases]
        self.txt.write("===== SCRIPT =====")  # ◄ Tiêu đề khối script trong log
        for script in scripts:
            self.txt.write(script)
        self.txt.write("==================")

        if not do_change:
            self.show_info("Script đã sinh", "Bạn có thể copy & chạy trên SSMS.")
            return
```

**Ý nghĩa SQL.** `ALTER DATABASE [Docker] SET RECOVERY FULL;` đổi cách SQL Server ghi nhật ký giao dịch. `SIMPLE` tự cắt log nên không thể backup LOG, `FULL` giữ log đến khi được backup LOG, `BULK_LOGGED` giữ log tối giản cho thao tác nạp hàng loạt. `target` đã được kiểm tra nằm trong ba giá trị cố định nên việc nối chuỗi vào `SET RECOVERY {target}` an toàn.

### Dòng 366–394 — Thực thi các lệnh ALTER DATABASE ở luồng nền

```python
        self.btn_execute.configure(state="disabled")  # ◄ Khóa nút "Thực thi" trong lúc chạy

        def work() -> bool:  # ◄ Hàm luồng nền, trả `True` nếu mọi lệnh thành công
            ok_all = True  # ◄ Cờ tổng
            for script in scripts:  # ◄ Chạy lần lượt từng lệnh
                try:
                    # ◄ `execute` chạy một lệnh, timeout 120 giây
                    self.sql.execute(script, query_timeout=120)
                    # ◄ `LogBox` tự chuyển lời ghi về luồng giao diện
                    self.txt.write(f"[OK] {script}")           # LogBox tự chuyển về luồng giao diện
                except Exception as error:  # pylint: disable=broad-except
                    # ◄ Lệnh lỗi thì đánh dấu và ghi chi tiết, nhưng vẫn chạy các lệnh còn lại
                    ok_all = False
                    self.txt.write(f"[LỖI] {script}\n    → {error}")
            return ok_all

        def finished(ok_all: bool):  # ◄ Hàm chạy ở luồng giao diện khi `work` xong
            self.txt.write("Hoàn tất.")
            self.admin.emit_event({  # ◄ Phát sự kiện cho Dashboard (nếu có)
                # ◄ Trường `type` ghi mô hình đích, ví dụ `RECOVERY→FULL`
                "ts": _now_iso(), "db": "(multiple)", "type": f"RECOVERY→{target}",
                "status": "OK" if ok_all else "FAIL", "note": ""
            })
            if ok_all:  # ◄ Thông báo kết quả
                self.show_info("OK", "Đã đổi Recovery Model.")
            else:
                self.show_warning("Chưa hoàn tất", "Một số lệnh thất bại. Xem chi tiết trong khung log.")
            self._reload()  # ◄ Nạp lại bảng để thấy mô hình mới

        self.run_async(work, on_success=finished,  # ◄ Chạy nền với đủ callback thành công, lỗi và hoàn tất
                       on_error=lambda error: self.txt.write(f"[LỖI] {error}"),
                       on_done=lambda: self.btn_execute.configure(state="normal"),
                       name="ChangeRecoveryModel")
```

**Tóm tắt luồng chạy**
- Người dùng chọn mục "Recovery Model" -> `DatabaseAdminFrame._show_module("recovery")` tạo `RecoveryModelFrame` rồi gọi `on_show()`.
- `on_show()` -> `_reload()` -> luồng nền chạy `_RECOVERY_OVERVIEW_SQL` -> `loaded()` lưu `_rows` và vẽ bảng.
- Chọn DB, chọn mô hình, bấm "Sinh Script" hoặc "Thực thi" -> `_apply(False/True)`.
- Thực thi: luồng nền chạy từng `ALTER DATABASE` bằng `self.sql.execute`, kết thúc phát sự kiện và nạp lại bảng.

**Lưu ý khi sửa phần này**
- Thứ tự cột của `_RECOVERY_OVERVIEW_SQL` phải khớp việc giải nén 7 biến ở `_reload()`.
- Callback `on_success`, `on_error`, `on_done` chạy ở luồng giao diện; chỉ `work` mới chạy ở luồng nền.

### Dòng 397–430 — `FolderPermissionFrame`: giao diện

```python
# =====================================================================
# Module: Kiểm tra thư mục backup (backup 'model')
# =====================================================================

# ◄ Module kiểm tra quyền ghi của TÀI KHOẢN DỊCH VỤ SQL Server (không phải người dùng Windows)
class FolderPermissionFrame(_AdminModule):
    """
    Kiểm tra quyền ghi thư mục backup bằng cách BACKUP DATABASE [model] (nhẹ).
    - Không đụng DB lớn.
    - Có log chi tiết; thử xp_dirtree; xoá file test nếu xp_cmdshell bật.
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):  # ◄ Dựng module
        super().__init__(parent, admin)

        self.grid_rowconfigure(2, weight=1)  # ◄ Hàng 2 (hộp log) co giãn
        self.grid_columnconfigure(0, weight=1)  # ◄ Cột 0 co giãn

        ctk.CTkLabel(self, text="Kiểm tra thư mục backup (backup 'model')",  # ◄ Tiêu đề module
                     font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, padx=12, pady=(12, 6), sticky="w")

        form = ctk.CTkFrame(self)  # ◄ Khung nhập
        form.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")  # ◄ Đặt ở hàng 1
        form.grid_columnconfigure(1, weight=1)  # ◄ Cột 1 (ô nhập) co giãn

        # ◄ Nhãn
        ctk.CTkLabel(form, text="Thư mục đích:").grid(row=0, column=0, padx=(8, 6), pady=6, sticky="e")
        # ◄ Ô nhập đường dẫn, hỗ trợ ổ đĩa và UNC `\\server\share`
        self.ent_dir = ctk.CTkEntry(form, placeholder_text=r"VD: E:\SQL_Backup\ hoặc \\server\share\path\\", width=520)
        self.ent_dir.grid(row=0, column=1, padx=(0, 6), pady=6, sticky="ew")
        # ◄ Nút mở hộp thoại chọn thư mục
        ctk.CTkButton(form, text="Chọn…", command=self._browse).grid(row=0, column=2, padx=6, pady=6)
        # ◄ Nút "Kiểm tra"
        self.btn_run = ctk.CTkButton(form, text="Kiểm tra", fg_color="#22c55e", hover_color="#16a34a",
                                     command=self._run)
        self.btn_run.grid(row=0, column=3, padx=(6, 8), pady=6)  # ◄ Đặt cạnh ô nhập

        self.txt = LogBox(self, height=220)  # ◄ Hộp log
        self.txt.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="nsew")
```

### Dòng 432–451 — `_browse()` và đầu `_run()`

```python
    def _browse(self):  # ◄ Mở hộp thoại chọn thư mục
        # ◄ `parent=self.winfo_toplevel()` để hộp thoại gắn với cửa sổ chính
        path = filedialog.askdirectory(title="Chọn thư mục backup", parent=self.winfo_toplevel())
        if path:  # ◄ Người dùng bấm Hủy thì `path` rỗng
            self.ent_dir.delete(0, "end")  # ◄ Xóa nội dung cũ của ô
            # ◄ Đổi `/` thành `\` (Tk trả đường dẫn kiểu `/`) và thêm `\` cuối
            self.ent_dir.insert(0, _normalize_directory(path.replace("/", "\\")))

    def _run(self):  # ◄ Chạy khi bấm "Kiểm tra"
        base = _normalize_directory(self.ent_dir.get())  # ◄ Chuẩn hóa thư mục nhập
        if not base:  # ◄ Rỗng thì cảnh báo
            self.show_warning("Thiếu thông tin", "Nhập thư mục backup.")
            return
        if not self.require_connection():  # ◄ Cần có kết nối
            return
        self.ent_dir.delete(0, "end")  # ◄ Ghi lại ô nhập đã chuẩn hóa
        self.ent_dir.insert(0, base)

        self.txt.clear()  # ◄ Xóa log cũ
        self.txt.write("=== KIỂM TRA QUYỀN GHI BẰNG DB 'model' ===")
        self.btn_run.configure(state="disabled")  # ◄ Khóa nút
        # ◄ `log` là tên ngắn của `LogBox.write` để luồng nền gọi được
        log = self.txt.write    # LogBox.write gọi được từ luồng nền
```

### Dòng 453–496 — `work()`: thử xp_dirtree, BACKUP model, xóa tệp thử

```python
        def work() -> Dict[str, Any]:  # ◄ Hàm luồng nền
            # ◄ Mở connection ngắn hạn (timeout 300 giây); khối `with` tự đóng
            with self.sql.connect(query_timeout=300) as conn:
                cursor = conn.cursor()  # ◄ Lấy cursor
                try:  # ◄ `try/finally` để luôn đóng cursor
                    # 1) Thử xp_dirtree (nếu tắt thì chỉ cảnh báo, không fail)
                    try:
                        # ◄ Gọi thủ tục mở rộng `xp_dirtree` liệt kê thư mục (tham số `?` là tham số ODBC, an toàn trước chuỗi lạ); nếu `xp_dirtree` bị tắt thì chỉ cảnh báo
                        cursor.execute("EXEC master..xp_dirtree ?, 1, 1;", (base,))
                        cursor.fetchall()  # ◄ Đọc hết kết quả
                        log(f"[OK] xp_dirtree thấy thư mục: {base}")
                    except Exception as error:  # pylint: disable=broad-except
                        log(f"[CHÚ Ý] xp_dirtree lỗi (bỏ qua): {error}")

                    # 2) Tạo file backup test
                    # ◄ Tên tệp thử gồm mã tiến trình và Unix time để không trùng
                    test_name = f"MODEL_PERM_{os.getpid()}_{int(time.time())}.bak"
                    test_path = base + test_name  # ◄ Đường dẫn tệp thử đầy đủ
                    log(f"→ Sinh file test: {test_path}")

                    # 3) BACKUP DATABASE [model] (nhẹ + COPY_ONLY)
                    try:
                        # ◄ Chạy lệnh BACKUP bằng chuỗi nhiều dòng; câu lệnh nằm ở ba dòng dưới
                        cursor.execute("""
                            -- ◄ Backup CSDL `model` (rất nhỏ) vào tệp thử, không đụng CSDL lớn
                            BACKUP DATABASE [model]
                            TO DISK = ?  -- ◄ `TO DISK = ?` nhận đường dẫn bằng tham số
                            -- ◄ `COPY_ONLY` không làm đổi chuỗi backup thật; `INIT` ghi đè; `SKIP` bỏ qua kiểm tra hết hạn; `CHECKSUM` kiểm tra trang; `STATS = 1` báo tiến độ mỗi 1%
                            WITH COPY_ONLY, INIT, SKIP, CHECKSUM, STATS = 1;
                        """, (test_path,))
                        # ◄ BACKUP trả kết quả theo từng giai đoạn; phải đọc hết bằng `nextset()` thì lệnh mới chạy trọn vẹn
                        while cursor.nextset():     # Đọc hết các giai đoạn để lệnh chạy trọn vẹn
                            pass
                        log("[OK] Ghi file test thành công.")
                    except Exception as error:  # pylint: disable=broad-except
                        # ◄ BACKUP lỗi (sai đường dẫn, thiếu quyền) thì dừng và trả `ok=False`
                        log(f"[THẤT BẠI] BACKUP model: {error}")
                        return {"ok": False, "note": str(error)}  # ◄ Trả kết quả cho `finished`

                    # 4) Xoá file test nếu xp_cmdshell bật (không bắt buộc)
                    try:
                        # ◄ Thoát dấu `"` để ghép vào lệnh `del "..."`
                        escaped = test_path.replace('"', '""')
                        # ◄ `xp_cmdshell` chạy lệnh Windows `del` xóa tệp thử; thường bị tắt nên lỗi chỉ được bỏ qua
                        cursor.execute("EXEC master..xp_cmdshell ?", (f'del "{escaped}"',))
                        cursor.fetchall()
                        log("[OK] Đã xoá file test bằng xp_cmdshell.")
                    except Exception:  # pylint: disable=broad-except  # ◄ Mọi lỗi ở bước xóa đều bỏ qua
                        log("[CHÚ Ý] xp_cmdshell tắt/không xoá được — bạn có thể xoá tay file test nếu muốn.")

                    # ◄ Đến đây nghĩa là SQL Server ghi được vào thư mục
                    log("[KẾT LUẬN] SQL Server CÓ thể ghi vào thư mục.")
                    return {"ok": True, "note": test_name}  # ◄ Trả tên tệp thử làm ghi chú
                finally:  # ◄ Luôn đóng cursor
                    cursor.close()
```

**Ý nghĩa SQL.** `EXEC master..xp_dirtree ?, 1, 1;` liệt kê thư mục (độ sâu 1, có cả tệp). `BACKUP DATABASE [model] TO DISK = ? WITH COPY_ONLY, INIT, SKIP, CHECKSUM, STATS = 1;` thử ghi một bản backup thật. `EXEC master..xp_cmdshell ?` chạy lệnh shell (`del`) và chỉ thành công khi cấu hình `xp_cmdshell` đã bật. Nếu bước xóa không được, tệp `MODEL_PERM_<pid>_<giờ>.bak` vẫn nằm lại trong thư mục.

### Dòng 498–507 — Kết thúc kiểm tra thư mục

```python
        def finished(result: Dict[str, Any]):  # ◄ Chạy ở luồng giao diện sau khi `work` xong
            self.admin.emit_event({  # ◄ Phát sự kiện `TEST-WRITE` cho Dashboard
                "ts": _now_iso(), "db": "(model)", "type": "TEST-WRITE",
                # ◄ Trạng thái OK hoặc FAIL kèm ghi chú
                "status": "OK" if result["ok"] else "FAIL", "note": result["note"]
            })

        self.run_async(work, on_success=finished,  # ◄ Chạy nền, mở khóa nút khi xong
                       on_error=lambda error: self.txt.write(f"[LỖI] {error}"),
                       on_done=lambda: self.btn_run.configure(state="normal"),
                       name="FolderPermission")
```

**Tóm tắt luồng chạy**
- Nhấn "Kiểm tra" -> `_run()` kiểm tra dữ liệu và kết nối -> `run_async(work)`.
- `work` mở một connection, thử `xp_dirtree`, `BACKUP DATABASE [model]`, rồi cố xóa tệp thử.
- `finished()` phát sự kiện dashboard; nút được mở lại ở `on_done`.

**Lưu ý khi sửa phần này**
- Tệp do tài khoản dịch vụ SQL Server ghi, nên "thư mục tồn tại với người dùng Windows" chưa đủ; quyền ghi phải cấp cho tài khoản dịch vụ đó.
- Nếu đổi sang tên tệp khác, giữ phần mở rộng `.bak` để bước xóa vẫn hợp lý.

### Dòng 510–539 — `RetentionCleanupFrame`: giao diện nhập liệu (phần 1)

```python
# =====================================================================
# Module: Retention cleanup
# =====================================================================

# ◄ Module xóa tệp backup quá hạn trên máy đang chạy phần mềm (không phải máy chủ SQL từ xa)
class RetentionCleanupFrame(_AdminModule):
    """
    Xóa file backup quá hạn theo số ngày giữ lại (trên máy đang chạy phần mềm).
    - Có Dry-Run: liệt kê file sẽ xóa, KHÔNG xóa thật.
    - Pattern đuôi file: .bak, .dif, .trn (mặc định, có thể chỉnh).
    - Khi xóa thật luôn hỏi xác nhận lại kèm số tệp sẽ bị xóa.
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):  # ◄ Dựng module
        super().__init__(parent, admin)

        self.grid_rowconfigure(2, weight=1)  # ◄ Hàng 2 (hộp log) co giãn
        self.grid_columnconfigure(0, weight=1)  # ◄ Cột 0 co giãn

        # ◄ Tiêu đề
        ctk.CTkLabel(self, text="Retention cleanup", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )

        form = ctk.CTkFrame(self)  # ◄ Khung form
        form.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")  # ◄ Đặt ở hàng 1
        form.grid_columnconfigure(1, weight=1)  # ◄ Cột 1 (ô thư mục) co giãn

        # ◄ Nhãn thư mục gốc
        ctk.CTkLabel(form, text="Thư mục gốc:").grid(row=0, column=0, padx=(8, 6), pady=6, sticky="e")
        # ◄ Ô nhập thư mục gốc cần quét
        self.ent_base = ctk.CTkEntry(form, placeholder_text=r"VD: E:\SQL_Backup\ hoặc \\server\share\path\\", width=520)
        self.ent_base.grid(row=0, column=1, padx=(0, 6), pady=6, sticky="ew")
        # ◄ Nút chọn thư mục
        ctk.CTkButton(form, text="Chọn…", command=self._browse).grid(row=0, column=2, padx=6, pady=6)
```

### Dòng 541–560 — Giao diện nhập liệu (phần 2): ngày giữ lại, pattern, Dry-Run

```python
        # ◄ Nhãn số ngày giữ lại
        ctk.CTkLabel(form, text="Ngày giữ lại:").grid(row=0, column=3, padx=(12, 6), pady=6, sticky="e")
        self.ent_days = ctk.CTkEntry(form, width=80)  # ◄ Ô số ngày
        self.ent_days.insert(0, "14")  # ◄ Mặc định giữ 14 ngày
        self.ent_days.grid(row=0, column=4, padx=(0, 6), pady=6)

        # ◄ Nhãn pattern
        ctk.CTkLabel(form, text="Pattern:").grid(row=0, column=5, padx=(12, 6), pady=6, sticky="e")
        self.ent_patterns = ctk.CTkEntry(form, width=160)  # ◄ Ô các đuôi tệp, phân tách bằng dấu phẩy
        # ◄ Mặc định `.bak,.dif,.trn`: tệp full, differential, log
        self.ent_patterns.insert(0, ".bak,.dif,.trn")
        self.ent_patterns.grid(row=0, column=6, padx=(0, 6), pady=6)

        self.chk_dry = ctk.CTkCheckBox(form, text="Dry-Run (không xóa thật)")  # ◄ Hộp tick Dry-Run
        self.chk_dry.grid(row=0, column=7, padx=(12, 8), pady=6)
        self.chk_dry.select()  # ◄ Mặc định bật Dry-Run để lần chạy đầu không xóa thật

        # ◄ Nút "Thực thi" màu cam (cảnh báo thao tác nguy hiểm)
        self.btn_run = ctk.CTkButton(form, text="Thực thi", fg_color="#f59e0b", hover_color="#b45309",
                                     command=self._run)
        self.btn_run.grid(row=0, column=8, padx=(8, 8), pady=6)

        # ◄ Hộp log tối đa 5000 dòng (log liệt kê nhiều tệp)
        self.txt = LogBox(self, height=240, max_lines=5000)
        self.txt.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="nsew")
```

### Dòng 562–588 — `_browse()` và kiểm tra đầu vào của `_run()`

```python
    def _browse(self):  # ◄ Chọn thư mục gốc bằng hộp thoại
        path = filedialog.askdirectory(title="Chọn thư mục gốc", parent=self.winfo_toplevel())
        if path:
            self.ent_base.delete(0, "end")
            # ◄ Đổi `/` thành `\` và thêm dấu `\` cuối
            self.ent_base.insert(0, _normalize_directory(path.replace("/", "\\")))

    def _run(self):  # ◄ Chạy khi bấm "Thực thi"
        base = (self.ent_base.get() or "").strip()  # ◄ Thư mục gốc người dùng nhập
        if not base:  # ◄ Rỗng thì dừng
            self.show_warning("Thiếu thông tin", "Chọn thư mục gốc.")
            return
        if not os.path.isdir(base):  # ◄ Thư mục phải tồn tại trên máy này
            self.show_warning("Sai dữ liệu", f"Không tìm thấy thư mục:\n{base}")
            return
        try:  # ◄ Khối `try` để bắt giá trị không phải số nguyên
            days = int((self.ent_days.get() or "0").strip())  # ◄ Ô trống được coi là "0"
            if days < 0:  # ◄ Số ngày âm không hợp lệ
                raise ValueError  # ◄ Chủ động ném `ValueError` để dùng chung nhánh báo lỗi dưới
        except ValueError:  # ◄ Cả lỗi `int()` lẫn lỗi tự ném đều vào đây
            self.show_warning("Sai dữ liệu", "Số ngày giữ lại phải là số nguyên ≥ 0.")
            return
        # ◄ Chuẩn hóa các đuôi tệp (xem `normalize_extensions()` ở dòng 90); kết quả là tuple vì `str.endswith` chỉ nhận tuple
        patterns = normalize_extensions(self.ent_patterns.get())
        if not patterns:  # ◄ Không có đuôi nào, hoặc có một đuôi sai dạng, thì dừng
            self.show_warning("Sai dữ liệu", "Nhập ít nhất một đuôi tệp, ví dụ: .bak,.dif,.trn\n"
                              "(mỗi đuôi chỉ gồm chữ, số, dấu gạch; không nhận đường dẫn hay ký tự đại diện).")
            return
        dry_run = bool(self.chk_dry.get())  # ◄ `bool(...)`: ô tick trả 0 hoặc 1
```

### Dòng 590–608 — Chuẩn bị chạy và hàm `scan()` quét thư mục

```python
        self.txt.clear()  # ◄ Xóa log cũ
        # ◄ Ghi tham số của lần chạy (dài hơn 100 ký tự)
        self.txt.write(f"=== RETENTION: base={base}, keep_days={days}, patterns={list(patterns)}, dry_run={dry_run} ===")
        self.btn_run.configure(state="disabled")  # ◄ Khóa nút trong lúc quét
        log = self.txt.write  # ◄ Tên ngắn của `LogBox.write`
        # ◄ Mốc cắt: thời điểm hiện tại trừ số ngày x 86400 giây; tệp sửa lần cuối trước mốc này là quá hạn
        cutoff = time.time() - days * 86400

        def scan() -> List[str]:  # ◄ Hàm luồng nền, trả danh sách đường dẫn tệp quá hạn
            candidates: List[str] = []  # ◄ Danh sách ứng viên
            # ◄ `os.walk` duyệt đệ quy cả thư mục con; `_dirs` không dùng
            for root, _dirs, files in os.walk(base):
                for file_name in files:  # ◄ Từng tệp trong thư mục hiện tại
                    # ◄ Bỏ qua tệp không có đuôi khớp (so sánh chữ thường)
                    if not file_name.lower().endswith(patterns):
                        continue
                    path = os.path.join(root, file_name)  # ◄ Đường dẫn đầy đủ
                    try:  # ◄ Đọc thông tin tệp có thể lỗi (tệp bị xóa giữa chừng, thiếu quyền)
                        # ◄ `st_mtime` là thời điểm sửa cuối; nhỏ hơn mốc cắt tức là quá hạn
                        if os.stat(path).st_mtime < cutoff:
                            candidates.append(path)
                    except OSError as error:  # ◄ Tệp không đọc được thì ghi cảnh báo và bỏ qua
                        log(f"[CẢNH BÁO] Không đọc được: {path} → {error}")
            return candidates
```

### Dòng 610–630 — `scanned()`: kết quả quét, Dry-Run, xác nhận

```python
        def scanned(candidates: List[str]):  # ◄ Chạy ở luồng giao diện sau khi quét xong
            if dry_run:  # ◄ Dry-Run: chỉ liệt kê
                self.txt.write("• DRY-RUN: Sẽ xóa các file sau:")
                # ◄ Ghép các đường dẫn thành nhiều dòng; không có tệp thì ghi "(không có tệp nào)"
                self.txt.write("\n".join("  - " + path for path in candidates) or "  (không có tệp nào)")
                self.txt.write(f"Tổng {len(candidates)} file.")
                self.btn_run.configure(state="normal")  # ◄ Mở khóa nút vì nhánh này kết thúc ở đây
                return
            if not candidates:  # ◄ Xóa thật nhưng không có gì để xóa
                self.txt.write("Không có tệp nào quá hạn.")
                self.btn_run.configure(state="normal")
                return
            # ◄ Xóa không hoàn tác được nên hỏi lại, nêu rõ số tệp, số ngày và thư mục
            # Xóa thật là thao tác không hoàn tác được -> hỏi lại kèm số lượng cụ thể
            # ◄ `ask_ok_cancel` hiện hộp thoại OK/Hủy (chạy ở luồng giao diện nên hợp lệ)
            if not self.ask_ok_cancel(
                    "Xác nhận xóa",
                    f"Sẽ XÓA VĨNH VIỄN {len(candidates)} tệp backup cũ hơn {days} ngày trong:\n{base}\n\nTiếp tục?"):
                self.txt.write("Đã hủy, không xóa tệp nào.")
                self.btn_run.configure(state="normal")
                return
            # ◄ Xác nhận rồi thì xóa ở luồng nền để không đơ giao diện
            self.run_async(lambda: delete(candidates), on_success=deleted, on_error=failed,
                           on_done=lambda: self.btn_run.configure(state="normal"),
                           name="RetentionDelete")
```

### Dòng 632–655 — `delete()`, `deleted()`, `failed()` và khởi động quét

```python
        def delete(candidates: List[str]) -> Tuple[int, int]:  # ◄ Hàm luồng nền xóa từng tệp
            removed = 0  # ◄ Bộ đếm tệp đã xóa
            for path in candidates:  # ◄ Từng ứng viên
                try:
                    os.remove(path)  # ◄ `os.remove` xóa vĩnh viễn (không qua Thùng rác)
                    removed += 1  # ◄ Chỉ đếm khi xóa thành công
                    log("[OK] Xóa: " + path)
                except OSError as error:  # ◄ Tệp đang bị khóa hoặc thiếu quyền thì ghi lỗi và đi tiếp
                    log(f"[LỖI] Không xóa được {path} → {error}")
            return removed, len(candidates)  # ◄ Trả (số đã xóa, tổng số ứng viên)

        def deleted(result: Tuple[int, int]):  # ◄ Callback thành công, luồng giao diện
            removed, total = result  # ◄ Giải nén kết quả
            self.txt.write(f"Hoàn tất. Đã xóa {removed}/{total} file.")
            self.admin.emit_event({  # ◄ Phát sự kiện `CLEANUP` cho Dashboard
                "ts": _now_iso(), "db": "(retention)", "type": "CLEANUP", "status": "OK",
                "note": f"deleted={removed}"
            })

        def failed(error: BaseException):  # ◄ Callback lỗi cho cả hai pha quét và xóa
            self.txt.write(f"[LỖI] {error}")
            self.btn_run.configure(state="normal")  # ◄ Mở khóa nút

        # ◄ Khởi động pha quét; chỉ có `on_success`, `on_error` vì mở khóa nút được làm ở từng nhánh trong `scanned`
        self.run_async(scan, on_success=scanned, on_error=failed, name="RetentionScan")
```

**Tóm tắt luồng chạy**
- `_run()` kiểm tra thư mục, số ngày, đuôi tệp -> `run_async(scan)` quét bằng `os.walk`.
- `scanned()`: Dry-Run thì chỉ in danh sách; xóa thật thì hỏi xác nhận, rồi `run_async(delete)`.
- `deleted()` ghi tổng kết và phát sự kiện; nút "Thực thi" được mở lại ở từng nhánh.

**Lưu ý khi sửa phần này**
- So khớp đuôi bằng `endswith(patterns)`: người dùng gõ `bak` (không có dấu chấm) sẽ khớp mọi tệp kết thúc bằng chữ "bak". Nên nhắc người dùng gõ có dấu chấm, hoặc tự thêm dấu chấm khi thiếu.
- Số ngày 0 nghĩa là xóa mọi tệp khớp đuôi có thời gian sửa nhỏ hơn "bây giờ". Dry-Run đang bật mặc định là lớp bảo vệ chính.

### Dòng 658–694 — `OrphanUsersFrame`: giao diện

```python
# =====================================================================
# Module: Orphan Users
# =====================================================================

class OrphanUsersFrame(_AdminModule):  # ◄ Module dò orphan users
    """
    Dò user mồ côi (db user không map được login).
    - Liệt kê theo DB user.
    - Sinh script gợi ý ALTER USER ... WITH LOGIN ... (không tự thực thi).
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):  # ◄ Dựng module
        super().__init__(parent, admin)
        # ◄ Danh sách (tên CSDL, tên user) vừa quét, dùng cho "Sinh Script gợi ý"
        self._rows: List[Tuple[str, str]] = []  # (db, user)

        self.grid_rowconfigure(2, weight=1)  # ◄ Hàng 2 (bảng) co giãn
        self.grid_columnconfigure(0, weight=1)  # ◄ Cột 0 co giãn

        ctk.CTkLabel(self, text="Orphan Users", font=ctk.CTkFont(size=16, weight="bold")).grid(  # ◄ Tiêu đề
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )

        tool = ctk.CTkFrame(self)  # ◄ Thanh công cụ
        tool.grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 6), sticky="ew")  # ◄ Đặt hàng 1
        self.btn_scan = ctk.CTkButton(tool, text="↻ Quét orphan users", command=self._scan)  # ◄ Nút quét
        self.btn_scan.grid(row=0, column=0, padx=6, pady=6)
        # ◄ Nút sinh script gợi ý; dòng này dài hơn 100 ký tự
        ctk.CTkButton(tool, text="Sinh Script gợi ý", command=self._gen_script).grid(row=0, column=1, padx=6, pady=6)

        self.tree, scrollbar = create_table(self, [  # ◄ Bảng hai cột: CSDL và user
            ("db", "Database", 200, "w"),
            ("user", "DB User", 240, "w"),
        ], selectmode="extended")
        self.tree.grid(row=2, column=0, padx=(12, 0), pady=(0, 8), sticky="nsew")  # ◄ Đặt bảng
        scrollbar.grid(row=2, column=1, sticky="ns", pady=(0, 8), padx=(0, 12))  # ◄ Thanh cuộn

        self.txt = LogBox(self, height=200)  # ◄ Hộp log
        self.txt.grid(row=3, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="nsew")
```

### Dòng 696–717 — `_scan()`: quét từng CSDL người dùng

```python
    def _scan(self):  # ◄ Chạy khi bấm "Quét"
        if not self.require_connection():  # ◄ Cần kết nối
            return
        # Xoá kết quả cũ
        replace_rows(self.tree, [])  # ◄ Xóa bảng cũ
        self.txt.clear()  # ◄ Xóa log cũ
        self._rows = []  # ◄ Làm rỗng danh sách đã quét
        self.txt.write("Đang quét orphan users trên tất cả DB user ...")
        self.btn_scan.configure(state="disabled")  # ◄ Khóa nút
        log = self.txt.write  # ◄ Tên ngắn của `LogBox.write`

        def work() -> List[Tuple[str, str]]:  # ◄ Hàm luồng nền
            found: List[Tuple[str, str]] = []  # ◄ Danh sách kết quả
            # ◄ Lấy tên các CSDL người dùng từ `_USER_DATABASES_SQL`
            databases = [row[0] for row in self.sql.query(_USER_DATABASES_SQL)]
            for database in databases:  # ◄ Duyệt từng CSDL
                try:
                    # ◄ `database=database` mở connection trực tiếp vào CSDL đó thay vì ghép `USE [tên]` vào câu lệnh
                    # Mở connection thẳng vào CSDL đó thay cho câu lệnh USE ghép chuỗi
                    # ◄ Mỗi hàng là một bộ một phần tử nên giải nén `(user_name,)`
                    for (user_name,) in self.sql.query(_ORPHAN_USERS_SQL, database=database):
                        found.append((database, user_name))
                # ◄ Một CSDL lỗi (offline, thiếu quyền) chỉ ghi log và quét tiếp CSDL khác
                except Exception as error:  # pylint: disable=broad-except
                    log(f"[LỖI] {database}: {error}")
            return found  # ◄ Trả danh sách
```

### Dòng 719–746 — `_scan()` kết thúc và `_gen_script()`

```python
        def finished(found: List[Tuple[str, str]]):  # ◄ Chạy ở luồng giao diện sau khi quét xong
            self._rows = found  # ◄ Lưu kết quả
            replace_rows(self.tree, found)  # ◄ Đổ vào bảng
            self.txt.write(f"Hoàn tất. Tìm thấy {len(found)} orphan user.")
            self.admin.emit_event({  # ◄ Phát sự kiện `SCAN`
                "ts": _now_iso(), "db": "(orphan-scan)", "type": "SCAN", "status": "OK",
                "note": f"found={len(found)}"
            })

        self.run_async(work, on_success=finished,  # ◄ Chạy nền, mở khóa nút khi xong
                       on_error=lambda error: self.txt.write(f"[LỖI] {error}"),
                       on_done=lambda: self.btn_scan.configure(state="normal"),
                       name="OrphanScan")

    def _gen_script(self):  # ◄ Sinh script gợi ý
        if not self._rows:  # ◄ Chưa quét thì báo
            self.show_info("Trống", "Chưa có orphan để sinh script.")
            return
        self.txt.write("===== GỢI Ý SCRIPT =====")  # ◄ Tiêu đề
        # ◄ Dòng comment SQL hướng dẫn thay `[server_login]`
        self.txt.write("-- Thay [server_login] thành login phù hợp rồi chạy trên SSMS")
        for database, user_name in self._rows:  # ◄ Mỗi orphan một dòng lệnh
            # ◄ `USE [db]` đổi CSDL; tên được bọc `[]` bằng `quote_identifier`
            self.txt.write(f"USE {quote_identifier(database)}; "
                           # ◄ `ALTER USER ... WITH LOGIN` gắn lại user vào một login cấp máy chủ (tên login do người dùng thay vào)
                           f"ALTER USER {quote_identifier(user_name)} WITH LOGIN = [server_login];")
        self.txt.write("========================")
        self.admin.emit_event({  # ◄ Phát sự kiện `SCRIPT`
            "ts": _now_iso(), "db": "(orphan)", "type": "SCRIPT", "status": "OK",
            "note": f"{len(self._rows)} users"
        })
```

**Ý nghĩa SQL.** Mỗi dòng sinh ra có dạng `USE [MyDb]; ALTER USER [app_user] WITH LOGIN = [server_login];`. Câu `ALTER USER ... WITH LOGIN` gán lại SID của user trong CSDL cho login cấp máy chủ đã có, để user hết "mồ côi". Phần mềm không tự chạy script này: người dùng sửa `[server_login]` rồi chạy trong SSMS.

**Tóm tắt luồng chạy**
- `_scan()` -> luồng nền lấy danh sách CSDL rồi, với mỗi CSDL, mở connection vào đó và chạy `_ORPHAN_USERS_SQL`.
- `finished()` đổ kết quả vào bảng, phát sự kiện. `_gen_script()` chỉ in text từ `self._rows`.

**Lưu ý khi sửa phần này**
- Không chạy bất kỳ `ALTER USER` nào từ phần mềm khi chưa có bước người dùng chọn login; các tên được bọc `[]` nhưng `[server_login]` là chỗ giữ chỗ.
- Danh sách CSDL gồm cả CSDL đang offline/restoring; mỗi CSDL lỗi chỉ ghi log.

### Dòng 749–774 — `CheckDBFrame`: giao diện (phần 1)

```python
# =====================================================================
# Module: DBCC CHECKDB
# =====================================================================

class CheckDBFrame(_AdminModule):  # ◄ Module chạy DBCC CHECKDB
    """
    DBCC CHECKDB: chọn DB + chế độ QUICK (PHYSICAL_ONLY) hoặc FULL.
    - Chạy nền, log tóm tắt; không khoá UI.
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):  # ◄ Dựng module
        super().__init__(parent, admin)

        self.grid_rowconfigure(3, weight=1)  # ◄ Hàng 3 (hộp log) co giãn
        self.grid_columnconfigure(0, weight=1)  # ◄ Cột 0 co giãn

        ctk.CTkLabel(self, text="DBCC CHECKDB", font=ctk.CTkFont(size=16, weight="bold")).grid(  # ◄ Tiêu đề
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )

        form = ctk.CTkFrame(self)  # ◄ Khung form
        form.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")  # ◄ Đặt hàng 1

        # ◄ Nhãn Database
        ctk.CTkLabel(form, text="Database:").grid(row=0, column=0, padx=(8, 6), pady=6, sticky="e")
        # ◄ Hộp chọn CSDL, ban đầu chỉ có một giá trị rỗng, được nạp ở `_load_dbs`
        self.cmb_db = ctk.CTkComboBox(form, values=[""], width=220, state="readonly")
        self.cmb_db.grid(row=0, column=1, padx=(0, 12), pady=6)  # ◄ Đặt
```

### Dòng 776–797 — Giao diện (phần 2) và `on_show()`

```python
        # ◄ Nhãn chế độ
        ctk.CTkLabel(form, text="Chế độ:").grid(row=0, column=2, padx=(8, 6), pady=6, sticky="e")
        # ◄ Hai chế độ: nhanh chỉ kiểm tra vật lý, hoặc đầy đủ
        self.cmb_mode = ctk.CTkComboBox(form, values=["QUICK (PHYSICAL_ONLY)", "FULL"], width=220,
                                        state="readonly")
        self.cmb_mode.set("QUICK (PHYSICAL_ONLY)")  # ◄ Mặc định QUICK
        self.cmb_mode.grid(row=0, column=3, padx=(0, 12), pady=6)

        # ◄ Nút nạp danh sách DB
        self.btn_load = ctk.CTkButton(form, text="↻ Nạp DB", command=self._load_dbs)
        self.btn_load.grid(row=0, column=4, padx=6, pady=6)
        # ◄ Nút thực thi
        self.btn_run = ctk.CTkButton(form, text="Thực thi", fg_color="#22c55e", hover_color="#16a34a",
                                     command=self._run)
        self.btn_run.grid(row=0, column=5, padx=6, pady=6)

        self.txt = LogBox(self, height=260)  # ◄ Hộp log cao 260 điểm ảnh
        self.txt.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="nsew")

    def on_show(self):  # ◄ Gọi từ `DatabaseAdminFrame._show_module`
        """Nạp danh sách DB ở lần hiển thị đầu tiên (không bật hộp thoại nếu chưa kết nối)."""
        if self._needs_reload:  # ◄ Chỉ nạp ở lần hiển thị đầu hoặc sau khi đổi kết nối
            if self.sql.is_configured:  # ◄ Có kết nối thì nạp danh sách DB
                self._load_dbs()
            else:
                # ◄ Chưa kết nối thì hiện lời nhắc trong log, không bật hộp thoại
                self.txt.set_text(NOT_CONNECTED_MESSAGE)
```

### Dòng 799–815 — `_load_dbs()`: nạp danh sách DB vào hộp chọn

```python
    def _load_dbs(self):  # ◄ Chạy khi mở module hoặc bấm "Nạp DB"
        if not self.require_connection():  # ◄ Cần kết nối
            return
        self._needs_reload = False  # ◄ Đã nạp
        self.btn_load.configure(state="disabled")  # ◄ Khóa nút

        def loaded(names: List[str]):  # ◄ Callback ở luồng giao diện
            values = names or [""]  # ◄ Danh sách rỗng thì dùng `[""]` để hộp chọn không lỗi
            current = self.cmb_db.get()  # ◄ Giữ lựa chọn hiện tại nếu còn
            self.cmb_db.configure(values=values)  # ◄ Cập nhật danh sách giá trị
            # ◄ Giữ DB đang chọn nếu còn tồn tại, nếu không thì chọn mục đầu
            self.cmb_db.set(current if current in values else values[0])

        # ◄ Lambda chạy ở luồng nền: lấy cột đầu của mỗi hàng
        self.run_async(lambda: [row[0] for row in self.sql.query(_USER_DATABASES_SQL)],
                       on_success=loaded,
                       # ◄ Lỗi thì hiện hộp thoại
                       on_error=lambda error: self.show_error("Lỗi", str(error)),
                       on_done=lambda: self.btn_load.configure(state="normal"),
                       name="CheckDbList")
```

### Dòng 817–834 — `_run()`: kiểm tra đầu vào và dựng câu DBCC

```python
    def _run(self):  # ◄ Chạy khi bấm "Thực thi"
        if not self.require_connection():  # ◄ Cần kết nối
            return
        database = self.cmb_db.get().strip()  # ◄ DB đã chọn
        if not database:  # ◄ Rỗng thì cảnh báo
            self.show_warning("Thiếu thông tin", "Chọn database.")
            return
        # ◄ QUICK nếu chữ "quick" xuất hiện trong chế độ đã chọn
        is_quick = "quick" in self.cmb_mode.get().lower()

        self.txt.clear()  # ◄ Xóa log
        # ◄ Ghi tiêu đề (dòng dài)
        self.txt.write(f"=== DBCC CHECKDB ON [{database}] mode={'PHYSICAL_ONLY' if is_quick else 'FULL'} ===")
        self.txt.write("Đang kiểm tra, có thể mất nhiều phút với CSDL lớn ...")  # ◄ Báo có thể lâu
        self.btn_run.configure(state="disabled")  # ◄ Khóa nút

        # ◄ Câu lệnh DBCC; `quote_literal` bọc tên DB thành `N'...'` an toàn
        sql = f"DBCC CHECKDB ({quote_literal(database)}) WITH NO_INFOMSGS"
        if is_quick:  # ◄ Chế độ nhanh
            sql += ", PHYSICAL_ONLY"  # ◄ Thêm `PHYSICAL_ONLY`
        sql += ";"  # ◄ Kết thúc câu lệnh
```

**Ý nghĩa SQL.** `DBCC CHECKDB (N'MyDb') WITH NO_INFOMSGS, PHYSICAL_ONLY;` kiểm tra tính toàn vẹn CSDL. `NO_INFOMSGS` bỏ các thông báo thông tin, chỉ giữ lỗi thật. `PHYSICAL_ONLY` chỉ kiểm tra cấu trúc vật lý của trang nên nhanh và nhẹ hơn; không có tùy chọn này là kiểm tra đầy đủ, có thể rất lâu với CSDL lớn.

### Dòng 836–850 — Callback và chạy nền `CHECKDB`

```python
        def finished(_result):  # ◄ Callback thành công
            self.txt.write("[OK] DBCC CHECKDB hoàn tất (NO_INFOMSGS).")  # ◄ Ghi kết quả
            # ◄ Phát sự kiện `CHECKDB` trạng thái OK
            self.admin.emit_event({"ts": _now_iso(), "db": database, "type": "CHECKDB",
                                   "status": "OK", "note": "NO_INFOMSGS"})

        def failed(error: BaseException):  # ◄ Callback lỗi
            self.txt.write(f"[LỖI] {error}")  # ◄ Ghi lỗi
            # ◄ Phát sự kiện trạng thái FAIL kèm thông báo lỗi
            self.admin.emit_event({"ts": _now_iso(), "db": database, "type": "CHECKDB",
                                   "status": "FAIL", "note": str(error)})

        # query_timeout=0: không giới hạn thời gian vì CHECKDB có thể chạy rất lâu
        # ◄ Chạy nền; `query_timeout=0` là không giới hạn thời gian
        self.run_async(lambda: self.sql.execute(sql, query_timeout=0),
                       on_success=finished, on_error=failed,
                       on_done=lambda: self.btn_run.configure(state="normal"),
                       name="CheckDb")  # ◄ Tên luồng
```

**Tóm tắt luồng chạy**
- Mở module -> `on_show()` -> `_load_dbs()` nạp danh sách DB (luồng nền).
- Bấm "Thực thi" -> `_run()` dựng câu DBCC -> `run_async` gọi `self.sql.execute(sql, query_timeout=0)`.
- `finished()` hoặc `failed()` ghi log và phát sự kiện dashboard; nút được mở ở `on_done`.

**Lưu ý khi sửa phần này**
- DBCC CHECKDB nặng và có thể chạy hàng giờ; không đặt timeout cứng mà không báo người dùng.
- Mọi callback đã nhận kết quả từ luồng nền đều chạy ở luồng giao diện; không tạo widget ở trong hàm chạy nền.
