# Hạ tầng giao diện (BasePage, bảng, DPI, khay hệ thống, màn chờ)

Nhóm tệp này là "nền móng" mà mọi trang giao diện đứng lên trên: lớp cha `BasePage` (chạy việc nặng ở luồng nền, hẹn giờ, màn hình chờ, dọn dẹp), các widget dùng chung (hộp nhật ký, bảng `ttk.Treeview`), cách nạp ảnh tiết kiệm bộ nhớ, giao diện chung của bảng, phần xử lý co giãn theo DPI của Windows, lớp cha `AppToplevel` của các cửa sổ phụ (hộp thoại, cửa sổ đăng nhập) và biểu tượng ở khay hệ thống. Các trang cụ thể (Trang chủ, Lập lịch, Cơ sở dữ liệu, Trò chuyện) chỉ gọi lại những công cụ ở đây, nên hiểu nhóm này là hiểu được "luật chơi" của toàn bộ phần giao diện.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/base_page.py`](../../src/gui/base_page.py) | 283 | Lớp cha `BasePage` của mọi trang: chạy nền, cập nhật an toàn, hẹn giờ, màn hình chờ, dọn dẹp |
| [`src/gui/widgets.py`](../../src/gui/widgets.py) | 105 | Hộp nhật ký `LogBox` và hai hàm dựng/nạp bảng `create_table()`, `replace_rows()` |
| [`src/gui/images.py`](../../src/gui/images.py) | 51 | Nạp ảnh cho giao diện: thu nhỏ trước khi giữ trong RAM, dùng lại ảnh đã nạp |
| [`src/gui/theme.py`](../../src/gui/theme.py) | 146 | Màu sắc, phông chữ, chiều cao dòng của bảng ttk; tự đổi theo DPI của màn hình |
| [`src/gui/dpi.py`](../../src/gui/dpi.py) | 395 | Sửa cách CustomTkinter co giãn khi cửa sổ đổi màn hình; ẩn/hiện widget đặt bằng grid |
| [`src/gui/app_toplevel.py`](../../src/gui/app_toplevel.py) | 292 | Lớp cha `AppToplevel` của mọi cửa sổ phụ: giữ cửa sổ ẩn lúc dựng nội dung, `present()` cho hiện một lần, đúng chỗ, đúng icon; hộp hỏi một dòng chữ `AppInputDialog` |

Ba tệp còn lại của nhóm — biểu tượng khay hệ thống `src/gui/tray_icon.py` (133 dòng) và hai tệp của màn hình chờ `src/utils/modal_loading.py` (276 dòng), `src/utils/loading_gif.py` (300 dòng) — được giải thích ở tài liệu nối tiếp [04b_gui_khay_va_man_hinh_cho.md](04b_gui_khay_va_man_hinh_cho.md).

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

### Kiến thức nền cần nắm trước khi đọc

**1. Chỉ luồng giao diện mới được đụng vào widget.** Tk (bộ máy bên dưới Tkinter và CustomTkinter) chỉ có một vòng lặp sự kiện, chạy trên luồng đã tạo ra cửa sổ gốc — trong dự án này là luồng chính, nơi `src/main.py` gọi `App()` rồi `app.mainloop()`. Tài liệu gọi nó là **luồng giao diện**. Mọi thao tác với widget (`configure`, `insert`, `grid`, `after`, `winfo_...`, mở `messagebox`) phải chạy trên luồng này. Gọi từ luồng khác thì "thường chạy được" nhưng không được bảo đảm: có thể treo cứng, báo `RuntimeError: main thread is not in main loop`, hoặc báo `invalid command name` khi widget đã bị hủy.

Ngược lại, luồng giao diện không được làm việc lâu (truy vấn SQL Server, gọi mạng, đọc tệp lớn): trong lúc nó bận, cửa sổ không vẽ lại, không nhận chuột/phím và Windows hiện "Not Responding". Vì vậy mẫu làm việc xuyên suốt dự án là:

```text
luồng giao diện                          luồng nền (daemon)
───────────────                          ──────────────────
bấm nút → run_async(func)  ───────────►  func() chạy, KHÔNG đụng widget
(giao diện vẫn mượt)                           │ xong hoặc lỗi
on_success / on_error / on_done  ◄───────  UiDispatcher.post(...)   (hàng đợi an toàn luồng)
```

`UiDispatcher` (`src/core/ui_dispatcher.py`) là hàng đợi nối hai phía: luồng nào cũng được `post()` một lời gọi vào, còn luồng giao diện cứ 12–80 ms lấy ra chạy. `TaskRunner` (`src/core/background.py`) tạo luồng nền và gửi kết quả về qua hàng đợi đó. `BasePage` bọc cả hai lại thành `run_async()` và `ui()`.

| Đoạn mã | Chạy ở đâu | Được đụng widget? |
|---|---|---|
| Hàm `func` truyền cho `run_async()` | Luồng nền tên `bg-<tên>-<số>` | Không |
| `on_success`, `on_error`, `on_done` của `run_async()` | Luồng giao diện | Có |
| Hàm truyền cho `later()`, `debounce()` | Luồng giao diện | Có |
| Hàm truyền cho `self.ui(...)` | Luồng giao diện (dù gọi từ luồng nào) | Có |
| Hàm do bộ lập lịch, menu khay hệ thống, luồng tự tạo gọi tới | Luồng riêng của chúng | Không — phải đi qua `self.ui(...)` hoặc `UiDispatcher.post(...)` |

**2. Hẹn giờ của Tk (`after`).** `widget.after(ms, func)` nhờ Tk gọi `func` MỘT lần sau `ms` mili giây, trên luồng giao diện, và trả về một mã dạng `"after#123"`; `widget.after_cancel(mã)` hủy lời hẹn. Lời hẹn thuộc về cả ứng dụng chứ không thuộc riêng widget: widget bị hủy rồi thì lời hẹn vẫn tới giờ và chạm vào widget đã chết (`TclError: invalid command name ...`). `BasePage.later()` và `debounce()` sinh ra để ghi sổ mọi lời hẹn và hủy sạch khi trang bị hủy.

**3. Vòng đời của một trang.**

```text
Bấm nút điều hướng  →  App.show_nav(tên)                         (src/main.py)
  ├─ lần đầu mở     :  create_page(...)  →  <Trang>.__init__  →  BasePage.__init__
  ├─ trang đang xem :  grid_forget()  rồi  on_hide()
  └─ trang được mở  :  grid(...)      rồi  on_show()
Đăng xuất / thoát   →  App._clear_session_frames()               (src/main.py)
  └─ từng trang     :  cleanup()  rồi  destroy()    (destroy tự gọi cleanup thêm lần nữa — vô hại)
```

Trang chỉ được tạo khi người dùng mở nó lần đầu, sau đó được giữ lại và chỉ ẩn/hiện. Thu cửa sổ xuống khay hệ thống (`App.hide_window`) chỉ ẩn cửa sổ chứ KHÔNG gọi `on_hide`, nên hẹn giờ của trang đang mở vẫn chạy trong lúc cửa sổ nằm dưới khay.

**4. Vài đặc thù của Tk/CustomTkinter trên Windows mà nhóm tệp này phải xử lý.**

- *Hai họ widget.* Widget CustomTkinter (`CTkButton`, `CTkFrame`...) tự vẽ và tự co giãn theo DPI. Widget `ttk` (`Treeview`, `Scrollbar`) là của Tk gốc, không được CustomTkinter co giãn → `theme.py` phải tự làm.
- *Tỉ lệ co giãn (scaling).* Windows cho mỗi màn hình một tỉ lệ phóng (100%, 125%, 175%...). CustomTkinter lưu kích thước "ở 100%" rồi nhân với tỉ lệ của màn hình đang chứa cửa sổ; cứ 100 ms nó hỏi lại Windows một lần. `dpi.py` sửa cách phản ứng này.
- *Ẩn một widget đặt bằng `grid`.* `grid_forget()` gỡ hẳn (quên vị trí), `grid_remove()` gỡ nhưng nhớ vị trí. Widget CustomTkinter ẩn bằng `grid_remove()` lại tự hiện ra khi đổi DPI, nên dự án dùng `hide_grid_widget()`/`show_grid_widget()` trong `dpi.py`.
- *`TclError`.* Ngoại lệ Tk ném ra khi một lệnh không thực hiện được, hay gặp nhất là khi widget đã bị hủy. Rất nhiều đoạn `try ... except TclError: pass` trong nhóm tệp này mang nghĩa "widget đã chết thì thôi, không sao".

---

## `src/gui/base_page.py`

**Vai trò.** `BasePage` là lớp cha của mọi trang: `HomePage` (`src/gui/home_window.py`), `SchedulePage` (`src/gui/schedule_window.py`), `DatabasePage` (`src/gui/database_window.py`), `ChatPage` (`src/gui/chat_window.py`), `PlaceholderPage` (`src/gui/navigation.py`) và `BackupFrame` (`src/gui/backup_page/base.py` — cha của các khung con trong trang Cơ sở dữ liệu). Nó dựa vào `UiDispatcher`/`TaskRunner` (`src/core/ui_dispatcher.py`, `src/core/background.py`) để chuyển việc giữa các luồng, `apply_ttk_theme()` (`src/gui/theme.py`) cho bảng và `ModalLoadingPopup` (`src/utils/modal_loading.py`) cho màn hình chờ. Bên gọi các "móc" vòng đời là `src/main.py`: `App.show_nav()` gọi `on_show`/`on_hide`, `App._clear_session_frames()` gọi `cleanup` rồi `destroy`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `BasePage.__init__` | 48–64 | Nhận dịch vụ dùng chung, lấy dispatcher, áp giao diện bảng, tạo các sổ theo dõi |
| `is_alive` | 67–70 | Trang còn dùng được hay đã bị dọn/hủy |
| `on_show()`, `on_hide()` | 73–77 | Hai móc rỗng để lớp con ghi đè |
| `cleanup()` | 79–103 | Hủy hẹn giờ, bỏ kết quả tác vụ nền, gỡ màn hình chờ |
| `destroy()` | 105–111 | Dọn dẹp rồi mới hủy widget |
| `ui()` | 114–123 | Chạy một hàm trên luồng giao diện, gọi được từ mọi luồng |
| `run_async()` | 125–179 | Chạy hàm ở luồng nền, nhận kết quả trên luồng giao diện |
| `_report_task_error()` | 181–183 | Hộp thoại báo lỗi mặc định của tác vụ nền |
| `later()`, `cancel_later()` | 186–209 | Hẹn giờ có ghi sổ |
| `debounce()`, `cancel_debounce()` | 211–228 | Gộp các lời gọi dồn dập thành một |
| `loading_anchor()`, `show_loading()`, `hide_loading()` | 231–249 | Màn hình chờ có đếm lượt |
| `show_info()` … `ask_yes_no()` | 252–283 | Hộp thoại thông báo/hỏi gắn với cửa sổ của trang |

### Dòng 1–30 — Docstring đầu tệp: BasePage gom những việc gì, ví dụ một trang mới

```python
"""
BasePage: lớp cơ sở cho mọi trang / khung giao diện của ứng dụng.

Gom về một chỗ những việc trang nào cũng phải làm đúng:
- Chạy tác vụ nặng trong luồng nền và nhận kết quả trên luồng giao diện (`run_async`).
- Cập nhật giao diện từ luồng nền một cách an toàn (`ui`).
- Màn hình chờ có đếm lượt, không bao giờ bị kẹt (`show_loading` / `hide_loading`).
- Hẹn giờ có theo dõi, tự hủy khi trang bị hủy (`later`, `debounce`).
- Dọn dẹp một lần khi đăng xuất/đóng chương trình (`cleanup`).

Ví dụ một trang mới:

    class ReportPage(BasePage):
        def __init__(self, parent, database_service, app_context=None):
            super().__init__(parent, database_service, app_context=app_context)
            self.button = ctk.CTkButton(self, text="Tải dữ liệu", command=self.load)
            self.button.pack()

        def load(self):
            self.button.configure(state="disabled")
            self.run_async(
                self.db.get_information_all_user,          # chạy trong luồng nền
                on_success=self.show_rows,                 # chạy trên luồng giao diện
                on_done=lambda: self.button.configure(state="normal"),
                loading=True,                              # tự hiện/ẩn màn hình chờ
            )

Trang kế thừa trực tiếp customtkinter.CTkFrame với `__init__(self, parent, database_service)`
vẫn dùng được trong thanh điều hướng; BasePage chỉ giúp viết ít mã hơn và ít lỗi hơn.
"""
```

Docstring (chuỗi mô tả đặt đầu tệp) liệt kê năm việc mà `BasePage` làm thay cho mọi trang. Ví dụ `ReportPage` là khuôn mẫu chuẩn khi bấm một nút cần truy vấn CSDL; thứ tự diễn ra lúc chạy:

1. Người dùng bấm nút → `load()` chạy trên luồng giao diện: khóa nút (tránh bấm hai lần), gọi `run_async(...)`.
2. `run_async` hiện màn hình chờ (vì `loading=True`) rồi tạo một luồng nền chạy `self.db.get_information_all_user()`. Hàm `load()` kết thúc ngay, giao diện không bị đứng.
3. Truy vấn xong → luồng nền gửi kết quả về hàng đợi → luồng giao diện ẩn màn hình chờ, gọi `show_rows(kết_quả)`, cuối cùng gọi `on_done` để mở lại nút. `on_done` chạy cả khi truy vấn lỗi, nên nút không bao giờ bị khóa mãi.

Hai dòng cuối nói rõ `BasePage` không bắt buộc: `create_page()` trong `src/gui/navigation.py` tạo được cả trang kế thừa thẳng `CTkFrame`, còn `src/main.py` chỉ gọi `on_show`/`on_hide`/`cleanup` khi trang có khai báo các hàm đó.

### Dòng 31–42 — Import và logger

```python
import logging                                      # ◄ thư viện chuẩn ghi nhật ký; dùng khi dọn dẹp trang gặp lỗi
# ◄ `TclError`: ngoại lệ của Tk (widget/hẹn giờ không còn); `messagebox`: hộp thoại thông báo/hỏi chuẩn của Windows
from tkinter import TclError, messagebox
from typing import Any, Callable, Dict, List, Optional, Set    # ◄ chỉ để ghi chú kiểu dữ liệu, không ảnh hưởng lúc chạy

import customtkinter as ctk                         # ◄ thư viện giao diện; `ctk.CTkFrame` là lớp cha của BasePage

# ◄ `TaskHandle`: "biên lai" của một tác vụ nền (đã xong chưa, bỏ kết quả) — xem src/core/background.py
from core.background import TaskHandle
from core.ui_dispatcher import get_dispatcher       # ◄ lấy bộ điều phối (hàng đợi về luồng giao diện) của cửa sổ gốc
from gui.theme import apply_ttk_theme               # ◄ áp giao diện chung cho bảng ttk.Treeview (src/gui/theme.py)
from utils.modal_loading import ModalLoadingPopup   # ◄ màn hình chờ có ảnh GIF (src/utils/modal_loading.py)

logger = logging.getLogger(__name__)                # ◄ logger tên "gui.base_page", ghi chung tệp log do main.py cấu hình
```

Các dòng `from core...`, `from gui...`, `from utils...` chạy được vì thư mục `src` là gốc import của chương trình (chạy `src/main.py` thì Python tự đưa `src` vào đường dẫn tìm module).

### Dòng 45–64 — Lớp `BasePage` và `__init__`: nhận dịch vụ dùng chung, tạo các sổ theo dõi

```python
class BasePage(ctk.CTkFrame):    # ◄ kế thừa `CTkFrame`: mỗi trang là một khung chữ nhật chứa các widget con
    """Khung giao diện có sẵn công cụ chạy nền, cập nhật an toàn và dọn dẹp."""

    # ◄ dấu `*` buộc `app_context` phải truyền theo tên; `**frame_kwargs` (fg_color, corner_radius...) chuyển tiếp cho CTkFrame
    def __init__(self, parent, database_service=None, *, app_context=None, **frame_kwargs):
        super().__init__(parent, **frame_kwargs)    # ◄ tạo khung thật trong Tk, nằm bên trong `parent`
        self.parent = parent                        # ◄ nhớ widget cha (cửa sổ chính hoặc khung chứa trang)
        # ◄ dịch vụ CSDL dùng chung do `src/main.py` tạo một lần; lớp con gọi `self.db.<hàm>` TRONG LUỒNG NỀN
        self.db = database_service          # services.database_service.MyDatabase dùng chung
        # ◄ gói dịch vụ dùng chung (bộ lập lịch, phiên đăng nhập, trình quản lý tác vụ) — xem src/core/context.py
        self.context = app_context          # core.context.AppContext (có thể None khi chạy thử riêng)
        # ◄ bộ điều phối của cửa sổ gốc: mọi trang trong cùng một cửa sổ dùng chung MỘT đối tượng này
        self.ui_dispatcher = get_dispatcher(self)
        # Bảng (Treeview) của mọi trang dùng chung một giao diện, kể cả khi chạy thử riêng từng trang
        # (hàm chỉ cấu hình một lần cho mỗi cửa sổ gốc)
        apply_ttk_theme(self._root())               # ◄ `_root()` là hàm sẵn có của tkinter, trả về cửa sổ gốc chứa widget này

        self._page_alive = True                     # ◄ cờ "trang còn sống": mọi callback đều xem cờ này trước khi đụng widget
        self._cleaned_up = False                    # ◄ đã dọn dẹp chưa — để `cleanup()` gọi nhiều lần vẫn chỉ làm một lần
        self._after_ids: Set[str] = set()           # ◄ mã các lời hẹn `after` đang chờ, để hủy hết khi trang bị hủy
        self._debounce_ids: Dict[str, str] = {}     # ◄ khóa debounce → mã lời hẹn đang chờ của khóa đó
        self._task_handles: List[TaskHandle] = []   # ◄ biên lai các tác vụ nền chưa xong, để bỏ kết quả khi trang bị hủy
        self._loading_popup: Optional[ModalLoadingPopup] = None    # ◄ màn hình chờ; chỉ tạo khi cần lần đầu
        self._loading_depth = 0                     # ◄ số lượt `show_loading()` chưa có `hide_loading()` tương ứng
```

**Vì sao viết như vậy.**

- Chữ ký `(parent, database_service=None, *, app_context=None)` khớp với cách `create_page()` (`src/gui/navigation.py`) tạo trang: luôn truyền `parent` và `database_service`, chỉ truyền thêm `app_context` nếu `__init__` của trang có khai báo tham số đó.
- `get_dispatcher(self)` phải được gọi trên luồng giao diện. Trang luôn được tạo trên luồng giao diện (từ `App.show_nav`), nên điều kiện này tự đúng.
- "Chạy thử riêng" trong chú thích gốc là khi mở riêng một tệp trang để thử (ví dụ khối `if __name__ == "__main__"` ở cuối `src/gui/schedule_window.py`): lúc đó không có `App`, nên `app_context` là `None` và `BasePage` tự áp giao diện bảng cho cửa sổ thử.
- Lưu ý tên gọi: ở trang, `self.ui` là một PHƯƠNG THỨC (`self.ui(func, ...)`, xem dòng 114); còn `app.ui` và `self.context.ui` là ĐỐI TƯỢNG `UiDispatcher` (gọi `app.ui.post(func)`). Hai thứ làm cùng một việc nhưng cách gọi khác nhau.

### Dòng 66–77 — `is_alive`, `on_show()`, `on_hide()`: trạng thái và hai móc vòng đời

```python
    # ------------------------------------------------------------ trạng thái
    @property                       # ◄ decorator biến hàm thành thuộc tính chỉ đọc: viết `page.is_alive`, không có ngoặc
    def is_alive(self) -> bool:
        """Trang còn dùng được (chưa cleanup/destroy)."""
        return self._page_alive

    # ----------------------------------------------------- vòng đời của trang
    def on_show(self) -> None:      # ◄ móc rỗng: thân hàm chỉ có docstring nên không làm gì; lớp con ghi đè khi cần
        """Được gọi mỗi khi trang được đưa ra hiển thị. Lớp con ghi đè nếu cần."""

    def on_hide(self) -> None:      # ◄ móc rỗng cho chiều ngược lại
        """Được gọi khi người dùng chuyển sang trang khác. Lớp con ghi đè nếu cần."""
```

`on_show`/`on_hide` do bên chứa trang gọi, không phải do Tk:

- `App.show_nav()` trong `src/main.py` gọi qua `_call_page_hook()` — có bọc `try/except`, nên móc của một trang ném lỗi thì chỉ bị ghi log, việc chuyển trang vẫn diễn ra.
- Trang có trang con tự chuyển tiếp: `DatabasePage.on_show()` (`src/gui/database_window.py`) gọi `on_show` của mục đang mở bên trong nó.

`on_show` được gọi MỖI lần trang hiện ra, kể cả lần đầu ngay sau `__init__`. Ví dụ thật: `SchedulePage.on_show()` (`src/gui/schedule_window.py`) đăng ký nghe thay đổi của trình quản lý tác vụ và bật vòng tự làm mới; `on_hide()` gỡ đăng ký và hủy vòng đó để không tốn CPU khi không ai nhìn. Các hàm cần tự kiểm tra "trang còn sống không" thì dùng `if not self.is_alive: return` (như `SchedulePage.refresh()`).

### Dòng 79–103 — `cleanup()`: dừng mọi thứ đang chờ của trang

```python
    def cleanup(self) -> None:
        """
        Dừng mọi hẹn giờ/tác vụ nền của trang. Gọi được nhiều lần.
        Lớp con ghi đè thì phải gọi `super().cleanup()`.
        """
        if self._cleaned_up:                        # ◄ đã dọn rồi thì thôi — nhờ vậy gọi bao nhiêu lần cũng an toàn
            return
        self._cleaned_up = True
        self._page_alive = False                    # ◄ từ đây mọi callback của `ui`, `run_async`, `later` tự bỏ qua

        for after_id in list(self._after_ids):      # ◄ `list(...)` chụp bản sao để duyệt, vì tập gốc sắp bị xóa
            try:
                self.after_cancel(after_id)         # ◄ hủy lời hẹn còn chờ để nó không chạy vào widget đã hủy
            except (TclError, ValueError):          # ◄ lời hẹn không còn hợp lệ (đã chạy, cửa sổ đã hủy): bỏ qua
                pass
        self._after_ids.clear()
        self._debounce_ids.clear()

        for handle in self._task_handles:
            handle.cancel()                         # ◄ đánh dấu "đừng gọi callback nữa"; KHÔNG dừng được mã đang chạy ở luồng nền
        self._task_handles.clear()

        self._loading_depth = 0                     # ◄ xóa bộ đếm lượt chờ...
        if self._loading_popup is not None:
            self._loading_popup.hide()              # ◄ ...và gỡ màn hình chờ đang hiện, kẻo nó khóa thao tác của cả cửa sổ
```

**Vì sao viết như vậy.**

- `cleanup()` chỉ "ngắt các dây còn nối" (hẹn giờ, kết quả tác vụ nền, màn hình chờ), chưa hủy widget. Việc hủy widget là của `destroy()` ngay bên dưới.
- Python không có cách dừng một luồng đang chạy. `handle.cancel()` chỉ khiến kết quả bị bỏ đi; hàm ở luồng nền (ví dụ một truy vấn dài) vẫn chạy tới khi tự xong. Luồng nền là daemon nên không cản chương trình thoát.
- Màn hình chờ nằm trong cửa sổ chính chứ không nằm trong trang (xem `04b_gui_khay_va_man_hinh_cho.md`), nên hủy trang không tự làm nó biến mất — phải gọi `hide()` ở đây.
- Khi đăng xuất, `App._clear_session_frames()` gọi `cleanup()` rồi `destroy()`, mà `destroy()` lại gọi `cleanup()` lần nữa. Phần của `BasePage` đã có cờ `_cleaned_up` chặn; phần riêng mà lớp con viết thêm trong `cleanup()` (ví dụ `SchedulePage.cleanup()` gọi `_stop_listening()`) cũng phải chịu được việc chạy hai lần.

### Dòng 105–111 — `destroy()`: dọn dẹp trước, hủy widget sau

```python
    def destroy(self):              # ◄ ghi đè hàm hủy widget; Tkinter cũng tự gọi hàm này khi widget cha bị hủy
        """Hủy trang: dọn dẹp trước để không còn callback nào chạm vào widget đã hủy."""
        try:
            self.cleanup()
        except Exception:  # pylint: disable=broad-except
            logger.exception("Lỗi khi dọn dẹp trang %s", type(self).__name__)    # ◄ ghi kèm traceback rồi vẫn hủy tiếp
        super().destroy()           # ◄ hủy khung này và mọi widget con trong Tk
