"""
Mục "Restore": khôi phục CSDL SQL Server về một thời điểm.

- Mọi truy vấn (đọc lịch sử msdb, RESTORE HEADERONLY cho từng bản backup, tiền kiểm tra chuỗi LSN)
  chạy trong luồng nền trên MỘT connection -> giao diện không còn đứng hình khi chuỗi có nhiều bản LOG.
- Hỏi xác nhận trước khi thực thi vì RESTORE ghi đè dữ liệu và ngắt mọi kết nối tới CSDL đích.
"""
import logging
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import customtkinter as ctk

from gui.backup_page.base import BackupFrame
from gui.widgets import LogBox, create_table, replace_rows
from services.sql_server_session import drain_result_sets, quote_identifier

logger = logging.getLogger(__name__)

_TIMELINE_SQL = r"""
    SELECT
        bs.backup_set_id,
        bs.media_set_id,
        bs.database_name,
        bs.type,                -- D=Full, I=Diff, L=Log
        bs.is_copy_only,
        CONVERT(nvarchar(23), bs.backup_start_date, 121) as start_121,
        CONVERT(nvarchar(23), bs.backup_finish_date, 121) as finish_121,
        bs.first_lsn, bs.last_lsn, bs.differential_base_lsn
    FROM msdb.dbo.backupset bs
    WHERE bs.database_name = ?
      AND bs.backup_start_date IS NOT NULL
      AND bs.backup_finish_date IS NOT NULL
    ORDER BY bs.backup_finish_date ASC
"""

_MEDIA_FILES_SQL = """
    SELECT physical_device_name, family_sequence_number
    FROM msdb.dbo.backupmediafamily
    WHERE media_set_id = ?
    ORDER BY family_sequence_number
"""

_BACKUP_FILES_SQL = """
    SELECT logical_name, file_type, file_number, physical_name
    FROM msdb.dbo.backupfile bf
    WHERE bf.backup_set_id = ?
    ORDER BY file_type, file_number
"""

_KIND_LABELS = {"D": "FULL", "I": "DIFF", "L": "LOG"}


def _parse_moment(text: str) -> datetime:
    """Đổi chuỗi thời gian kiểu 121 của SQL Server (YYYY-MM-DD HH:MM:SS.mmm) sang datetime."""
    return datetime.fromisoformat(text)


