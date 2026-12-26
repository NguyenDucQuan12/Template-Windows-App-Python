# -*- coding: utf-8 -*-
"""
DatabaseAdminFrame
-------------------------------------------------------------------------------
- Sidebar: Recovery Model / Kiểm tra thư mục / Retention / Orphan Users / DBCC CHECKDB
- Content: mỗi mục là 1 sub-frame, lazy-load.
- Tất cả thao tác nặng chạy nền (thread) để UI không đơ; kết quả luôn được đưa về luồng giao diện
  (bản cũ ghi log/chèn dòng vào bảng trực tiếp từ luồng nền - Tkinter không cho phép điều đó).
- Kết nối lấy từ `owner.sql` (SqlServerSession): mỗi thao tác mở một connection ngắn hạn.
  Bản cũ dùng `owner.conn` - thuộc tính không bao giờ được gán nên mọi chức năng ở đây luôn báo
  "chưa kết nối".
- (Tuỳ chọn) Nếu owner có hàm emit_dashboard_event(ev:dict) thì sẽ phát sự kiện realtime;
  còn nếu không có, sẽ bỏ qua (không lỗi).
"""

import datetime as dt
import logging
import os
import re
import time
from tkinter import filedialog
from typing import Any, Callable, Dict, List, Tuple

import customtkinter as ctk

from gui.backup_page.base import NOT_CONNECTED_MESSAGE, BackupFrame
from gui.dpi import flush_pending_scaling
from gui.widgets import LogBox, create_table, replace_rows
from services.sql_server_session import SYSTEM_DATABASES, quote_identifier, quote_literal

logger = logging.getLogger(__name__)

_USER_DATABASES_SQL = "SELECT name FROM sys.databases WHERE database_id > 4 ORDER BY name;"

_RECOVERY_OVERVIEW_SQL = r"""
;WITH size_cte AS (
  SELECT database_id, CAST(SUM(size)*8.0/1024 AS DECIMAL(18,1)) AS size_mb
  FROM sys.master_files GROUP BY database_id
),
last_full AS (
  SELECT database_name, MAX(backup_finish_date) AS last_full
  FROM msdb.dbo.backupset WHERE type = 'D' GROUP BY database_name
),
last_diff AS (
  SELECT database_name, MAX(backup_finish_date) AS last_diff
  FROM msdb.dbo.backupset WHERE type = 'I' GROUP BY database_name
),
last_log AS (
  SELECT database_name, MAX(backup_finish_date) AS last_log
  FROM msdb.dbo.backupset WHERE type = 'L' GROUP BY database_name
)
SELECT d.name, d.state_desc, d.recovery_model_desc, s.size_mb, f.last_full, i.last_diff, l.last_log
FROM sys.databases d
LEFT JOIN size_cte s ON s.database_id = d.database_id
LEFT JOIN last_full f ON f.database_name = d.name
LEFT JOIN last_diff i ON i.database_name = d.name
LEFT JOIN last_log l ON l.database_name = d.name
ORDER BY d.name;
"""

_ORPHAN_USERS_SQL = r"""
SELECT dp.name AS db_user
FROM sys.database_principals dp
LEFT JOIN sys.server_principals sp ON dp.sid = sp.sid
WHERE dp.type IN ('S','U') AND dp.principal_id > 4 AND sp.sid IS NULL
ORDER BY dp.name;
"""


def _now_iso() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _format_moment(value: Any) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, dt.datetime) else ""


def _normalize_directory(path: str) -> str:
    """Bảo đảm đường dẫn thư mục kết thúc bằng dấu phân cách."""
    path = (path or "").strip()
    if path and not path.endswith(("\\", "/")):
        path += "\\"
    return path


# Một đuôi tệp hợp lệ: dấu chấm rồi chữ/số/gạch (".bak", ".trn", ".tar-gz"...)
_EXTENSION_PATTERN = re.compile(r"\.[a-z0-9_-]+")