```

Khi một widget cha bị hủy, Tkinter lần lượt gọi `destroy()` của từng widget con ở phía Python. Nhờ vậy dù trang bị hủy theo đường nào (đăng xuất, đóng chương trình, hủy khung chứa nó), `cleanup()` luôn được chạy trước khi widget biến mất. `except Exception` rộng là có chủ ý: lỗi trong phần dọn dẹp của một lớp con không được phép làm việc hủy dừng giữa chừng (để lại widget "nửa sống nửa chết").

### Dòng 113–123 — `ui()`: chạy một hàm trên luồng giao diện từ bất kỳ luồng nào

```python
    # ------------------------------------------------- luồng nền <-> giao diện
    def ui(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """
        Chạy `func` trên luồng giao diện. Gọi được từ mọi luồng.
        Lời gọi bị bỏ qua nếu trang đã bị hủy trước khi tới lượt.
        """
        def guarded() -> None:              # ◄ hàm lồng (closure): tự nhớ `func`, `args`, `kwargs` của lần gọi này
            if self._page_alive:            # ◄ kiểm tra LÚC CHẠY chứ không phải lúc xếp hàng: trang có thể bị hủy trong lúc chờ
                func(*args, **kwargs)

        self.ui_dispatcher.run(guarded)     # ◄ đang ở luồng giao diện thì chạy ngay; ở luồng khác thì xếp vào hàng đợi
```

Đây là cách duy nhất để mã ở luồng nền (hoặc luồng của bộ lập lịch) chạm vào giao diện.

#### Ví dụ dùng `ui()` trong dự án (`src/gui/schedule_window.py`)

```python
def _on_task_changed(self, _key: str):
    """Được gọi từ luồng nền khi một tác vụ bắt đầu/kết thúc -> làm mới bảng trên luồng giao diện."""
    self.ui(self.debounce, "refresh", 150, self.refresh)
```

Bộ lập lịch gọi `_on_task_changed` từ luồng của nó. Hàm này không đụng widget mà chỉ nhờ `ui()` chuyển lời gọi `self.debounce("refresh", 150, self.refresh)` về luồng giao diện. Nếu trang đã bị hủy trong lúc lời gọi nằm trong hàng đợi thì `guarded()` thấy `_page_alive` là `False` và lặng lẽ bỏ qua — không có `TclError`. Khi dispatcher đã dừng (cửa sổ gốc bị hủy), lời gọi cũng bị bỏ.

### Dòng 125–140 — `run_async()`: chữ ký và docstring

```python
    # ◄ `func`, `*args`: việc cần chạy nền. Mọi tham số đứng sau `*args` chỉ truyền được theo tên (on_success=..., loading=...)
    def run_async(self, func: Callable[..., Any], *args: Any,
                  on_success: Optional[Callable[[Any], None]] = None,
                  on_error: Optional[Callable[[BaseException], None]] = None,
                  on_done: Optional[Callable[[], None]] = None,
                  loading: bool = False, name: Optional[str] = None, log_errors: bool = True) -> TaskHandle:
        """
        Chạy `func(*args)` trong luồng nền; các callback chạy trên luồng giao diện.

        - on_success(result) / on_error(exc) / on_done(): xem core.background.TaskRunner.submit.
        - loading=True: tự hiện màn hình chờ và ẩn khi xong (kể cả khi lỗi). Màn hình chờ được ẩn
          TRƯỚC khi gọi callback, nên callback có thể mở hộp thoại thông báo ngay.
        - Không truyền on_error: lỗi được báo cho người dùng bằng hộp thoại mặc định.
        - log_errors=False: không tự ghi nhật ký kèm traceback (nơi gọi tự ghi trong on_error). Dùng khi lỗi là
          chuyện dự kiến được và lặp lại, ví dụ tự kết nối lại tới một máy chủ đang tắt.
        Mọi callback bị bỏ qua nếu trang đã bị hủy.
        """
```

| Tham số | Ý nghĩa |
|---|---|
| `func`, `*args` | Hàm chạy ở LUỒNG NỀN và các đối số vị trí của nó. Cần đối số theo tên thì bọc bằng `lambda` |
| `on_success(result)` | Chạy trên luồng giao diện khi `func` trả về bình thường; nhận giá trị trả về |
| `on_error(exc)` | Chạy trên luồng giao diện khi `func` ném ngoại lệ. Không truyền thì hiện hộp thoại "Thao tác thất bại" |
| `on_done()` | Chạy sau cùng trong cả hai trường hợp — nơi mở lại nút, tắt thanh tiến trình |
| `loading` | `True`: tự hiện màn hình chờ, tự ẩn khi xong |
| `name` | Tên tác vụ, xuất hiện trong tên luồng (`bg-<name>-<số>`) và trong log. Bỏ trống thì lấy tên hàm |
| `log_errors` | `False`: `TaskRunner` không tự ghi log lỗi (nơi gọi tự xử lý trong `on_error`) |

Giá trị trả về là `TaskHandle` (`src/core/background.py`): có `done` (luồng nền đã chạy xong chưa), `cancelled`, `result`, `error`, `wait()` và `cancel()`.

Quy tắc quan trọng nhất: **`func` không được đụng widget**. Giá trị nào cần lấy từ ô nhập thì đọc TRƯỚC khi gọi `run_async` (đang ở luồng giao diện) rồi truyền vào như đối số.

#### Ví dụ gọi `run_async()` trong dự án (`src/gui/backup_page/connection_frame.py`)

```python
info = SqlConnectionInfo(driver=driver, server=server, auth_mode=mode, username=user, password=pwd)
self.btn_connect.configure(state="disabled")
self.run_async(
    self.sql.test, info,                                   # chạy ở luồng nền: thử kết nối
    on_success=lambda _result: self._on_connected(info),   # luồng giao diện
    on_error=self._on_connect_failed,                      # luồng giao diện
    on_done=lambda: self.btn_connect.configure(state="normal"),
    loading=True,
    name="SqlConnect",
)
```

`info` được gom từ các ô nhập ngay trên luồng giao diện; luồng nền chỉ nhận đối tượng `info` đã đóng gói sẵn.

### Dòng 141–179 — `run_async()`: bọc callback, gửi tác vụ, ghi sổ

```python
        state = {"loading": bool(loading)}      # ◄ ô nhớ chung của các hàm lồng bên dưới: "tác vụ này còn nợ một lượt ẩn màn chờ"
        if loading:
            self.show_loading()                 # ◄ hiện màn hình chờ ngay bây giờ, trước khi luồng nền bắt đầu

        def end_loading() -> None:              # ◄ trả lượt chờ đúng MỘT lần, dù được gọi từ cả ba hàm bên dưới
            if state["loading"]:
                state["loading"] = False
                self.hide_loading()

        def succeeded(result: Any) -> None:     # ◄ bọc `on_success`: ẩn màn chờ TRƯỚC rồi mới gọi hàm của trang
            end_loading()
            if on_success is not None:
                on_success(result)

        def failed(error: BaseException) -> None:
            end_loading()
            (on_error or self._report_task_error)(error)    # ◄ trang không truyền `on_error` thì dùng hộp thoại báo lỗi mặc định

        def finished() -> None:                 # ◄ bọc `on_done`: luôn chạy sau cùng, cả khi thành công lẫn khi lỗi
            end_loading()
            if on_done is not None:
                on_done()

        try:
            # ◄ `tasks` là TaskRunner gắn với dispatcher; `submit` tạo một luồng nền daemon chạy `func(*args)`
            handle = self.ui_dispatcher.tasks.submit(
                func, *args,
                on_success=succeeded,
                on_error=failed,
                on_done=finished,
                guard=lambda: self._page_alive,     # ◄ "người gác": trả False (trang đã hủy) thì không callback nào được gọi
                name=name or getattr(func, "__name__", None),    # ◄ không đặt tên thì lấy tên hàm (lambda sẽ là "<lambda>")
                log_errors=log_errors,
            )
        except BaseException:                   # ◄ không tạo nổi luồng (hết tài nguyên): trả lượt chờ rồi ném lỗi tiếp cho nơi gọi
            end_loading()
            raise
        # ◄ nhân tiện bỏ khỏi sổ những tác vụ mà luồng nền đã chạy xong, để danh sách không dài mãi
        self._task_handles = [item for item in self._task_handles if not item.done]
        self._task_handles.append(handle)       # ◄ ghi sổ tác vụ mới để `cleanup()` bỏ được kết quả của nó
        return handle
```

Trình tự khi `func` chạy xong (tất cả diễn ra trên luồng giao diện, trong hàm `deliver` của `TaskRunner`):

1. Hỏi "người gác": `handle.cancelled` hoặc `guard()` trả `False` → dừng, không gọi gì nữa.
2. `func` thành công → `succeeded(result)`; `func` ném lỗi → `failed(error)`. Cả hai đều gọi `end_loading()` trước tiên.
3. `finished()` chạy sau cùng — nhưng `TaskRunner` hỏi lại người gác một lần nữa: nếu `on_success` vừa hủy chính trang đó (ví dụ lưu xong thì đóng) thì `on_done` bị bỏ qua, tránh đụng widget đã chết.

**Vì sao viết như vậy.**

- `state` là một `dict` chứ không phải biến thường, vì hàm lồng muốn GÁN lại biến của hàm ngoài thì phải khai báo `nonlocal`; sửa nội dung một `dict` thì không cần.
- `end_loading()` có mặt ở cả ba hàm bọc để màn hình chờ được gỡ ở callback ĐẦU TIÊN chạy tới. Màn hình chờ khóa chuột/phím của cả ứng dụng; gỡ nó trước khi gọi `on_success`/`on_error` thì hộp thoại mà các hàm đó mở ra mới bấm được.
- Nếu trang đã bị hủy thì cả ba hàm bọc đều không chạy, nhưng không sao: `cleanup()` đã tự đặt `_loading_depth = 0` và gỡ màn hình chờ.
- Một tác vụ có thể đã "xong ở luồng nền" (`done`) nhưng lời gọi trả kết quả còn nằm trong hàng đợi. Nó có thể bị loại khỏi `_task_handles` ở dòng 177, song vẫn an toàn vì còn người gác `_page_alive`.

### Dòng 181–183 — `_report_task_error()`: báo lỗi mặc định

```python
    def _report_task_error(self, error: BaseException) -> None:
        """Xử lý lỗi mặc định của tác vụ nền (đã được ghi log ở luồng nền)."""
        self.show_error("Lỗi", f"Thao tác thất bại:\n{error}")    # ◄ đưa nguyên văn lời của ngoại lệ cho người dùng
```

Traceback đầy đủ đã được `TaskRunner` ghi vào log ở luồng nền (trừ khi `log_errors=False`); hộp thoại chỉ hiện câu thông báo ngắn. Trang muốn lời báo dễ hiểu hơn thì truyền `on_error` riêng.

### Dòng 185–199 — `later()`: hẹn giờ có ghi sổ

```python
    # ----------------------------------------------------------- hẹn giờ
    def later(self, delay_ms: int, func: Callable[..., Any], *args: Any) -> Optional[str]:
        """Như `after()` nhưng tự hủy khi trang bị hủy. Trả về mã hẹn giờ (None nếu trang đã hủy)."""
        if not self._page_alive:                # ◄ trang đã dọn/hủy: không nhận lời hẹn mới
            return None
        holder: Dict[str, str] = {}             # ◄ "hộp" để hàm `run` bên dưới biết mã của chính lời hẹn đang gọi nó

        def run() -> None:
            self._after_ids.discard(holder.get("id", ""))    # ◄ tới giờ rồi: gạch mã khỏi sổ (`discard` không báo lỗi nếu không có)
            if self._page_alive:                # ◄ lớp bảo vệ thứ hai, phòng khi lời hẹn lọt qua bước hủy
                func(*args)

        holder["id"] = self.after(delay_ms, run)    # ◄ đặt lời hẹn thật với Tk, nhận lại mã dạng "after#123"
        self._after_ids.add(holder["id"])       # ◄ ghi sổ để `cleanup()` hủy được
        return holder["id"]
```

`run` cần biết mã lời hẹn để gạch khỏi sổ, nhưng mã chỉ có SAU khi gọi `self.after(delay_ms, run)` — lúc đó `run` đã phải tồn tại rồi. `holder` giải bài toán "con gà quả trứng" này: `run` giữ tham chiếu tới cái hộp, còn nội dung hộp được điền sau.

`delay_ms` phải là số nguyên: Tk từ chối số thực (`after(120.0, ...)` báo `bad argument "120.0"`). Vì thế `src/gui/chat_window.py` viết `self.later(int(delay * 1000), self.connect)`.

### Dòng 201–209 — `cancel_later()`: hủy một lời hẹn

```python
    def cancel_later(self, after_id: Optional[str]) -> None:
        """Hủy hẹn giờ đã tạo bằng `later()`."""
        if not after_id:                        # ◄ nhận cả None/chuỗi rỗng để nơi gọi khỏi phải tự kiểm tra
            return
        self._after_ids.discard(after_id)
        try:
            self.after_cancel(after_id)         # ◄ báo Tk hủy; lời hẹn đã chạy xong thì lệnh này không có tác dụng gì
        except (TclError, ValueError):          # ◄ cửa sổ đã bị hủy, hoặc mã không hợp lệ
            pass
```

Mẫu dùng thường gặp (`src/gui/backup_page/monitor_frame.py`): giữ mã trong một thuộc tính, hủy cái cũ trước khi đặt cái mới để không bao giờ có hai vòng tự làm mới chạy song song.

#### Ví dụ vòng tự làm mới bằng `later()` (`src/gui/backup_page/monitor_frame.py`)

```python
def _schedule_refresh(self):
    self.cancel_later(self._refresh_timer)
    self._refresh_timer = None
    if self._visible and self.auto_refresh.get() and self.is_alive:
        self._refresh_timer = self.later(AUTO_REFRESH_MS, self._auto_reload)
```

### Dòng 211–228 — `debounce()` và `cancel_debounce()`: gộp các lời gọi dồn dập

```python
    def debounce(self, key: str, delay_ms: int, func: Callable[..., Any], *args: Any) -> None:
        """
        Chỉ chạy `func` sau khi không còn lời gọi nào cùng `key` trong `delay_ms`.
        Dùng cho các sự kiện dồn dập như <Configure> khi kéo giãn cửa sổ.
        """
        self.cancel_later(self._debounce_ids.pop(key, None))    # ◄ lời hẹn cũ cùng `key` (nếu còn) bị hủy: đồng hồ đếm lại từ đầu

        def run() -> None:
            self._debounce_ids.pop(key, None)   # ◄ xóa khóa TRƯỚC khi chạy, để bên trong `func` có thể debounce lại chính khóa này
            func(*args)

        after_id = self.later(delay_ms, run)    # ◄ đặt qua `later()` nên lời hẹn cũng được ghi sổ và tự hủy theo trang
        if after_id is not None:                # ◄ None nghĩa là trang đã hủy: không có gì để nhớ
            self._debounce_ids[key] = after_id

    def cancel_debounce(self, key: str) -> None:
        """Hủy lời gọi đang chờ của `debounce(key, ...)` (nếu có)."""
        self.cancel_later(self._debounce_ids.pop(key, None))
```

"Debounce" (chống dội) nghĩa là: nhiều lời gọi sát nhau chỉ sinh ra MỘT lần chạy, sau khi mọi thứ đã yên.

#### Minh họa: bốn lời gọi `debounce("redraw", 120, f)` cách nhau 30 ms

```text
   0 ms : hẹn chạy lúc 120 ms
  30 ms : hủy lời hẹn cũ, hẹn lại lúc 150 ms
  60 ms : hủy lời hẹn cũ, hẹn lại lúc 180 ms
  90 ms : hủy lời hẹn cũ, hẹn lại lúc 210 ms
 210 ms : f() chạy đúng MỘT lần
```

Ba kiểu dùng có thật trong dự án:

- **Gộp sự kiện dồn dập.** `src/gui/backup_page/dashboard_frame.py` gọi `self.debounce("redraw", _REDRAW_DELAY_MS, self._redraw_charts)` trong sự kiện `<Configure>` (Tk bắn sự kiện này hàng chục lần mỗi giây khi người dùng kéo giãn cửa sổ) — biểu đồ chỉ vẽ lại một lần khi người dùng dừng tay.
- **Đồng hồ lặp không bao giờ nhân đôi.** `SchedulePage._schedule_tick()` gọi `self.debounce("tick", REFRESH_INTERVAL_MS, self._tick)`, và `_tick()` làm mới bảng rồi lại gọi `_schedule_tick()`. Vì cùng một khóa `"tick"`, gọi `on_show()` bao nhiêu lần cũng chỉ có một vòng lặp; `on_hide()` dừng vòng bằng `cancel_debounce("tick")`.
- **Tự xóa sau một lúc.** `ChatPage._flash()` (`src/gui/chat_window.py`) hiện một dòng thông báo rồi `self.debounce("chat_flash", 3000, clear)`; thông báo mới tới trong lúc chờ sẽ dời giờ xóa.

Mỗi `key` là một "kênh" riêng: hai khóa khác nhau không ảnh hưởng nhau.

### Dòng 230–249 — Màn hình chờ có đếm lượt: `loading_anchor()`, `show_loading()`, `hide_loading()`

```python
    # ------------------------------------------------------- màn hình chờ
    def loading_anchor(self):
        """Widget mà màn hình chờ sẽ nằm giữa. Mặc định là cả cửa sổ."""
        return self.winfo_toplevel()            # ◄ cửa sổ chứa trang; lớp con ghi đè để đặt khung chờ vào giữa vùng khác

    def show_loading(self) -> None:
        """Hiện màn hình chờ. Có đếm lượt: gọi bao nhiêu lần show thì cần bấy nhiêu lần hide."""
        if not self._page_alive:
            return
        self._loading_depth += 1                # ◄ thêm một "lượt đang chờ"
        if self._loading_depth == 1:            # ◄ chỉ lượt ĐẦU TIÊN mới thật sự dựng khung chờ
            if self._loading_popup is None:
                self._loading_popup = ModalLoadingPopup(self.loading_anchor())    # ◄ tạo một lần, các lần sau dùng lại
            self._loading_popup.show()

    def hide_loading(self, force: bool = False) -> None:
        """Ẩn màn hình chờ khi lượt cuối cùng kết thúc (force=True: ẩn ngay)."""
        self._loading_depth = 0 if force else max(0, self._loading_depth - 1)    # ◄ bớt một lượt; `max(0, ...)` giữ cho không âm
        if self._loading_depth == 0 and self._loading_popup is not None:
            self._loading_popup.hide()          # ◄ hết lượt chờ: gỡ khung chờ, mở khóa thao tác
```

**Vì sao phải đếm lượt.** Giả sử một trang chạy hai tác vụ `loading=True` chồng nhau:

| Thời điểm | Sự kiện | `_loading_depth` | Khung chờ |
|---|---|---|---|
| t0 | tác vụ A bắt đầu → `show_loading()` | 1 | hiện |
| t1 | tác vụ B bắt đầu → `show_loading()` | 2 | vẫn hiện (không dựng thêm) |
| t2 | A xong → `hide_loading()` | 1 | vẫn hiện, vì B chưa xong |
| t3 | B xong → `hide_loading()` | 0 | ẩn |

Không đếm lượt thì ở t2 khung chờ đã biến mất trong khi B còn chạy. `hide_loading(force=True)` là "cầu dao tổng": đưa bộ đếm về 0 và ẩn ngay.

`loading_anchor()` tách riêng để lớp con chọn chỗ đặt: `BackupFrame.loading_anchor()` (`src/gui/backup_page/base.py`) trả về `self.parent` để khung chờ nằm giữa vùng nội dung thay vì giữa cả cửa sổ. Cả ba hàm này đều tạo/đụng widget nên chỉ gọi trên luồng giao diện.

### Dòng 251–283 — Hộp thoại thông báo và hộp thoại hỏi

```python
    # -------------------------------------------------------- hộp thoại
    def _dialog_parent(self):
        try:
            return self.winfo_toplevel()        # ◄ cửa sổ chứa trang: hộp thoại sẽ nằm giữa và "thuộc về" cửa sổ này
        except TclError:
            return None                         # ◄ widget đã mất ở phía Tk: để messagebox tự chọn cửa sổ mặc định

    def show_info(self, title: str, message: str) -> None:
        """Hộp thoại thông báo (bỏ qua nếu trang đã hủy)."""
        if self._page_alive:
            messagebox.showinfo(title, message, parent=self._dialog_parent())    # ◄ mã dừng tại đây tới khi người dùng bấm OK

    def show_warning(self, title: str, message: str) -> None:
        """Hộp thoại cảnh báo (bỏ qua nếu trang đã hủy)."""
        if self._page_alive:
            messagebox.showwarning(title, message, parent=self._dialog_parent())

    def show_error(self, title: str, message: str) -> None:
        """Hộp thoại báo lỗi (bỏ qua nếu trang đã hủy)."""
        if self._page_alive:
            messagebox.showerror(title, message, parent=self._dialog_parent())

    def ask_ok_cancel(self, title: str, message: str) -> bool:
        """Hỏi OK/Cancel. Trả False nếu trang đã hủy."""
        if not self._page_alive:
            return False                        # ◄ trang đã hủy thì coi như người dùng từ chối
        return bool(messagebox.askokcancel(title, message, parent=self._dialog_parent()))    # ◄ True khi bấm OK

    def ask_yes_no(self, title: str, message: str) -> bool:
        """Hỏi Yes/No. Trả False nếu trang đã hủy."""
        if not self._page_alive:
            return False
        return bool(messagebox.askyesno(title, message, parent=self._dialog_parent()))    # ◄ True khi bấm Yes
```

- Truyền `parent=` để hộp thoại luôn nổi trên đúng cửa sổ của ứng dụng (không có `parent`, hộp thoại có thể mở ở màn hình khác hoặc nằm sau cửa sổ).
- Năm hàm này CHẶN: dòng mã kế tiếp chỉ chạy sau khi người dùng đóng hộp thoại. Chúng chỉ được gọi trên luồng giao diện; từ luồng nền hãy viết `self.ui(self.show_info, "Tiêu đề", "Nội dung")`.
- Trong lúc hộp thoại mở, các lời hẹn `after` khác vẫn có thể chạy. Vì vậy sau một câu hỏi `ask_*`, trạng thái của trang có thể đã khác lúc hỏi; đoạn mã quan trọng nên kiểm tra lại `self.is_alive`.
- Kiểm tra `_page_alive` trước khi mở giúp một tác vụ nền về muộn (sau khi đăng xuất) không bật hộp thoại "mồ côi".

**Tóm tắt luồng chạy**

- `App.show_nav()` → `create_page()` → `<Trang>.__init__` → `BasePage.__init__`: lấy dispatcher của cửa sổ, áp giao diện bảng, tạo các sổ theo dõi rỗng.
- Trang hiện ra → `on_show()`. Người dùng bấm nút → `run_async(func, ...)`: (nếu `loading=True`) hiện màn hình chờ → `TaskRunner.submit()` tạo luồng nền → `func` chạy, giao diện vẫn mượt.
- `func` xong → luồng nền `post` kết quả vào hàng đợi → luồng giao diện: hỏi người gác `_page_alive` → ẩn màn hình chờ → `on_success` hoặc `on_error` → `on_done`.
- Trong lúc sống, trang đặt hẹn giờ bằng `later()`/`debounce()`; mọi mã lời hẹn nằm trong `_after_ids`.
- Chuyển sang trang khác → `on_hide()` (trang vẫn sống, chỉ bị gỡ khỏi lưới).
- Đăng xuất/thoát → `cleanup()`: tắt cờ sống, hủy mọi lời hẹn, bỏ kết quả tác vụ nền, gỡ màn hình chờ → `destroy()` hủy widget.

**Lưu ý khi sửa tệp này**

- Callback nào thêm mới vào `BasePage` cũng phải kiểm tra `_page_alive` trước khi đụng widget; bỏ bước này là quay lại lỗi `invalid command name` sau khi đăng xuất.
- Trong trang đừng gọi thẳng `self.after(...)`; hãy dùng `later()`/`debounce()` để lời hẹn được ghi sổ và tự hủy. `delay_ms` phải là số nguyên.
- Tự gọi `handle.cancel()` cho một tác vụ `loading=True` thì không callback nào chạy, tức `end_loading()` cũng không chạy → màn hình chờ đứng mãi và khóa thao tác. Muốn bỏ kết quả sớm thì gọi kèm `self.hide_loading()`. (Hiện chưa nơi nào trong dự án làm vậy.)
- `show_loading()`, `hide_loading()`, `later()`, `debounce()`, `show_*()`, `ask_*()` đều đụng widget → chỉ gọi trên luồng giao diện; từ luồng nền phải đi qua `self.ui(...)`.

---

## `src/gui/widgets.py`

**Vai trò.** Ba công cụ nhỏ dùng lại ở nhiều trang: `LogBox` (hộp văn bản chỉ đọc để ghi trạng thái/nhật ký, ghi được từ mọi luồng), `create_table()` (dựng bảng `ttk.Treeview` kèm thanh cuộn dọc) và `replace_rows()` (thay toàn bộ dòng của bảng). Nơi gọi: `HomePage.create_treeview_table()` (`src/gui/home_window.py`), `SchedulePage._build_table()` (`src/gui/schedule_window.py`) và hầu hết các khung trong `src/gui/backup_page/` (kết nối, nhật ký, phục hồi, quản trị, giám sát, bảng điều khiển, lập lịch backup). Tệp dựa vào `get_dispatcher()` (`src/core/ui_dispatcher.py`) và `register_scaled_table()` (`src/gui/theme.py`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `LogBox.__init__` | 21–25 | Tạo ô văn bản, nhớ giới hạn số dòng, khóa ô ở chế độ chỉ đọc |
| `write()`, `clear()`, `set_text()` | 27–41 | Ba hàm công khai, gọi được từ mọi luồng |
| `_append()` | 44–56 | Thêm văn bản vào cuối, cắt dòng cũ, cuộn xuống |
| `_replace()` | 58–72 | Thay toàn bộ nội dung, tùy chọn đổi màu chữ |
| `create_table()` | 75–95 | Dựng `ttk.Treeview` + `ttk.Scrollbar`, đăng ký co giãn cột theo DPI |
| `replace_rows()` | 98–105 | Xóa hết dòng cũ rồi chèn dòng mới |

### Dòng 1–10 — Docstring và import

```python
"""
Các widget nhỏ dùng chung giữa các trang.
"""
from tkinter import TclError, ttk               # ◄ `ttk`: bộ widget "có chủ đề" của Tk, trong đó có bảng Treeview và thanh cuộn
from typing import Optional, Sequence, Tuple

import customtkinter as ctk

from core.ui_dispatcher import get_dispatcher   # ◄ để LogBox tự chuyển lời gọi về luồng giao diện
from gui.theme import register_scaled_table     # ◄ đăng ký bảng để độ rộng cột tự nhân theo DPI (src/gui/theme.py)
```

### Dòng 13–25 — Lớp `LogBox` và `__init__`

```python
class LogBox(ctk.CTkTextbox):                   # ◄ kế thừa ô văn bản nhiều dòng của CustomTkinter
    """
    Hộp văn bản chỉ đọc để hiển thị trạng thái/nhật ký thao tác.

    - `write()` / `clear()` / `set_text()` gọi được từ MỌI luồng (tự chuyển về luồng giao diện).
    - Tự cắt bớt dòng cũ khi vượt `max_lines` để không phình bộ nhớ khi ghi log liên tục.
    """

    def __init__(self, master, *, max_lines: int = 2000, **kwargs):
        super().__init__(master, **kwargs)          # ◄ `kwargs` (height, wrap, text_color...) chuyển thẳng cho CTkTextbox
        self._max_lines = max(10, int(max_lines))   # ◄ số dòng tối đa giữ lại; không cho nhỏ hơn 10
        self._dispatcher = get_dispatcher(self)     # ◄ lấy sẵn dispatcher của cửa sổ (LogBox phải được TẠO trên luồng giao diện)
        self.configure(state="disabled")            # ◄ khóa ô: người dùng không gõ/sửa được, vẫn bôi đen và sao chép được
```

Ô văn bản của Tk ở trạng thái `"disabled"` từ chối mọi thay đổi nội dung — kể cả lệnh `insert`/`delete` do chính chương trình gọi. Đó là lý do `_append()` và `_replace()` bên dưới phải chuyển sang `"normal"` rồi khóa lại.

### Dòng 27–41 — `write()`, `clear()`, `set_text()`: ba hàm gọi được từ mọi luồng

```python
    def write(self, text: str) -> None:
        """Thêm một đoạn văn bản (tự xuống dòng) vào cuối hộp."""
        self._dispatcher.run(self._append, str(text))    # ◄ ở luồng giao diện: chạy ngay; ở luồng nền: xếp hàng chờ luồng giao diện

    def clear(self) -> None:
        """Xóa toàn bộ nội dung."""
        self._dispatcher.run(self._replace, "", None, True)    # ◄ "thay bằng chuỗi rỗng", không đổi màu chữ

    # ◄ `color=None`: giữ màu chữ hiện tại. Dấu `*` buộc `scroll_to_end` phải truyền theo tên
    def set_text(self, text: str, color: Optional[str] = None, *, scroll_to_end: bool = True) -> None:
        """
        Thay toàn bộ nội dung bằng `text` (tùy chọn đổi màu chữ).
        scroll_to_end=False: hiển thị từ dòng ĐẦU - dùng cho khung tóm tắt/chi tiết, nơi người dùng
        đọc từ trên xuống (mặc định cuộn xuống cuối như một khung nhật ký).
        """
        self._dispatcher.run(self._replace, str(text), color, scroll_to_end)
```

Cả ba hàm chỉ làm một việc: nhờ `UiDispatcher.run()` gọi hàm nội bộ tương ứng trên luồng giao diện. `str(text)` đổi mọi thứ (số, đối tượng ngoại lệ...) thành chuỗi ngay tại luồng đang gọi. Nhờ vậy mã chạy trong luồng nền được phép ghi tiến độ trực tiếp, ví dụ `src/gui/backup_page/database_admin_frame.py` viết `log = self.txt.write` rồi gọi `log("...")` ở từng bước của tác vụ nền. `ConnectionFrame.insert_status()` (`src/gui/backup_page/connection_frame.py`) dùng `set_text(text, color)` để hiện một dòng trạng thái có màu.

Nếu cửa sổ gốc đã bị hủy (dispatcher đã dừng), lời gọi từ luồng nền bị bỏ qua trong im lặng — không có ngoại lệ.

### Dòng 43–56 — `_append()`: thêm vào cuối và cắt dòng cũ

```python
    # ------------------------------------------------------------ nội bộ
    def _append(self, text: str) -> None:       # ◄ luôn chạy trên luồng giao diện (do `write()` chuyển tới)
        try:
            if not self.winfo_exists():         # ◄ hộp đã bị hủy trong lúc lời gọi nằm trong hàng đợi: bỏ
                return
            self.configure(state="normal")      # ◄ mở khóa tạm thời để chèn được
            self.insert("end", text.rstrip("\n") + "\n")    # ◄ chèn vào cuối; mỗi lần ghi kết thúc bằng đúng MỘT dấu xuống dòng
            line_count = int(self.index("end-1c").split(".")[0])    # ◄ vị trí cuối có dạng "dòng.cột" → lấy phần số dòng
            if line_count > self._max_lines:
                self.delete("1.0", f"{line_count - self._max_lines + 1}.0")    # ◄ xóa các dòng cũ nhất ở đầu hộp
            self.see("end")                     # ◄ cuộn xuống để dòng mới nhất nằm trong tầm nhìn
            self.configure(state="disabled")    # ◄ khóa lại
        except TclError:
            pass   # Hộp đã bị hủy trong lúc lời gọi còn nằm trong hàng đợi
```

Vị trí trong ô văn bản của Tk viết dạng `"dòng.cột"`: dòng đếm từ 1, cột đếm từ 0. `"1.0"` là ký tự đầu tiên, `"end"` là ngay sau ký tự cuối cùng, `"end-1c"` là lùi lại một ký tự so với `"end"`.

Ví dụ cắt dòng với `max_lines = 2000`: sau khi chèn, `line_count = 2003` → xóa từ `"1.0"` tới `"4.0"` (tức ba dòng cũ nhất) → còn 2000. `line_count` tính cả dòng trống cuối cùng mà Tk luôn giữ, nên thực tế hộp giữ tối đa 1.999 dòng chữ — lệch một dòng, không ảnh hưởng gì.

### Dòng 58–72 — `_replace()`: thay toàn bộ nội dung

```python
    def _replace(self, text: str, color: Optional[str], scroll_to_end: bool = True) -> None:
        try:
            if not self.winfo_exists():
                return
            if color:
                self.configure(state="normal", text_color=color)    # ◄ mở khóa và đổi màu chữ của cả hộp trong một lệnh
            else:
                self.configure(state="normal")
            self.delete("1.0", "end")           # ◄ xóa từ ký tự đầu tới hết
            if text:
                self.insert("end", text.rstrip("\n") + "\n")
                self.see("end" if scroll_to_end else "1.0")    # ◄ cuộn xuống cuối (kiểu nhật ký) hoặc về đầu (kiểu văn bản để đọc)
            self.configure(state="disabled")
        except TclError:
            pass
```

Màu chữ áp cho CẢ hộp, không phải cho từng dòng: `set_text("Đã kết nối", "green")` rồi `write("...")` thì dòng viết thêm cũng màu xanh.

### Dòng 75–95 — `create_table()`: dựng bảng `ttk.Treeview` kèm thanh cuộn

```python
# ◄ `columns`: danh sách bộ bốn (mã cột, tiêu đề, độ rộng ở tỉ lệ 100%, căn lề). `selectmode="browse"`: mỗi lần chỉ chọn một dòng
def create_table(parent, columns: Sequence[Tuple[str, str, int, str]], *, selectmode: str = "browse",
                 height: Optional[int] = None) -> Tuple[ttk.Treeview, ttk.Scrollbar]:
    """
    Tạo bảng ttk.Treeview kèm thanh cuộn dọc (chưa đặt vào layout).

    columns: danh sách (mã cột, tiêu đề, độ rộng, căn lề) - căn lề là "w", "center" hoặc "e".
    Trả về (treeview, scrollbar) để nơi gọi tự grid/pack.
    """
    # ◄ `show="headings"`: chỉ hiện các cột dữ liệu, ẩn cột cây mặc định (#0) vốn dành cho dữ liệu phân cấp
    options = {"columns": [column[0] for column in columns], "show": "headings",
               "selectmode": selectmode}
    if height is not None:
        options["height"] = height              # ◄ số DÒNG muốn hiện (không phải điểm ảnh); bỏ trống thì Tk dùng mặc định
    tree = ttk.Treeview(parent, **options)
    for key, title, width, anchor in columns:
        tree.heading(key, text=title)           # ◄ chữ trên ô tiêu đề của cột
        tree.column(key, width=width, anchor=anchor, stretch=True)    # ◄ `stretch=True`: cột được giãn khi bảng rộng ra
    # Độ rộng cột khai báo ở tỉ lệ 100% và được nhân theo DPI của màn hình (tự cập nhật khi đổi màn hình)
    register_scaled_table(tree, {column[0]: column[2] for column in columns})
    scrollbar = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)    # ◄ kéo thanh cuộn → gọi `tree.yview` để cuộn bảng
    tree.configure(yscrollcommand=scrollbar.set)    # ◄ bảng tự cuộn (lăn chuột, phím) → báo lại để con trượt chạy theo
    return tree, scrollbar
