# -*- coding: utf-8 -*-
"""
MonitorFrame - mục "Giám sát" của trang Cơ sở dữ liệu
-------------------------------------------------------------------------------
Năm thẻ, mỗi thẻ nạp dữ liệu ở LUỒNG NỀN khi được mở lần đầu (hoặc sau khi đổi kết nối):

  1. Backup tự động     : SQL Server có Agent không, Agent có chạy không, job nào đang tự sao lưu;
                          từng CSDL có được sao lưu theo lịch hay không (kể cả khi lịch nằm ở
                          Windows Task Scheduler / phần mềm ngoài) và cảnh báo khi lịch đã dừng.
  2. Lịch sử job        : các lần chạy job của SQL Server Agent, lọc theo job / chỉ lần lỗi.
  3. Nhật ký SQL Server : đọc error log của SQL Server và của Agent, lọc nhanh theo chủ đề, tìm
                          theo chữ, chọn tệp lưu trữ, xuất ra tệp.
  4. Sức khỏe CSDL      : trạng thái, dung lượng, mức dùng tệp log, DBCC CHECKDB gần nhất, trang hỏng,
                          tùy chọn rủi ro, dung lượng trống của ổ đĩa.
  5. Đang chạy          : các yêu cầu đang được máy chủ xử lý, tiến độ BACKUP/RESTORE/DBCC, phiên
                          nào đang bị chặn; có thể tự làm mới mỗi 5 giây.

Toàn bộ truy vấn nằm trong services/sql_server_monitor.py và CHỈ ĐỌC. Ở đây chỉ có phần hiển thị.
Mật khẩu xuất hiện trong dòng lệnh/câu SQL đã được che (***) trước khi tới giao diện hay tệp xuất.
"""
from __future__ import annotations

import csv
import datetime as dt
import logging
import os
from tkinter import filedialog
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import customtkinter as ctk

from gui.backup_page.base import NOT_CONNECTED_MESSAGE, BackupFrame
from gui.dpi import flush_pending_scaling
from gui.widgets import LogBox, create_table
from services import sql_server_monitor as monitor
from services.sql_server_session import describe_sql_error

logger = logging.getLogger(__name__)

# Màu nền của dòng theo mức độ (bảng có nền trắng)
ROW_COLORS = {
    monitor.SEVERITY_CRITICAL: "#fecaca",
    monitor.SEVERITY_WARNING: "#fef3c7",
    monitor.SEVERITY_INFO: "#e0f2fe",
}
SEVERITY_LABELS = {
    monitor.SEVERITY_CRITICAL: "Nghiêm trọng",
    monitor.SEVERITY_WARNING: "Cảnh báo",
    monitor.SEVERITY_INFO: "Thông tin",
    monitor.SEVERITY_OK: "Đạt",
}
AUTO_REFRESH_MS = 5000


class ReadBox(LogBox):
    """
    Khung chỉ đọc cho phần tóm tắt/chi tiết: luôn hiển thị từ dòng ĐẦU
    (LogBox mặc định cuộn xuống cuối như một khung nhật ký).
    """

    def set_text(self, text: str, color: Optional[str] = None, *, scroll_to_end: bool = False) -> None:
        super().set_text(text, color, scroll_to_end=scroll_to_end)


def configure_severity_tags(tree) -> None:
    """Khai báo màu nền cho các dòng được gắn thẻ mức độ."""
    for severity, color in ROW_COLORS.items():
        tree.tag_configure(severity, background=color)