def normalize_extensions(text: str) -> Tuple[str, ...]:
    """
    Đổi chuỗi người dùng gõ ("bak, .DIF ,*.trn") thành bộ đuôi tệp chuẩn (".bak", ".dif", ".trn").

    Luôn có dấu chấm ở đầu: so đuôi thô "bak" sẽ khớp cả tệp không phải bản sao lưu (ví dụ "ghichu_bak"),
    mà thao tác dọn dẹp là XÓA VĨNH VIỄN. Có một mục không hợp lệ (rỗng sau khi bỏ "*", chứa khoảng trắng,
    dấu "\\"...) thì trả về bộ rỗng để nơi gọi báo lỗi, không đoán ý người dùng.
    """
    extensions: List[str] = []
    for item in (text or "").split(","):
        item = item.strip().lower()
        if not item:
            continue
        if item.startswith("*"):
            item = item[1:]
        if not item.startswith("."):
            item = "." + item
        if not _EXTENSION_PATTERN.fullmatch(item):
            return ()
        if item not in extensions:
            extensions.append(item)
    return tuple(extensions)


# =====================================================================
# Frame chính
# =====================================================================

class DatabaseAdminFrame(BackupFrame):
    """
    Khung quản trị CSDL:
    - Bên trái: Sidebar chọn module
    - Bên phải: Content hiển thị module (lazy-load)
    """

    def __init__(self, parent, owner_page):
        """
        Args:
            parent: widget cha
            owner_page: DatabasePage (có `sql` là SqlServerSession dùng chung)
        """
        super().__init__(parent, owner_page)

        # Layout 1x2
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # Sidebar
        self.sidebar = ctk.CTkFrame(self)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(10, weight=1)

        ctk.CTkLabel(self.sidebar, text="Quản trị CSDL", font=ctk.CTkFont(size=18, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 8)
        )
        module_buttons: List[Tuple[str, str, Callable[[Any, Any], ctk.CTkFrame]]] = [
            ("recovery", "♻ Recovery Model", RecoveryModelFrame),
            ("perm", "🗂 Kiểm tra thư mục", FolderPermissionFrame),
            ("retention", "🧹 Retention cleanup", RetentionCleanupFrame),
            ("orphan", "👤 Orphan users", OrphanUsersFrame),
            ("checkdb", "🩺 DBCC CHECKDB", CheckDBFrame),
        ]
        self._factories: Dict[str, Callable[[Any, Any], ctk.CTkFrame]] = {}
        for index, (key, text, factory) in enumerate(module_buttons, start=1):
            self._factories[key] = factory
            ctk.CTkButton(self.sidebar, text=text, command=lambda k=key: self._show_module(k))\
                .grid(row=index, column=0, padx=12, pady=6, sticky="ew")

        # Content holder
        self.content = ctk.CTkFrame(self)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self._modules: Dict[str, ctk.CTkFrame] = {}
        self._active_module: str = ""

        # Mặc định mở Recovery
        self._show_module("recovery")

    # ---------------- helpers ----------------
    def emit_event(self, event: Dict[str, Any]):
        """
        (Tuỳ chọn) Phát sự kiện ra trang chủ/Dashboard nếu owner có hàm emit_dashboard_event().
        Gọi trên luồng giao diện. Nếu owner không có hàm đó thì bỏ qua.
        """
        handler = getattr(self.owner, "emit_dashboard_event", None)
        if callable(handler):
            try:
                handler(event)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi khi phát sự kiện dashboard")

    def _show_module(self, key: str):
        """Lazy-load subframe, hiển thị duy nhất 1 module."""
        if key == self._active_module:
            return
        previous = self._modules.get(self._active_module)
        if previous is not None:
            previous.grid_forget()
            previous.on_hide()
        if key not in self._modules:
            self._modules[key] = self._factories[key](self.content, self)
        module = self._modules[key]
        flush_pending_scaling(self)     # Xem gui/dpi.py: module đang ẩn có thể còn chờ co giãn
        module.grid(row=0, column=0, sticky="nsew")
        self._active_module = key
        module.on_show()

    def on_show(self):
        """Mục Database được mở: báo cho module đang hiển thị."""
        module = self._modules.get(self._active_module)
        if module is not None:
            module.on_show()

    def on_connection_changed(self):
        """Kết nối SQL Server vừa thay đổi: các module nạp lại dữ liệu ở lần hiển thị kế tiếp."""
        for module in self._modules.values():
            module.on_connection_changed()
        if self.winfo_ismapped():
            self.on_show()


class _AdminModule(BackupFrame):
    """Lớp cơ sở của các module quản trị: dùng chung kết nối của DatabasePage qua khung admin."""

    def __init__(self, parent, admin: DatabaseAdminFrame):
        super().__init__(parent, admin.owner)
        self.admin = admin
        self._needs_reload = True   # Nạp dữ liệu ở lần hiển thị đầu tiên / sau khi đổi kết nối

    def on_connection_changed(self):
        self._needs_reload = True


