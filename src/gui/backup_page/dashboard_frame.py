# -*- coding: utf-8 -*-
"""
DashboardFrame (tooltip ổn định + pie tooltip + trục & nhãn)
- KPI cards
- Biểu đồ cột + đường có trục X/Y, tick, nhãn, giá trị
- Biểu đồ tròn (pie chart) + legend + nhãn %
- Tooltip khi hover trên cột, điểm đường, và lát pie
- Vẽ lại có "debounce": kéo giãn cửa sổ không còn vẽ lại hai biểu đồ ở MỖI sự kiện <Configure>.
- Kích thước chữ/lề của biểu đồ tính theo tỉ lệ DPI của màn hình đang chứa cửa sổ và tự vẽ lại khi
  cửa sổ sang màn hình khác (Canvas thuần Tk không được CustomTkinter co giãn).
- Màu nền Canvas đổi theo chế độ sáng/tối.
- SỐ LIỆU THẬT: khi đã kết nối SQL Server (mục "Kết nối"), trang đọc lịch sử sao lưu trong msdb và
  nhật ký lỗi của máy chủ (services.sql_server_monitor.load_dashboard_data) để hiển thị số bản sao
  lưu mỗi ngày, tỷ lệ FULL/DIFF/LOG trong 24 giờ, số lần sao lưu lỗi và các bản sao lưu gần nhất.
  Chưa kết nối thì trang hiện dữ liệu MINH HỌA và ghi rõ điều đó ngay dưới tiêu đề.
"""

import datetime as dt
import json
import logging
import math
import random
from typing import Any, Dict, List, Tuple

import customtkinter as ctk

from core.paths import find_resource
from gui.backup_page.base import BackupFrame
from gui.dpi import get_scaling
from gui.widgets import create_table
from services import sql_server_monitor as monitor
from services.sql_server_session import describe_sql_error

logger = logging.getLogger(__name__)

SAMPLE_SOURCE_TEXT = ("Dữ liệu MINH HỌA - hãy kết nối SQL Server ở mục \"Kết nối\" để xem số liệu thật "
                      "của máy chủ.")
SOURCE_SAMPLE_COLOR = "#f59e0b"
SOURCE_LIVE_COLOR = "#22c55e"
SOURCE_ERROR_COLOR = "#f87171"
FAILED_ROW_COLOR = "#fecaca"

_SAMPLE_FILE = "dashboard_sample.json"  # nếu tồn tại sẽ đọc; nếu không sẽ sinh dữ liệu mẫu
_REDRAW_DELAY_MS = 60                   # gom các sự kiện đổi kích thước liên tiếp thành một lần vẽ
_TOOLTIP_HIDE_DELAY_MS = 100            # tránh nhấp nháy khi di chuột qua ranh giới phần tử

_AXIS_COLOR = "#94a3b8"
_TICK_TEXT_COLOR = "#9ca3af"
_BAR_COLOR = "#60a5fa"
_LINE_COLOR = "#34d399"
_PIE_PALETTE = ["#60a5fa", "#34d399", "#fbbf24", "#f87171", "#a78bfa", "#fb7185", "#4ade80"]