```

- Hàm chỉ TẠO hai widget, không đặt chúng vào bố cục: nơi gọi tự `grid`/`pack` để quyết định vị trí và khoảng đệm.
- Bảng và thanh cuộn nối với nhau hai chiều (hai dòng 93–94); thiếu một chiều thì hoặc kéo thanh cuộn không có tác dụng, hoặc con trượt đứng yên khi lăn chuột.
- Căn lề dùng chữ viết tắt hướng la bàn của Tk: `"w"` (tây) = trái, `"e"` (đông) = phải, `"center"` = giữa.
- Màu nền, phông chữ, chiều cao dòng của bảng không đặt ở đây mà đặt một lần cho cả ứng dụng trong `src/gui/theme.py`.

#### Ví dụ gọi `create_table()` trong dự án (`src/gui/schedule_window.py`)

```python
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
```

Dòng cuối cho thấy cách tô màu theo nhãn: dòng nào được chèn với nhãn `"error"` sẽ có chữ đỏ.

### Dòng 98–105 — `replace_rows()`: thay toàn bộ dòng của bảng

```python
def replace_rows(tree: ttk.Treeview, rows, *, tags=None) -> None:
    """Xóa toàn bộ dòng cũ rồi chèn `rows` (mỗi phần tử là một dãy giá trị) vào bảng."""
    children = tree.get_children()              # ◄ mã (iid) của mọi dòng đang có trong bảng
    if children:
        tree.delete(*children)                  # ◄ xóa tất cả trong một lệnh (nhanh hơn xóa từng dòng)
    for index, values in enumerate(rows):
        row_tags = tags[index] if tags is not None else ()    # ◄ `tags[i]` là bộ nhãn của dòng thứ i (để tô màu theo nhãn)
        tree.insert("", "end", values=tuple(values), tags=row_tags)    # ◄ "" = không có dòng cha, "end" = thêm vào cuối bảng
```

- `tags`, nếu truyền, phải dài ít nhất bằng `rows` (thiếu phần tử sẽ ném `IndexError` giữa chừng, bảng chỉ có một phần dữ liệu).
- Thứ tự giá trị trong mỗi dòng phải đúng thứ tự cột đã khai báo ở `create_table()`.
- Mẹo liên quan: khi đọc ngược lại bằng `tree.item(iid)["values"]`, ttk tự đổi chuỗi toàn chữ số thành số nguyên (`"007"` thành `7`). Vì thế `HomePage` giữ dữ liệu gốc của từng dòng trong từ điển `self._accounts` (khóa là mã dòng) thay vì đọc lại từ bảng.

**Tóm tắt luồng chạy**

- Lúc dựng trang: `create_table(parent, columns)` → tạo `ttk.Treeview` và `ttk.Scrollbar` → `register_scaled_table()` nhân độ rộng cột theo DPI hiện tại → trang tự `grid` hai widget.
- Khi có dữ liệu (thường trong `on_success` của `run_async`): `replace_rows(tree, rows)` xóa hết rồi chèn lại.
- Luồng nền báo tiến độ: `log_box.write("...")` → `UiDispatcher.run()` xếp hàng → `_append()` chạy trên luồng giao diện: mở khóa, chèn, cắt dòng cũ, cuộn, khóa lại.
- `set_text()` và `clear()` đi cùng đường nhưng qua `_replace()`.

**Lưu ý khi sửa tệp này**

- `_append()`/`_replace()` phải luôn trả ô về `state="disabled"`. Nếu chèn thêm một lệnh có thể ném ngoại lệ KHÁC `TclError` vào giữa, hộp sẽ kẹt ở trạng thái gõ được.
- `create_table()` nhận độ rộng cột ở tỉ lệ 100%; nơi gọi đừng tự nhân DPI (sẽ bị nhân hai lần).
- Khác với `LogBox`, hai hàm `create_table()` và `replace_rows()` không tự chuyển luồng: chỉ gọi trên luồng giao diện.

---

## `src/gui/images.py`

**Vai trò.** Nạp ảnh biểu tượng/logo sao cho ít tốn RAM. `load_ctk_image()` được gọi từ `NavigationBar._safe_image()` (`src/gui/navigation.py` — logo 60×60 và biểu tượng 20×20 của các nút điều hướng), `LoginWindow._load_image()` (`src/gui/login_gui.py`) và `NotificationBell.__init__` (`src/gui/notification_bell.py` — biểu tượng chuông 22×22). Tệp dựa vào `resource_path()` (`src/utils/resource.py`) để tìm tệp ảnh và thư viện Pillow để đọc, thu nhỏ ảnh.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| `MAX_SOURCE_SCALE` | 21 | Giữ ảnh gốc lớn gấp mấy lần kích thước hiển thị |
| `load_pil_image()` | 24–39 | Mở ảnh, đổi về RGB/RGBA, đóng tệp, thu nhỏ |
| `load_ctk_image()` | 42–51 | Tạo `CTkImage` (sáng/tối) và nhớ lại kết quả |

### Dòng 1–21 — Docstring, import, hằng số

```python
"""
Nạp ảnh cho giao diện một cách tiết kiệm bộ nhớ.

CTkImage giữ nguyên ảnh PIL gốc trong RAM suốt vòng đời của nó. Ảnh gốc của dự án rất lớn so với
kích thước hiển thị (logo 4000x4000 điểm ảnh ~ 64 MB RAM cho một biểu tượng 60x60; logo Google/
Facebook 2000x2000 cho biểu tượng 20x20). Hàm ở đây thu nhỏ ảnh về vừa đủ nét trước khi tạo
CTkImage, đóng tệp ngay sau khi đọc, và dùng lại ảnh đã nạp.
"""
import logging
from functools import lru_cache                 # ◄ decorator nhớ kết quả của hàm theo tham số (bộ nhớ đệm có giới hạn số mục)
from typing import Optional, Tuple

import customtkinter as ctk
from PIL import Image                           # ◄ Pillow: thư viện đọc/ghi/biến đổi ảnh

from utils.resource import resource_path        # ◄ đổi đường dẫn tương đối thành tuyệt đối, đúng cả khi chạy từ exe đóng gói

logger = logging.getLogger(__name__)            # ◄ khai báo sẵn; hiện tệp này chưa ghi dòng log nào

# Giữ ảnh gốc lớn gấp bấy nhiêu lần kích thước hiển thị để vẫn nét trên màn hình DPI cao (tới 250%)
MAX_SOURCE_SCALE = 2.5
```

Con số trong docstring: ảnh 4000 × 4000 điểm ảnh, mỗi điểm 4 byte (đỏ, lục, lam, độ trong suốt) = 64.000.000 byte ≈ 64 MB. Sau khi thu nhỏ cho biểu tượng 60×60 chỉ còn 150 × 150 × 4 = 90.000 byte (khoảng 90 KB).

### Dòng 24–39 — `load_pil_image()`: mở ảnh, đóng tệp, thu nhỏ

```python
def load_pil_image(relative_path: str, size: Tuple[int, int]) -> Image.Image:
    """
    Mở ảnh theo đường dẫn tài nguyên, thu nhỏ về tối đa `size * MAX_SOURCE_SCALE` và đóng tệp.
    Ném OSError nếu không đọc được ảnh (kể cả ảnh mặc định).
    """
    path = resource_path(relative_path)         # ◄ không thấy tệp png/jpg/ico thì hàm này trả đường dẫn ảnh mặc định "not found"
    if not path:
        raise FileNotFoundError(relative_path)  # ◄ `FileNotFoundError` là một loại `OSError`, khớp với lời hứa trong docstring
    # ◄ số điểm ảnh tối đa cần giữ mỗi chiều = kích thước hiển thị × 2.5 (ít nhất là 1)
    limit = (max(1, round(size[0] * MAX_SOURCE_SCALE)), max(1, round(size[1] * MAX_SOURCE_SCALE)))
    with Image.open(path) as source:            # ◄ `with` (context manager): tệp chắc chắn được đóng khi ra khỏi khối, kể cả khi lỗi
        # Ảnh không có kênh trong suốt (JPEG...) giữ ở RGB để đỡ tốn 1/4 bộ nhớ
        has_alpha = source.mode in ("RGBA", "LA", "PA") or "transparency" in source.info
        image = source.convert("RGBA" if has_alpha else "RGB")    # ◄ đọc toàn bộ điểm ảnh vào RAM thành ảnh MỚI, không còn dính tới tệp
    if image.width > limit[0] or image.height > limit[1]:
        image.thumbnail(limit, Image.Resampling.LANCZOS)    # ◄ thu nhỏ TẠI CHỖ, giữ tỉ lệ khung hình; LANCZOS là bộ lọc cho ảnh nét nhất
    return image
```

- `Image.open()` mới chỉ đọc phần đầu tệp; điểm ảnh thật sự được đọc ở lệnh `convert()`. Vì `convert()` trả về một ảnh mới nằm trọn trong RAM nên ra khỏi khối `with` là đóng tệp được ngay — tệp ảnh không bị Windows khóa suốt thời gian chạy.
- `mode` là kiểu điểm ảnh của Pillow: `"RGB"` 3 byte/điểm, `"RGBA"` 4 byte/điểm (thêm độ trong suốt), `"LA"` là xám + trong suốt, `"PA"` là bảng màu + trong suốt. Điều kiện `"transparency" in source.info` bắt nốt loại ảnh bảng màu (PNG 8 bit, GIF) có khai báo một màu trong suốt.
- `thumbnail()` chỉ thu nhỏ, không phóng to: ảnh vốn đã nhỏ hơn giới hạn thì giữ nguyên.
- Lần nạp đầu tiên vẫn phải giải mã ảnh gốc ở kích thước đầy đủ (tốn thời gian và RAM tạm thời, ngay trên luồng giao diện). Muốn khởi động nhanh hơn thì thu nhỏ luôn tệp ảnh nguồn trong `assets/`.

### Dòng 42–51 — `load_ctk_image()`: tạo `CTkImage` và nhớ lại kết quả

```python
@lru_cache(maxsize=64)      # ◄ nhớ tối đa 64 kết quả: gọi lại với cùng (light, dark, size) thì trả ngay đối tượng cũ, không đọc đĩa
def load_ctk_image(light: str, dark: Optional[str] = None,
                   size: Tuple[int, int] = (20, 20)) -> ctk.CTkImage:
    """
    Tạo CTkImage từ đường dẫn tài nguyên (ảnh cho chế độ sáng và, nếu có, chế độ tối).
    Kết quả được lưu lại: gọi nhiều lần với cùng tham số trả về cùng một đối tượng.
    """
    light_image = load_pil_image(light, size)
    dark_image = load_pil_image(dark, size) if dark else None    # ◄ không có ảnh tối thì CTkImage dùng ảnh sáng cho cả hai chế độ
    return ctk.CTkImage(light_image=light_image, dark_image=dark_image, size=size)    # ◄ `size`: kích thước hiển thị ở tỉ lệ 100%