def csv_safe(value: Any) -> Any:
    """
    Chống "CSV injection": ô bắt đầu bằng = + - @ sẽ bị Excel hiểu là công thức. Nhật ký máy chủ có
    thể chứa chuỗi do người ngoài gửi tới (tên đăng nhập sai...), nên thêm dấu nháy phía trước.
    """
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def export_rows(page: BackupFrame, default_name: str, headings: Sequence[str],
                rows: Iterable[Sequence[Any]]) -> None:
    """Hỏi nơi lưu rồi ghi các dòng ra tệp CSV (UTF-8 có BOM để Excel đọc đúng tiếng Việt)."""
    rows = [list(row) for row in rows]
    if not rows:
        page.show_info("Xuất tệp", "Chưa có dữ liệu để xuất.")
        return
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = filedialog.asksaveasfilename(
        parent=page.winfo_toplevel(), title="Xuất ra tệp CSV", defaultextension=".csv",
        initialfile=f"{default_name}_{stamp}.csv",
        filetypes=[("CSV (mở bằng Excel)", "*.csv"), ("Tất cả tệp", "*.*")])
    if not path:
        return
    try:
        with open(path, "w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headings)
            for row in rows:
                writer.writerow([csv_safe(value) for value in row])
    except OSError as error:
        logger.error("Không ghi được tệp xuất %s: %s", path, error)
        page.show_error("Xuất tệp", f"Không ghi được tệp:\n{path}\n\n{error}")
        return
    page.show_info("Xuất tệp", f"Đã lưu {len(rows)} dòng vào:\n{path}")


# =====================================================================
# Khung chính
# =====================================================================

class MonitorFrame(BackupFrame):
    """Khung "Giám sát": thanh chọn thẻ phía trên, nội dung thẻ phía dưới (tạo khi mở lần đầu)."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._tab_classes: Dict[str, Callable[[Any, Any], "_MonitorTab"]] = {
            "Backup tự động": AutoBackupTab,
            "Lịch sử job": JobHistoryTab,
            "Nhật ký SQL Server": ErrorLogTab,
            "Sức khỏe CSDL": HealthTab,
            "Đang chạy": ActivityTab,
        }
        self._tabs: Dict[str, "_MonitorTab"] = {}
        self._active = ""

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=12, pady=(12, 6), sticky="ew")
        ctk.CTkLabel(header, text="Giám sát SQL Server", font=ctk.CTkFont(size=18, weight="bold"))\
            .pack(side="left")
        self.tab_selector = ctk.CTkSegmentedButton(header, values=list(self._tab_classes),
                                                   command=self._show_tab)
        self.tab_selector.pack(side="right")

        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=1, column=0, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        first = next(iter(self._tab_classes))
        self.tab_selector.set(first)
        self._show_tab(first)

    def _show_tab(self, title: str) -> None:
        """Hiện thẻ `title`, tạo nó nếu chưa có."""
        if title == self._active or title not in self._tab_classes:
            return
        previous = self._tabs.get(self._active)
        if previous is not None:
            previous.grid_forget()
            previous.on_hide()
        if title not in self._tabs:
            try:
                self._tabs[title] = self._tab_classes[title](self.content, self.owner)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Không tạo được thẻ giám sát %s", title)
                self.show_error("Lỗi", f"Không mở được thẻ \"{title}\".\nXem tệp log để biết chi tiết.")
                self.tab_selector.set(self._active)
                if previous is not None:
                    previous.grid(row=0, column=0, sticky="nsew")
                return
        tab = self._tabs[title]
        flush_pending_scaling(self)     # Xem gui/dpi.py: thẻ đang ẩn có thể còn chờ co giãn
        tab.grid(row=0, column=0, sticky="nsew")
        self._active = title
        tab.on_show()

    def on_show(self):
        """Mục Giám sát được mở: thẻ đang hiển thị nạp dữ liệu nếu cần."""
        tab = self._tabs.get(self._active)
        if tab is not None:
            tab.on_show()

    def on_hide(self):
        """Người dùng rời mục Giám sát: dừng việc tự làm mới của thẻ đang hiển thị."""
        tab = self._tabs.get(self._active)
        if tab is not None:
            tab.on_hide()

    def on_connection_changed(self):
        """Kết nối SQL Server vừa thay đổi: mọi thẻ nạp lại ở lần hiển thị kế tiếp."""
        for tab in self._tabs.values():
            tab.on_connection_changed()
        if self.winfo_ismapped():
            self.on_show()


class _MonitorTab(BackupFrame):
    """
    Lớp cơ sở của một thẻ giám sát.
    Lớp con cài đặt:  collect() -> tham số đọc từ widget (chạy trên luồng giao diện)
                      fetch(params) -> dữ liệu (chạy ở LUỒNG NỀN, không chạm widget)
                      render(result) -> đưa dữ liệu lên giao diện
    """

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page, fg_color="transparent")
        self._needs_reload = True
        self._load_token = 0        # Bỏ qua kết quả của lượt tải cũ khi người dùng bấm tải liên tiếp
        self._busy_widgets: List[Any] = []
        self.lbl_status: Optional[ctk.CTkLabel] = None

    # ----------------------------------------------------------- vòng đời
    def on_show(self):
        if self._needs_reload:
            self.reload()

    def on_connection_changed(self):
        self._needs_reload = True

    # ------------------------------------------------------------ tiện ích
    def set_status(self, text: str) -> None:
        """Ghi một dòng trạng thái ngắn (không làm gì nếu thẻ không có nhãn trạng thái)."""
        if self.lbl_status is not None:
            self.lbl_status.configure(text=text)

    def set_busy(self, busy: bool) -> None:
        """Khóa/mở các nút trong lúc đang tải để không bấm chồng lượt."""
        for widget in self._busy_widgets:
            widget.configure(state="disabled" if busy else "normal")

    def toolbar(self, row: int = 0) -> ctk.CTkFrame:
        """Thanh công cụ nằm ngang ở đầu thẻ."""
        bar = ctk.CTkFrame(self)
        bar.grid(row=row, column=0, padx=12, pady=(0, 6), sticky="ew")
        return bar

    # -------------------------------------------------------------- tải dữ liệu
    def collect(self) -> Any:
        """Đọc tham số từ các widget (luồng giao diện). Trả None để hủy lượt tải."""
        return ()

    def fetch(self, params: Any) -> Any:
        """Lấy dữ liệu từ máy chủ (LUỒNG NỀN)."""
        raise NotImplementedError

    def render(self, result: Any) -> None:
        """Hiển thị dữ liệu (luồng giao diện)."""
        raise NotImplementedError

    def failed(self, error: BaseException) -> None:
        """Hiển thị lỗi tải dữ liệu."""
        self.set_status("Không tải được dữ liệu: " + describe_sql_error(error).splitlines()[0])

    def reload(self, notify: bool = False) -> None:
        """
        Tải lại dữ liệu ở luồng nền. notify=True (người dùng tự bấm): chưa kết nối thì bật hộp thoại
        nhắc; khi tự nạp lúc mở thẻ thì chỉ ghi dòng nhắc, không làm phiền bằng hộp thoại.
        """
        if not self.require_connection(notify=notify):
            self.set_status(NOT_CONNECTED_MESSAGE)
            return
        params = self.collect()
        if params is None:
            return
        self._needs_reload = False
        self._load_token += 1
        token = self._load_token
        self.set_busy(True)
        self.set_status("Đang tải dữ liệu từ máy chủ...")

        def loaded(result: Any) -> None:
            if token == self._load_token:
                self.render(result)

        def failed(error: BaseException) -> None:
            if token == self._load_token:
                self.failed(error)

        def finished() -> None:
            if token == self._load_token:
                self.set_busy(False)

        self.run_async(lambda: self.fetch(params), on_success=loaded, on_error=failed,
                       on_done=finished, name=type(self).__name__)


# =====================================================================
# Thẻ 1: Backup tự động
# =====================================================================

class AutoBackupTab(_MonitorTab):
    """SQL Server có đang tự sao lưu không? Agent, job sao lưu, từng CSDL, tác vụ Windows."""

    WINDOW_CHOICES = ("7", "14", "30", "60", "90")
    JOBS_TITLE = "Job của SQL Server Agent"
    TASKS_TITLE = "Tác vụ Windows Task Scheduler (máy này)"

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._overview: Optional[monitor.BackupOverview] = None
        self._database_items: Dict[str, monitor.DatabaseBackupStatus] = {}
        self._job_items: Dict[str, monitor.AgentJob] = {}
        self._task_items: Dict[str, monitor.WindowsTask] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=3)
        self.grid_rowconfigure(3, weight=2)

        bar = self.toolbar()
        ctk.CTkLabel(bar, text="Xét các bản sao lưu trong").grid(row=0, column=0, padx=(10, 6), pady=6)
        self.cbo_window = ctk.CTkComboBox(bar, values=list(self.WINDOW_CHOICES), width=80,
                                          state="readonly", command=lambda _value: self.reload())
        self.cbo_window.set("30")
        self.cbo_window.grid(row=0, column=1, pady=6)
        ctk.CTkLabel(bar, text="ngày gần đây").grid(row=0, column=2, padx=(6, 12), pady=6)
        self.btn_reload = ctk.CTkButton(bar, text="↻ Kiểm tra lại", width=130,
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=3, padx=6, pady=6)
        self.btn_export = ctk.CTkButton(bar, text="Xuất CSV", width=100, command=self._export)
        self.btn_export.grid(row=0, column=4, padx=6, pady=6)
        self.lbl_status = ctk.CTkLabel(bar, text="", anchor="w")
        self.lbl_status.grid(row=0, column=5, padx=12, pady=6, sticky="ew")
        bar.grid_columnconfigure(5, weight=1)
        self._busy_widgets = [self.btn_reload]

        # Kết luận
        self.summary = ReadBox(self, height=132, wrap="word")
        self.summary.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")
        self.summary.set_text("Kết nối SQL Server rồi bấm \"Kiểm tra lại\" để biết máy chủ có đang "
                              "tự sao lưu hay không.")

        # Bảng tình trạng từng CSDL
        database_box = ctk.CTkFrame(self)
        database_box.grid(row=2, column=0, padx=12, pady=(0, 6), sticky="nsew")
        database_box.grid_rowconfigure(1, weight=1)
        database_box.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(database_box, text="Tình trạng sao lưu của từng cơ sở dữ liệu",
                     font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=10, pady=(6, 2), sticky="w")
        self.tree_databases, scrollbar = create_table(database_box, [
            ("name", "CSDL", 130, "w"),
            ("recovery", "Recovery", 80, "center"),
            ("full", "FULL gần nhất", 140, "center"),
            ("diff", "DIFF gần nhất", 140, "center"),
            ("log", "LOG gần nhất", 140, "center"),
            ("automatic", "Sao lưu tự động?", 290, "w"),
            ("verdict", "Đánh giá", 250, "w"),
        ])
        self.tree_databases.grid(row=1, column=0, padx=(8, 0), pady=(0, 8), sticky="nsew")
        scrollbar.grid(row=1, column=1, padx=(0, 8), pady=(0, 8), sticky="ns")
        configure_severity_tags(self.tree_databases)
        self.tree_databases.bind("<<TreeviewSelect>>", self._on_database_selected)

        # Hàng dưới: nguồn thực hiện sao lưu tự động. Hai bảng dùng chung một chỗ (chọn bằng nút gạt)
        # để mỗi bảng có đủ bề ngang cho các cột.
        lower = ctk.CTkFrame(self)
        lower.grid(row=3, column=0, padx=12, pady=(0, 6), sticky="nsew")
        lower.grid_rowconfigure(1, weight=1)
        lower.grid_columnconfigure(1, weight=1)
        self.source_selector = ctk.CTkSegmentedButton(
            lower, values=[self.JOBS_TITLE, self.TASKS_TITLE], command=self._on_source_chosen)
        self.source_selector.grid(row=0, column=0, padx=10, pady=(8, 4), sticky="w")
        self.lbl_sources = ctk.CTkLabel(lower, text="", anchor="w")
        self.lbl_sources.grid(row=0, column=1, padx=(6, 10), pady=(8, 4), sticky="ew")

        self.job_box = ctk.CTkFrame(lower, fg_color="transparent")
        self.job_box.grid_rowconfigure(0, weight=1)
        self.job_box.grid_columnconfigure(0, weight=1)
        self.tree_jobs, scrollbar = create_table(self.job_box, [
            ("name", "Job", 220, "w"),
            ("backup", "Sao lưu?", 80, "center"),
            ("enabled", "Bật", 60, "center"),
            ("targets", "CSDL đích", 150, "w"),
            ("schedule", "Lịch", 260, "w"),
            ("last", "Lần chạy gần nhất", 150, "center"),
            ("outcome", "Kết quả", 100, "center"),
            ("next", "Lần chạy kế tiếp", 150, "center"),
        ])
        self.tree_jobs.grid(row=0, column=0, padx=(8, 0), pady=(0, 8), sticky="nsew")
        scrollbar.grid(row=0, column=1, padx=(0, 8), pady=(0, 8), sticky="ns")
        configure_severity_tags(self.tree_jobs)
        self.tree_jobs.bind("<<TreeviewSelect>>", self._on_job_selected)

        self.task_box = ctk.CTkFrame(lower, fg_color="transparent")
        self.task_box.grid_rowconfigure(0, weight=1)
        self.task_box.grid_columnconfigure(0, weight=1)
        self.tree_tasks, scrollbar = create_table(self.task_box, [
            ("name", "Tác vụ", 200, "w"),
            ("state", "Trạng thái", 90, "center"),
            ("last", "Lần chạy gần nhất", 150, "center"),
            ("result", "Kết quả lần chạy gần nhất", 430, "w"),
            ("next", "Lần chạy kế tiếp", 150, "center"),
            ("run_as", "Chạy bằng", 130, "w"),
        ])
        self.tree_tasks.grid(row=0, column=0, padx=(8, 0), pady=(0, 8), sticky="nsew")
        scrollbar.grid(row=0, column=1, padx=(0, 8), pady=(0, 8), sticky="ns")
        configure_severity_tags(self.tree_tasks)
        self.tree_tasks.bind("<<TreeviewSelect>>", self._on_task_selected)

        self._source_chosen_by_user = False
        self.source_selector.set(self.JOBS_TITLE)
        self._show_source(self.JOBS_TITLE)

        # Chi tiết của dòng đang chọn
        self.detail = ReadBox(self, height=96, wrap="word")
        self.detail.grid(row=4, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Chọn một dòng ở các bảng trên để xem chi tiết.")

    def _on_source_chosen(self, title: str) -> None:
        """Người dùng tự chọn bảng: từ đây không tự chuyển bảng sau mỗi lần kiểm tra nữa."""
        self._source_chosen_by_user = True
        self._show_source(title)

    def _show_source(self, title: str) -> None:
        """Hiện bảng job của Agent hoặc bảng tác vụ Windows."""
        shown, hidden = (self.job_box, self.task_box) if title == self.JOBS_TITLE \
            else (self.task_box, self.job_box)
        hidden.grid_forget()
        shown.grid(row=1, column=0, columnspan=2, sticky="nsew")

    # ------------------------------------------------------------ tải dữ liệu
    def collect(self):
        try:
            return int(self.cbo_window.get())
        except ValueError:
            self.cbo_window.set("30")
            return 30

    def fetch(self, params):
        overview = monitor.load_backup_overview(self.sql, params)
        tasks: List[monitor.WindowsTask] = []
        task_error = ""
        try:
            tasks = monitor.load_windows_backup_tasks()
        except Exception as error:  # pylint: disable=broad-except
            logger.warning("Không đọc được Windows Task Scheduler: %s", error)
            task_error = str(error)
        return overview, tasks, task_error

    def render(self, result):
        overview, tasks, task_error = result
        self._overview = overview
        now = overview.checked_at
        self.set_status(f"Đã kiểm tra lúc {monitor.format_moment(now)}")

        # --- Kết luận ---
        lines = overview.summary_lines()
        local_machine = os.environ.get("COMPUTERNAME", "")
        remote = bool(overview.server.machine_name) and \
            overview.server.machine_name.lower() != local_machine.lower()
        if task_error:
            lines.append(f"Windows Task Scheduler: không đọc được ({task_error})")
        else:
            failing = [task.name for task in tasks if task.enabled and task.failed]
            lines.append(f"Windows Task Scheduler trên máy này ({local_machine}): {len(tasks)} tác vụ "
                         "có vẻ dùng để sao lưu SQL."
                         + (f"  ! Lần chạy gần nhất LỖI: {', '.join(failing)}" if failing else ""))
        if remote:
            lines.append(f"  (Máy chủ SQL nằm trên máy khác - {overview.server.machine_name}: tác vụ sao "
                         "lưu cũng có thể được đặt trong Task Scheduler của máy đó.)")
        self.summary.set_text("\n".join(lines))

        # --- Từng CSDL ---
        self._database_items.clear()
        self.tree_databases.delete(*self.tree_databases.get_children())
        order = {monitor.SEVERITY_CRITICAL: 0, monitor.SEVERITY_WARNING: 1}
        for item in sorted(overview.databases,
                           key=lambda entry: (order.get(entry.severity, 2), entry.name.lower())):
            row_id = self.tree_databases.insert("", "end", tags=(item.severity,), values=(
                item.name, item.recovery_model,
                monitor.format_moment(item.last_full) or "(chưa có)",
                monitor.format_moment(item.last_diff) or "-",
                monitor.format_moment(item.last_log) or "-",
                item.automatic_text, item.verdict))
            self._database_items[row_id] = item

        # --- Job của Agent ---
        self._job_items.clear()
        self.tree_jobs.delete(*self.tree_jobs.get_children())
        agent = overview.server.agent
        if not agent.available:
            agent_note = "Agent: máy chủ này KHÔNG có"
        else:
            state = {True: "Agent đang chạy", False: "Agent ĐANG DỪNG", None: "không rõ trạng thái Agent"}
            agent_note = (f"{state[agent.running]}, {len(overview.jobs)} job "
                          f"({len(overview.backup_jobs)} job sao lưu)")
        failing_tasks = sum(1 for task in tasks if task.enabled and task.failed)
        task_note = "không đọc được Task Scheduler" if task_error else (
            f"{len(tasks)} tác vụ Windows" + (f" ({failing_tasks} đang lỗi)" if failing_tasks else ""))
        self.lbl_sources.configure(text=f"{agent_note}   |   {task_note}")
        if not self._source_chosen_by_user:
            # Mặc định mở bảng có nội dung đáng xem: máy chủ không có Agent/không có job thì mở tác vụ Windows
            preferred = self.JOBS_TITLE if overview.jobs or not tasks else self.TASKS_TITLE
            self.source_selector.set(preferred)
            self._show_source(preferred)
        for job in overview.jobs:
            if job.is_backup and job.last_outcome_code == 0:
                tag = monitor.SEVERITY_CRITICAL
            elif job.is_backup and (not job.scheduled or agent.running is False):
                tag = monitor.SEVERITY_WARNING
            else:
                tag = ""
            row_id = self.tree_jobs.insert("", "end", tags=(tag,) if tag else (), values=(
                job.name, "Có" if job.is_backup else "", "Có" if job.enabled else "Tắt",
                job.targets_text, job.schedule_text, monitor.format_moment(job.last_run),
                job.last_outcome, monitor.format_moment(job.next_run)))
            self._job_items[row_id] = job

        # --- Tác vụ Windows ---
        self._task_items.clear()
        self.tree_tasks.delete(*self.tree_tasks.get_children())
        for task in tasks:
            if task.enabled and task.failed:
                tag = monitor.SEVERITY_CRITICAL
            elif not task.enabled:
                tag = monitor.SEVERITY_WARNING
            else:
                tag = ""
            row_id = self.tree_tasks.insert("", "end", tags=(tag,) if tag else (), values=(
                task.name, task.state, monitor.format_moment(task.last_run), task.result_text,
                monitor.format_moment(task.next_run), task.run_as))
            self._task_items[row_id] = task
        self.detail.set_text("Chọn một dòng ở các bảng trên để xem chi tiết.")

    # ------------------------------------------------------------- chi tiết
    def _selected(self, tree, items):
        selection = tree.selection()
        return items.get(selection[0]) if selection else None

    def _on_database_selected(self, _event=None):
        item = self._selected(self.tree_databases, self._database_items)
        if item is None:
            return
        lines = [f"{item.name} - recovery {item.recovery_model}, trạng thái {item.state}",
                 f"Sao lưu tự động: {item.automatic_text}",
                 f"Đánh giá ({SEVERITY_LABELS.get(item.severity, item.severity)}): {item.verdict}"]
        window = self._overview.window_days if self._overview else 0
        for name in ("FULL", "DIFF", "LOG"):
            pattern = item.patterns.get(name)
            if pattern is None:
                continue
            lines.append(
                f"  {name}: {pattern.count} bản trong {window} ngày"
                f"{', ' + monitor.format_interval(pattern.interval_seconds) if pattern.interval_seconds else ''}"
                f", tổng {monitor.format_size(pattern.total_bytes)}"
                f"; thực hiện bởi {', '.join(pattern.users) or '(không rõ)'}"
                f"; ghi ra {', '.join(pattern.devices) or '(không rõ)'}"
                f"; {'có vẻ THEO LỊCH' if pattern.looks_scheduled else 'không đều (bấm tay?)'}")
        if item.possible_agent_jobs:
            lines.append("  Job sao lưu không xác định được CSDL đích: " + ", ".join(item.possible_agent_jobs))
        self.detail.set_text("\n".join(lines))

    def _on_job_selected(self, _event=None):
        job = self._selected(self.tree_jobs, self._job_items)
        if job is None:
            return
        lines = [f"Job: {job.name}  |  chủ sở hữu: {job.owner or '?'}  |  nhóm: {job.category or '?'}"]
        if job.backup_kind:
            lines.append(f"Loại: {job.backup_kind}  |  CSDL đích: {job.targets_text or '-'}")
        for schedule in job.schedules:
            lines.append(f"Lịch \"{schedule.name}\" ({'bật' if schedule.enabled else 'TẮT'}): "
                         f"{schedule.description}")
        if job.last_message:
            lines.append(f"Kết quả lần chạy gần nhất: {job.last_message}")
        for step in job.steps:
            lines.append(f"Bước {step.step_id} [{step.subsystem}] {step.name}: {step.command.strip()}")
        self.detail.set_text("\n".join(lines))

    def _on_task_selected(self, _event=None):
        task = self._selected(self.tree_tasks, self._task_items)
        if task is None:
            return
        self.detail.set_text(
            f"Tác vụ: {task.path}{task.name}  |  trạng thái: {task.state}  |  chạy bằng: {task.run_as}\n"
            f"Lần chạy gần nhất: {monitor.format_moment(task.last_run) or '(chưa chạy)'} -> "
            f"{task.result_text}\n"
            f"Lệnh (đã che mật khẩu): {task.command}")

    def _export(self):
        if self._overview is None:
            self.show_info("Xuất tệp", "Chưa có dữ liệu để xuất. Hãy bấm \"Kiểm tra lại\" trước.")
            return
        export_rows(
            self, "tinh_trang_sao_luu",
            ["CSDL", "Recovery", "Trạng thái", "FULL gần nhất", "DIFF gần nhất", "LOG gần nhất",
             "Sao lưu tự động", "Mức độ", "Đánh giá"],
            [(item.name, item.recovery_model, item.state, monitor.format_moment(item.last_full),
              monitor.format_moment(item.last_diff), monitor.format_moment(item.last_log),
              item.automatic_text, SEVERITY_LABELS.get(item.severity, item.severity), item.verdict)
             for item in self._overview.databases])


# =====================================================================
# Thẻ 2: Lịch sử job
# =====================================================================

ALL_JOBS = "(Tất cả job)"


class JobHistoryTab(_MonitorTab):
    """Lịch sử chạy job của SQL Server Agent (msdb.dbo.sysjobhistory)."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._runs: List[monitor.JobRun] = []
        self._run_items: Dict[str, monitor.JobRun] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = self.toolbar()
        ctk.CTkLabel(bar, text="Job:").grid(row=0, column=0, padx=(10, 6), pady=6)
        self.cbo_job = ctk.CTkComboBox(bar, values=[ALL_JOBS], width=260, state="readonly",
                                       command=lambda _value: self.reload())
        self.cbo_job.set(ALL_JOBS)
        self.cbo_job.grid(row=0, column=1, pady=6)
        ctk.CTkLabel(bar, text="Số ngày:").grid(row=0, column=2, padx=(14, 6), pady=6)
        self.cbo_days = ctk.CTkComboBox(bar, values=["1", "3", "7", "14", "30", "90"], width=80,
                                        state="readonly", command=lambda _value: self.reload())
        self.cbo_days.set("7")
        self.cbo_days.grid(row=0, column=3, pady=6)
        self.only_failed = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(bar, text="Chỉ lần lỗi/bị hủy", variable=self.only_failed,
                        command=self.reload).grid(row=0, column=4, padx=(14, 6), pady=6)
        self.outcomes_only = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(bar, text="Chỉ kết quả chung của job (ẩn từng bước)", variable=self.outcomes_only,
                        command=self.reload).grid(row=0, column=5, padx=6, pady=6)
        self.btn_reload = ctk.CTkButton(bar, text="↻ Làm mới", width=110,
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=6, padx=6, pady=6)
        ctk.CTkButton(bar, text="Xuất CSV", width=100, command=self._export)\
            .grid(row=0, column=7, padx=6, pady=6)
        self._busy_widgets = [self.btn_reload]

        box = ctk.CTkFrame(self)
        box.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="nsew")
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.tree, scrollbar = create_table(box, [
            ("when", "Thời điểm", 160, "center"),
            ("job", "Job", 240, "w"),
            ("step", "Bước", 200, "w"),
            ("status", "Kết quả", 100, "center"),
            ("duration", "Thời lượng", 100, "center"),
            ("message", "Thông báo", 700, "w"),
        ])
        self.tree.grid(row=0, column=0, padx=(8, 0), pady=8, sticky="nsew")
        scrollbar.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ns")
        configure_severity_tags(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._on_selected)

        self.lbl_status = ctk.CTkLabel(self, text="", anchor="w")
        self.lbl_status.grid(row=2, column=0, padx=14, pady=(0, 2), sticky="ew")
        self.detail = ReadBox(self, height=110, wrap="word")
        self.detail.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Chọn một dòng để xem đầy đủ thông báo của lần chạy.")

    def collect(self):
        try:
            days = int(self.cbo_days.get())
        except ValueError:
            days = 7
        job = self.cbo_job.get().strip()
        return {"days": days, "job_name": None if not job or job == ALL_JOBS else job,
                "only_failed": bool(self.only_failed.get()),
                "outcomes_only": bool(self.outcomes_only.get())}

    def fetch(self, params):
        names = [row[0] for row in self.sql.query("SELECT name FROM msdb.dbo.sysjobs ORDER BY name;")]
        runs = monitor.load_job_history(self.sql, limit=2000, **params)
        return names, runs

    def render(self, result):
        names, runs = result
        values = [ALL_JOBS] + list(names)
        current = self.cbo_job.get()
        self.cbo_job.configure(values=values)
        self.cbo_job.set(current if current in values else ALL_JOBS)

        self._runs = runs
        self._run_items.clear()
        self.tree.delete(*self.tree.get_children())
        for run in runs:
            tag = monitor.SEVERITY_CRITICAL if run.failed else (
                monitor.SEVERITY_WARNING if run.status_code == 2 else "")
            step = "(kết quả chung)" if run.step_id == 0 else f"{run.step_id}. {run.step_name}"
            row_id = self.tree.insert("", "end", tags=(tag,) if tag else (), values=(
                monitor.format_moment(run.started), run.job_name, step, run.status, run.duration,
                " ".join(run.message.split())[:300]))
            self._run_items[row_id] = run
        failed = sum(1 for run in runs if run.failed)
        if runs:
            self.set_status(f"{len(runs)} dòng lịch sử, trong đó {failed} lần lỗi/bị hủy.")
        else:
            self.set_status("Không có lịch sử nào trong khoảng đã chọn (máy chủ không có SQL Server "
                            "Agent, Agent chưa chạy job nào, hoặc lịch sử đã bị dọn).")
        self.detail.set_text("Chọn một dòng để xem đầy đủ thông báo của lần chạy.")

    def _on_selected(self, _event=None):
        selection = self.tree.selection()
        run = self._run_items.get(selection[0]) if selection else None
        if run is not None:
            self.detail.set_text(f"{monitor.format_moment(run.started)}  {run.job_name}  "
                                 f"[{run.status}, {run.duration}]\n{run.message}")

    def _export(self):
        export_rows(self, "lich_su_job",
                    ["Thời điểm", "Job", "Bước", "Tên bước", "Kết quả", "Thời lượng", "Thông báo"],
                    [(monitor.format_moment(run.started), run.job_name, run.step_id, run.step_name,
                      run.status, run.duration, run.message) for run in self._runs])