class RestoreFrame(BackupFrame):
    """
    Khung khôi phục SQL Server:
      - Đọc lịch sử backup từ msdb (FULL/DIFF/LOG)
      - Tính chain đến STOPAT
      - Tiền kiểm tra RecoveryForkID (normalize) + LSN chain (fallback)
      - Sinh script RESTORE (FULL -> DIFF -> LOG -> STOPAT/RECOVERY)
      - Thực thi bằng autocommit + Database=master (tránh lỗi 226)
    """

    # --- cấu hình chung ---
    DEFAULT_QUERY_TIMEOUT = 30   # giây: cho truy vấn msdb, RESTORE HEADERONLY
    DEFAULT_EXEC_TIMEOUT = 0     # giây: 0 = không giới hạn, cho RESTORE dài
    LOG_TS_FORMAT = "%H:%M:%S"

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)

        # state
        self.current_db: Optional[str] = None
        self.timeline_rows: List[Any] = []  # list các bản ghi backupset đã nạp từ msdb
        self._timeline_token = 0            # bỏ qua kết quả nạp của CSDL cũ khi người dùng đổi CSDL

        # layout
        self.grid_rowconfigure(6, weight=1)
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self, text="Khôi phục dữ liệu (RESTORE)", font=ctk.CTkFont(size=16, weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        # chọn DB
        top = ctk.CTkFrame(self)
        top.grid(row=1, column=0, columnspan=2, padx=12, pady=6, sticky="ew")
        top.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(top, text="CSDL nguồn:").grid(row=0, column=0, padx=(4, 6), pady=6, sticky="e")
        all_dbs = sorted(self.owner.selected_databases)
        self.cbo_db = ctk.CTkComboBox(top, values=all_dbs or [""], width=240,
                                      command=lambda _value: self._on_change_db())
        self.cbo_db.grid(row=0, column=1, padx=(0, 8), pady=6, sticky="w")
        self.cbo_db.set(all_dbs[0] if all_dbs else "")
        self.btn_load = ctk.CTkButton(top, text="Tải lịch sử sao lưu", command=self._on_load_clicked)
        self.btn_load.grid(row=0, column=2, padx=6, pady=6, sticky="w")

        # mục tiêu khôi phục
        target = ctk.CTkFrame(self)
        target.grid(row=2, column=0, columnspan=2, padx=12, pady=6, sticky="ew")
        target.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(target, text="DB đích:").grid(row=0, column=0, padx=(4, 6), pady=6, sticky="e")
        self.ent_target_db = ctk.CTkEntry(target, width=260, placeholder_text="Để trùng DB nguồn nếu muốn ghi đè")
        self.ent_target_db.grid(row=0, column=1, padx=(0, 8), pady=6, sticky="w")

        self.var_overwrite = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(target, text="WITH REPLACE (ghi đè nếu cùng tên)", variable=self.var_overwrite)\
            .grid(row=0, column=2, padx=6, pady=6, sticky="w")

        self.var_relocate = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(target, text="MOVE file sang thư mục mới (khi restore sang DB mới)", variable=self.var_relocate)\
            .grid(row=1, column=1, padx=6, pady=6, sticky="w")

        ctk.CTkLabel(target, text="Data (.mdf/.ndf):").grid(row=1, column=2, padx=(6, 6), pady=6, sticky="e")
        self.ent_data_path = ctk.CTkEntry(target, width=240, placeholder_text=r"VD: D:\SQL_Data\\")
        self.ent_data_path.grid(row=1, column=3, padx=(0, 6), pady=6, sticky="w")

        ctk.CTkLabel(target, text="Log (.ldf):").grid(row=2, column=2, padx=(6, 6), pady=6, sticky="e")
        self.ent_log_path = ctk.CTkEntry(target, width=240, placeholder_text=r"VD: E:\SQL_Log\\")
        self.ent_log_path.grid(row=2, column=3, padx=(0, 6), pady=6, sticky="w")

        # STOPAT
        stopat = ctk.CTkFrame(self)
        stopat.grid(row=3, column=0, columnspan=2, padx=12, pady=6, sticky="ew")
        stopat.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(stopat, text="Thời điểm khôi phục (ISO 2025-09-18T08:06:00):")\
            .grid(row=0, column=0, padx=(4, 6), pady=6, sticky="e")
        self.ent_stopat = ctk.CTkEntry(stopat, width=240,
                                       placeholder_text="VD: 2025-09-18T08:06:00 (để trống = mới nhất)")
        self.ent_stopat.grid(row=0, column=1, padx=(0, 6), pady=6, sticky="w")
        ctk.CTkButton(stopat, text="Kiểm tra STOPAT", command=self.check_stopat)\
            .grid(row=0, column=2, padx=6, pady=6, sticky="w")

        # Timeline
        self.tree, scrollbar = create_table(self, [
            ("kind", "LOẠI", 70, "w"),
            ("start", "START", 170, "w"),
            ("finish", "FINISH", 170, "w"),
            ("copy_only", "COPY_ONLY", 90, "w"),
            ("media_set_id", "MEDIA SET", 100, "w"),
        ], height=12)
        self.tree.grid(row=4, column=0, padx=(12, 0), pady=(0, 8), sticky="nsew")
        scrollbar.grid(row=4, column=1, sticky="ns", pady=(0, 8), padx=(0, 12))

        # Hành động
        actions = ctk.CTkFrame(self)
        actions.grid(row=5, column=0, columnspan=2, padx=12, pady=6, sticky="ew")
        self.btn_script = ctk.CTkButton(actions, text="🧩 Sinh script (SSMS)",
                                        command=lambda: self._do_restore(generate_only=True))
        self.btn_script.grid(row=0, column=0, padx=6, pady=6, sticky="w")
        self.btn_execute = ctk.CTkButton(actions, text="⚙️ Chạy luôn",
                                         command=lambda: self._do_restore(generate_only=False))
        self.btn_execute.grid(row=0, column=1, padx=6, pady=6, sticky="w")

        # Status
        self.status = LogBox(self, height=150)
        self.status.grid(row=6, column=0, columnspan=2, padx=12, pady=(0, 12), sticky="nsew")
        self._info("Chọn DB, nạp mốc từ msdb, nhập STOPAT hoặc chọn mốc trong bảng (chọn log/diff làm gợi ý).")

        self.current_db = self.cbo_db.get().strip() or None
        if self.current_db:
            self.ent_target_db.insert(0, self.current_db)

    # ------------------------ Log helpers (gọi được từ mọi luồng) ------------------------

    def _log(self, s: str):
        self.status.write(s)

    def _log_line(self, level: str, msg: str):
        ts = datetime.now().strftime(self.LOG_TS_FORMAT)
        prefix = {"INFO": "ℹ️", "WARN": "⚠️", "ERR": "✗", "OK": "✓", "DBG": "·"}.get(level.upper(), "·")
        self._log(f"[{ts}] {prefix} {msg}")

    def _info(self, msg):
        self._log_line("INFO", msg)

    def _warn(self, msg):
        self._log_line("WARN", msg)

    def _err(self, msg):
        self._log_line("ERR", msg)

    def _ok(self, msg):
        self._log_line("OK", msg)

    def _clear_log(self):
        self.status.clear()

    # ------------------------ Vòng đời / sự kiện ------------------------

    def on_show(self):
        """Mục Restore được mở: cập nhật danh sách CSDL và nạp lịch sử nếu chưa có."""
        self._refresh_database_choices()
        if self.current_db and self.sql.is_configured and not self.timeline_rows:
            self.load_timeline()

    def on_databases_changed(self):
        self._refresh_database_choices()

    def on_connection_changed(self):
        """Đổi máy chủ: lịch sử đang hiển thị không còn đúng."""
        self._clear_timeline()

    def _refresh_database_choices(self):
        values = sorted(self.owner.selected_databases)
        self.cbo_db.configure(values=values or [""])
        if not self.cbo_db.get().strip() and values:
            self.cbo_db.set(values[0])
            self._on_change_db(load=False)

    def _on_change_db(self, load: bool = True):
        self.current_db = self.cbo_db.get().strip() or None
        self._clear_timeline()
        if self.current_db:
            self.ent_target_db.delete(0, "end")
            self.ent_target_db.insert(0, self.current_db)
            if load and self.sql.is_configured:
                self.load_timeline()

    def _on_load_clicked(self):
        # Người dùng có thể gõ tên CSDL trực tiếp vào ô chọn
        self.current_db = self.cbo_db.get().strip() or None
        self.load_timeline(notify=True)

    # ------------------------ Data (msdb) ------------------------

    def load_timeline(self, notify: bool = False):
        """Truy vấn msdb dựng timeline FULL/DIFF/LOG (cho DB hiện tại) trong luồng nền."""
        self._clear_timeline()
        database = self.current_db
        if not database:
            if notify:
                self.show_warning("Chưa chọn DB", "Hãy chọn CSDL nguồn.")
            return
        if not self.require_connection(notify=notify):
            return

        self._timeline_token += 1
        token = self._timeline_token
        self.btn_load.configure(state="disabled")

        def loaded(rows: List[Any]):
            if token != self._timeline_token:
                return
            self.timeline_rows = rows
            replace_rows(self.tree, [
                (_KIND_LABELS.get(row.type, row.type), row.start_121, row.finish_121,
                 str(row.is_copy_only), str(row.media_set_id))
                for row in rows
            ])
            self._ok(f"Nạp mốc cho [{database}] xong ({len(rows)} bản backup).")

        def failed(error: BaseException):
            if token == self._timeline_token:
                self._err(f"Không nạp được lịch sử sao lưu của [{database}]: {error}")

        self.run_async(
            lambda: self.sql.query(_TIMELINE_SQL, (database,), query_timeout=self.DEFAULT_QUERY_TIMEOUT),
            on_success=loaded, on_error=failed,
            on_done=lambda: self.btn_load.configure(state="normal"),
            name="RestoreTimeline",
        )

    def _clear_timeline(self):
        self._timeline_token += 1
        replace_rows(self.tree, [])
        self.timeline_rows = []

    # -------------------- STOPAT & Kiểm tra --------------------

    def _parse_stopat(self) -> Tuple[bool, Optional[datetime]]:
        """Trả về (hợp lệ, thời điểm). Ô trống = (True, None) nghĩa là khôi phục tới mới nhất."""
        text = self.ent_stopat.get().strip()
        if not text:
            return True, None
        try:
            return True, datetime.fromisoformat(text)
        except ValueError:
            self.show_warning("STOPAT không hợp lệ", "Hãy dùng ISO: 2025-09-18T08:06:00")
            return False, None

    def check_stopat(self):
        """Kiểm tra thời điểm khôi phục có khả dụng với lịch sử backup đã nạp hay không."""
        if not self.current_db:
            self.show_warning("Chưa chọn DB", "Chọn DB trước.")
            return
        if not self.timeline_rows:
            self.show_warning("Chưa có timeline", "Nhấn 'Tải lịch sử sao lưu' trước.")
            return
        valid, stopat = self._parse_stopat()
        if not valid:
            return
        ok, info = self._compute_restore_chain(stopat)
        self._clear_log()
        if ok:
            self._ok("STOPAT hợp lệ. Chuỗi khôi phục xác định:")
            for line in info["summary"]:
                self._log("  " + line)
        else:
            self._err("STOPAT KHÔNG khả dụng: " + info)

    # -------------------- Tính chuỗi khôi phục --------------------

    def _compute_restore_chain(self, stopat):
        """
        Trả:
          (True, {"base": base_row, "diff": diff_row or None, "logs": [rows...], "summary":[...], "final_contains_stopat": bool})
        hoặc (False, "lí do")
        """
        rows = self.timeline_rows
        if not rows:
            return False, "Không có lịch sử backup trong msdb."

        stop_dt = stopat or datetime(9999, 12, 31, 0, 0, 0)

        # 1) FULL non-copy_only trước/bằng STOPAT
        fulls = [r for r in rows if r.type == 'D' and not r.is_copy_only
                 and _parse_moment(r.finish_121) <= stop_dt]
        if not fulls:
            return False, "Không tìm thấy FULL (non COPY_ONLY) trước/bằng STOPAT."
        base = sorted(fulls, key=lambda r: _parse_moment(r.finish_121))[-1]

        # 2) DIFF khớp base (nếu có)
        diffs = [
            r for r in rows
            if r.type == 'I'
            and _parse_moment(r.finish_121) <= stop_dt
            and _parse_moment(r.start_121) > _parse_moment(base.start_121)
            and r.differential_base_lsn == base.first_lsn
        ]
        diff = sorted(diffs, key=lambda r: _parse_moment(r.finish_121))[-1] if diffs else None

        # 3) LOGs nối tiếp
        start_lsn = diff.last_lsn if diff else base.last_lsn
        logs_all = [r for r in rows if r.type == 'L' and r.last_lsn > start_lsn]
        logs_before = [r for r in logs_all if _parse_moment(r.finish_121) < stop_dt]

        def same_day(moment: datetime) -> bool:
            return moment.date() == stop_dt.date()

        logs_cover = [
            r for r in logs_all
            if _parse_moment(r.finish_121) >= stop_dt
            and same_day(_parse_moment(r.start_121))
            and same_day(_parse_moment(r.finish_121))
        ]
        final_log = logs_cover[0] if logs_cover else None

        chosen_logs = logs_before[:]
        final_contains_stopat = False
        if final_log:
            chosen_logs.append(final_log)
            final_contains_stopat = True

        # summary
        summary = [
            f"FULL:   finish={base.finish_121} (media_set={base.media_set_id})",
            f"DIFF:   {(diff.finish_121 if diff else '(none)')} (media_set={diff.media_set_id if diff else 'n/a'})",
            f"LOGS:   {len(chosen_logs)} bản; "
            + ("có bản bao trùm STOPAT" if final_contains_stopat else "không bản bao trùm STOPAT"),
        ]

        return True, {
            "base": base, "diff": diff, "logs": chosen_logs,
            "summary": summary, "final_contains_stopat": final_contains_stopat
        }

    # -------------------- Truy vấn phụ (chạy trong luồng nền, dùng chung một cursor) --------------------

    @staticmethod
    def _from_disk_clause(cursor, media_set_id, missing_files: List[str]) -> str:
        """
        Trả chuỗi: "DISK = N'...'" , "DISK = N'...'"
        - Kiểm tra os.path.exists cho đường dẫn cục bộ/UNC (chỉ để cảnh báo)
        - Bỏ qua URL (không hỗ trợ trong bản này theo yêu cầu)
        """
        cursor.execute(_MEDIA_FILES_SQL, (media_set_id,))
        parts = []
        for row in cursor.fetchall():
            path = str(row.physical_device_name)
            parts.append("DISK = N'" + path.replace("'", "''") + "'")
            # local drive hoặc UNC
            if (re.match(r"^[a-zA-Z]:\\", path) or path.startswith("\\\\")) and not os.path.exists(path):
                missing_files.append(path)
        if not parts:
            raise RuntimeError(f"msdb không còn thông tin tệp của bản backup (media_set_id={media_set_id}).")
        return ", ".join(parts)

    @staticmethod
    def _norm_guid(value):
        if value is None:
            return None
        text = str(value).strip().lower().replace("{", "").replace("}", "").replace("-", "")
        return text or None

    def _extract_header_info(self, cursor, clause: str, media_set_id) -> Dict[str, Any]:
        """
        Gọi RESTORE HEADERONLY để lấy:
          RecoveryForkID, FirstLSN, LastLSN, DatabaseBackupLSN, BackupStart/FinishDate
        """
        cursor.execute(f"RESTORE HEADERONLY FROM {clause}")
        row = cursor.fetchone()
        if row is None:
            raise RuntimeError(f"HEADERONLY không trả dữ liệu (media_set_id={media_set_id}).")

        # Map theo tên cột động
        data = dict(zip([column[0] for column in cursor.description], row))
        # xả resultsets nếu có
        while cursor.nextset():
            pass

        def pick(*names):
            for name in names:
                if name in data:
                    return data[name]
            return None

        return {
            "RecoveryForkID": self._norm_guid(pick("RecoveryForkID", "RecoveryForkId", "RecoveryForkGUID")),
            "FirstLSN": pick("FirstLSN"),
            "LastLSN": pick("LastLSN"),
            "DatabaseBackupLSN": pick("DatabaseBackupLSN"),
            "BackupStartDate": pick("BackupStartDate"),
            "BackupFinishDate": pick("BackupFinishDate"),
        }

    def _preflight_validate_chain(self, cursor, clauses: Dict[int, str], base_row, diff_row, log_rows):
        """
        Xác nhận fork & LSN chain trước khi chạy:
          - Nếu cả hai vế đều có fork → so sánh fork.
          - Nếu một bên thiếu fork → fallback so LSN.
          - Với mỗi LOG: yêu cầu FirstLSN <= currentLSN < LastLSN.
        """
        def header(row):
            return self._extract_header_info(cursor, clauses[row.media_set_id], row.media_set_id)

        def to_int(value):
            try:
                return int(value)
            except (TypeError, ValueError):
                return None

        # FULL
        h_full = header(base_row)
        fork = h_full["RecoveryForkID"]
        current = h_full["LastLSN"]

        # DIFF
        h_diff = None
        if diff_row:
            h_diff = header(diff_row)
            if fork and h_diff["RecoveryForkID"] and h_diff["RecoveryForkID"] != fork:
                return (False, f"DIFF media_set={diff_row.media_set_id} khác fork với FULL "
                               f"({h_diff['RecoveryForkID']} ≠ {fork}).")
            current = h_diff["LastLSN"] or current

        # LOG chain
        checked = 0
        for row in log_rows:
            h_log = header(row)

            # So fork nếu cả 2 có
            if fork and h_log["RecoveryForkID"] and h_log["RecoveryForkID"] != fork:
                return (False, f"LOG media_set={row.media_set_id} khác fork với FULL/DIFF "
                               f"({h_log['RecoveryForkID']} ≠ {fork}).")

            first_lsn = h_log["FirstLSN"]
            last_lsn = h_log["LastLSN"]
            if first_lsn is None or last_lsn is None:
                return (False, f"LOG media_set={row.media_set_id} thiếu First/Last LSN (HEADERONLY).")

            c, f, l = to_int(current), to_int(first_lsn), to_int(last_lsn)
            if None not in (c, f, l):
                connected = f <= c < l
            else:
                # fallback so sánh chuỗi
                connected = str(first_lsn) <= str(current) < str(last_lsn)
            if not connected:
                return (False, f"LOG media_set={row.media_set_id} không nối được LSN "
                               f"(FirstLSN={first_lsn}, LastLSN={last_lsn}, currentLSN={current}).")

            current = last_lsn
            checked += 1

        return (True, {
            "full_fork": fork or "(unknown/null)",
            "full_last_lsn": h_full["LastLSN"],
            "diff_last_lsn": (h_diff or {}).get("LastLSN"),
            "logs_checked": checked,
            "end_lsn": current,
        })

    @staticmethod
    def _build_move_clause(cursor, backup_set_id, target_db: str, data_path: str, log_path: str) -> str:
        """Sinh mệnh đề MOVE khi restore sang DB mới và người dùng chọn chuyển tệp sang thư mục khác."""
        cursor.execute(_BACKUP_FILES_SQL, (backup_set_id,))
        parts = []
        data_index = 1
        log_index = 1
        for row in cursor.fetchall():
            logical = str(row.logical_name).replace("'", "''")
            if row.file_type == 'L':
                base_path = os.path.join(log_path, f"{target_db}_log" + ("" if log_index == 1 else f"_{log_index}"))
                destination = (base_path + ".ldf").replace("'", "''")
                log_index += 1
            else:
                base_path = os.path.join(data_path, f"{target_db}" + ("" if data_index == 1 else f"_{data_index}"))
                destination = (base_path + (".mdf" if data_index == 1 else ".ndf")).replace("'", "''")
                data_index += 1
            parts.append(f"MOVE N'{logical}' TO N'{destination}'")
        return (", " + ", ".join(parts)) if parts else ""

    # -------------------- Sinh script RESTORE & Thực thi --------------------

    @staticmethod
    def _build_script(source_db: str, target_db: str, overwrite: bool, move_clause: str, stopat,
                      from_base: str, from_diff: Optional[str], from_logs: List[str],
                      final_contains_stopat: bool) -> str:
        """Dựng script RESTORE hoàn chỉnh (hàm thuần, không truy vấn)."""
        quoted_target = quote_identifier(target_db)
        use_checksum = True
        stats_n = 5
        checksum = "CHECKSUM, " if use_checksum else ""

        lines = ["SET NOCOUNT ON;", "USE master;", ""]
        if target_db == source_db:
            escaped_target = target_db.replace("'", "''")
            lines += [
                f"-- Ensure SINGLE_USER on [{escaped_target}] for overwrite",
                f"IF DB_ID(N'{escaped_target}') IS NOT NULL",
                "BEGIN",
                f"  ALTER DATABASE {quoted_target} SET SINGLE_USER WITH ROLLBACK IMMEDIATE;",
                "END",
                ""
            ]

        # FULL
        options = []
        if use_checksum:
            options.append("CHECKSUM")
        options.append(f"STATS = {stats_n}")
        if overwrite:
            options.append("REPLACE")
        options.append("NORECOVERY")
        lines.append("-- RESTORE FULL")
        lines.append(f"RESTORE DATABASE {quoted_target} FROM {from_base}")
        lines.append(f"WITH {', '.join(options)}{move_clause};\n")

        # DIFF
        if from_diff:
            lines.append("-- RESTORE DIFF")
            lines.append(f"RESTORE DATABASE {quoted_target} FROM {from_diff}")
            lines.append(f"WITH {checksum}STATS = {stats_n}, NORECOVERY;\n")

        # LOGs
        if from_logs:
            last_index = len(from_logs) - 1
            for index, from_log in enumerate(from_logs):
                final = index == last_index
                if final and final_contains_stopat and stopat is not None:
                    lines.append("-- RESTORE LOG (final, STOPAT)")
                    lines.append(f"RESTORE LOG {quoted_target} FROM {from_log}")
                    lines.append(f"WITH {checksum}STATS = {stats_n}, "
                                 f"STOPAT = '{stopat.isoformat(sep=' ')}', RECOVERY;\n")
                elif final and not final_contains_stopat:
                    lines.append("-- RESTORE LOG (final)")
                    lines.append(f"RESTORE LOG {quoted_target} FROM {from_log}")
                    lines.append(f"WITH {checksum}STATS = {stats_n}, RECOVERY;\n")
                else:
                    lines.append("-- RESTORE LOG")
                    lines.append(f"RESTORE LOG {quoted_target} FROM {from_log}")
                    lines.append(f"WITH {checksum}STATS = {stats_n}, NORECOVERY;\n")
        else:
            lines.append("-- No LOGs selected -> RECOVERY at FULL/DIFF")
            lines.append(f"RESTORE DATABASE {quoted_target} WITH RECOVERY;\n")

        if target_db == source_db:
            lines += [
                f"-- Back to MULTI_USER on [{target_db}]",
                f"ALTER DATABASE {quoted_target} SET MULTI_USER;"
            ]
        return "\n".join(lines)

    def _prepare_restore(self, source_db: str, chain: Dict[str, Any], target_db: str, overwrite: bool,
                         relocate: bool, data_path: str, log_path: str, stopat) -> Dict[str, Any]:
        """
        Luồng nền: đọc danh sách tệp, tiền kiểm tra chuỗi backup và dựng script.
        Mọi truy vấn dùng chung một connection (autocommit, Database=master).
        """
        missing: List[str] = []
        clauses: Dict[int, str] = {}
        base, diff, logs = chain["base"], chain["diff"], chain["logs"]

        with self.sql.connect(query_timeout=self.DEFAULT_QUERY_TIMEOUT) as conn:
            cursor = conn.cursor()
            try:
                for row in [base] + ([diff] if diff else []) + list(logs):
                    if row.media_set_id not in clauses:
                        clauses[row.media_set_id] = self._from_disk_clause(cursor, row.media_set_id, missing)

                # MOVE clause (khi restore sang DB mới + relocate)
                move_clause = ""
                if target_db != source_db and relocate:
                    move_clause = self._build_move_clause(cursor, base.backup_set_id, target_db,
                                                          data_path, log_path)

                # Preflight kiểm tra fork/LSN chain (an toàn)
                preflight_ok, preflight_info = self._preflight_validate_chain(cursor, clauses, base, diff, logs)
            finally:
                cursor.close()

        script = self._build_script(
            source_db, target_db, overwrite, move_clause, stopat,
            from_base=clauses[base.media_set_id],
            from_diff=clauses[diff.media_set_id] if diff else None,
            from_logs=[clauses[row.media_set_id] for row in logs],
            final_contains_stopat=chain["final_contains_stopat"],
        )
        return {"script": script, "missing": missing, "preflight_ok": preflight_ok,
                "preflight_info": preflight_info}

    def _do_restore(self, generate_only: bool):
        """Sinh script (và chạy nếu generate_only=False) với preflight kiểm tra an toàn."""
        source_db = self.current_db
        if not source_db:
            self.show_warning("Chưa chọn DB", "Chọn DB nguồn trước.")
            return
        if not self.require_connection():
            return
        if not self.timeline_rows:
            self.show_warning("Chưa có timeline", "Nhấn 'Tải lịch sử sao lưu' trước.")
            return

        valid, stopat = self._parse_stopat()
        if not valid:
            return
        ok, chain = self._compute_restore_chain(stopat)
        if not ok:
            self._clear_log()
            self._err("STOPAT không khả dụng: " + chain)
            return

        # Input người dùng
        target_db = self.ent_target_db.get().strip() or source_db
        overwrite = bool(self.var_overwrite.get())
        relocate = bool(self.var_relocate.get())
        data_path = self.ent_data_path.get().strip()
        log_path = self.ent_log_path.get().strip()
        if target_db != source_db and relocate and (not data_path or not log_path):
            self.show_warning("Thiếu thông tin", "Nhập thư mục Data và Log khi chọn MOVE file sang thư mục mới.")
            return

        self._clear_log()
        self._info("Đang kiểm tra chuỗi backup trên máy chủ ...")
        self._set_actions_state("disabled")

        def prepared(result: Dict[str, Any]):
            if result["missing"]:
                self._warn("Thiếu các tệp backup (client không thấy). "
                           "Nếu đường dẫn là của SQL Server thì vẫn có thể chạy ok:")
                for path in result["missing"]:
                    self._log("  - " + path)

            self._info("— SUMMARY —")
            for line in chain["summary"]:
                self._log("  " + line)
            if not result["preflight_ok"]:
                self._err("Preflight FAIL: " + result["preflight_info"])
                self.show_error("Chuỗi backup không hợp lệ", result["preflight_info"])
                return
            info = result["preflight_info"]
            self._ok(f"Preflight OK: fork={info['full_fork']}, logs_checked={info['logs_checked']}")

            # Hiển thị script
            self._info("— SCRIPT —")
            self._log(result["script"])

            if generate_only:
                self.show_info("Script sẵn sàng",
                               "Script đã hiển thị trong ô trạng thái.\nCopy và dán vào SSMS để chạy.")
                return
            self._confirm_and_execute(result["script"], source_db, target_db, overwrite)

        def failed(error: BaseException):
            self._err(f"Không chuẩn bị được lệnh khôi phục: {error}")
            self.show_error("Lỗi khôi phục", str(error))

        self.run_async(
            lambda: self._prepare_restore(source_db, chain, target_db, overwrite, relocate,
                                          data_path, log_path, stopat),
            on_success=prepared, on_error=failed,
            on_done=lambda: self._set_actions_state("normal"),
            loading=True, name="RestorePrepare",
        )

    def _set_actions_state(self, state: str):
        self.btn_script.configure(state=state)
        self.btn_execute.configure(state=state)

    def _confirm_and_execute(self, script: str, source_db: str, target_db: str, overwrite: bool):
        """Hỏi xác nhận rồi thực thi script RESTORE trong luồng nền."""
        if target_db == source_db:
            warning = (f"CSDL [{target_db}] sẽ bị GHI ĐÈ và mọi kết nối đang mở tới nó sẽ bị ngắt.\n"
                       "Dữ liệu sau thời điểm khôi phục sẽ mất.")
        elif overwrite:
            warning = f"Nếu CSDL [{target_db}] đã tồn tại, nó sẽ bị GHI ĐÈ (WITH REPLACE)."
        else:
            warning = f"Dữ liệu sẽ được khôi phục vào CSDL [{target_db}]."
        if not self.ask_yes_no("Xác nhận khôi phục", f"{warning}\n\nBạn có chắc chắn muốn chạy lệnh RESTORE không?"):
            self._info("Đã hủy, không thực thi lệnh RESTORE.")
            return

        self._info("Đang thực thi RESTORE, vui lòng chờ ...")
        self._set_actions_state("disabled")

        def execute() -> Optional[tuple]:
            # Thực thi (autocommit + master); không giới hạn thời gian vì RESTORE có thể rất lâu
            with self.sql.connect(query_timeout=self.DEFAULT_EXEC_TIMEOUT) as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute(script)
                    # Xả hết result-sets để batch chạy trọn vẹn
                    drain_result_sets(cursor)
                    # Kiểm chứng trạng thái
                    cursor.execute(
                        "SELECT state_desc, recovery_model_desc, user_access_desc "
                        "FROM sys.databases WHERE name = ?", (target_db,))
                    row = cursor.fetchone()
                    return tuple(row) if row else None
                finally:
                    cursor.close()

        def restored(state: Optional[tuple]):
            if state:
                self._ok(f"[{target_db}] state={state[0]}, recovery={state[1]}, access={state[2]}")
            self.show_info("Khôi phục thành công", f"CSDL {target_db} đã được khôi phục về thời gian chỉ định")

        def failed(error: BaseException):
            # Lấy thông tin lỗi sâu
            message = str(error)
            self._err(f"Lỗi ODBC/SQL: {message}")
            if "4330" in message:
                self._err("Mã 4330: Recovery path không khớp (fork/LSN). Hãy xem phần SUMMARY & Preflight.")
            elif "226" in message:
                self._err("Mã 226: ALTER DATABASE không được phép trong multi-statement transaction. "
                          "Hãy đảm bảo autocommit + Database=master (đã áp dụng).")
            self.show_error("Lỗi khôi phục", message)

        self.run_async(execute, on_success=restored, on_error=failed,
                       on_done=lambda: self._set_actions_state("normal"),
                       loading=True, name="RestoreExecute")