```

- `CTkImage` là lớp ảnh của CustomTkinter: giữ một (hoặc hai) ảnh Pillow và tự tạo ảnh hiển thị đúng kích thước `size × tỉ lệ DPI` khi widget cần. Vì DPI có thể lên tới 250% nên `load_pil_image()` giữ lại bản gốc lớn gấp 2,5 lần.
- `lru_cache` lấy chính các tham số làm khóa, nên tham số phải "băm" được: `size` phải là tuple như `(20, 20)`, không dùng list.
- Khi hàm ném ngoại lệ thì không có gì được nhớ; lần gọi sau sẽ thử lại từ đầu.
- `CTkImage` đòi ảnh sáng và ảnh tối có CÙNG kích thước điểm ảnh, nếu không sẽ ném `ValueError`. Cả ba nơi gọi (`NavigationBar._safe_image()`, `LoginWindow._load_image()`, `NotificationBell.__init__`) đều bắt `(OSError, ValueError)`, ghi log rồi bỏ qua biểu tượng thay vì làm sập giao diện.

**Tóm tắt luồng chạy**

- `NavigationBar.__init__` → `_safe_image(IMAGE[...], IMAGE[...], (20, 20))` → `load_ctk_image(light, dark, size)`.
- Lần đầu với bộ tham số này: `load_pil_image()` cho ảnh sáng (và ảnh tối): `resource_path()` → `Image.open()` → `convert()` → đóng tệp → `thumbnail()`.
- Tạo `CTkImage`, `lru_cache` lưu lại, trả về cho nút/nhãn.
- Các lần sau (ví dụ đăng xuất rồi dựng lại màn hình đăng nhập): trả ngay đối tượng đã lưu.

**Lưu ý khi sửa tệp này**

- Ảnh sáng và ảnh tối của cùng một biểu tượng phải cùng kích thước (hoặc ít nhất cùng tỉ lệ khung hình và đều lớn hơn giới hạn); nếu một trong hai tệp bị thiếu và bị thay bằng ảnh mặc định thì rất dễ lệch kích thước → biểu tượng đó không hiện (có dòng lỗi trong log).
- Đối tượng `CTkImage` trả về được DÙNG CHUNG cho mọi nơi gọi cùng tham số: gọi `image.configure(size=...)` ở một nơi sẽ đổi kích thước ở mọi nơi.
- Bộ nhớ đệm sống suốt tiến trình: đổi tệp ảnh trên đĩa trong lúc chương trình đang chạy không có tác dụng cho tới lần mở sau.

---

## `src/gui/theme.py`

**Vai trò.** Đặt giao diện cho mọi widget `ttk` (bảng `Treeview`, thanh cuộn) một lần cho cả ứng dụng, và tính lại cỡ chữ, chiều cao dòng, độ rộng cột mỗi khi cửa sổ đổi tỉ lệ DPI. Nơi gọi: `App.__init__` trong `src/main.py` (`apply_ttk_theme(self)`), `BasePage.__init__` (`src/gui/base_page.py`, phòng khi trang chạy thử riêng), `create_table()` trong `src/gui/widgets.py` (`register_scaled_table()`); `src/gui/home_window.py` và `src/gui/schedule_window.py` nhập hằng số `MISSING_VALUE_FOREGROUND`. Tệp dựa vào `get_scaling()` của `src/gui/dpi.py` và lớp `ScalingTracker` của CustomTkinter.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Hằng số kích thước và bảng màu | 21–37 | Giá trị ở tỉ lệ 100% và màu của bảng |
| `_scaled_tables`, `_current_scaling` | 39–41 | Sổ các bảng đã đăng ký; tỉ lệ đang áp dụng |
| `current_scaling()`, `scaled()`, `table_font()` | 44–60 | Hàm tiện ích đổi kích thước theo tỉ lệ |
| `register_scaled_table()`, `_apply_table_widths()` | 63–83 | Nhân độ rộng cột của một bảng theo tỉ lệ |
| `_configure_styles()` | 86–121 | Cấu hình (lại) các style ttk theo một tỉ lệ |
| `apply_ttk_theme()` | 124–146 | Áp giao diện cho cửa sổ gốc, đăng ký nhận thông báo đổi tỉ lệ |

### Dòng 1–19 — Docstring và import

```python
"""
Giao diện chung cho các widget ttk (Treeview, Scrollbar) của toàn ứng dụng.

- Style được áp dụng MỘT lần khi khởi động -> mọi bảng giống nhau với mọi quyền hạn
  (bản cũ cấu hình trong HomePage nên tài khoản không vào được Trang chủ thấy bảng kiểu mặc định).
- Kích thước chữ, chiều cao dòng, độ rộng cột và thanh cuộn được tính theo TỈ LỆ DPI CỦA MÀN HÌNH
  ĐANG CHỨA CỬA SỔ và tự cập nhật khi cửa sổ sang màn hình khác. Bản cũ tính một lần theo màn hình
  chính nên khi kéo sang màn hình có tỉ lệ nhỏ hơn, bảng trông to hơn hẳn phần còn lại.
"""
import logging
import weakref                      # ◄ "tham chiếu yếu": trỏ tới đối tượng mà không giữ nó sống (không cản bộ thu gom rác)
from tkinter import TclError, ttk
from typing import Dict

import customtkinter as ctk

from gui.dpi import get_scaling     # ◄ hỏi tỉ lệ co giãn hiện tại của cửa sổ (1.0 = 100%, 1.75 = 175%)

logger = logging.getLogger(__name__)
```

Với `ttk`, màu và phông không đặt trên từng widget mà đặt qua **style** — một bộ thuộc tính có tên (`"Treeview"`, `"Treeview.Heading"`, `"TScrollbar"`). Style thuộc về cả ứng dụng: cấu hình style `"Treeview"` một lần là mọi bảng `ttk.Treeview` ở mọi trang đổi theo. Đó là lý do tệp này tồn tại riêng, thay vì để từng trang tự cấu hình.

### Dòng 21–41 — Hằng số kích thước, bảng màu và sổ đăng ký bảng

```python
_APPLIED_ATTRIBUTE = "_app_ttk_theme_applied"   # ◄ tên thuộc tính gắn lên cửa sổ gốc để đánh dấu "đã áp giao diện rồi"

# Kích thước ở tỉ lệ 100% (điểm ảnh). Giá trị thực = giá trị này x tỉ lệ DPI của cửa sổ.
BASE_FONT_PIXELS = 13.5                         # ◄ cỡ chữ trong bảng
BASE_ROW_HEIGHT = 28                            # ◄ chiều cao một dòng của bảng
BASE_SCROLLBAR_SIZE = 13                        # ◄ cỡ nút mũi tên của thanh cuộn (kéo theo độ dày của thanh)
FONT_FAMILY = "Arial"

# Bảng màu của Treeview
TREEVIEW_BACKGROUND = "white"                   # ◄ nền của các dòng dữ liệu
TREEVIEW_FOREGROUND = "black"                   # ◄ màu chữ của các dòng dữ liệu
TREEVIEW_FIELD_BACKGROUND = "#f0f0f0"           # ◄ nền của vùng bảng chưa có dòng nào (phần trống bên dưới)
TREEVIEW_BORDER = "#ffc61e"                     # ◄ màu viền quanh bảng
HEADING_BACKGROUND = "#565b5e"                  # ◄ nền hàng tiêu đề cột
HEADING_FOREGROUND = "white"                    # ◄ chữ hàng tiêu đề cột
HEADING_ACTIVE_BACKGROUND = "#3484F0"           # ◄ nền ô tiêu đề khi rê chuột qua
MISSING_VALUE_FOREGROUND = "red"                # ◄ màu chữ cho dòng thiếu dữ liệu/báo lỗi (các trang tự gắn nhãn cho dòng)

# Các bảng đã đăng ký để độ rộng cột được co giãn theo DPI (không giữ bảng sống sau khi nó bị hủy)
_scaled_tables: "weakref.WeakSet" = weakref.WeakSet()    # ◄ tập hợp "yếu": bảng nào bị thu gom rác thì tự rời khỏi tập
_current_scaling = 1.0                          # ◄ tỉ lệ đang áp cho widget ttk; MỘT giá trị chung cho cả ứng dụng
```

Nếu `_scaled_tables` là một `set` thường, mọi bảng từng được tạo sẽ bị giữ lại mãi trong bộ nhớ (kể cả sau khi đăng xuất và trang đã bị hủy). `WeakSet` cho phép "nhớ để còn cập nhật" mà không biến thành rò rỉ bộ nhớ.

`MISSING_VALUE_FOREGROUND` được dùng ở `src/gui/home_window.py` (`treeview.tag_configure('missing', ...)`) và `src/gui/schedule_window.py` (`self.tree.tag_configure("error", ...)`).

### Dòng 44–60 — `current_scaling()`, `scaled()`, `table_font()`: đổi kích thước theo tỉ lệ

```python
def current_scaling() -> float:
    """Tỉ lệ DPI đang áp dụng cho các widget ttk (1.0 = 100%)."""
    return _current_scaling


def scaled(value: float) -> int:
    """Đổi một kích thước ở tỉ lệ 100% sang điểm ảnh theo tỉ lệ hiện tại."""
    return max(1, round(value * _current_scaling))    # ◄ làm tròn về số nguyên điểm ảnh, không bao giờ nhỏ hơn 1


def table_font(extra_pixels: float = 0.0, weight: str = "normal") -> tuple:
    """
    Phông chữ theo điểm ảnh (cỡ âm) khớp với bảng ở tỉ lệ hiện tại.
    Dùng cho Canvas/Text thuần Tk: cỡ chữ theo "point" không được co giãn khi đổi màn hình.
    """
    # ◄ dấu trừ ở đầu: Tk hiểu cỡ chữ ÂM là "số điểm ảnh", cỡ dương là "point" (1/72 inch)
    size = -max(8, round((BASE_FONT_PIXELS + extra_pixels) * _current_scaling))
    return (FONT_FAMILY, size) if weight == "normal" else (FONT_FAMILY, size, weight)    # ◄ ("Arial", -14) hoặc ("Arial", -14, "bold")
```

**Cỡ chữ âm là gì.** Tk quy đổi cỡ chữ dương (point) ra điểm ảnh bằng một hệ số cố định lấy lúc khởi động, nên khi cửa sổ sang màn hình khác chữ không đổi theo. Cỡ chữ âm bỏ qua hệ số đó: `-14` nghĩa là cao đúng 14 điểm ảnh. Chương trình tự nhân tỉ lệ rồi đưa số điểm ảnh cho Tk:

| Tỉ lệ màn hình | `13.5 × tỉ lệ` | Cỡ chữ dùng |
|---|---|---|
| 100% | 13,5 | -14 |
| 125% | 16,875 | -17 |
| 150% | 20,25 | -20 |
| 175% | 23,625 | -24 |

Hiện `scaled()` chỉ được dùng ngay trong tệp này (hàm `_apply_table_widths()`); `current_scaling()` và `table_font()` chưa có nơi gọi nào trong dự án — chúng để sẵn cho trang nào tự vẽ `Canvas`/`Text` muốn chữ khớp với bảng.

### Dòng 63–83 — `register_scaled_table()` và `_apply_table_widths()`: độ rộng cột theo DPI

```python
def register_scaled_table(tree: ttk.Treeview, base_widths: Dict[str, int]) -> None:
    """
    Đăng ký bảng để độ rộng cột (tính ở tỉ lệ 100%) được nhân theo tỉ lệ DPI hiện tại
    và tự cập nhật khi cửa sổ sang màn hình khác.
    """
    setattr(tree, "_base_column_widths", dict(base_widths))    # ◄ ghi độ rộng gốc (ở 100%) lên chính đối tượng bảng để lần sau tính lại
    _scaled_tables.add(tree)                # ◄ ghi bảng vào sổ (tham chiếu yếu)
    _apply_table_widths(tree)               # ◄ áp ngay theo tỉ lệ hiện tại


def _apply_table_widths(tree: ttk.Treeview) -> None:
    widths = getattr(tree, "_base_column_widths", None)
    if not widths:
        return
    try:
        if not tree.winfo_exists():         # ◄ bảng đã bị hủy trong Tk nhưng đối tượng Python chưa được thu gom: bỏ qua
            return
        for column, width in widths.items():
            tree.column(column, width=scaled(width))    # ◄ ví dụ cột khai báo 240, tỉ lệ 175% → 420 điểm ảnh
    except TclError:
        pass
```

Độ rộng gốc phải được lưu lại (thuộc tính `_base_column_widths`) vì mỗi lần đổi tỉ lệ đều tính từ giá trị ở 100%. Nếu nhân dồn từ độ rộng đang có thì sai số làm tròn sẽ cộng dần sau nhiều lần kéo cửa sổ qua lại.

### Dòng 86–121 — `_configure_styles()`: cấu hình (lại) style theo một tỉ lệ

```python
def _configure_styles(root, scaling: float) -> None:
    """Cấu hình (lại) các style ttk theo tỉ lệ `scaling`."""
    # ◄ `global`: cho phép hàm GÁN lại biến của mô-đun (không có dòng này Python sẽ tạo một biến cục bộ mới)
    global _current_scaling  # pylint: disable=global-statement
    _current_scaling = max(0.4, float(scaling))     # ◄ chặn dưới ở 0,4 (40%), cùng mức sàn mà CustomTkinter dùng

    # Cỡ chữ ÂM = tính theo điểm ảnh, không phụ thuộc "tk scaling" lúc khởi động
    font = (FONT_FAMILY, -max(8, round(BASE_FONT_PIXELS * _current_scaling)))
    try:
        style = ttk.Style(root)                     # ◄ đối tượng quản lý style ttk của ứng dụng
        style.configure(                            # ◄ style "Treeview": phần thân bảng (các dòng dữ liệu)
            "Treeview",
            background=TREEVIEW_BACKGROUND,
            foreground=TREEVIEW_FOREGROUND,
            rowheight=max(16, round(BASE_ROW_HEIGHT * _current_scaling)),    # ◄ chiều cao dòng theo DPI, tối thiểu 16 điểm ảnh
            fieldbackground=TREEVIEW_FIELD_BACKGROUND,   # Màu nền các ô trong Treeview
            bordercolor=TREEVIEW_BORDER,                 # Màu viền của treeview, không phải từng hàng
            borderwidth=10,
            font=font,                                   # Phông chữ cho các hàng giá trị
        )
        style.configure(                            # ◄ style "Treeview.Heading": hàng tiêu đề cột
            "Treeview.Heading",
            background=HEADING_BACKGROUND,               # Màu nền của tiêu đề
            foreground=HEADING_FOREGROUND,               # Màu chữ của tiêu đề
            relief="flat",                          # ◄ ô tiêu đề phẳng, không nổi khối
            font=font,
        )
        # Màu nền của tiêu đề khi di chuột qua
        # ◄ `map`: giá trị thay đổi theo TRẠNG THÁI của widget; "active" là lúc con trỏ chuột đang nằm trên ô tiêu đề
        style.map("Treeview.Heading", background=[("active", HEADING_ACTIVE_BACKGROUND)])
        # Thanh cuộn dày tương ứng với tỉ lệ màn hình
        style.configure("TScrollbar", arrowsize=max(12, round(BASE_SCROLLBAR_SIZE * _current_scaling)))
    except TclError as error:
        logger.debug("Không cấu hình được style ttk: %s", error)    # ◄ ví dụ cửa sổ đã bị hủy: ghi ở mức debug rồi thôi
        return

    for tree in list(_scaled_tables):       # ◄ `list(...)` chụp danh sách trước khi duyệt, vì WeakSet có thể tự co lại giữa chừng
        _apply_table_widths(tree)           # ◄ nhân lại độ rộng cột của mọi bảng còn sống theo tỉ lệ mới
```

Hàm này được gọi lúc khởi động và mỗi lần cửa sổ đổi tỉ lệ. Gọi `style.configure(...)` lại với giá trị mới là đủ: ttk tự vẽ lại mọi bảng đang hiển thị. Riêng độ rộng cột là thuộc tính của TỪNG bảng chứ không nằm trong style, nên phải duyệt sổ `_scaled_tables` ở hai dòng cuối.

### Dòng 124–146 — `apply_ttk_theme()`: áp giao diện và đăng ký nhận thông báo đổi tỉ lệ

```python
def apply_ttk_theme(root) -> None:
    """
    Áp dụng style ttk cho cửa sổ gốc và theo dõi thay đổi tỉ lệ DPI của nó.
    Gọi nhiều lần vẫn chỉ cấu hình một lần.
    """
    if getattr(root, _APPLIED_ATTRIBUTE, False):    # ◄ cửa sổ này đã được áp rồi (dấu gắn ở dòng cuối hàm): thoát ngay
        return
    try:
        ttk.Style(root).theme_use("clam")           # ◄ chọn bộ giao diện "clam" của ttk — bộ cho phép đổi màu tự do
    except TclError:
        return
    _configure_styles(root, get_scaling(root))      # ◄ cấu hình lần đầu theo tỉ lệ hiện tại của cửa sổ

    # ◄ CustomTkinter gọi hàm này với hai tỉ lệ (widget, cửa sổ); bảng chỉ cần tỉ lệ widget
    def on_scaling_changed(new_widget_scaling, _new_window_scaling):
        _configure_styles(root, new_widget_scaling)

    try:
        # CustomTkinter gọi hàm này mỗi khi cửa sổ đổi tỉ lệ (sang màn hình khác, đổi cài đặt Windows,
        # hoặc khi gọi ctk.set_widget_scaling)
        ctk.ScalingTracker.add_window(on_scaling_changed, root)    # ◄ thêm hàm vào danh sách "cần báo khi cửa sổ `root` đổi tỉ lệ"
    except Exception:  # pylint: disable=broad-except
        logger.warning("Không theo dõi được thay đổi DPI cho bảng; bảng giữ kích thước lúc khởi động")
    setattr(root, _APPLIED_ATTRIBUTE, True)         # ◄ đánh dấu đã áp, để lần gọi sau (từ mỗi BasePage) thoát ngay ở đầu hàm
```

**Vì sao viết như vậy.**

- *Vì sao là "clam".* Trên Windows, bộ giao diện mặc định của ttk vẽ bảng bằng kiểu dáng gốc của Windows và bỏ qua nhiều thiết lập màu (ví dụ màu nền hàng tiêu đề). "clam" do Tk tự vẽ toàn bộ nên các màu ở trên mới có tác dụng. `theme_use()` đổi giao diện cho MỌI widget ttk của ứng dụng, không riêng bảng.
- *Vì sao phải đánh dấu trên cửa sổ gốc.* `apply_ttk_theme()` được gọi từ `App.__init__` và từ `__init__` của mọi trang. Không có dấu thì mỗi trang mới lại đăng ký thêm một hàm `on_scaling_changed`, và mỗi lần đổi DPI style bị cấu hình lại nhiều lần.
- *Đường đi của thông báo đổi tỉ lệ.* `ScalingTracker.add_window()` cất `on_scaling_changed` vào danh sách hàm của cửa sổ `root`. Khi cửa sổ đổi tỉ lệ, phần sửa đổi trong `src/gui/dpi.py` (`_run_scaling_callbacks()`) gọi lần lượt các hàm trong danh sách, trong đó có hàm này.
- `except Exception` rộng ở dòng 144: `ScalingTracker` là lớp nội bộ của CustomTkinter; nếu phiên bản thư viện khác đi, bảng vẫn dùng được, chỉ không tự đổi kích thước khi sang màn hình khác.

**Tóm tắt luồng chạy**

- `App.__init__` (`src/main.py`) → `apply_ttk_theme(self)` → `theme_use("clam")` → `_configure_styles(root, tỉ_lệ)` → đăng ký `on_scaling_changed` với `ScalingTracker`.
- Mỗi `BasePage.__init__` gọi lại `apply_ttk_theme(self._root())` → thấy dấu đã áp → thoát ngay.
- `create_table()` → `register_scaled_table()` → độ rộng cột × tỉ lệ hiện tại.
- Cửa sổ sang màn hình khác tỉ lệ → `dpi.py` gọi `on_scaling_changed(tỉ_lệ_mới)` → `_configure_styles()` đặt lại phông, chiều cao dòng, thanh cuộn, rồi nhân lại độ rộng cột của mọi bảng đã đăng ký.

**Lưu ý khi sửa tệp này**

- Muốn đổi màu/cỡ chữ của mọi bảng: sửa các hằng số ở dòng 24–37. Kích thước luôn ghi ở tỉ lệ 100%.
- Trang nào tự gọi `ttk.Style().configure("Treeview", ...)` sẽ đổi bảng của CẢ ứng dụng. Cần bảng khác kiểu thì tạo style có tên riêng (ví dụ `"Report.Treeview"`) và gán cho bảng đó.
- `_current_scaling` là một giá trị chung và style ttk là của cả ứng dụng: bảng nằm trong một cửa sổ phụ đặt ở màn hình khác tỉ lệ vẫn theo tỉ lệ của cửa sổ gốc.
- Khi đổi tỉ lệ, độ rộng cột được đặt lại từ giá trị khai báo; độ rộng người dùng tự kéo trước đó sẽ mất.

---

## `src/gui/dpi.py`

**Vai trò.** Sửa cách CustomTkinter 5.2.2 phản ứng khi cửa sổ sang màn hình có tỉ lệ phóng (DPI) khác: hoãn việc vẽ lại tới lúc người dùng thả chuột, co giãn phần đang nhìn thấy trước còn phần đang ẩn thì làm dần ở nền, và vá một lỗi rò rỉ bộ nhớ của thư viện. Tệp còn cung cấp cặp hàm `hide_grid_widget()`/`show_grid_widget()` để ẩn/hiện widget đặt bằng `grid`. Nơi gọi: `App.__init__` (`src/main.py`) gọi `install_smooth_dpi_scaling()` ngay trước khi tạo cửa sổ; `flush_pending_scaling()` được gọi ở `App.show_nav()` và ở chỗ đổi trang con/thẻ của `src/gui/database_window.py`, `src/gui/backup_page/database_admin_frame.py`, `src/gui/backup_page/monitor_frame.py`; `get_scaling()` được `src/gui/theme.py`, `src/gui/chat_window.py`, `src/gui/chat_widgets.py`, `src/gui/notification_bell.py`, `src/gui/backup_page/dashboard_frame.py` dùng; cặp ẩn/hiện được `src/gui/navigation.py`, `src/gui/login_gui.py`, `src/gui/top_bar.py`, `src/gui/schedule_window.py`, `src/gui/backup_page/schedule_frame.py` dùng. Tệp dựa vào lớp nội bộ `ScalingTracker` của CustomTkinter và hai hàm của Windows (`GetAsyncKeyState`, `GetSystemMetrics`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–23 | Ba vấn đề của CustomTkinter 5.2.2 và cách xử lý |
| Hằng số, biến trạng thái | 35–58 | Thời lượng mỗi lát, hàng đợi widget ẩn, danh sách thuộc tính bắt buộc, mã nút chuột |
| `_left_button_down()` | 61–71 | Hỏi Windows: nút chuột chính có đang được giữ không |
| `get_scaling()` | 74–79 | Tỉ lệ co giãn của cửa sổ chứa một widget |
| `add_scaling_listener()`, `remove_scaling_listener()` | 82–91 | Đăng ký/gỡ hàm nhận tin "cửa sổ vừa đổi tỉ lệ" |
| `_apply_new_scaling()` | 94–124 | Vẽ lại một cửa sổ theo tỉ lệ mới trong lúc cửa sổ được làm mờ |
| `_check_dpi_scaling()` | 127–168 | Vòng kiểm tra DPI thay cho bản của thư viện: hoãn khi đang kéo |
| `_widget_is_gone()`, `_scaling_values()`, `_call_scaling_callback()`, `_is_hidden_widget()` | 171–205 | Bốn hàm phụ cho việc gọi hàm co giãn |
| `_run_scaling_callbacks()` | 208–238 | Co giãn ngay widget đang thấy, xếp hàng widget đang ẩn |
| `_schedule_deferred()`, `_process_deferred()` | 241–274 | Xử lý dần hàng đợi widget ẩn, mỗi lượt 6 mili giây |
| `flush_pending_scaling()` | 277–290 | Làm nốt ngay phần còn xếp hàng (trước khi hiện một trang đang ẩn) |
| `_update_scaling_callbacks_for_window()`, `_update_scaling_callbacks_all()` | 293–301 | Hai bản thay thế gắn vào `ScalingTracker` |
| `_fix_dropdown_menu_leak()` | 304–330 | Vá lỗi rò rỉ của `DropdownMenu` |
| `install_smooth_dpi_scaling()` | 333–351 | Cài mọi thay đổi trên vào CustomTkinter |
| `hide_grid_widget()`, `show_grid_widget()` | 354–395 | Ẩn/hiện widget đặt bằng `grid` mà không bị tự hiện lại |

### Dòng 1–23 — Docstring: ba vấn đề của CustomTkinter 5.2.2

```python
"""
Xử lý co giãn giao diện theo DPI khi cửa sổ di chuyển giữa các màn hình có tỉ lệ phóng khác nhau
(ví dụ màn hình 27 inch 4K đặt 175% và màn hình 24 inch Full HD đặt 100%).

Vấn đề của CustomTkinter 5.2.2
------------------------------
1. Cứ 100 ms CustomTkinter hỏi DPI của màn hình đang chứa cửa sổ. Ngay khi quá nửa cửa sổ sang màn
   hình khác - tức là NGAY GIỮA LÚC NGƯỜI DÙNG ĐANG KÉO - nó đổi kích thước cửa sổ và vẽ lại toàn bộ
   widget. Việc kéo bị khựng, cửa sổ co giãn dưới con trỏ chuột, kéo qua lại ranh giới thì vẽ lại
   liên tục -> hiện tượng "giật khung hình".
   => Ở đây việc vẽ lại được HOÃN tới khi người dùng thả chuột, và chỉ làm đúng một lần.

2. Widget ttk (Treeview, Scrollbar) không thuộc CustomTkinter nên không được co giãn theo màn hình:
   bảng giữ nguyên số điểm ảnh, sang màn hình 100% trông to hơn hẳn phần còn lại.
   => gui/theme.py đăng ký nhận thông báo đổi tỉ lệ và cập nhật lại phông chữ/chiều cao dòng.

3. Widget CustomTkinter ẩn bằng `grid_remove()` sẽ TỰ HIỆN LẠI khi đổi tỉ lệ (thư viện ghi nhớ lệnh
   grid cuối cùng và gọi lại). Vì vậy trong dự án này luôn ẩn widget bằng `grid_forget()` - xem
   hàm hide_grid_widget()/show_grid_widget() bên dưới.

Mô-đun này can thiệp vào lớp nội bộ ScalingTracker của CustomTkinter. Nếu phiên bản thư viện khác
đi và không còn các thành phần cần thiết, việc can thiệp tự bỏ qua và chương trình chạy như mặc định.
"""
```

Ba vấn đề ứng với ba phần mã: (1) `_check_dpi_scaling()` cùng nhóm hàm co giãn theo lát ở dòng 94–301; (2) nằm ở `src/gui/theme.py` (đã giải thích ở mục trước); (3) hai hàm cuối tệp, dòng 354–395.

#### Khái niệm cần biết: DPI, tỉ lệ co giãn, `ScalingTracker`, "vá nóng"

- **DPI và tỉ lệ.** Windows coi 96 DPI là 100%. Người dùng đặt màn hình 175% thì DPI hiệu dụng là 168, và tỉ lệ = 168 / 96 = 1,75. Mỗi màn hình có tỉ lệ riêng. Khi tạo cửa sổ đầu tiên, CustomTkinter khai báo với Windows rằng chương trình "tự lo DPI theo từng màn hình"; từ đó Windows không tự phóng to hình ảnh cửa sổ nữa, chương trình phải tự vẽ lại đúng cỡ khi sang màn hình khác.
- **`ScalingTracker`.** Lớp nội bộ của CustomTkinter giữ sổ sách về tỉ lệ. Tệp này đọc và thay một số thành phần của nó:

| Thành phần của `ScalingTracker` | Ý nghĩa |
|---|---|
| `window_widgets_dict` | `{cửa sổ: [hàm co giãn, ...]}` — mỗi widget CustomTkinter góp một hàm `_set_scaling` của nó; cửa sổ cũng góp một hàm (đổi kích thước cửa sổ) |
| `window_dpi_scaling_dict` | `{cửa sổ: tỉ lệ DPI đang áp dụng}` |
| `widget_scaling`, `window_scaling` | Hệ số lập trình viên tự đặt thêm (`ctk.set_widget_scaling()`), mặc định 1 |
| `get_window_dpi_scaling(window)` | Hỏi Windows tỉ lệ của màn hình đang chứa phần lớn cửa sổ |
| `update_loop_interval` (100), `loop_pause_after_new_scaling` (1500) | Chu kỳ kiểm tra tính bằng mili giây: lúc bình thường / ngay sau một lần đổi tỉ lệ |
| `check_dpi_scaling()` | Vòng kiểm tra — bị thay bằng `_check_dpi_scaling()` của tệp này |
| `update_scaling_callbacks_for_window()`, `update_scaling_callbacks_all()` | Gọi mọi hàm co giãn — bị thay bằng bản chịu lỗi của tệp này |

- **"Vá nóng" (monkey patching).** Python cho phép gán hàm mới vào một lớp có sẵn ngay lúc chương trình đang chạy: `ScalingTracker.check_dpi_scaling = <hàm khác>`. Từ đó mọi nơi gọi `ScalingTracker.check_dpi_scaling()` — kể cả mã bên trong thư viện — đều chạy hàm mới. Cách này sửa được hành vi của thư viện mà không phải sửa tệp của thư viện, nhưng phụ thuộc vào cấu trúc bên trong của đúng phiên bản đó; vì thế tệp kiểm tra kỹ trước khi cài (dòng 343).

### Dòng 24–33 — Import và logger

```python
import ctypes                       # ◄ gọi thẳng hàm trong các tệp DLL của Windows từ Python
import logging
import sys
import time
from collections import deque       # ◄ hàng đợi hai đầu: thêm ở cuối, lấy ở đầu đều nhanh
from typing import Any, Callable, Deque, Dict, List