# =====================================================================
# Thẻ 3: Nhật ký SQL Server
# =====================================================================

LOG_SOURCES = ("SQL Server", "SQL Server Agent")
# Bộ lọc nhanh: tên -> các chuỗi cần tìm (dòng chứa ÍT NHẤT MỘT chuỗi sẽ được lấy)
LOG_PRESETS: Dict[str, Tuple[str, ...]] = {
    "Tất cả": (),
    "Lỗi và cảnh báo": ("Error:", "failed", "corrupt", "terminating", "deadlock"),
    "Sao lưu / khôi phục": ("back", "restor"),
    "Đăng nhập thất bại": ("Login failed",),
    "Khởi động / tắt máy chủ": ("Starting up database", "SQL Server is starting", "shutdown",
                                "terminating", "Recovery is complete"),
    "DBCC / kiểm tra dữ liệu": ("DBCC",),
    "Bộ nhớ / ổ đĩa / I/O": ("memory", "I/O", "is full", "autogrow"),
}
LOG_PERIODS: Dict[str, Optional[int]] = {
    "Toàn bộ tệp": None, "1 giờ qua": 1, "24 giờ qua": 24, "7 ngày qua": 24 * 7, "30 ngày qua": 24 * 30,
}
CURRENT_LOG = "Hiện tại"