# =====================================================================
# Module: Recovery Model
# =====================================================================

class RecoveryModelFrame(_AdminModule):
    """
    Đổi Recovery Model hàng loạt (SIMPLE/FULL/BULK_LOGGED).
    - Liệt kê DB + trạng thái + size + thời điểm backup gần nhất.
    - Chọn nhiều DB -> sinh Script hoặc Thực thi.
    - Cảnh báo khi chuyển về SIMPLE (phá chain log).
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):
        super().__init__(parent, admin)
        self._rows: List[Dict[str, Any]] = []

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="Recovery Model", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )

        tool = ctk.CTkFrame(self)
        tool.grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 6), sticky="ew")
        tool.grid_columnconfigure(5, weight=1)

        self.ent_search = ctk.CTkEntry(tool, width=220, placeholder_text="Tìm DB…")
        self.ent_search.grid(row=0, column=0, padx=(8, 6), pady=6)
        self.ent_search.bind("<Return>", lambda _event: self._apply_filter())
        ctk.CTkButton(tool, text="Lọc", command=self._apply_filter).grid(row=0, column=1, padx=4, pady=6)
        self.btn_reload = ctk.CTkButton(tool, text="↻ Nạp lại", command=self._reload)
        self.btn_reload.grid(row=0, column=2, padx=4, pady=6)

        self.cmb_model = ctk.CTkComboBox(tool, values=["SIMPLE", "FULL", "BULK_LOGGED"], width=160,
                                         state="readonly")
        self.cmb_model.set("SIMPLE")
        self.cmb_model.grid(row=0, column=3, padx=8, pady=6)

        ctk.CTkButton(tool, text="Sinh Script", command=lambda: self._apply(False))\
            .grid(row=0, column=4, padx=4, pady=6)
        self.btn_execute = ctk.CTkButton(tool, text="Thực thi", fg_color="#22c55e", hover_color="#16a34a",
                                         command=lambda: self._apply(True))
        self.btn_execute.grid(row=0, column=5, padx=8, pady=6, sticky="e")

        # Bảng
        self.tree, scrollbar = create_table(self, [
            ("name", "Database", 200, "w"),
            ("state", "Trạng thái", 110, "center"),
            ("recovery", "Recovery", 120, "center"),
            ("size_mb", "Size (MB)", 90, "e"),
            ("last_full", "FULL", 140, "center"),
            ("last_diff", "DIFF", 140, "center"),
            ("last_log", "LOG", 140, "center"),
        ], selectmode="extended")
        self.tree.grid(row=2, column=0, padx=(12, 0), pady=(0, 8), sticky="nsew")
        scrollbar.grid(row=2, column=1, sticky="ns", pady=(0, 8), padx=(0, 12))

        # Log
        self.txt = LogBox(self, height=140)
        self.txt.grid(row=3, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="nsew")

    def on_show(self):
        """Nạp danh sách ở lần hiển thị đầu tiên hoặc sau khi đổi kết nối."""
        if self._needs_reload:
            if self.sql.is_configured:
                self._reload()
            else:
                self.txt.set_text(NOT_CONNECTED_MESSAGE)

    def _reload(self):
        if not self.require_connection():
            return
        self._needs_reload = False
        self.txt.write("Đang tải danh sách DB ...")
        self.btn_reload.configure(state="disabled")

        def work() -> List[Dict[str, Any]]:
            rows = []
            for name, state, recovery, size_mb, last_full, last_diff, last_log in \
                    self.sql.query(_RECOVERY_OVERVIEW_SQL):
                rows.append({
                    "name": name, "state": state, "recovery": recovery,
                    "size_mb": float(size_mb or 0.0),
                    "last_full": _format_moment(last_full),
                    "last_diff": _format_moment(last_diff),
                    "last_log": _format_moment(last_log),
                })
            return rows

        def loaded(rows: List[Dict[str, Any]]):
            self._rows = rows
            self._apply_filter()
            self.txt.write(f"Đã tải {len(rows)} DB.")

        self.run_async(work, on_success=loaded,
                       on_error=lambda error: self.txt.write(f"[LỖI] {error}"),
                       on_done=lambda: self.btn_reload.configure(state="normal"),
                       name="RecoveryOverview")

    def _apply_filter(self):
        key = (self.ent_search.get() or "").strip().lower()
        replace_rows(self.tree, [
            (row["name"], row["state"], row["recovery"], f'{row["size_mb"]:,.1f}',
             row["last_full"], row["last_diff"], row["last_log"])
            for row in self._rows if not key or key in row["name"].lower()
        ])

    def _selected_dbs(self) -> List[str]:
        names = []
        for item_id in self.tree.selection():
            value = self.tree.set(item_id, "name")
            if value:
                names.append(value)
        return names

    def _apply(self, do_change: bool):
        target = self.cmb_model.get().strip().upper()
        if target not in ("SIMPLE", "FULL", "BULK_LOGGED"):
            self.show_warning("Sai dữ liệu", "Recovery Model phải là SIMPLE, FULL hoặc BULK_LOGGED.")
            return
        databases = [name for name in self._selected_dbs() if name not in SYSTEM_DATABASES]
        if not databases:
            self.show_info("Chưa chọn", "Chọn ít nhất 1 DB (không gồm master/model/msdb/tempdb).")
            return
        if do_change and not self.require_connection():
            return
        if target == "SIMPLE" and not self.ask_ok_cancel(
                "Cảnh báo", "Đổi về SIMPLE sẽ phá chuỗi LOG. Tiếp tục?"):
            return

        scripts = [f"ALTER DATABASE {quote_identifier(name)} SET RECOVERY {target};" for name in databases]
        self.txt.write("===== SCRIPT =====")
        for script in scripts:
            self.txt.write(script)
        self.txt.write("==================")

        if not do_change:
            self.show_info("Script đã sinh", "Bạn có thể copy & chạy trên SSMS.")
            return

        self.btn_execute.configure(state="disabled")

        def work() -> bool:
            ok_all = True
            for script in scripts:
                try:
                    self.sql.execute(script, query_timeout=120)
                    self.txt.write(f"[OK] {script}")           # LogBox tự chuyển về luồng giao diện
                except Exception as error:  # pylint: disable=broad-except
                    ok_all = False
                    self.txt.write(f"[LỖI] {script}\n    → {error}")
            return ok_all

        def finished(ok_all: bool):
            self.txt.write("Hoàn tất.")
            self.admin.emit_event({
                "ts": _now_iso(), "db": "(multiple)", "type": f"RECOVERY→{target}",
                "status": "OK" if ok_all else "FAIL", "note": ""
            })
            if ok_all:
                self.show_info("OK", "Đã đổi Recovery Model.")
            else:
                self.show_warning("Chưa hoàn tất", "Một số lệnh thất bại. Xem chi tiết trong khung log.")
            self._reload()

        self.run_async(work, on_success=finished,
                       on_error=lambda error: self.txt.write(f"[LỖI] {error}"),
                       on_done=lambda: self.btn_execute.configure(state="normal"),
                       name="ChangeRecoveryModel")


# =====================================================================
# Module: Kiểm tra thư mục backup (backup 'model')
# =====================================================================

class FolderPermissionFrame(_AdminModule):
    """
    Kiểm tra quyền ghi thư mục backup bằng cách BACKUP DATABASE [model] (nhẹ).
    - Không đụng DB lớn.
    - Có log chi tiết; thử xp_dirtree; xoá file test nếu xp_cmdshell bật.
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):
        super().__init__(parent, admin)

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="Kiểm tra thư mục backup (backup 'model')",
                     font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, padx=12, pady=(12, 6), sticky="w")

        form = ctk.CTkFrame(self)
        form.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(form, text="Thư mục đích:").grid(row=0, column=0, padx=(8, 6), pady=6, sticky="e")
        self.ent_dir = ctk.CTkEntry(form, placeholder_text=r"VD: E:\SQL_Backup\ hoặc \\server\share\path\\", width=520)
        self.ent_dir.grid(row=0, column=1, padx=(0, 6), pady=6, sticky="ew")
        ctk.CTkButton(form, text="Chọn…", command=self._browse).grid(row=0, column=2, padx=6, pady=6)
        self.btn_run = ctk.CTkButton(form, text="Kiểm tra", fg_color="#22c55e", hover_color="#16a34a",
                                     command=self._run)
        self.btn_run.grid(row=0, column=3, padx=(6, 8), pady=6)

        self.txt = LogBox(self, height=220)
        self.txt.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="nsew")

    def _browse(self):
        path = filedialog.askdirectory(title="Chọn thư mục backup", parent=self.winfo_toplevel())
        if path:
            self.ent_dir.delete(0, "end")
            self.ent_dir.insert(0, _normalize_directory(path.replace("/", "\\")))

    def _run(self):
        base = _normalize_directory(self.ent_dir.get())
        if not base:
            self.show_warning("Thiếu thông tin", "Nhập thư mục backup.")
            return
        if not self.require_connection():
            return
        self.ent_dir.delete(0, "end")
        self.ent_dir.insert(0, base)

        self.txt.clear()
        self.txt.write("=== KIỂM TRA QUYỀN GHI BẰNG DB 'model' ===")
        self.btn_run.configure(state="disabled")
        log = self.txt.write    # LogBox.write gọi được từ luồng nền

        def work() -> Dict[str, Any]:
            with self.sql.connect(query_timeout=300) as conn:
                cursor = conn.cursor()
                try:
                    # 1) Thử xp_dirtree (nếu tắt thì chỉ cảnh báo, không fail)
                    try:
                        cursor.execute("EXEC master..xp_dirtree ?, 1, 1;", (base,))
                        cursor.fetchall()
                        log(f"[OK] xp_dirtree thấy thư mục: {base}")
                    except Exception as error:  # pylint: disable=broad-except
                        log(f"[CHÚ Ý] xp_dirtree lỗi (bỏ qua): {error}")

                    # 2) Tạo file backup test
                    test_name = f"MODEL_PERM_{os.getpid()}_{int(time.time())}.bak"
                    test_path = base + test_name
                    log(f"→ Sinh file test: {test_path}")

                    # 3) BACKUP DATABASE [model] (nhẹ + COPY_ONLY)
                    try:
                        cursor.execute("""
                            BACKUP DATABASE [model]
                            TO DISK = ?
                            WITH COPY_ONLY, INIT, SKIP, CHECKSUM, STATS = 1;
                        """, (test_path,))
                        while cursor.nextset():     # Đọc hết các giai đoạn để lệnh chạy trọn vẹn
                            pass
                        log("[OK] Ghi file test thành công.")
                    except Exception as error:  # pylint: disable=broad-except
                        log(f"[THẤT BẠI] BACKUP model: {error}")
                        return {"ok": False, "note": str(error)}

                    # 4) Xoá file test nếu xp_cmdshell bật (không bắt buộc)
                    try:
                        escaped = test_path.replace('"', '""')
                        cursor.execute("EXEC master..xp_cmdshell ?", (f'del "{escaped}"',))
                        cursor.fetchall()
                        log("[OK] Đã xoá file test bằng xp_cmdshell.")
                    except Exception:  # pylint: disable=broad-except
                        log("[CHÚ Ý] xp_cmdshell tắt/không xoá được — bạn có thể xoá tay file test nếu muốn.")

                    log("[KẾT LUẬN] SQL Server CÓ thể ghi vào thư mục.")
                    return {"ok": True, "note": test_name}
                finally:
                    cursor.close()

        def finished(result: Dict[str, Any]):
            self.admin.emit_event({
                "ts": _now_iso(), "db": "(model)", "type": "TEST-WRITE",
                "status": "OK" if result["ok"] else "FAIL", "note": result["note"]
            })

        self.run_async(work, on_success=finished,
                       on_error=lambda error: self.txt.write(f"[LỖI] {error}"),
                       on_done=lambda: self.btn_run.configure(state="normal"),
                       name="FolderPermission")


