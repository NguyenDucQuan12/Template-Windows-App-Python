# Trang backup: mục Tổng quan

Mục "Tổng quan" (khóa `Dashboard`) là trang đầu tiên người dùng thấy khi muốn xem tình hình sao lưu: bốn thẻ số liệu (KPI), biểu đồ cột + đường theo ngày, biểu đồ tròn tỷ lệ FULL/DIFF/LOG và bảng các bản sao lưu gần nhất. Khi đã kết nối SQL Server, số liệu đọc từ `msdb` qua `services.sql_server_monitor`; chưa kết nối thì trang hiện dữ liệu minh họa để giao diện không trống.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/backup_page/dashboard_frame.py`](../../src/gui/backup_page/dashboard_frame.py) | 647 | Khung Tổng quan: thẻ KPI, biểu đồ vẽ tay bằng Canvas, tooltip, bảng bản sao lưu gần nhất |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/backup_page/dashboard_frame.py`

**Vai trò.** Định nghĩa lớp `DashboardFrame` (kế thừa `BackupFrame` ở `src/gui/backup_page/base.py`, vốn kế thừa `BasePage` ở `src/gui/base_page.py`). Trang `DatabasePage` trong `src/gui/database_window.py` tạo khung này ở lần mở đầu tiên (từ điển `_PAGE_CLASSES`, khóa `"Dashboard"`, hàm `_get_page`) rồi gọi các hook `on_show`, `on_hide`, `on_connection_changed`. Tệp dựa vào `services.sql_server_monitor.load_dashboard_data` để lấy số liệu thật, `gui.widgets.create_table` để dựng bảng và `gui.dpi.get_scaling` để vẽ đúng cỡ trên màn hình có DPI khác 100%.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng số, màu | 36–51 | Văn bản/màu nguồn dữ liệu, độ trễ vẽ lại, bảng màu biểu đồ |
| `DashboardFrame.__init__` | 57–160 | Dựng bố cục: tiêu đề, 4 thẻ KPI, hai Canvas, tooltip, bảng |
| `on_show` / `on_connection_changed` / `reload_live` | 165–213 | Nạp số liệu thật ở luồng nền |
| `_apply_data` / `_fill_recent_jobs` | 215–231 | Đưa dữ liệu lên thẻ, bảng, biểu đồ |
| `_scale` / `_font` / `_set_scaling` / `_set_appearance_mode` | 236–256 | Co giãn theo DPI, đổi màu nền sáng/tối |
| `_request_redraw` / `_redraw_charts` | 261–293 | Vẽ lại có gom sự kiện (debounce) |
| `_draw_combo_chart` | 297–398 | Biểu đồ cột + đường có trục |
| `_draw_pie_chart` | 402–480 | Biểu đồ tròn + chú giải |
| Tooltip và hit-test | 486–581 | Hover lên cột, điểm đường, lát tròn |
| `_kpi_card`, `_resolve_color`, `_load_or_build` | 587–647 | Thẻ KPI, đổi màu CTk, dữ liệu minh họa |

### Dòng 1–16 — Docstring đầu tệp

```python
# ◄ Dòng khai báo mã hóa tệp (UTF-8); Python 3 mặc định đã là UTF-8 nên chỉ mang tính tương thích với trình soạn thảo cũ.
# -*- coding: utf-8 -*-
# ◄ Docstring của module: liệt kê các tính năng của trang (đọc cho người bảo trì, không chạy gì cả).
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
```

Docstring này là bản tóm tắt tính năng quan trọng nhất của tệp: debounce khi kéo giãn cửa sổ, vẽ theo DPI, đổi màu sáng/tối, và hai chế độ dữ liệu (thật / minh họa).

### Dòng 18–34 — Import và logger

```python
import datetime as dt    # ◄ thư viện chuẩn: ngày giờ, dùng alias dt để khỏi lẫn với lớp datetime
import json    # ◄ đọc tệp dữ liệu mẫu dashboard_sample.json
import logging    # ◄ ghi nhật ký (cảnh báo khi tệp mẫu hỏng)
import math    # ◄ sin/cos/atan2 để vẽ và dò lát biểu đồ tròn
import random    # ◄ sinh số ngẫu nhiên cho dữ liệu minh họa
from typing import Any, Dict, List, Tuple    # ◄ các kiểu gợi ý (type hint) cho từ điển/danh sách

import customtkinter as ctk    # ◄ CustomTkinter: bộ widget giao diện (CTkFrame, CTkLabel, CTkCanvas...)

from core.paths import find_resource    # ◄ find_resource: tìm tệp tài nguyên cạnh phần mềm (src/core/paths.py)
from gui.backup_page.base import BackupFrame    # ◄ lớp cơ sở của mọi mục trong trang Cơ sở dữ liệu
from gui.dpi import get_scaling    # ◄ get_scaling: tỉ lệ DPI của cửa sổ chứa widget (src/gui/dpi.py)
from gui.widgets import create_table    # ◄ create_table: dựng bảng Treeview kèm thanh cuộn (src/gui/widgets.py)
from services import sql_server_monitor as monitor    # ◄ module đọc số liệu giám sát từ SQL Server; đặt alias monitor cho ngắn
from services.sql_server_session import describe_sql_error    # ◄ biến lỗi SQL thành câu tiếng Việt dễ hiểu

logger = logging.getLogger(__name__)    # ◄ logger riêng của module, tên là gui.backup_page.dashboard_frame
```

### Dòng 36–51 — Hằng số văn bản, màu, độ trễ

```python
# ◄ Dòng chữ hiện dưới tiêu đề khi chưa kết nối (đang dùng dữ liệu minh họa)
SAMPLE_SOURCE_TEXT = ("Dữ liệu MINH HỌA - hãy kết nối SQL Server ở mục \"Kết nối\" để xem số liệu thật "
                      "của máy chủ.")
SOURCE_SAMPLE_COLOR = "#f59e0b"    # ◄ màu cam: đang chờ / dữ liệu minh họa
SOURCE_LIVE_COLOR = "#22c55e"    # ◄ màu xanh lá: số liệu thật đã tải xong
SOURCE_ERROR_COLOR = "#f87171"    # ◄ màu đỏ nhạt: đọc số liệu lỗi
FAILED_ROW_COLOR = "#fecaca"    # ◄ nền dòng bảng của bản sao lưu thất bại

# ◄ tên tệp mẫu tùy chọn; nếu có sẽ được đọc thay vì sinh ngẫu nhiên
_SAMPLE_FILE = "dashboard_sample.json"  # nếu tồn tại sẽ đọc; nếu không sẽ sinh dữ liệu mẫu
# ◄ mili giây chờ trước khi vẽ lại; các yêu cầu vẽ dồn dập chỉ vẽ một lần
_REDRAW_DELAY_MS = 60                   # gom các sự kiện đổi kích thước liên tiếp thành một lần vẽ
# ◄ mili giây chờ trước khi ẩn tooltip, tránh nhấp nháy khi chuột lướt qua mép
_TOOLTIP_HIDE_DELAY_MS = 100            # tránh nhấp nháy khi di chuột qua ranh giới phần tử

_AXIS_COLOR = "#94a3b8"    # ◄ màu trục
_TICK_TEXT_COLOR = "#9ca3af"    # ◄ màu số trên trục
_BAR_COLOR = "#60a5fa"    # ◄ màu cột
_LINE_COLOR = "#34d399"    # ◄ màu đường
# ◄ bảng màu các lát biểu đồ tròn, dùng xoay vòng khi nhiều lát hơn 7
_PIE_PALETTE = ["#60a5fa", "#34d399", "#fbbf24", "#f87171", "#a78bfa", "#fb7185", "#4ade80"]
```

Các màu ghi dạng mã hex vì `tkinter.Canvas` không hiểu màu dạng `(sáng, tối)` của CustomTkinter; riêng màu nền Canvas phải đổi theo chế độ sáng/tối nên được tính bằng `_canvas_background` (dòng 244).

### Dòng 54–72 — Lớp `DashboardFrame` và các biến trạng thái