class ErrorLogTab(_MonitorTab):
    """Đọc nhật ký lỗi (error log) của SQL Server và của SQL Server Agent."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._entries: List[monitor.LogEntry] = []
        self._entry_items: Dict[str, monitor.LogEntry] = {}
        self._files: Dict[str, int] = {CURRENT_LOG: 0}     # nhãn hiển thị -> số tệp lưu trữ
        self._files_source = ""                            # Nguồn mà danh sách tệp đang ứng với

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        bar = self.toolbar()
        ctk.CTkLabel(bar, text="Nguồn:").grid(row=0, column=0, padx=(10, 6), pady=6)
        self.cbo_source = ctk.CTkComboBox(bar, values=list(LOG_SOURCES), width=170, state="readonly",
                                          command=lambda _value: self.reload())
        self.cbo_source.set(LOG_SOURCES[0])
        self.cbo_source.grid(row=0, column=1, pady=6)
        ctk.CTkLabel(bar, text="Tệp:").grid(row=0, column=2, padx=(14, 6), pady=6)
        self.cbo_file = ctk.CTkComboBox(bar, values=[CURRENT_LOG], width=330, state="readonly",
                                        command=lambda _value: self.reload())
        self.cbo_file.set(CURRENT_LOG)
        self.cbo_file.grid(row=0, column=3, pady=6)
        ctk.CTkLabel(bar, text="Thời gian:").grid(row=0, column=4, padx=(14, 6), pady=6)
        self.cbo_period = ctk.CTkComboBox(bar, values=list(LOG_PERIODS), width=130, state="readonly",
                                          command=lambda _value: self.reload())
        self.cbo_period.set("Toàn bộ tệp")
        self.cbo_period.grid(row=0, column=5, pady=6)

        bar2 = self.toolbar(row=1)
        ctk.CTkLabel(bar2, text="Lọc nhanh:").grid(row=0, column=0, padx=(10, 6), pady=6)
        self.cbo_preset = ctk.CTkComboBox(bar2, values=list(LOG_PRESETS), width=210, state="readonly",
                                          command=lambda _value: self.reload())
        self.cbo_preset.set("Tất cả")
        self.cbo_preset.grid(row=0, column=1, pady=6)
        ctk.CTkLabel(bar2, text="Có chứa:").grid(row=0, column=2, padx=(14, 6), pady=6)
        self.ent_search = ctk.CTkEntry(bar2, width=230, placeholder_text="Tên CSDL, mã lỗi, từ khóa...")
        self.ent_search.grid(row=0, column=3, pady=6)
        self.ent_search.bind("<Return>", lambda _event: self.reload(notify=True))
        ctk.CTkLabel(bar2, text="Tối đa:").grid(row=0, column=4, padx=(14, 6), pady=6)
        self.cbo_limit = ctk.CTkComboBox(bar2, values=["200", "500", "1000", "2000", "5000"], width=90,
                                         state="readonly", command=lambda _value: self.reload())
        self.cbo_limit.set("500")
        self.cbo_limit.grid(row=0, column=5, pady=6)
        self.btn_reload = ctk.CTkButton(bar2, text="↻ Tải nhật ký", width=120,
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=6, padx=(14, 6), pady=6)
        ctk.CTkButton(bar2, text="Xuất CSV", width=100, command=self._export)\
            .grid(row=0, column=7, padx=6, pady=6)
        self._busy_widgets = [self.btn_reload]

        box = ctk.CTkFrame(self)
        box.grid(row=2, column=0, padx=12, pady=(0, 6), sticky="nsew")
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.tree, scrollbar = create_table(box, [
            ("when", "Thời điểm", 170, "center"),
            ("source", "Nguồn", 110, "w"),
            ("text", "Nội dung", 1200, "w"),
        ])
        self.tree.grid(row=0, column=0, padx=(8, 0), pady=8, sticky="nsew")
        scrollbar.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ns")
        configure_severity_tags(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._on_selected)

        self.lbl_status = ctk.CTkLabel(self, text="", anchor="w")
        self.lbl_status.grid(row=3, column=0, padx=14, pady=(0, 2), sticky="ew")
        self.detail = ReadBox(self, height=96, wrap="word")
        self.detail.grid(row=4, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Chọn một dòng để xem đầy đủ nội dung.")

    def on_connection_changed(self):
        super().on_connection_changed()
        self._files_source = ""     # Máy chủ khác thì danh sách tệp lưu trữ cũng khác

    def collect(self):
        source = self.cbo_source.get()
        agent = source == LOG_SOURCES[1]
        refresh_files = self._files_source != source
        try:
            limit = int(self.cbo_limit.get())
        except ValueError:
            limit = 500
        hours = LOG_PERIODS.get(self.cbo_period.get())
        return {
            "source": source,
            "agent": agent,
            "refresh_files": refresh_files,
            # Vừa đổi nguồn thì danh sách tệp cũ không còn đúng: đọc tệp hiện tại
            "archive": 0 if refresh_files else self._files.get(self.cbo_file.get(), 0),
            "any_of": LOG_PRESETS.get(self.cbo_preset.get(), ()),
            "contains": self.ent_search.get().strip(),
            "since": dt.datetime.now() - dt.timedelta(hours=hours) if hours else None,
            "limit": limit,
        }

    def fetch(self, params):
        files = None
        if params["refresh_files"]:
            try:
                files = monitor.list_error_logs(self.sql, agent=params["agent"])
            except Exception as error:  # pylint: disable=broad-except
                logger.info("Không liệt kê được tệp nhật ký: %s", error)
                files = []
        try:
            entries, truncated = monitor.read_error_log(
                self.sql, agent=params["agent"], archive=params["archive"], any_of=params["any_of"],
                contains=params["contains"], since=params["since"], limit=params["limit"])
        except Exception as error:  # pylint: disable=broad-except
            # Không đọc được nhật ký là tình huống THƯỜNG GẶP và đã có thông báo riêng trên giao diện
            # (Express không có nhật ký Agent, tài khoản thiếu quyền...) -> trả lỗi về như một kết quả
            # thay vì để nó thành "lỗi phần mềm" kèm traceback trong tệp log.
            logger.info("Không đọc được nhật ký lỗi của máy chủ: %s", error)
            return params, files, error, False
        return params, files, entries, truncated

    def render(self, result):
        params, files, entries, truncated = result
        if isinstance(entries, BaseException):
            self.failed(entries)
            return
        if files is not None:
            self._files_source = params["source"]
            self._files = {item.label: item.number for item in files} or {CURRENT_LOG: 0}
            labels = list(self._files)
            self.cbo_file.configure(values=labels)
            self.cbo_file.set(labels[0])

        self._entries = entries
        self._entry_items.clear()
        self.tree.delete(*self.tree.get_children())
        for entry in entries:
            tag = entry.level if entry.level in ROW_COLORS and entry.level != monitor.SEVERITY_INFO else ""
            row_id = self.tree.insert("", "end", tags=(tag,) if tag else (), values=(
                monitor.format_moment(entry.when), entry.source, " ".join(entry.text.split())[:500]))
            self._entry_items[row_id] = entry
        critical = sum(1 for entry in entries if entry.level == monitor.SEVERITY_CRITICAL)
        warning = sum(1 for entry in entries if entry.level == monitor.SEVERITY_WARNING)
        suffix = "  (đã cắt bớt: tăng \"Tối đa\" hoặc thu hẹp bộ lọc để xem thêm)" if truncated else ""
        self.set_status(f"{len(entries)} dòng mới nhất - {critical} nghiêm trọng, {warning} cảnh báo.{suffix}")
        self.detail.set_text("Chọn một dòng để xem đầy đủ nội dung.")

    def failed(self, error):
        text = str(error)
        if "xp_readerrorlog" in text and ("error 2" in text or "cannot find" in text.lower()):
            self.set_status("Máy chủ này không có tệp nhật ký đó (ví dụ SQL Server Express không có "
                            "nhật ký của SQL Server Agent).")
        elif "permission" in text.lower() or "(229)" in text or "(15003)" in text:
            self.set_status("Tài khoản đang kết nối không được đọc nhật ký lỗi (cần quyền sysadmin/"
                            "securityadmin hoặc được cấp EXECUTE trên xp_readerrorlog).")
        else:
            super().failed(error)
        self._entries = []
        self._entry_items.clear()
        self.tree.delete(*self.tree.get_children())

    def _on_selected(self, _event=None):
        selection = self.tree.selection()
        entry = self._entry_items.get(selection[0]) if selection else None
        if entry is not None:
            self.detail.set_text(f"{monitor.format_moment(entry.when)}  [{entry.source}]\n{entry.text}")

    def _export(self):
        export_rows(self, "nhat_ky_sql_server", ["Thời điểm", "Nguồn", "Mức độ", "Nội dung"],
                    [(monitor.format_moment(entry.when), entry.source,
                      SEVERITY_LABELS.get(entry.level, entry.level), entry.text)
                     for entry in self._entries])


# =====================================================================
# Thẻ 4: Sức khỏe CSDL
# =====================================================================

class HealthTab(_MonitorTab):
    """Kiểm tra sức khỏe mọi CSDL của máy chủ."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._report: Optional[monitor.HealthReport] = None
        self._items: Dict[str, monitor.DatabaseHealth] = {}

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = self.toolbar()
        self.btn_reload = ctk.CTkButton(bar, text="↻ Kiểm tra lại", width=130,
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=0, padx=(10, 6), pady=6)
        ctk.CTkButton(bar, text="Xuất CSV", width=100, command=self._export)\
            .grid(row=0, column=1, padx=6, pady=6)
        self.lbl_status = ctk.CTkLabel(bar, text="", anchor="w")
        self.lbl_status.grid(row=0, column=2, padx=12, pady=6, sticky="ew")
        bar.grid_columnconfigure(2, weight=1)
        self._busy_widgets = [self.btn_reload]

        box = ctk.CTkFrame(self)
        box.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="nsew")
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.tree, scrollbar = create_table(box, [
            ("name", "CSDL", 160, "w"),
            ("state", "Trạng thái", 100, "center"),
            ("recovery", "Recovery", 90, "center"),
            ("data", "Dữ liệu (MB)", 110, "e"),
            ("log", "Log (MB)", 110, "e"),
            ("log_used", "Log đã dùng", 100, "e"),
            ("checkdb", "CHECKDB gần nhất", 160, "center"),
            ("issues", "Vấn đề phát hiện", 760, "w"),
        ])
        self.tree.grid(row=0, column=0, padx=(8, 0), pady=8, sticky="nsew")
        scrollbar.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ns")
        configure_severity_tags(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._on_selected)

        self.detail = ReadBox(self, height=130, wrap="word")
        self.detail.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Kết nối SQL Server rồi bấm \"Kiểm tra lại\".")

    def fetch(self, params):
        return monitor.load_database_health(self.sql)

    def render(self, result):
        self._report = result
        self._items.clear()
        self.tree.delete(*self.tree.get_children())
        for item in result.databases:
            used = f"{item.log_used_percent:.0f}%" if item.log_used_percent is not None else "-"
            tag = item.severity if item.severity in ROW_COLORS else ""
            row_id = self.tree.insert("", "end", tags=(tag,) if tag else (), values=(
                item.name, item.state, item.recovery_model, f"{item.data_mb:,.1f}",
                f"{item.log_mb:,.1f}", used, item.checkdb_text, "; ".join(item.issues) or "Đạt"))
            self._items[row_id] = item
        self.set_status(f"Đã kiểm tra lúc {monitor.format_moment(result.checked_at)}")
        self.detail.set_text("\n".join(result.summary_lines()))

    def _on_selected(self, _event=None):
        selection = self.tree.selection()
        item = self._items.get(selection[0]) if selection else None
        if item is None:
            return
        lines = [
            f"{item.name} - {SEVERITY_LABELS.get(item.severity, item.severity)}",
            f"Trạng thái {item.state}, truy cập {item.user_access}, recovery {item.recovery_model}, "
            f"mức tương thích {item.compatibility_level}, PAGE_VERIFY {item.page_verify}, "
            f"chủ sở hữu {item.owner or '?'}, tạo ngày {monitor.format_moment(item.created)}",
            f"Dữ liệu {item.data_mb:,.1f} MB, log {item.log_mb:,.1f} MB"
            + (f" (đã dùng {item.log_used_percent:.1f}%)" if item.log_used_percent is not None else "")
            + f", log đang chờ: {item.log_reuse_wait or '-'}; DBCC CHECKDB gần nhất: {item.checkdb_text}",
        ]
        lines.extend("  ! " + issue for issue in item.issues)
        if not item.issues:
            lines.append("  Không phát hiện vấn đề.")
        self.detail.set_text("\n".join(lines))

    def _export(self):
        if self._report is None:
            self.show_info("Xuất tệp", "Chưa có dữ liệu để xuất. Hãy bấm \"Kiểm tra lại\" trước.")
            return
        export_rows(
            self, "suc_khoe_csdl",
            ["CSDL", "Trạng thái", "Recovery", "Dữ liệu (MB)", "Log (MB)", "Log đã dùng (%)",
             "CHECKDB gần nhất", "Mức độ", "Vấn đề"],
            [(item.name, item.state, item.recovery_model, round(item.data_mb, 1), round(item.log_mb, 1),
              "" if item.log_used_percent is None else round(item.log_used_percent, 1),
              item.checkdb_text, SEVERITY_LABELS.get(item.severity, item.severity),
              "; ".join(item.issues)) for item in self._report.databases])