# =====================================================================
# Module: Retention cleanup
# =====================================================================

class RetentionCleanupFrame(_AdminModule):
    """
    Xóa file backup quá hạn theo số ngày giữ lại (trên máy đang chạy phần mềm).
    - Có Dry-Run: liệt kê file sẽ xóa, KHÔNG xóa thật.
    - Pattern đuôi file: .bak, .dif, .trn (mặc định, có thể chỉnh).
    - Khi xóa thật luôn hỏi xác nhận lại kèm số tệp sẽ bị xóa.
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):
        super().__init__(parent, admin)

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="Retention cleanup", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )

        form = ctk.CTkFrame(self)
        form.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(form, text="Thư mục gốc:").grid(row=0, column=0, padx=(8, 6), pady=6, sticky="e")
        self.ent_base = ctk.CTkEntry(form, placeholder_text=r"VD: E:\SQL_Backup\ hoặc \\server\share\path\\", width=520)
        self.ent_base.grid(row=0, column=1, padx=(0, 6), pady=6, sticky="ew")
        ctk.CTkButton(form, text="Chọn…", command=self._browse).grid(row=0, column=2, padx=6, pady=6)

        ctk.CTkLabel(form, text="Ngày giữ lại:").grid(row=0, column=3, padx=(12, 6), pady=6, sticky="e")
        self.ent_days = ctk.CTkEntry(form, width=80)
        self.ent_days.insert(0, "14")
        self.ent_days.grid(row=0, column=4, padx=(0, 6), pady=6)

        ctk.CTkLabel(form, text="Pattern:").grid(row=0, column=5, padx=(12, 6), pady=6, sticky="e")
        self.ent_patterns = ctk.CTkEntry(form, width=160)
        self.ent_patterns.insert(0, ".bak,.dif,.trn")
        self.ent_patterns.grid(row=0, column=6, padx=(0, 6), pady=6)

        self.chk_dry = ctk.CTkCheckBox(form, text="Dry-Run (không xóa thật)")
        self.chk_dry.grid(row=0, column=7, padx=(12, 8), pady=6)
        self.chk_dry.select()

        self.btn_run = ctk.CTkButton(form, text="Thực thi", fg_color="#f59e0b", hover_color="#b45309",
                                     command=self._run)
        self.btn_run.grid(row=0, column=8, padx=(8, 8), pady=6)

        self.txt = LogBox(self, height=240, max_lines=5000)
        self.txt.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="nsew")

    def _browse(self):
        path = filedialog.askdirectory(title="Chọn thư mục gốc", parent=self.winfo_toplevel())
        if path:
            self.ent_base.delete(0, "end")
            self.ent_base.insert(0, _normalize_directory(path.replace("/", "\\")))

    def _run(self):
        base = (self.ent_base.get() or "").strip()
        if not base:
            self.show_warning("Thiếu thông tin", "Chọn thư mục gốc.")
            return
        if not os.path.isdir(base):
            self.show_warning("Sai dữ liệu", f"Không tìm thấy thư mục:\n{base}")
            return
        try:
            days = int((self.ent_days.get() or "0").strip())
            if days < 0:
                raise ValueError
        except ValueError:
            self.show_warning("Sai dữ liệu", "Số ngày giữ lại phải là số nguyên ≥ 0.")
            return
        patterns = normalize_extensions(self.ent_patterns.get())
        if not patterns:
            self.show_warning("Sai dữ liệu", "Nhập ít nhất một đuôi tệp, ví dụ: .bak,.dif,.trn\n"
                              "(mỗi đuôi chỉ gồm chữ, số, dấu gạch; không nhận đường dẫn hay ký tự đại diện).")
            return
        dry_run = bool(self.chk_dry.get())

        self.txt.clear()
        self.txt.write(f"=== RETENTION: base={base}, keep_days={days}, patterns={list(patterns)}, dry_run={dry_run} ===")
        self.btn_run.configure(state="disabled")
        log = self.txt.write
        cutoff = time.time() - days * 86400

        def scan() -> List[str]:
            candidates: List[str] = []
            for root, _dirs, files in os.walk(base):
                for file_name in files:
                    if not file_name.lower().endswith(patterns):
                        continue
                    path = os.path.join(root, file_name)
                    try:
                        if os.stat(path).st_mtime < cutoff:
                            candidates.append(path)
                    except OSError as error:
                        log(f"[CẢNH BÁO] Không đọc được: {path} → {error}")
            return candidates

        def scanned(candidates: List[str]):
            if dry_run:
                self.txt.write("• DRY-RUN: Sẽ xóa các file sau:")
                self.txt.write("\n".join("  - " + path for path in candidates) or "  (không có tệp nào)")
                self.txt.write(f"Tổng {len(candidates)} file.")
                self.btn_run.configure(state="normal")
                return
            if not candidates:
                self.txt.write("Không có tệp nào quá hạn.")
                self.btn_run.configure(state="normal")
                return
            # Xóa thật là thao tác không hoàn tác được -> hỏi lại kèm số lượng cụ thể
            if not self.ask_ok_cancel(
                    "Xác nhận xóa",
                    f"Sẽ XÓA VĨNH VIỄN {len(candidates)} tệp backup cũ hơn {days} ngày trong:\n{base}\n\nTiếp tục?"):
                self.txt.write("Đã hủy, không xóa tệp nào.")
                self.btn_run.configure(state="normal")
                return
            self.run_async(lambda: delete(candidates), on_success=deleted, on_error=failed,
                           on_done=lambda: self.btn_run.configure(state="normal"),
                           name="RetentionDelete")

        def delete(candidates: List[str]) -> Tuple[int, int]:
            removed = 0
            for path in candidates:
                try:
                    os.remove(path)
                    removed += 1
                    log("[OK] Xóa: " + path)
                except OSError as error:
                    log(f"[LỖI] Không xóa được {path} → {error}")
            return removed, len(candidates)

        def deleted(result: Tuple[int, int]):
            removed, total = result
            self.txt.write(f"Hoàn tất. Đã xóa {removed}/{total} file.")
            self.admin.emit_event({
                "ts": _now_iso(), "db": "(retention)", "type": "CLEANUP", "status": "OK",
                "note": f"deleted={removed}"
            })

        def failed(error: BaseException):
            self.txt.write(f"[LỖI] {error}")
            self.btn_run.configure(state="normal")

        self.run_async(scan, on_success=scanned, on_error=failed, name="RetentionScan")


# =====================================================================
# Module: Orphan Users
# =====================================================================

class OrphanUsersFrame(_AdminModule):
    """
    Dò user mồ côi (db user không map được login).
    - Liệt kê theo DB user.
    - Sinh script gợi ý ALTER USER ... WITH LOGIN ... (không tự thực thi).
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):
        super().__init__(parent, admin)
        self._rows: List[Tuple[str, str]] = []  # (db, user)

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="Orphan Users", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )

        tool = ctk.CTkFrame(self)
        tool.grid(row=1, column=0, columnspan=2, padx=12, pady=(0, 6), sticky="ew")
        self.btn_scan = ctk.CTkButton(tool, text="↻ Quét orphan users", command=self._scan)
        self.btn_scan.grid(row=0, column=0, padx=6, pady=6)
        ctk.CTkButton(tool, text="Sinh Script gợi ý", command=self._gen_script).grid(row=0, column=1, padx=6, pady=6)

        self.tree, scrollbar = create_table(self, [
            ("db", "Database", 200, "w"),
            ("user", "DB User", 240, "w"),
        ], selectmode="extended")
        self.tree.grid(row=2, column=0, padx=(12, 0), pady=(0, 8), sticky="nsew")
        scrollbar.grid(row=2, column=1, sticky="ns", pady=(0, 8), padx=(0, 12))

        self.txt = LogBox(self, height=200)
        self.txt.grid(row=3, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="nsew")

    def _scan(self):
        if not self.require_connection():
            return
        # Xoá kết quả cũ
        replace_rows(self.tree, [])
        self.txt.clear()
        self._rows = []
        self.txt.write("Đang quét orphan users trên tất cả DB user ...")
        self.btn_scan.configure(state="disabled")
        log = self.txt.write

        def work() -> List[Tuple[str, str]]:
            found: List[Tuple[str, str]] = []
            databases = [row[0] for row in self.sql.query(_USER_DATABASES_SQL)]
            for database in databases:
                try:
                    # Mở connection thẳng vào CSDL đó thay cho câu lệnh USE ghép chuỗi
                    for (user_name,) in self.sql.query(_ORPHAN_USERS_SQL, database=database):
                        found.append((database, user_name))
                except Exception as error:  # pylint: disable=broad-except
                    log(f"[LỖI] {database}: {error}")
            return found

        def finished(found: List[Tuple[str, str]]):
            self._rows = found
            replace_rows(self.tree, found)
            self.txt.write(f"Hoàn tất. Tìm thấy {len(found)} orphan user.")
            self.admin.emit_event({
                "ts": _now_iso(), "db": "(orphan-scan)", "type": "SCAN", "status": "OK",
                "note": f"found={len(found)}"
            })

        self.run_async(work, on_success=finished,
                       on_error=lambda error: self.txt.write(f"[LỖI] {error}"),
                       on_done=lambda: self.btn_scan.configure(state="normal"),
                       name="OrphanScan")

    def _gen_script(self):
        if not self._rows:
            self.show_info("Trống", "Chưa có orphan để sinh script.")
            return
        self.txt.write("===== GỢI Ý SCRIPT =====")
        self.txt.write("-- Thay [server_login] thành login phù hợp rồi chạy trên SSMS")
        for database, user_name in self._rows:
            self.txt.write(f"USE {quote_identifier(database)}; "
                           f"ALTER USER {quote_identifier(user_name)} WITH LOGIN = [server_login];")
        self.txt.write("========================")
        self.admin.emit_event({
            "ts": _now_iso(), "db": "(orphan)", "type": "SCRIPT", "status": "OK",
            "note": f"{len(self._rows)} users"
        })