```python
class DashboardFrame(BackupFrame):    # ◄ lớp trang Tổng quan, kế thừa BackupFrame (có self.sql, run_async, debounce...)
    """Trang tổng quan: số liệu thật khi đã kết nối SQL Server, dữ liệu minh họa khi chưa kết nối."""

    def __init__(self, parent, owner_page):    # ◄ hàm khởi tạo nhận widget cha (khung nội dung) và trang DatabasePage chủ
        super().__init__(parent, owner_page)    # ◄ gọi lớp cha để dựng khung và gắn self.owner
        # ◄ cờ: cần nạp số liệu thật ở lần hiển thị tới (lần đầu hoặc sau khi đổi kết nối)
        self._needs_reload = True       # Nạp số liệu thật ở lần hiển thị đầu tiên / sau khi đổi kết nối
        self._load_token = 0            # Bỏ qua kết quả của lượt tải cũ    # ◄ số thứ tự lượt tải; kết quả của lượt cũ (token khác) bị bỏ qua
        self._kpi_labels: Dict[str, ctk.CTkLabel] = {}    # ◄ nhãn giá trị của các thẻ KPI, tra theo khóa để cập nhật khi có dữ liệu mới

        # Vùng hit-test để tooltip (combo chart)
        self._bar_regions: List[dict] = []     # {x0,y0,x1,y1,label,value}    # ◄ danh sách vùng chữ nhật của các cột, dùng để dò chuột (hit-test) cho tooltip
        self._line_points: List[dict] = []     # {cx,cy,label,value}    # ◄ danh sách tâm các điểm trên đường, cũng để dò chuột

        # Trạng thái pie để hit-test tooltip
        self._pie_state: Dict[str, Any] = {    # ◄ trạng thái biểu đồ tròn: tâm, bán kính, các lát, tổng; dùng để biết chuột đang trỏ lát nào
            "cx": 0, "cy": 0, "r": 0,
            "slices": [],   # list of {label, value, start, extent}
            "total": 1
        }
```

### Dòng 74–91 — Bố cục lưới và hàng tiêu đề

```python
        # Bố cục:
        self.grid_rowconfigure(2, weight=1)    # ◄ hàng 2 (khu biểu đồ) giãn khi cửa sổ lớn lên
        self.grid_rowconfigure(3, weight=1)    # ◄ hàng 3 (bảng bản sao lưu) cũng giãn; hai hàng chia đều phần dư
        self.grid_columnconfigure(0, weight=1)    # ◄ cột duy nhất giãn ngang

        # --- Tiêu đề + nguồn dữ liệu + nút làm mới ---
        header = ctk.CTkFrame(self, fg_color="transparent")    # ◄ khung chứa tiêu đề; nền trong suốt để ăn theo nền trang
        header.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")    # ◄ đặt vào hàng 0, cách mép 16 điểm; sticky="ew" là giãn theo chiều ngang
        header.grid_columnconfigure(1, weight=1)    # ◄ cột giữa (nhãn nguồn dữ liệu) hấp thụ phần rộng thừa
        # ◄ tiêu đề "Dashboard" chữ đậm cỡ 18
        ctk.CTkLabel(header, text="Dashboard", font=ctk.CTkFont(size=18, weight="bold")).grid(
            row=0, column=0, sticky="w"
        )
        self.lbl_source = ctk.CTkLabel(header, text=SAMPLE_SOURCE_TEXT, anchor="w",    # ◄ nhãn nguồn dữ liệu: ban đầu ghi "dữ liệu minh họa"
                                       text_color=SOURCE_SAMPLE_COLOR)
        self.lbl_source.grid(row=0, column=1, padx=16, sticky="ew")
        # ◄ nút làm mới; command dùng lambda để truyền notify=True (hiện cảnh báo nếu chưa kết nối)
        self.btn_reload = ctk.CTkButton(header, text="↻ Làm mới", width=110,
                                        command=lambda: self.reload_live(notify=True))
        self.btn_reload.grid(row=0, column=2, sticky="e")
```

### Dòng 93–104 — Dữ liệu ban đầu và bốn thẻ KPI

```python
        # --- Dữ liệu (minh họa cho tới khi nạp được số liệu thật) ---
        self.data = self._load_or_build()    # ◄ lấy dữ liệu minh họa (tệp mẫu hoặc ngẫu nhiên) để giao diện không trống lúc mới mở
        cards = self.data["cards"]    # ◄ phần số liệu của bốn thẻ

        # --- KPI Cards ---
        cards_row = ctk.CTkFrame(self)    # ◄ khung chứa hàng thẻ
        cards_row.grid(row=1, column=0, padx=16, pady=8, sticky="ew")
        cards_row.grid_columnconfigure((0, 1, 2, 3), weight=1)    # ◄ bốn cột đều nhau
        # ◄ thẻ số CSDL
        self._kpi_card(cards_row, 0, "databases", "Databases", str(cards["databases"]))
        # ◄ thẻ số bản sao lưu trong 24 giờ
        self._kpi_card(cards_row, 1, "backups_24h", "Backups (24h)", str(cards["backups_24h"]))
        # ◄ thẻ số lần lỗi trong 7 ngày
        self._kpi_card(cards_row, 2, "failures_7d", "Failures (7d)", str(cards["failures_7d"]))
        # ◄ thẻ dung lượng sao lưu 7 ngày (đã là chuỗi như "120 GB")
        self._kpi_card(cards_row, 3, "storage_used", "Backup size (7d)", cards["storage_used"])
```

### Dòng 106–139 — Hai Canvas biểu đồ, tooltip và sự kiện chuột

```python
        # --- Khu chart: cột+đường & pie ---
        charts_wrap = ctk.CTkFrame(self)    # ◄ khung chứa hai biểu đồ
        charts_wrap.grid(row=2, column=0, padx=16, pady=(0, 8), sticky="nsew")
        charts_wrap.grid_columnconfigure(0, weight=2)    # ◄ cột trái (cột+đường) rộng gấp đôi cột phải (tròn)
        charts_wrap.grid_columnconfigure(1, weight=1)
        charts_wrap.grid_rowconfigure(0, weight=1)

        bg_color = self._canvas_background()    # ◄ màu nền Canvas theo chế độ sáng/tối hiện tại
        # ◄ Canvas là vùng vẽ tự do; highlightthickness=0 bỏ viền focus
        self.combo_canvas = ctk.CTkCanvas(charts_wrap, highlightthickness=0, bg=bg_color)
        self.combo_canvas.grid(row=0, column=0, sticky="nsew", padx=(8, 8), pady=8)

        # ◄ Canvas thứ hai cho biểu đồ tròn
        self.pie_canvas = ctk.CTkCanvas(charts_wrap, highlightthickness=0, bg=bg_color)
        self.pie_canvas.grid(row=0, column=1, sticky="nsew", padx=(8, 8), pady=8)

        # Tooltip: tạo đúng 1 toplevel, ẩn sẵn
        self._tip_win = ctk.CTkToplevel(self)    # ◄ tooltip là một cửa sổ con riêng, tạo đúng một lần rồi chỉ hiện/ẩn
        self._tip_win.overrideredirect(True)    # ◄ bỏ thanh tiêu đề, chỉ còn khung nổi
        self._tip_win.withdraw()    # ◄ ẩn ngay từ đầu
        self._tip_win.attributes("-topmost", True)    # ◄ luôn nằm trên các cửa sổ khác
        self._tip_lbl = ctk.CTkLabel(    # ◄ nhãn chữ bên trong tooltip
            self._tip_win, text="", fg_color="#111827", text_color="#e5e7eb",
            corner_radius=6, padx=8, pady=6, font=ctk.CTkFont(size=11)
        )
        self._tip_lbl.pack()

        # Vẽ lại (có gom sự kiện) & ẩn tooltip khi thay đổi kích thước
        self.combo_canvas.bind("<Configure>", self._on_canvas_configure)    # ◄ đổi kích thước canvas -> ẩn tooltip và hẹn vẽ lại
        self.pie_canvas.bind("<Configure>", self._on_canvas_configure)

        # Hover events (combo & pie)
        self.combo_canvas.bind("<Motion>", self._on_combo_motion)    # ◄ chuột di chuyển trên biểu đồ cột+đường -> tìm phần tử đang trỏ
        self.combo_canvas.bind("<Leave>", self._on_canvas_leave)    # ◄ chuột rời canvas -> ẩn tooltip
        self.pie_canvas.bind("<Motion>", self._on_pie_motion)    # ◄ chuột di chuyển trên biểu đồ tròn
        self.pie_canvas.bind("<Leave>", self._on_canvas_leave)
```

