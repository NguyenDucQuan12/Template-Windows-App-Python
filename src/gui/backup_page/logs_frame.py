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

import datetime as dt
import logging
from typing import Any, Dict, List, Optional

import customtkinter as ctk

from gui.backup_page.base import NOT_CONNECTED_MESSAGE, BackupFrame
from gui.widgets import LogBox, create_table, replace_rows

logger = logging.getLogger(__name__)

ALL_DATABASES = "(Tất cả)"
LIMIT_CHOICES = ("100", "200", "300", "500", "1000")
DEFAULT_LIMIT = 300
_MEDIA_BATCH_SIZE = 200     # số media_set_id tối đa trong một câu IN (...)

_DATABASE_NAMES_SQL = "SELECT name FROM sys.databases ORDER BY name;"


class LogsFrame(BackupFrame):
    """
    Hiển thị lịch sử backup từ SQL Server (msdb):
      - Lọc DB: (Tất cả) hoặc 1 DB
      - Giới hạn số bản ghi
      - Tải msdb dưới nền (thread)
    """

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)

        # Dữ liệu hiện tại theo mã dòng của bảng (để hiện chi tiết khi chọn)
        self._rows_by_item: Dict[str, Dict[str, Any]] = {}
        self.max_rows = DEFAULT_LIMIT
        self._needs_reload = True
        self._load_token = 0        # Bỏ qua kết quả của lượt tải cũ khi người dùng bấm tải liên tiếp

        # ============ Layout: tiêu đề + toolbar, bảng, chi tiết ============
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="Lịch sử sao lưu (msdb)", font=ctk.CTkFont(size=16, weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        self._build_toolbar()
        self._build_table()

    # ----------------- UI: thanh công cụ -----------------

    def _build_toolbar(self):
        bar = ctk.CTkFrame(self)
        bar.grid(row=0, column=0, padx=12, pady=(6, 6), sticky="e")

        ctk.CTkLabel(bar, text="CSDL:").grid(row=0, column=0, padx=(8, 6), pady=6, sticky="e")
        self.cbo_db = ctk.CTkComboBox(bar, values=[ALL_DATABASES], width=240, state="readonly",
                                      command=lambda _value: self.reload())
        self.cbo_db.set(ALL_DATABASES)
        self.cbo_db.grid(row=0, column=1, padx=(0, 8), pady=6, sticky="w")

        ctk.CTkLabel(bar, text="Giới hạn:").grid(row=0, column=2, padx=(16, 6), pady=6, sticky="e")
        self.cbo_limit = ctk.CTkComboBox(bar, values=list(LIMIT_CHOICES), width=100, state="readonly",
                                         command=lambda _value: self.reload())
        self.cbo_limit.set(str(self.max_rows))
        self.cbo_limit.grid(row=0, column=3, padx=(0, 8), pady=6, sticky="w")

        self.btn_reload = ctk.CTkButton(bar, text="↻ Làm mới", command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=4, padx=(8, 8), pady=6, sticky="w")

    # ----------------- UI: bảng & chi tiết -----------------

    def _build_table(self):
        wrap = ctk.CTkFrame(self)
        wrap.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="nsew")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        self.tree, scrollbar = create_table(wrap, [
            ("ts", "THỜI GIAN", 160, "w"),
            ("db", "DATABASE", 180, "w"),
            ("type", "LOẠI", 130, "w"),
            ("size", "KÍCH THƯỚC", 110, "e"),
            ("files", "TỆP TẠO", 520, "w"),
        ], selectmode="browse")
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        scrollbar.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 6))
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.lbl_summary = ctk.CTkLabel(self, text="", anchor="w")
        self.lbl_summary.grid(row=2, column=0, padx=14, pady=(0, 2), sticky="ew")

        # Khung chi tiết: đường dẫn đầy đủ của các tệp thuộc bản backup đang chọn
        self.detail = LogBox(self, height=90, wrap="word")
        self.detail.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Chọn một dòng để xem đầy đủ đường dẫn các tệp backup.")

    # ====================== VÒNG ĐỜI =======================

    def on_show(self):
        """Tải dữ liệu ở lần hiển thị đầu tiên hoặc sau khi đổi kết nối."""
        if not self._needs_reload:
            return
        if self.sql.is_configured:
            self._load_db_list()
            self.reload()
        else:
            self.lbl_summary.configure(text=NOT_CONNECTED_MESSAGE)

    def on_connection_changed(self):
        self._needs_reload = True
        if self.winfo_ismapped():
            self.on_show()

    # ====================== DATA =======================

    def _load_db_list(self):
        """Nạp combobox DB từ sys.databases (luồng nền)."""
        def loaded(names: List[str]):
            values = [ALL_DATABASES] + names
            current = self.cbo_db.get()
            self.cbo_db.configure(values=values)
            self.cbo_db.set(current if current in values else ALL_DATABASES)

        self.run_async(lambda: [row[0] for row in self.sql.query(_DATABASE_NAMES_SQL)],
                       on_success=loaded,
                       on_error=lambda error: logger.warning("Không nạp được danh sách CSDL: %s", error),
                       name="LogsDatabaseList")

    def reload(self, notify: bool = False):
        """
        Tải dữ liệu trong LUỒNG NỀN, xong hiển thị trên luồng giao diện.
        notify=True (người dùng tự bấm): chưa kết nối thì bật hộp thoại nhắc.
        """
        if not self.require_connection(notify=notify):
            self.lbl_summary.configure(text=NOT_CONNECTED_MESSAGE)
            return
        self._needs_reload = False

        # Lấy limit an toàn
        try:
            self.max_rows = max(1, min(5000, int(self.cbo_limit.get())))
        except ValueError:
            self.max_rows = DEFAULT_LIMIT
            self.cbo_limit.set(str(self.max_rows))

        # DB filter (None = tất cả)
        selected = (self.cbo_db.get() or "").strip()
        db_filter = None if (not selected or selected == ALL_DATABASES) else selected
        limit = self.max_rows

        self._load_token += 1
        token = self._load_token
        self.btn_reload.configure(state="disabled")
        self.lbl_summary.configure(text="Đang tải dữ liệu...")

        def loaded(rows: List[Dict[str, Any]]):
            if token == self._load_token:
                self._apply_new_data(rows)

        def failed(error: BaseException):
            if token == self._load_token:
                self.lbl_summary.configure(text="Không tải được lịch sử sao lưu.")
                self.show_error("Lỗi truy vấn msdb", str(error))

        self.run_async(lambda: self._query_history(db_filter, limit),
                       on_success=loaded, on_error=failed,
                       on_done=lambda: self.btn_reload.configure(state="normal"),
                       name="BackupHistory")

    def _query_history(self, db_filter: Optional[str], limit: int) -> List[Dict[str, Any]]:
        """
        Luồng nền: Query msdb.dbo.backupset và backupmediafamily trên CÙNG một connection,
        gom dữ liệu vào list dict.
        """
        sql = f"""
SELECT TOP ({int(limit)})
    bs.backup_finish_date,
    bs.database_name,
    CASE bs.[type]
        WHEN 'D' THEN 'FULL'
        WHEN 'I' THEN 'DIFF'
        WHEN 'L' THEN 'LOG'
        ELSE bs.[type]
    END AS backup_type,
    COALESCE(CAST(bs.compressed_backup_size/1024/1024 AS BIGINT),
             CAST(bs.backup_size/1024/1024 AS BIGINT)) AS size_mb,
    bs.backup_set_id,
    bs.media_set_id,
    bs.is_copy_only
FROM msdb.dbo.backupset AS bs
WHERE ({'bs.database_name = ?' if db_filter else '1=1'})
ORDER BY bs.backup_finish_date DESC;
"""
        params = (db_filter,) if db_filter else ()
        result: List[Dict[str, Any]] = []
        with self.sql.connect(query_timeout=60) as conn:
            cursor = conn.cursor()
            try:
                # 1) Lấy bản ghi backup
                cursor.execute(sql, params)
                for finish, database, backup_type, size_mb, _set_id, media_set_id, copy_only in cursor.fetchall():
                    result.append({
                        "ts": finish,
                        "db": database,
                        "type": backup_type,
                        "size_mb": int(size_mb or 0),
                        "media_set_id": int(media_set_id or 0),
                        "is_copy_only": bool(copy_only),
                        "files": [],
                    })

                # 2) Lấy tệp cho tất cả media_set_id, chia lô để câu lệnh không quá dài
                files_map: Dict[int, List[str]] = {}
                media_ids = sorted({row["media_set_id"] for row in result})
                for start in range(0, len(media_ids), _MEDIA_BATCH_SIZE):
                    chunk = media_ids[start:start + _MEDIA_BATCH_SIZE]
                    placeholders = ",".join("?" * len(chunk))
                    try:
                        cursor.execute(f"""
SELECT media_set_id, physical_device_name, family_sequence_number
FROM msdb.dbo.backupmediafamily
WHERE media_set_id IN ({placeholders})
ORDER BY media_set_id, family_sequence_number;
""", tuple(chunk))
                        for media_id, path, _sequence in cursor.fetchall():
                            files_map.setdefault(int(media_id or 0), []).append(str(path))
                    except Exception as error:  # pylint: disable=broad-except
                        # Không fail toàn bộ: lô này chỉ thiếu thông tin tệp
                        logger.warning("Không đọc được danh sách tệp backup: %s", error)
            finally:
                cursor.close()

        # 3) Gắn files vào result
        for row in result:
            row["files"] = files_map.get(row["media_set_id"], [])
        return result

    # ================== HIỂN THỊ ====================

    def _apply_new_data(self, rows: List[Dict[str, Any]]):
        """Đưa dữ liệu mới lên bảng (luồng giao diện)."""
        self._rows_by_item.clear()
        replace_rows(self.tree, [])
        for row in rows:
            moment = row["ts"]
            moment_text = (moment.strftime("%Y-%m-%d %H:%M:%S") if isinstance(moment, dt.datetime)
                           else str(moment or ""))
            type_text = f"{row['type']}{' (COPY_ONLY)' if row['is_copy_only'] else ''}"
            files_text = "; ".join(row["files"]) or "(không rõ thiết bị/đường dẫn)"
            item_id = self.tree.insert("", "end", values=(
                moment_text, row["db"], type_text, f"{row['size_mb']:,} MB", files_text))
            self._rows_by_item[item_id] = row

        self.lbl_summary.configure(text=f"{len(rows)} bản sao lưu gần nhất (giới hạn {self.max_rows}).")
        self.detail.set_text("Chọn một dòng để xem đầy đủ đường dẫn các tệp backup.")

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        row = self._rows_by_item.get(selection[0]) if selection else None
        if row is None:
            return
        files = row["files"] or ["(không rõ thiết bị/đường dẫn)"]
        self.detail.set_text("\n".join(files))
