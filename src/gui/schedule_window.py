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
import logging
from datetime import datetime
from typing import Dict, List, Optional

import customtkinter as ctk

# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
# import os,sys
# PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(PROJECT_DIR)

from gui.base_page import BasePage
from gui.dpi import hide_grid_widget, show_grid_widget
from gui.theme import MISSING_VALUE_FOREGROUND
from gui.widgets import create_table
from schedule_work.tasks import (
    KIND_LABELS,
    SCHEDULE_KINDS,
    WEEKDAY_LABELS,
    ScheduledTaskManager,
    ScheduleError,
    ScheduleSpec,
    TaskStatus,
)

logger = logging.getLogger(__name__)

# Chu kỳ tự làm mới bảng khi trang đang hiển thị (mili giây)
REFRESH_INTERVAL_MS = 5000
_DATETIME_FORMAT = "%d/%m/%Y %H:%M"
_KIND_BY_LABEL = {label: kind for kind, label in KIND_LABELS.items()}


def _format_moment(moment: Optional[datetime], empty: str) -> str:
    return moment.strftime(_DATETIME_FORMAT) if moment is not None else empty


def _result_text(status: TaskStatus) -> str:
    """Nội dung cột "Kết quả" của một tác vụ."""
    if status.running:
        return "Đang chạy…"
    if status.last_status == "ok":
        return f"✓ {status.last_message or 'Hoàn tất'}"
    if status.last_status == "error":
        return f"✗ {status.last_message or 'Thất bại'}"
    if status.last_status == "missed":
        return "Bỏ lỡ (ứng dụng không chạy lúc tới giờ)"
    if status.last_status == "skipped":
        return "Bỏ qua (lượt trước chưa xong)"
    return ""