Sự kiện `<Configure>` bắn liên tục khi kéo giãn cửa sổ; vì vậy chỉ gọi `_request_redraw` (có debounce) chứ không vẽ trực tiếp. Tooltip dùng `overrideredirect(True)` nên không có viền hệ điều hành; nó không bị hủy riêng vì là con của khung, hủy cùng khung.

### Dòng 141–160 — Bảng bản sao lưu gần nhất và vẽ lần đầu

```python
        # --- Bảng Recent Jobs ---
        table_frame = ctk.CTkFrame(self)    # ◄ khung chứa bảng
        table_frame.grid(row=3, column=0, padx=16, pady=(0, 16), sticky="nsew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        self.tv, scrollbar = create_table(table_frame, [    # ◄ dựng Treeview với 5 cột (mã cột, tiêu đề, độ rộng, căn lề)
            ("when", "When", 160, "w"),
            ("db", "Db", 180, "w"),
            ("type", "Type", 90, "w"),
            ("status", "Status", 90, "w"),
            ("size", "Size", 90, "w"),
        ])
        self.tv.grid(row=0, column=0, sticky="nsew")    # ◄ đặt bảng vào ô lưới, giãn bốn phía
        scrollbar.grid(row=0, column=1, sticky="ns")    # ◄ thanh cuộn dọc ở cột bên cạnh
        self.tv.tag_configure("failed", background=FAILED_ROW_COLOR)    # ◄ thẻ (tag) "failed" tô nền đỏ nhạt cho dòng thất bại
        self._fill_recent_jobs()    # ◄ điền các dòng từ dữ liệu hiện có

        # Vẽ lần đầu sau khi bố cục đã ổn định
        self._request_redraw()    # ◄ hẹn vẽ hai biểu đồ sau khi bố cục ổn định (Canvas lúc này chưa có kích thước thật)
```

Ở thời điểm `__init__`, `winfo_width()` của Canvas còn là 1; sự kiện `<Configure>` đầu tiên sẽ kích hoạt vẽ lại với kích thước đúng. Lệnh vẽ ở dòng 160 chỉ bảo đảm biểu đồ xuất hiện dù sự kiện đó đến sớm hay muộn.

### Dòng 162–178 — `on_show` và `on_connection_changed`

```python
    # ---------------------------------------------------------------------
    # Số liệu thật từ SQL Server
    # ---------------------------------------------------------------------
    def on_show(self):    # ◄ hook của BasePage; DatabasePage gọi mỗi khi mục này được hiện
        """Trang được mở: nạp số liệu thật nếu đã kết nối (lần đầu hoặc sau khi đổi kết nối)."""
        if self._needs_reload and self.sql.is_configured:    # ◄ chỉ nạp khi có cờ cần nạp VÀ đã cấu hình kết nối (self.sql.is_configured)
            self.reload_live()

    def on_connection_changed(self):    # ◄ hook được DatabasePage.notify_connection_changed gọi sau khi người dùng kết nối lại
        """Kết nối vừa thay đổi: nạp lại theo máy chủ mới, hoặc quay về dữ liệu minh họa nếu đã ngắt."""
        self._needs_reload = True    # ◄ đánh dấu cần nạp lại theo máy chủ mới
        if not self.sql.is_configured:    # ◄ đã ngắt kết nối
            self._load_token += 1       # Bỏ kết quả của lượt tải đang chạy (nếu có)    # ◄ tăng token để lượt tải đang bay (nếu có) bị bỏ
            self._apply_data(self._load_or_build())    # ◄ quay về dữ liệu minh họa
            # ◄ ghi lại dòng chú thích "dữ liệu minh họa" màu cam
            self.lbl_source.configure(text=SAMPLE_SOURCE_TEXT, text_color=SOURCE_SAMPLE_COLOR)
        elif self.winfo_ismapped():    # ◄ winfo_ismapped(): trang đang hiện trên màn hình
            self.reload_live()    # ◄ đang hiện thì nạp ngay; đang ẩn thì để on_show nạp sau
```

### Dòng 180–213 — `reload_live`: tải số liệu thật ở luồng nền

```python
    def reload_live(self, notify: bool = False):    # ◄ có thể bấm tay (notify=True: báo "chưa kết nối" bằng hộp thoại)
        """Đọc số liệu thật ở luồng nền rồi cập nhật thẻ số liệu, biểu đồ và bảng."""
        if not self.require_connection(notify=notify):    # ◄ chưa kết nối thì thoát; lời nhắc chỉ hiện khi notify=True
            return
        self._needs_reload = False    # ◄ đã bắt đầu nạp nên bỏ cờ cần nạp
        self._load_token += 1    # ◄ tăng token: mỗi lượt có một số riêng
        token = self._load_token    # ◄ lưu token của lượt này vào biến cục bộ để callback so sánh
        self.btn_reload.configure(state="disabled")    # ◄ khóa nút Làm mới trong lúc tải để khỏi bấm chồng
        # ◄ báo "đang đọc" màu cam
        self.lbl_source.configure(text="Đang đọc số liệu từ máy chủ...", text_color=SOURCE_SAMPLE_COLOR)
        info = self.sql.info    # ◄ thông tin kết nối hiện tại
        server = info.server if info is not None else "?"    # ◄ tên máy chủ để hiện trong nhãn (dấu ? nếu không có)

        def loaded(data: Dict[str, Any]):    # ◄ callback khi tải xong (chạy trên luồng giao diện)
            if token != self._load_token:    # ◄ có lượt mới hơn đã bắt đầu thì bỏ kết quả này
                return
            self._apply_data(data)    # ◄ đưa dữ liệu lên giao diện
            # ◄ ghi chú nguồn dữ liệu (ví dụ truy vấn nào bị bỏ qua), nối bằng dấu chấm phẩy
            notes = "  (" + "; ".join(data.get("notes") or []) + ")" if data.get("notes") else ""
            self.lbl_source.configure(    # ◄ cập nhật nhãn nguồn: tên máy chủ, giờ cập nhật và ghi chú
                text=f"Số liệu thật của máy chủ {server} - cập nhật lúc "
                     f"{dt.datetime.now().strftime('%H:%M:%S')}{notes}",
                text_color=SOURCE_LIVE_COLOR)

        def failed(error: BaseException):    # ◄ callback khi tải lỗi
            if token != self._load_token:    # ◄ cũng bỏ qua lỗi của lượt cũ
                return
            self.lbl_source.configure(    # ◄ hiện dòng đầu của thông báo lỗi tiếng Việt, màu đỏ; dữ liệu cũ vẫn giữ nguyên
                text="Không đọc được số liệu (đang hiển thị dữ liệu cũ): "
                     + describe_sql_error(error).splitlines()[0],
                text_color=SOURCE_ERROR_COLOR)

        self.run_async(lambda: monitor.load_dashboard_data(self.sql),    # ◄ chạy monitor.load_dashboard_data ở luồng nền, không treo giao diện
                       on_success=loaded, on_error=failed,    # ◄ on_success/on_error chạy trên luồng giao diện
                       on_done=lambda: self.btn_reload.configure(state="normal"),    # ◄ on_done luôn chạy (cả khi lỗi) để mở lại nút Làm mới
                       name="DashboardData")    # ◄ tên luồng, tiện đọc nhật ký
```

**Cơ chế token.** Mỗi lần bấm "Làm mới" hoặc đổi kết nối, `_load_token` tăng một; callback so token đã bắt (dòng 186) với token hiện tại để biết kết quả còn "mới" hay không. Nhờ vậy nếu người dùng đổi máy chủ khi lượt tải trước chưa xong, số liệu của máy cũ không đè lên số liệu của máy mới. `run_async` còn tự bỏ mọi callback nếu trang đã bị hủy (xem `src/gui/base_page.py`).

### Dòng 215–231 — `_apply_data` và `_fill_recent_jobs`