import customtkinter as ctk

logger = logging.getLogger(__name__)
```

### Dòng 35–58 — Hằng số và biến trạng thái của mô-đun

```python
# Co giãn các widget đang ẩn ở nền: mỗi lượt làm tối đa bấy nhiêu giây rồi nhường cho giao diện
_DEFERRED_SLICE_SECONDS = 0.006             # ◄ mỗi lượt làm việc 6 mili giây
_DEFERRED_INTERVAL_MS = 12                  # ◄ rồi nghỉ 12 mili giây để giao diện kịp nhận chuột/phím và vẽ lại
# Hàng đợi hàm co giãn của các widget đang ẩn, theo từng cửa sổ
_deferred_callbacks: Dict[Any, Deque[Callable]] = {}    # ◄ {cửa sổ: hàng đợi các hàm `_set_scaling` còn nợ}

_INSTALLED_FLAG = "_smooth_dpi_scaling_installed"       # ◄ tên thuộc tính gắn lên ScalingTracker để biết "đã cài rồi"
# ◄ những thành phần của ScalingTracker mà tệp này đọc hoặc thay; thiếu MỘT cái là không cài (dòng 343)
_REQUIRED_ATTRIBUTES = (
    "window_widgets_dict", "window_dpi_scaling_dict", "get_window_dpi_scaling",
    "update_scaling_callbacks_for_window", "update_scaling_callbacks_all", "update_loop_interval",
    "loop_pause_after_new_scaling", "check_dpi_scaling", "widget_scaling", "window_scaling",
    "deactivate_automatic_dpi_awareness",
)

VK_LBUTTON = 0x01                           # ◄ mã "phím ảo" (virtual key) của Windows cho nút chuột trái
VK_RBUTTON = 0x02                           # ◄ nút chuột phải
SM_SWAPBUTTON = 23                          # ◄ mã câu hỏi cho GetSystemMetrics: "người dùng có đảo nút chuột trái/phải không?"

# Các hàm được gọi sau khi một cửa sổ đã được vẽ lại theo tỉ lệ mới: callback(window, scaling)
_scaling_listeners: List[Callable[[Any, float], None]] = []
# Cửa sổ đang chờ áp dụng tỉ lệ mới (người dùng còn đang kéo) -> thời điểm bắt đầu chờ
_pending_windows: Dict[Any, float] = {}
# Hoãn tối đa bấy nhiêu giây khi người dùng giữ chuột mãi không thả
_MAX_DRAG_DEFER_SECONDS = 8.0
```

Cả ba biến trạng thái (`_deferred_callbacks`, `_scaling_listeners`, `_pending_windows`) chỉ được đọc/ghi trên luồng giao diện — mọi hàm trong tệp đều chạy từ `after()` của Tk hoặc từ mã giao diện — nên không cần khóa.

### Dòng 61–71 — `_left_button_down()`: người dùng có đang giữ chuột không

```python
def _left_button_down() -> bool:
    """Nút chuột chính có đang được giữ không (người dùng đang kéo/đổi kích thước cửa sổ)."""
    if not sys.platform.startswith("win"):      # ◄ không phải Windows thì không hỏi được: coi như không kéo
        return False
    try:
        user32 = ctypes.windll.user32           # ◄ user32.dll: phần của Windows lo cửa sổ, chuột, bàn phím
        # Người dùng có thể đảo nút chuột trái/phải trong Windows
        key = VK_RBUTTON if user32.GetSystemMetrics(SM_SWAPBUTTON) else VK_LBUTTON    # ◄ đã đảo nút thì nút "chính" là nút phải vật lý
        return bool(user32.GetAsyncKeyState(key) & 0x8000)    # ◄ bit cao nhất (0x8000) bật = nút đang được giữ NGAY LÚC NÀY
    except (AttributeError, OSError):           # ◄ không có `windll` hoặc lời gọi Windows lỗi: coi như không kéo
        return False
```

`GetAsyncKeyState` trả lời theo nút VẬT LÝ và cho cả hệ thống, không riêng cửa sổ nào. Vì vậy:

- Phải hỏi thêm `SM_SWAPBUTTON`: người thuận tay trái thường đảo nút, khi đó họ kéo cửa sổ bằng nút phải vật lý.
- Thanh tiêu đề và viền cửa sổ do Windows quản lý, Tk không báo sự kiện bấm/thả chuột ở đó. Hỏi thẳng trạng thái nút chuột là cách đơn giản nhất để biết "đang kéo".
- Hàm không phân biệt "đang kéo cửa sổ này" với "đang giữ chuột ở chỗ khác". Trường hợp nhầm chỉ làm việc vẽ lại chậm đi, và bị chặn trên ở 8 giây (`_MAX_DRAG_DEFER_SECONDS`).

### Dòng 74–91 — `get_scaling()` và danh sách hàm nghe đổi tỉ lệ

```python
def get_scaling(widget) -> float:
    """Tỉ lệ co giãn hiện tại của cửa sổ chứa `widget` (1.0 = 100%, 1.75 = 175%)."""
    try:
        return float(ctk.ScalingTracker.get_widget_scaling(widget))    # ◄ tỉ lệ DPI của cửa sổ chứa widget × hệ số `widget_scaling`
    except Exception:  # pylint: disable=broad-except
        return 1.0                              # ◄ cửa sổ chưa được CustomTkinter theo dõi, widget lạ...: coi như 100%


def add_scaling_listener(callback: Callable[[Any, float], None]) -> None:
    """Đăng ký hàm được gọi sau khi một cửa sổ đổi tỉ lệ: callback(window, scaling)."""
    if callback not in _scaling_listeners:      # ◄ đăng ký trùng thì bỏ qua, để không bị gọi hai lần
        _scaling_listeners.append(callback)


def remove_scaling_listener(callback: Callable[[Any, float], None]) -> None:
    """Gỡ hàm đã đăng ký bằng add_scaling_listener()."""
    if callback in _scaling_listeners:
        _scaling_listeners.remove(callback)
```

- `get_scaling()` dùng khi mã tự tính bằng điểm ảnh thật. Ví dụ `src/gui/backup_page/dashboard_frame.py` vẽ biểu đồ trên `Canvas` nên tự nhân: `max(1, round(value * get_scaling(self)))`; `src/gui/chat_widgets.py` làm ngược lại, chia chiều rộng thật cho tỉ lệ để ra đơn vị "ở 100%" mà CustomTkinter nhận.
- `except Exception` rộng là có chủ ý: `get_widget_scaling()` lần ngược `widget.master` tới cửa sổ rồi tra từ điển, có thể ném `KeyError` hoặc `AttributeError` tùy tình huống; với một hàm chỉ để hỏi kích thước, trả 1.0 an toàn hơn là làm sập trang.
- Hiện chưa có nơi nào trong dự án gọi `add_scaling_listener()`; bảng ttk nhận tin đổi tỉ lệ theo đường khác (`ScalingTracker.add_window()` trong `src/gui/theme.py`). Nếu dùng: danh sách giữ tham chiếu mạnh tới hàm, nên trang đăng ký phương thức của mình thì phải gọi `remove_scaling_listener()` trong `cleanup()`, nếu không trang không được giải phóng và vẫn bị gọi sau khi đã hủy.

### Dòng 94–124 — `_apply_new_scaling()`: vẽ lại một cửa sổ trong lúc làm mờ

```python
def _apply_new_scaling(tracker, window) -> None:
    """Vẽ lại mọi widget của `window` theo tỉ lệ mới, gói trong một lần hiển thị duy nhất."""
    is_windows = sys.platform.startswith("win")
    if is_windows:
        try:
            # Làm mờ cửa sổ trong lúc vẽ lại để người dùng không thấy các trạng thái dở dang
            window.attributes("-alpha", 0.15)   # ◄ `-alpha`: độ đục của cả cửa sổ; 0.15 = gần như trong suốt
        except Exception:  # pylint: disable=broad-except
            pass
    try:
        if hasattr(window, "block_update_dimensions_event"):    # ◄ chỉ cửa sổ CustomTkinter (CTk, CTkToplevel) có hàm này
            window.block_update_dimensions_event()
        tracker.update_scaling_callbacks_for_window(window)     # ◄ đã bị thay bằng bản ở dòng 293 → `_run_scaling_callbacks()`
        if hasattr(window, "unblock_update_dimensions_event"):
            window.unblock_update_dimensions_event()

        scaling = get_scaling(window)
        for listener in list(_scaling_listeners):               # ◄ duyệt trên bản sao: hàm nghe có thể tự gỡ mình giữa chừng
            try:
                listener(window, scaling)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi trong hàm nhận thông báo đổi tỉ lệ DPI")    # ◄ một hàm nghe lỗi không chặn các hàm sau

        # Tính lại bố cục ngay bây giờ (khi cửa sổ còn mờ) thay vì để nó diễn ra rải rác sau đó
        window.update_idletasks()               # ◄ bảo Tk làm ngay các việc "để lúc rảnh": xếp lại bố cục và vẽ lại
    finally:
        if is_windows:
            try:
                window.attributes("-alpha", 1)  # ◄ hiện rõ trở lại; nằm trong `finally` nên có lỗi gì cửa sổ cũng không kẹt ở trạng thái mờ
            except Exception:  # pylint: disable=broad-except
                pass
```

- Trình tự "làm mờ → gọi các hàm co giãn → hiện rõ" giữ nguyên như bản gốc của thư viện. Hai điểm thêm vào là danh sách hàm nghe và lệnh `update_idletasks()`: nhờ lệnh này, việc xếp lại bố cục (vốn Tk để dành tới lúc rảnh) diễn ra khi cửa sổ còn mờ, người dùng chỉ thấy kết quả cuối cùng.
- `update_idletasks()` chỉ chạy các việc lúc rảnh (bố cục, vẽ), KHÔNG xử lý chuột, phím hay hẹn giờ, nên không có chuyện một sự kiện khác chen vào giữa lúc đang vẽ lại.
- `hasattr(...)`: một `tkinter.Toplevel` thường có chứa widget CustomTkinter cũng nằm trong sổ của `ScalingTracker` nhưng không có hai hàm `block.../unblock...`. Bản gốc gọi thẳng nên gặp cửa sổ như vậy là ném lỗi. (Trong CustomTkinter 5.2.2 cả hai hàm này đều chỉ đặt một cờ về `False`, tức thực tế chưa chặn gì; lời gọi được giữ để đúng trình tự của thư viện.)
- Cửa sổ nào cũng được trả về độ đục 1 sau khi vẽ lại. Cửa sổ cố ý đặt trong mờ (dự án hiện không có) sẽ mất hiệu ứng đó sau lần đổi DPI đầu tiên.

### Dòng 127–153 — `_check_dpi_scaling()`: phát hiện đổi tỉ lệ, hoãn khi đang kéo

```python
def _check_dpi_scaling(cls) -> None:        # ◄ `cls` là chính lớp ScalingTracker (hàm được gắn vào lớp ở dòng 349)
    """Bản thay thế ScalingTracker.check_dpi_scaling: hoãn vẽ lại tới khi người dùng thả chuột."""
    new_scaling_applied = False             # ◄ lượt này có cửa sổ nào vừa được vẽ lại không (quyết định khoảng nghỉ tới lượt sau)
    dragging = _left_button_down()          # ◄ hỏi Windows một lần cho cả lượt

    for window in list(cls.window_widgets_dict):    # ◄ duyệt BẢN SAO danh sách cửa sổ: việc vẽ lại có thể làm từ điển đổi giữa chừng
        try:
            if not window.winfo_exists() or window.state() == "iconic":    # ◄ cửa sổ đã hủy, hoặc đang thu nhỏ xuống thanh tác vụ: bỏ qua
                continue
            current = cls.get_window_dpi_scaling(window)                   # ◄ tỉ lệ của màn hình đang chứa phần lớn cửa sổ, ví dụ 1.75
            if current == cls.window_dpi_scaling_dict.get(window):         # ◄ vẫn bằng tỉ lệ đang áp dụng: không có gì phải làm
                _pending_windows.pop(window, None)                         # ◄ lỡ có ghi "đang chờ" (kéo sang rồi kéo về) thì xóa
                continue
            if dragging:
                # Đang kéo cửa sổ qua ranh giới hai màn hình: ghi nhận, chưa vẽ lại.
                # Giới hạn thời gian hoãn để không bao giờ kẹt ở tỉ lệ cũ nếu trạng thái nút chuột
                # bị báo sai (điều khiển từ xa, phần mềm giả lập chuột...).
                # ◄ `setdefault`: chưa có mục thì ghi thời điểm hiện tại, có rồi thì trả về thời điểm đã ghi
                started = _pending_windows.setdefault(window, time.monotonic())
                if time.monotonic() - started < _MAX_DRAG_DEFER_SECONDS:   # ◄ chờ chưa tới 8 giây: để lượt sau xét lại
                    continue

            _pending_windows.pop(window, None)      # ◄ tới đây là quyết định áp dụng: xóa ghi nhận chờ
            cls.window_dpi_scaling_dict[window] = current    # ◄ ghi tỉ lệ mới TRƯỚC khi vẽ: các hàm co giãn đọc giá trị này
            _apply_new_scaling(cls, window)
            new_scaling_applied = True
        except Exception:  # pylint: disable=broad-except
            logger.exception("Lỗi khi cập nhật tỉ lệ DPI của cửa sổ")    # ◄ lỗi ở một cửa sổ chỉ ghi log; vòng kiểm tra vẫn sống
```

- `time.monotonic()` là đồng hồ chỉ tăng, không nhảy khi hệ thống chỉnh giờ; dùng để đo "đã chờ bao lâu" thì an toàn hơn `time.time()`.
- Trạng thái `"iconic"` là cửa sổ đang thu nhỏ. Cửa sổ đang ẩn ở khay hệ thống có trạng thái `"withdrawn"` nên vẫn được kiểm tra; khi đó mọi widget đều không nhìn thấy và được xếp hàng làm dần (xem `_run_scaling_callbacks()`).
- Tỉ lệ mới được ghi vào sổ trước khi gọi `_apply_new_scaling()`. Nếu lần vẽ lại ném lỗi, lượt sau thấy "đã bằng nhau" và không thử lại liên tục mỗi 100 ms.

#### Minh họa: kéo cửa sổ từ màn hình 175% sang màn hình 100%

```text
t = 0,0 s   bấm giữ thanh tiêu đề, bắt đầu kéo                      dragging = True
t = 1,2 s   quá nửa cửa sổ sang màn hình 100%:  current = 1.0  ≠  đang áp dụng = 1.75
            → ghi _pending_windows[cửa sổ] = 1,2 ; CHƯA vẽ lại
t = 1,3 … 2,9 s   cứ 100 ms kiểm tra một lần, vẫn đang giữ chuột → bỏ qua
t = 3,0 s   thả chuột → lượt kiểm tra kế tiếp thấy dragging = False
            → window_dpi_scaling_dict[cửa sổ] = 1.0 → _apply_new_scaling()   (đúng MỘT lần)
            → lượt kiểm tra sau đó cách 1500 ms
```

Nếu người dùng kéo sang rồi kéo ngược về trước khi thả chuột, tới lúc thả `current` lại bằng tỉ lệ đang áp dụng: ghi nhận chờ bị xóa và không có lần vẽ lại nào. Di chuyển cửa sổ bằng bàn phím (Win + Shift + mũi tên) không giữ nút chuột nên được áp dụng ngay.

### Dòng 155–168 — `_check_dpi_scaling()` (tiếp): dọn ghi nhận, hẹn lượt kế tiếp

```python
    # Bỏ ghi nhận của những cửa sổ đã bị hủy
    for window in list(_pending_windows):           # ◄ không dọn thì từ điển này giữ mãi đối tượng cửa sổ đã đóng
        if window not in cls.window_widgets_dict:
            _pending_windows.pop(window, None)

    # Hẹn lượt kiểm tra kế tiếp trên một cửa sổ còn tồn tại (giống cách làm của thư viện)
    # ◄ vừa vẽ lại thì nghỉ 1500 ms, bình thường thì 100 ms (hai con số của thư viện)
    delay = cls.loop_pause_after_new_scaling if new_scaling_applied else cls.update_loop_interval
    for app in list(cls.window_widgets_dict.keys()):
        try:
            app.after(delay, cls.check_dpi_scaling)     # ◄ `cls.check_dpi_scaling` lúc này chính là hàm đang đọc (đã gắn vào lớp)
            return                                      # ◄ hẹn được trên một cửa sổ là đủ
        except Exception:  # pylint: disable=broad-except
            continue                                    # ◄ cửa sổ này đã bị hủy nên `after` ném lỗi: thử cửa sổ kế tiếp
    cls.update_loop_running = False     # ◄ không còn cửa sổ nào: báo cho thư viện biết vòng lặp đã dừng
```

Vòng kiểm tra không phải vòng `while` mà là chuỗi lời hẹn `after` nối đuôi nhau: mỗi lượt chạy xong lại hẹn lượt sau. Khi không còn cửa sổ nào để hẹn, cờ `update_loop_running` về `False`; thư viện xem cờ này mỗi lần có widget mới được tạo và tự khởi động lại chuỗi.

| Tình huống | Bản gốc của CustomTkinter 5.2.2 | Bản thay thế |
|---|---|---|
| Đang kéo cửa sổ qua ranh giới hai màn hình | Vẽ lại ngay giữa lúc kéo, có thể nhiều lần | Ghi nhận, chờ thả chuột (tối đa 8 giây), vẽ lại một lần |
| Một cửa sổ hoặc widget ném lỗi | Lỗi thoát ra ngoài, lượt sau không được hẹn → ngừng theo dõi DPI cho tới khi tắt chương trình | Ghi log rồi làm tiếp |
| Danh sách cửa sổ đổi giữa lúc duyệt | Duyệt thẳng trên từ điển → có thể ném `RuntimeError` | Duyệt trên bản sao |
| Widget đang ẩn | Co giãn tất cả ngay lập tức | Xếp hàng, làm dần ở nền |

### Dòng 171–205 — Bốn hàm phụ: widget còn sống không, tỉ lệ hiện hành, gọi an toàn, widget có đang ẩn không

```python
def _widget_is_gone(callback) -> bool:
    """Hàm co giãn này thuộc về một widget đã bị hủy hay không."""
    # ◄ với phương thức đã gắn đối tượng (`widget._set_scaling`), `__self__` chính là widget đó; hàm thường thì không có
    owner = getattr(callback, "__self__", None)
    if owner is None or not hasattr(owner, "winfo_exists"):    # ◄ hàm thường, hoặc chủ không phải widget Tk: coi như còn sống
        return False
    try:
        return not bool(owner.winfo_exists())       # ◄ `winfo_exists()` trả 0 khi widget đã bị hủy
    except Exception:  # pylint: disable=broad-except
        return True                                 # ◄ hỏi mà ném lỗi (ứng dụng đang tắt...) thì coi như đã hủy


