# Trang backup: mục Khôi phục

Mục "Restore" của trang Cơ sở dữ liệu giúp khôi phục CSDL SQL Server về một thời điểm: đọc lịch sử backup trong `msdb`, tính chuỗi FULL -> DIFF -> LOG tới thời điểm `STOPAT`, tiền kiểm tra chuỗi bằng `RESTORE HEADERONLY`, rồi sinh script cho SSMS hoặc chạy luôn sau khi người dùng xác nhận.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/backup_page/restore_frame.py`](../../src/gui/backup_page/restore_frame.py) | 760 | Khung "Restore": nạp mốc backup, tính chuỗi, sinh và chạy script RESTORE |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/backup_page/restore_frame.py`

**Vai trò.** Định nghĩa `RestoreFrame`, một `BackupFrame` (`src/gui/backup_page/base.py`) được `DatabasePage` (`src/gui/database_window.py`, từ điển `_PAGE_CLASSES`, khóa `"Restore"`) tạo khi người dùng mở mục này lần đầu. Danh sách CSDL lấy từ `self.owner.selected_databases`; truy vấn dùng `self.sql` (`SqlServerSession` trong `src/services/sql_server_session.py`); mọi việc nặng chạy qua `run_async` của `BasePage` (`src/gui/base_page.py`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `_TIMELINE_SQL`, `_MEDIA_FILES_SQL`, `_BACKUP_FILES_SQL` | 22–53 | Ba câu SQL đọc `msdb` |
| `RestoreFrame.__init__` | 76–171 | Dựng giao diện |
| Hàm log `_log`... `_clear_log` | 175–196 | Ghi nhật ký vào ô trạng thái |
| Vòng đời, đổi CSDL | 200–232 | `on_show`, `_on_change_db`... |
| `load_timeline`, `_clear_timeline` | 236–276 | Nạp lịch sử backup ở luồng nền |
| `_parse_stopat`, `check_stopat` | 280–309 | Đọc và kiểm tra thời điểm khôi phục |
| `_compute_restore_chain` | 313–375 | Chọn FULL, DIFF, LOG |
| `_from_disk_clause`, `_norm_guid`, `_extract_header_info` | 379–434 | Tệp backup và `RESTORE HEADERONLY` |
| `_preflight_validate_chain` | 436–500 | Tiền kiểm tra fork/LSN |
| `_build_move_clause`, `_build_script` | 502–591 | Mệnh đề MOVE và script RESTORE |
| `_prepare_restore`, `_do_restore` | 593–703 | Chuẩn bị và điều phối |
| `_set_actions_state`, `_confirm_and_execute` | 705–760 | Xác nhận và thực thi |

### Dòng 1–20 — Docstring đầu tệp, import và logger

```python
"""
Mục "Restore": khôi phục CSDL SQL Server về một thời điểm.

- Mọi truy vấn (đọc lịch sử msdb, RESTORE HEADERONLY cho từng bản backup, tiền kiểm tra chuỗi LSN)
  chạy trong luồng nền trên MỘT connection -> giao diện không còn đứng hình khi chuỗi có nhiều bản LOG.
- Hỏi xác nhận trước khi thực thi vì RESTORE ghi đè dữ liệu và ngắt mọi kết nối tới CSDL đích.
"""
import logging    # ◄ ghi log vào tệp log của phần mềm
import os    # ◄ os.path.exists: kiểm tra tệp backup có thấy được từ máy này không; os.path.join: nối đường dẫn
import re    # ◄ re: biểu thức chính quy, dùng nhận biết đường dẫn ổ đĩa kiểu C:\
from datetime import datetime    # ◄ datetime: kiểu thời gian, dùng cho STOPAT và so sánh mốc backup
from typing import Any, Dict, List, Optional, Tuple    # ◄ các kiểu dùng cho gợi ý kiểu (không ảnh hưởng lúc chạy)

import customtkinter as ctk    # ◄ thư viện giao diện CustomTkinter

# ◄ lớp cơ sở của mọi khung con trang Cơ sở dữ liệu (cung cấp self.sql, self.owner, require_connection)
from gui.backup_page.base import BackupFrame
# ◄ LogBox (hộp nhật ký chỉ đọc), create_table (dựng bảng), replace_rows (thay toàn bộ dòng bảng)
from gui.widgets import LogBox, create_table, replace_rows
# ◄ drain_result_sets: đọc hết result set của lệnh; quote_identifier: bọc tên đối tượng trong [ ]
from services.sql_server_session import drain_result_sets, quote_identifier

logger = logging.getLogger(__name__)    # ◄ logger riêng của tệp này
```

Docstring ghi hai nguyên tắc: mọi truy vấn chạy ở luồng nền (giao diện không đứng khi chuỗi có nhiều bản LOG) và luôn hỏi xác nhận trước khi chạy vì `RESTORE` ghi đè dữ liệu và ngắt mọi kết nối tới CSDL đích. `DatabasePage` (`src/gui/database_window.py`) tạo `RestoreFrame` khi người dùng mở mục "Restore" lần đầu.

### Dòng 22–53 — Các câu SQL đọc lịch sử backup và nhãn loại backup

```python
_TIMELINE_SQL = r"""    # ◄ chuỗi nhiều dòng thô (raw) giữ nguyên dấu gạch ngược; dấu ? là chỗ truyền tham số (chống chèn SQL)
    SELECT    # ◄ SELECT các cột của bảng msdb.dbo.backupset: mỗi dòng là một lần sao lưu
        bs.backup_set_id,
        bs.media_set_id,
        bs.database_name,
        bs.type,                -- D=Full, I=Diff, L=Log    # ◄ bs.type: D = FULL, I = DIFF, L = LOG
        bs.is_copy_only,    # ◄ is_copy_only = 1 là bản sao lưu riêng, KHÔNG làm gốc cho DIFF
        # ◄ CONVERT(..., 121): ép thời gian ra chuỗi ISO 'YYYY-MM-DD HH:MM:SS.mmm' để Python đọc bằng fromisoformat
        CONVERT(nvarchar(23), bs.backup_start_date, 121) as start_121,
        CONVERT(nvarchar(23), bs.backup_finish_date, 121) as finish_121,
        # ◄ first_lsn/last_lsn: số thứ tự log đầu và cuối; differential_base_lsn: gốc FULL của bản DIFF
        bs.first_lsn, bs.last_lsn, bs.differential_base_lsn
    FROM msdb.dbo.backupset bs
    WHERE bs.database_name = ?    # ◄ chỉ lấy backup của CSDL nguồn (tham số ? thứ nhất)
      AND bs.backup_start_date IS NOT NULL    # ◄ bỏ bản ghi dở dang chưa có thời điểm bắt đầu/kết thúc
      AND bs.backup_finish_date IS NOT NULL
    ORDER BY bs.backup_finish_date ASC    # ◄ cũ nhất trước, để dựng chuỗi theo thứ tự thời gian
"""

_MEDIA_FILES_SQL = """    # ◄ câu thứ hai: các tệp vật lý của một bộ phương tiện (media set); một backup có thể chia nhiều tệp
    SELECT physical_device_name, family_sequence_number
    FROM msdb.dbo.backupmediafamily
    WHERE media_set_id = ?
    ORDER BY family_sequence_number
"""

_BACKUP_FILES_SQL = """    # ◄ câu thứ ba: các tệp dữ liệu/log bên trong một bản backup (dùng khi MOVE sang thư mục mới)
    SELECT logical_name, file_type, file_number, physical_name
    FROM msdb.dbo.backupfile bf
    WHERE bf.backup_set_id = ?
    ORDER BY file_type, file_number
"""

_KIND_LABELS = {"D": "FULL", "I": "DIFF", "L": "LOG"}    # ◄ ánh xạ mã loại trong msdb sang chữ hiển thị
```

### Dòng 56–74 — `_parse_moment` và đầu lớp `RestoreFrame`

```python
def _parse_moment(text: str) -> datetime:    # ◄ đổi chuỗi dạng 121 sang datetime
    """Đổi chuỗi thời gian kiểu 121 của SQL Server (YYYY-MM-DD HH:MM:SS.mmm) sang datetime."""
    return datetime.fromisoformat(text)    # ◄ fromisoformat chấp nhận 'YYYY-MM-DD HH:MM:SS.mmm' (Python 3.11 trở lên)


class RestoreFrame(BackupFrame):    # ◄ khung khôi phục
    """
    Khung khôi phục SQL Server:
      - Đọc lịch sử backup từ msdb (FULL/DIFF/LOG)
      - Tính chain đến STOPAT
      - Tiền kiểm tra RecoveryForkID (normalize) + LSN chain (fallback)
      - Sinh script RESTORE (FULL -> DIFF -> LOG -> STOPAT/RECOVERY)
      - Thực thi bằng autocommit + Database=master (tránh lỗi 226)
    """

    # --- cấu hình chung ---
    # ◄ thời gian chờ tối đa cho truy vấn msdb và RESTORE HEADERONLY (giây)
    DEFAULT_QUERY_TIMEOUT = 30   # giây: cho truy vấn msdb, RESTORE HEADERONLY
    DEFAULT_EXEC_TIMEOUT = 0     # giây: 0 = không giới hạn, cho RESTORE dài    # ◄ 0 = không giới hạn, vì RESTORE thật có thể chạy hàng giờ
    LOG_TS_FORMAT = "%H:%M:%S"    # ◄ định dạng giờ trong dòng log
```

Quy trình tổng quát của lớp: (1) nạp lịch sử từ msdb, (2) tính chuỗi FULL -> DIFF -> LOG tới STOPAT, (3) tiền kiểm tra bằng `RESTORE HEADERONLY`, (4) sinh script, (5) chạy sau khi người dùng xác nhận. Docstring ở dòng 68 nói thực thi bằng autocommit và `Database=master` để tránh lỗi 226: `ALTER DATABASE` không được chạy trong giao dịch nhiều câu lệnh (xem `failed()` trong `_confirm_and_execute`).

### Dòng 76–103 — `__init__` phần 1: trạng thái, ô chọn CSDL nguồn

```python
    def __init__(self, parent, owner_page):    # ◄ tạo khung; parent: vùng nội dung; owner_page: DatabasePage
        super().__init__(parent, owner_page)    # ◄ lớp cha lưu self.owner và kết nối self.sql

        # state
        self.current_db: Optional[str] = None    # ◄ CSDL nguồn đang chọn (None nếu chưa có)
        self.timeline_rows: List[Any] = []  # list các bản ghi backupset đã nạp từ msdb    # ◄ các dòng backupset đã nạp từ msdb
        # ◄ số thứ tự lượt nạp; kết quả của lượt cũ bị bỏ khi đổi CSDL
        self._timeline_token = 0            # bỏ qua kết quả nạp của CSDL cũ khi người dùng đổi CSDL

        # layout
        self.grid_rowconfigure(6, weight=1)    # ◄ hàng 6 (ô trạng thái) giãn dọc theo cửa sổ
        self.grid_columnconfigure(0, weight=1)    # ◄ cột 0 giãn ngang

        # ◄ tiêu đề của mục; dấu \ cuối dòng nối với .grid ở dòng dưới
        ctk.CTkLabel(self, text="Khôi phục dữ liệu (RESTORE)", font=ctk.CTkFont(size=16, weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        # chọn DB
        top = ctk.CTkFrame(self)    # ◄ khung chọn CSDL, trải 2 cột
        top.grid(row=1, column=0, columnspan=2, padx=12, pady=6, sticky="ew")
        top.grid_columnconfigure(3, weight=1)    # ◄ cột 3 giãn để chiếm chỗ trống

        ctk.CTkLabel(top, text="CSDL nguồn:").grid(row=0, column=0, padx=(4, 6), pady=6, sticky="e")
        all_dbs = sorted(self.owner.selected_databases)    # ◄ danh sách CSDL do người dùng chọn ở mục Databases, sắp xếp
        # ◄ ô chọn (kiêm gõ tay): danh sách rỗng thì dùng một chuỗi rỗng
        self.cbo_db = ctk.CTkComboBox(top, values=all_dbs or [""], width=240,
                                      # ◄ đổi lựa chọn thì gọi _on_change_db; _value là chữ vừa chọn, không dùng
                                      command=lambda _value: self._on_change_db())
        self.cbo_db.grid(row=0, column=1, padx=(0, 8), pady=6, sticky="w")
        self.cbo_db.set(all_dbs[0] if all_dbs else "")    # ◄ chọn sẵn CSDL đầu tiên
        # ◄ nút nạp lịch sử sao lưu từ msdb
        self.btn_load = ctk.CTkButton(top, text="Tải lịch sử sao lưu", command=self._on_load_clicked)
        self.btn_load.grid(row=0, column=2, padx=6, pady=6, sticky="w")
```

### Dòng 105–128 — `__init__` phần 2: DB đích, WITH REPLACE, MOVE

```python
        # mục tiêu khôi phục
        target = ctk.CTkFrame(self)    # ◄ khung 'mục tiêu khôi phục'
        target.grid(row=2, column=0, columnspan=2, padx=12, pady=6, sticky="ew")
        target.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(target, text="DB đích:").grid(row=0, column=0, padx=(4, 6), pady=6, sticky="e")
        # ◄ ô nhập tên CSDL đích; để trùng nguồn thì ghi đè
        self.ent_target_db = ctk.CTkEntry(target, width=260, placeholder_text="Để trùng DB nguồn nếu muốn ghi đè")
        self.ent_target_db.grid(row=0, column=1, padx=(0, 8), pady=6, sticky="w")

        self.var_overwrite = ctk.BooleanVar(value=True)    # ◄ biến Tk gắn với ô tích; mặc định tích WITH REPLACE
        # ◄ ô tích cho phép ghi đè CSDL cùng tên
        ctk.CTkCheckBox(target, text="WITH REPLACE (ghi đè nếu cùng tên)", variable=self.var_overwrite)\
            .grid(row=0, column=2, padx=6, pady=6, sticky="w")

        self.var_relocate = ctk.BooleanVar(value=False)    # ◄ mặc định không chuyển tệp sang thư mục khác
        # ◄ ô tích MOVE: chỉ cần khi khôi phục sang CSDL mới có đường dẫn tệp khác
        ctk.CTkCheckBox(target, text="MOVE file sang thư mục mới (khi restore sang DB mới)", variable=self.var_relocate)\
            .grid(row=1, column=1, padx=6, pady=6, sticky="w")

        ctk.CTkLabel(target, text="Data (.mdf/.ndf):").grid(row=1, column=2, padx=(6, 6), pady=6, sticky="e")
        # ◄ r"...": chuỗi thô, giữ dấu \ trong gợi ý đường dẫn
        self.ent_data_path = ctk.CTkEntry(target, width=240, placeholder_text=r"VD: D:\SQL_Data\\")
        self.ent_data_path.grid(row=1, column=3, padx=(0, 6), pady=6, sticky="w")

        ctk.CTkLabel(target, text="Log (.ldf):").grid(row=2, column=2, padx=(6, 6), pady=6, sticky="e")
        self.ent_log_path = ctk.CTkEntry(target, width=240, placeholder_text=r"VD: E:\SQL_Log\\")    # ◄ thư mục đặt tệp log (.ldf) khi MOVE
        self.ent_log_path.grid(row=2, column=3, padx=(0, 6), pady=6, sticky="w")
```

### Dòng 130–152 — `__init__` phần 3: STOPAT và bảng mốc (timeline)

```python
        # STOPAT
        stopat = ctk.CTkFrame(self)    # ◄ khung nhập thời điểm khôi phục
        stopat.grid(row=3, column=0, columnspan=2, padx=12, pady=6, sticky="ew")
        stopat.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(stopat, text="Thời điểm khôi phục (ISO 2025-09-18T08:06:00):")\
            .grid(row=0, column=0, padx=(4, 6), pady=6, sticky="e")
        # ◄ ô nhập STOPAT (ISO 8601: năm-tháng-ngàyTgiờ:phút:giây); trống = khôi phục tới bản mới nhất
        self.ent_stopat = ctk.CTkEntry(stopat, width=240,
                                       placeholder_text="VD: 2025-09-18T08:06:00 (để trống = mới nhất)")
        self.ent_stopat.grid(row=0, column=1, padx=(0, 6), pady=6, sticky="w")
        ctk.CTkButton(stopat, text="Kiểm tra STOPAT", command=self.check_stopat)\    # ◄ nút kiểm tra STOPAT có khả dụng không
            .grid(row=0, column=2, padx=6, pady=6, sticky="w")

        # Timeline
        self.tree, scrollbar = create_table(self, [    # ◄ bảng các bản sao lưu đã nạp: loại, bắt đầu, kết thúc, copy-only, media set
            ("kind", "LOẠI", 70, "w"),
            ("start", "START", 170, "w"),
            ("finish", "FINISH", 170, "w"),
            ("copy_only", "COPY_ONLY", 90, "w"),
            ("media_set_id", "MEDIA SET", 100, "w"),
        ], height=12)    # ◄ height=12: số dòng hiển thị
        self.tree.grid(row=4, column=0, padx=(12, 0), pady=(0, 8), sticky="nsew")    # ◄ đặt bảng ở hàng 4
        scrollbar.grid(row=4, column=1, sticky="ns", pady=(0, 8), padx=(0, 12))    # ◄ thanh cuộn dọc cạnh bảng
```

### Dòng 154–171 — `__init__` phần 4: nút hành động, ô trạng thái, giá trị ban đầu

```python
        # Hành động
        actions = ctk.CTkFrame(self)    # ◄ khung chứa hai nút
        actions.grid(row=5, column=0, columnspan=2, padx=12, pady=6, sticky="ew")
        self.btn_script = ctk.CTkButton(actions, text="🧩 Sinh script (SSMS)",    # ◄ nút sinh script để chạy thủ công trong SSMS
                                        command=lambda: self._do_restore(generate_only=True))    # ◄ lambda: gọi _do_restore chỉ sinh script
        self.btn_script.grid(row=0, column=0, padx=6, pady=6, sticky="w")
        self.btn_execute = ctk.CTkButton(actions, text="⚙️ Chạy luôn",    # ◄ nút chạy luôn lệnh RESTORE
                                         command=lambda: self._do_restore(generate_only=False))
        self.btn_execute.grid(row=0, column=1, padx=6, pady=6, sticky="w")

        # Status
        self.status = LogBox(self, height=150)    # ◄ ô nhật ký/trạng thái cao 150 điểm; mọi thông tin chạy ghi vào đây
        self.status.grid(row=6, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="nsew")
        # ◄ dòng hướng dẫn đầu tiên
        self._info("Chọn DB, nạp mốc từ msdb, nhập STOPAT hoặc chọn mốc trong bảng (chọn log/diff làm gợi ý).")

        self.current_db = self.cbo_db.get().strip() or None    # ◄ ghi nhớ CSDL nguồn đang chọn
        if self.current_db:
            self.ent_target_db.insert(0, self.current_db)    # ◄ điền sẵn tên CSDL đích = nguồn
```

Ô DB đích được tự điền bằng tên nguồn. Khi người dùng đổi CSDL nguồn (`_on_change_db`), ô này bị ghi đè lại bằng tên mới, nên mọi tên đích gõ tay trước đó mất.

### Dòng 173–196 — Hàm ghi log vào ô trạng thái

```python
    # ◄ chú thích gốc: các hàm này gọi được từ mọi luồng
    # ------------------------ Log helpers (gọi được từ mọi luồng) ------------------------

    def _log(self, s: str):    # ◄ ghi một dòng vào ô trạng thái
        self.status.write(s)    # ◄ LogBox.write tự chuyển về luồng giao diện nên an toàn khi gọi từ luồng nền

    def _log_line(self, level: str, msg: str):    # ◄ thêm giờ và biểu tượng theo mức
        ts = datetime.now().strftime(self.LOG_TS_FORMAT)    # ◄ giờ:phút:giây hiện tại
        # ◄ biểu tượng theo mức; mức lạ dùng dấu chấm
        prefix = {"INFO": "ℹ️", "WARN": "⚠️", "ERR": "✗", "OK": "✓", "DBG": "·"}.get(level.upper(), "·")
        self._log(f"[{ts}] {prefix} {msg}")    # ◄ dòng log hoàn chỉnh

    def _info(self, msg):    # ◄ các hàm viết tắt: INFO, WARN, ERR, OK
        self._log_line("INFO", msg)

    def _warn(self, msg):
        self._log_line("WARN", msg)

    def _err(self, msg):
        self._log_line("ERR", msg)

    def _ok(self, msg):
        self._log_line("OK", msg)

    def _clear_log(self):    # ◄ xóa toàn bộ ô trạng thái
        self.status.clear()
```

### Dòng 198–232 — Vòng đời và sự kiện

```python
    # ------------------------ Vòng đời / sự kiện ------------------------

    def on_show(self):    # ◄ DatabasePage gọi khi người dùng chuyển sang mục Restore
        """Mục Restore được mở: cập nhật danh sách CSDL và nạp lịch sử nếu chưa có."""
        self._refresh_database_choices()    # ◄ cập nhật danh sách CSDL (có thể đã đổi ở mục Databases)
        if self.current_db and self.sql.is_configured and not self.timeline_rows:    # ◄ có CSDL, đã kết nối, chưa có timeline thì nạp
            self.load_timeline()    # ◄ nạp lịch sử ở luồng nền

    def on_databases_changed(self):    # ◄ danh sách CSDL được chọn đã đổi
        self._refresh_database_choices()

    def on_connection_changed(self):    # ◄ người dùng kết nối lại (có thể máy chủ khác)
        """Đổi máy chủ: lịch sử đang hiển thị không còn đúng."""
        self._clear_timeline()    # ◄ xóa timeline cũ

    def _refresh_database_choices(self):    # ◄ nạp lại các lựa chọn trong ô chọn CSDL
        values = sorted(self.owner.selected_databases)    # ◄ danh sách đã sắp xếp
        self.cbo_db.configure(values=values or [""])    # ◄ ô chọn rỗng nhưng có CSDL thì chọn cái đầu
        if not self.cbo_db.get().strip() and values:
            self.cbo_db.set(values[0])    # ◄ chọn CSDL đầu
            self._on_change_db(load=False)    # ◄ load=False: chỉ đổi mà chưa nạp lịch sử

    def _on_change_db(self, load: bool = True):    # ◄ đổi CSDL nguồn
        self.current_db = self.cbo_db.get().strip() or None
        self._clear_timeline()    # ◄ bỏ timeline của CSDL cũ
        if self.current_db:
            self.ent_target_db.delete(0, "end")    # ◄ xóa ô DB đích
            self.ent_target_db.insert(0, self.current_db)    # ◄ điền lại bằng tên CSDL mới
            if load and self.sql.is_configured:    # ◄ đã kết nối thì tự nạp lịch sử
                self.load_timeline()

    def _on_load_clicked(self):    # ◄ người dùng bấm Tải lịch sử sao lưu
        # Người dùng có thể gõ tên CSDL trực tiếp vào ô chọn
        self.current_db = self.cbo_db.get().strip() or None    # ◄ người dùng có thể gõ trực tiếp tên CSDL vào ô chọn
        self.load_timeline(notify=True)    # ◄ notify=True: hiện hộp thoại nếu thiếu CSDL hoặc kết nối
```

### Dòng 234–276 — `load_timeline`, `_clear_timeline`: nạp lịch sử từ msdb

```python
    # ------------------------ Data (msdb) ------------------------

    def load_timeline(self, notify: bool = False):
        """Truy vấn msdb dựng timeline FULL/DIFF/LOG (cho DB hiện tại) trong luồng nền."""    # ◄ truy vấn msdb dựng timeline
        self._clear_timeline()    # ◄ xóa timeline cũ trước khi nạp
        database = self.current_db    # ◄ CSDL cần nạp
        if not database:    # ◄ chưa chọn CSDL
            if notify:    # ◄ chỉ hộp thoại khi người dùng tự bấm
                self.show_warning("Chưa chọn DB", "Hãy chọn CSDL nguồn.")
            return
        if not self.require_connection(notify=notify):    # ◄ chưa kết nối thì dừng
            return

        self._timeline_token += 1    # ◄ tăng số thứ tự lượt nạp
        token = self._timeline_token    # ◄ nhớ số của lượt này
        self.btn_load.configure(state="disabled")    # ◄ khóa nút để khỏi bấm chồng

        def loaded(rows: List[Any]):    # ◄ callback thành công (luồng giao diện)
            if token != self._timeline_token:    # ◄ người dùng đã đổi CSDL trong lúc chờ: bỏ kết quả
                return
            self.timeline_rows = rows    # ◄ lưu các dòng
            replace_rows(self.tree, [    # ◄ điền bảng bằng replace_rows
                (_KIND_LABELS.get(row.type, row.type), row.start_121, row.finish_121,    # ◄ chữ loại FULL/DIFF/LOG; mã lạ giữ nguyên
                 str(row.is_copy_only), str(row.media_set_id))
                for row in rows
            ])
            self._ok(f"Nạp mốc cho [{database}] xong ({len(rows)} bản backup).")    # ◄ báo số bản backup nạp được

        def failed(error: BaseException):    # ◄ callback lỗi
            if token == self._timeline_token:    # ◄ chỉ báo lỗi của lượt hiện tại
                self._err(f"Không nạp được lịch sử sao lưu của [{database}]: {error}")    # ◄ ghi lỗi vào ô trạng thái

        self.run_async(    # ◄ chạy truy vấn ở luồng nền
            # ◄ query trả danh sách dòng; tham số (database,) chống chèn SQL
            lambda: self.sql.query(_TIMELINE_SQL, (database,), query_timeout=self.DEFAULT_QUERY_TIMEOUT),
            on_success=loaded, on_error=failed,    # ◄ hai callback thành công/lỗi
            on_done=lambda: self.btn_load.configure(state="normal"),    # ◄ xong (dù thế nào) thì mở lại nút
            name="RestoreTimeline",    # ◄ tên tác vụ để ghi log
        )

    def _clear_timeline(self):    # ◄ xóa timeline
        self._timeline_token += 1    # ◄ tăng số thứ tự để vô hiệu hóa lượt nạp đang chạy
        replace_rows(self.tree, [])    # ◄ xóa bảng
        self.timeline_rows = []    # ◄ xóa danh sách lưu
```

`_clear_timeline` tăng `_timeline_token` nên cũng hủy hiệu lực của lượt nạp đang bay. Cẩn thận: nút `Tải` bị khóa khi nạp, nhưng nếu người dùng đổi CSDL trong lúc đó thì lượt cũ bị bỏ **và** `on_done` của lượt cũ vẫn mở lại nút ngay, dù lượt mới có thể chưa xong; hệ quả chỉ là có thể bấm chồng một lượt nạp.

### Dòng 278–309 — `_parse_stopat` và `check_stopat`

```python
    # -------------------- STOPAT & Kiểm tra --------------------

    def _parse_stopat(self) -> Tuple[bool, Optional[datetime]]:    # ◄ trả (hợp lệ, thời điểm)
        """Trả về (hợp lệ, thời điểm). Ô trống = (True, None) nghĩa là khôi phục tới mới nhất."""
        text = self.ent_stopat.get().strip()    # ◄ chữ trong ô STOPAT, bỏ khoảng trắng
        if not text:
            return True, None    # ◄ ô trống = hợp lệ, không có mốc (lấy mới nhất)
        try:
            return True, datetime.fromisoformat(text)    # ◄ đọc ISO 8601
        except ValueError:    # ◄ chữ sai định dạng
            self.show_warning("STOPAT không hợp lệ", "Hãy dùng ISO: 2025-09-18T08:06:00")    # ◄ nhắc định dạng đúng
            return False, None

    def check_stopat(self):    # ◄ nút Kiểm tra STOPAT
        """Kiểm tra thời điểm khôi phục có khả dụng với lịch sử backup đã nạp hay không."""
        if not self.current_db:    # ◄ chưa chọn CSDL
            self.show_warning("Chưa chọn DB", "Chọn DB trước.")
            return
        if not self.timeline_rows:    # ◄ chưa có timeline
            self.show_warning("Chưa có timeline", "Nhấn 'Tải lịch sử sao lưu' trước.")
            return
        valid, stopat = self._parse_stopat()    # ◄ đọc STOPAT
        if not valid:
            return
        ok, info = self._compute_restore_chain(stopat)    # ◄ tính chuỗi khôi phục (không truy vấn máy chủ)
        self._clear_log()    # ◄ xóa ô trạng thái
        if ok:
            self._ok("STOPAT hợp lệ. Chuỗi khôi phục xác định:")    # ◄ báo hợp lệ
            for line in info["summary"]:    # ◄ liệt kê 3 dòng tóm tắt
                self._log("  " + line)
        else:
            self._err("STOPAT KHÔNG khả dụng: " + info)    # ◄ báo lý do không khả dụng
```

`check_stopat` chỉ dùng dữ liệu msdb đã nạp; chưa mở tệp backup. Việc đối chiếu fork/LSN thật chỉ diễn ra ở bước tiền kiểm tra khi bấm Sinh script hoặc Chạy luôn.

### Dòng 311–340 — `_compute_restore_chain` phần 1: chọn FULL và DIFF

```python
    # -------------------- Tính chuỗi khôi phục --------------------

    def _compute_restore_chain(self, stopat):    # ◄ tính chuỗi FULL -> DIFF -> LOG tới STOPAT
        """
        Trả:
          (True, {"base": base_row, "diff": diff_row or None, "logs": [rows...], "summary":[...], "final_contains_stopat": bool})
        hoặc (False, "lí do")
        """
        rows = self.timeline_rows    # ◄ các bản ghi msdb đã nạp
        if not rows:    # ◄ rỗng: không có gì để khôi phục
            return False, "Không có lịch sử backup trong msdb."

        stop_dt = stopat or datetime(9999, 12, 31, 0, 0, 0)    # ◄ STOPAT trống = năm 9999: coi như vô hạn

        # 1) FULL non-copy_only trước/bằng STOPAT
        fulls = [r for r in rows if r.type == 'D' and not r.is_copy_only    # ◄ FULL không phải COPY_ONLY và kết thúc trước hoặc bằng STOPAT
                 and _parse_moment(r.finish_121) <= stop_dt]
        if not fulls:
            return False, "Không tìm thấy FULL (non COPY_ONLY) trước/bằng STOPAT."    # ◄ không có FULL phù hợp
        base = sorted(fulls, key=lambda r: _parse_moment(r.finish_121))[-1]    # ◄ chọn FULL mới nhất làm gốc

        # 2) DIFF khớp base (nếu có)
        diffs = [    # ◄ DIFF phù hợp:
            r for r in rows
            if r.type == 'I'
            and _parse_moment(r.finish_121) <= stop_dt    # ◄ kết thúc trước STOPAT
            and _parse_moment(r.start_121) > _parse_moment(base.start_121)    # ◄ bắt đầu sau khi FULL bắt đầu
            and r.differential_base_lsn == base.first_lsn    # ◄ differential_base_lsn khớp first_lsn của FULL gốc
        ]
        diff = sorted(diffs, key=lambda r: _parse_moment(r.finish_121))[-1] if diffs else None    # ◄ lấy DIFF mới nhất, nếu có
```

### Dòng 342–375 — `_compute_restore_chain` phần 2: LOG, tóm tắt, kết quả

```python
        # 3) LOGs nối tiếp
        start_lsn = diff.last_lsn if diff else base.last_lsn    # ◄ mốc LSN để nối LOG: cuối DIFF nếu có, không thì cuối FULL
        logs_all = [r for r in rows if r.type == 'L' and r.last_lsn > start_lsn]    # ◄ mọi LOG có last_lsn lớn hơn mốc
        logs_before = [r for r in logs_all if _parse_moment(r.finish_121) < stop_dt]    # ◄ các LOG kết thúc TRƯỚC STOPAT

        def same_day(moment: datetime) -> bool:    # ◄ hàm con: cùng ngày với STOPAT?
            return moment.date() == stop_dt.date()    # ◄ so ngày dương lịch

        logs_cover = [    # ◄ LOG bao trùm STOPAT: kết thúc từ STOPAT trở đi
            r for r in logs_all
            if _parse_moment(r.finish_121) >= stop_dt
            and same_day(_parse_moment(r.start_121))    # ◄ và cả bắt đầu lẫn kết thúc cùng ngày STOPAT
            and same_day(_parse_moment(r.finish_121))
        ]
        final_log = logs_cover[0] if logs_cover else None    # ◄ LOG đầu tiên thỏa điều kiện làm LOG cuối, nếu có

        chosen_logs = logs_before[:]    # ◄ sao chép danh sách
        final_contains_stopat = False    # ◄ mặc định: không có LOG bao trùm
        if final_log:
            chosen_logs.append(final_log)    # ◄ thêm LOG bao trùm vào cuối chuỗi
            final_contains_stopat = True

        # summary
        summary = [    # ◄ 3 dòng tóm tắt hiển thị cho người dùng
            f"FULL:   finish={base.finish_121} (media_set={base.media_set_id})",
            f"DIFF:   {(diff.finish_121 if diff else '(none)')} (media_set={diff.media_set_id if diff else 'n/a'})",
            f"LOGS:   {len(chosen_logs)} bản; "
            + ("có bản bao trùm STOPAT" if final_contains_stopat else "không bản bao trùm STOPAT"),
        ]

        return True, {    # ◄ trả (True, thông tin chuỗi)
            "base": base, "diff": diff, "logs": chosen_logs,
            "summary": summary, "final_contains_stopat": final_contains_stopat
        }
```

Bốn điểm cần biết:
- LOG bao trùm STOPAT chỉ được nhận khi nó **bắt đầu và kết thúc trong cùng ngày** với STOPAT (`same_day`). Một bản LOG chạy qua nửa đêm sẽ không được chọn, khi đó STOPAT bị bỏ qua ở LOG cuối.
- `differential_base_lsn == base.first_lsn`: nếu giá trị hai cột này lệch nhau trong msdb thì DIFF không bao giờ được chọn; chuỗi vẫn hợp lệ nhưng dài hơn (nhiều LOG).
- STOPAT trống dùng `datetime(9999, ...)`, nên `logs_before` gồm mọi LOG sau mốc LSN và `final_contains_stopat` luôn False.
- STOPAT có múi giờ (ví dụ có `Z`) tạo ra datetime có múi giờ, so sánh với `_parse_moment` (không múi giờ) sẽ ném `TypeError`.

### Dòng 377–403 — `_from_disk_clause` và `_norm_guid`

```python
    # -------------------- Truy vấn phụ (chạy trong luồng nền, dùng chung một cursor) --------------------

    @staticmethod    # ◄ @staticmethod: hàm không cần self, gọi như hàm thường qua tên lớp
    # ◄ cursor: con trỏ dùng chung của một connection; missing_files: danh sách điền các tệp thiếu
    def _from_disk_clause(cursor, media_set_id, missing_files: List[str]) -> str:
        """
        Trả chuỗi: "DISK = N'...'" , "DISK = N'...'"
        - Kiểm tra os.path.exists cho đường dẫn cục bộ/UNC (chỉ để cảnh báo)
        - Bỏ qua URL (không hỗ trợ trong bản này theo yêu cầu)
        """
        cursor.execute(_MEDIA_FILES_SQL, (media_set_id,))    # ◄ lấy các tệp của media set
        parts = []    # ◄ danh sách mệnh đề DISK
        for row in cursor.fetchall():    # ◄ mỗi tệp một mệnh đề
            path = str(row.physical_device_name)    # ◄ đường dẫn tệp backup (trên máy SQL Server)
            parts.append("DISK = N'" + path.replace("'", "''") + "'")    # ◄ DISK = N'...' ; nhân đôi dấu nháy đơn để thoát chuỗi SQL
            # local drive hoặc UNC
            # ◄ đường dẫn dạng C:\... hoặc UNC \\máy\... mà máy này không thấy
            if (re.match(r"^[a-zA-Z]:\\", path) or path.startswith("\\\\")) and not os.path.exists(path):
                missing_files.append(path)    # ◄ ghi vào danh sách thiếu (chỉ cảnh báo)
        if not parts:    # ◄ msdb không còn thông tin tệp
            # ◄ báo lỗi rõ ràng cho người dùng
            raise RuntimeError(f"msdb không còn thông tin tệp của bản backup (media_set_id={media_set_id}).")
        return ", ".join(parts)    # ◄ ghép nhiều tệp bằng dấu phẩy

    @staticmethod    # ◄ chuẩn hóa GUID để so sánh
    def _norm_guid(value):
        if value is None:    # ◄ không có giá trị
            return None
        # ◄ bỏ khoảng trắng, ngoặc nhọn, gạch ngang và hạ chữ thường
        text = str(value).strip().lower().replace("{", "").replace("}", "").replace("-", "")
        return text or None    # ◄ rỗng thì None
```

Docstring nói bỏ qua URL, nhưng mã không loại trừ đường dẫn `https://...`: chúng vẫn thành `DISK = N'https://...'` (lệnh sẽ lỗi ở SQL Server). Chỉ việc kiểm tra tệp tồn tại là bị bỏ qua cho URL. Đường dẫn `os.path.exists` nhìn từ máy chạy phần mềm, nên thiếu tệp chỉ là **cảnh báo**: SQL Server mới là bên đọc tệp.

### Dòng 405–434 — `_extract_header_info`: RESTORE HEADERONLY

```python
    def _extract_header_info(self, cursor, clause: str, media_set_id) -> Dict[str, Any]:    # ◄ đọc tiêu đề tệp backup
        """
        Gọi RESTORE HEADERONLY để lấy:
          RecoveryForkID, FirstLSN, LastLSN, DatabaseBackupLSN, BackupStart/FinishDate
        """
        cursor.execute(f"RESTORE HEADERONLY FROM {clause}")    # ◄ RESTORE HEADERONLY: lấy tiêu đề (không khôi phục gì)
        row = cursor.fetchone()    # ◄ dòng đầu
        if row is None:    # ◄ không trả dữ liệu
            raise RuntimeError(f"HEADERONLY không trả dữ liệu (media_set_id={media_set_id}).")

        # Map theo tên cột động
        # ◄ ghép tên cột + giá trị thành dict (tên cột thay đổi theo phiên bản SQL Server)
        data = dict(zip([column[0] for column in cursor.description], row))
        # xả resultsets nếu có
        while cursor.nextset():    # ◄ đọc hết result set còn lại
            pass

        def pick(*names):    # ◄ hàm con: lấy giá trị theo tên đầu tiên có mặt
            for name in names:
                if name in data:
                    return data[name]
            return None

        return {    # ◄ dict thông tin cần dùng
            # ◄ fork khôi phục, chuẩn hóa GUID
            "RecoveryForkID": self._norm_guid(pick("RecoveryForkID", "RecoveryForkId", "RecoveryForkGUID")),
            "FirstLSN": pick("FirstLSN"),    # ◄ LSN đầu
            "LastLSN": pick("LastLSN"),    # ◄ LSN cuối
            "DatabaseBackupLSN": pick("DatabaseBackupLSN"),    # ◄ LSN của FULL gốc
            "BackupStartDate": pick("BackupStartDate"),
            "BackupFinishDate": pick("BackupFinishDate"),
        }
```

Chỉ đọc dòng đầu (`fetchone`): với bản backup chứa nhiều backup set thì chỉ bộ đầu được xét. Với backup do phần mềm này tạo (mỗi bản một bộ) thì đủ.

### Dòng 436–464 — `_preflight_validate_chain` phần 1: FULL và DIFF

```python
    # ◄ kiểm tra fork và chuỗi LSN trước khi chạy
    def _preflight_validate_chain(self, cursor, clauses: Dict[int, str], base_row, diff_row, log_rows):
        """
        Xác nhận fork & LSN chain trước khi chạy:
          - Nếu cả hai vế đều có fork → so sánh fork.
          - Nếu một bên thiếu fork → fallback so LSN.
          - Với mỗi LOG: yêu cầu FirstLSN <= currentLSN < LastLSN.
        """
        def header(row):    # ◄ hàm con: đọc header của một dòng backupset
            return self._extract_header_info(cursor, clauses[row.media_set_id], row.media_set_id)

        def to_int(value):    # ◄ đổi LSN (số lớn) sang int, lỗi thì None
            try:
                return int(value)
            except (TypeError, ValueError):
                return None

        # FULL
        h_full = header(base_row)    # ◄ tiêu đề FULL
        fork = h_full["RecoveryForkID"]    # ◄ fork của FULL
        current = h_full["LastLSN"]    # ◄ LSN cuối hiện tại của chuỗi

        # DIFF
        h_diff = None
        if diff_row:    # ◄ có DIFF
            h_diff = header(diff_row)    # ◄ tiêu đề DIFF
            # ◄ cả hai có fork mà khác nhau thì chuỗi không hợp lệ
            if fork and h_diff["RecoveryForkID"] and h_diff["RecoveryForkID"] != fork:
                return (False, f"DIFF media_set={diff_row.media_set_id} khác fork với FULL "
                               f"({h_diff['RecoveryForkID']} ≠ {fork}).")
            current = h_diff["LastLSN"] or current    # ◄ tiếp tục từ LSN cuối của DIFF
```

### Dòng 466–500 — `_preflight_validate_chain` phần 2: chuỗi LOG, kết quả

```python
        # LOG chain
        checked = 0    # ◄ số LOG đã kiểm
        for row in log_rows:    # ◄ duyệt từng LOG theo thứ tự
            h_log = header(row)    # ◄ đọc tiêu đề LOG (mở tệp backup qua SQL Server)

            # So fork nếu cả 2 có
            if fork and h_log["RecoveryForkID"] and h_log["RecoveryForkID"] != fork:    # ◄ khác fork
                return (False, f"LOG media_set={row.media_set_id} khác fork với FULL/DIFF "
                               f"({h_log['RecoveryForkID']} ≠ {fork}).")

            first_lsn = h_log["FirstLSN"]
            last_lsn = h_log["LastLSN"]
            if first_lsn is None or last_lsn is None:    # ◄ thiếu LSN thì không kiểm được
                return (False, f"LOG media_set={row.media_set_id} thiếu First/Last LSN (HEADERONLY).")

            c, f, l = to_int(current), to_int(first_lsn), to_int(last_lsn)    # ◄ c = hiện tại, f = FirstLSN, l = LastLSN dưới dạng số
            if None not in (c, f, l):
                connected = f <= c < l    # ◄ nối được khi FirstLSN <= hiện tại < LastLSN
            else:
                # fallback so sánh chuỗi    # ◄ không đổi được sang số thì so sánh chuỗi
                connected = str(first_lsn) <= str(current) < str(last_lsn)
            if not connected:    # ◄ không nối được
                return (False, f"LOG media_set={row.media_set_id} không nối được LSN "
                               f"(FirstLSN={first_lsn}, LastLSN={last_lsn}, currentLSN={current}).")

            current = last_lsn    # ◄ LSN cuối mới
            checked += 1

        return (True, {    # ◄ (True, thông tin)
            "full_fork": fork or "(unknown/null)",
            "full_last_lsn": h_full["LastLSN"],
            "diff_last_lsn": (h_diff or {}).get("LastLSN"),
            "logs_checked": checked,
            "end_lsn": current,
        })
```

Mỗi lần gọi `header()` là một `RESTORE HEADERONLY` thực sự, nên chuỗi dài có hàng trăm LOG sẽ làm hàng trăm lệnh trước khi chạy; vì vậy toàn bộ việc này nằm ở luồng nền và dùng chung một connection (`_prepare_restore`). Bước kiểm không so mốc `STOPAT` với từng LOG; chỉ kiểm tính liên tục.

### Dòng 502–520 — `_build_move_clause`: sinh mệnh đề MOVE

```python
    @staticmethod
    # ◄ chỉ dùng khi restore sang CSDL mới và người dùng chọn chuyển tệp
    def _build_move_clause(cursor, backup_set_id, target_db: str, data_path: str, log_path: str) -> str:
        """Sinh mệnh đề MOVE khi restore sang DB mới và người dùng chọn chuyển tệp sang thư mục khác."""
        cursor.execute(_BACKUP_FILES_SQL, (backup_set_id,))    # ◄ lấy các tệp bên trong backup set
        parts = []
        data_index = 1    # ◄ đếm tệp dữ liệu
        log_index = 1    # ◄ đếm tệp log
        for row in cursor.fetchall():    # ◄ mỗi tệp một MOVE
            logical = str(row.logical_name).replace("'", "''")    # ◄ tên logic của tệp, thoát dấu nháy
            if row.file_type == 'L':    # ◄ tệp log
                # ◄ thư mục log + tên mới (_log, _log_2...)
                base_path = os.path.join(log_path, f"{target_db}_log" + ("" if log_index == 1 else f"_{log_index}"))
                destination = (base_path + ".ldf").replace("'", "''")    # ◄ thêm .ldf, thoát nháy
                log_index += 1
            else:
                # ◄ tên tệp dữ liệu mới
                base_path = os.path.join(data_path, f"{target_db}" + ("" if data_index == 1 else f"_{data_index}"))
                # ◄ tệp đầu .mdf, các tệp sau .ndf
                destination = (base_path + (".mdf" if data_index == 1 else ".ndf")).replace("'", "''")
                data_index += 1
            parts.append(f"MOVE N'{logical}' TO N'{destination}'")    # ◄ MOVE N'tên logic' TO N'đường dẫn mới'
        return (", " + ", ".join(parts)) if parts else ""    # ◄ ghép; có phần đầu ', ' để nối vào WITH
```

Nhánh `else` coi mọi tệp không phải `L` là tệp dữ liệu, kể cả tệp full-text (`F`) hay filestream (`S`); chúng sẽ bị đặt tên `.mdf/.ndf`. Với CSDL thông thường (chỉ tệp D và L) không ảnh hưởng.

### Dòng 522–562 — `_build_script` phần 1: SINGLE_USER và RESTORE FULL

```python
    # -------------------- Sinh script RESTORE & Thực thi --------------------

    @staticmethod    # ◄ hàm thuần dựng script RESTORE, không truy vấn
    # ◄ tham số: tên nguồn/đích, ghi đè?, mệnh đề MOVE, STOPAT, mệnh đề FROM từng loại, có LOG bao trùm?
    def _build_script(source_db: str, target_db: str, overwrite: bool, move_clause: str, stopat,
                      from_base: str, from_diff: Optional[str], from_logs: List[str],
                      final_contains_stopat: bool) -> str:
        """Dựng script RESTORE hoàn chỉnh (hàm thuần, không truy vấn)."""
        quoted_target = quote_identifier(target_db)    # ◄ tên đích đã bọc [ ]
        use_checksum = True    # ◄ luôn dùng CHECKSUM
        stats_n = 5    # ◄ báo tiến độ mỗi 5%
        checksum = "CHECKSUM, " if use_checksum else ""    # ◄ chuỗi 'CHECKSUM, ' hoặc rỗng

        lines = ["SET NOCOUNT ON;", "USE master;", ""]    # ◄ đầu script: không in số dòng ảnh hưởng, chuyển sang master
        if target_db == source_db:    # ◄ ghi đè chính CSDL nguồn
            escaped_target = target_db.replace("'", "''")    # ◄ tên đích thoát nháy cho chuỗi
            lines += [    # ◄ thêm các dòng vào danh sách
                f"-- Ensure SINGLE_USER on [{escaped_target}] for overwrite",
                f"IF DB_ID(N'{escaped_target}') IS NOT NULL",    # ◄ nếu CSDL tồn tại
                "BEGIN",
                # ◄ chuyển SINGLE_USER, ngắt mọi kết nối đang mở ngay lập tức
                f"  ALTER DATABASE {quoted_target} SET SINGLE_USER WITH ROLLBACK IMMEDIATE;",
                "END",
                ""
            ]

        # FULL
        options = []    # ◄ các tùy chọn của RESTORE FULL
        if use_checksum:
            options.append("CHECKSUM")    # ◄ kiểm tra checksum khi đọc backup
        options.append(f"STATS = {stats_n}")    # ◄ in tiến độ
        if overwrite:    # ◄ muốn ghi đè
            options.append("REPLACE")    # ◄ WITH REPLACE
        options.append("NORECOVERY")    # ◄ giữ NORECOVERY để còn nối DIFF/LOG
        lines.append("-- RESTORE FULL")
        lines.append(f"RESTORE DATABASE {quoted_target} FROM {from_base}")    # ◄ RESTORE DATABASE ... FROM DISK = ...
        lines.append(f"WITH {', '.join(options)}{move_clause};\n")    # ◄ WITH các tùy chọn + mệnh đề MOVE

        # DIFF    # ◄ RESTORE DIFF
        if from_diff:    # ◄ có DIFF
            lines.append("-- RESTORE DIFF")
            lines.append(f"RESTORE DATABASE {quoted_target} FROM {from_diff}")    # ◄ RESTORE DATABASE ... FROM DIFF
            lines.append(f"WITH {checksum}STATS = {stats_n}, NORECOVERY;\n")    # ◄ WITH CHECKSUM, STATS, NORECOVERY
```

### Dòng 564–591 — `_build_script` phần 2: LOG, đóng script

```python
        # LOGs
        if from_logs:    # ◄ có bản LOG
            last_index = len(from_logs) - 1    # ◄ chỉ số LOG cuối
            for index, from_log in enumerate(from_logs):    # ◄ duyệt từng LOG
                final = index == last_index    # ◄ LOG cuối?
                if final and final_contains_stopat and stopat is not None:    # ◄ LOG cuối có chứa STOPAT: RECOVERY và STOPAT
                    lines.append("-- RESTORE LOG (final, STOPAT)")
                    lines.append(f"RESTORE LOG {quoted_target} FROM {from_log}")
                    lines.append(f"WITH {checksum}STATS = {stats_n}, "
                                 # ◄ stopat.isoformat(sep=' ') ra 'YYYY-MM-DD HH:MM:SS'
                                 f"STOPAT = '{stopat.isoformat(sep=' ')}', RECOVERY;\n")
                elif final and not final_contains_stopat:    # ◄ LOG cuối nhưng không bao trùm STOPAT: chỉ RECOVERY
                    lines.append("-- RESTORE LOG (final)")
                    lines.append(f"RESTORE LOG {quoted_target} FROM {from_log}")
                    lines.append(f"WITH {checksum}STATS = {stats_n}, RECOVERY;\n")
                else:    # ◄ LOG giữa chuỗi: NORECOVERY
                    lines.append("-- RESTORE LOG")
                    lines.append(f"RESTORE LOG {quoted_target} FROM {from_log}")
                    lines.append(f"WITH {checksum}STATS = {stats_n}, NORECOVERY;\n")
        else:    # ◄ không có LOG
            lines.append("-- No LOGs selected -> RECOVERY at FULL/DIFF")
            lines.append(f"RESTORE DATABASE {quoted_target} WITH RECOVERY;\n")    # ◄ đưa CSDL về trạng thái dùng được

        if target_db == source_db:    # ◄ ghi đè nguồn thì trả lại MULTI_USER
            lines += [
                f"-- Back to MULTI_USER on [{target_db}]",
                f"ALTER DATABASE {quoted_target} SET MULTI_USER;"
            ]
        return "\n".join(lines)    # ◄ ghép thành một chuỗi
```

Nhánh `target_db == source_db` bọc script bằng `SINGLE_USER ... WITH ROLLBACK IMMEDIATE` đầu và `MULTI_USER` cuối. Nếu một `RESTORE` giữa chừng lỗi thì lệnh `MULTI_USER` không được chạy (script là một lô), CSDL có thể còn SINGLE_USER hoặc ở trạng thái RESTORING. Khôi phục sang tên khác (`target_db != source_db`) không bật SINGLE_USER, nên `WITH REPLACE` lên một CSDL đang có kết nối sẽ bị SQL Server từ chối.

### Dòng 593–629 — `_prepare_restore`: chuẩn bị ở luồng nền

```python
    # ◄ chạy ở luồng nền
    def _prepare_restore(self, source_db: str, chain: Dict[str, Any], target_db: str, overwrite: bool,
                         relocate: bool, data_path: str, log_path: str, stopat) -> Dict[str, Any]:
        """
        Luồng nền: đọc danh sách tệp, tiền kiểm tra chuỗi backup và dựng script.
        Mọi truy vấn dùng chung một connection (autocommit, Database=master).
        """
        missing: List[str] = []    # ◄ tệp thiếu (chỉ cảnh báo)
        clauses: Dict[int, str] = {}    # ◄ media_set_id -> mệnh đề FROM
        base, diff, logs = chain["base"], chain["diff"], chain["logs"]    # ◄ tách FULL, DIFF, danh sách LOG

        # ◄ mở MỘT connection (autocommit, master) cho mọi truy vấn; with tự đóng
        with self.sql.connect(query_timeout=self.DEFAULT_QUERY_TIMEOUT) as conn:
            cursor = conn.cursor()    # ◄ con trỏ dùng chung
            try:
                for row in [base] + ([diff] if diff else []) + list(logs):    # ◄ mỗi media set: FULL + DIFF + các LOG
                    if row.media_set_id not in clauses:    # ◄ chỉ dựng một lần cho mỗi media set
                        # ◄ dựng mệnh đề FROM DISK
                        clauses[row.media_set_id] = self._from_disk_clause(cursor, row.media_set_id, missing)

                # MOVE clause (khi restore sang DB mới + relocate)
                move_clause = ""    # ◄ mặc định không MOVE
                if target_db != source_db and relocate:    # ◄ chỉ khi sang CSDL mới và có chọn MOVE
                    move_clause = self._build_move_clause(cursor, base.backup_set_id, target_db,    # ◄ dựng mệnh đề MOVE theo tệp trong FULL
                                                          data_path, log_path)

                # Preflight kiểm tra fork/LSN chain (an toàn)
                # ◄ tiền kiểm tra fork/LSN
                preflight_ok, preflight_info = self._preflight_validate_chain(cursor, clauses, base, diff, logs)
            finally:
                cursor.close()    # ◄ luôn đóng con trỏ

        script = self._build_script(    # ◄ dựng script
            source_db, target_db, overwrite, move_clause, stopat,
            from_base=clauses[base.media_set_id],
            from_diff=clauses[diff.media_set_id] if diff else None,
            from_logs=[clauses[row.media_set_id] for row in logs],
            final_contains_stopat=chain["final_contains_stopat"],
        )
        return {"script": script, "missing": missing, "preflight_ok": preflight_ok,    # ◄ trả dict kết quả
                "preflight_info": preflight_info}
```

Thứ tự: mệnh đề `FROM` -> `MOVE` -> kiểm tra header -> dựng script. Nếu `_from_disk_clause` ném `RuntimeError` (msdb không còn tên tệp), lỗi đi vào `failed()` của `_do_restore`.

### Dòng 631–664 — `_do_restore` phần 1: kiểm tra đầu vào

```python
    def _do_restore(self, generate_only: bool):    # ◄ dùng cho cả hai nút (sinh script / chạy luôn)
        """Sinh script (và chạy nếu generate_only=False) với preflight kiểm tra an toàn."""
        source_db = self.current_db    # ◄ CSDL nguồn
        if not source_db:    # ◄ chưa chọn
            self.show_warning("Chưa chọn DB", "Chọn DB nguồn trước.")
            return
        if not self.require_connection():    # ◄ chưa kết nối thì dừng
            return
        if not self.timeline_rows:    # ◄ chưa có timeline
            self.show_warning("Chưa có timeline", "Nhấn 'Tải lịch sử sao lưu' trước.")
            return

        valid, stopat = self._parse_stopat()    # ◄ đọc STOPAT
        if not valid:
            return
        ok, chain = self._compute_restore_chain(stopat)    # ◄ tính chuỗi
        if not ok:
            self._clear_log()    # ◄ xóa log cũ
            self._err("STOPAT không khả dụng: " + chain)
            return

        # Input người dùng
        target_db = self.ent_target_db.get().strip() or source_db    # ◄ tên đích; trống thì dùng nguồn
        overwrite = bool(self.var_overwrite.get())    # ◄ WITH REPLACE?
        relocate = bool(self.var_relocate.get())    # ◄ MOVE?
        data_path = self.ent_data_path.get().strip()    # ◄ thư mục Data (bỏ khoảng trắng)
        log_path = self.ent_log_path.get().strip()
        if target_db != source_db and relocate and (not data_path or not log_path):    # ◄ chọn MOVE nhưng thiếu thư mục
            self.show_warning("Thiếu thông tin", "Nhập thư mục Data và Log khi chọn MOVE file sang thư mục mới.")
            return

        self._clear_log()    # ◄ xóa log cũ
        self._info("Đang kiểm tra chuỗi backup trên máy chủ ...")    # ◄ báo đang kiểm tra
        self._set_actions_state("disabled")    # ◄ khóa hai nút
```

### Dòng 666–703 — `_do_restore` phần 2: callback và chạy nền

```python
        def prepared(result: Dict[str, Any]):    # ◄ callback thành công (luồng giao diện)
            if result["missing"]:    # ◄ có tệp client không thấy
                self._warn("Thiếu các tệp backup (client không thấy). "
                           "Nếu đường dẫn là của SQL Server thì vẫn có thể chạy ok:")
                for path in result["missing"]:
                    self._log("  - " + path)

            self._info("— SUMMARY —")    # ◄ tiêu đề tóm tắt
            for line in chain["summary"]:
                self._log("  " + line)
            if not result["preflight_ok"]:    # ◄ tiền kiểm tra thất bại
                self._err("Preflight FAIL: " + result["preflight_info"])
                self.show_error("Chuỗi backup không hợp lệ", result["preflight_info"])    # ◄ hộp lỗi
                return    # ◄ dừng, không chạy
            info = result["preflight_info"]
            self._ok(f"Preflight OK: fork={info['full_fork']}, logs_checked={info['logs_checked']}")    # ◄ tiền kiểm tra đạt

            # Hiển thị script
            self._info("— SCRIPT —")
            self._log(result["script"])    # ◄ hiện script trong ô trạng thái

            if generate_only:    # ◄ chỉ sinh script
                self.show_info("Script sẵn sàng",
                               "Script đã hiển thị trong ô trạng thái.\nCopy và dán vào SSMS để chạy.")
                return
            self._confirm_and_execute(result["script"], source_db, target_db, overwrite)    # ◄ chạy thật sau khi hỏi xác nhận

        def failed(error: BaseException):    # ◄ callback lỗi
            self._err(f"Không chuẩn bị được lệnh khôi phục: {error}")
            self.show_error("Lỗi khôi phục", str(error))

        self.run_async(    # ◄ chạy _prepare_restore ở luồng nền
            lambda: self._prepare_restore(source_db, chain, target_db, overwrite, relocate,    # ◄ tham số truyền qua lambda
                                          data_path, log_path, stopat),
            on_success=prepared, on_error=failed,
            on_done=lambda: self._set_actions_state("normal"),    # ◄ xong thì mở lại nút
            loading=True, name="RestorePrepare",    # ◄ loading=True: hiện màn hình chờ chặn thao tác
        )
```

Khi tiền kiểm tra **lỗi**, cả nút `Sinh script` cũng không hiện script (dòng 676–679). Người dùng muốn xem script bất chấp lỗi chuỗi phải xử lý lại dữ liệu backup trước.

### Dòng 705–720 — `_set_actions_state` và `_confirm_and_execute` phần 1: hỏi xác nhận

```python
    def _set_actions_state(self, state: str):    # ◄ đặt trạng thái hai nút
        self.btn_script.configure(state=state)
        self.btn_execute.configure(state=state)

    def _confirm_and_execute(self, script: str, source_db: str, target_db: str, overwrite: bool):    # ◄ hỏi xác nhận rồi chạy RESTORE
        """Hỏi xác nhận rồi thực thi script RESTORE trong luồng nền."""
        if target_db == source_db:    # ◄ ghi đè chính CSDL nguồn
            # ◄ cảnh báo mạnh nhất
            warning = (f"CSDL [{target_db}] sẽ bị GHI ĐÈ và mọi kết nối đang mở tới nó sẽ bị ngắt.\n"
                       "Dữ liệu sau thời điểm khôi phục sẽ mất.")
        elif overwrite:    # ◄ ghi đè CSDL cùng tên khác
            warning = f"Nếu CSDL [{target_db}] đã tồn tại, nó sẽ bị GHI ĐÈ (WITH REPLACE)."    # ◄ cảnh báo ghi đè
        else:    # ◄ khôi phục sang tên khác
            warning = f"Dữ liệu sẽ được khôi phục vào CSDL [{target_db}]."
        # ◄ ask_yes_no: hộp Có/Không (BasePage)
        if not self.ask_yes_no("Xác nhận khôi phục", f"{warning}\n\nBạn có chắc chắn muốn chạy lệnh RESTORE không?"):
            self._info("Đã hủy, không thực thi lệnh RESTORE.")    # ◄ người dùng hủy
            return    # ◄ không chạy
```

### Dòng 722–760 — `_confirm_and_execute` phần 2: thực thi, kết quả, lỗi

```python
        self._info("Đang thực thi RESTORE, vui lòng chờ ...")    # ◄ báo đang chạy
        self._set_actions_state("disabled")    # ◄ khóa hai nút

        def execute() -> Optional[tuple]:    # ◄ chạy ở luồng nền
            # Thực thi (autocommit + master); không giới hạn thời gian vì RESTORE có thể rất lâu
            # ◄ connection mới, query_timeout=0: không giới hạn thời gian
            with self.sql.connect(query_timeout=self.DEFAULT_EXEC_TIMEOUT) as conn:
                cursor = conn.cursor()    # ◄ con trỏ
                try:
                    cursor.execute(script)    # ◄ gửi cả script RESTORE
                    # Xả hết result-sets để batch chạy trọn vẹn
                    drain_result_sets(cursor)    # ◄ đọc hết result set để lệnh chạy trọn vẹn
                    # Kiểm chứng trạng thái
                    cursor.execute(    # ◄ kiểm tra trạng thái CSDL đích
                        "SELECT state_desc, recovery_model_desc, user_access_desc "
                        "FROM sys.databases WHERE name = ?", (target_db,))
                    row = cursor.fetchone()
                    return tuple(row) if row else None    # ◄ trả bộ ba hoặc None
                finally:
                    cursor.close()    # ◄ đóng con trỏ

        def restored(state: Optional[tuple]):    # ◄ callback thành công
            if state:
                self._ok(f"[{target_db}] state={state[0]}, recovery={state[1]}, access={state[2]}")    # ◄ báo trạng thái
            # ◄ hộp thông báo thành công
            self.show_info("Khôi phục thành công", f"CSDL {target_db} đã được khôi phục về thời gian chỉ định")

        def failed(error: BaseException):    # ◄ callback lỗi
            # Lấy thông tin lỗi sâu
            message = str(error)    # ◄ thông báo gốc
            self._err(f"Lỗi ODBC/SQL: {message}")    # ◄ ghi vào ô trạng thái
            if "4330" in message:    # ◄ lỗi 4330: chuỗi không khớp fork/LSN
                self._err("Mã 4330: Recovery path không khớp (fork/LSN). Hãy xem phần SUMMARY & Preflight.")
            elif "226" in message:    # ◄ lỗi 226: ALTER DATABASE trong giao dịch nhiều câu
                self._err("Mã 226: ALTER DATABASE không được phép trong multi-statement transaction. "
                          "Hãy đảm bảo autocommit + Database=master (đã áp dụng).")
            self.show_error("Lỗi khôi phục", message)    # ◄ hộp lỗi

        self.run_async(execute, on_success=restored, on_error=failed,    # ◄ chạy execute ở luồng nền với màn hình chờ
                       on_done=lambda: self._set_actions_state("normal"),
                       loading=True, name="RestoreExecute")
```

**Tóm tắt luồng chạy**
- Mở mục -> `on_show` -> `load_timeline` đọc msdb ở luồng nền -> bảng mốc.
- Bấm `Sinh script`/`Chạy luôn` -> `_do_restore`: `_parse_stopat` -> `_compute_restore_chain` -> `_prepare_restore` (luồng nền: `FROM`, `MOVE`, `HEADERONLY`) -> `_build_script`.
- `prepared()` hiện cảnh báo thiếu tệp, tóm tắt, kết quả preflight, script.
- Chạy thật: `_confirm_and_execute` hỏi Có/Không -> `execute()` (luồng nền, `query_timeout=0`) -> `restored()`/`failed()`.

**Lưu ý khi sửa tệp này**
- `_build_script` là hàm thuần: giữ nguyên chữ ký khi sửa vì `_prepare_restore` truyền theo tên.
- Chuỗi lệnh RESTORE đưa tên tệp qua `replace("'", "''")`; đừng nối thêm giá trị người dùng vào script mà không thoát/bọc bằng `quote_identifier`.
- Thêm tùy chọn restore mới thì sửa cả `_build_script` (script) lẫn phần xác nhận cảnh báo nếu nó có tác dụng phá dữ liệu.