```python
    def _apply_data(self, data: Dict[str, Any]):    # ◄ nhận bộ dữ liệu bất kỳ (thật hoặc minh họa) và cập nhật cả trang
        """Đưa một bộ dữ liệu (thật hoặc minh họa) lên thẻ số liệu, bảng và biểu đồ."""
        self.data = data    # ◄ lưu để các hàm vẽ đọc
        cards = data.get("cards") or {}    # ◄ phần thẻ KPI (rỗng nếu thiếu)
        for key, label in self._kpi_labels.items():    # ◄ duyệt từng thẻ đã tạo
            label.configure(text=str(cards.get(key, "?")))    # ◄ cập nhật chữ giá trị; thiếu khóa thì hiện "?"
        self._fill_recent_jobs()    # ◄ nạp lại bảng
        self._request_redraw()    # ◄ hẹn vẽ lại biểu đồ

    def _fill_recent_jobs(self):    # ◄ điền bảng các bản sao lưu gần nhất
        """Điền bảng các bản sao lưu gần nhất; dòng thất bại được tô nền đỏ nhạt."""
        self.tv.delete(*self.tv.get_children())    # ◄ xóa hết dòng cũ của bảng
        for job in self.data.get("recent_jobs") or []:    # ◄ duyệt danh sách bản sao lưu (rỗng nếu thiếu)
            failed = str(job.get("status", "")).upper() == "FAIL"    # ◄ dòng có trạng thái FAIL (không phân biệt hoa thường) là dòng lỗi
            self.tv.insert("", "end", tags=("failed",) if failed else (), values=(    # ◄ thêm dòng vào cuối bảng; dòng lỗi gắn tag "failed" để tô đỏ
                job.get("when", ""), job.get("db", ""), job.get("type", ""), job.get("status", ""),
                job.get("size", "")))
```

### Dòng 233–256 — Co giãn DPI và chế độ sáng/tối

```python
    # ---------------------------------------------------------------------
    # Co giãn / chế độ sáng tối
    # ---------------------------------------------------------------------
    def _scale(self, value: float) -> int:    # ◄ đổi kích thước thiết kế (ở 100%) sang điểm ảnh thực theo DPI của màn hình hiện tại
        """Đổi kích thước ở tỉ lệ 100% sang điểm ảnh theo DPI của màn hình hiện tại."""
        return max(1, round(value * get_scaling(self)))    # ◄ ít nhất 1 điểm ảnh

    def _font(self, size: float, *style: str) -> tuple:    # ◄ phông chữ theo điểm ảnh (cỡ âm trong Tk nghĩa là điểm ảnh, không phải point)
        """Phông chữ theo ĐIỂM ẢNH (cỡ âm) để co giãn đúng theo màn hình."""
        return ("Arial", -max(8, round(size * 1.3333 * get_scaling(self))), *style)    # ◄ 1,3333 = 96/72 đổi point sang pixel; tối thiểu cỡ 8

    def _canvas_background(self) -> str:    # ◄ màu nền Canvas lấy từ màu nền của khung
        return self._resolve_color(self.cget("fg_color"))    # ◄ cget("fg_color") có thể là tuple (sáng, tối) nên cần _resolve_color

    def _set_scaling(self, *args, **kwargs):    # ◄ CustomTkinter gọi hàm này khi cửa sổ đổi tỉ lệ DPI (kéo sang màn hình khác)
        """CustomTkinter gọi khi cửa sổ đổi tỉ lệ DPI: vẽ lại biểu đồ theo tỉ lệ mới."""
        super()._set_scaling(*args, **kwargs)    # ◄ giữ hành vi gốc của CustomTkinter
        self._request_redraw()    # ◄ rồi vẽ lại biểu đồ theo tỉ lệ mới

    def _set_appearance_mode(self, mode_string):    # ◄ CustomTkinter gọi khi đổi chế độ sáng/tối
        """CustomTkinter gọi khi đổi chế độ sáng/tối: cập nhật màu nền Canvas."""
        super()._set_appearance_mode(mode_string)    # ◄ giữ hành vi gốc
        if hasattr(self, "combo_canvas"):    # ◄ lớp cha có thể gọi hàm này trước khi các Canvas được tạo
            self._request_redraw()    # ◄ đã có canvas thì vẽ lại để đổi màu nền
```

Hai hàm `_set_scaling` và `_set_appearance_mode` là hook nội bộ của CustomTkinter, không phải API công khai; nếu nâng phiên bản CustomTkinter cần kiểm tra chữ ký vẫn là `(*args, **kwargs)` / `(mode_string)`.

### Dòng 258–295 — Vẽ lại có gom sự kiện (`_request_redraw`, `_redraw_charts`)

```python
    # ---------------------------------------------------------------------
    # VẼ BIỂU ĐỒ
    # ---------------------------------------------------------------------
    def _on_canvas_configure(self, _event=None):    # ◄ bắt sự kiện đổi kích thước của cả hai canvas
        self._hide_tooltip(force=True)    # ◄ ẩn tooltip ngay để khỏi kẹt khi canvas đổi hình
        self._request_redraw()    # ◄ không vẽ ngay mà hẹn vẽ

    def _request_redraw(self):    # ◄ hẹn vẽ lại
        """Hẹn vẽ lại; nhiều yêu cầu liên tiếp chỉ vẽ một lần."""
        if self.is_alive and hasattr(self, "pie_canvas"):    # ◄ chỉ hẹn khi trang còn sống và pie_canvas đã tồn tại (hàm có thể bị gọi sớm từ _set_scaling)
            self.debounce("redraw", _REDRAW_DELAY_MS, self._redraw_charts)    # ◄ debounce: nhiều lần gọi trong 60 ms chỉ chạy lần cuối

    def _redraw_charts(self):    # ◄ vẽ thật cả hai biểu đồ
        """Vẽ lại cả 2 canvas; luôn ẩn tooltip để tránh “kẹt” tooltip cũ."""
        self._hide_tooltip(force=True)    # ◄ ẩn tooltip cũ
        background = self._canvas_background()    # ◄ màu nền hiện tại
        self.combo_canvas.configure(bg=background)    # ◄ cập nhật nền canvas biểu đồ cột+đường theo chế độ sáng/tối
        self.pie_canvas.configure(bg=background)    # ◄ cùng màu nền cho canvas biểu đồ tròn

        bars = list(self.data.get("bar_series") or [])    # ◄ chuỗi giá trị các cột (số bản sao lưu mỗi ngày)
        line = list(self.data.get("line_series") or [])    # ◄ chuỗi giá trị đường (số bản sao lưu thành công)

        # Combo chart: nhãn trục X là ngày (số liệu thật) hoặc M1..Mn (dữ liệu minh họa)
        x_labels = self.data.get("x_labels") or [f"M{i+1}" for i in range(len(bars))]    # ◄ nhãn trục X: ngày (số liệu thật) hoặc M1..Mn (minh họa)
        # ◄ vẽ biểu đồ cột + đường
        self._draw_combo_chart(self.combo_canvas, bars, line, x_labels=list(x_labels))

        # Pie chart: số liệu thật có sẵn tỷ lệ FULL/DIFF/LOG; dữ liệu minh họa thì suy ra từ các cột
        pie_data = self.data.get("pie")    # ◄ số liệu thật có sẵn "pie"; minh họa thì None
        if pie_data is None:    # ◄ không có -> suy ra từ các cột
            pie_data = [    # ◄ FULL = trung bình 4 cột đầu, tối thiểu 1
                ("FULL", max(1, sum(bars[:4]) // 4 if bars else 5)),    # ◄ DIFF = trung bình 4 cột kế
                ("DIFF", max(1, sum(bars[4:8]) // 4 if bars else 4)),    # ◄ LOG = trung bình các cột còn lại (// 4 là chia nguyên)
                ("LOG",  max(1, sum(bars[8:]) // 4 if bars else 7)),
            ]
        # ◄ ép kiểu (str, int) cho chắc rồi vẽ biểu đồ tròn
        self._draw_pie_chart(self.pie_canvas, [(str(label), int(value)) for label, value in pie_data],
                             # ◄ tiêu đề biểu đồ tròn lấy từ dữ liệu hoặc mặc định
                             title=str(self.data.get("pie_title") or "Tỷ lệ backup 24h"))

    # ------------------ COMBO CHART (CỘT + ĐƯỜNG) ------------------
```

**Debounce** là kỹ thuật "đợi yên lặng": mỗi lần gọi hủy hẹn cũ và đặt hẹn mới, nên chỉ lần cuối cùng trong chuỗi liên tiếp mới chạy (`BasePage.debounce` ở `src/gui/base_page.py`, dùng `after` của Tk bên dưới). Kéo giãn cửa sổ bắn hàng chục sự kiện `<Configure>` nhưng chỉ vẽ lại một lần.