def _scaling_values(cls, window):
    """(tỉ lệ widget, tỉ lệ cửa sổ) hiện hành của `window`."""
    if cls.deactivate_automatic_dpi_awareness:      # ◄ lập trình viên đã tắt việc theo DPI: chỉ còn hai hệ số tự đặt
        return cls.widget_scaling, cls.window_scaling
    dpi_scaling = cls.window_dpi_scaling_dict.get(window, 1)    # ◄ cửa sổ chưa có trong sổ thì coi là 100% (bản gốc tra thẳng, thiếu là KeyError)
    return dpi_scaling * cls.widget_scaling, dpi_scaling * cls.window_scaling


def _call_scaling_callback(callback, widget_scaling, window_scaling) -> None:
    try:
        callback(widget_scaling, window_scaling)    # ◄ mọi hàm co giãn của CustomTkinter đều nhận đúng hai số này
    except Exception:  # pylint: disable=broad-except
        logger.exception("Lỗi khi co giãn một widget theo tỉ lệ DPI mới")    # ◄ ghi kèm vết lỗi rồi đi tiếp sang widget sau


def _is_hidden_widget(callback, window) -> bool:
    """Hàm co giãn này thuộc một widget hiện KHÔNG nhìn thấy (trang đang ẩn, menu chưa mở...)."""
    owner = getattr(callback, "__self__", None)
    # ◄ hàm thường, hàm của CHÍNH cửa sổ, hoặc chủ không phải widget: không bao giờ hoãn
    if owner is None or owner is window or not hasattr(owner, "winfo_viewable"):
        return False
    try:
        return not bool(owner.winfo_viewable())     # ◄ `winfo_viewable()` là 1 khi widget VÀ mọi widget cha của nó đều đang hiển thị
    except Exception:  # pylint: disable=broad-except
        return False                                # ◄ không hỏi được thì cứ co giãn ngay cho chắc
```

Hai trường hợp "không bao giờ hoãn" đều có lý do:

- **Hàm thường (không có `__self__`).** Ví dụ `on_scaling_changed` mà `src/gui/theme.py` đăng ký — nó là hàm lồng trong `apply_ttk_theme()`, không thuộc widget nào. Nó được gọi ngay nên bảng ttk đổi cỡ chữ cùng lúc với phần còn lại.
- **Hàm của chính cửa sổ (`owner is window`).** Hàm này đổi kích thước cửa sổ theo tỉ lệ mới (cửa sổ 1600×800 "ở 100%" chiếm 2800×1400 điểm ảnh ở 175%). Nó phải chạy ngay kể cả khi cửa sổ đang ẩn ở khay hệ thống — lúc đó `winfo_viewable()` của cửa sổ là 0.

### Dòng 208–238 — `_run_scaling_callbacks()`: thấy thì làm ngay, ẩn thì xếp hàng

```python
def _run_scaling_callbacks(cls, window) -> None:
    """
    Gọi hàm co giãn của các widget thuộc `window`:
    - Widget ĐANG NHÌN THẤY được co giãn ngay; widget đang ẩn (các trang chưa mở, menu thả xuống...)
      được xếp hàng và xử lý dần ở nền từng lát vài mili giây -> thời gian giao diện bị chặn chỉ
      phụ thuộc vào phần đang hiển thị chứ không phải toàn bộ ứng dụng.
    - Hàm của widget đã bị hủy được gỡ khỏi danh sách (thư viện bỏ sót, xem _fix_dropdown_menu_leak).
    - Một widget lỗi không làm dừng việc co giãn các widget còn lại (bản gốc: lỗi ở một widget làm
      cả giao diện bị co giãn dở dang và vòng theo dõi DPI dừng hẳn).
    """
    callbacks = cls.window_widgets_dict.get(window)     # ◄ danh sách hàm co giãn của cửa sổ — chính danh sách của thư viện, không phải bản sao
    if not callbacks:
        return
    widget_scaling, window_scaling = _scaling_values(cls, window)

    pending: Deque[Callable] = deque()                  # ◄ hàng đợi mới cho các widget đang ẩn
    for callback in list(callbacks):                    # ◄ duyệt bản sao vì bên dưới có gỡ phần tử khỏi danh sách gốc
        if _widget_is_gone(callback):
            try:
                callbacks.remove(callback)              # ◄ gỡ khỏi sổ của thư viện: widget đã hủy được giải phóng, lần sau không bị gọi nữa
            except ValueError:
                pass
            continue
        if _is_hidden_widget(callback, window):
            pending.append(callback)                    # ◄ đang ẩn: để dành
            continue
        _call_scaling_callback(callback, widget_scaling, window_scaling)    # ◄ đang thấy: co giãn ngay

    # Lượt mới thay thế hàng đợi cũ (hàng đợi cũ là tập con của lượt này)
    _deferred_callbacks[window] = pending
    _schedule_deferred(cls, window)                     # ◄ hẹn lượt xử lý đầu tiên sau 12 ms (hàng đợi rỗng thì không hẹn)
```

**Vì sao viết như vậy.** Hàm co giãn của một widget CustomTkinter không rẻ: nó đặt lại kích thước, đặt lại vị trí trong lưới với khoảng đệm mới, vẽ lại hình (góc bo, viền). Chương trình giữ mọi trang đã mở trong bộ nhớ (chỉ ẩn bằng `grid_forget()`), nên số widget đang ẩn thường gấp nhiều lần số widget đang thấy. Bản gốc co giãn tất cả trong một hơi và giao diện đứng hình suốt thời gian đó. Ở đây người dùng chỉ phải chờ phần đang nhìn thấy; phần ẩn được trả nợ dần.

"Hàng đợi cũ là tập con của lượt này": nếu lần đổi tỉ lệ trước còn nợ vài widget thì các widget đó vẫn nằm trong danh sách `callbacks` và vừa được xét lại ở vòng lặp trên, nên bỏ hàng đợi cũ không làm sót ai.

### Dòng 241–274 — `_schedule_deferred()` và `_process_deferred()`: trả nợ dần, mỗi lượt 6 mili giây

```python
def _schedule_deferred(cls, window) -> None:
    if not _deferred_callbacks.get(window):             # ◄ không có hàng đợi, hoặc hàng đợi rỗng
        _deferred_callbacks.pop(window, None)           # ◄ xóa mục rỗng để từ điển không giữ đối tượng cửa sổ
        return
    try:
        window.after(_DEFERRED_INTERVAL_MS, lambda: _process_deferred(cls, window))    # ◄ 12 ms nữa làm một lượt; `lambda` gói sẵn hai tham số
    except Exception:  # pylint: disable=broad-except
        _deferred_callbacks.pop(window, None)   # Cửa sổ đã bị hủy


# ◄ dấu `*` đứng riêng trong danh sách tham số: tham số sau nó chỉ được truyền theo tên (`everything=True`)
def _process_deferred(cls, window, *, everything: bool = False) -> None:
    """Co giãn tiếp các widget đang ẩn: mỗi lượt chỉ làm trong một lát thời gian ngắn."""
    queue = _deferred_callbacks.get(window)
    if not queue:                                       # ◄ đã có người làm hết (ví dụ `flush_pending_scaling()`): không còn gì để làm
        _deferred_callbacks.pop(window, None)
        return
    try:
        if not window.winfo_exists():                   # ◄ cửa sổ đã đóng trong lúc chờ: bỏ cả hàng đợi
            _deferred_callbacks.pop(window, None)
            return
    except Exception:  # pylint: disable=broad-except
        _deferred_callbacks.pop(window, None)
        return

    widget_scaling, window_scaling = _scaling_values(cls, window)    # ◄ lấy tỉ lệ HIỆN HÀNH, không phải tỉ lệ lúc xếp hàng
    deadline = time.perf_counter() + _DEFERRED_SLICE_SECONDS         # ◄ `perf_counter()`: đồng hồ chính xác cao để đo khoảng ngắn; hạn = bây giờ + 6 ms
    while queue and (everything or time.perf_counter() < deadline):  # ◄ còn việc VÀ (được lệnh làm hết HOẶC chưa quá hạn)
        callback = queue.popleft()                      # ◄ lấy hàm ở đầu hàng
        if not _widget_is_gone(callback):               # ◄ widget có thể đã bị hủy trong lúc xếp hàng
            _call_scaling_callback(callback, widget_scaling, window_scaling)
    if queue:
        _schedule_deferred(cls, window)                 # ◄ còn nợ: hẹn lượt sau
    else:
        _deferred_callbacks.pop(window, None)           # ◄ hết nợ: xóa mục của cửa sổ
```

Nhịp làm việc trên luồng giao diện trông như sau:

```text
[ 6 ms co giãn ][ 12 ms: nhận chuột, phím, vẽ lại ][ 6 ms co giãn ][ 12 ms ... ]  ...  tới khi hàng đợi rỗng
```

- Hạn 6 ms được xét TRƯỚC mỗi hàm, không ngắt giữa chừng một hàm. Mỗi lượt vì thế làm ít nhất một hàm (luôn có tiến triển), và một widget nặng có thể làm lượt đó dài hơn 6 ms.
- Lời hẹn `after` ở đây không được ghi sổ để hủy. Không cần: mỗi lượt đều tự kiểm tra cửa sổ còn tồn tại và hàng đợi còn việc trước khi làm.
- Hàng đợi giữ tham chiếu tới widget (qua hàm co giãn) cho tới khi tới lượt, nên một trang bị hủy ngay sau khi đổi DPI có thể nán lại trong bộ nhớ thêm chốc lát — tối đa tới khi hàng đợi được xử lý xong.

### Dòng 277–301 — `flush_pending_scaling()` và hai hàm thay thế gắn vào `ScalingTracker`

```python
def flush_pending_scaling(widget) -> None:
    """
    Hoàn tất ngay việc co giãn còn xếp hàng của cửa sổ chứa `widget`.
    Gọi trước khi đưa một trang đang ẩn ra hiển thị để trang không hiện lên với tỉ lệ cũ.
    """
    tracker = getattr(ctk, "ScalingTracker", None)
    if tracker is None or not _deferred_callbacks:      # ◄ trường hợp thường gặp nhất: không ai nợ gì → thoát ngay, gần như không tốn gì
        return
    try:
        window = tracker.get_window_root_of_widget(widget)    # ◄ lần ngược `widget.master` cho tới cửa sổ chứa nó
    except Exception:  # pylint: disable=broad-except
        return
    if window in _deferred_callbacks:
        _process_deferred(tracker, window, everything=True)   # ◄ làm một hơi hết hàng đợi của cửa sổ, không theo lát 6 ms


def _update_scaling_callbacks_for_window(cls, window) -> None:
    """Bản thay thế ScalingTracker.update_scaling_callbacks_for_window (chịu lỗi)."""
    _run_scaling_callbacks(cls, window)


def _update_scaling_callbacks_all(cls) -> None:
    """Bản thay thế ScalingTracker.update_scaling_callbacks_all (chịu lỗi)."""
    for window in list(cls.window_widgets_dict):        # ◄ thư viện gọi hàm này khi mã gọi `ctk.set_widget_scaling()`/`set_window_scaling()`
        _run_scaling_callbacks(cls, window)
```

#### Ví dụ gọi `flush_pending_scaling()` trong dự án (`App.show_nav()` ở `src/main.py`)

```python
flush_pending_scaling(self)
frame = self.frames[nav_name]
# Hàng 1: ngay dưới thanh trên cùng (hàng 0)
frame.grid(row=1, column=1, sticky="nsew")
```

Thứ tự là mấu chốt: làm nốt việc co giãn KHI trang còn ẩn, rồi mới đưa trang lên. Hàng đợi không chia theo trang nên lời gọi này làm hết phần nợ của cả cửa sổ; người dùng chỉ phải chờ một lần, ngay lần chuyển trang đầu tiên sau khi đổi màn hình. Ba nơi khác tự ẩn/hiện khung con cũng gọi y như vậy: `DatabasePage` (`src/gui/database_window.py`), `DatabaseAdminFrame` (`src/gui/backup_page/database_admin_frame.py`), `MonitorFrame` (`src/gui/backup_page/monitor_frame.py`).

### Dòng 304–330 — `_fix_dropdown_menu_leak()`: vá lỗi rò rỉ của menu thả xuống

```python
def _fix_dropdown_menu_leak() -> None:
    """
    Sửa lỗi rò rỉ của CustomTkinter 5.2.2: DropdownMenu (menu thả xuống của CTkComboBox/CTkOptionMenu)
    khi bị hủy KHÔNG gỡ hàm co giãn của nó khỏi ScalingTracker. Hậu quả:
    - mỗi lần đăng xuất/hủy trang, toàn bộ đối tượng của trang đó bị giữ lại trong bộ nhớ;
    - lần đổi DPI kế tiếp gọi vào widget đã hủy -> TclError.
    """
    try:
        # ◄ import đặt trong hàm và trong `try`: đây là đường dẫn NỘI BỘ của thư viện, phiên bản khác có thể không còn
        from customtkinter.windows.widgets.core_widget_classes.dropdown_menu import DropdownMenu
        from customtkinter.windows.widgets.scaling import CTkScalingBaseClass
    except ImportError:
        return                                          # ◄ không tìm thấy thì thôi, không vá
    if getattr(DropdownMenu, "_scaling_leak_fixed", False):    # ◄ đã vá rồi: không bọc thêm một lớp nữa
        return
    original_destroy = DropdownMenu.destroy             # ◄ giữ lại hàm hủy gốc của thư viện

    def destroy(self):                                  # ◄ hàm hủy mới: làm việc cũ, rồi làm thêm phần thư viện bỏ sót
        try:
            original_destroy(self)
        finally:
            try:
                CTkScalingBaseClass.destroy(self)       # ◄ gỡ hàm `_set_scaling` của menu khỏi sổ của ScalingTracker
            except Exception:  # pylint: disable=broad-except
                pass

    DropdownMenu.destroy = destroy                      # ◄ thay hàm hủy của LỚP: mọi menu thả xuống đều dùng hàm mới
    # ◄ đánh dấu ngay trên lớp DropdownMenu là đã vá
    DropdownMenu._scaling_leak_fixed = True  # pylint: disable=protected-access
```

Vì sao một menu nhỏ lại giữ cả trang trong bộ nhớ: sổ của `ScalingTracker` giữ hàm `menu._set_scaling` → hàm này giữ đối tượng menu → menu giữ ô chọn chứa nó (`master`) → ô chọn giữ khung cha → ... → giữ cả trang cùng mọi dữ liệu trang đang nắm. Python chỉ giải phóng một đối tượng khi không còn ai trỏ tới, nên chừng nào hàm còn nằm trong sổ thì cả chuỗi còn sống. Trang nào có `CTkComboBox` hoặc `CTkOptionMenu` đều dính, và mỗi lần đăng xuất rồi đăng nhập lại rò thêm một bản.

Bản vá có hai lớp phòng thủ: ở đây (gỡ đúng lúc hủy) và ở `_run_scaling_callbacks()` (gặp hàm của widget đã hủy thì gỡ). Bài kiểm thử `DpiHelperTests.test_destroyed_dropdowns_do_not_leak_scaling_callbacks` trong `tests/test_gui_smoke.py` canh lỗi này.

### Dòng 333–351 — `install_smooth_dpi_scaling()`: cài các thay đổi vào CustomTkinter

```python
def install_smooth_dpi_scaling() -> bool:
    """
    Thay cách CustomTkinter phản ứng khi cửa sổ sang màn hình có DPI khác.
    Gọi một lần TRƯỚC khi tạo cửa sổ đầu tiên. Trả True nếu đã cài (hoặc đã cài từ trước).
    """
    tracker = getattr(ctk, "ScalingTracker", None)      # ◄ lấy lớp nội bộ; phiên bản thư viện không còn tên này thì được None
    if tracker is None:
        return False
    if getattr(tracker, _INSTALLED_FLAG, False):        # ◄ đã cài từ trước (gọi lần hai): không cài chồng
        return True
    if not all(hasattr(tracker, name) for name in _REQUIRED_ATTRIBUTES):    # ◄ thiếu bất kỳ thành phần nào trong danh sách ở dòng 42–47
        logger.warning("Phiên bản CustomTkinter không tương thích; giữ cách xử lý DPI mặc định")
        return False
    _fix_dropdown_menu_leak()
    # ◄ `classmethod(hàm)`: bọc hàm thường thành phương thức của LỚP, để khi được gọi nó nhận chính lớp làm tham số đầu (`cls`)
    tracker.update_scaling_callbacks_for_window = classmethod(_update_scaling_callbacks_for_window)
    tracker.update_scaling_callbacks_all = classmethod(_update_scaling_callbacks_all)
    tracker.check_dpi_scaling = classmethod(_check_dpi_scaling)    # ◄ từ đây vòng kiểm tra 100 ms của thư viện chạy bản thay thế
    setattr(tracker, _INSTALLED_FLAG, True)             # ◄ đánh dấu đã cài ngay trên lớp ScalingTracker
    return True
```

Nơi gọi duy nhất trong chương trình là hai dòng đầu của `App.__init__` (`src/main.py`): `install_smooth_dpi_scaling()` rồi mới `super().__init__()` (tạo cửa sổ). Cài trước để ngay lượt kiểm tra DPI đầu tiên đã là bản thay thế, và để bản vá menu thả xuống có hiệu lực trước khi có ô chọn nào bị hủy. `App` không dùng giá trị trả về: nếu thư viện không tương thích, chương trình vẫn chạy với cách xử lý mặc định và chỉ để lại một dòng cảnh báo trong log.

Việc kiểm tra `_REQUIRED_ATTRIBUTES` chỉ bảo đảm các TÊN còn tồn tại. Nếu một phiên bản sau giữ tên nhưng đổi ý nghĩa thì không có gì báo — xem mục lưu ý ở cuối.

### Dòng 354–383 — `hide_grid_widget()`: ẩn widget và nhớ vị trí

```python
# -----------------------------------------------------------------------------
# Ẩn/hiện widget đặt bằng grid mà không bị CustomTkinter tự hiện lại khi đổi DPI
# -----------------------------------------------------------------------------

def hide_grid_widget(widget) -> None:
    """
    Ẩn widget đang đặt bằng grid và ghi nhớ vị trí để show_grid_widget() đặt lại.
    Dùng thay cho `widget.grid_remove()` (xem giải thích ở đầu tệp).
    """
    try:
        # ◄ `winfo_manager()`: tên bộ xếp chỗ đang quản lý widget ("grid", "pack", "place"), chuỗi rỗng nếu đang không được xếp
        if widget.winfo_manager() != "grid":
            return                                      # ◄ không đặt bằng grid, hoặc đã ẩn rồi: không làm gì và KHÔNG ghi đè vị trí đã nhớ
        info = widget.grid_info()                       # ◄ trạng thái thực tế trong lưới: row, column, sticky, padx... (khoảng đệm là số ĐÃ nhân tỉ lệ)
    except Exception:  # pylint: disable=broad-except
        return                                          # ◄ widget đã bị hủy...: bỏ qua
    # Vị trí trong lưới lấy từ trạng thái thực tế của widget
    # ◄ "dict comprehension": tạo từ điển mới chỉ gồm năm khóa vị trí, khóa nào có trong `info` mới lấy
    options = {key: info[key] for key in ("row", "column", "rowspan", "columnspan", "sticky")
               if key in info}
    # ◄ thuộc tính nội bộ của widget CustomTkinter: lệnh grid/pack/place gần nhất kèm tham số GỐC của nó
    remembered = getattr(widget, "_last_geometry_manager_call", None)
    if isinstance(remembered, dict) and isinstance(remembered.get("kwargs"), dict):
        # Widget CustomTkinter: khoảng đệm phải lấy giá trị GỐC (chưa nhân tỉ lệ) mà nơi gọi đã truyền,
        # vì grid() của thư viện sẽ tự nhân tỉ lệ thêm một lần nữa.
        padding_source = remembered["kwargs"]
    else:
        padding_source = info                           # ◄ widget Tk/ttk thường: grid() của nó không nhân tỉ lệ, dùng luôn số thực tế
    for key in ("padx", "pady", "ipadx", "ipady"):
        if key in padding_source:
            options[key] = padding_source[key]
    setattr(widget, "_hidden_grid_options", options)    # ◄ cất "địa chỉ cũ" ngay trên widget để show_grid_widget() dùng lại
    widget.grid_forget()                                # ◄ gỡ khỏi lưới; với widget CustomTkinter lệnh này còn xóa lệnh grid đã nhớ
```

#### Vì sao `grid_remove()` bị "tự hiện lại" (trích rút gọn từ `ctk_base_class.py` của CustomTkinter 5.2.2)

```python
def grid(self, **kwargs):
    self._last_geometry_manager_call = {"function": super().grid, "kwargs": kwargs}   # nhớ lệnh grid gần nhất
    return super().grid(**self._apply_argument_scaling(kwargs))

def grid_forget(self):
    self._last_geometry_manager_call = None                                           # quên
    return super().grid_forget()

def _set_scaling(self, new_widget_scaling, new_window_scaling):                       # chạy khi đổi tỉ lệ
    ...
    if self._last_geometry_manager_call is not None:                                  # còn nhớ → gọi lại grid(...)
        self._last_geometry_manager_call["function"](**self._apply_argument_scaling(self._last_geometry_manager_call["kwargs"]))
```

Thư viện gọi lại lệnh `grid` cuối cùng để khoảng đệm (`padx`, `pady`) được nhân theo tỉ lệ mới. `grid_forget()` có xóa trí nhớ đó, còn `grid_remove()` thì thư viện không viết lại nên trí nhớ vẫn còn → lần đổi DPI kế tiếp, widget đang ẩn bị `grid` trở lại. Ví dụ dễ thấy: nút điều hướng của mục mà tài khoản không có quyền bỗng hiện ra sau khi kéo cửa sổ sang màn hình khác.

Cũng vì thư viện tự nhân tỉ lệ nên phải cất khoảng đệm GỐC. Ví dụ `src/gui/top_bar.py` đặt `self.user_label.grid(row=0, column=1, padx=(0, 6), ipadx=6)`. Ở màn hình 175%, `grid_info()` báo `padx` khoảng `(0, 10)` hoặc `(0, 11)` điểm ảnh; đưa con số đó trở lại `grid()` của CustomTkinter thì nó bị nhân 1,75 lần nữa thành khoảng 18–19. Lấy `(0, 6)` từ `_last_geometry_manager_call["kwargs"]` thì kết quả đúng ở mọi tỉ lệ.

### Dòng 386–395 — `show_grid_widget()`: hiện lại ở vị trí cũ

```python
def show_grid_widget(widget) -> None:
    """Hiện lại widget đã ẩn bằng hide_grid_widget() ở đúng vị trí cũ."""
    options = getattr(widget, "_hidden_grid_options", None)    # ◄ "địa chỉ cũ" do hide_grid_widget() cất
    if options is None:
        return                                          # ◄ chưa từng được ẩn bằng hide_grid_widget(): không làm gì (nó vốn đang hiện)
    try:
        if widget.winfo_manager() == "":                # ◄ chỉ đặt lại khi widget đang không được bộ xếp chỗ nào quản lý
            widget.grid(**options)                      # ◄ `**options`: bung từ điển thành tham số theo tên — grid(row=..., column=..., padx=...)
    except Exception:  # pylint: disable=broad-except
        logger.exception("Không hiện lại được widget")