# =====================================================================
# Thẻ 5: Đang chạy
# =====================================================================

class ActivityTab(_MonitorTab):
    """Các yêu cầu đang chạy trên máy chủ: tiến độ BACKUP/RESTORE/DBCC, phiên bị chặn."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._items: Dict[str, monitor.ActiveRequest] = {}
        self._visible = False
        self._refresh_timer: Optional[str] = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = self.toolbar()
        self.btn_reload = ctk.CTkButton(bar, text="↻ Làm mới", width=110,
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=0, padx=(10, 6), pady=6)
        self.auto_refresh = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(bar, text="Tự làm mới mỗi 5 giây", variable=self.auto_refresh,
                        command=self._schedule_refresh).grid(row=0, column=1, padx=10, pady=6)
        self.lbl_status = ctk.CTkLabel(bar, text="", anchor="w")
        self.lbl_status.grid(row=0, column=2, padx=12, pady=6, sticky="ew")
        bar.grid_columnconfigure(2, weight=1)
        self._busy_widgets = [self.btn_reload]

        box = ctk.CTkFrame(self)
        box.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="nsew")
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.tree, scrollbar = create_table(box, [
            ("spid", "Phiên", 60, "center"),
            ("status", "Trạng thái", 90, "center"),
            ("command", "Lệnh", 150, "w"),
            ("database", "CSDL", 130, "w"),
            ("percent", "Tiến độ", 80, "e"),
            ("elapsed", "Đã chạy", 110, "e"),
            ("remaining", "Còn lại", 110, "e"),
            ("blocked", "Bị chặn bởi", 100, "center"),
            ("wait", "Đang chờ", 150, "w"),
            ("login", "Đăng nhập", 150, "w"),
            ("host", "Máy", 120, "w"),
            ("program", "Chương trình", 220, "w"),
        ])
        self.tree.grid(row=0, column=0, padx=(8, 0), pady=8, sticky="nsew")
        scrollbar.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ns")
        configure_severity_tags(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._on_selected)

        self.detail = ReadBox(self, height=110, wrap="word")
        self.detail.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Chọn một dòng để xem câu lệnh đang chạy (mật khẩu trong câu lệnh đã được che).")

    # Tự làm mới chỉ hoạt động khi thẻ đang hiển thị
    def on_show(self):
        self._visible = True
        super().on_show()
        self._schedule_refresh()

    def on_hide(self):
        self._visible = False
        self.cancel_later(self._refresh_timer)
        self._refresh_timer = None

    def _schedule_refresh(self):
        self.cancel_later(self._refresh_timer)
        self._refresh_timer = None
        if self._visible and self.auto_refresh.get() and self.is_alive:
            self._refresh_timer = self.later(AUTO_REFRESH_MS, self._auto_reload)

    def _auto_reload(self):
        self._refresh_timer = None
        if self._visible and self.auto_refresh.get() and self.sql.is_configured:
            self.reload()
        else:
            self._schedule_refresh()

    def fetch(self, params):
        return monitor.load_active_requests(self.sql)

    def render(self, result):
        selected_session = None
        selection = self.tree.selection()
        if selection and selection[0] in self._items:
            selected_session = self._items[selection[0]].session_id

        self._items.clear()
        self.tree.delete(*self.tree.get_children())
        for request in result:
            if request.blocking_session_id:
                tag = monitor.SEVERITY_WARNING
            elif request.is_maintenance:
                tag = monitor.SEVERITY_INFO
            else:
                tag = ""
            progress = f"{request.percent_complete:.1f}%" if request.percent_complete > 0 else ""
            remaining = monitor.format_span(request.remaining_seconds) if request.remaining_seconds > 0 else ""
            row_id = self.tree.insert("", "end", tags=(tag,) if tag else (), values=(
                request.session_id, request.status, request.command, request.database, progress,
                monitor.format_span(request.elapsed_seconds), remaining,
                request.blocking_session_id or "", request.wait_type, request.login, request.host,
                request.program))
            self._items[row_id] = request
            if request.session_id == selected_session:
                self.tree.selection_set(row_id)     # Giữ dòng đang chọn qua các lượt tự làm mới

        maintenance = sum(1 for request in result if request.is_maintenance)
        blocked = sum(1 for request in result if request.blocking_session_id)
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        self.set_status(f"{stamp}: {len(result)} yêu cầu đang chạy - {maintenance} lệnh sao lưu/khôi phục/"
                        f"kiểm tra, {blocked} phiên đang bị chặn.")
        self._schedule_refresh()

    def failed(self, error):
        super().failed(error)
        self._schedule_refresh()

    def _on_selected(self, _event=None):
        selection = self.tree.selection()
        request = self._items.get(selection[0]) if selection else None
        if request is not None:
            self.detail.set_text(
                f"Phiên {request.session_id} - {request.command} trên {request.database or '?'}; "
                f"bắt đầu {monitor.format_moment(request.started)}; {request.login} @ {request.host} "
                f"({request.program})\n{request.text or '(không đọc được câu lệnh)'}")