### Dòng 297–321 — `_draw_combo_chart` (1): kích thước, lề, trục

```python
    # ◄ vẽ biểu đồ cột + đường vào canvas đã cho
    def _draw_combo_chart(self, canvas: ctk.CTkCanvas, bars: List[int], line: List[int],
                          x_labels: List[str]):
        canvas.delete("all")    # ◄ xóa sạch mọi hình đã vẽ
        self._bar_regions.clear()    # ◄ xóa vùng dò chuột của cột cũ
        self._line_points.clear()    # ◄ xóa điểm dò chuột của đường cũ

        scale = self._scale    # ◄ viết tắt hàm đổi cỡ theo DPI
        # Vẽ theo kích thước THẬT của canvas. (Bản cũ ép tối thiểu 280 điểm ảnh chiều cao: khi cửa sổ
        # thấp hơn, phần đáy biểu đồ - nhãn trục X - bị vẽ ra ngoài vùng nhìn thấy.)
        w = max(scale(320), canvas.winfo_width() or scale(800))    # ◄ bề rộng thật của canvas (tối thiểu 320 px thiết kế; nếu chưa có thì lấy 800)
        h = max(scale(150), canvas.winfo_height() or scale(280))    # ◄ chiều cao thật (tối thiểu 150; chưa có thì 280)

        left, right, top, bottom = scale(56), scale(24), scale(34), scale(48)    # ◄ lề trái, phải, trên, dưới (chừa chỗ cho số trục và nhãn)
        inner_w = w - left - right    # ◄ bề rộng vùng vẽ bên trong
        inner_h = h - top - bottom    # ◄ chiều cao vùng vẽ bên trong
        if inner_w <= 0 or inner_h <= 0:    # ◄ vùng vẽ quá nhỏ thì bỏ vẽ
            return

        font_small = self._font(9)    # ◄ phông số trên trục
        font_small_bold = self._font(9, "bold")    # ◄ phông đậm cho số trên cột
        font_italic = self._font(10, "italic")    # ◄ phông nghiêng cho tiêu đề trục

        baseline_y = h - bottom    # ◄ y của trục hoành (đáy vùng vẽ)
        canvas.create_line(left, baseline_y, left, top, fill=_AXIS_COLOR)    # ◄ trục tung
        canvas.create_line(left, baseline_y, w - right, baseline_y, fill=_AXIS_COLOR)    # ◄ trục hoành
```

### Dòng 323–340 — `_draw_combo_chart` (2): thang đo, vạch chia, tiêu đề trục

```python
        n = max(len(bars), len(line))    # ◄ số cột = số điểm nhiều hơn của hai chuỗi
        if n == 0:    # ◄ không có dữ liệu thì chỉ giữ hai trục
            return
        max_v = max(1, max(bars + line) if (bars or line) else 1)    # ◄ giá trị lớn nhất để chia thang đo; tối thiểu 1 tránh chia cho 0

        ticks = 5    # ◄ 5 khoảng chia trên trục tung
        step_v = max(1, (max_v + (ticks - 1)) // ticks)    # ◄ bước mỗi khoảng, làm tròn lên (cộng ticks-1 rồi chia nguyên)
        for index in range(0, ticks + 1):    # ◄ vẽ 6 vạch: 0, bước, 2 bước...
            value = index * step_v    # ◄ giá trị của vạch
            y = baseline_y - int(inner_h * (value / (step_v * ticks)))    # ◄ tọa độ y: tỉ lệ giá trị trên tổng thang đo nhân chiều cao
            canvas.create_line(left - scale(4), y, left, y, fill=_AXIS_COLOR)    # ◄ vạch nhỏ bên trái trục
            canvas.create_text(left - scale(8), y, text=str(value), anchor="e",    # ◄ số nhãn trục, căn phải ("e" = east)
                               fill=_TICK_TEXT_COLOR, font=font_small)

        # ◄ tiêu đề trục X ở góc dưới trái
        canvas.create_text(left, h - scale(8), text=str(self.data.get("x_title") or "Trục X"),
                           anchor="w", fill=_TICK_TEXT_COLOR, font=font_italic)
        # ◄ tiêu đề trục Y ở góc trên trái
        canvas.create_text(scale(8), scale(10), text=str(self.data.get("y_title") or "Trục Y"),
                           anchor="w", fill=_TICK_TEXT_COLOR, font=font_italic)
```

### Dòng 342–362 — `_draw_combo_chart` (3): vẽ từng cột

```python
        gap = max(scale(6), inner_w // (n * 6))    # ◄ khoảng cách giữa các cột, ít nhất 6 px thiết kế
        bar_w = max(scale(10), (inner_w - gap * (n + 1)) // n)    # ◄ bề rộng mỗi cột: chia đều phần còn lại, ít nhất 10 px
        x = left + gap    # ◄ x bắt đầu của cột đầu tiên

        value_on_bar = "#e5e7eb"    # ◄ màu chữ số trên đầu cột
        x_centers: List[int] = []    # ◄ lưu x tâm của mỗi cột để đặt điểm đường đúng đầu cột

        for i in range(n):    # ◄ duyệt từng vị trí
            v = bars[i] if i < len(bars) else 0    # ◄ giá trị cột (0 nếu chuỗi cột ngắn hơn)
            bh = int(inner_h * (v / (step_v * ticks)))    # ◄ chiều cao cột theo thang đo
            x0, y0 = x, baseline_y - bh    # ◄ góc trên-trái của cột
            x1, y1 = x + bar_w, baseline_y    # ◄ góc dưới-phải của cột (nằm trên trục hoành)
            canvas.create_rectangle(x0, y0, x1, y1, fill=_BAR_COLOR, width=0)    # ◄ vẽ hình chữ nhật cột, không viền
            # ◄ số giá trị ngay trên đầu cột
            canvas.create_text((x0 + x1) // 2, y0 - scale(10), text=str(v), fill=value_on_bar,
                               font=font_small_bold)
            lbl = x_labels[i] if i < len(x_labels) else f"{i+1}"    # ◄ nhãn trục X của cột này (thiếu thì dùng số thứ tự)
            # ◄ vẽ nhãn dưới trục hoành
            canvas.create_text((x0 + x1) // 2, baseline_y + scale(14), text=lbl, fill="#cbd5e1",
                               font=font_small)
            # ◄ lưu vùng chữ nhật để hit-test tooltip
            self._bar_regions.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1, "label": lbl, "value": v})
            x_centers.append((x0 + x1) // 2)    # ◄ lưu tâm cột
            x += bar_w + gap    # ◄ dịch sang cột kế tiếp
```

### Dòng 364–383 — `_draw_combo_chart` (4): đường và điểm

```python
        marker_r = scale(3)    # ◄ bán kính chấm tròn trên đường
        pts: List[Tuple[int, int]] = []    # ◄ danh sách tọa độ các điểm đường
        for i in range(n):    # ◄ duyệt từng vị trí
            v = line[i] if i < len(line) else 0    # ◄ giá trị đường tại vị trí đó
            lh = int(inner_h * (v / (step_v * ticks)))    # ◄ độ cao điểm theo cùng thang đo với cột
            # ◄ x lấy tâm cột; nếu thiếu thì tính lại theo công thức
            cx = x_centers[i] if i < len(x_centers) else (left + gap + bar_w // 2 + i * (bar_w + gap))
            pts.append((cx, baseline_y - lh))    # ◄ lưu điểm

        for i in range(1, len(pts)):    # ◄ nối các điểm liên tiếp bằng đoạn thẳng
            canvas.create_line(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1],    # ◄ đoạn từ điểm trước tới điểm sau
                               fill=_LINE_COLOR, width=scale(2))

        for i, (cx, cy) in enumerate(pts):    # ◄ vẽ từng chấm
            # ◄ chấm tròn
            canvas.create_oval(cx - marker_r, cy - marker_r, cx + marker_r, cy + marker_r,
                               fill=_LINE_COLOR, width=0)
            v = line[i] if i < len(line) else 0    # ◄ giá trị tại điểm
            # ◄ số hiển thị lệch phải-trên của chấm
            canvas.create_text(cx + scale(12), cy - scale(10), text=str(v), fill="#86efac",
                               font=font_small_bold, anchor="w")
            lbl = x_labels[i] if i < len(x_labels) else f"{i+1}"    # ◄ nhãn trục X của điểm
            self._line_points.append({"cx": cx, "cy": cy, "label": lbl, "value": v})    # ◄ lưu điểm cho hit-test tooltip
```