```

#### Ví dụ dùng cặp ẩn/hiện trong dự án (`src/gui/login_gui.py`)

```python
self.progress.grid(row=9, column=0, padx=20, pady=5, sticky="ew")   # đặt vị trí MỘT lần lúc dựng giao diện
hide_grid_widget(self.progress)                                      # ẩn ngay từ đầu
...
show_grid_widget(self.progress)                                      # đang xác thực: hiện lại đúng chỗ cũ
...
hide_grid_widget(self.progress)                                      # xong: ẩn đi
```

Cả hai hàm gọi lặp bao nhiêu lần cũng được: ẩn một widget đang ẩn, hay hiện một widget đang hiện, đều không làm gì. `NavigationBar.apply_permissions()` (`src/gui/navigation.py`) dựa vào điều này — nó gọi `show_grid_widget()` cho mọi nút được phép mà không cần biết nút đang ẩn hay hiện.

**Tóm tắt luồng chạy**

- Khởi động: `App.__init__` → `install_smooth_dpi_scaling()` → kiểm tra thư viện có đủ thành phần → vá `DropdownMenu.destroy` → gắn ba hàm thay thế vào `ScalingTracker`.
- Cứ 100 ms: `_check_dpi_scaling()` hỏi Windows tỉ lệ của từng cửa sổ; không đổi thì hẹn lượt sau.
- Tỉ lệ đổi trong lúc đang giữ chuột: ghi vào `_pending_windows` và chờ (tối đa 8 giây).
- Thả chuột: `_apply_new_scaling()` làm mờ cửa sổ → `_run_scaling_callbacks()` co giãn ngay widget đang thấy, xếp hàng widget đang ẩn → gọi hàm nghe → `update_idletasks()` → hiện rõ lại.
- Ở nền: `_process_deferred()` cứ 12 ms làm 6 ms cho tới khi hết hàng đợi.
- Trước khi đưa một trang đang ẩn lên: `flush_pending_scaling()` làm nốt phần còn nợ.
- Ẩn/hiện từng widget: `hide_grid_widget()` cất vị trí rồi `grid_forget()`; `show_grid_widget()` gọi lại `grid()` với vị trí đã cất.

**Lưu ý khi sửa tệp này**

- Tệp bám vào cấu trúc bên trong của CustomTkinter 5.2.2. Khi nâng phiên bản thư viện, hãy đọc lại `scaling_tracker.py` của bản mới và chạy hai bài kiểm thử `DpiHelperTests` trong `tests/test_gui_smoke.py`; thiếu tên thì tệp tự bỏ qua (có cảnh báo trong log), còn tên giữ nguyên mà hành vi đổi thì không có gì báo.
- Thêm chỗ tự ẩn/hiện trang hay khung con mới: gọi `flush_pending_scaling(self)` ngay trước `grid(...)`, nếu không trang có thể hiện lên với kích thước của tỉ lệ cũ trong chốc lát sau khi đổi màn hình.
- Với widget CustomTkinter, không dùng `grid_remove()`; dùng cặp hàm ở cuối tệp. Tệp `src/gui/sonla_window.py` (hiện không được tệp nào nhập) vẫn còn `grid_remove()`; nếu đưa trang đó vào dùng thì phải đổi. `hide_grid_widget()` không nhớ tùy chọn `in_`, nên không dùng cho widget được đặt vào khung khác với cha của nó.
- Hàm đăng ký bằng `add_scaling_listener()` chỉ được gọi khi vòng kiểm tra phát hiện đổi DPI; lời gọi `ctk.set_widget_scaling()` không kích hoạt chúng.

---

## `src/gui/app_toplevel.py`

**Vai trò.** Lớp `AppToplevel` là lớp cha của mọi cửa sổ phụ có thanh tiêu đề trong ứng dụng: cửa sổ đăng nhập `LoginWindow` (`src/gui/login_gui.py`), hộp thoại `DatabaseSetupDialog` (`src/gui/db_setup_dialog.py`) và hộp thoại `CreateAccountDialog` (`src/gui/home_window.py`). Nó kế thừa `CTkToplevel` của CustomTkinter và chặn bốn việc thư viện tự làm khiến cửa sổ "nháy" khi mở. Tệp không chứa nghiệp vụ; một cửa sổ phụ mới chỉ cần kế thừa lớp này và gọi `present()` ở dòng cuối của `__init__`. Cuối tệp có `AppInputDialog`, hộp thoại hỏi một dòng chữ dựng sẵn trên lớp này; nút "Đổi tên" của trang Trò chuyện (`src/gui/chat_window.py`) dùng nó.

**Lỗi mà tệp này sửa.** Khi các hộp thoại còn dùng thẳng `CTkToplevel`, bấm "Thêm tài khoản" ở trang chủ thì thấy một cửa sổ kiểu Tk hiện ra, biến mất, rồi một cửa sổ CustomTkinter xuất hiện ở chỗ khác và đổi icon thêm lần nữa. Số đo trên Windows 11, giao diện tối, CustomTkinter 5.2.2 (mốc thời gian tính từ lúc bấm nút):

| Người dùng thấy | Dùng thẳng `CTkToplevel` | Kế thừa `AppToplevel` |
|---|---|---|
| Số lần cửa sổ hiện ra | 2: hiện ở ~134 ms, biến mất ở ~191 ms, hiện lại ở ~278 ms | 1 |
| Vị trí và kích thước | 2: lần đầu ở chỗ Windows tự chọn, lần sau mới ra giữa cửa sổ chính | 1: đúng chỗ ngay từ đầu |
| Icon trên thanh tiêu đề | 3: lông vũ của Tk, rồi icon CustomTkinter, tới ~427 ms mới là icon ứng dụng | 1: icon ứng dụng |
| Thanh tiêu đề lúc mới hiện | sáng, dù đang dùng giao diện tối | đúng theo giao diện |
| Nội dung lúc mới hiện | chưa vẽ | đã vẽ đủ |

Cột bên phải được giữ bằng bộ kiểm thử `tests/test_gui_app_toplevel.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–35 | Bốn việc của CustomTkinter gây nháy, cách lớp này xử lý, cách dùng |
| Import, `logger` | 36–51 | Thư viện chuẩn, CustomTkinter, đường dẫn icon |
| Hằng số | 53–60 | Tên icon của thư viện, mã thuộc tính thanh tiêu đề tối, thời gian chờ tối đa |
| `AppToplevel.__init__()` | 63–80 | Tạo cửa sổ ở trạng thái ẩn, đặt icon của ứng dụng |
| `destroy()` | 82–85 | Hủy lệnh hẹn còn chờ rồi đóng |
| `wm_iconbitmap()`, `iconbitmap` | 87–94 | Từ chối icon mặc định của CustomTkinter |
| `focus_get()`, `resizable()` | 96–117 | Không cho thư viện giật con trỏ; không cho nó ẩn/hiện lại cửa sổ |
| `present()` | 119–164 | Đặt vị trí, cửa sổ cha, màu thanh tiêu đề rồi cho hiện |
| `_apply_titlebar_color()` | 166–183 | Thanh tiêu đề sáng/tối theo giao diện |
| `_hide_until_painted()` | 185–200 | Trong suốt cho tới khi vẽ xong lần đầu |
| `_on_first_expose()`, `_reveal_on_next_idle()`, `_stop_listening_for_expose()` | 202–220 | Nhận biết lúc Tk vẽ xong |
| `_cancel_reveal_jobs()`, `_reveal()` | 222–240 | Hủy lệnh hẹn; trả cửa sổ về đục |
| `AppInputDialog.__init__()` | 243–279 | Hộp thoại hỏi một dòng chữ: nhãn, ô nhập, hai nút, phím Enter/Esc |
| `_accept()`, `_cancel()`, `get_input()` | 281–292 | Ghi nhận hoặc hủy; chờ hộp thoại đóng rồi trả kết quả |

### Dòng 1–35 — Docstring: vì sao cần lớp này và cách dùng

```python
"""
Cửa sổ phụ dùng chung của ứng dụng (hộp thoại, cửa sổ đăng nhập): mở MỘT lần, đúng chỗ, đúng icon.

Vấn đề của CustomTkinter 5.2.2
------------------------------
Dùng thẳng `CTkToplevel` thì cửa sổ "nháy" khi mở, vì thư viện lần lượt làm các việc sau:

1. Tạo xong 5 ms là cho cửa sổ hiện ra, trong khi nội dung còn chưa được sắp xếp: người dùng thấy
   một cửa sổ Tk với thanh tiêu đề sáng và icon lông vũ mặc định, ở vị trí do Windows tự chọn.
2. Mỗi lần gọi `resizable()`, 10 ms sau thư viện ẩn cửa sổ đi rồi hiện lại để đổi màu thanh tiêu đề
   -> cửa sổ biến mất rồi xuất hiện lại (lúc này mới ra dáng CustomTkinter).
3. 200 ms sau khi tạo, thư viện đặt icon của CustomTkinter lên thanh tiêu đề, đè lên icon của
   ứng dụng.
4. Lúc tạo, thư viện nhớ ô đang giữ con trỏ nhập liệu ở cửa sổ cũ và 10 ms sau trả con trỏ về đó
   -> hộp thoại vừa mở bị mất con trỏ.

Ngoài ra, mọi cửa sổ Tk vừa hiện đều trống trong vài chục mili giây đầu (Windows cho hiện khung
trước, Tk vẽ nội dung sau); ở giao diện tối còn thấy nền trắng lóe lên.

Lớp `AppToplevel` giữ cửa sổ ẨN trong suốt lúc dựng nội dung. `present()` đặt vị trí, màu thanh tiêu
đề, cho cửa sổ hiện ở dạng trong suốt hoàn toàn, chờ Tk vẽ xong lần đầu rồi mới trả về đục: người
dùng chỉ thấy cửa sổ xuất hiện một lần, đã đủ nội dung. Icon của ứng dụng được đặt ngay từ đầu và
không bị thư viện đè lên.

Cách dùng
---------
    class MyDialog(AppToplevel):
        def __init__(self, master):
            super().__init__(master)
            self.title("Tiêu đề")
            ...                                   # dựng toàn bộ nội dung
            self.present(center_on=master, modal=True, focus=self.first_entry)   # LUÔN là dòng cuối

Quên gọi `present()` thì cửa sổ không bao giờ hiện. Hỏi một dòng chữ: dùng sẵn `AppInputDialog`.
"""
```

Docstring ghi lại đúng bốn hành vi của `CTkToplevel` (tệp `windows/ctk_toplevel.py` của CustomTkinter 5.2.2) mà lớp này phải chặn. Cả bốn đều là lệnh `after()` do thư viện tự hẹn, nên không thể tắt bằng tham số; cách chặn là ghi đè đúng hàm mà lệnh hẹn đó sẽ gọi. Hai dòng cuối là quy ước sử dụng: `present()` luôn là dòng cuối của `__init__`.

### Dòng 36–51 — Import và logger

```python
from __future__ import annotations                              # ◄ cho phép ghi kiểu dữ liệu mà không bị tính ngay lúc nạp tệp

import ctypes                                                   # ◄ gọi hàm của Windows (user32.dll, dwmapi.dll) để đổi màu thanh tiêu đề
import logging
import os                                                       # ◄ `os.path.basename()`: lấy tên tệp từ một đường dẫn
import sys                                                      # ◄ `sys.platform`: biết đang chạy trên Windows hay không
import tkinter                                                  # ◄ `tkinter.Toplevel`, `tkinter.Misc`: lớp gốc của Tk, dùng để gọi thẳng và để ghi kiểu
from tkinter import TclError                                    # ◄ lỗi Tk ném ra khi cửa sổ/lệnh không còn hợp lệ
from typing import List, Optional

import customtkinter as ctk                                     # ◄ `ctk.CTkToplevel` là lớp cha

from utils.constants import IMAGE                               # ◄ bảng đường dẫn ảnh; ở đây chỉ lấy `ICO_IMG`
from utils.resource import resource_path                        # ◄ đổi đường dẫn tài nguyên thành tuyệt đối, đúng cả khi đã đóng gói exe

logger = logging.getLogger(__name__)                            # ◄ logger tên "gui.app_toplevel"
```

### Dòng 53–60 — Ba hằng số

```python
# Tên tệp icon mà CustomTkinter tự đặt cho mọi CTkToplevel sau khi tạo 200 ms
CTK_DEFAULT_ICON = "CustomTkinter_icon_Windows.ico"             # ◄ so với tên tệp mà thư viện truyền vào `iconbitmap()`
# Thuộc tính của Windows bật thanh tiêu đề tối (DWMWA_USE_IMMERSIVE_DARK_MODE); 19 là số cũ của
# Windows 10 trước bản 20H1
_DARK_TITLEBAR_ATTRIBUTES = (20, 19)                            # ◄ thử số 20 trước; Windows không nhận thì thử số 19
# Cửa sổ trong suốt chờ Tk vẽ xong lần đầu; quá bấy nhiêu mili giây mà chưa có yêu cầu vẽ nào thì
# vẫn cho hiện
REVEAL_TIMEOUT_MS = 300                                         # ◄ tên không có dấu `_` đầu: bộ kiểm thử đổi giá trị này để thử lối dự phòng
```

`_DARK_TITLEBAR_ATTRIBUTES` là mã của thuộc tính "thanh tiêu đề tối" trong hàm `DwmSetWindowAttribute` của Windows. Windows 11 và Windows 10 từ bản 20H1 dùng số 20; các bản Windows 10 cũ hơn dùng số 19. CustomTkinter cũng thử theo đúng thứ tự này.

### Dòng 63–80 — Lớp `AppToplevel` và `__init__()`: tạo cửa sổ ở trạng thái ẩn

```python
class AppToplevel(ctk.CTkToplevel):                             # ◄ kế thừa `CTkToplevel`: vẫn là cửa sổ CustomTkinter, chỉ đổi cách xuất hiện
    """Cửa sổ phụ của ứng dụng: ẩn trong lúc dựng, `present()` cho hiện một lần duy nhất."""

    def __init__(self, master=None, **kwargs):                  # ◄ `**kwargs`: chuyển nguyên các tham số khác (ví dụ `fg_color`) cho `CTkToplevel`
        # Phải có trước super().__init__(): focus_get() và resizable() bên dưới đọc cờ này
        self._presented = False                                 # ◄ False = `present()` chưa được gọi
        self._revealed = False                                  # ◄ False = cửa sổ còn (hoặc sẽ còn) trong suốt
        self._expose_binding: Optional[str] = None              # ◄ mã của hàm nghe `<Expose>`, để gỡ đúng hàm đó
        # Mã các lệnh after()/after_idle() đang chờ, để hủy nếu cửa sổ bị đóng trước khi chúng chạy
        self._reveal_jobs: List[str] = []
        super().__init__(master, **kwargs)                      # ◄ tạo cửa sổ Tk; bên trong, thư viện đã gọi `focus_get()` của lớp này
        # CTkToplevel vừa ẩn cửa sổ để đổi màu thanh tiêu đề và hẹn 5 ms sau cho hiện lại. Gọi
        # withdraw() của chính nó để nó hiểu "cứ để ẩn": cửa sổ chỉ hiện khi present() được gọi.
        self.withdraw()                                         # ◄ `withdraw()` của `CTkToplevel`: ẩn cửa sổ VÀ ghi nhớ là người lập trình muốn ẩn
        try:
            super().wm_iconbitmap(resource_path(IMAGE["ICO_IMG"]))  # ◄ `super()`: gọi thẳng bản của lớp cha, không qua bộ lọc ở dòng 88
        except (TclError, OSError, TypeError):                  # ◄ tệp icon thiếu, hỏng hoặc đường dẫn là None
            logger.warning("Không đặt được icon cho cửa sổ %s", type(self).__name__)  # ◄ icon chỉ để đẹp: ghi cảnh báo, cửa sổ vẫn dùng được
```

Thứ tự các dòng ở đây có lý do:

- Bốn thuộc tính riêng (dòng 68–72) phải được gán TRƯỚC `super().__init__()`. Trong lúc khởi tạo, `CTkToplevel` gọi `self.focus_get()`; vì `self` là một `AppToplevel`, lời gọi đó chạy vào hàm ở dòng 96 và đọc `self._presented`. Gán sau thì chương trình dừng với `AttributeError`.
- `CTkToplevel.__init__()` tự ẩn cửa sổ để đổi màu thanh tiêu đề rồi hẹn `after(5, ...)` cho hiện lại. Hàm hẹn đó kiểm tra một cờ: nếu trong lúc chờ có ai gọi `withdraw()` thì nó để nguyên cửa sổ ẩn. Dòng 76 gọi `withdraw()` chính là để bật cờ ấy.
- Icon được đặt ngay (dòng 78), không chờ 300 ms như cách làm cũ. Khi Tk tạo lại khung cửa sổ (ở `resizable()`, `transient()`), nó tự gắn lại icon này.

### Dòng 82–85 — `destroy()`: hủy lệnh hẹn trước khi đóng

```python
    def destroy(self):
        """Hủy các lệnh hẹn còn chờ rồi mới đóng (không thì Tk báo "invalid command name")."""
        self._cancel_reveal_jobs()                              # ◄ hẹn giờ dự phòng và các lệnh `after_idle` của bước chờ vẽ
        super().destroy()                                       # ◄ `destroy()` của `CTkToplevel`: hủy cửa sổ và mọi widget con
```

Lệnh `after()` thuộc về cả ứng dụng chứ không thuộc riêng cửa sổ. Cửa sổ bị hủy mà lệnh hẹn còn đó thì tới giờ Tk gọi một hàm không còn tồn tại và báo `invalid command name`. Lớp con ghi đè `destroy()` (như `DatabaseSetupDialog`) phải gọi `super().destroy()` để bước dọn này vẫn chạy.

### Dòng 87–94 — `wm_iconbitmap()`: từ chối icon của thư viện

```python
    # ------------------------------------------------------- chặn các việc gây nháy của thư viện
    def wm_iconbitmap(self, bitmap=None, default=None):         # ◄ cùng chữ ký với hàm của Tk: `bitmap` = icon của cửa sổ này, `default` = icon mặc định của cả ứng dụng
        """Đặt icon như thường lệ, trừ icon mặc định mà CustomTkinter tự đặt sau 200 ms."""
        if bitmap is not None and os.path.basename(str(bitmap)) == CTK_DEFAULT_ICON:  # ◄ chỉ so TÊN TỆP: thư mục cài thư viện mỗi máy một khác
            return None                                         # ◄ không làm gì: icon của ứng dụng đặt ở `__init__` được giữ nguyên
        return super().wm_iconbitmap(bitmap, default)           # ◄ mọi icon khác (kể cả icon riêng do lớp con đặt) vẫn được nhận

    iconbitmap = wm_iconbitmap                                  # ◄ hai tên, một hàm (xem giải thích bên dưới)
```

`CTkToplevel.__init__()` có dòng `self.after(200, lambda: self.iconbitmap(<icon của CustomTkinter>))`: 200 ms sau khi tạo, icon của thư viện đè lên bất cứ icon nào đã đặt. Cách làm cũ của dự án là hẹn đặt lại icon ở mốc 300 ms, nên trong 300 ms đầu người dùng thấy hai icon khác. Ở đây lời gọi của thư viện bị từ chối ngay từ gốc.

Vì sao cần dòng 94: trong `tkinter`, `iconbitmap` và `wm_iconbitmap` là hai tên của cùng một hàm, được gán ở cấp lớp. Ghi đè `wm_iconbitmap` thì tên `iconbitmap` vẫn trỏ về hàm gốc của Tk, mà thư viện lại gọi bằng tên `iconbitmap`. Dòng 94 cho cả hai tên cùng trỏ về hàm có bộ lọc.

### Dòng 96–117 — `focus_get()` và `resizable()`: hai việc thư viện hẹn sau 10 ms

```python
    def focus_get(self):
        """
        Widget đang giữ con trỏ nhập liệu; trước khi cửa sổ hiện thì trả None.

        Lúc tạo cửa sổ, CTkToplevel hỏi hàm này để nhớ ô đang giữ con trỏ ở cửa sổ cũ rồi 10 ms sau
        trả con trỏ về đó - tức là giật con trỏ khỏi ô mà present(focus=...) vừa chọn. Trả None thì
        nó không hẹn việc đó.
        """
        return super().focus_get() if self._presented else None  # ◄ sau khi cửa sổ đã hiện thì trả lời như bình thường

    def resizable(self, width=None, height=None):
        """
        Cho phép/không cho phép đổi kích thước cửa sổ.

        Trước khi cửa sổ hiện: gọi thẳng Tk, bỏ qua lượt "ẩn rồi hiện lại" mà CTkToplevel hẹn sau
        10 ms (màu thanh tiêu đề sẽ do present() đặt). Sau khi đã hiện: làm như CTkToplevel.
        """
        if self._presented:                                     # ◄ đã hiện rồi: để `CTkToplevel` xử lý (nó phải ẩn/hiện lại thì Windows mới vẽ lại thanh tiêu đề)
            return super().resizable(width, height)
        values = tkinter.Toplevel.resizable(self, width, height)  # ◄ gọi thẳng hàm của Tk, bỏ qua bản của `CTkToplevel`
        self._last_resizable_args = ([], {"width": width, "height": height})  # ◄ `CTkToplevel` cũng ghi lại tham số theo đúng dạng này
        return values                                           # ◄ giá trị trả về của Tk (hỏi trạng thái khi không truyền tham số)
```

**`focus_get()`.** Khi tạo cửa sổ, `CTkToplevel` hỏi "widget nào đang giữ con trỏ nhập liệu?" rồi hẹn `after(10, widget.focus)` để trả con trỏ về đó. Với một hộp thoại, widget đó là ô tìm kiếm hay nút bấm của cửa sổ chính, nên 10 ms sau khi hộp thoại mở, con trỏ bị kéo ngược về cửa sổ chính và ô được chọn ở `present(focus=...)` không nhận được phím. Đo thực tế: không có hàm này thì con trỏ nằm ở chính cửa sổ hộp thoại chứ không ở ô email. Trả `None` khiến thư viện không hẹn việc trả con trỏ.

**`resizable()`.** Bản của `CTkToplevel` hẹn `after(10, ...)` gọi hàm đổi màu thanh tiêu đề; hàm đó ẩn cửa sổ, cho vòng lặp sự kiện chạy, rồi 5 ms sau cho hiện lại. Đây chính là lần "biến mất rồi hiện lại" mà người dùng thấy. Trước khi cửa sổ hiện thì không cần việc đó, vì `present()` sẽ tự đặt màu thanh tiêu đề.

### Dòng 119–164 — `present()`: cho cửa sổ hiện ra, một lần

