# Trang backup: mục Giám sát SQL Server

Mục "Giám sát" của trang Cơ sở dữ liệu cho người quản trị thấy SQL Server có đang tự sao lưu hay không, lịch sử job của Agent, nhật ký lỗi, sức khỏe từng CSDL và các yêu cầu đang chạy. Tệp này chỉ lo phần **hiển thị**: mọi truy vấn chỉ đọc nằm trong `src/services/sql_server_monitor.py`.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/backup_page/monitor_frame.py`](../../src/gui/backup_page/monitor_frame.py) | 1123 | Khung "Giám sát" gồm 5 thẻ: Backup tự động, Lịch sử job, Nhật ký SQL Server, Sức khỏe CSDL, Đang chạy |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/gui/backup_page/monitor_frame.py`

**Vai trò.** Định nghĩa `MonitorFrame` (khung chứa thanh chọn thẻ) và 5 lớp thẻ kế thừa `_MonitorTab`. `DatabasePage` (`src/gui/database_window.py`) tạo `MonitorFrame` lúc người dùng mở mục "Monitor" lần đầu (từ điển `_PAGE_CLASSES`), rồi gọi `on_show`, `on_hide`, `on_connection_changed` của nó. Các thẻ dựa vào `BackupFrame` (`src/gui/backup_page/base.py`: `self.sql`, `require_connection`), `BasePage` (`src/gui/base_page.py`: `run_async`, `later`, hộp thoại) và `create_table`/`LogBox` (`src/gui/widgets.py`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `ROW_COLORS`, `SEVERITY_LABELS`, `ReadBox`, `configure_severity_tags` | 40–68 | Màu/nhãn mức độ, ô văn bản chỉ đọc |
| `csv_safe()`, `export_rows()` | 71–105 | Xuất CSV an toàn cho Excel |
| `MonitorFrame` | 112–188 | Thanh chọn thẻ, tạo thẻ lười, chuyển tiếp vòng đời |
| `_MonitorTab` | 191–278 | Lớp cơ sở: `collect` / `fetch` / `render`, chống kết quả cũ |
| `AutoBackupTab` | 285–583 | Thẻ 1: SQL Server có tự sao lưu không |
| `JobHistoryTab` | 590–703 | Thẻ 2: lịch sử job Agent |
| `ErrorLogTab` | 710–895 | Thẻ 3: nhật ký lỗi SQL Server / Agent |
| `HealthTab` | 902–994 | Thẻ 4: sức khỏe từng CSDL |
| `ActivityTab` | 1001–1123 | Thẻ 5: yêu cầu đang chạy, tự làm mới 5 giây |

### Dòng 1–38 — Docstring đầu tệp, import và logger

```python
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
from __future__ import annotations    # ◄ bật kiểu gợi ý (annotation) được hoãn đánh giá, để viết tên lớp chưa định nghĩa trong gợi ý kiểu

import csv    # ◄ ghi tệp CSV khi xuất bảng
import datetime as dt    # ◄ đổi tên cho gọn: dt.datetime.now()...
import logging
import os    # ◄ đọc biến môi trường COMPUTERNAME để biết tên máy này
from tkinter import filedialog    # ◄ hộp thoại chọn nơi lưu tệp của Tk
# ◄ các kiểu dùng cho gợi ý kiểu (không ảnh hưởng lúc chạy)
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import customtkinter as ctk    # ◄ thư viện giao diện CustomTkinter

# ◄ lớp cơ sở của mọi khung con trang Cơ sở dữ liệu + câu nhắc chưa kết nối
from gui.backup_page.base import NOT_CONNECTED_MESSAGE, BackupFrame
from gui.dpi import flush_pending_scaling    # ◄ hoàn tất việc co giãn DPI còn chờ của một trang đang ẩn trước khi hiện nó
from gui.widgets import LogBox, create_table    # ◄ LogBox (hộp văn bản chỉ đọc) và create_table (dựng bảng Treeview kèm thanh cuộn)
from services import sql_server_monitor as monitor    # ◄ mô-đun chứa MỌI truy vấn giám sát (chỉ đọc); đặt tên ngắn là monitor
from services.sql_server_session import describe_sql_error    # ◄ đổi lỗi pyodbc thành câu tiếng Việt kèm gợi ý

logger = logging.getLogger(__name__)    # ◄ logger riêng của tệp này, tên theo mô-đun (gui.backup_page.monitor_frame)
```

Docstring đầu tệp liệt kê 5 thẻ của mục Giám sát. Điểm quan trọng: phần giao diện ở đây **không tự viết truy vấn SQL** (trừ một câu đọc tên job ở `JobHistoryTab.fetch`); mọi truy vấn nằm trong `src/services/sql_server_monitor.py` và chỉ đọc. Mật khẩu trong dòng lệnh/câu SQL đã được `monitor.mask_secrets()` che thành `***` trước khi tới đây.

### Dòng 40–52 — Bảng màu theo mức độ, nhãn mức độ và chu kỳ tự làm mới

```python
# Màu nền của dòng theo mức độ (bảng có nền trắng)
ROW_COLORS = {    # ◄ màu nền dòng trong bảng theo mức độ nghiêm trọng (đỏ nhạt / vàng nhạt / xanh nhạt)
    monitor.SEVERITY_CRITICAL: "#fecaca",
    monitor.SEVERITY_WARNING: "#fef3c7",
    monitor.SEVERITY_INFO: "#e0f2fe",
}
SEVERITY_LABELS = {    # ◄ tên hiển thị tiếng Việt của từng mức độ, dùng khi xuất CSV và trong ô chi tiết
    monitor.SEVERITY_CRITICAL: "Nghiêm trọng",
    monitor.SEVERITY_WARNING: "Cảnh báo",
    monitor.SEVERITY_INFO: "Thông tin",
    monitor.SEVERITY_OK: "Đạt",
}
AUTO_REFRESH_MS = 5000    # ◄ chu kỳ tự làm mới thẻ Đang chạy: 5000 mili giây = 5 giây
```

### Dòng 55–62 — `ReadBox`: ô văn bản chỉ đọc luôn hiện từ dòng đầu

```python
class ReadBox(LogBox):    # ◄ kế thừa LogBox (src/gui/widgets.py): hộp chỉ đọc, ghi được từ mọi luồng
    """
    Khung chỉ đọc cho phần tóm tắt/chi tiết: luôn hiển thị từ dòng ĐẦU
    (LogBox mặc định cuộn xuống cuối như một khung nhật ký).
    """

    # ◄ đổi mặc định scroll_to_end từ True (LogBox) sang False: khung tóm tắt phải đọc từ trên xuống
    def set_text(self, text: str, color: Optional[str] = None, *, scroll_to_end: bool = False) -> None:
        super().set_text(text, color, scroll_to_end=scroll_to_end)    # ◄ gọi lại LogBox.set_text với giá trị mặc định mới
```

`*` trong chữ ký hàm khiến `scroll_to_end` bắt buộc phải truyền theo tên. Lớp này chỉ khác `LogBox` ở một giá trị mặc định; mọi tóm tắt/chi tiết của các thẻ đều dùng nó.

### Dòng 65–78 — `configure_severity_tags` và `csv_safe`

```python
def configure_severity_tags(tree) -> None:    # ◄ đăng ký 3 thẻ màu (critical/warning/info) cho một Treeview
    """Khai báo màu nền cho các dòng được gắn thẻ mức độ."""
    for severity, color in ROW_COLORS.items():    # ◄ lặp qua cặp (mức độ, mã màu) của ROW_COLORS
        tree.tag_configure(severity, background=color)    # ◄ dòng nào gắn tags=(mức độ,) sẽ được tô màu nền tương ứng


def csv_safe(value: Any) -> Any:    # ◄ chống CSV injection khi xuất tệp
    """
    Chống "CSV injection": ô bắt đầu bằng = + - @ sẽ bị Excel hiểu là công thức. Nhật ký máy chủ có
    thể chứa chuỗi do người ngoài gửi tới (tên đăng nhập sai...), nên thêm dấu nháy phía trước.
    """
    # ◄ ô văn bản bắt đầu bằng = + - @ hoặc tab/CR sẽ bị Excel coi là công thức
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value    # ◄ thêm dấu nháy đơn ở đầu để Excel hiểu là chữ thường
    return value    # ◄ giá trị an toàn (số, ngày, chữ thường) giữ nguyên
```

Dữ liệu nhật ký máy chủ có thể chứa chuỗi do người ngoài gửi tới (ví dụ tên đăng nhập sai trong dòng `Login failed for user '=cmd|...'`). Nhờ `csv_safe`, khi người quản trị mở CSV bằng Excel thì chuỗi đó không bị chạy như công thức. Chỉ xử lý kiểu `str`; số và ngày đi qua nguyên vẹn.

### Dòng 81–105 — `export_rows`: ghi bảng ra tệp CSV

```python
# ◄ page: khung gọi (để hiện hộp thoại); default_name: tên gốc tệp; headings: tiêu đề cột; rows: dữ liệu
def export_rows(page: BackupFrame, default_name: str, headings: Sequence[str],
                rows: Iterable[Sequence[Any]]) -> None:
    """Hỏi nơi lưu rồi ghi các dòng ra tệp CSV (UTF-8 có BOM để Excel đọc đúng tiếng Việt)."""
    rows = [list(row) for row in rows]    # ◄ chép thành danh sách các danh sách (rows có thể là generator chỉ duyệt được một lần)
    if not rows:    # ◄ không có dòng nào thì không mở hộp chọn tệp
        page.show_info("Xuất tệp", "Chưa có dữ liệu để xuất.")
        return
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")    # ◄ dấu thời gian năm tháng ngày_giờ phút giây để tên tệp không trùng
    path = filedialog.asksaveasfilename(    # ◄ hộp thoại Lưu thành; parent là cửa sổ gốc để hộp nằm đè lên đúng cửa sổ
        parent=page.winfo_toplevel(), title="Xuất ra tệp CSV", defaultextension=".csv",
        initialfile=f"{default_name}_{stamp}.csv",
        filetypes=[("CSV (mở bằng Excel)", "*.csv"), ("Tất cả tệp", "*.*")])
    if not path:    # ◄ người dùng bấm Hủy: path là chuỗi rỗng
        return
    try:
        # ◄ utf-8-sig = UTF-8 có BOM để Excel nhận đúng tiếng Việt; newline='' để csv tự quản lý xuống dòng
        with open(path, "w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headings)    # ◄ dòng tiêu đề cột
            for row in rows:
                writer.writerow([csv_safe(value) for value in row])    # ◄ mỗi ô đi qua csv_safe trước khi ghi
    except OSError as error:    # ◄ lỗi ghi tệp (thiếu quyền, ổ đầy, tệp đang mở trong Excel...)
        logger.error("Không ghi được tệp xuất %s: %s", path, error)    # ◄ ghi log để tra cứu sau
        page.show_error("Xuất tệp", f"Không ghi được tệp:\n{path}\n\n{error}")    # ◄ báo lỗi cho người dùng kèm đường dẫn
        return
    page.show_info("Xuất tệp", f"Đã lưu {len(rows)} dòng vào:\n{path}")    # ◄ báo số dòng đã lưu
```

Hàm chạy hoàn toàn trên luồng giao diện: ghi tệp vài nghìn dòng là rất nhanh nên không cần luồng nền. Nếu người dùng đang mở cùng tệp đó trong Excel, `open` ném `PermissionError` (là một `OSError`) và hộp báo lỗi hiện ra.

### Dòng 108–145 — `MonitorFrame.__init__`: khung chính, thanh chọn thẻ

Banner `# ====` ở dòng 108–110 chỉ là dòng ngăn cách, không có chức năng.

```python
# =====================================================================
# Khung chính
# =====================================================================

# ◄ khung mục Giám sát; được DatabasePage tạo khi người dùng mở mục này lần đầu (_PAGE_CLASSES trong src/gui/database_window.py)
class MonitorFrame(BackupFrame):
    """Khung "Giám sát": thanh chọn thẻ phía trên, nội dung thẻ phía dưới (tạo khi mở lần đầu)."""

    def __init__(self, parent, owner_page):    # ◄ parent: vùng nội dung; owner_page: DatabasePage chứa phiên kết nối `sql` dùng chung
        super().__init__(parent, owner_page)    # ◄ khởi tạo lớp cơ sở BackupFrame (lưu self.owner)
        self.grid_rowconfigure(1, weight=1)    # ◄ hàng 1 (nội dung thẻ) giãn theo chiều dọc; hàng 0 (thanh trên) giữ nguyên
        self.grid_columnconfigure(0, weight=1)    # ◄ cột duy nhất giãn theo chiều ngang

        # ◄ tên thẻ -> lớp thẻ; thứ tự khai báo cũng là thứ tự nút trên thanh chọn
        self._tab_classes: Dict[str, Callable[[Any, Any], "_MonitorTab"]] = {
            "Backup tự động": AutoBackupTab,
            "Lịch sử job": JobHistoryTab,
            "Nhật ký SQL Server": ErrorLogTab,
            "Sức khỏe CSDL": HealthTab,
            "Đang chạy": ActivityTab,
        }
        self._tabs: Dict[str, "_MonitorTab"] = {}    # ◄ các thẻ đã được tạo (tạo lười: chỉ khi người dùng mở lần đầu)
        self._active = ""    # ◄ tên thẻ đang hiển thị; rỗng nghĩa là chưa có thẻ nào

        header = ctk.CTkFrame(self, fg_color="transparent")    # ◄ thanh trên cùng, nền trong suốt
        header.grid(row=0, column=0, padx=12, pady=(12, 6), sticky="ew")    # ◄ grid: đặt widget vào hàng 0 cột 0; sticky='ew' kéo giãn ngang
        ctk.CTkLabel(header, text="Giám sát SQL Server", font=ctk.CTkFont(size=18, weight="bold"))\    # ◄ tiêu đề lớn của mục
            .pack(side="left")    # ◄ dấu \ ở cuối dòng trên nối lệnh; pack(side='left') đặt nhãn sát trái
        # ◄ nút phân đoạn: mỗi tên thẻ là một đoạn; bấm sẽ gọi _show_tab(tên)
        self.tab_selector = ctk.CTkSegmentedButton(header, values=list(self._tab_classes),
                                                   command=self._show_tab)
        self.tab_selector.pack(side="right")    # ◄ đặt bộ chọn sát phải

        self.content = ctk.CTkFrame(self, fg_color="transparent")    # ◄ khung chứa nội dung của thẻ đang hiển thị
        self.content.grid(row=1, column=0, sticky="nsew")    # ◄ chiếm hàng 1, giãn cả 4 hướng (nsew)
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        first = next(iter(self._tab_classes))    # ◄ tên thẻ đầu tiên trong từ điển (Backup tự động)
        self.tab_selector.set(first)    # ◄ đánh dấu nút đầu là đang chọn
        self._show_tab(first)    # ◄ hiện luôn thẻ đầu tiên
```

Từ điển `_tab_classes` tham chiếu 5 lớp thẻ được định nghĩa ở phía dưới tệp. Điều này chạy được vì các tên chỉ được tra cứu khi `__init__` thực sự chạy (lúc đó cả tệp đã được nạp xong).

### Dòng 147–169 — `_show_tab`: chuyển thẻ (tạo thẻ nếu chưa có)

```python
    def _show_tab(self, title: str) -> None:
        """Hiện thẻ `title`, tạo nó nếu chưa có."""
        if title == self._active or title not in self._tab_classes:    # ◄ bỏ qua nếu bấm lại thẻ đang xem, hoặc tên thẻ không hợp lệ
            return
        previous = self._tabs.get(self._active)    # ◄ thẻ đang hiển thị (None nếu chưa có)
        if previous is not None:
            previous.grid_forget()    # ◄ gỡ thẻ cũ khỏi lưới nhưng không hủy nó (giữ trạng thái để quay lại)
            previous.on_hide()    # ◄ báo cho thẻ cũ biết nó bị ẩn (thẻ Đang chạy dừng bộ hẹn giờ)
        if title not in self._tabs:
            try:
                # ◄ tạo thẻ mới: lớp(parent=self.content, owner_page=self.owner)
                self._tabs[title] = self._tab_classes[title](self.content, self.owner)
            except Exception:  # pylint: disable=broad-except    # ◄ bắt mọi lỗi dựng giao diện để không làm sập trang
                logger.exception("Không tạo được thẻ giám sát %s", title)    # ◄ logger.exception ghi cả traceback vào tệp log
                # ◄ báo người dùng; chi tiết xem tệp log
                self.show_error("Lỗi", f"Không mở được thẻ \"{title}\".\nXem tệp log để biết chi tiết.")
                self.tab_selector.set(self._active)    # ◄ trả nút phân đoạn về thẻ cũ
                if previous is not None:
                    previous.grid(row=0, column=0, sticky="nsew")    # ◄ đưa thẻ cũ trở lại màn hình
                return    # ◄ thoát: thẻ mới không được tạo
        tab = self._tabs[title]    # ◄ lấy thẻ (vừa tạo hoặc đã có)
        # ◄ co giãn DPI còn chờ phải hoàn tất trước khi hiện, tránh hiện sai tỉ lệ (xem src/gui/dpi.py)
        flush_pending_scaling(self)     # Xem gui/dpi.py: thẻ đang ẩn có thể còn chờ co giãn
        tab.grid(row=0, column=0, sticky="nsew")    # ◄ hiện thẻ ở hàng 0 cột 0 của khung nội dung
        self._active = title    # ◄ ghi nhớ thẻ đang hiển thị
        tab.on_show()    # ◄ thẻ tự nạp dữ liệu nếu cần (thường là lần đầu)
```

### Dòng 171–188 — `on_show`, `on_hide`, `on_connection_changed` của `MonitorFrame`

```python
    def on_show(self):    # ◄ DatabasePage gọi khi người dùng chuyển sang mục Giám sát
        """Mục Giám sát được mở: thẻ đang hiển thị nạp dữ liệu nếu cần."""
        tab = self._tabs.get(self._active)    # ◄ thẻ hiện tại
        if tab is not None:
            tab.on_show()    # ◄ chuyển tiếp xuống thẻ

    def on_hide(self):    # ◄ DatabasePage gọi khi người dùng rời mục này
        """Người dùng rời mục Giám sát: dừng việc tự làm mới của thẻ đang hiển thị."""
        tab = self._tabs.get(self._active)
        if tab is not None:
            tab.on_hide()

    def on_connection_changed(self):    # ◄ DatabasePage gọi khi người dùng kết nối lại (có thể sang máy chủ khác)
        """Kết nối SQL Server vừa thay đổi: mọi thẻ nạp lại ở lần hiển thị kế tiếp."""
        for tab in self._tabs.values():    # ◄ đánh dấu mọi thẻ đã tạo cần nạp lại
            tab.on_connection_changed()
        if self.winfo_ismapped():    # ◄ winfo_ismapped(): khung đang hiện trên màn hình
            self.on_show()    # ◄ đang xem thì nạp lại ngay; đang ẩn thì chờ tới lần hiện kế tiếp
```

Các thẻ chưa từng mở thì chưa có trong `_tabs`, nên không cần đánh dấu: chúng tự nạp khi được tạo lần đầu.

### Dòng 191–229 — `_MonitorTab`: lớp cơ sở của một thẻ (vòng đời, tiện ích)

```python
class _MonitorTab(BackupFrame):    # ◄ lớp cơ sở chung: lo việc tải ở luồng nền, chống kết quả cũ, khóa nút khi đang tải
    """
    Lớp cơ sở của một thẻ giám sát.
    Lớp con cài đặt:  collect() -> tham số đọc từ widget (chạy trên luồng giao diện)
                      fetch(params) -> dữ liệu (chạy ở LUỒNG NỀN, không chạm widget)
                      render(result) -> đưa dữ liệu lên giao diện
    """

    def __init__(self, parent, owner_page):    # ◄ khởi tạo thẻ với nền trong suốt
        super().__init__(parent, owner_page, fg_color="transparent")    # ◄ fg_color được BackupFrame chuyển tiếp cho khung CTk
        self._needs_reload = True    # ◄ True = dữ liệu chưa nạp hoặc đã cũ (lần hiển thị kế sẽ nạp)
        # ◄ số thứ tự lượt tải; lượt cũ về muộn sẽ bị bỏ qua
        self._load_token = 0        # Bỏ qua kết quả của lượt tải cũ khi người dùng bấm tải liên tiếp
        self._busy_widgets: List[Any] = []    # ◄ các nút bị khóa khi đang tải (lớp con điền)
        self.lbl_status: Optional[ctk.CTkLabel] = None    # ◄ nhãn dòng trạng thái (lớp con tạo nếu có)

    # ----------------------------------------------------------- vòng đời
    def on_show(self):    # ◄ được gọi khi thẻ hiện ra
        if self._needs_reload:    # ◄ chỉ nạp khi cần, không nạp lại mỗi lần chuyển qua lại
            self.reload()

    def on_connection_changed(self):    # ◄ kết nối đổi: đánh dấu cũ, nạp lại khi hiện
        self._needs_reload = True

    # ------------------------------------------------------------ tiện ích
    def set_status(self, text: str) -> None:    # ◄ ghi dòng trạng thái ngắn
        """Ghi một dòng trạng thái ngắn (không làm gì nếu thẻ không có nhãn trạng thái)."""
        if self.lbl_status is not None:    # ◄ không làm gì nếu thẻ không có nhãn
            self.lbl_status.configure(text=text)

    def set_busy(self, busy: bool) -> None:    # ◄ khóa/mở các nút
        """Khóa/mở các nút trong lúc đang tải để không bấm chồng lượt."""
        for widget in self._busy_widgets:
            widget.configure(state="disabled" if busy else "normal")    # ◄ state='disabled' làm nút xám và không bấm được

    def toolbar(self, row: int = 0) -> ctk.CTkFrame:    # ◄ tạo thanh công cụ nằm ngang ở hàng `row`
        """Thanh công cụ nằm ngang ở đầu thẻ."""
        bar = ctk.CTkFrame(self)    # ◄ thanh công cụ là một khung CTk có nền
        bar.grid(row=row, column=0, padx=12, pady=(0, 6), sticky="ew")    # ◄ đặt ở hàng row, kéo giãn ngang
        return bar
```

### Dòng 231–278 — `_MonitorTab`: `collect` / `fetch` / `render` / `failed` / `reload`

```python
    # -------------------------------------------------------------- tải dữ liệu
    def collect(self) -> Any:    # ◄ mẫu: collect chạy ở luồng giao diện, đọc tham số từ widget
        """Đọc tham số từ các widget (luồng giao diện). Trả None để hủy lượt tải."""
        return ()    # ◄ mặc định không cần tham số

    def fetch(self, params: Any) -> Any:    # ◄ fetch chạy ở LUỒNG NỀN, tuyệt đối không chạm widget
        """Lấy dữ liệu từ máy chủ (LUỒNG NỀN)."""
        raise NotImplementedError    # ◄ lớp con bắt buộc cài đặt

    def render(self, result: Any) -> None:    # ◄ render chạy ở luồng giao diện, đưa dữ liệu lên bảng
        """Hiển thị dữ liệu (luồng giao diện)."""
        raise NotImplementedError

    def failed(self, error: BaseException) -> None:    # ◄ mặc định khi tải lỗi: hiện dòng đầu của thông báo đã diễn giải
        """Hiển thị lỗi tải dữ liệu."""
        # ◄ describe_sql_error(...).splitlines()[0]: chỉ lấy dòng đầu cho gọn
        self.set_status("Không tải được dữ liệu: " + describe_sql_error(error).splitlines()[0])

    def reload(self, notify: bool = False) -> None:    # ◄ nạp lại dữ liệu; notify=True khi người dùng tự bấm nút
        """
        Tải lại dữ liệu ở luồng nền. notify=True (người dùng tự bấm): chưa kết nối thì bật hộp thoại
        nhắc; khi tự nạp lúc mở thẻ thì chỉ ghi dòng nhắc, không làm phiền bằng hộp thoại.
        """
        if not self.require_connection(notify=notify):    # ◄ chưa kết nối SQL Server thì dừng
            self.set_status(NOT_CONNECTED_MESSAGE)    # ◄ ghi câu nhắc vào dòng trạng thái (không hộp thoại nếu notify=False)
            return
        params = self.collect()    # ◄ đọc tham số từ widget
        if params is None:    # ◄ lớp con trả None để hủy lượt tải
            return
        self._needs_reload = False    # ◄ từ giờ coi dữ liệu là mới (đã bắt đầu nạp)
        self._load_token += 1    # ◄ tăng số thứ tự lượt tải
        token = self._load_token    # ◄ ghi nhớ số của lượt này trong closure để so sánh khi kết quả về
        self.set_busy(True)    # ◄ khóa nút trong lúc tải
        self.set_status("Đang tải dữ liệu từ máy chủ...")    # ◄ báo đang tải

        def loaded(result: Any) -> None:    # ◄ callback thành công, chạy ở luồng giao diện
            if token == self._load_token:    # ◄ chỉ nhận kết quả nếu chưa có lượt tải mới hơn
                self.render(result)    # ◄ hiển thị dữ liệu

        def failed(error: BaseException) -> None:    # ◄ callback lỗi
            if token == self._load_token:
                self.failed(error)    # ◄ chỉ báo lỗi nếu vẫn là lượt mới nhất

        def finished() -> None:    # ◄ callback kết thúc (dù thành công hay lỗi)
            if token == self._load_token:
                self.set_busy(False)    # ◄ chỉ lượt mới nhất mới mở khóa nút

        # ◄ run_async (src/gui/base_page.py) chạy fetch(params) ở luồng nền, các callback quay về luồng giao diện
        self.run_async(lambda: self.fetch(params), on_success=loaded, on_error=failed,
                       on_done=finished, name=type(self).__name__)    # ◄ name đặt tên tác vụ trong log: tên lớp của thẻ
```

Đây là xương sống của mọi thẻ. **Chống kết quả cũ:** mỗi lần `reload` tăng `_load_token`. Nếu người dùng đổi bộ lọc liên tiếp, các lượt tải trước vẫn chạy xong ở luồng nền nhưng kết quả của chúng bị bỏ vì `token` không còn bằng `_load_token`. Lưu ý `_needs_reload = False` được đặt **trước** khi tải: nếu lượt tải lỗi, thẻ không tự thử lại khi chuyển qua lại, người dùng phải bấm nút làm mới.

### Dòng 281–318 — Thẻ 1 `AutoBackupTab`: hằng số, trạng thái và thanh công cụ

Banner `# ====` ở dòng 281–283 là dòng ngăn cách.

```python
# =====================================================================
# Thẻ 1: Backup tự động
# =====================================================================

class AutoBackupTab(_MonitorTab):    # ◄ thẻ trả lời: SQL Server có đang tự sao lưu không
    """SQL Server có đang tự sao lưu không? Agent, job sao lưu, từng CSDL, tác vụ Windows."""

    WINDOW_CHOICES = ("7", "14", "30", "60", "90")    # ◄ các lựa chọn số ngày xét lịch sử backup
    JOBS_TITLE = "Job của SQL Server Agent"    # ◄ tên nút gạt cho bảng job của Agent
    TASKS_TITLE = "Tác vụ Windows Task Scheduler (máy này)"    # ◄ tên nút gạt cho bảng tác vụ Windows

    def __init__(self, parent, owner_page):    # ◄ khởi tạo thẻ
        super().__init__(parent, owner_page)
        self._overview: Optional[monitor.BackupOverview] = None    # ◄ kết quả kiểm tra gần nhất (None khi chưa tải)
        # ◄ mã dòng Treeview -> thông tin CSDL, để tra khi người dùng chọn dòng
        self._database_items: Dict[str, monitor.DatabaseBackupStatus] = {}
        self._job_items: Dict[str, monitor.AgentJob] = {}    # ◄ mã dòng -> job Agent
        self._task_items: Dict[str, monitor.WindowsTask] = {}    # ◄ mã dòng -> tác vụ Windows

        self.grid_columnconfigure(0, weight=1)    # ◄ cột 0 giãn ngang
        self.grid_rowconfigure(2, weight=3)    # ◄ hàng 2 (bảng CSDL) cao gấp rưỡi hàng 3 (nguồn tự động): trọng số 3 so với 2
        self.grid_rowconfigure(3, weight=2)

        bar = self.toolbar()    # ◄ thanh công cụ ở hàng 0
        # ◄ nhãn đầu thanh: chọn khoảng ngày
        ctk.CTkLabel(bar, text="Xét các bản sao lưu trong").grid(row=0, column=0, padx=(10, 6), pady=6)
        # ◄ ô chọn số ngày, chỉ được chọn trong danh sách (readonly)
        self.cbo_window = ctk.CTkComboBox(bar, values=list(self.WINDOW_CHOICES), width=80,
                                          # ◄ đổi lựa chọn là nạp lại ngay; _value là chữ vừa chọn, không dùng
                                          state="readonly", command=lambda _value: self.reload())
        self.cbo_window.set("30")    # ◄ mặc định 30 ngày
        self.cbo_window.grid(row=0, column=1, pady=6)
        ctk.CTkLabel(bar, text="ngày gần đây").grid(row=0, column=2, padx=(6, 12), pady=6)
        self.btn_reload = ctk.CTkButton(bar, text="↻ Kiểm tra lại", width=130,    # ◄ nút kiểm tra lại, notify=True để nhắc nếu chưa kết nối
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=3, padx=6, pady=6)
        self.btn_export = ctk.CTkButton(bar, text="Xuất CSV", width=100, command=self._export)    # ◄ nút xuất CSV của bảng tình trạng CSDL
        self.btn_export.grid(row=0, column=4, padx=6, pady=6)
        self.lbl_status = ctk.CTkLabel(bar, text="", anchor="w")    # ◄ nhãn dòng trạng thái dùng bởi set_status
        self.lbl_status.grid(row=0, column=5, padx=12, pady=6, sticky="ew")
        bar.grid_columnconfigure(5, weight=1)    # ◄ cột 5 (nhãn trạng thái) giãn để chiếm phần còn lại
        self._busy_widgets = [self.btn_reload]    # ◄ chỉ khóa nút Kiểm tra lại khi đang tải
```

### Dòng 320–345 — `AutoBackupTab`: ô kết luận và bảng từng CSDL

```python
        # Kết luận
        self.summary = ReadBox(self, height=132, wrap="word")    # ◄ khung tóm tắt chỉ đọc cao 132 điểm, tự xuống dòng theo từ
        self.summary.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")
        self.summary.set_text("Kết nối SQL Server rồi bấm \"Kiểm tra lại\" để biết máy chủ có đang "    # ◄ chữ hướng dẫn khi chưa có dữ liệu
                              "tự sao lưu hay không.")

        # Bảng tình trạng từng CSDL
        database_box = ctk.CTkFrame(self)    # ◄ khung chứa tiêu đề + bảng CSDL
        database_box.grid(row=2, column=0, padx=12, pady=(0, 6), sticky="nsew")
        database_box.grid_rowconfigure(1, weight=1)    # ◄ hàng 1 (bảng) giãn dọc
        database_box.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(database_box, text="Tình trạng sao lưu của từng cơ sở dữ liệu",    # ◄ tiêu đề đậm của bảng
                     font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=10, pady=(6, 2), sticky="w")
        # ◄ create_table (src/gui/widgets.py) trả về (Treeview, thanh cuộn); mỗi cột là (mã, tiêu đề, độ rộng, căn lề)
        self.tree_databases, scrollbar = create_table(database_box, [
            ("name", "CSDL", 130, "w"),    # ◄ cột tên CSDL, căn trái
            ("recovery", "Recovery", 80, "center"),
            ("full", "FULL gần nhất", 140, "center"),
            ("diff", "DIFF gần nhất", 140, "center"),
            ("log", "LOG gần nhất", 140, "center"),
            ("automatic", "Sao lưu tự động?", 290, "w"),    # ◄ cột mô tả sao lưu tự động do ai thực hiện
            ("verdict", "Đánh giá", 250, "w"),
        ])
        self.tree_databases.grid(row=1, column=0, padx=(8, 0), pady=(0, 8), sticky="nsew")    # ◄ đặt bảng vào lưới, thanh cuộn ngay bên phải
        scrollbar.grid(row=1, column=1, padx=(0, 8), pady=(0, 8), sticky="ns")
        configure_severity_tags(self.tree_databases)    # ◄ đăng ký màu theo mức độ cho bảng này
        # ◄ <<TreeviewSelect>> là sự kiện Tk khi người dùng chọn dòng khác
        self.tree_databases.bind("<<TreeviewSelect>>", self._on_database_selected)
```

### Dòng 347–375 — `AutoBackupTab`: hàng nguồn tự động và bảng job Agent

```python
        # Hàng dưới: nguồn thực hiện sao lưu tự động. Hai bảng dùng chung một chỗ (chọn bằng nút gạt)
        # để mỗi bảng có đủ bề ngang cho các cột.
        lower = ctk.CTkFrame(self)    # ◄ khung chứa nút gạt và hai bảng dùng chung một chỗ
        lower.grid(row=3, column=0, padx=12, pady=(0, 6), sticky="nsew")
        lower.grid_rowconfigure(1, weight=1)
        lower.grid_columnconfigure(1, weight=1)
        self.source_selector = ctk.CTkSegmentedButton(    # ◄ nút phân đoạn chọn giữa hai bảng
            lower, values=[self.JOBS_TITLE, self.TASKS_TITLE], command=self._on_source_chosen)
        self.source_selector.grid(row=0, column=0, padx=10, pady=(8, 4), sticky="w")
        self.lbl_sources = ctk.CTkLabel(lower, text="", anchor="w")    # ◄ nhãn tóm tắt Agent / tác vụ Windows
        self.lbl_sources.grid(row=0, column=1, padx=(6, 10), pady=(8, 4), sticky="ew")

        self.job_box = ctk.CTkFrame(lower, fg_color="transparent")    # ◄ khung chứa bảng job (chưa grid; _show_source sẽ hiện)
        self.job_box.grid_rowconfigure(0, weight=1)
        self.job_box.grid_columnconfigure(0, weight=1)
        self.tree_jobs, scrollbar = create_table(self.job_box, [    # ◄ bảng job Agent: cột Sao lưu?, Bật, CSDL đích, Lịch, lần chạy gần/kế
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
        self.tree_jobs.bind("<<TreeviewSelect>>", self._on_job_selected)    # ◄ chọn dòng job thì hiện chi tiết
```

### Dòng 377–400 — `AutoBackupTab`: bảng tác vụ Windows và ô chi tiết

Dòng 397 là chú thích gốc của tệp, nằm trong khối bên dưới.

```python
        self.task_box = ctk.CTkFrame(lower, fg_color="transparent")    # ◄ khung chứa bảng tác vụ Windows Task Scheduler
        self.task_box.grid_rowconfigure(0, weight=1)
        self.task_box.grid_columnconfigure(0, weight=1)
        # ◄ bảng tác vụ: trạng thái, lần chạy gần nhất, kết quả, lần kế, chạy bằng tài khoản nào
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
        self.tree_tasks.bind("<<TreeviewSelect>>", self._on_task_selected)    # ◄ chọn dòng tác vụ thì hiện chi tiết

        self._source_chosen_by_user = False    # ◄ False cho tới khi người dùng tự bấm nút gạt
        self.source_selector.set(self.JOBS_TITLE)    # ◄ đặt nút gạt ở bảng job
        self._show_source(self.JOBS_TITLE)    # ◄ hiện bảng job

        # Chi tiết của dòng đang chọn
        self.detail = ReadBox(self, height=96, wrap="word")    # ◄ ô chi tiết của dòng đang chọn (hàng 4)
        self.detail.grid(row=4, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Chọn một dòng ở các bảng trên để xem chi tiết.")    # ◄ chữ hướng dẫn ban đầu
```

### Dòng 402–431 — `AutoBackupTab`: chọn bảng, `collect`, `fetch`

```python
    def _on_source_chosen(self, title: str) -> None:    # ◄ gọi khi người dùng bấm nút gạt
        """Người dùng tự chọn bảng: từ đây không tự chuyển bảng sau mỗi lần kiểm tra nữa."""
        self._source_chosen_by_user = True    # ◄ nhớ là người dùng đã tự chọn để các lần kiểm tra sau không tự chuyển bảng
        self._show_source(title)

    def _show_source(self, title: str) -> None:    # ◄ hiện một bảng, ẩn bảng kia
        """Hiện bảng job của Agent hoặc bảng tác vụ Windows."""
        shown, hidden = (self.job_box, self.task_box) if title == self.JOBS_TITLE \    # ◄ tuple (bảng hiện, bảng ẩn) tùy tiêu đề
            else (self.task_box, self.job_box)
        hidden.grid_forget()    # ◄ grid_forget: gỡ bảng ẩn khỏi lưới (dữ liệu vẫn còn)
        shown.grid(row=1, column=0, columnspan=2, sticky="nsew")    # ◄ hai bảng chiếm cả hai cột của khung

    # ------------------------------------------------------------ tải dữ liệu
    def collect(self):    # ◄ đọc số ngày từ ô chọn (luồng giao diện)
        try:
            return int(self.cbo_window.get())    # ◄ đổi chữ thành số nguyên
        except ValueError:    # ◄ ô bị sửa thành giá trị lạ
            self.cbo_window.set("30")    # ◄ đặt lại 30
            return 30

    def fetch(self, params):    # ◄ chạy ở luồng nền
        overview = monitor.load_backup_overview(self.sql, params)    # ◄ đọc tổng quan sao lưu từ SQL Server (services/sql_server_monitor.py)
        tasks: List[monitor.WindowsTask] = []    # ◄ danh sách tác vụ Windows, mặc định rỗng
        task_error = ""    # ◄ lý do không đọc được Task Scheduler, rỗng nếu ổn
        try:
            tasks = monitor.load_windows_backup_tasks()    # ◄ gọi PowerShell đọc Task Scheduler của máy này (có thể chậm, tối đa 40 giây)
        except Exception as error:  # pylint: disable=broad-except    # ◄ lỗi đọc tác vụ không được làm hỏng phần SQL Server
            logger.warning("Không đọc được Windows Task Scheduler: %s", error)    # ◄ ghi cảnh báo
            task_error = str(error)    # ◄ giữ lý do để hiển thị
        return overview, tasks, task_error    # ◄ trả bộ ba cho render
```

Việc đọc Task Scheduler được bọc `try/except` riêng nên máy không có PowerShell hay thiếu quyền chỉ làm dòng Windows báo `không đọc được`, phần SQL Server vẫn hiện. Ngược lại, lỗi của `load_backup_overview` không được bắt ở đây: nó lan ra `_MonitorTab.reload` rồi vào `failed()`.

### Dòng 433–454 — `AutoBackupTab.render`: ô kết luận

```python
    def render(self, result):    # ◄ luồng giao diện, nhận bộ ba từ fetch
        overview, tasks, task_error = result    # ◄ tách kết quả
        self._overview = overview    # ◄ lưu để dùng khi chọn dòng và xuất CSV
        now = overview.checked_at    # ◄ thời điểm kiểm tra do dịch vụ ghi
        self.set_status(f"Đã kiểm tra lúc {monitor.format_moment(now)}")    # ◄ format_moment đổi datetime thành chuỗi ngày giờ

        # --- Kết luận ---
        lines = overview.summary_lines()    # ◄ các dòng kết luận do dịch vụ soạn
        local_machine = os.environ.get("COMPUTERNAME", "")    # ◄ tên máy đang chạy phần mềm
        remote = bool(overview.server.machine_name) and \    # ◄ True khi máy chủ SQL nằm trên máy khác máy này
            overview.server.machine_name.lower() != local_machine.lower()
        if task_error:    # ◄ không đọc được Task Scheduler
            lines.append(f"Windows Task Scheduler: không đọc được ({task_error})")    # ◄ thêm dòng báo lý do
        else:
            # ◄ danh sách tên tác vụ đang bật mà lần chạy gần nhất lỗi
            failing = [task.name for task in tasks if task.enabled and task.failed]
            # ◄ dòng đếm số tác vụ Windows dùng để sao lưu SQL
            lines.append(f"Windows Task Scheduler trên máy này ({local_machine}): {len(tasks)} tác vụ "
                         "có vẻ dùng để sao lưu SQL."
                         + (f"  ! Lần chạy gần nhất LỖI: {', '.join(failing)}" if failing else ""))
        if remote:    # ◄ máy chủ ở máy khác thì nhắc rằng tác vụ có thể nằm ở máy đó
            lines.append(f"  (Máy chủ SQL nằm trên máy khác - {overview.server.machine_name}: tác vụ sao "
                         "lưu cũng có thể được đặt trong Task Scheduler của máy đó.)")
        self.summary.set_text("\n".join(lines))    # ◄ ghép các dòng bằng ký tự xuống dòng rồi hiện
```

### Dòng 456–483 — `AutoBackupTab.render`: bảng từng CSDL, đếm Agent

```python
        # --- Từng CSDL ---
        self._database_items.clear()    # ◄ xóa tra cứu cũ
        self.tree_databases.delete(*self.tree_databases.get_children())    # ◄ xóa mọi dòng cũ (get_children trả danh sách mã dòng)
        order = {monitor.SEVERITY_CRITICAL: 0, monitor.SEVERITY_WARNING: 1}    # ◄ thứ tự sắp: nghiêm trọng (0), cảnh báo (1), còn lại (2)
        for item in sorted(overview.databases,    # ◄ sắp theo (mức độ, tên viết thường) để dòng xấu lên đầu
                           key=lambda entry: (order.get(entry.severity, 2), entry.name.lower())):
            # ◄ thêm dòng, gắn thẻ mức độ để tô màu; trả mã dòng
            row_id = self.tree_databases.insert("", "end", tags=(item.severity,), values=(
                item.name, item.recovery_model,
                monitor.format_moment(item.last_full) or "(chưa có)",    # ◄ chưa từng có bản FULL thì ghi rõ (chưa có)
                monitor.format_moment(item.last_diff) or "-",
                monitor.format_moment(item.last_log) or "-",
                item.automatic_text, item.verdict))
            self._database_items[row_id] = item    # ◄ nhớ dòng ứng với CSDL nào

        # --- Job của Agent ---
        self._job_items.clear()
        self.tree_jobs.delete(*self.tree_jobs.get_children())
        agent = overview.server.agent    # ◄ trạng thái SQL Server Agent
        if not agent.available:    # ◄ máy chủ không có Agent (ví dụ Express)
            agent_note = "Agent: máy chủ này KHÔNG có"
        else:
            # ◄ ba trạng thái: đang chạy / dừng / không rõ (None)
            state = {True: "Agent đang chạy", False: "Agent ĐANG DỪNG", None: "không rõ trạng thái Agent"}
            agent_note = (f"{state[agent.running]}, {len(overview.jobs)} job "    # ◄ câu mô tả Agent kèm số job
                          f"({len(overview.backup_jobs)} job sao lưu)")
        failing_tasks = sum(1 for task in tasks if task.enabled and task.failed)    # ◄ đếm tác vụ Windows đang bật mà lỗi
        task_note = "không đọc được Task Scheduler" if task_error else (    # ◄ ghi chú về Task Scheduler cho nhãn tóm tắt
            f"{len(tasks)} tác vụ Windows" + (f" ({failing_tasks} đang lỗi)" if failing_tasks else ""))
        self.lbl_sources.configure(text=f"{agent_note}   |   {task_note}")    # ◄ ghi nhãn tóm tắt hai nguồn
```

### Dòng 484–516 — `AutoBackupTab.render`: bảng job Agent, tác vụ Windows

```python
        if not self._source_chosen_by_user:    # ◄ người dùng chưa tự chọn bảng thì chọn bảng hợp lý
            # Mặc định mở bảng có nội dung đáng xem: máy chủ không có Agent/không có job thì mở tác vụ Windows
            # ◄ có job hoặc không có tác vụ Windows thì hiện bảng job, ngược lại hiện tác vụ
            preferred = self.JOBS_TITLE if overview.jobs or not tasks else self.TASKS_TITLE
            self.source_selector.set(preferred)
            self._show_source(preferred)
        for job in overview.jobs:    # ◄ duyệt từng job Agent
            if job.is_backup and job.last_outcome_code == 0:    # ◄ job sao lưu mà lần chạy gần nhất thất bại (mã 0) thì đỏ
                tag = monitor.SEVERITY_CRITICAL
            elif job.is_backup and (not job.scheduled or agent.running is False):    # ◄ job sao lưu chưa có lịch hoặc Agent đang dừng thì vàng
                tag = monitor.SEVERITY_WARNING
            else:
                tag = ""
            row_id = self.tree_jobs.insert("", "end", tags=(tag,) if tag else (), values=(    # ◄ thêm dòng; tags rỗng thì không tô
                job.name, "Có" if job.is_backup else "", "Có" if job.enabled else "Tắt",
                job.targets_text, job.schedule_text, monitor.format_moment(job.last_run),
                job.last_outcome, monitor.format_moment(job.next_run)))
            self._job_items[row_id] = job    # ◄ nhớ job ứng với dòng

        # --- Tác vụ Windows ---
        self._task_items.clear()    # ◄ làm mới bảng tác vụ Windows
        self.tree_tasks.delete(*self.tree_tasks.get_children())
        for task in tasks:
            if task.enabled and task.failed:    # ◄ tác vụ đang bật mà lần chạy gần nhất lỗi: đỏ
                tag = monitor.SEVERITY_CRITICAL
            elif not task.enabled:    # ◄ tác vụ bị tắt: vàng
                tag = monitor.SEVERITY_WARNING
            else:
                tag = ""
            row_id = self.tree_tasks.insert("", "end", tags=(tag,) if tag else (), values=(    # ◄ thêm dòng tác vụ
                task.name, task.state, monitor.format_moment(task.last_run), task.result_text,
                monitor.format_moment(task.next_run), task.run_as))
            self._task_items[row_id] = task    # ◄ nhớ tác vụ ứng với dòng
        self.detail.set_text("Chọn một dòng ở các bảng trên để xem chi tiết.")    # ◄ đặt lại ô chi tiết (dòng cũ đã biến mất)
```

### Dòng 518–544 — `AutoBackupTab`: chi tiết CSDL

```python
    # ------------------------------------------------------------- chi tiết
    def _selected(self, tree, items):    # ◄ trả đối tượng của dòng đang chọn trong một bảng
        selection = tree.selection()
        return items.get(selection[0]) if selection else None    # ◄ selection là bộ mã dòng đã chọn; lấy phần tử đầu, rỗng thì None

    def _on_database_selected(self, _event=None):    # ◄ sự kiện chọn dòng ở bảng CSDL
        item = self._selected(self.tree_databases, self._database_items)
        if item is None:    # ◄ chưa chọn gì thì thoát
            return
        lines = [f"{item.name} - recovery {item.recovery_model}, trạng thái {item.state}",    # ◄ dòng đầu: tên, mô hình recovery, trạng thái
                 f"Sao lưu tự động: {item.automatic_text}",
                 f"Đánh giá ({SEVERITY_LABELS.get(item.severity, item.severity)}): {item.verdict}"]
        window = self._overview.window_days if self._overview else 0    # ◄ số ngày đã dùng khi kiểm tra
        for name in ("FULL", "DIFF", "LOG"):    # ◄ FULL, DIFF, LOG: mỗi kiểu có một 'mẫu' (pattern) thống kê
            pattern = item.patterns.get(name)
            if pattern is None:    # ◄ kiểu này không có bản nào
                continue
            lines.append(    # ◄ một dòng thống kê: số bản, khoảng cách, tổng dung lượng, người thực hiện, nơi ghi
                f"  {name}: {pattern.count} bản trong {window} ngày"
                f"{', ' + monitor.format_interval(pattern.interval_seconds) if pattern.interval_seconds else ''}"
                f", tổng {monitor.format_size(pattern.total_bytes)}"
                f"; thực hiện bởi {', '.join(pattern.users) or '(không rõ)'}"
                f"; ghi ra {', '.join(pattern.devices) or '(không rõ)'}"
                # ◄ pattern.looks_scheduled: đều đặn thì coi là theo lịch
                f"; {'có vẻ THEO LỊCH' if pattern.looks_scheduled else 'không đều (bấm tay?)'}")
        if item.possible_agent_jobs:    # ◄ job sao lưu không xác định được CSDL đích
            lines.append("  Job sao lưu không xác định được CSDL đích: " + ", ".join(item.possible_agent_jobs))
        self.detail.set_text("\n".join(lines))    # ◄ ghép và hiển thị
```

### Dòng 546–570 — `AutoBackupTab`: chi tiết job và tác vụ

```python
    def _on_job_selected(self, _event=None):    # ◄ sự kiện chọn dòng ở bảng job
        job = self._selected(self.tree_jobs, self._job_items)
        if job is None:
            return
        # ◄ dòng đầu: tên job, chủ sở hữu, nhóm
        lines = [f"Job: {job.name}  |  chủ sở hữu: {job.owner or '?'}  |  nhóm: {job.category or '?'}"]
        if job.backup_kind:    # ◄ loại sao lưu nếu job được nhận diện là sao lưu
            lines.append(f"Loại: {job.backup_kind}  |  CSDL đích: {job.targets_text or '-'}")
        for schedule in job.schedules:    # ◄ mỗi lịch của job
            lines.append(f"Lịch \"{schedule.name}\" ({'bật' if schedule.enabled else 'TẮT'}): "
                         f"{schedule.description}")
        if job.last_message:    # ◄ thông điệp của lần chạy gần nhất
            lines.append(f"Kết quả lần chạy gần nhất: {job.last_message}")
        for step in job.steps:    # ◄ từng bước của job: số bước, hệ con, tên, lệnh (đã che mật khẩu bởi mask_secrets trong dịch vụ)
            lines.append(f"Bước {step.step_id} [{step.subsystem}] {step.name}: {step.command.strip()}")
        self.detail.set_text("\n".join(lines))

    def _on_task_selected(self, _event=None):    # ◄ sự kiện chọn dòng ở bảng tác vụ Windows
        task = self._selected(self.tree_tasks, self._task_items)
        if task is None:
            return
        self.detail.set_text(    # ◄ dựng 3 dòng chi tiết
            f"Tác vụ: {task.path}{task.name}  |  trạng thái: {task.state}  |  chạy bằng: {task.run_as}\n"
            f"Lần chạy gần nhất: {monitor.format_moment(task.last_run) or '(chưa chạy)'} -> "
            f"{task.result_text}\n"
            f"Lệnh (đã che mật khẩu): {task.command}")    # ◄ task.command đã được che mật khẩu trong dịch vụ
```

### Dòng 572–583 — `AutoBackupTab._export`: xuất bảng CSDL

```python
    def _export(self):
        if self._overview is None:    # ◄ chưa nạp thì nhắc bấm Kiểm tra lại
            self.show_info("Xuất tệp", "Chưa có dữ liệu để xuất. Hãy bấm \"Kiểm tra lại\" trước.")
            return
        export_rows(    # ◄ tên tệp mặc định tinh_trang_sao_luu_<ngày giờ>.csv
            self, "tinh_trang_sao_luu",
            ["CSDL", "Recovery", "Trạng thái", "FULL gần nhất", "DIFF gần nhất", "LOG gần nhất",
             "Sao lưu tự động", "Mức độ", "Đánh giá"],
            # ◄ mỗi CSDL một dòng, cột khớp với tiêu đề phía trên
            [(item.name, item.recovery_model, item.state, monitor.format_moment(item.last_full),
              monitor.format_moment(item.last_diff), monitor.format_moment(item.last_log),
              item.automatic_text, SEVERITY_LABELS.get(item.severity, item.severity), item.verdict)
             for item in self._overview.databases])
```

**Tóm tắt luồng chạy (thẻ 1)**
- Thẻ hiện lần đầu -> `on_show()` -> `reload()` -> `collect()` đọc số ngày -> `run_async(fetch)`.
- Luồng nền: `load_backup_overview` (SQL) rồi `load_windows_backup_tasks` (PowerShell, lỗi chỉ ghi log).
- Về luồng giao diện: `render()` điền ô kết luận, ba bảng, chọn bảng mặc định.
- Chọn một dòng -> sự kiện `<<TreeviewSelect>>` -> ô chi tiết.

### Dòng 586–626 — Thẻ 2 `JobHistoryTab`: khởi tạo và thanh công cụ

Banner `# ====` ở dòng 586–588 là dòng ngăn cách; dòng 590 là hằng số của thẻ.

```python
# =====================================================================
# Thẻ 2: Lịch sử job
# =====================================================================

ALL_JOBS = "(Tất cả job)"    # ◄ nhãn lựa chọn mặc định: không lọc theo job


class JobHistoryTab(_MonitorTab):    # ◄ thẻ lịch sử chạy job của SQL Server Agent
    """Lịch sử chạy job của SQL Server Agent (msdb.dbo.sysjobhistory)."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._runs: List[monitor.JobRun] = []    # ◄ danh sách lần chạy đang hiển thị (để xuất CSV)
        self._run_items: Dict[str, monitor.JobRun] = {}    # ◄ mã dòng -> lần chạy

        self.grid_columnconfigure(0, weight=1)    # ◄ cột 0 giãn ngang
        self.grid_rowconfigure(1, weight=1)    # ◄ hàng 1 (bảng) giãn dọc

        bar = self.toolbar()
        ctk.CTkLabel(bar, text="Job:").grid(row=0, column=0, padx=(10, 6), pady=6)
        # ◄ ô chọn job; danh sách tên được nạp sau ở render
        self.cbo_job = ctk.CTkComboBox(bar, values=[ALL_JOBS], width=260, state="readonly",
                                       command=lambda _value: self.reload())
        self.cbo_job.set(ALL_JOBS)    # ◄ mặc định tất cả job
        self.cbo_job.grid(row=0, column=1, pady=6)
        ctk.CTkLabel(bar, text="Số ngày:").grid(row=0, column=2, padx=(14, 6), pady=6)
        self.cbo_days = ctk.CTkComboBox(bar, values=["1", "3", "7", "14", "30", "90"], width=80,    # ◄ ô chọn số ngày gần đây
                                        state="readonly", command=lambda _value: self.reload())
        self.cbo_days.set("7")    # ◄ mặc định 7 ngày
        self.cbo_days.grid(row=0, column=3, pady=6)
        self.only_failed = ctk.BooleanVar(value=False)    # ◄ biến Tk ràng buộc với ô tích
        # ◄ ô tích chỉ lần lỗi/bị hủy; bấm là nạp lại (command=self.reload không đối số)
        ctk.CTkCheckBox(bar, text="Chỉ lần lỗi/bị hủy", variable=self.only_failed,
                        command=self.reload).grid(row=0, column=4, padx=(14, 6), pady=6)
        self.outcomes_only = ctk.BooleanVar(value=True)    # ◄ mặc định chỉ hiện kết quả chung của job, ẩn từng bước
        ctk.CTkCheckBox(bar, text="Chỉ kết quả chung của job (ẩn từng bước)", variable=self.outcomes_only,
                        command=self.reload).grid(row=0, column=5, padx=6, pady=6)
        self.btn_reload = ctk.CTkButton(bar, text="↻ Làm mới", width=110,    # ◄ nút làm mới
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=6, padx=6, pady=6)
        ctk.CTkButton(bar, text="Xuất CSV", width=100, command=self._export)\    # ◄ nút xuất CSV
            .grid(row=0, column=7, padx=6, pady=6)
        self._busy_widgets = [self.btn_reload]    # ◄ khóa nút Làm mới khi đang tải
```

### Dòng 628–649 — `JobHistoryTab`: bảng, trạng thái, ô chi tiết

```python
        box = ctk.CTkFrame(self)
        box.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="nsew")
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.tree, scrollbar = create_table(box, [    # ◄ bảng 6 cột: thời điểm, job, bước, kết quả, thời lượng, thông báo
            ("when", "Thời điểm", 160, "center"),
            ("job", "Job", 240, "w"),
            ("step", "Bước", 200, "w"),
            ("status", "Kết quả", 100, "center"),
            ("duration", "Thời lượng", 100, "center"),
            ("message", "Thông báo", 700, "w"),
        ])
        self.tree.grid(row=0, column=0, padx=(8, 0), pady=8, sticky="nsew")    # ◄ đặt bảng, thanh cuộn bên phải
        scrollbar.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ns")
        configure_severity_tags(self.tree)    # ◄ tô màu theo mức độ
        self.tree.bind("<<TreeviewSelect>>", self._on_selected)    # ◄ chọn dòng thì hiện thông báo đầy đủ

        self.lbl_status = ctk.CTkLabel(self, text="", anchor="w")    # ◄ nhãn trạng thái nằm riêng dưới bảng (hàng 2)
        self.lbl_status.grid(row=2, column=0, padx=14, pady=(0, 2), sticky="ew")
        self.detail = ReadBox(self, height=110, wrap="word")    # ◄ ô chi tiết (hàng 3)
        self.detail.grid(row=3, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Chọn một dòng để xem đầy đủ thông báo của lần chạy.")
```

### Dòng 651–664 — `JobHistoryTab`: `collect` và `fetch`

```python
    def collect(self):    # ◄ đọc bộ lọc (luồng giao diện)
        try:
            days = int(self.cbo_days.get())    # ◄ số ngày, lỗi thì dùng 7
        except ValueError:
            days = 7
        job = self.cbo_job.get().strip()    # ◄ tên job đang chọn
        return {"days": days, "job_name": None if not job or job == ALL_JOBS else job,    # ◄ None = mọi job
                "only_failed": bool(self.only_failed.get()),    # ◄ bool(...) đổi biến Tk thành True/False
                "outcomes_only": bool(self.outcomes_only.get())}

    def fetch(self, params):    # ◄ luồng nền
        # ◄ truy vấn tên job để nạp ô chọn; msdb.dbo.sysjobs là bảng job của Agent
        names = [row[0] for row in self.sql.query("SELECT name FROM msdb.dbo.sysjobs ORDER BY name;")]
        # ◄ tối đa 2000 dòng; **params bung dict thành days=, job_name=, only_failed=, outcomes_only=
        runs = monitor.load_job_history(self.sql, limit=2000, **params)
        return names, runs    # ◄ trả (danh sách tên, danh sách lần chạy)
```

Câu `SELECT name FROM msdb.dbo.sysjobs` chạy không có `query_timeout`, khác với thẻ khôi phục luôn đặt 30 giây. Trên máy chủ nặng nó vẫn chạy ở luồng nền nên không treo giao diện.

### Dòng 666–703 — `JobHistoryTab`: `render`, chọn dòng, xuất CSV

```python
    def render(self, result):
        names, runs = result    # ◄ tách (tên job, lần chạy)
        values = [ALL_JOBS] + list(names)    # ◄ danh sách ô chọn: (Tất cả job) + tên job
        current = self.cbo_job.get()    # ◄ giá trị đang chọn
        self.cbo_job.configure(values=values)    # ◄ nạp danh sách mới
        self.cbo_job.set(current if current in values else ALL_JOBS)    # ◄ giữ lựa chọn cũ nếu vẫn còn, ngược lại về Tất cả

        self._runs = runs    # ◄ lưu để xuất CSV
        self._run_items.clear()
        self.tree.delete(*self.tree.get_children())    # ◄ xóa dòng cũ
        for run in runs:
            tag = monitor.SEVERITY_CRITICAL if run.failed else (    # ◄ lần lỗi: đỏ; status_code 2 (thử lại) : vàng
                monitor.SEVERITY_WARNING if run.status_code == 2 else "")
            step = "(kết quả chung)" if run.step_id == 0 else f"{run.step_id}. {run.step_name}"    # ◄ step_id = 0 là kết quả chung của job
            row_id = self.tree.insert("", "end", tags=(tag,) if tag else (), values=(
                monitor.format_moment(run.started), run.job_name, step, run.status, run.duration,
                " ".join(run.message.split())[:300]))    # ◄ gộp khoảng trắng/xuống dòng rồi cắt 300 ký tự để bảng gọn
            self._run_items[row_id] = run
        failed = sum(1 for run in runs if run.failed)    # ◄ đếm lần lỗi
        if runs:    # ◄ có dữ liệu
            self.set_status(f"{len(runs)} dòng lịch sử, trong đó {failed} lần lỗi/bị hủy.")
        else:
            # ◄ giải thích vì sao có thể rỗng
            self.set_status("Không có lịch sử nào trong khoảng đã chọn (máy chủ không có SQL Server "
                            "Agent, Agent chưa chạy job nào, hoặc lịch sử đã bị dọn).")
        self.detail.set_text("Chọn một dòng để xem đầy đủ thông báo của lần chạy.")

    def _on_selected(self, _event=None):    # ◄ sự kiện chọn dòng
        selection = self.tree.selection()
        run = self._run_items.get(selection[0]) if selection else None
        if run is not None:
            self.detail.set_text(f"{monitor.format_moment(run.started)}  {run.job_name}  "    # ◄ hiện thông báo đầy đủ (không cắt)
                                 f"[{run.status}, {run.duration}]\n{run.message}")

    def _export(self):    # ◄ xuất CSV: tên lich_su_job_<ngày giờ>.csv
        export_rows(self, "lich_su_job",
                    ["Thời điểm", "Job", "Bước", "Tên bước", "Kết quả", "Thời lượng", "Thông báo"],
                    [(monitor.format_moment(run.started), run.job_name, run.step_id, run.step_name,
                      run.status, run.duration, run.message) for run in self._runs])
```

**Tóm tắt luồng chạy (thẻ 2)**
- Thẻ hiện lần đầu -> `reload()` -> `collect()` gom bộ lọc -> `fetch` nạp tên job + lịch sử ở luồng nền.
- `render()` điền lại ô chọn job, bảng và dòng trạng thái.
- Mọi ô chọn/ô tích đều gọi `reload()` ngay khi đổi, nên mỗi lần đổi là một truy vấn mới.

### Dòng 706–725 — Thẻ 3: hằng số của nhật ký SQL Server

Banner `# ====` ở dòng 706–708 là dòng ngăn cách.

```python
# =====================================================================
# Thẻ 3: Nhật ký SQL Server
# =====================================================================

LOG_SOURCES = ("SQL Server", "SQL Server Agent")    # ◄ hai nguồn nhật ký: SQL Server và Agent
# Bộ lọc nhanh: tên -> các chuỗi cần tìm (dòng chứa ÍT NHẤT MỘT chuỗi sẽ được lấy)
LOG_PRESETS: Dict[str, Tuple[str, ...]] = {    # ◄ bộ lọc nhanh: tên -> các chuỗi tìm (có ÍT NHẤT MỘT chuỗi trong dòng)
    "Tất cả": (),    # ◄ rỗng = không lọc
    "Lỗi và cảnh báo": ("Error:", "failed", "corrupt", "terminating", "deadlock"),    # ◄ từ khóa thường gặp của lỗi nghiêm trọng
    "Sao lưu / khôi phục": ("back", "restor"),    # ◄ 'back' khớp backup/background, 'restor' khớp restore/restoring
    "Đăng nhập thất bại": ("Login failed",),    # ◄ đăng nhập thất bại
    "Khởi động / tắt máy chủ": ("Starting up database", "SQL Server is starting", "shutdown",    # ◄ dấu hiệu khởi động / tắt máy chủ
                                "terminating", "Recovery is complete"),
    "DBCC / kiểm tra dữ liệu": ("DBCC",),    # ◄ các thông báo DBCC
    "Bộ nhớ / ổ đĩa / I/O": ("memory", "I/O", "is full", "autogrow"),    # ◄ bộ nhớ, ổ đĩa, I/O, autogrow
}
LOG_PERIODS: Dict[str, Optional[int]] = {    # ◄ khoảng thời gian: tên -> số giờ (None = toàn bộ tệp)
    "Toàn bộ tệp": None, "1 giờ qua": 1, "24 giờ qua": 24, "7 ngày qua": 24 * 7, "30 ngày qua": 24 * 30,
}
CURRENT_LOG = "Hiện tại"    # ◄ nhãn tệp nhật ký hiện tại (chưa lưu trữ)
```

Bộ lọc `Sao lưu / khôi phục` dùng chuỗi con `back`, nên cũng khớp cả các chữ như `background` hay `feedback`; đó là cách lọc thô, không phải lỗi nhưng có thể cho vài dòng thừa.

### Dòng 728–756 — `ErrorLogTab`: khởi tạo và thanh công cụ trên

```python
class ErrorLogTab(_MonitorTab):    # ◄ thẻ đọc error log của SQL Server / Agent
    """Đọc nhật ký lỗi (error log) của SQL Server và của SQL Server Agent."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._entries: List[monitor.LogEntry] = []    # ◄ các dòng nhật ký đang hiển thị
        self._entry_items: Dict[str, monitor.LogEntry] = {}    # ◄ mã dòng -> dòng nhật ký
        # ◄ nhãn hiển thị -> số tệp lưu trữ (0 = hiện tại)
        self._files: Dict[str, int] = {CURRENT_LOG: 0}     # nhãn hiển thị -> số tệp lưu trữ
        # ◄ nguồn mà danh sách tệp đang ứng với; rỗng = cần nạp lại danh sách
        self._files_source = ""                            # Nguồn mà danh sách tệp đang ứng với

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)    # ◄ hàng 2 (bảng) giãn dọc

        bar = self.toolbar()
        ctk.CTkLabel(bar, text="Nguồn:").grid(row=0, column=0, padx=(10, 6), pady=6)
        # ◄ ô chọn nguồn
        self.cbo_source = ctk.CTkComboBox(bar, values=list(LOG_SOURCES), width=170, state="readonly",
                                          command=lambda _value: self.reload())
        self.cbo_source.set(LOG_SOURCES[0])
        self.cbo_source.grid(row=0, column=1, pady=6)
        ctk.CTkLabel(bar, text="Tệp:").grid(row=0, column=2, padx=(14, 6), pady=6)
        self.cbo_file = ctk.CTkComboBox(bar, values=[CURRENT_LOG], width=330, state="readonly",    # ◄ ô chọn tệp lưu trữ
                                        command=lambda _value: self.reload())
        self.cbo_file.set(CURRENT_LOG)
        self.cbo_file.grid(row=0, column=3, pady=6)
        ctk.CTkLabel(bar, text="Thời gian:").grid(row=0, column=4, padx=(14, 6), pady=6)
        # ◄ ô chọn khoảng thời gian
        self.cbo_period = ctk.CTkComboBox(bar, values=list(LOG_PERIODS), width=130, state="readonly",
                                          command=lambda _value: self.reload())
        self.cbo_period.set("Toàn bộ tệp")    # ◄ mặc định toàn bộ tệp
        self.cbo_period.grid(row=0, column=5, pady=6)
```

### Dòng 758–778 — `ErrorLogTab`: thanh công cụ dưới

```python
        bar2 = self.toolbar(row=1)    # ◄ thanh thứ hai ở hàng 1
        ctk.CTkLabel(bar2, text="Lọc nhanh:").grid(row=0, column=0, padx=(10, 6), pady=6)
        # ◄ ô chọn bộ lọc nhanh
        self.cbo_preset = ctk.CTkComboBox(bar2, values=list(LOG_PRESETS), width=210, state="readonly",
                                          command=lambda _value: self.reload())
        self.cbo_preset.set("Tất cả")
        self.cbo_preset.grid(row=0, column=1, pady=6)
        ctk.CTkLabel(bar2, text="Có chứa:").grid(row=0, column=2, padx=(14, 6), pady=6)
        # ◄ ô nhập từ khóa; placeholder_text là chữ mờ gợi ý
        self.ent_search = ctk.CTkEntry(bar2, width=230, placeholder_text="Tên CSDL, mã lỗi, từ khóa...")
        self.ent_search.grid(row=0, column=3, pady=6)
        self.ent_search.bind("<Return>", lambda _event: self.reload(notify=True))    # ◄ Enter trong ô tìm kiếm cũng tải lại (notify=True)
        ctk.CTkLabel(bar2, text="Tối đa:").grid(row=0, column=4, padx=(14, 6), pady=6)
        # ◄ ô chọn số dòng tối đa
        self.cbo_limit = ctk.CTkComboBox(bar2, values=["200", "500", "1000", "2000", "5000"], width=90,
                                         state="readonly", command=lambda _value: self.reload())
        self.cbo_limit.set("500")    # ◄ mặc định 500
        self.cbo_limit.grid(row=0, column=5, pady=6)
        self.btn_reload = ctk.CTkButton(bar2, text="↻ Tải nhật ký", width=120,    # ◄ nút tải nhật ký
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=6, padx=(14, 6), pady=6)
        ctk.CTkButton(bar2, text="Xuất CSV", width=100, command=self._export)\    # ◄ nút xuất CSV
            .grid(row=0, column=7, padx=6, pady=6)
        self._busy_widgets = [self.btn_reload]    # ◄ khóa nút tải khi đang tải
```

### Dòng 780–798 — `ErrorLogTab`: bảng, trạng thái, chi tiết

```python
        box = ctk.CTkFrame(self)
        box.grid(row=2, column=0, padx=12, pady=(0, 6), sticky="nsew")
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.tree, scrollbar = create_table(box, [    # ◄ bảng 3 cột: thời điểm, nguồn, nội dung (cột nội dung rộng 1200 để cuộn ngang)
            ("when", "Thời điểm", 170, "center"),
            ("source", "Nguồn", 110, "w"),
            ("text", "Nội dung", 1200, "w"),
        ])
        self.tree.grid(row=0, column=0, padx=(8, 0), pady=8, sticky="nsew")
        scrollbar.grid(row=0, column=1, padx=(0, 8), pady=8, sticky="ns")
        configure_severity_tags(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self._on_selected)

        self.lbl_status = ctk.CTkLabel(self, text="", anchor="w")    # ◄ dòng trạng thái ở hàng 3
        self.lbl_status.grid(row=3, column=0, padx=14, pady=(0, 2), sticky="ew")
        self.detail = ReadBox(self, height=96, wrap="word")    # ◄ ô chi tiết ở hàng 4
        self.detail.grid(row=4, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Chọn một dòng để xem đầy đủ nội dung.")
```

### Dòng 800–823 — `ErrorLogTab`: `on_connection_changed` và `collect`

```python
    def on_connection_changed(self):    # ◄ kết nối đổi
        super().on_connection_changed()    # ◄ gọi lớp cha: đánh dấu cần nạp lại
        # ◄ xóa nhãn nguồn để lần sau liệt kê lại tệp lưu trữ của máy chủ mới
        self._files_source = ""     # Máy chủ khác thì danh sách tệp lưu trữ cũng khác

    def collect(self):
        source = self.cbo_source.get()    # ◄ nguồn đang chọn
        agent = source == LOG_SOURCES[1]    # ◄ True nếu là nhật ký Agent
        refresh_files = self._files_source != source    # ◄ cần nạp lại danh sách tệp khi nguồn khác với nguồn của danh sách hiện có
        try:
            limit = int(self.cbo_limit.get())    # ◄ số dòng tối đa
        except ValueError:
            limit = 500    # ◄ lỗi thì dùng 500
        hours = LOG_PERIODS.get(self.cbo_period.get())    # ◄ số giờ của khoảng thời gian (None = không giới hạn)
        return {    # ◄ dict tham số cho fetch
            "source": source,
            "agent": agent,
            "refresh_files": refresh_files,
            # Vừa đổi nguồn thì danh sách tệp cũ không còn đúng: đọc tệp hiện tại
            # ◄ vừa đổi nguồn thì đọc tệp hiện tại (0); không thì đọc tệp người dùng chọn
            "archive": 0 if refresh_files else self._files.get(self.cbo_file.get(), 0),
            "any_of": LOG_PRESETS.get(self.cbo_preset.get(), ()),    # ◄ bộ chuỗi lọc nhanh
            "contains": self.ent_search.get().strip(),    # ◄ từ khóa người dùng nhập, bỏ khoảng trắng hai đầu
            "since": dt.datetime.now() - dt.timedelta(hours=hours) if hours else None,    # ◄ mốc thời gian bắt đầu = bây giờ trừ số giờ
            "limit": limit,
        }
```

### Dòng 825–843 — `ErrorLogTab.fetch`: đọc nhật ký ở luồng nền

```python
    def fetch(self, params):
        files = None    # ◄ chưa cần danh sách tệp
        if params["refresh_files"]:    # ◄ cần nạp danh sách tệp
            try:
                files = monitor.list_error_logs(self.sql, agent=params["agent"])    # ◄ liệt kê tệp nhật ký lưu trữ
            except Exception as error:  # pylint: disable=broad-except    # ◄ không liệt kê được cũng không sao
                logger.info("Không liệt kê được tệp nhật ký: %s", error)
                files = []    # ◄ rỗng, render sẽ về danh sách mặc định
        try:
            entries, truncated = monitor.read_error_log(    # ◄ đọc nhật ký qua xp_readerrorlog (trong dịch vụ), trả (dòng, bị cắt bớt?)
                self.sql, agent=params["agent"], archive=params["archive"], any_of=params["any_of"],
                contains=params["contains"], since=params["since"], limit=params["limit"])
        # ◄ lỗi đọc là chuyện thường gặp (Express không có nhật ký Agent, thiếu quyền)
        except Exception as error:  # pylint: disable=broad-except
            # Không đọc được nhật ký là tình huống THƯỜNG GẶP và đã có thông báo riêng trên giao diện
            # (Express không có nhật ký Agent, tài khoản thiếu quyền...) -> trả lỗi về như một kết quả
            # thay vì để nó thành "lỗi phần mềm" kèm traceback trong tệp log.
            logger.info("Không đọc được nhật ký lỗi của máy chủ: %s", error)
            return params, files, error, False    # ◄ trả LỖI như một kết quả để không ghi traceback như lỗi phần mềm
        return params, files, entries, truncated    # ◄ trả bình thường
```

Mẹo thiết kế: `fetch` không ném lỗi mà trả `(params, files, error, False)`; `render` nhận ra bằng `isinstance(entries, BaseException)`. Nhờ vậy `run_async` không ghi log lỗi kèm traceback cho những tình huống bình thường.

### Dòng 845–869 — `ErrorLogTab.render`

```python
    def render(self, result):
        params, files, entries, truncated = result    # ◄ tách kết quả
        if isinstance(entries, BaseException):    # ◄ entries là một ngoại lệ (lỗi đọc)
            self.failed(entries)    # ◄ chuyển sang failed()
            return
        if files is not None:    # ◄ có danh sách tệp mới
            self._files_source = params["source"]    # ◄ ghi nhớ nguồn đã nạp danh sách
            self._files = {item.label: item.number for item in files} or {CURRENT_LOG: 0}    # ◄ nhãn -> số tệp; rỗng thì chỉ có Hiện tại
            labels = list(self._files)
            self.cbo_file.configure(values=labels)
            self.cbo_file.set(labels[0])    # ◄ chọn tệp đầu (hiện tại)

        self._entries = entries    # ◄ lưu để xuất
        self._entry_items.clear()
        self.tree.delete(*self.tree.get_children())
        for entry in entries:
            # ◄ chỉ tô màu nghiêm trọng/cảnh báo, không tô mức thông tin
            tag = entry.level if entry.level in ROW_COLORS and entry.level != monitor.SEVERITY_INFO else ""
            row_id = self.tree.insert("", "end", tags=(tag,) if tag else (), values=(
                # ◄ cắt nội dung 500 ký tự cho bảng
                monitor.format_moment(entry.when), entry.source, " ".join(entry.text.split())[:500]))
            self._entry_items[row_id] = entry
        critical = sum(1 for entry in entries if entry.level == monitor.SEVERITY_CRITICAL)    # ◄ đếm số dòng nghiêm trọng
        warning = sum(1 for entry in entries if entry.level == monitor.SEVERITY_WARNING)
        # ◄ câu nhắc khi danh sách bị cắt bớt
        suffix = "  (đã cắt bớt: tăng \"Tối đa\" hoặc thu hẹp bộ lọc để xem thêm)" if truncated else ""
        # ◄ dòng trạng thái tổng kết
        self.set_status(f"{len(entries)} dòng mới nhất - {critical} nghiêm trọng, {warning} cảnh báo.{suffix}")
        self.detail.set_text("Chọn một dòng để xem đầy đủ nội dung.")
```

### Dòng 871–895 — `ErrorLogTab`: `failed`, chọn dòng, xuất CSV

```python
    def failed(self, error):    # ◄ ghi đè failed để diễn giải các lỗi hay gặp
        text = str(error)
        if "xp_readerrorlog" in text and ("error 2" in text or "cannot find" in text.lower()):    # ◄ xp_readerrorlog báo không tìm thấy tệp
            self.set_status("Máy chủ này không có tệp nhật ký đó (ví dụ SQL Server Express không có "
                            "nhật ký của SQL Server Agent).")
        elif "permission" in text.lower() or "(229)" in text or "(15003)" in text:
            self.set_status("Tài khoản đang kết nối không được đọc nhật ký lỗi (cần quyền sysadmin/"    # ◄ thiếu quyền (mã lỗi 229 hoặc 15003)
                            "securityadmin hoặc được cấp EXECUTE trên xp_readerrorlog).")
        else:
            super().failed(error)    # ◄ lỗi khác: dùng cách mặc định của lớp cha
        self._entries = []    # ◄ dọn danh sách
        self._entry_items.clear()
        self.tree.delete(*self.tree.get_children())    # ◄ xóa bảng

    def _on_selected(self, _event=None):    # ◄ sự kiện chọn dòng
        selection = self.tree.selection()
        entry = self._entry_items.get(selection[0]) if selection else None
        if entry is not None:
            # ◄ hiện nội dung đầy đủ
            self.detail.set_text(f"{monitor.format_moment(entry.when)}  [{entry.source}]\n{entry.text}")

    def _export(self):    # ◄ xuất CSV nhật ký
        export_rows(self, "nhat_ky_sql_server", ["Thời điểm", "Nguồn", "Mức độ", "Nội dung"],
                    [(monitor.format_moment(entry.when), entry.source,
                      SEVERITY_LABELS.get(entry.level, entry.level), entry.text)
                     for entry in self._entries])
```

**Tóm tắt luồng chạy (thẻ 3)**
- `collect()` gom nguồn/tệp/lọc/từ khóa/mốc giờ -> `fetch` (luồng nền) liệt kê tệp khi đổi nguồn rồi đọc nhật ký.
- `render()` điền bảng và đếm số dòng nghiêm trọng/cảnh báo; lỗi đi vào `failed()` với thông báo riêng.
- Xuất CSV đủ 4 cột kể cả mức độ.

### Dòng 898–945 — Thẻ 4 `HealthTab`: khởi tạo, bảng, chi tiết

Banner `# ====` ở dòng 898–900 là dòng ngăn cách.

```python
# =====================================================================
# Thẻ 4: Sức khỏe CSDL
# =====================================================================

class HealthTab(_MonitorTab):    # ◄ thẻ kiểm tra sức khỏe mọi CSDL
    """Kiểm tra sức khỏe mọi CSDL của máy chủ."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._report: Optional[monitor.HealthReport] = None    # ◄ báo cáo gần nhất (None khi chưa tải)
        self._items: Dict[str, monitor.DatabaseHealth] = {}    # ◄ mã dòng -> thông tin sức khỏe một CSDL

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = self.toolbar()
        self.btn_reload = ctk.CTkButton(bar, text="↻ Kiểm tra lại", width=130,    # ◄ nút kiểm tra lại
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=0, padx=(10, 6), pady=6)
        ctk.CTkButton(bar, text="Xuất CSV", width=100, command=self._export)\    # ◄ nút xuất CSV
            .grid(row=0, column=1, padx=6, pady=6)
        self.lbl_status = ctk.CTkLabel(bar, text="", anchor="w")    # ◄ nhãn trạng thái
        self.lbl_status.grid(row=0, column=2, padx=12, pady=6, sticky="ew")
        bar.grid_columnconfigure(2, weight=1)
        self._busy_widgets = [self.btn_reload]

        box = ctk.CTkFrame(self)
        box.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="nsew")
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        self.tree, scrollbar = create_table(box, [    # ◄ bảng 8 cột; các cột số căn phải (e), dòng vấn đề rộng 760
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
        self.tree.bind("<<TreeviewSelect>>", self._on_selected)    # ◄ chọn dòng thì hiện chi tiết

        self.detail = ReadBox(self, height=130, wrap="word")    # ◄ ô chi tiết cao 130
        self.detail.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="ew")
        self.detail.set_text("Kết nối SQL Server rồi bấm \"Kiểm tra lại\".")    # ◄ chữ hướng dẫn
```

### Dòng 947–981 — `HealthTab`: `fetch`, `render`, chi tiết

```python
    def fetch(self, params):    # ◄ luồng nền; không có tham số
        return monitor.load_database_health(self.sql)    # ◄ đọc báo cáo (trạng thái, dung lượng, log, CHECKDB, ổ đĩa...)

    def render(self, result):    # ◄ luồng giao diện
        self._report = result    # ◄ lưu báo cáo để xuất CSV
        self._items.clear()
        self.tree.delete(*self.tree.get_children())
        for item in result.databases:
            used = f"{item.log_used_percent:.0f}%" if item.log_used_percent is not None else "-"    # ◄ % log đã dùng, '-' nếu không có số liệu
            tag = item.severity if item.severity in ROW_COLORS else ""    # ◄ chỉ tô khi mức độ có màu (nghiêm trọng/cảnh báo/thông tin)
            row_id = self.tree.insert("", "end", tags=(tag,) if tag else (), values=(
                # ◄ định dạng :,.1f = dấu phân cách nghìn, 1 chữ số thập phân
                item.name, item.state, item.recovery_model, f"{item.data_mb:,.1f}",
                # ◄ các vấn đề ghép bằng '; ', không có thì Đạt
                f"{item.log_mb:,.1f}", used, item.checkdb_text, "; ".join(item.issues) or "Đạt"))
            self._items[row_id] = item
        self.set_status(f"Đã kiểm tra lúc {monitor.format_moment(result.checked_at)}")    # ◄ dòng trạng thái
        self.detail.set_text("\n".join(result.summary_lines()))    # ◄ ô chi tiết ban đầu = tóm tắt của báo cáo

    def _on_selected(self, _event=None):    # ◄ sự kiện chọn dòng
        selection = self.tree.selection()
        item = self._items.get(selection[0]) if selection else None
        if item is None:
            return
        lines = [    # ◄ ba dòng chi tiết
            f"{item.name} - {SEVERITY_LABELS.get(item.severity, item.severity)}",
            f"Trạng thái {item.state}, truy cập {item.user_access}, recovery {item.recovery_model}, "
            f"mức tương thích {item.compatibility_level}, PAGE_VERIFY {item.page_verify}, "
            f"chủ sở hữu {item.owner or '?'}, tạo ngày {monitor.format_moment(item.created)}",
            f"Dữ liệu {item.data_mb:,.1f} MB, log {item.log_mb:,.1f} MB"
            + (f" (đã dùng {item.log_used_percent:.1f}%)" if item.log_used_percent is not None else "")
            + f", log đang chờ: {item.log_reuse_wait or '-'}; DBCC CHECKDB gần nhất: {item.checkdb_text}",
        ]
        lines.extend("  ! " + issue for issue in item.issues)    # ◄ mỗi vấn đề một dòng bắt đầu bằng '!'
        if not item.issues:    # ◄ không có vấn đề
            lines.append("  Không phát hiện vấn đề.")
        self.detail.set_text("\n".join(lines))
```

### Dòng 983–994 — `HealthTab._export`

```python
    def _export(self):
        if self._report is None:    # ◄ chưa nạp thì nhắc
            self.show_info("Xuất tệp", "Chưa có dữ liệu để xuất. Hãy bấm \"Kiểm tra lại\" trước.")
            return
        export_rows(    # ◄ xuất suc_khoe_csdl_<ngày giờ>.csv
            self, "suc_khoe_csdl",
            ["CSDL", "Trạng thái", "Recovery", "Dữ liệu (MB)", "Log (MB)", "Log đã dùng (%)",
             "CHECKDB gần nhất", "Mức độ", "Vấn đề"],
            # ◄ số làm tròn 1 chữ số; log đã dùng rỗng nếu không biết
            [(item.name, item.state, item.recovery_model, round(item.data_mb, 1), round(item.log_mb, 1),
              "" if item.log_used_percent is None else round(item.log_used_percent, 1),
              item.checkdb_text, SEVERITY_LABELS.get(item.severity, item.severity),
              "; ".join(item.issues)) for item in self._report.databases])
```

**Tóm tắt luồng chạy (thẻ 4)**
- `reload()` -> `fetch` gọi `load_database_health` ở luồng nền -> `render()` điền bảng và ô tóm tắt.
- Dòng bảng được tô màu theo `item.severity`; chọn một dòng để xem đủ thuộc tính và danh sách vấn đề.

### Dòng 997–1023 — Thẻ 5 `ActivityTab`: khởi tạo

Banner `# ====` ở dòng 997–999 là dòng ngăn cách.

```python
# =====================================================================
# Thẻ 5: Đang chạy
# =====================================================================

class ActivityTab(_MonitorTab):    # ◄ thẻ các yêu cầu đang chạy trên máy chủ
    """Các yêu cầu đang chạy trên máy chủ: tiến độ BACKUP/RESTORE/DBCC, phiên bị chặn."""

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)
        self._items: Dict[str, monitor.ActiveRequest] = {}    # ◄ mã dòng -> yêu cầu
        self._visible = False    # ◄ True khi thẻ đang hiển thị (điều kiện của tự làm mới)
        self._refresh_timer: Optional[str] = None    # ◄ mã hẹn giờ của lần làm mới kế tiếp

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = self.toolbar()
        self.btn_reload = ctk.CTkButton(bar, text="↻ Làm mới", width=110,    # ◄ nút làm mới thủ công
                                        command=lambda: self.reload(notify=True))
        self.btn_reload.grid(row=0, column=0, padx=(10, 6), pady=6)
        self.auto_refresh = ctk.BooleanVar(value=False)    # ◄ mặc định tắt tự làm mới
        # ◄ bấm ô tích gọi _schedule_refresh để bật/tắt bộ hẹn giờ
        ctk.CTkCheckBox(bar, text="Tự làm mới mỗi 5 giây", variable=self.auto_refresh,
                        command=self._schedule_refresh).grid(row=0, column=1, padx=10, pady=6)
        self.lbl_status = ctk.CTkLabel(bar, text="", anchor="w")    # ◄ nhãn trạng thái
        self.lbl_status.grid(row=0, column=2, padx=12, pady=6, sticky="ew")
        bar.grid_columnconfigure(2, weight=1)
        self._busy_widgets = [self.btn_reload]
```

### Dòng 1025–1050 — `ActivityTab`: bảng và chi tiết

```python
        box = ctk.CTkFrame(self)
        box.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="nsew")
        box.grid_rowconfigure(0, weight=1)
        box.grid_columnconfigure(0, weight=1)
        # ◄ bảng 12 cột: phiên, trạng thái, lệnh, CSDL, tiến độ, đã chạy/còn lại, bị chặn bởi, đang chờ, đăng nhập, máy, chương trình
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
        self.tree.bind("<<TreeviewSelect>>", self._on_selected)    # ◄ chọn dòng thì hiện câu lệnh

        self.detail = ReadBox(self, height=110, wrap="word")    # ◄ ô chi tiết
        self.detail.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="ew")
        # ◄ câu lệnh hiển thị đã che mật khẩu
        self.detail.set_text("Chọn một dòng để xem câu lệnh đang chạy (mật khẩu trong câu lệnh đã được che).")
```

### Dòng 1052–1074 — `ActivityTab`: vòng đời và tự làm mới

```python
    # Tự làm mới chỉ hoạt động khi thẻ đang hiển thị    # ◄ chú thích gốc: tự làm mới chỉ chạy khi thẻ đang hiển thị
    def on_show(self):    # ◄ ghi đè on_show
        self._visible = True    # ◄ đánh dấu đang hiển thị
        super().on_show()    # ◄ nạp dữ liệu nếu cần (lớp cha)
        self._schedule_refresh()    # ◄ bật bộ hẹn giờ nếu ô tích đang bật

    def on_hide(self):    # ◄ ghi đè on_hide
        self._visible = False    # ◄ không còn hiển thị
        self.cancel_later(self._refresh_timer)    # ◄ hủy hẹn giờ (BasePage.cancel_later)
        self._refresh_timer = None

    def _schedule_refresh(self):    # ◄ đặt hẹn giờ cho lần làm mới kế
        self.cancel_later(self._refresh_timer)    # ◄ hủy cái cũ để không có hai bộ hẹn giờ chạy chồng
        self._refresh_timer = None
        if self._visible and self.auto_refresh.get() and self.is_alive:    # ◄ chỉ hẹn khi đang hiển thị, ô tích bật, trang còn sống
            # ◄ later (BasePage): after() tự hủy khi trang bị hủy; sau 5000 ms gọi _auto_reload
            self._refresh_timer = self.later(AUTO_REFRESH_MS, self._auto_reload)

    def _auto_reload(self):    # ◄ được hẹn giờ gọi tới
        self._refresh_timer = None    # ◄ hẹn giờ đã nổ, xóa mã
        if self._visible and self.auto_refresh.get() and self.sql.is_configured:    # ◄ đủ điều kiện và đã kết nối thì tải lại
            self.reload()
        else:
            self._schedule_refresh()    # ◄ chưa đủ điều kiện thì hẹn tiếp
```

`reload()` (xem `_MonitorTab`) không tự đặt hẹn giờ; vòng lặp 5 giây được nối lại ở cuối `render()` và `failed()` bên dưới.

### Dòng 1076–1123 — `ActivityTab`: `fetch`, `render`, `failed`, chọn dòng

```python
    def fetch(self, params):    # ◄ luồng nền
        return monitor.load_active_requests(self.sql)    # ◄ đọc các yêu cầu đang chạy qua DMV

    def render(self, result):    # ◄ luồng giao diện
        selected_session = None    # ◄ phiên đang chọn trước khi làm mới
        selection = self.tree.selection()
        if selection and selection[0] in self._items:    # ◄ có dòng chọn và nó còn trong tra cứu
            selected_session = self._items[selection[0]].session_id    # ◄ ghi nhớ số phiên (session id)

        self._items.clear()    # ◄ xóa tra cứu
        self.tree.delete(*self.tree.get_children())    # ◄ xóa bảng
        for request in result:
            if request.blocking_session_id:    # ◄ phiên đang bị chặn thì vàng
                tag = monitor.SEVERITY_WARNING
            elif request.is_maintenance:    # ◄ lệnh BACKUP/RESTORE/DBCC thì xanh
                tag = monitor.SEVERITY_INFO
            else:
                tag = ""
            progress = f"{request.percent_complete:.1f}%" if request.percent_complete > 0 else ""    # ◄ tiến độ phần trăm, rỗng nếu chưa có
            # ◄ thời gian còn lại ước tính, rỗng nếu chưa có
            remaining = monitor.format_span(request.remaining_seconds) if request.remaining_seconds > 0 else ""
            row_id = self.tree.insert("", "end", tags=(tag,) if tag else (), values=(    # ◄ thêm dòng
                request.session_id, request.status, request.command, request.database, progress,
                monitor.format_span(request.elapsed_seconds), remaining,
                request.blocking_session_id or "", request.wait_type, request.login, request.host,
                request.program))
            self._items[row_id] = request    # ◄ nhớ yêu cầu
            if request.session_id == selected_session:    # ◄ dòng của phiên đã chọn trước đó
                # ◄ chọn lại để người dùng không mất lựa chọn khi tự làm mới
                self.tree.selection_set(row_id)     # Giữ dòng đang chọn qua các lượt tự làm mới

        maintenance = sum(1 for request in result if request.is_maintenance)    # ◄ đếm lệnh bảo trì
        blocked = sum(1 for request in result if request.blocking_session_id)    # ◄ đếm phiên bị chặn
        stamp = dt.datetime.now().strftime("%H:%M:%S")    # ◄ giờ phút giây hiện tại
        self.set_status(f"{stamp}: {len(result)} yêu cầu đang chạy - {maintenance} lệnh sao lưu/khôi phục/"
                        f"kiểm tra, {blocked} phiên đang bị chặn.")
        self._schedule_refresh()    # ◄ nối lại chu kỳ tự làm mới

    def failed(self, error):    # ◄ lỗi tải
        super().failed(error)    # ◄ hiện thông báo lỗi như lớp cha
        self._schedule_refresh()    # ◄ vẫn nối lại chu kỳ

    def _on_selected(self, _event=None):    # ◄ sự kiện chọn dòng
        selection = self.tree.selection()
        request = self._items.get(selection[0]) if selection else None
        if request is not None:
            self.detail.set_text(    # ◄ hiện phiên, lệnh, CSDL, thời điểm bắt đầu, đăng nhập, máy, chương trình, câu lệnh
                f"Phiên {request.session_id} - {request.command} trên {request.database or '?'}; "
                f"bắt đầu {monitor.format_moment(request.started)}; {request.login} @ {request.host} "
                f"({request.program})\n{request.text or '(không đọc được câu lệnh)'}")
```

**Tóm tắt luồng chạy (thẻ 5)**
- `on_show()` -> tải một lần (nếu cần) -> `_schedule_refresh()`.
- Nếu bật ô tích: sau 5 giây `_auto_reload()` -> `reload()` -> `render()` -> `_schedule_refresh()` -> lặp.
- Rời thẻ (hoặc rời mục Giám sát): `on_hide()` hủy hẹn giờ.

**Tóm tắt luồng chạy (cả tệp)**
- Người dùng mở mục Giám sát -> `DatabasePage` tạo `MonitorFrame` -> `__init__` dựng thanh chọn thẻ và hiện thẻ đầu (`AutoBackupTab`).
- Mỗi thẻ được tạo lười ở `_show_tab`; `on_show()` gọi `reload()` nếu `_needs_reload` còn True.
- `reload()`: `collect()` (luồng giao diện) -> `run_async(fetch)` (luồng nền, chỉ đọc SQL) -> `render()` hoặc `failed()` (luồng giao diện); `_load_token` loại kết quả cũ.
- Đổi kết nối -> `MonitorFrame.on_connection_changed()` đánh dấu mọi thẻ cần nạp lại, nạp ngay nếu đang hiển thị.
- Thẻ Đang chạy tự làm mới bằng `later()` mỗi 5 giây chỉ khi thẻ đang hiện; rời thẻ/rời mục thì `on_hide()` hủy hẹn giờ.

**Lưu ý khi sửa tệp này**
- `fetch` chạy ở luồng nền: không được gọi `.get()`, `.configure()` hay chạm widget trong đó. Việc đọc widget phải đặt ở `collect`.
- Thêm thẻ mới: tạo lớp kế thừa `_MonitorTab` (cài `fetch` và `render`), rồi thêm vào `_tab_classes` ở `MonitorFrame.__init__`; thứ tự khai báo là thứ tự nút.
- Bảng mới nhớ gọi `configure_severity_tags(tree)` nếu muốn tô màu, và luôn xóa tra cứu (`_items.clear()`) cùng lúc xóa dòng để mã dòng không trỏ vào dữ liệu cũ.
- Đổi tiêu đề cột ở `create_table` phải đổi theo cả các dòng `insert(... values=(...))` và hàm `_export` tương ứng, vì chúng ghép theo thứ tự.