### Dòng 385–400 — `_draw_combo_chart` (5): chú giải

```python
        # ◄ Chú giải nằm ở dải trống phía trên biểu đồ
        # Chú giải: một hàng ngang ở dải trống phía trên biểu đồ (bản cũ đặt khung chú giải đè lên cột).
        # Vẽ từ mép phải sang trái; bbox() cho bề rộng thật của chữ ở mọi tỉ lệ DPI.
        bar_label = str(self.data.get("bar_label") or "Cột (bar_series)")    # ◄ tên chuỗi cột trong chú giải
        line_label = str(self.data.get("line_label") or "Đường (line_series)")    # ◄ tên chuỗi đường
        legend_y = scale(12)    # ◄ y của dòng chú giải
        item = canvas.create_text(w - right, legend_y, text=line_label, anchor="e",    # ◄ chữ chú giải đường, căn phải theo mép phải vùng vẽ
                                  fill="#cbd5e1", font=font_small)
        x = canvas.bbox(item)[0] - scale(6)    # ◄ bbox() trả khung chữ thật; lấy mép trái rồi lùi 6 px
        # ◄ đoạn thẳng mẫu màu của đường
        canvas.create_line(x - scale(20), legend_y, x, legend_y, fill=_LINE_COLOR, width=scale(2))
        # ◄ chữ chú giải cột, lùi sang trái
        item = canvas.create_text(x - scale(36), legend_y, text=bar_label, anchor="e",
                                  fill="#cbd5e1", font=font_small)
        x = canvas.bbox(item)[0] - scale(6)    # ◄ mép trái của chữ
        # ◄ ô vuông mẫu màu của cột
        canvas.create_rectangle(x - scale(14), legend_y - scale(6), x, legend_y + scale(6),
                                fill=_BAR_COLOR, width=0)

    # --------------------------- PIE CHART ---------------------------
```

Vì cả cột lẫn điểm đường dùng cùng thang `step_v * ticks` nên hai chuỗi so sánh được trực tiếp. Hàm không xóa kết quả khi `n == 0` ở dòng 324 ngoài hai trục, nên khi chưa có số liệu người dùng chỉ thấy khung trục trống.

### Dòng 402–431 — `_draw_pie_chart` (1): kích thước và trường hợp tổng bằng 0

```python
    # ◄ vẽ biểu đồ tròn từ danh sách (nhãn, giá trị)
    def _draw_pie_chart(self, canvas: ctk.CTkCanvas, items: List[Tuple[str, int]], title: str = ""):
        canvas.delete("all")    # ◄ xóa hình cũ
        self._pie_state.update({"slices": [], "total": 1})    # ◄ đặt lại danh sách lát và tổng mặc định 1 để hit-test không chia cho 0

        scale = self._scale    # ◄ viết tắt hàm đổi cỡ theo DPI
        # Theo kích thước thật của canvas (xem ghi chú ở _draw_combo_chart)
        w = max(scale(220), canvas.winfo_width() or scale(320))    # ◄ bề rộng thật của canvas (tối thiểu 220)
        h = max(scale(150), canvas.winfo_height() or scale(260))    # ◄ chiều cao thật (tối thiểu 150)

        cx, cy = w // 2 - scale(20), h // 2 + scale(8)    # ◄ tâm hình tròn, lệch trái 20 và xuống 8 để chừa chỗ chú giải
        r = max(scale(30), min(w, h - scale(36)) // 3)    # ◄ bán kính: một phần ba cạnh nhỏ hơn, tối thiểu 30 px thiết kế

        real_total = sum(max(0, v) for _, v in items)    # ◄ tổng thật, bỏ giá trị âm
        total = real_total or 1    # ◄ nếu tổng thật bằng 0 thì dùng 1 làm mẫu số cho an toàn
        font_small = self._font(9)    # ◄ phông thường
        font_small_bold = self._font(9, "bold")    # ◄ phông đậm cho nhãn phần trăm

        if title:    # ◄ có tiêu đề thì vẽ ở góc trên trái
            canvas.create_text(scale(12), scale(10), text=title, fill="#e5e7eb", anchor="w",
                               font=self._font(11, "bold"))

        bg_color = self._canvas_background()    # ◄ màu nền, dùng làm màu viền giữa các lát

        if real_total == 0:    # ◄ không có bản sao lưu nào thì không vẽ hình tròn
            # Số liệu thật có thể bằng 0 (không có bản sao lưu nào trong 24 giờ): ghi rõ thay vì vẽ
            # một hình tròn rỗng khó hiểu
            # ◄ ghi rõ lý do thay vì hình tròn rỗng
            canvas.create_text(w // 2, h // 2, text="Không có bản sao lưu\nnào trong 24 giờ qua",
                               fill="#f59e0b", font=self._font(10, "bold"), justify="center")
            self._pie_state.update({"cx": cx, "cy": cy, "r": 0, "total": 1})    # ◄ r=0 để hit-test coi như không có lát nào
            return    # ◄ thoát sớm
```

### Dòng 433–461 — `_draw_pie_chart` (2): vẽ từng lát

```python
        start = 0.0    # ◄ góc bắt đầu của lát đầu tiên (độ, tính từ 3 giờ ngược kim đồng hồ - quy ước của Tk)
        for idx, (label, value) in enumerate(items):    # ◄ duyệt từng (nhãn, giá trị)
            color = _PIE_PALETTE[idx % len(_PIE_PALETTE)]    # ◄ màu xoay vòng theo bảng màu
            if value <= 0:    # ◄ lát 0 hoặc âm thì không vẽ
                # ◄ Tk vẽ extent=0 thành một đường kẻ khó coi nhưng vẫn cần nằm trong chú giải
                # Lát 0% không vẽ (Tk vẽ extent=0 thành một đường kẻ) nhưng vẫn có trong chú giải
                self._pie_state["slices"].append({
                    "label": label, "value": 0, "start": start, "extent": 0.0, "color": color
                })
                continue
            extent = (value / total) * 360.0    # ◄ góc quét của lát = tỉ lệ nhân 360 độ
            if extent >= 359.999:    # ◄ nếu chỉ có một lát (360 độ tròn)
                extent = 359.999    # Tk không vẽ được cung tròn đủ 360 độ    # ◄ Tk không vẽ nổi cung đủ 360 độ nên giảm một chút
            canvas.create_arc(    # ◄ vẽ cung dạng "pieslice" (hình quạt)
                cx - r, cy - r, cx + r, cy + r,
                start=start, extent=extent,
                fill=color, outline=bg_color, width=1, style="pieslice"
            )
            # Nhãn %
            rad = math.radians(start + extent / 2.0)    # ◄ góc giữa lát để đặt nhãn phần trăm
            tx = cx + int(r * 0.6 * math.cos(rad))    # ◄ x của nhãn: 60% bán kính từ tâm theo hướng góc giữa
            ty = cy - int(r * 0.6 * math.sin(rad))    # ◄ y trừ vì trục y của màn hình hướng xuống
            # ◄ chữ phần trăm làm tròn số nguyên
            canvas.create_text(tx, ty, text=f"{(value / total) * 100:.0f}%", fill="#0f172a",
                               font=font_small_bold)

            # Lưu lát để hit-test
            self._pie_state["slices"].append({    # ◄ lưu lát để dò chuột
                "label": label, "value": value, "start": start, "extent": extent, "color": color
            })
            start += extent    # ◄ lát kế tiếp bắt đầu nơi lát này kết thúc
```

### Dòng 463–484 — `_draw_pie_chart` (3): chú giải và cập nhật trạng thái