# =====================================================================
# Module: DBCC CHECKDB
# =====================================================================

class CheckDBFrame(_AdminModule):
    """
    DBCC CHECKDB: chọn DB + chế độ QUICK (PHYSICAL_ONLY) hoặc FULL.
    - Chạy nền, log tóm tắt; không khoá UI.
    """

    def __init__(self, parent, admin: DatabaseAdminFrame):
        super().__init__(parent, admin)

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="DBCC CHECKDB", font=ctk.CTkFont(size=16, weight="bold")).grid(
            row=0, column=0, padx=12, pady=(12, 6), sticky="w"
        )

        form = ctk.CTkFrame(self)
        form.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")

        ctk.CTkLabel(form, text="Database:").grid(row=0, column=0, padx=(8, 6), pady=6, sticky="e")
        self.cmb_db = ctk.CTkComboBox(form, values=[""], width=220, state="readonly")
        self.cmb_db.grid(row=0, column=1, padx=(0, 12), pady=6)

        ctk.CTkLabel(form, text="Chế độ:").grid(row=0, column=2, padx=(8, 6), pady=6, sticky="e")
        self.cmb_mode = ctk.CTkComboBox(form, values=["QUICK (PHYSICAL_ONLY)", "FULL"], width=220,
                                        state="readonly")
        self.cmb_mode.set("QUICK (PHYSICAL_ONLY)")
        self.cmb_mode.grid(row=0, column=3, padx=(0, 12), pady=6)

        self.btn_load = ctk.CTkButton(form, text="↻ Nạp DB", command=self._load_dbs)
        self.btn_load.grid(row=0, column=4, padx=6, pady=6)
        self.btn_run = ctk.CTkButton(form, text="Thực thi", fg_color="#22c55e", hover_color="#16a34a",
                                     command=self._run)
        self.btn_run.grid(row=0, column=5, padx=6, pady=6)

        self.txt = LogBox(self, height=260)
        self.txt.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="nsew")

    def on_show(self):
        """Nạp danh sách DB ở lần hiển thị đầu tiên (không bật hộp thoại nếu chưa kết nối)."""
        if self._needs_reload:
            if self.sql.is_configured:
                self._load_dbs()
            else:
                self.txt.set_text(NOT_CONNECTED_MESSAGE)

    def _load_dbs(self):
        if not self.require_connection():
            return
        self._needs_reload = False
        self.btn_load.configure(state="disabled")

        def loaded(names: List[str]):
            values = names or [""]
            current = self.cmb_db.get()
            self.cmb_db.configure(values=values)
            self.cmb_db.set(current if current in values else values[0])

        self.run_async(lambda: [row[0] for row in self.sql.query(_USER_DATABASES_SQL)],
                       on_success=loaded,
                       on_error=lambda error: self.show_error("Lỗi", str(error)),
                       on_done=lambda: self.btn_load.configure(state="normal"),
                       name="CheckDbList")

    def _run(self):
        if not self.require_connection():
            return
        database = self.cmb_db.get().strip()
        if not database:
            self.show_warning("Thiếu thông tin", "Chọn database.")
            return
        is_quick = "quick" in self.cmb_mode.get().lower()

        self.txt.clear()
        self.txt.write(f"=== DBCC CHECKDB ON [{database}] mode={'PHYSICAL_ONLY' if is_quick else 'FULL'} ===")
        self.txt.write("Đang kiểm tra, có thể mất nhiều phút với CSDL lớn ...")
        self.btn_run.configure(state="disabled")

        sql = f"DBCC CHECKDB ({quote_literal(database)}) WITH NO_INFOMSGS"
        if is_quick:
            sql += ", PHYSICAL_ONLY"
        sql += ";"

        def finished(_result):
            self.txt.write("[OK] DBCC CHECKDB hoàn tất (NO_INFOMSGS).")
            self.admin.emit_event({"ts": _now_iso(), "db": database, "type": "CHECKDB",
                                   "status": "OK", "note": "NO_INFOMSGS"})

        def failed(error: BaseException):
            self.txt.write(f"[LỖI] {error}")
            self.admin.emit_event({"ts": _now_iso(), "db": database, "type": "CHECKDB",
                                   "status": "FAIL", "note": str(error)})

        # query_timeout=0: không giới hạn thời gian vì CHECKDB có thể chạy rất lâu
        self.run_async(lambda: self.sql.execute(sql, query_timeout=0),
                       on_success=finished, on_error=failed,
                       on_done=lambda: self.btn_run.configure(state="normal"),
                       name="CheckDb")