```python
    # ------------------------------------------------------------------ hiện cửa sổ
    def present(self, *, center_on: Optional[tkinter.Misc] = None, modal: bool = False,  # ◄ dấu `*`: mọi tham số phải truyền theo tên
                focus: Optional[tkinter.Misc] = None) -> None:
        """
        Cho cửa sổ hiện ra. Gọi MỘT lần, sau khi đã dựng xong toàn bộ nội dung.

        - center_on: widget/cửa sổ làm mốc. Cửa sổ chứa nó đang hiện -> đặt cửa sổ này phía trên,
          cân giữa theo chiều ngang và gắn làm cửa sổ con (luôn nằm trên, không có nút riêng trên
          thanh tác vụ). None hoặc cửa sổ đó đang ẩn -> đặt giữa màn hình, là một cửa sổ độc lập.
        - modal    : giữ quyền nhập liệu - không thao tác được cửa sổ khác của ứng dụng cho tới khi
          đóng.
        - focus    : ô nhận con trỏ nhập liệu ngay khi cửa sổ hiện.
        """
        if self._presented:                                     # ◄ gọi lần thứ hai không làm gì
            return
        self._presented = True                                  # ◄ từ đây `focus_get()` và `resizable()` làm việc như của `CTkToplevel`
        try:
            self.update_idletasks()                 # để Tk tính xong kích thước theo nội dung
            owner = center_on.winfo_toplevel() if center_on is not None else None  # ◄ `winfo_toplevel()`: cửa sổ chứa widget làm mốc (truyền trang chủ thì nhận về cửa sổ chính)
            if owner is not None and not owner.winfo_viewable():  # ◄ `winfo_viewable()`: cửa sổ đó có đang hiện trên màn hình không
                owner = None                                    # ◄ cửa sổ mốc đang ẩn (ví dụ chưa đăng nhập): coi như không có mốc
            width = max(self.winfo_width(), self.winfo_reqwidth())  # ◄ kích thước đang có, hoặc kích thước nội dung yêu cầu nếu Tk chưa kịp áp
            height = max(self.winfo_height(), self.winfo_reqheight())
            if owner is not None:
                x = owner.winfo_rootx() + (owner.winfo_width() - width) // 2  # ◄ cân giữa theo chiều ngang của cửa sổ mốc
                y = owner.winfo_rooty() + (owner.winfo_height() - height) // 3  # ◄ chia 3 thay vì 2: hơi cao hơn chính giữa, dễ nhìn hơn
            else:
                x = (self.winfo_screenwidth() - width) // 2     # ◄ không có mốc: cân giữa màn hình chính
                y = (self.winfo_screenheight() - height) // 3
            self.geometry(f"+{max(0, x)}+{max(0, y)}")          # ◄ chỉ đổi vị trí; `max(0, ...)` không để cửa sổ lọt ra ngoài mép trái/trên
            self._hide_until_painted()                          # ◄ trong suốt hoàn toàn + hẹn trả về đục sau khi vẽ xong
            if owner is not None:
                self.transient(owner)                           # ◄ cửa sổ con của `owner`: luôn nằm trên nó, không có nút riêng trên thanh tác vụ
            # Đặt màu thanh tiêu đề SAU resizable(), attributes() và transient(): các lệnh đó làm
            # Tk tạo lại khung cửa sổ của Windows, khung mới quay về thanh tiêu đề sáng.
            themed = self._apply_titlebar_color()               # ◄ True nếu Windows đã nhận màu
            self.deiconify()                                    # ◄ cho cửa sổ hiện (lúc này còn trong suốt)
            if not themed:
                self._apply_titlebar_color()                    # ◄ khung cửa sổ lúc nãy chưa có: đặt lại ngay sau khi hiện
            self.lift()                                         # ◄ đưa lên trên các cửa sổ khác
            (focus if focus is not None else self).focus_force()  # ◄ giao con trỏ nhập liệu cho ô được chọn, hoặc cho chính cửa sổ
            if modal:
                self.grab_set()                                 # ◄ giữ quyền nhập liệu: cửa sổ khác của ứng dụng không nhận chuột/phím
        except TclError:                                        # ◄ cửa sổ bị hủy giữa chừng, hoặc `grab_set()` bị từ chối
            logger.warning("Không hiện được trọn vẹn cửa sổ %s", type(self).__name__, exc_info=True)
            self._reveal()                                      # ◄ dù lỗi gì cũng không để cửa sổ kẹt ở trạng thái trong suốt
```

Trình tự trong `present()` không đổi chỗ được, vì ba lệnh `resizable()`, `attributes("-alpha", ...)` (lần đầu) và `transient()` đều làm Tk hủy khung cửa sổ của Windows rồi tạo khung mới. Khung mới có thanh tiêu đề sáng, nên màu thanh tiêu đề phải đặt sau cùng, ngay trước `deiconify()`:

```text
update_idletasks()        Tk tính kích thước theo nội dung                      (cửa sổ đang ẩn)
geometry("+x+y")          đặt vị trí cuối cùng                                  (đang ẩn)
_hide_until_painted()     trong suốt hoàn toàn; khung cửa sổ được tạo lại       (đang ẩn)
transient(owner)          gắn cửa sổ cha; khung cửa sổ được tạo lại lần nữa     (đang ẩn)
_apply_titlebar_color()   thanh tiêu đề sáng/tối cho khung cuối cùng            (đang ẩn)
deiconify()               Windows cho cửa sổ hiện                               (hiện nhưng trong suốt)
lift(), focus_force(), grab_set()
... vòng lặp sự kiện vẽ nội dung ...
_reveal()                 trả về đục: người dùng thấy cửa sổ, đã đủ nội dung
```

Mấy điểm dễ hỏi:

- `update_idletasks()` chỉ chạy các việc Tk đang nợ về bố cục. Nó khác `update()`: `update()` còn xử lý cả chuột, phím và lệnh hẹn của mọi cửa sổ, tức là có thể chạy chen một hàm khác vào giữa lúc hộp thoại đang mở dở. `present()` không dùng `update()`.
- Dòng 159 chỉ gọi `focus_force()` một lần, cho đúng ô cần nhận con trỏ. Nếu ô đó chưa kịp hiện, Tk tự ghi nhớ và giao con trỏ ngay khi nó hiện. Gọi thêm một lệnh lấy con trỏ khác sau dòng này sẽ xóa lời ghi nhớ đó.
- `grab_set()` chỉ thành công với cửa sổ đang hiện, nên đứng sau `deiconify()`.
- Vị trí tính theo `owner.winfo_rootx()` là mép vùng nội dung của cửa sổ mốc, còn `geometry()` đặt mép ngoài của khung; hộp thoại vì thế lệch sang trái đúng bằng bề dày viền cửa sổ (khoảng 8–12 điểm ảnh). Bộ kiểm thử chấp nhận sai lệch dưới 24 điểm ảnh.

### Dòng 166–183 — `_apply_titlebar_color()`: thanh tiêu đề theo giao diện sáng/tối

```python
    def _apply_titlebar_color(self) -> bool:
        """Đặt thanh tiêu đề sáng/tối theo giao diện đang dùng. Trả True nếu Windows đã nhận."""
        if (not sys.platform.startswith("win")                  # ◄ không phải Windows: không có gì để làm
                or self._deactivate_windows_window_header_manipulation):  # ◄ công tắc của CustomTkinter: True nghĩa là "đừng đụng vào thanh tiêu đề"
            return True
        try:
            # Khung của Windows bọc ngoài cửa sổ Tk: thanh tiêu đề thuộc về khung này
            frame = ctypes.windll.user32.GetParent(self.winfo_id())  # ◄ `winfo_id()`: mã cửa sổ Tk; `GetParent`: khung Windows chứa nó
            if not frame:                                       # ◄ khung chưa được tạo (cửa sổ chưa từng được Tk đưa lên)
                return False
            dark = ctypes.c_int(1 if self._get_appearance_mode() == "dark" else 0)  # ◄ số nguyên 1 = tối, 0 = sáng, ở dạng Windows đọc được
            for attribute in _DARK_TITLEBAR_ATTRIBUTES:
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(  # ◄ trả 0 nghĩa là Windows đã nhận
                        frame, attribute, ctypes.byref(dark), ctypes.sizeof(dark)) == 0:  # ◄ `byref(dark)`: địa chỉ của giá trị; `sizeof(dark)`: số byte của nó
                    return True
        except (AttributeError, OSError, TclError):             # ◄ không có `windll` (không phải Windows), lỗi từ Windows, hoặc cửa sổ đã hủy
            logger.debug("Không đặt được màu thanh tiêu đề", exc_info=True)  # ◄ mức debug: chỉ là màu thanh tiêu đề, cửa sổ vẫn dùng được
        return False
```

Thanh tiêu đề không thuộc về Tk. Mỗi cửa sổ Tk nằm trong một khung do Windows vẽ; `GetParent()` lấy khung đó, còn `DwmSetWindowAttribute()` bảo Windows vẽ thanh tiêu đề của khung ở dạng tối hay sáng. `self._get_appearance_mode()` là hàm của CustomTkinter, trả `"dark"` hoặc `"light"` theo giao diện đang dùng. Màu được đặt khi cửa sổ còn ẩn, nên lúc hiện ra thanh tiêu đề đã đúng; CustomTkinter thì đặt màu cho cửa sổ đang hiện và phải ẩn/hiện lại để Windows vẽ lại.

### Dòng 185–200 — `_hide_until_painted()`: trong suốt cho tới khi vẽ xong

```python
    # ------------------------------------------------------------------ chờ vẽ xong rồi mới hiện
    def _hide_until_painted(self) -> None:
        """
        Cho cửa sổ trong suốt hoàn toàn và hẹn trả về đục ngay sau khi nội dung được vẽ lần đầu.

        Windows gửi yêu cầu vẽ (<Expose>) cho từng widget; Tk gom lại và vẽ ở lượt rảnh kế tiếp của
        vòng lặp sự kiện. Vì vậy: thấy <Expose> đầu tiên -> chờ qua lượt rảnh đó -> cho hiện.
        Hẹn giờ REVEAL_TIMEOUT_MS là lối thoát khi không có yêu cầu vẽ nào (cửa sổ bị che kín, nằm
        ngoài màn hình): một hộp thoại đang giữ quyền nhập liệu không bao giờ được phép vô hình.
        """
        try:
            self.attributes("-alpha", 0.0)                      # ◄ độ đục 0 = trong suốt hoàn toàn; cửa sổ vẫn "hiện" với Windows nhưng mắt không thấy
        except TclError:                                        # ◄ hệ thống không hỗ trợ độ trong suốt
            return                                  # hệ thống không hỗ trợ: hiện như bình thường
        self._expose_binding = self.bind("<Expose>", self._on_first_expose, add="+")  # ◄ `add="+"`: thêm hàm nghe, không thay hàm đã có; giá trị trả về dùng để gỡ
        self._reveal_jobs.append(self.after(REVEAL_TIMEOUT_MS, self._reveal))  # ◄ lối dự phòng: sau 300 ms vẫn cho hiện dù chưa thấy yêu cầu vẽ
```

Windows cho một cửa sổ hiện ra trước, rồi mới yêu cầu chương trình vẽ nội dung. Với Tk và CustomTkinter, khoảng trống đó đo được là 70–120 ms cho hộp thoại "Tạo tài khoản": người dùng thấy một khung rỗng, và ở giao diện tối còn thấy nền trắng lóe lên trước khi nền tối được tô. Cho cửa sổ trong suốt trong đúng khoảng đó thì mắt chỉ thấy kết quả cuối.

`<Expose>` là sự kiện Tk phát ra khi Windows yêu cầu vẽ một vùng. Hàm nghe gắn vào cửa sổ cũng nhận được `<Expose>` của mọi widget con, vì Tk chuyển sự kiện của widget con qua cửa sổ chứa nó.

Hẹn giờ ở dòng 200 không phải để "chờ cho chắc". Bình thường cửa sổ hiện ra khoảng 20–45 ms sau khi `present()` trả về, do `<Expose>` kích hoạt. Hẹn giờ chỉ có tác dụng khi không có yêu cầu vẽ nào tới (cửa sổ bị che kín hoặc nằm ngoài màn hình): một hộp thoại đang giữ quyền nhập liệu mà vô hình thì cả ứng dụng trông như bị treo.

### Dòng 202–220 — Nhận biết lúc Tk vẽ xong

```python
    def _on_first_expose(self, _event=None) -> None:            # ◄ Tk truyền vào đối tượng sự kiện; không dùng tới nên đặt tên `_event`
        """Yêu cầu vẽ đầu tiên đã tới: thôi nghe <Expose>, chờ Tk vẽ ở lượt rảnh này rồi hiện."""
        if self._stop_listening_for_expose():                   # ◄ chỉ làm một lần, dù `<Expose>` tới nhiều lần
            self._reveal_jobs.append(self.after_idle(self._reveal_on_next_idle))  # ◄ `after_idle`: chạy khi vòng lặp sự kiện không còn sự kiện nào chờ

    def _reveal_on_next_idle(self) -> None:
        # Lượt rảnh này Tk đang vẽ các widget; lượt rảnh sau thì mọi thứ đã nằm trên màn hình
        self._reveal_jobs.append(self.after_idle(self._reveal))  # ◄ hẹn thêm một lượt rảnh nữa rồi mới cho hiện

    def _stop_listening_for_expose(self) -> bool:
        """Gỡ hàm nghe <Expose>. Trả False nếu đã gỡ từ trước."""
        binding, self._expose_binding = self._expose_binding, None  # ◄ lấy mã hàm nghe ra và xóa chỗ lưu trong cùng một dòng
        if binding is None:
            return False                                        # ◄ đã gỡ rồi (hoặc chưa từng gắn)
        try:
            self.unbind("<Expose>", binding)                    # ◄ gỡ đúng hàm nghe của lớp này, không đụng hàm nghe của lớp con
        except TclError:
            return False                                        # ◄ cửa sổ đã bị hủy
        return True
```

Vì sao phải chờ HAI lượt rảnh. Tk không vẽ ngay khi nhận `<Expose>`; mỗi widget ghi lại "cần vẽ" và việc vẽ thật diễn ra ở lượt rảnh kế tiếp. Lệnh `after_idle` ở dòng 205 được đăng ký ngay khi `<Expose>` ĐẦU TIÊN tới, tức là trước lệnh vẽ của các widget nhận `<Expose>` sau đó, nên trong lượt rảnh ấy nó chạy trước chúng. Hẹn thêm một lượt (dòng 209) thì chắc chắn mọi widget đã vẽ xong.

```text
<Expose> đầu tiên ─► _on_first_expose()
lượt rảnh 1:  _reveal_on_next_idle() ─► (các widget vẽ nội dung)
lượt rảnh 2:  _reveal() ─► cửa sổ hiện rõ, đã đủ nội dung
```

### Dòng 222–240 — `_cancel_reveal_jobs()` và `_reveal()`

```python
    def _cancel_reveal_jobs(self) -> None:
        jobs, self._reveal_jobs = self._reveal_jobs, []         # ◄ lấy danh sách ra và đặt lại danh sách rỗng trong cùng một dòng
        for job in jobs:
            try:
                self.after_cancel(job)                          # ◄ lệnh đã chạy rồi thì Tk bỏ qua, không báo lỗi
            except (TclError, ValueError):                      # ◄ cửa sổ đã hủy, hoặc mã lệnh không hợp lệ
                pass

    def _reveal(self) -> None:
        """Trả cửa sổ về đục hoàn toàn (gọi nhiều lần vẫn an toàn)."""
        if self._revealed:                                      # ◄ đã trả về đục rồi: gọi lại không làm gì
            return
        self._revealed = True                                   # ◄ đặt cờ trước khi làm, để lời gọi chen ngang (nếu có) dừng ở dòng 232
        self._stop_listening_for_expose()                       # ◄ trường hợp đi theo lối hẹn giờ dự phòng: hàm nghe còn gắn, gỡ luôn
        self._cancel_reveal_jobs()                              # ◄ hủy hẹn giờ dự phòng và lệnh `after_idle` còn chờ
        try:
            self.attributes("-alpha", 1.0)                      # ◄ độ đục 1 = hiện rõ hoàn toàn
        except TclError:
            pass                                    # cửa sổ đã bị hủy trước khi kịp hiện
```

`_reveal()` được gọi từ ba nơi: lượt rảnh thứ hai (đường bình thường), hẹn giờ dự phòng, và nhánh `except` của `present()`. Cả ba đều an toàn khi trùng nhau vì hàm tự kiểm tra `self._revealed`.

### Dòng 243–279 — Lớp `AppInputDialog`: hộp thoại hỏi một dòng chữ

```python
class AppInputDialog(AppToplevel):                              # ◄ kế thừa `AppToplevel`: có sẵn mọi thứ ở trên, chỉ thêm nội dung
    """
    Hộp thoại hỏi một dòng chữ, thay cho `CTkInputDialog` của thư viện (nháy khi mở, mang icon
    CustomTkinter, nút bấm tiếng Anh).

        name = AppInputDialog(self, title="Đổi tên", text="Tên mới:", initial_value=old).get_input()

    `get_input()` chờ tới khi hộp thoại đóng; trả chuỗi đã nhập, hoặc None nếu người dùng bấm
    "Hủy", nhấn Esc hay đóng cửa sổ.
    """

    def __init__(self, master=None, *, title: str = "", text: str = "", initial_value: str = "",  # ◄ dấu `*`: sau `master`, mọi tham số phải truyền theo tên
                 ok_text: str = "Đồng ý", cancel_text: str = "Hủy"):  # ◄ chữ trên hai nút, đổi được khi cần
        super().__init__(master)                                # ◄ cửa sổ được tạo ở trạng thái ẩn, đã mang icon của ứng dụng
        self._user_input: Optional[str] = None                  # ◄ None = chưa xác nhận; chỉ `_accept()` mới gán giá trị
        self.title(title)
        self.resizable(False, False)                            # ◄ gọi trước `present()` nên đi thẳng xuống Tk, không gây nháy
        self.protocol("WM_DELETE_WINDOW", self._cancel)         # ◄ bấm nút X trên thanh tiêu đề = hủy

        ctk.CTkLabel(self, text=text, width=320, wraplength=320, anchor="w", justify="left").grid(  # ◄ nhãn câu hỏi; `wraplength`: câu dài tự xuống dòng
            row=0, column=0, padx=20, pady=(20, 8), sticky="ew")
        self.entry = ctk.CTkEntry(self, width=320)              # ◄ ô nhập; tên không có `_` ở đầu để nơi gọi và bộ kiểm thử dùng được
        self.entry.grid(row=1, column=0, padx=20, pady=(0, 16), sticky="ew")
        if initial_value:
            self.entry.insert(0, initial_value)                 # ◄ chèn vào vị trí 0, tức đầu ô
            self.entry.select_range(0, "end")       # bôi đen sẵn: gõ là thay luôn chữ cũ

        buttons = ctk.CTkFrame(self, fg_color="transparent")    # ◄ khung trong suốt chứa hai nút, để dồn cả hai về bên phải
        buttons.grid(row=2, column=0, padx=20, pady=(0, 16), sticky="e")  # ◄ `sticky="e"`: bám mép phải của hộp thoại
        ctk.CTkButton(buttons, text=cancel_text, width=90, fg_color="gray40", hover_color="gray30",  # ◄ nút phụ màu xám, giống nút "Hủy" của hộp thoại tạo tài khoản
                      command=self._cancel).grid(row=0, column=0, padx=(0, 10))
        ctk.CTkButton(buttons, text=ok_text, width=110, command=self._accept).grid(row=0, column=1)  # ◄ nút chính dùng màu chủ đạo của giao diện

        # Gắn vào cửa sổ: phím nhấn ở ô nhập hay ở nút nào của hộp thoại cũng tới đây
        self.bind("<Return>", self._accept)                     # ◄ Enter = đồng ý
        self.bind("<Escape>", self._cancel)                     # ◄ Esc = hủy
        self.present(center_on=master, modal=True, focus=self.entry)  # ◄ dòng cuối: hiện phía trên cửa sổ chứa `master`, giữ quyền nhập liệu, con trỏ ở ô nhập
```

Hộp thoại này thay cho `CTkInputDialog` của CustomTkinter. Lớp đó kế thừa `CTkToplevel` nên có đủ các tật ở đầu tệp (đo được: hiện 2 lần với 2 kích thước, mang icon CustomTkinter, nằm ở chỗ Windows tự chọn chứ không nằm trên cửa sổ chính), và thêm hai tật riêng: nút bấm ghi "Ok"/"Cancel", còn các widget thì được tạo trễ 10 ms, nên nơi gọi muốn điền sẵn chữ phải tự hẹn giờ chờ ô nhập xuất hiện. Ở đây mọi widget được tạo ngay trong `__init__`, nên `initial_value` được điền trực tiếp và bôi đen sẵn (dòng 266–268).

Hai phím tắt gắn vào cửa sổ chứ không gắn vào ô nhập (dòng 277–278). Khi một phím được nhấn, Tk xét các hàm gắn ở widget đang giữ con trỏ rồi tới các hàm gắn ở cửa sổ chứa nó, nên Enter và Esc có tác dụng dù con trỏ đang ở ô nhập hay ở một nút.

### Dòng 281–292 — `_accept()`, `_cancel()`, `get_input()`

```python
    def _accept(self, _event=None) -> None:                     # ◄ `_event`: gọi từ phím Enter thì Tk truyền sự kiện vào; gọi từ nút bấm thì không
        self._user_input = self.entry.get()                     # ◄ lấy chữ TRƯỚC khi hủy cửa sổ: hủy rồi thì ô nhập không còn
        self.destroy()                                          # ◄ `destroy()` của `AppToplevel`: hủy lệnh hẹn, đóng cửa sổ; Tk tự nhả quyền nhập liệu

    def _cancel(self, _event=None) -> None:
        self.destroy()                                          # ◄ không gán gì: `_user_input` vẫn là None

    def get_input(self) -> Optional[str]:
        """Chờ hộp thoại đóng rồi trả chuỗi đã nhập (None nếu người dùng hủy)."""
        if self.winfo_exists():                                 # ◄ cửa sổ còn tồn tại thì mới chờ
            self.wait_window(self)                              # ◄ dừng ở đây cho tới khi cửa sổ bị hủy; trong lúc đó giao diện vẫn chạy
        return self._user_input                                 # ◄ chuỗi đã nhập, hoặc None
```

`get_input()` là hàm chặn: `wait_window()` chạy một vòng lặp sự kiện con, nên giao diện vẫn vẽ và nhận phím trong lúc chờ, nhưng dòng lệnh kế tiếp của nơi gọi chỉ chạy sau khi hộp thoại đóng. Nhờ vậy nơi gọi dùng nó như một câu hỏi – đáp trong một dòng, như `ChatPage._ask_title()` ở [08a_gui_tro_chuyen.md](08a_gui_tro_chuyen.md): `AppInputDialog(self, title=..., text=..., initial_value=current).get_input()`.

Nơi gọi phải phân biệt hai kết quả: `None` là người dùng hủy (nút "Hủy", phím Esc, nút X); chuỗi rỗng là người dùng xóa hết chữ rồi bấm "Đồng ý".

**Tóm tắt luồng chạy**

- Lớp con gọi `super().__init__(master)`: cửa sổ được tạo, bị giữ ẩn, mang sẵn icon của ứng dụng.
- Lớp con dựng nội dung. `resizable()` gọi thẳng Tk; cửa sổ vẫn ẩn.
- Dòng cuối của lớp con gọi `present(...)`: tính vị trí → trong suốt → gắn cửa sổ cha → màu thanh tiêu đề → `deiconify()` → con trỏ nhập liệu → quyền nhập liệu.
- Vòng lặp sự kiện vẽ nội dung; `<Expose>` đầu tiên → hai lượt rảnh → `_reveal()`: người dùng thấy cửa sổ.
- 200 ms sau khi tạo, CustomTkinter gọi `iconbitmap()` với icon của nó: bị `wm_iconbitmap()` từ chối.
- Khi đóng: `destroy()` hủy lệnh hẹn còn chờ rồi hủy cửa sổ.
- `AppInputDialog(...)` đi đúng các bước trên; `get_input()` chờ tới khi nó đóng rồi trả chuỗi đã nhập hoặc `None`.

**Lưu ý khi sửa tệp này**

- Tệp bám vào bốn lệnh hẹn bên trong `CTkToplevel` của CustomTkinter 5.2.2 (5 ms, 10 ms ở `resizable()`, 10 ms trả con trỏ, 200 ms đặt icon). Nâng phiên bản thư viện thì đọc lại `windows/ctk_toplevel.py` của bản mới và chạy `python -m unittest tests.test_gui_app_toplevel -v`; ca `test_window_is_shown_exactly_once` sẽ đỏ nếu cửa sổ lại hiện hai lần.
- Cửa sổ phụ mới có thanh tiêu đề: kế thừa `AppToplevel`, gọi `present()` ở dòng cuối `__init__`, không tự hẹn `after()` để đặt icon hay đặt vị trí. Tooltip không viền của trang tổng quan sao lưu (`src/gui/backup_page/dashboard_frame.py`) vẫn dùng `CTkToplevel` vì nó không có thanh tiêu đề và tự điều khiển việc hiện/ẩn.
- Cần hỏi một dòng chữ: dùng `AppInputDialog(...).get_input()`, không dùng `ctk.CTkInputDialog` (nháy, icon CustomTkinter, nút tiếng Anh).
- Không thêm `update()` vào `present()`. Lệnh đó cho các sự kiện khác chạy chen vào giữa lúc cửa sổ đang mở dở.
- Lớp con ghi đè `destroy()` phải gọi `super().destroy()`.
- `main.py` còn đặt icon mặc định cho cả ứng dụng (`iconbitmap(default=...)`), nên cửa sổ không kế thừa lớp này cũng không mang icon lông vũ của Tk; nhưng chỉ lớp này mới chặn được icon CustomTkinter ở mốc 200 ms.