```python
        # Legend
        legend_x = cx + r + scale(16)    # ◄ chú giải đặt bên phải hình tròn
        if legend_x + scale(130) > w:    # ◄ nếu tràn mép phải thì kéo lùi vào
            legend_x = w - scale(130)
        y = scale(36)    # ◄ y của dòng chú giải đầu
        for item in self._pie_state["slices"]:    # ◄ duyệt các lát (kể cả lát 0)
            pct = (item["value"] / total) * 100.0    # ◄ phần trăm của lát
            canvas.create_rectangle(legend_x, y, legend_x + scale(14), y + scale(14),    # ◄ ô màu mẫu
                                    fill=item["color"], width=0)
            canvas.create_text(    # ◄ chữ "Nhãn: giá trị (phần trăm)"
                legend_x + scale(18), y + scale(7),
                text=f"{item['label']}: {item['value']} ({pct:.0f}%)",
                anchor="w", fill="#cbd5e1", font=font_small
            )
            y += scale(20)    # ◄ dòng kế

        # Cập nhật tâm, bán kính & total cho hit-test tooltip
        self._pie_state.update({"cx": cx, "cy": cy, "r": r, "total": total})    # ◄ lưu tâm, bán kính, tổng cho hit-test

    # ---------------------------------------------------------------------
    # Tooltip & Hit-test
    # ---------------------------------------------------------------------
```

Lát có giá trị 0 vẫn được ghi vào `_pie_state["slices"]` (extent 0) để hiện trong chú giải; `_hit_pie` bỏ qua chúng nhờ điều kiện `extent > 0`.

### Dòng 486–512 — Tooltip: rời canvas, hover cột/đường, hover lát tròn

```python
    def _on_canvas_leave(self, _event=None):    # ◄ chuột rời canvas
        # ◄ docstring: ẩn tooltip (có trễ 100 ms)
        """Khi rời khỏi bất kỳ canvas nào -> ẩn tooltip."""
        self._hide_tooltip()    # ◄ ẩn có trễ để khỏi nhấp nháy

    def _on_combo_motion(self, event):    # ◄ chuột di chuyển trên biểu đồ cột+đường
        """Hover trên combo chart: ưu tiên điểm line, sau đó tới cột."""
        x, y = event.x, event.y    # ◄ tọa độ chuột trong canvas

        point = self._hit_line_point(x, y, radius=self._scale(6))    # ◄ dò điểm đường trước (bán kính 6 px thiết kế) vì điểm nhỏ và nằm đè lên cột
        if point:    # ◄ trúng điểm đường
            # ◄ hiện tooltip "nhãn / Line: giá trị"
            self._show_tooltip_at(event.widget, x, y, f"{point['label']}\nLine: {point['value']}")
            return    # ◄ xong

        bar = self._hit_bar(x, y)    # ◄ không trúng điểm thì dò cột
        if bar:    # ◄ trúng cột
            # ◄ hiện tooltip "nhãn / Bar: giá trị"
            self._show_tooltip_at(event.widget, x, y, f"{bar['label']}\nBar: {bar['value']}")
        else:
            self._hide_tooltip()    # ◄ không trúng gì thì ẩn

    def _on_pie_motion(self, event):    # ◄ chuột di chuyển trên biểu đồ tròn
        """Hover trên pie chart: xác định lát đang trỏ và hiển thị tooltip."""
        info = self._hit_pie(event.x, event.y)    # ◄ dò lát đang trỏ
        if info:    # ◄ có lát
            label, value, pct = info    # ◄ tách nhãn, giá trị, phần trăm
            # ◄ hiện tooltip
            self._show_tooltip_at(event.widget, event.x, event.y, f"{label}\n{value} ({pct:.0f}%)")
        else:
            self._hide_tooltip()    # ◄ không có thì ẩn
```

### Dòng 514–548 — Các hàm dò chuột (hit-test)

```python
    # --- hit-test helpers ---    # ◄ chú thích nhóm hàm
    def _hit_bar(self, x: int, y: int):    # ◄ dò cột
        for region in self._bar_regions:    # ◄ duyệt các cột đã vẽ
            # ◄ chuột nằm trong hình chữ nhật cột
            if region["x0"] <= x <= region["x1"] and region["y0"] <= y <= region["y1"]:
                return region
        return None    # ◄ không trúng cột nào

    def _hit_line_point(self, x: int, y: int, radius: int = 6):    # ◄ dò điểm đường
        radius_squared = radius * radius    # ◄ so sánh bình phương khoảng cách để khỏi tính căn
        for point in self._line_points:    # ◄ duyệt các điểm
            dx = x - point["cx"]    # ◄ chênh lệch x
            dy = y - point["cy"]    # ◄ chênh lệch y
            if dx * dx + dy * dy <= radius_squared:    # ◄ nằm trong vòng tròn bán kính radius
                return point
        return None    # ◄ không trúng

    def _hit_pie(self, x: int, y: int):    # ◄ dò lát tròn
        """Trả về (label, value, pct) nếu (x,y) nằm trong lát pie; ngược lại None."""
        # ◄ tâm và bán kính hiện tại
        cx, cy, r = self._pie_state["cx"], self._pie_state["cy"], self._pie_state["r"]
        if r <= 0:    # ◄ r=0 (chưa vẽ hoặc tổng bằng 0) thì không có lát
            return None
        dx, dy = x - cx, cy - y  # chú ý trục y ngược    # ◄ đổi sang trục y hướng lên (toán học) cho khớp quy ước góc của Tk
        if dx * dx + dy * dy > r * r:    # ◄ ngoài vòng tròn thì không trúng
            return None

        angle = math.degrees(math.atan2(dy, dx))    # ◄ góc của chuột theo độ, atan2 cho kết quả -180..180
        if angle < 0:    # ◄ đưa về 0..360
            angle += 360.0    # ◄ góc âm cộng 360

        total = self._pie_state.get("total", 1) or 1    # ◄ tổng để tính phần trăm (tránh chia cho 0)
        for item in self._pie_state["slices"]:    # ◄ duyệt các lát
            # Tkinter đo góc từ 0 theo chiều ngược kim đồng hồ
            # ◄ lát trúng nếu có độ quét > 0 và góc nằm trong [start, start+extent]
            if item["extent"] > 0 and item["start"] <= angle <= item["start"] + item["extent"]:
                return item["label"], item["value"], (item["value"] / total) * 100.0    # ◄ trả (nhãn, giá trị, phần trăm)
        return None    # ◄ không trúng lát nào
```

### Dòng 550–585 — Lõi tooltip: hiện, ẩn và `on_hide`

```python
    # --- tooltip core ---    # ◄ ghi chú nhóm hàm
    def _show_tooltip_at(self, widget, x: int, y: int, text: str):    # ◄ hiện tooltip tại tọa độ tương đối của widget
        """Hiển thị tooltip tại toạ độ (x,y) tương đối của `widget`."""
        # Hủy lịch ẩn nếu đang chờ
        self.cancel_debounce("hide_tooltip")    # ◄ hủy lịch ẩn đang chờ (chuột vừa vào phần tử mới)

        self._tip_lbl.configure(text=text)    # ◄ đổi chữ tooltip
        # Vị trí tuyệt đối theo màn hình
        x_root = widget.winfo_rootx() + x + self._scale(16)    # ◄ tọa độ màn hình của tooltip = góc canvas trên màn hình + vị trí chuột + 16 px lệch
        y_root = widget.winfo_rooty() + y + self._scale(16)    # ◄ tương tự cho y
        self._tip_win.geometry(f"+{x_root}+{y_root}")    # ◄ đặt vị trí cửa sổ tooltip, dạng "+x+y"
        self._tip_win.deiconify()    # ◄ hiện cửa sổ

    def _hide_tooltip(self, force: bool = False):    # ◄ ẩn tooltip; force=True là ẩn ngay
        """Ẩn tooltip ngay (force=True) hoặc sau một khoảng ngắn (debounce)."""
        if not hasattr(self, "_tip_win"):    # ◄ tooltip chưa tạo (hàm bị gọi sớm trong __init__) thì thoát
            return
        if force:    # ◄ ẩn ngay
            self.cancel_debounce("hide_tooltip")    # ◄ hủy lịch ẩn
            self._withdraw_tooltip()    # ◄ ẩn luôn
            return    # ◄ thoát
        self.debounce("hide_tooltip", _TOOLTIP_HIDE_DELAY_MS, self._withdraw_tooltip)    # ◄ ẩn có trễ

    def _withdraw_tooltip(self):    # ◄ ẩn thật sự cửa sổ tooltip
        try:
            self._tip_win.withdraw()    # ◄ withdraw: ẩn cửa sổ mà không hủy
        except Exception:  # pylint: disable=broad-except    # ◄ nuốt mọi lỗi (vd. widget đã bị hủy)
            pass   # Tooltip đã bị hủy cùng trang

    def on_hide(self):    # ◄ hook BasePage: người dùng chuyển sang mục khác
        """Chuyển sang mục khác thì không để tooltip treo trên màn hình."""
        self._hide_tooltip(force=True)    # ◄ ẩn ngay để tooltip không nằm lại trên màn hình

    # ---------------------------------------------------------------------
    # KPI + DATA
    # ---------------------------------------------------------------------
```