class SchedulePage(BasePage):
    """Giao diện lập lịch tự động cho các tác vụ của ứng dụng."""

    def __init__(self, parent, database_service=None, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)

        self._manager: Optional[ScheduledTaskManager] = getattr(app_context, "task_manager", None)
        self._selected_key: Optional[str] = None
        self._listening = False
        self._param_entries: Dict[str, ctk.CTkEntry] = {}
        self._weekday_vars: List[ctk.BooleanVar] = []

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_table()
        self._build_actions()
        self._build_editor()
        self._load_editor(None)
        self.refresh()

    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=16, pady=(16, 6), sticky="ew")
        ctk.CTkLabel(header, text="Lập lịch tác vụ tự động",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(
            header, justify="left", anchor="w", text_color=("gray30", "gray70"),
            text="Tác vụ chạy khi ứng dụng đang mở (kể cả lúc ẩn dưới khay hệ thống). "
                 "Nếu lỡ giờ do tắt máy/đóng ứng dụng, tác vụ được chạy bù ở lần mở kế tiếp.",
        ).pack(anchor="w")

    def _build_table(self):
        wrap = ctk.CTkFrame(self)
        wrap.grid(row=1, column=0, padx=16, pady=6, sticky="nsew")
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        self.tree, scrollbar = create_table(wrap, [
            ("title", "Tác vụ", 240, "w"),
            ("schedule", "Lịch chạy", 200, "w"),
            ("next", "Lần chạy kế tiếp", 140, "center"),
            ("last", "Lần chạy gần nhất", 140, "center"),
            ("result", "Kết quả", 320, "w"),
            ("state", "Trạng thái", 80, "center"),
        ], selectmode="browse", height=7)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        scrollbar.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 6))
        self.tree.tag_configure("error", foreground=MISSING_VALUE_FOREGROUND)
        self.tree.tag_configure("disabled", foreground="#808080")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

    def _build_actions(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, padx=16, pady=(0, 6), sticky="ew")
        ctk.CTkButton(bar, text="↻ Làm mới", width=110, command=self.refresh).pack(side="left")
        self.run_button = ctk.CTkButton(bar, text="▶ Chạy ngay", width=120, command=self._run_now)
        self.run_button.pack(side="left", padx=8)
        self.toggle_button = ctk.CTkButton(bar, text="Bật / Tắt", width=110, command=self._toggle)
        self.toggle_button.pack(side="left")

    def _build_editor(self):
        editor = ctk.CTkFrame(self)
        editor.grid(row=3, column=0, padx=16, pady=(0, 16), sticky="ew")
        editor.grid_columnconfigure(0, weight=1)
        self.editor = editor

        self.editor_title = ctk.CTkLabel(editor, text="", anchor="w",
                                         font=ctk.CTkFont(size=15, weight="bold"))
        self.editor_title.grid(row=0, column=0, padx=12, pady=(10, 0), sticky="ew")
        self.editor_description = ctk.CTkLabel(editor, text="", anchor="w", justify="left",
                                               wraplength=900, text_color=("gray30", "gray70"))
        self.editor_description.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")

        # Hàng 2: bật/tắt + kiểu lịch
        row_kind = ctk.CTkFrame(editor, fg_color="transparent")
        row_kind.grid(row=2, column=0, padx=12, pady=4, sticky="w")
        self.enabled_var = ctk.BooleanVar(value=False)
        self.enabled_switch = ctk.CTkSwitch(row_kind, text="Bật tác vụ này", variable=self.enabled_var)
        self.enabled_switch.pack(side="left", padx=(0, 24))
        ctk.CTkLabel(row_kind, text="Kiểu lịch:").pack(side="left", padx=(0, 6))
        self.kind_var = ctk.StringVar(value=KIND_LABELS["daily"])
        self.kind_menu = ctk.CTkOptionMenu(
            row_kind, values=[KIND_LABELS[kind] for kind in SCHEDULE_KINDS],
            variable=self.kind_var, width=170, command=lambda _value: self._update_field_visibility())
        self.kind_menu.pack(side="left")

        # Hàng 3: giờ chạy (hằng ngày / hằng tuần / hằng tháng)
        self.row_time = ctk.CTkFrame(editor, fg_color="transparent")
        self.row_time.grid(row=3, column=0, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.row_time, text="Giờ chạy (HH:MM):").pack(side="left", padx=(0, 6))
        self.time_entry = ctk.CTkEntry(self.row_time, width=90, placeholder_text="07:30")
        self.time_entry.pack(side="left")

        # Hàng 4: thứ trong tuần (hằng tuần)
        self.row_weekdays = ctk.CTkFrame(editor, fg_color="transparent")
        self.row_weekdays.grid(row=4, column=0, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.row_weekdays, text="Chạy vào:").pack(side="left", padx=(0, 6))
        for label in WEEKDAY_LABELS:
            variable = ctk.BooleanVar(value=False)
            self._weekday_vars.append(variable)
            ctk.CTkCheckBox(self.row_weekdays, text=label, variable=variable, width=20)\
                .pack(side="left", padx=(0, 10))

        # Hàng 5: ngày trong tháng (hằng tháng)
        self.row_day = ctk.CTkFrame(editor, fg_color="transparent")
        self.row_day.grid(row=5, column=0, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.row_day, text="Ngày trong tháng (1-31):").pack(side="left", padx=(0, 6))
        self.day_entry = ctk.CTkEntry(self.row_day, width=70, placeholder_text="1")
        self.day_entry.pack(side="left")
        ctk.CTkLabel(self.row_day, text="  (tháng không có ngày này thì chạy vào ngày cuối tháng)",
                     text_color=("gray30", "gray70")).pack(side="left")

        # Hàng 6: chu kỳ (lặp theo chu kỳ)
        self.row_interval = ctk.CTkFrame(editor, fg_color="transparent")
        self.row_interval.grid(row=6, column=0, padx=12, pady=4, sticky="w")
        ctk.CTkLabel(self.row_interval, text="Lặp lại sau mỗi (phút):").pack(side="left", padx=(0, 6))
        self.interval_entry = ctk.CTkEntry(self.row_interval, width=90, placeholder_text="60")
        self.interval_entry.pack(side="left")

        # Hàng 7: tham số riêng của tác vụ (tạo động theo tác vụ đang chọn)
        self.params_frame = ctk.CTkFrame(editor, fg_color="transparent")
        self.params_frame.grid(row=7, column=0, padx=12, pady=4, sticky="w")

        # Hàng 8: lưu + dòng trạng thái
        row_save = ctk.CTkFrame(editor, fg_color="transparent")
        row_save.grid(row=8, column=0, padx=12, pady=(6, 12), sticky="ew")
        self.save_button = ctk.CTkButton(row_save, text="💾 Lưu thiết lập", width=150, command=self._save)
        self.save_button.pack(side="left")
        self.message_label = ctk.CTkLabel(row_save, text="", anchor="w")
        self.message_label.pack(side="left", padx=12)

    # ------------------------------------------------------------------
    # Vòng đời trang
    # ------------------------------------------------------------------
    def on_show(self):
        """Trang được hiển thị: nghe thay đổi trạng thái tác vụ và tự làm mới định kỳ."""
        if self._manager is not None and not self._listening:
            self._manager.add_listener(self._on_task_changed)
            self._listening = True
        self.refresh()
        self._schedule_tick()

    def on_hide(self):
        """Trang bị ẩn: ngừng làm mới để không tốn CPU khi không ai nhìn."""
        self._stop_listening()
        self.cancel_debounce("tick")
        self.cancel_debounce("refresh")

    def cleanup(self):
        """Gỡ đăng ký khỏi trình quản lý tác vụ trước khi trang bị hủy."""
        self._stop_listening()
        super().cleanup()

    def _stop_listening(self):
        if self._manager is not None and self._listening:
            self._manager.remove_listener(self._on_task_changed)
        self._listening = False

    def _schedule_tick(self):
        self.debounce("tick", REFRESH_INTERVAL_MS, self._tick)

    def _tick(self):
        self.refresh()
        self._schedule_tick()

    def _on_task_changed(self, _key: str):
        """Được gọi từ luồng nền khi một tác vụ bắt đầu/kết thúc -> làm mới bảng trên luồng giao diện."""
        self.ui(self.debounce, "refresh", 150, self.refresh)

    # ------------------------------------------------------------------
    # Bảng tác vụ
    # ------------------------------------------------------------------
    def refresh(self):
        """Cập nhật bảng theo trạng thái hiện tại (giữ nguyên dòng đang chọn)."""
        if not self.is_alive:
            return
        if self._manager is None:
            self._set_message("Chưa có bộ lập lịch (trang đang chạy độc lập).", error=True)
            return
        try:
            statuses = self._manager.statuses()
        except Exception as error:  # pylint: disable=broad-except
            logger.exception("Không đọc được trạng thái tác vụ tự động")
            self._set_message(f"Không đọc được trạng thái tác vụ: {error}", error=True)
            return

        existing = set(self.tree.get_children())
        wanted = set()
        for index, status in enumerate(statuses):
            wanted.add(status.key)
            values = (
                status.title,
                status.schedule_text,
                _format_moment(status.next_run, "—") if status.enabled else "—",
                _format_moment(status.last_run, "Chưa chạy"),
                _result_text(status),
                "Bật" if status.enabled else "Tắt",
            )
            if status.last_status == "error" and not status.running:
                tags = ("error",)
            elif not status.enabled:
                tags = ("disabled",)
            else:
                tags = ()
            if status.key in existing:
                self.tree.item(status.key, values=values, tags=tags)
                self.tree.move(status.key, "", index)
            else:
                self.tree.insert("", index, iid=status.key, values=values, tags=tags)
        for key in existing - wanted:
            self.tree.delete(key)

        if self._selected_key is not None and self._selected_key not in wanted:
            self._load_editor(None)
        self._update_action_buttons()

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        key = selection[0] if selection else None
        if key != self._selected_key:
            self._load_editor(key)
        self._update_action_buttons()

    def _selected_status(self) -> Optional[TaskStatus]:
        if self._manager is None or self._selected_key is None:
            return None
        try:
            return self._manager.status(self._selected_key)
        except KeyError:
            return None

    def _update_action_buttons(self):
        status = self._selected_status()
        state = "normal" if status is not None else "disabled"
        self.run_button.configure(state="disabled" if (status is None or status.running) else "normal")
        self.toggle_button.configure(
            state=state,
            text="Bật / Tắt" if status is None else ("Tắt tác vụ" if status.enabled else "Bật tác vụ"))
        self.save_button.configure(state=state)

    # ------------------------------------------------------------------
    # Khung thiết lập
    # ------------------------------------------------------------------
    def _set_message(self, text: str, error: bool = False):
        self.message_label.configure(text=text, text_color=("#b91c1c", "#f87171") if error
                                     else ("#15803d", "#4ade80"))

    def _set_entry(self, entry: ctk.CTkEntry, value: str):
        entry.delete(0, "end")
        if value:
            entry.insert(0, value)

    def _load_editor(self, key: Optional[str]):
        """Đưa thiết lập của tác vụ `key` lên khung chỉnh sửa (None = chưa chọn tác vụ)."""
        self._selected_key = key
        status = self._selected_status()
        self._set_message("")

        for child in self.params_frame.winfo_children():
            child.destroy()
        self._param_entries.clear()

        if status is None:
            self._selected_key = None
            self.editor_title.configure(text="Chọn một tác vụ trong bảng để thiết lập lịch")
            self.editor_description.configure(text="")
            self.enabled_var.set(False)
            self._apply_spec(ScheduleSpec())
            self._set_form_state("disabled")
            return

        self._set_form_state("normal")
        self.editor_title.configure(text=status.title)
        self.editor_description.configure(text=status.description)
        self.enabled_var.set(status.enabled)
        self._apply_spec(status.schedule)

        for row, parameter in enumerate(status.parameters):
            label = parameter.label + (" *" if parameter.required else "") + ":"
            ctk.CTkLabel(self.params_frame, text=label).grid(row=row, column=0, padx=(0, 6), pady=3, sticky="e")
            entry = ctk.CTkEntry(self.params_frame, width=320, placeholder_text=parameter.placeholder)
            entry.grid(row=row, column=1, pady=3, sticky="w")
            self._set_entry(entry, status.params.get(parameter.key, ""))
            self._param_entries[parameter.key] = entry

    def _set_form_state(self, state: str):
        for widget in (self.enabled_switch, self.kind_menu, self.time_entry, self.day_entry,
                       self.interval_entry):
            widget.configure(state=state)
        for child in self.row_weekdays.winfo_children():
            if isinstance(child, ctk.CTkCheckBox):
                child.configure(state=state)

    def _apply_spec(self, spec: ScheduleSpec):
        """Hiển thị một lịch lên các ô nhập."""
        self.kind_var.set(KIND_LABELS.get(spec.kind, KIND_LABELS["daily"]))
        # Ô nhập phải ở trạng thái "normal" mới sửa được nội dung
        for entry in (self.time_entry, self.day_entry, self.interval_entry):
            entry.configure(state="normal")
        self._set_entry(self.time_entry, spec.time)
        self._set_entry(self.day_entry, str(spec.day))
        self._set_entry(self.interval_entry, str(spec.interval_minutes))
        for index, variable in enumerate(self._weekday_vars):
            variable.set(index in spec.weekdays)
        self._update_field_visibility()

    def _update_field_visibility(self):
        """Chỉ hiện những ô phù hợp với kiểu lịch đang chọn."""
        kind = _KIND_BY_LABEL.get(self.kind_var.get(), "daily")
        visible = {
            self.row_time: kind in ("daily", "weekly", "monthly"),
            self.row_weekdays: kind == "weekly",
            self.row_day: kind == "monthly",
            self.row_interval: kind == "interval",
        }
        for row, show in visible.items():
            # Không dùng grid_remove(): CustomTkinter tự hiện lại widget khi đổi DPI (xem gui/dpi.py)
            if show:
                show_grid_widget(row)
            else:
                hide_grid_widget(row)

    def _read_spec(self) -> ScheduleSpec:
        """Đọc lịch từ các ô nhập. Ném ScheduleError nếu người dùng nhập sai."""
        kind = _KIND_BY_LABEL.get(self.kind_var.get(), "daily")
        current = self._selected_status()
        base = current.schedule if current is not None else ScheduleSpec()

        def read_int(entry: ctk.CTkEntry, fallback: int, label: str) -> int:
            text = entry.get().strip()
            if not text:
                return fallback
            try:
                return int(text)
            except ValueError as exc:
                raise ScheduleError(f"{label} phải là số nguyên") from exc

        return ScheduleSpec(
            kind=kind,
            time=self.time_entry.get().strip() or base.time,
            weekdays=tuple(index for index, variable in enumerate(self._weekday_vars) if variable.get()),
            day=read_int(self.day_entry, base.day, "Ngày trong tháng"),
            interval_minutes=read_int(self.interval_entry, base.interval_minutes, "Chu kỳ"),
        ).normalized()

    # ------------------------------------------------------------------
    # Thao tác
    # ------------------------------------------------------------------
    def _save(self):
        """Lưu thiết lập của tác vụ đang chọn và áp dụng ngay."""
        if self._manager is None or self._selected_key is None:
            return
        try:
            spec = self._read_spec()
            params = {key: entry.get().strip() for key, entry in self._param_entries.items()}
            self._manager.update(self._selected_key, enabled=bool(self.enabled_var.get()),
                                 schedule=spec, params=params)
        except ScheduleError as error:
            self._set_message(str(error), error=True)
            return
        except OSError as error:
            logger.exception("Không lưu được thiết lập tác vụ tự động")
            self._set_message(f"Không lưu được thiết lập: {error}", error=True)
            return
        self._apply_spec(spec)
        self._set_message(f"Đã lưu lúc {datetime.now().strftime('%H:%M:%S')}")
        self.refresh()

    def _toggle(self):
        """Bật/tắt nhanh tác vụ đang chọn (giữ nguyên lịch và tham số đã lưu)."""
        status = self._selected_status()
        if self._manager is None or status is None:
            return
        try:
            self._manager.update(status.key, enabled=not status.enabled)
        except ScheduleError as error:
            self._set_message(str(error), error=True)
            return
        except OSError as error:
            self._set_message(f"Không lưu được thiết lập: {error}", error=True)
            return
        self.enabled_var.set(not status.enabled)
        self._set_message("Đã bật tác vụ" if not status.enabled else "Đã tắt tác vụ")
        self.refresh()

    def _run_now(self):
        """Chạy thử tác vụ đang chọn ngay lập tức (trong luồng nền của bộ lập lịch)."""
        status = self._selected_status()
        if self._manager is None or status is None:
            return
        try:
            started = self._manager.run_now(status.key)
        except KeyError:
            self.refresh()
            return
        if started:
            self._set_message(f"Đang chạy \"{status.title}\"… kết quả sẽ hiện trong bảng")
        else:
            self._set_message("Tác vụ đang chạy dở, vui lòng chờ lượt này kết thúc", error=True)
        self.refresh()


if __name__ == "__main__":
    # Chạy thử độc lập: python src/gui/schedule_window.py (cần mở comment sys.path ở đầu tệp)
    from types import SimpleNamespace

    from gui.theme import apply_ttk_theme
    from schedule_work.builtin_tasks import register_builtin_tasks
    from schedule_work.scheduler import JobScheduler

    root = ctk.CTk()
    root.title("Test chức năng lập lịch")
    root.geometry("1200x720")
    apply_ttk_theme(root)

    demo_scheduler = JobScheduler()
    demo_manager = ScheduledTaskManager(demo_scheduler)
    register_builtin_tasks(demo_manager)
    demo_scheduler.start()

    page = SchedulePage(root, None, app_context=SimpleNamespace(task_manager=demo_manager))
    page.pack(fill="both", expand=True)
    page.on_show()
    root.mainloop()
    demo_scheduler.shutdown()