class DashboardFrame(BackupFrame):
    """Trang tổng quan: số liệu thật khi đã kết nối SQL Server, dữ liệu minh họa khi chưa kết nối."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._needs_reload = True       # Nạp số liệu thật ở lần hiển thị đầu tiên / sau khi đổi kết nối
        self._load_token = 0            # Bỏ qua kết quả của lượt tải cũ
        self._kpi_labels: Dict[str, ctk.CTkLabel] = {}

        # Vùng hit-test để tooltip (combo chart)
        self._bar_regions: List[dict] = []     # {x0,y0,x1,y1,label,value}
        self._line_points: List[dict] = []     # {cx,cy,label,value}

        # Trạng thái pie để hit-test tooltip
        self._pie_state: Dict[str, Any] = {
            "cx": 0, "cy": 0, "r": 0,
            "slices": [],   # list of {label, value, start, extent}
            "total": 1
        }

        # Bố cục:
        self.grid_rowconfigure(2, weight=1)
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # --- Tiêu đề + nguồn dữ liệu + nút làm mới ---
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")
        header.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(header, text="Dashboard", font=ctk.CTkFont(size=18, weight="bold")).grid(
            row=0, column=0, sticky="w"
        )
        self.lbl_source = ctk.CTkLabel(header, text=SAMPLE_SOURCE_TEXT, anchor="w",
                                       text_color=SOURCE_SAMPLE_COLOR)
        self.lbl_source.grid(row=0, column=1, padx=16, sticky="ew")
        self.btn_reload = ctk.CTkButton(header, text="↻ Làm mới", width=110,
                                        command=lambda: self.reload_live(notify=True))
        self.btn_reload.grid(row=0, column=2, sticky="e")

        # --- Dữ liệu (minh họa cho tới khi nạp được số liệu thật) ---
        self.data = self._load_or_build()
        cards = self.data["cards"]

        # --- KPI Cards ---
        cards_row = ctk.CTkFrame(self)
        cards_row.grid(row=1, column=0, padx=16, pady=8, sticky="ew")
        cards_row.grid_columnconfigure((0, 1, 2, 3), weight=1)
        self._kpi_card(cards_row, 0, "databases", "Databases", str(cards["databases"]))
        self._kpi_card(cards_row, 1, "backups_24h", "Backups (24h)", str(cards["backups_24h"]))
        self._kpi_card(cards_row, 2, "failures_7d", "Failures (7d)", str(cards["failures_7d"]))
        self._kpi_card(cards_row, 3, "storage_used", "Backup size (7d)", cards["storage_used"])

        # --- Khu chart: cột+đường & pie ---
        charts_wrap = ctk.CTkFrame(self)
        charts_wrap.grid(row=2, column=0, padx=16, pady=(0, 8), sticky="nsew")
        charts_wrap.grid_columnconfigure(0, weight=2)
        charts_wrap.grid_columnconfigure(1, weight=1)
        charts_wrap.grid_rowconfigure(0, weight=1)

        bg_color = self._canvas_background()
        self.combo_canvas = ctk.CTkCanvas(charts_wrap, highlightthickness=0, bg=bg_color)
        self.combo_canvas.grid(row=0, column=0, sticky="nsew", padx=(8, 8), pady=8)

        self.pie_canvas = ctk.CTkCanvas(charts_wrap, highlightthickness=0, bg=bg_color)
        self.pie_canvas.grid(row=0, column=1, sticky="nsew", padx=(8, 8), pady=8)

        # Tooltip: tạo đúng 1 toplevel, ẩn sẵn
        self._tip_win = ctk.CTkToplevel(self)
        self._tip_win.overrideredirect(True)
        self._tip_win.withdraw()
        self._tip_win.attributes("-topmost", True)
        self._tip_lbl = ctk.CTkLabel(
            self._tip_win, text="", fg_color="#111827", text_color="#e5e7eb",
            corner_radius=6, padx=8, pady=6, font=ctk.CTkFont(size=11)
        )
        self._tip_lbl.pack()

        # Vẽ lại (có gom sự kiện) & ẩn tooltip khi thay đổi kích thước
        self.combo_canvas.bind("<Configure>", self._on_canvas_configure)
        self.pie_canvas.bind("<Configure>", self._on_canvas_configure)

        # Hover events (combo & pie)
        self.combo_canvas.bind("<Motion>", self._on_combo_motion)
        self.combo_canvas.bind("<Leave>", self._on_canvas_leave)
        self.pie_canvas.bind("<Motion>", self._on_pie_motion)
        self.pie_canvas.bind("<Leave>", self._on_canvas_leave)

        # --- Bảng Recent Jobs ---
        table_frame = ctk.CTkFrame(self)
        table_frame.grid(row=3, column=0, padx=16, pady=(0, 16), sticky="nsew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        self.tv, scrollbar = create_table(table_frame, [
            ("when", "When", 160, "w"),
            ("db", "Db", 180, "w"),
            ("type", "Type", 90, "w"),
            ("status", "Status", 90, "w"),
            ("size", "Size", 90, "w"),
        ])
        self.tv.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tv.tag_configure("failed", background=FAILED_ROW_COLOR)
        self._fill_recent_jobs()

        # Vẽ lần đầu sau khi bố cục đã ổn định
        self._request_redraw()

    # ---------------------------------------------------------------------
    # Số liệu thật từ SQL Server
    # ---------------------------------------------------------------------
    def on_show(self):
        """Trang được mở: nạp số liệu thật nếu đã kết nối (lần đầu hoặc sau khi đổi kết nối)."""
        if self._needs_reload and self.sql.is_configured:
            self.reload_live()

    def on_connection_changed(self):
        """Kết nối vừa thay đổi: nạp lại theo máy chủ mới, hoặc quay về dữ liệu minh họa nếu đã ngắt."""
        self._needs_reload = True
        if not self.sql.is_configured:
            self._load_token += 1       # Bỏ kết quả của lượt tải đang chạy (nếu có)
            self._apply_data(self._load_or_build())
            self.lbl_source.configure(text=SAMPLE_SOURCE_TEXT, text_color=SOURCE_SAMPLE_COLOR)
        elif self.winfo_ismapped():
            self.reload_live()

    def reload_live(self, notify: bool = False):
        """Đọc số liệu thật ở luồng nền rồi cập nhật thẻ số liệu, biểu đồ và bảng."""
        if not self.require_connection(notify=notify):
            return
        self._needs_reload = False
        self._load_token += 1
        token = self._load_token
        self.btn_reload.configure(state="disabled")
        self.lbl_source.configure(text="Đang đọc số liệu từ máy chủ...", text_color=SOURCE_SAMPLE_COLOR)
        info = self.sql.info
        server = info.server if info is not None else "?"

        def loaded(data: Dict[str, Any]):
            if token != self._load_token:
                return
            self._apply_data(data)
            notes = "  (" + "; ".join(data.get("notes") or []) + ")" if data.get("notes") else ""
            self.lbl_source.configure(
                text=f"Số liệu thật của máy chủ {server} - cập nhật lúc "
                     f"{dt.datetime.now().strftime('%H:%M:%S')}{notes}",
                text_color=SOURCE_LIVE_COLOR)

        def failed(error: BaseException):
            if token != self._load_token:
                return
            self.lbl_source.configure(
                text="Không đọc được số liệu (đang hiển thị dữ liệu cũ): "
                     + describe_sql_error(error).splitlines()[0],
                text_color=SOURCE_ERROR_COLOR)

        self.run_async(lambda: monitor.load_dashboard_data(self.sql),
                       on_success=loaded, on_error=failed,
                       on_done=lambda: self.btn_reload.configure(state="normal"),
                       name="DashboardData")

    def _apply_data(self, data: Dict[str, Any]):
        """Đưa một bộ dữ liệu (thật hoặc minh họa) lên thẻ số liệu, bảng và biểu đồ."""
        self.data = data
        cards = data.get("cards") or {}
        for key, label in self._kpi_labels.items():
            label.configure(text=str(cards.get(key, "?")))
        self._fill_recent_jobs()
        self._request_redraw()

    def _fill_recent_jobs(self):
        """Điền bảng các bản sao lưu gần nhất; dòng thất bại được tô nền đỏ nhạt."""
        self.tv.delete(*self.tv.get_children())
        for job in self.data.get("recent_jobs") or []:
            failed = str(job.get("status", "")).upper() == "FAIL"
            self.tv.insert("", "end", tags=("failed",) if failed else (), values=(
                job.get("when", ""), job.get("db", ""), job.get("type", ""), job.get("status", ""),
                job.get("size", "")))

    # ---------------------------------------------------------------------
    # Co giãn / chế độ sáng tối
    # ---------------------------------------------------------------------
    def _scale(self, value: float) -> int:
        """Đổi kích thước ở tỉ lệ 100% sang điểm ảnh theo DPI của màn hình hiện tại."""
        return max(1, round(value * get_scaling(self)))

    def _font(self, size: float, *style: str) -> tuple:
        """Phông chữ theo ĐIỂM ẢNH (cỡ âm) để co giãn đúng theo màn hình."""
        return ("Arial", -max(8, round(size * 1.3333 * get_scaling(self))), *style)

    def _canvas_background(self) -> str:
        return self._resolve_color(self.cget("fg_color"))

    def _set_scaling(self, *args, **kwargs):
        """CustomTkinter gọi khi cửa sổ đổi tỉ lệ DPI: vẽ lại biểu đồ theo tỉ lệ mới."""
        super()._set_scaling(*args, **kwargs)
        self._request_redraw()

    def _set_appearance_mode(self, mode_string):
        """CustomTkinter gọi khi đổi chế độ sáng/tối: cập nhật màu nền Canvas."""
        super()._set_appearance_mode(mode_string)
        if hasattr(self, "combo_canvas"):
            self._request_redraw()

    # ---------------------------------------------------------------------
    # VẼ BIỂU ĐỒ
    # ---------------------------------------------------------------------
    def _on_canvas_configure(self, _event=None):
        self._hide_tooltip(force=True)
        self._request_redraw()

    def _request_redraw(self):
        """Hẹn vẽ lại; nhiều yêu cầu liên tiếp chỉ vẽ một lần."""
        if self.is_alive and hasattr(self, "pie_canvas"):
            self.debounce("redraw", _REDRAW_DELAY_MS, self._redraw_charts)

    def _redraw_charts(self):
        """Vẽ lại cả 2 canvas; luôn ẩn tooltip để tránh “kẹt” tooltip cũ."""
        self._hide_tooltip(force=True)
        background = self._canvas_background()
        self.combo_canvas.configure(bg=background)
        self.pie_canvas.configure(bg=background)

        bars = list(self.data.get("bar_series") or [])
        line = list(self.data.get("line_series") or [])

        # Combo chart: nhãn trục X là ngày (số liệu thật) hoặc M1..Mn (dữ liệu minh họa)
        x_labels = self.data.get("x_labels") or [f"M{i+1}" for i in range(len(bars))]
        self._draw_combo_chart(self.combo_canvas, bars, line, x_labels=list(x_labels))

        # Pie chart: số liệu thật có sẵn tỷ lệ FULL/DIFF/LOG; dữ liệu minh họa thì suy ra từ các cột
        pie_data = self.data.get("pie")
        if pie_data is None:
            pie_data = [
                ("FULL", max(1, sum(bars[:4]) // 4 if bars else 5)),
                ("DIFF", max(1, sum(bars[4:8]) // 4 if bars else 4)),
                ("LOG",  max(1, sum(bars[8:]) // 4 if bars else 7)),
            ]
        self._draw_pie_chart(self.pie_canvas, [(str(label), int(value)) for label, value in pie_data],
                             title=str(self.data.get("pie_title") or "Tỷ lệ backup 24h"))

    # ------------------ COMBO CHART (CỘT + ĐƯỜNG) ------------------

    def _draw_combo_chart(self, canvas: ctk.CTkCanvas, bars: List[int], line: List[int],
                          x_labels: List[str]):
        canvas.delete("all")
        self._bar_regions.clear()
        self._line_points.clear()

        scale = self._scale
        # Vẽ theo kích thước THẬT của canvas. (Bản cũ ép tối thiểu 280 điểm ảnh chiều cao: khi cửa sổ
        # thấp hơn, phần đáy biểu đồ - nhãn trục X - bị vẽ ra ngoài vùng nhìn thấy.)
        w = max(scale(320), canvas.winfo_width() or scale(800))
        h = max(scale(150), canvas.winfo_height() or scale(280))

        left, right, top, bottom = scale(56), scale(24), scale(34), scale(48)
        inner_w = w - left - right
        inner_h = h - top - bottom
        if inner_w <= 0 or inner_h <= 0:
            return

        font_small = self._font(9)
        font_small_bold = self._font(9, "bold")
        font_italic = self._font(10, "italic")

        baseline_y = h - bottom
        canvas.create_line(left, baseline_y, left, top, fill=_AXIS_COLOR)
        canvas.create_line(left, baseline_y, w - right, baseline_y, fill=_AXIS_COLOR)

        n = max(len(bars), len(line))
        if n == 0:
            return
        max_v = max(1, max(bars + line) if (bars or line) else 1)

        ticks = 5
        step_v = max(1, (max_v + (ticks - 1)) // ticks)
        for index in range(0, ticks + 1):
            value = index * step_v
            y = baseline_y - int(inner_h * (value / (step_v * ticks)))
            canvas.create_line(left - scale(4), y, left, y, fill=_AXIS_COLOR)
            canvas.create_text(left - scale(8), y, text=str(value), anchor="e",
                               fill=_TICK_TEXT_COLOR, font=font_small)

        canvas.create_text(left, h - scale(8), text=str(self.data.get("x_title") or "Trục X"),
                           anchor="w", fill=_TICK_TEXT_COLOR, font=font_italic)
        canvas.create_text(scale(8), scale(10), text=str(self.data.get("y_title") or "Trục Y"),
                           anchor="w", fill=_TICK_TEXT_COLOR, font=font_italic)

        gap = max(scale(6), inner_w // (n * 6))
        bar_w = max(scale(10), (inner_w - gap * (n + 1)) // n)
        x = left + gap

        value_on_bar = "#e5e7eb"
        x_centers: List[int] = []

        for i in range(n):
            v = bars[i] if i < len(bars) else 0
            bh = int(inner_h * (v / (step_v * ticks)))
            x0, y0 = x, baseline_y - bh
            x1, y1 = x + bar_w, baseline_y
            canvas.create_rectangle(x0, y0, x1, y1, fill=_BAR_COLOR, width=0)
            canvas.create_text((x0 + x1) // 2, y0 - scale(10), text=str(v), fill=value_on_bar,
                               font=font_small_bold)
            lbl = x_labels[i] if i < len(x_labels) else f"{i+1}"
            canvas.create_text((x0 + x1) // 2, baseline_y + scale(14), text=lbl, fill="#cbd5e1",
                               font=font_small)
            self._bar_regions.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "label": lbl, "value": v})
            x_centers.append((x0 + x1) // 2)
            x += bar_w + gap

        marker_r = scale(3)
        pts: List[Tuple[int, int]] = []
        for i in range(n):
            v = line[i] if i < len(line) else 0
            lh = int(inner_h * (v / (step_v * ticks)))
            cx = x_centers[i] if i < len(x_centers) else (left + gap + bar_w // 2 + i * (bar_w + gap))
            pts.append((cx, baseline_y - lh))

        for i in range(1, len(pts)):
            canvas.create_line(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1],
                               fill=_LINE_COLOR, width=scale(2))

        for i, (cx, cy) in enumerate(pts):
            canvas.create_oval(cx - marker_r, cy - marker_r, cx + marker_r, cy + marker_r,
                               fill=_LINE_COLOR, width=0)
            v = line[i] if i < len(line) else 0
            canvas.create_text(cx + scale(12), cy - scale(10), text=str(v), fill="#86efac",
                               font=font_small_bold, anchor="w")
            lbl = x_labels[i] if i < len(x_labels) else f"{i+1}"
            self._line_points.append({"cx": cx, "cy": cy, "label": lbl, "value": v})

        # Chú giải: một hàng ngang ở dải trống phía trên biểu đồ (bản cũ đặt khung chú giải đè lên cột).
        # Vẽ từ mép phải sang trái; bbox() cho bề rộng thật của chữ ở mọi tỉ lệ DPI.
        bar_label = str(self.data.get("bar_label") or "Cột (bar_series)")
        line_label = str(self.data.get("line_label") or "Đường (line_series)")
        legend_y = scale(12)
        item = canvas.create_text(w - right, legend_y, text=line_label, anchor="e",
                                  fill="#cbd5e1", font=font_small)
        x = canvas.bbox(item)[0] - scale(6)
        canvas.create_line(x - scale(20), legend_y, x, legend_y, fill=_LINE_COLOR, width=scale(2))
        item = canvas.create_text(x - scale(36), legend_y, text=bar_label, anchor="e",
                                  fill="#cbd5e1", font=font_small)
        x = canvas.bbox(item)[0] - scale(6)
        canvas.create_rectangle(x - scale(14), legend_y - scale(6), x, legend_y + scale(6),
                                fill=_BAR_COLOR, width=0)

    # --------------------------- PIE CHART ---------------------------

    def _draw_pie_chart(self, canvas: ctk.CTkCanvas, items: List[Tuple[str, int]], title: str = ""):
        canvas.delete("all")
        self._pie_state.update({"slices": [], "total": 1})

        scale = self._scale
        # Theo kích thước thật của canvas (xem ghi chú ở _draw_combo_chart)
        w = max(scale(220), canvas.winfo_width() or scale(320))
        h = max(scale(150), canvas.winfo_height() or scale(260))

        cx, cy = w // 2 - scale(20), h // 2 + scale(8)
        r = max(scale(30), min(w, h - scale(36)) // 3)

        real_total = sum(max(0, v) for _, v in items)
        total = real_total or 1
        font_small = self._font(9)
        font_small_bold = self._font(9, "bold")

        if title:
            canvas.create_text(scale(12), scale(10), text=title, fill="#e5e7eb", anchor="w",
                               font=self._font(11, "bold"))

        bg_color = self._canvas_background()

        if real_total == 0:
            # Số liệu thật có thể bằng 0 (không có bản sao lưu nào trong 24 giờ): ghi rõ thay vì vẽ
            # một hình tròn rỗng khó hiểu
            canvas.create_text(w // 2, h // 2, text="Không có bản sao lưu\nnào trong 24 giờ qua",
                               fill="#f59e0b", font=self._font(10, "bold"), justify="center")
            self._pie_state.update({"cx": cx, "cy": cy, "r": 0, "total": 1})
            return

        start = 0.0
        for idx, (label, value) in enumerate(items):
            color = _PIE_PALETTE[idx % len(_PIE_PALETTE)]
            if value <= 0:
                # Lát 0% không vẽ (Tk vẽ extent=0 thành một đường kẻ) nhưng vẫn có trong chú giải
                self._pie_state["slices"].append({
                    "label": label, "value": 0, "start": start, "extent": 0.0, "color": color
                })
                continue
            extent = (value / total) * 360.0
            if extent >= 359.999:
                extent = 359.999    # Tk không vẽ được cung tròn đủ 360 độ
            canvas.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=start, extent=extent,
                fill=color, outline=bg_color, width=1, style="pieslice"
            )
            # Nhãn %
            rad = math.radians(start + extent / 2.0)
            tx = cx + int(r * 0.6 * math.cos(rad))
            ty = cy - int(r * 0.6 * math.sin(rad))
            canvas.create_text(tx, ty, text=f"{(value / total) * 100:.0f}%", fill="#0f172a",
                               font=font_small_bold)

            # Lưu lát để hit-test
            self._pie_state["slices"].append({
                "label": label, "value": value, "start": start, "extent": extent, "color": color
            })
            start += extent

        # Legend
        legend_x = cx + r + scale(16)
        if legend_x + scale(130) > w:
            legend_x = w - scale(130)
        y = scale(36)
        for item in self._pie_state["slices"]:
            pct = (item["value"] / total) * 100.0
            canvas.create_rectangle(legend_x, y, legend_x + scale(14), y + scale(14),
                                    fill=item["color"], width=0)
            canvas.create_text(
                legend_x + scale(18), y + scale(7),
                text=f"{item['label']}: {item['value']} ({pct:.0f}%)",
                anchor="w", fill="#cbd5e1", font=font_small
            )
            y += scale(20)

        # Cập nhật tâm, bán kính & total cho hit-test tooltip
        self._pie_state.update({"cx": cx, "cy": cy, "r": r, "total": total})

    # ---------------------------------------------------------------------
    # Tooltip & Hit-test
    # ---------------------------------------------------------------------

    def _on_canvas_leave(self, _event=None):
        """Khi rời khỏi bất kỳ canvas nào -> ẩn tooltip."""
        self._hide_tooltip()

    def _on_combo_motion(self, event):
        """Hover trên combo chart: ưu tiên điểm line, sau đó tới cột."""
        x, y = event.x, event.y

        point = self._hit_line_point(x, y, radius=self._scale(6))
        if point:
            self._show_tooltip_at(event.widget, x, y, f"{point['label']}\nLine: {point['value']}")
            return

        bar = self._hit_bar(x, y)
        if bar:
            self._show_tooltip_at(event.widget, x, y, f"{bar['label']}\nBar: {bar['value']}")
        else:
            self._hide_tooltip()

    def _on_pie_motion(self, event):
        """Hover trên pie chart: xác định lát đang trỏ và hiển thị tooltip."""
        info = self._hit_pie(event.x, event.y)
        if info:
            label, value, pct = info
            self._show_tooltip_at(event.widget, event.x, event.y, f"{label}\n{value} ({pct:.0f}%)")
        else:
            self._hide_tooltip()

    # --- hit-test helpers ---
    def _hit_bar(self, x: int, y: int):
        for region in self._bar_regions:
            if region["x0"] <= x <= region["x1"] and region["y0"] <= y <= region["y1"]:
                return region
        return None

    def _hit_line_point(self, x: int, y: int, radius: int = 6):
        radius_squared = radius * radius
        for point in self._line_points:
            dx = x - point["cx"]
            dy = y - point["cy"]
            if dx * dx + dy * dy <= radius_squared:
                return point
        return None

    def _hit_pie(self, x: int, y: int):
        """Trả về (label, value, pct) nếu (x,y) nằm trong lát pie; ngược lại None."""
        cx, cy, r = self._pie_state["cx"], self._pie_state["cy"], self._pie_state["r"]
        if r <= 0:
            return None
        dx, dy = x - cx, cy - y  # chú ý trục y ngược
        if dx * dx + dy * dy > r * r:
            return None

        angle = math.degrees(math.atan2(dy, dx))
        if angle < 0:
            angle += 360.0

        total = self._pie_state.get("total", 1) or 1
        for item in self._pie_state["slices"]:
            # Tkinter đo góc từ 0 theo chiều ngược kim đồng hồ
            if item["extent"] > 0 and item["start"] <= angle <= item["start"] + item["extent"]:
                return item["label"], item["value"], (item["value"] / total) * 100.0
        return None

    # --- tooltip core ---
    def _show_tooltip_at(self, widget, x: int, y: int, text: str):
        """Hiển thị tooltip tại toạ độ (x,y) tương đối của `widget`."""
        # Hủy lịch ẩn nếu đang chờ
        self.cancel_debounce("hide_tooltip")

        self._tip_lbl.configure(text=text)
        # Vị trí tuyệt đối theo màn hình
        x_root = widget.winfo_rootx() + x + self._scale(16)
        y_root = widget.winfo_rooty() + y + self._scale(16)
        self._tip_win.geometry(f"+{x_root}+{y_root}")
        self._tip_win.deiconify()

    def _hide_tooltip(self, force: bool = False):
        """Ẩn tooltip ngay (force=True) hoặc sau một khoảng ngắn (debounce)."""
        if not hasattr(self, "_tip_win"):
            return
        if force:
            self.cancel_debounce("hide_tooltip")
            self._withdraw_tooltip()
            return
        self.debounce("hide_tooltip", _TOOLTIP_HIDE_DELAY_MS, self._withdraw_tooltip)

    def _withdraw_tooltip(self):
        try:
            self._tip_win.withdraw()
        except Exception:  # pylint: disable=broad-except
            pass   # Tooltip đã bị hủy cùng trang

    def on_hide(self):
        """Chuyển sang mục khác thì không để tooltip treo trên màn hình."""
        self._hide_tooltip(force=True)

    # ---------------------------------------------------------------------
    # KPI + DATA
    # ---------------------------------------------------------------------

    def _kpi_card(self, parent, col, key, title, value):
        """Thẻ số liệu; nhãn giá trị được giữ lại theo `key` để cập nhật khi có số liệu mới."""
        card = ctk.CTkFrame(parent)
        card.grid(row=0, column=col, padx=8, pady=8, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(card, text=title, text_color="#9ca3af").grid(
            row=0, column=0, padx=12, pady=(10, 2), sticky="w"
        )
        value_label = ctk.CTkLabel(card, text=value, font=ctk.CTkFont(size=22, weight="bold"))
        value_label.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="w")
        self._kpi_labels[key] = value_label

    def _resolve_color(self, color):
        """
        customtkinter có thể trả tuple/list màu [light, dark]; tkinter không hiểu.
        Chọn đúng màu theo appearance mode để dùng cho Canvas/outline.
        """
        if isinstance(color, (tuple, list)) and len(color) >= 2:
            return color[0] if ctk.get_appearance_mode() == "Light" else color[1]
        return color

    def _load_or_build(self) -> Dict[str, Any]:
        """Đọc dữ liệu mẫu từ tệp nếu có; nếu không thì sinh dữ liệu minh họa ổn định theo ngày."""
        sample_path = find_resource(_SAMPLE_FILE)
        if sample_path is not None:
            try:
                with open(sample_path, "r", encoding="utf-8") as stream:
                    data = json.load(stream)
                if all(key in data for key in ("cards", "bar_series", "line_series", "recent_jobs")):
                    return data
                logger.warning("Tệp %s thiếu trường dữ liệu; dùng dữ liệu minh họa", sample_path)
            except (OSError, ValueError) as error:
                logger.warning("Không đọc được %s: %s", sample_path, error)

        rnd = random.Random(dt.date.today().toordinal())
        bars = [rnd.randint(3, 20) for _ in range(12)]
        line = [max(1, b - rnd.randint(0, 4)) for b in bars]
        now = dt.datetime.now().replace(microsecond=0)
        jobs = []
        for _ in range(18):
            ts = now - dt.timedelta(minutes=rnd.randint(5, 600))
            jobs.append(
                {
                    "when": ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "db": f"DB_{rnd.randint(1,5)}",
                    "type": rnd.choice(["FULL", "DIFF", "LOG"]),
                    "status": rnd.choice(["OK", "OK", "OK", "FAIL"]),
                    "size": f"{rnd.randint(50, 900)} MB",
                }
            )
        return {
            "cards": {
                "databases": rnd.randint(2, 12),
                "backups_24h": sum(bars[-4:]),
                "failures_7d": rnd.randint(0, 3),
                "storage_used": f"{rnd.randint(40, 260)} GB",
            },
            "bar_series": bars,
            "line_series": line,
            "recent_jobs": sorted(jobs, key=lambda j: j["when"], reverse=True),
        }