`_hide_tooltip` có thể được gọi từ `_on_canvas_configure` ngay trong lúc `__init__` chưa tạo xong `_tip_win`; dòng 565 chặn trường hợp này.

### Dòng 587–606 — `_kpi_card` và `_resolve_color`

```python
    def _kpi_card(self, parent, col, key, title, value):    # ◄ tạo một thẻ số liệu và nhớ nhãn giá trị theo khóa
        """Thẻ số liệu; nhãn giá trị được giữ lại theo `key` để cập nhật khi có số liệu mới."""
        card = ctk.CTkFrame(parent)    # ◄ khung thẻ
        card.grid(row=0, column=col, padx=8, pady=8, sticky="ew")    # ◄ đặt vào cột `col`
        card.grid_columnconfigure(0, weight=1)    # ◄ cột 0 của thẻ giãn ngang
        ctk.CTkLabel(card, text=title, text_color="#9ca3af").grid(    # ◄ dòng tiêu đề thẻ, chữ xám
            row=0, column=0, padx=12, pady=(10, 2), sticky="w"
        )
        # ◄ dòng giá trị lớn đậm cỡ 22
        value_label = ctk.CTkLabel(card, text=value, font=ctk.CTkFont(size=22, weight="bold"))
        value_label.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="w")
        self._kpi_labels[key] = value_label    # ◄ lưu nhãn giá trị theo key để `_apply_data` cập nhật

    def _resolve_color(self, color):    # ◄ chuyển màu của CustomTkinter thành màu một-giá-trị cho Canvas
        """
        customtkinter có thể trả tuple/list màu [light, dark]; tkinter không hiểu.
        Chọn đúng màu theo appearance mode để dùng cho Canvas/outline.
        """
        if isinstance(color, (tuple, list)) and len(color) >= 2:    # ◄ màu có dạng (sáng, tối)
            return color[0] if ctk.get_appearance_mode() == "Light" else color[1]    # ◄ chọn phần tử đầu khi giao diện sáng, thứ hai khi tối
        return color    # ◄ màu đơn thì trả nguyên
```

### Dòng 608–647 — `_load_or_build`: dữ liệu minh họa

```python
    def _load_or_build(self) -> Dict[str, Any]:    # ◄ trả bộ dữ liệu minh họa
        """Đọc dữ liệu mẫu từ tệp nếu có; nếu không thì sinh dữ liệu minh họa ổn định theo ngày."""
        sample_path = find_resource(_SAMPLE_FILE)    # ◄ tìm tệp dashboard_sample.json cạnh phần mềm
        if sample_path is not None:    # ◄ có tệp
            try:    # ◄ thử đọc
                with open(sample_path, "r", encoding="utf-8") as stream:    # ◄ mở tệp UTF-8 (khối with tự đóng tệp)
                    data = json.load(stream)    # ◄ phân tích JSON
                # ◄ bộ dữ liệu hợp lệ nếu có đủ 4 khóa bắt buộc
                if all(key in data for key in ("cards", "bar_series", "line_series", "recent_jobs")):
                    return data    # ◄ trả luôn
                # ◄ thiếu khóa thì ghi cảnh báo rồi rơi xuống dữ liệu ngẫu nhiên
                logger.warning("Tệp %s thiếu trường dữ liệu; dùng dữ liệu minh họa", sample_path)
            except (OSError, ValueError) as error:    # ◄ lỗi đọc tệp hoặc JSON hỏng (ValueError bao cả JSONDecodeError)
                logger.warning("Không đọc được %s: %s", sample_path, error)    # ◄ ghi cảnh báo

        rnd = random.Random(dt.date.today().toordinal())    # ◄ bộ sinh ngẫu nhiên với hạt giống là số thứ tự ngày -> cả ngày hiển thị cùng một dữ liệu
        bars = [rnd.randint(3, 20) for _ in range(12)]    # ◄ 12 giá trị cột từ 3 đến 20
        line = [max(1, b - rnd.randint(0, 4)) for b in bars]    # ◄ đường luôn thấp hơn cột tương ứng 0-4 đơn vị, tối thiểu 1
        now = dt.datetime.now().replace(microsecond=0)    # ◄ giờ hiện tại bỏ phần micro giây
        jobs = []    # ◄ danh sách các bản sao lưu mẫu
        for _ in range(18):    # ◄ sinh 18 bản
            ts = now - dt.timedelta(minutes=rnd.randint(5, 600))    # ◄ thời điểm ngẫu nhiên trong 5 phút đến 10 giờ trước
            jobs.append(    # ◄ thêm một bản
                {
                    "when": ts.strftime("%Y-%m-%d %H:%M:%S"),    # ◄ chuỗi thời gian
                    "db": f"DB_{rnd.randint(1,5)}",    # ◄ tên CSDL mẫu DB_1..DB_5
                    "type": rnd.choice(["FULL", "DIFF", "LOG"]),    # ◄ loại FULL/DIFF/LOG
                    "status": rnd.choice(["OK", "OK", "OK", "FAIL"]),    # ◄ 3/4 khả năng OK, 1/4 FAIL
                    "size": f"{rnd.randint(50, 900)} MB",    # ◄ dung lượng giả
                }
            )
        return {    # ◄ bộ dữ liệu trả về
            "cards": {    # ◄ các thẻ KPI
                "databases": rnd.randint(2, 12),
                "backups_24h": sum(bars[-4:]),    # ◄ số bản trong 24 giờ lấy tổng 4 cột cuối
                "failures_7d": rnd.randint(0, 3),
                "storage_used": f"{rnd.randint(40, 260)} GB",
            },
            "bar_series": bars,    # ◄ dãy cột
            "line_series": line,    # ◄ dãy đường
            # ◄ sắp mới nhất lên đầu (so sánh chuỗi ngày giờ cùng định dạng nên đúng thứ tự thời gian)
            "recent_jobs": sorted(jobs, key=lambda j: j["when"], reverse=True),
        }
```

**Tóm tắt luồng chạy**
- `DatabasePage._get_page("Dashboard")` tạo `DashboardFrame(parent, owner)`; `__init__` dựng giao diện với dữ liệu minh họa và hẹn vẽ lần đầu.
- `show_page` gọi `on_show`: nếu đã kết nối và còn cờ `_needs_reload` thì `reload_live` chạy `monitor.load_dashboard_data` ở luồng nền.
- Kết quả về luồng giao diện qua `loaded` -> `_apply_data` (cập nhật thẻ, bảng) -> `_request_redraw` -> (sau 60 ms) `_redraw_charts` -> `_draw_combo_chart` và `_draw_pie_chart`.
- Di chuột trên canvas gọi `_on_combo_motion` / `_on_pie_motion` -> hit-test -> `_show_tooltip_at`.
- Đổi kết nối: `DatabasePage.notify_connection_changed` gọi `on_connection_changed`; ngắt kết nối thì quay về dữ liệu minh họa.
- Rời mục: `on_hide` ẩn tooltip.

**Lưu ý khi sửa tệp này**
- Thêm khóa mới cho dữ liệu: phải thêm cả vào `load_dashboard_data` (`src/services/sql_server_monitor.py`) và nhánh dữ liệu minh họa ở `_load_or_build`, nếu không `_apply_data` hiện "?".
- Mọi hàm vẽ phải dùng `self._scale(...)` / `self._font(...)`; viết cứng điểm ảnh sẽ lệch trên màn hình 150-200% DPI.
- Tệp `dashboard_sample.json` (nếu có cạnh phần mềm) thay thế hoàn toàn dữ liệu minh họa; thiếu một trong 4 khóa `cards`, `bar_series`, `line_series`, `recent_jobs` thì bị bỏ qua.

