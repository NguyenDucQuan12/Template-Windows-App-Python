# Biểu tượng khay hệ thống và màn hình chờ (src/gui/tray_icon.py, src/utils)

Ba tệp này lo hai việc người dùng thấy rõ nhất khi phần mềm "đang bận" hoặc "đang chạy nền": biểu tượng ở khay hệ thống (góc phải thanh Taskbar) để mở lại hay thoát chương trình, và khung chờ có ảnh động che thao tác trong lúc một tác vụ nền đang chạy. Cả ba đều phải giải quyết cùng một bài toán: có việc diễn ra ở luồng khác, nhưng chỉ luồng giao diện được đụng vào widget của Tk.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/tray_icon.py`](../../src/gui/tray_icon.py) | 133 | Biểu tượng khay hệ thống (pystray) chạy ở luồng riêng |
| [`src/utils/modal_loading.py`](../../src/utils/modal_loading.py) | 276 | Khung chờ dạng modal nằm ngay trong cửa sổ |
| [`src/utils/loading_gif.py`](../../src/utils/loading_gif.py) | 300 | Label phát ảnh GIF động, giải mã ở luồng nền và có bộ nhớ đệm |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Các khái niệm nền (luồng giao diện, `UiDispatcher`, `after`, `TclError`) đã được giải thích ở [04_gui_ha_tang.md](04_gui_ha_tang.md).

---

## `src/gui/tray_icon.py`

**Vai trò.** Lớp `TrayIcon` tạo, hiện, gỡ biểu tượng ở khay hệ thống bằng thư viện `pystray` và chạy nó trong một luồng riêng. `App.__init__` trong `src/main.py` tạo đúng một đối tượng `self.tray`; `App.create_tray_icon()` gọi `start()`, `App.hide_window()` đọc `ready` và gọi `notify()`, `App.destroy()` gọi `stop()`, còn hai chỗ báo tin (thông báo mới, bản cập nhật khẩn) cũng gọi `notify()`. Tệp này không biết gì về cửa sổ: mọi việc "khôi phục / ẩn / thoát" là các hàm do `main.py` truyền vào.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–17 | Mục đích tệp, thư viện dùng |
| `TrayIcon.__init__` | 19–41 | Ghi nhớ cấu hình và các hàm gọi lại, tạo khóa và cờ |
| `ready` | 43–46 | Biểu tượng đã hiện chưa |
| `start()` | 48–76 | Đọc ảnh, dựng menu, khởi động luồng |
| `_run()` | 78–96 | Vòng lặp của pystray trong luồng `SystemTray` |
| `notify()` | 98–112 | Bong bóng thông báo |
| `stop()` | 114–133 | Gỡ biểu tượng và chờ luồng kết thúc |

### Dòng 1–17 — Docstring đầu tệp và import

```python
# ◄ Nguyên tắc cốt lõi của tệp: luồng khay chỉ "gửi thư" cho luồng giao diện, không tự làm gì với cửa sổ.
"""
Biểu tượng ở khay hệ thống (system tray) của ứng dụng.

pystray chạy vòng lặp riêng trong một luồng nền. Mọi lựa chọn trên menu chỉ được chuyển về
luồng giao diện qua hàm `post` (UiDispatcher.post) - luồng tray không bao giờ chạm vào Tk.
"""
import logging                                # ◄ ghi nhật ký vào tệp log của phần mềm
import threading                              # ◄ luồng riêng, khóa (Lock) và cờ báo hiệu (Event)
import warnings                               # ◄ dùng để tạm tắt một loại cảnh báo của PIL
from typing import Any, Callable, Optional    # ◄ chỉ để khai báo kiểu cho người đọc và công cụ kiểm tra

import pystray  # pip install pystray         # ◄ thư viện vẽ biểu tượng khay và menu chuột phải
from PIL import Image                         # ◄ Pillow: đọc tệp .ico thành ảnh trong bộ nhớ
from pystray import MenuItem                  # ◄ một dòng trong menu chuột phải

logger = logging.getLogger(__name__)          # ◄ logger mang tên module này

```

### Dòng 19–41 — `TrayIcon.__init__`: nhận cấu hình, chưa tạo gì trên màn hình

### Dòng 19–41 — `__init__`: lưu tham số, tạo khóa và cờ

```python
class TrayIcon:
    """Quản lý vòng đời biểu tượng khay: gọi start() nhiều lần vẫn chỉ có một icon/luồng."""

    # ◄ Dấu `*` bắt buộc mọi tham số sau nó phải truyền theo tên (name=..., title=...), tránh đặt nhầm thứ tự.
    def __init__(self, *, name: str, title: str, icon_path: str,
                 post: Callable[..., Any],    # ◄ hàm đẩy một lời gọi về luồng giao diện (`UiDispatcher.post`)
                 on_restore: Callable[[], None],  # ◄ chạy khi chọn "Khôi phục" hoặc bấm chuột trái vào biểu tượng
                 on_hide: Callable[[], None],  # ◄ chạy khi chọn "Ẩn"
                 on_quit: Callable[[], None],  # ◄ chạy khi chọn "Đóng chương trình"
                 on_failed: Callable[[], None]) -> None:  # ◄ chạy khi biểu tượng không tạo được hoặc chết giữa chừng
        self._name = name                     # ◄ tên nội bộ, pystray dùng để đặt tên lớp cửa sổ ẩn của Windows
        self._title = title                   # ◄ chữ hiện khi rê chuột vào biểu tượng
        self._icon_path = icon_path           # ◄ đường dẫn tệp .ico
        self._post = post
        self._on_restore = on_restore
        self._on_hide = on_hide
        self._on_quit = on_quit
        self._on_failed = on_failed

        self._lock = threading.Lock()         # ◄ Lock: mỗi lúc chỉ một luồng được vào đoạn `with self._lock`
        self._ready = threading.Event()       # ◄ Event: cờ bật/tắt an toàn giữa các luồng; bật = biểu tượng đã hiện
        self._stopping = threading.Event()    # ◄ cờ "đã yêu cầu dừng", giúp phân biệt dừng chủ động với hỏng
        self._thread: Optional[threading.Thread] = None  # ◄ luồng chạy vòng lặp pystray (None = chưa từng tạo)
        self._icon = None                     # ◄ đối tượng `pystray.Icon` đang dùng
```

**Vì sao viết như vậy.** Các hàm `on_...` được truyền từ ngoài vào (thay vì `TrayIcon` giữ tham chiếu tới `App`) nên tệp này không phụ thuộc `main.py`. Test giao diện cũng nhờ đó thay được cả lớp bằng đồ giả (`tests/app_smoke_harness.py` gán `main.TrayIcon = FakeTray`).

### Dòng 43–46 — Thuộc tính `ready`

```python
    # ◄ `@property`: gọi `tray.ready` như đọc một biến, thực chất là chạy hàm bên dưới.
    @property
    def ready(self) -> bool:
        """Biểu tượng đã hiển thị ở khay hệ thống (có thể dùng để mở lại cửa sổ)."""
        return self._ready.is_set()           # ◄ True khi luồng khay đã yêu cầu Windows hiện biểu tượng
```

`App.hide_window()` dựa vào giá trị này: chưa `ready` thì không ẩn cửa sổ, để người dùng không bị mất đường quay lại.

### Dòng 48–76 — `start()`: đọc ảnh, dựng menu, chạy luồng

```python
    def start(self) -> None:
        """Tạo biểu tượng khay nếu chưa có."""
        # ◄ đã có luồng đang sống thì không tạo thêm biểu tượng thứ hai
        if self._thread is not None and self._thread.is_alive():
            return
        self._stopping.clear()                # ◄ xóa cờ dừng còn lại từ lần `stop()` trước
        try:
            # ◄ mọi thay đổi bộ lọc cảnh báo trong khối `with` được hoàn lại khi ra khỏi khối
            with warnings.catch_warnings():
                # Tệp .ico có khung hình khai báo sai kích thước làm PIL in cảnh báo vào system_out.log
                # ở mỗi lần tạo biểu tượng; ảnh vẫn dùng được nên bỏ qua cảnh báo này.
                warnings.simplefilter("ignore", UserWarning)  # ◄ bỏ qua `UserWarning` trong lúc đọc ảnh
                with Image.open(self._icon_path) as source:  # ◄ mở tệp .ico; khối `with` bảo đảm tệp được đóng
                    icon_image = source.copy()  # ◄ chép ảnh ra bộ nhớ để dùng được sau khi tệp đã đóng

            icon = pystray.Icon(              # ◄ mới tạo đối tượng, chưa hiện gì
                self._name, icon_image, self._title,
                menu=pystray.Menu(
                    # ◄ pystray gọi mỗi lambda với (icon, item) trên luồng khay; lambda chỉ xếp hàm vào hàng đợi giao diện.
                    MenuItem("Khôi phục", lambda _icon, _item: self._post(self._on_restore),
                             # ◄ `default=True`: mục được in đậm, và chạy khi bấm chuột trái vào biểu tượng
                             default=True),
                    MenuItem("Ẩn", lambda _icon, _item: self._post(self._on_hide)),
                    MenuItem("Đóng chương trình", lambda _icon, _item: self._post(self._on_quit)),
                ))
            self._icon = icon                 # ◄ giữ tham chiếu cho `notify()` và `stop()`
            # ◄ daemon=True: luồng này không giữ chương trình sống khi mọi việc khác đã xong
            self._thread = threading.Thread(target=self._run, args=(icon,), daemon=True,
                                            name="SystemTray")
            self._thread.start()              # ◄ từ đây `_run()` chạy song song với giao diện
        # ◄ bất kỳ lỗi nào (thiếu tệp ico, lỗi Win32...) cũng không được làm sập phần mềm
        except Exception:  # pylint: disable=broad-except
            logger.exception("Không tạo được tray icon")  # ◄ ghi kèm traceback
            self._icon = None
            self._post(self._on_failed)       # ◄ báo `App._on_tray_failed()` ở lượt xử lý giao diện kế tiếp
```

`post` chỉ xếp hàng rồi trả về ngay, nên menu khay không bị đơ dù hàm phía sau mở hộp thoại. Đường dẫn ảnh đến từ `resource_path(IMAGE["ICO_IMG"])` trong `src/main.py`.

### Dòng 78–96 — `_run()`: vòng lặp của pystray trong luồng `SystemTray`

```python
    def _run(self, icon) -> None:
        # ◄ "Backend" là phần mã riêng cho từng hệ điều hành của pystray; chạy vòng lặp ngoài luồng chính chỉ ổn trên Windows.
        """Vòng lặp của pystray. Dùng tham chiếu icon cố định; chỉ dành cho backend Windows."""
        def setup(ready_icon) -> None:        # ◄ pystray gọi `setup` (ở thêm một luồng phụ) khi vòng lặp đã sẵn sàng
            # ◄ khóa để `stop()` không chen vào giữa lúc kiểm cờ và lúc hiện biểu tượng
            with self._lock:
                if not self._stopping.is_set():  # ◄ chưa ai yêu cầu dừng
                    ready_icon.visible = True  # ◄ lúc này Windows mới được yêu cầu thêm biểu tượng vào khay
                    self._ready.set()         # ◄ bật cờ `ready`
                    return
            # stop có thể được yêu cầu trước khi run sẵn sàng.
            ready_icon.stop()                 # ◄ đã bị yêu cầu dừng trước khi sẵn sàng thì tự kết thúc vòng lặp

        try:
            icon.run(setup=setup)             # ◄ CHẶN tại đây cho tới khi `icon.stop()` được gọi
        except Exception:  # pylint: disable=broad-except
            logger.exception("Tray icon gặp lỗi")
        finally:                              # ◄ `finally` chạy cả khi kết thúc bình thường lẫn khi có lỗi
            self._ready.clear()               # ◄ biểu tượng không còn dùng được
            if not self._stopping.is_set():   # ◄ vòng lặp thoát mà không ai yêu cầu dừng = hỏng
                self._post(self._on_failed)   # ◄ để giao diện mở lại cửa sổ và cảnh báo
```

**Điều nên biết.** `setup` chạy ở luồng khác với `icon.run`, nên lỗi ném ra trong `setup` không rơi vào `except` ở dòng 91. Ở phiên bản pystray đang cài, lệnh thêm biểu tượng (`Shell_NotifyIconW`) không kiểm tra kết quả trả về: Windows từ chối thì `ready` vẫn bật. Còn lỗi khi nạp ảnh `.ico` (`LoadImageW`) thì ném ngoại lệ: `ready` không bao giờ bật, vòng lặp vẫn chạy và `on_failed` không được gọi.

### Dòng 98–112 — `notify()`: bong bóng thông báo

```python
    def notify(self, message: str, title: Optional[str] = None) -> bool:
        """
        # ◄ Docstring: hàm trả True/False để nơi gọi biết có cần báo bằng cách khác không.
        Hiện thông báo dạng bong bóng cạnh biểu tượng khay (ví dụ "chương trình vẫn đang chạy nền").
        Gọi được từ mọi luồng. Trả False nếu biểu tượng chưa sẵn sàng hoặc hệ thống không hỗ trợ.
        """
        with self._lock:                      # ◄ lấy `_icon` dưới khóa
            icon = self._icon if self._ready.is_set() else None  # ◄ chỉ dùng khi biểu tượng đã hiện
        # ◄ `HAS_NOTIFICATION` là cờ của pystray cho biết hệ điều hành có hỗ trợ thông báo; `getattr` để an toàn nếu không có.
        if icon is None or not getattr(icon, "HAS_NOTIFICATION", False):
            return False
        try:
            icon.notify(message, title or self._title)  # ◄ không truyền tiêu đề thì dùng tên phần mềm
            return True
        except Exception:  # pylint: disable=broad-except  # ◄ thông báo chỉ là phụ, lỗi thì bỏ qua
            logger.debug("Không hiện được thông báo ở khay hệ thống", exc_info=True)  # ◄ mức debug kèm traceback
            return False
```

Windows giới hạn khoảng 255 ký tự nội dung và 63 ký tự tiêu đề. Vì vậy `src/main.py` cắt chuỗi (`[:240]`, `[:60]`) trước khi truyền thông báo từ máy chủ; chuỗi quá dài sẽ gây lỗi ở đây và hàm trả False. `True` chỉ có nghĩa "đã gửi yêu cầu không gặp ngoại lệ", không bảo đảm người dùng đã thấy (Windows có thể đang tắt thông báo).

### Dòng 114–133 — `stop()`: gỡ biểu tượng và chờ luồng kết thúc

```python
    def stop(self, timeout: float = 2.0) -> None:
        """Gỡ biểu tượng khỏi khay và chờ luồng tray kết thúc (tối đa `timeout` giây)."""
        self._stopping.set()                  # ◄ bật cờ TRƯỚC, để `setup()` và `_run()` biết đây là dừng chủ động
        with self._lock:                      # ◄ đọc `_icon` và `ready` cùng một lúc, không bị `setup()` chen giữa
            icon = self._icon
            ready = self._ready.is_set()
        if icon is not None and ready:        # ◄ chỉ dừng trực tiếp khi vòng lặp đã sẵn sàng
            try:
                icon.stop()                   # ◄ gửi thông điệp cho vòng lặp Windows để nó thoát
            except Exception:  # pylint: disable=broad-except
                logger.exception("Không dừng được tray icon")

        # Nếu chưa ready, setup() sẽ thấy cờ dừng và tự dừng.
        thread = self._thread                 # ◄ chép ra biến cục bộ trước khi kiểm tra
        # ◄ một luồng không thể tự `join` chính nó
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)      # ◄ chờ luồng khay kết thúc, tối đa `timeout` giây
            if thread.is_alive():             # ◄ hết giờ mà vẫn sống thì chỉ ghi cảnh báo, không treo mãi
                logger.warning("Tray thread chưa kết thúc trong %s giây", timeout)
        self._ready.clear()                   # ◄ về trạng thái "chưa có biểu tượng"
        self._icon = None
```

`join` chạy trên luồng giao diện (do `App.destroy()` gọi), nên khi thoát có thể khựng tối đa 2 giây nếu luồng khay không chịu dừng.

**Tóm tắt luồng chạy**

- `App.__init__` tạo `TrayIcon` (chưa hiện gì).
- Đăng nhập thành công → `create_tray_icon()` → `start()` → luồng `SystemTray` → `setup()` bật `visible` và cờ `ready`.
- Bấm X → `hide_window()` thấy `ready` thì `withdraw()` cửa sổ, lần đầu kèm `notify()`.
- Chọn mục trên menu → `post(...)` → luồng giao diện chạy `restore_window`, `hide_window` hoặc `on_closing(force_close=True)`.
- Biểu tượng hỏng → `on_failed` → `App._on_tray_failed()` mở lại cửa sổ và cảnh báo.
- Thoát phần mềm → `App.destroy()` → `stop()`.

**Lưu ý khi sửa tệp này**

- Trong hàm của menu đừng gọi widget trực tiếp; luôn đi qua `self._post(...)`.
- Thêm mục menu mới thì thêm cả tham số `on_...` và cập nhật lớp giả `FakeTray` trong `tests/app_smoke_harness.py` nếu nó có hàm mới.

---


## `src/utils/modal_loading.py`

**Vai trò.** `ModalLoadingPopup` hiện một khung nhỏ có ảnh động ở giữa một widget và chặn thao tác chuột của ứng dụng cho tới khi ẩn đi. Nơi dùng duy nhất trong `src/` là `BasePage.show_loading()` / `hide_loading()` (`src/gui/base_page.py`): mỗi trang tạo một đối tượng ở lần chờ đầu tiên rồi dùng lại; `run_async(..., loading=True)` đi qua hai hàm này. Widget cha do `loading_anchor()` chọn: cả cửa sổ, hoặc vùng nội dung với các khung trong trang Cơ sở dữ liệu (`src/gui/backup_page/base.py`). Lớp này dựa vào `get_dispatcher()` (`src/core/ui_dispatcher.py`) và `LoadingGifLabel` (`src/utils/loading_gif.py`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–30 | Thiết kế của khung chờ |
| `__init__` | 38–80 | Lưu cấu hình, lấy dispatcher, giải mã GIF trước |
| `is_showing`, `show()`, `hide()` | 84–123 | API chính |
| `schedule_show()`, `schedule_hide()` | 125–131 | Xếp lệnh vào hàng đợi |
| `__enter__`, `__exit__` | 135–151 | Dùng với `with` |
| `_on_ui_thread`, `_post`, `_host` | 155–178 | Tiện ích nội bộ |
| `_build()` | 180–213 | Dựng khung chờ |
| `_lock_input()`, `_on_overlay_mapped()`, `_grab()` | 215–248 | Khóa thao tác |
| `_teardown()` | 250–276 | Tháo dỡ và trả tiêu điểm |

### Dòng 1–30 — Docstring đầu tệp và import

```python
# ◄ Docstring nêu các bảo đảm của lớp: không mở cửa sổ riêng, chặn bằng grab, an toàn luồng, gọi trùng vô hại.
"""
ModalLoadingPopup: màn hình chờ dùng chung cho mọi frame/CTkFrame.

Bản này hiển thị một khung nhỏ (ảnh GIF) NGAY TRONG cửa sổ chứa `parent` thay vì mở một
cửa sổ Toplevel:
- Luôn nằm giữa `parent` và tự đi theo khi cửa sổ di chuyển/đổi kích thước (không cần bind <Configure>).
- Không nổi đè lên ứng dụng khác
- Khóa thao tác chuột/bàn phím của toàn ứng dụng bằng `grab` thay vì vô hiệu hóa cửa sổ chính
  -> cửa sổ vẫn di chuyển/thu nhỏ được, và không bao giờ bị "kẹt" ở trạng thái vô hiệu hóa.
- An toàn luồng: show()/hide() gọi từ luồng nào cũng được, thao tác Tk luôn chạy trên luồng giao diện.
- Chống gọi trùng: nhiều lệnh show() liên tiếp không sinh thêm khung.
- Có thể dùng như context manager: with ModalLoadingPopup(parent): ... -> auto show/hide.
"""
import logging                                # ◄ ghi lỗi vào log
import threading                              # ◄ để biết luồng đang chạy
import tkinter                                # ◄ cần `tkinter.Misc.bind` ở dòng 229
from tkinter import TclError                  # ◄ lỗi Tk, hay gặp khi widget đã bị hủy
from typing import Optional, Tuple, Union     # ◄ chỉ để khai báo kiểu

import customtkinter                          # ◄ thư viện giao diện

from core.ui_dispatcher import get_dispatcher  # ◄ lấy hàng đợi của cửa sổ gốc
from utils.constants import IMAGE             # ◄ từ điển đường dẫn ảnh của phần mềm
from utils.loading_gif import LoadingGifLabel, preload_gif  # ◄ label phát GIF và hàm giải mã trước
# ◄ đổi đường dẫn tương đối thành tuyệt đối, chạy được cả khi đóng gói exe
from utils.resource import resource_path

logger = logging.getLogger(__name__)          # ◄ logger của module

# ◄ Màu của CustomTkinter: một chuỗi, hoặc cặp (màu giao diện sáng, màu giao diện tối).
ColorType = Union[Tuple[str, str], str]

```

**Vì sao không dùng `CTkToplevel`.** Một cửa sổ riêng phải tự tính lại vị trí mỗi khi cửa sổ chính di chuyển và có thể nổi đè lên phần mềm khác. Khung đặt bằng `place` bên trong cửa sổ thì Tk tự giữ đúng chỗ.

### Dòng 32–61 — Khai báo lớp và tham số của `__init__`

```python
class ModalLoadingPopup:
    # ◄ Docstring lớp.
    """
    Quản lý vòng đời màn hình chờ dạng modal.
    Dùng được cho bất cứ CTkFrame/CTk/Toplevel nào làm 'parent'.
    """

    # ◄ Sau dấu `*`, các tham số phải truyền theo tên. Mặc định: khung 150×150, nền xanh lá ở cả hai giao diện.
    def __init__(self, parent, *, size: Tuple[int, int] = (150, 150), gif_path: Optional[str] = None,
                 gif_size: Tuple[int, int] = (150, 150), text: str = "",
                 fg_color: ColorType = ("#3cb371", "#3cb371"), topmost: bool = True,
                 block_main_window: bool = True):
        # ◄ Docstring giải thích từng tham số.
        """
        Parameters
        ----------
        parent : CTk | CTkFrame
            Widget cha. Khung chờ sẽ nằm giữa widget này.
        size : (w, h)
            Kích thước khung chờ.
        gif_path : str | None
            Đường dẫn GIF. Nếu None -> mặc định assets/images/loading/loading_gif.gif.
        gif_size : (w, h)
            Kích thước hiển thị GIF.
        text : str
            Dòng chữ phụ (nếu cần).
        fg_color : tuple|str
            Màu nền khung chờ.
        topmost : bool
            Giữ lại để tương thích với mã cũ (khung chờ nằm trong cửa sổ nên không còn tác dụng).
        block_main_window : bool
            Nếu True, khóa thao tác chuột/bàn phím của ứng dụng trong lúc chờ.
        """
```

### Dòng 62–80 — Ghi nhớ cấu hình và chuẩn bị trước

```python
        self.parent = parent                  # ◄ widget mà khung chờ sẽ nằm giữa
        self.size = size
        # ◄ không truyền `gif_path` thì lấy GIF mặc định; `resource_path` trả None nếu không thấy tệp
        self.gif_path = gif_path or resource_path(IMAGE["LOADING_GIF"])
        self.gif_size = gif_size
        self.text = text  # Văn bản hiển thị ở giữa
        self.fg_color = fg_color
        self.topmost = topmost                # ◄ chỉ lưu lại, không đoạn nào đọc tới
        self.block_main_window = block_main_window

        self._overlay: Optional[customtkinter.CTkFrame] = None  # ◄ khung chờ đang có trên màn hình (None = không có)
        self._gif_label: Optional[LoadingGifLabel] = None  # ◄ label phát GIF bên trong khung
        self._previous_focus = None           # ◄ widget giữ tiêu điểm bàn phím trước khi khóa, để trả lại
        self._is_showing = False              # ◄ cờ chống hiện/ẩn hai lần
        try:
            self._dispatcher = get_dispatcher(parent)  # ◄ phải gọi trên luồng giao diện ở lần đầu tạo
            # Giải mã GIF trước trong luồng nền để lần hiển thị đầu tiên không phải chờ
            preload_gif(parent, self.gif_path, self.gif_size)  # ◄ bắt đầu giải mã GIF ở luồng nền ngay từ bây giờ
        except (TclError, AttributeError):    # ◄ `parent` đã hủy hoặc không phải widget Tk
            # ◄ không có dispatcher: dùng đường dự phòng ở `_on_ui_thread` và `_post`
            self._dispatcher = None
```

### Dòng 82–111 — `is_showing` và `show()`

```python
    # ----------------------------- Public API -----------------------------

    @property
    def is_showing(self) -> bool:
        """Khung chờ có đang hiển thị hay không."""
        return self._is_showing               # ◄ chỉ đọc cờ, không hỏi Tk

    def show(self):
        """
        Hiển thị màn hình chờ (idempotent). Gọi được từ mọi luồng.
        """
        if not self._on_ui_thread():          # ◄ đang ở luồng nền?
            self._post(self.show)             # ◄ xếp chính `show` vào hàng đợi giao diện
            return                            # ◄ thoát ngay, lượt chạy trên luồng giao diện sẽ làm tiếp

        # Nếu đã được hiển thị thì không tạo thêm
        if self._is_showing:                  # ◄ "idempotent": gọi nhiều lần cho kết quả như gọi một lần
            return

        host = self._host()                   # ◄ cửa sổ chứa parent
        if host is None:                      # ◄ parent đã bị hủy thì thôi
            return
        try:
            self._build(host)                 # ◄ tạo khung và nạp GIF
            self._is_showing = True           # ◄ đánh dấu TRƯỚC khi khóa, vì `_on_overlay_mapped` kiểm tra cờ này
            self._lock_input()                # ◄ chặn thao tác
        except TclError as te:                # ◄ lỗi Tk giữa chừng
            logger.error("Lỗi Tcl khi hiển thị màn hình chờ: %s", te)
            self._is_showing = False
            self._teardown()                  # ◄ dọn phần đã tạo dở để không để lại khung mồ côi
```

### Dòng 113–131 — `hide()` và hai hàm xếp lịch

```python
    def hide(self):
        """
        Ẩn màn hình chờ và mở khóa thao tác (idempotent). Gọi được từ mọi luồng.
        """
        if not self._on_ui_thread():          # ◄ Tk chỉ được đụng từ luồng giao diện
            self._post(self.hide)
            return
        if not self._is_showing:              # ◄ chưa hiện thì không có gì để ẩn
            return
        self._is_showing = False              # ◄ hạ cờ trước để sự kiện đến muộn không khóa lại
        self._teardown()                      # ◄ nhả khóa và hủy khung

    def schedule_show(self):
        """Yêu cầu hiển thị ở lượt xử lý giao diện kế tiếp (an toàn từ mọi luồng)."""
        self._post(self.show)                 # ◄ luôn đi qua hàng đợi, kể cả khi đang ở luồng giao diện

    def schedule_hide(self):
        """Yêu cầu ẩn ở lượt xử lý giao diện kế tiếp (an toàn từ mọi luồng)."""
        self._post(self.hide)                 # ◄ tương tự cho ẩn
```

**Lưu ý thứ tự.** `show()`/`hide()` gọi trực tiếp trên luồng giao diện chạy ngay, còn lời gọi qua hàng đợi chạy sau. Nếu gọi `schedule_show()` (hoặc `show()` từ luồng nền) rồi ngay đó `hide()` trên luồng giao diện, `hide()` chạy trước, thấy chưa có gì nên bỏ qua, sau đó khung mới hiện và nằm lại. `BasePage` không mắc lỗi này vì luôn gọi cả hai trên luồng giao diện.

### Dòng 133–151 — Dùng như context manager

````python
    # ------------------------ Context manager API -------------------------
    # ◄ "Context manager" là đối tượng dùng được với `with`: `__enter__` chạy khi vào khối, `__exit__` chạy khi ra, kể cả khi có lỗi.
    # Chỉ sử dụng trong các tác vụ ngắn, không làm đóng băng UI
    def __enter__(self):
        """
        Ví dụ sử dụng như sau:
        ```python
        popup = ModalLoadingPopup(parent)
        with popup:
            # công việc ngắn: cập nhật UI / gọi hàm nhanh
            do_quick_task()
        ```
        Hàm with sẽ tự động gọi hàm exit khi kết thúc
        """
        self.show()                           # ◄ hiện khung chờ
        return self                           # ◄ giá trị này được gán cho biến sau `as`

    def __exit__(self, exc_type, exc, tb):
        self.hide()                           # ◄ luôn ẩn, dù khối `with` chạy tốt hay lỗi
        return False  # không nuốt exception bên trong with  # ◄ False = ngoại lệ vẫn được ném tiếp cho nơi gọi
````

Hiện chưa nơi nào trong `src/` dùng `with`. Công việc trong khối `with` chạy trên chính luồng giao diện nên GIF sẽ đứng yên; việc lâu phải dùng `run_async(..., loading=True)`.

### Dòng 153–178 — Tiện ích nội bộ: kiểm tra luồng, chuyển lệnh, tìm cửa sổ

```python
    # ---------------------------- Internals -------------------------------

    def _on_ui_thread(self) -> bool:
        """Luồng đang gọi có phải luồng giao diện hay không."""
        if self._dispatcher is not None:      # ◄ trường hợp bình thường
            return self._dispatcher.is_ui_thread()  # ◄ so mã luồng với luồng đã tạo dispatcher
        # ◄ dự phòng: giả định giao diện chạy ở luồng chính
        return threading.current_thread() is threading.main_thread()

    def _post(self, func) -> None:
        """Chuyển lời gọi về luồng giao diện."""
        if self._dispatcher is not None:
            self._dispatcher.post(func)       # ◄ an toàn từ mọi luồng
            return
        try:
            self.parent.after(0, func)        # ◄ dự phòng: nhờ Tk chạy sớm nhất có thể
        except (TclError, RuntimeError) as error:  # ◄ Tk có thể từ chối lời gọi từ luồng khác
            logger.error("Không thể chuyển lệnh màn hình chờ về luồng giao diện: %s", error)

    def _host(self):
        """Cửa sổ (toplevel) chứa parent; None nếu parent đã bị hủy."""
        try:
            if not self.parent.winfo_exists():  # ◄ parent còn tồn tại không
                return None
            return self.parent.winfo_toplevel()  # ◄ cửa sổ cấp cao nhất chứa parent
        except TclError:                      # ◄ hỏi một widget đã hủy có thể ném TclError
            return None
```

### Dòng 180–213 — `_build()`: dựng khung chờ và nạp GIF

```python
    def _build(self, host) -> None:
        """Tạo khung chờ nằm giữa parent và nạp GIF."""
        width, height = self.size             # ◄ mặc định 150×150
        # ◄ Khung là con của CỬA SỔ (không phải của parent) nên đè được lên mọi widget trong cửa sổ.
        overlay = customtkinter.CTkFrame(host, width=width, height=height, corner_radius=0,
                                         fg_color=self.fg_color)
        overlay.pack_propagate(False)         # ◄ giữ đúng kích thước đã đặt, không co theo widget con
        self._overlay = overlay               # ◄ lưu ngay để `_teardown` dọn được nếu bước sau lỗi

        label_color = self.fg_color           # ◄ nền label cùng màu nền khung
        self._gif_label = LoadingGifLabel(overlay, resize=self.gif_size, text=self.text,  # ◄ label phát ảnh động
                                          background_color=label_color)
        self._gif_label.pack(fill="both", expand=True, padx=4, pady=4)  # ◄ lấp đầy khung, chừa viền 4 điểm

        # Căn giữa theo parent nếu parent đang hiển thị; nếu không thì căn giữa cả cửa sổ
        anchor = host                         # ◄ mặc định căn giữa cả cửa sổ
        try:
            # ◄ `winfo_viewable`: parent thực sự đang hiện trên màn hình
            if self.parent is not host and self.parent.winfo_viewable():
                anchor = self.parent          # ◄ căn giữa parent
        except TclError:
            anchor = host
        if anchor is host:
            # ◄ `relx/rely=0.5` là tỉ lệ, nên tự đúng khi cửa sổ đổi kích thước
            overlay.place(relx=0.5, rely=0.5, anchor="center")
        else:
            # ◄ `in_=anchor`: tính vị trí theo anchor dù khung là con của cửa sổ
            overlay.place(in_=anchor, relx=0.5, rely=0.5, anchor="center")
        overlay.lift()                        # ◄ đưa khung lên trên cùng

        # Nạp GIF, nếu lỗi thì thay bằng text
        try:
            if not self.gif_path:             # ◄ `resource_path` không tìm thấy tệp
                raise FileNotFoundError("Không tìm thấy tệp GIF của màn hình chờ")
            self._gif_label.load(self.gif_path)  # ◄ không chặn: khung hình được giải mã ở luồng nền
        except Exception as e:  # pylint: disable=broad-except  # ◄ ảnh hỏng cũng không được làm mất màn hình chờ
            logger.error("Không thể nạp GIF '%s': %s", self.gif_path, e)
            self._gif_label.configure(text="Đang xử lý...", image=None)  # ◄ thay bằng chữ
```

`except` ở dòng 211 chỉ bắt lỗi xảy ra ngay (ví dụ thiếu đường dẫn). Lỗi giải mã tệp hỏng xảy ra ở luồng nền và được `LoadingGifLabel._on_frames_ready()` xử lý, cũng bằng dòng chữ "Đang xử lý...".

### Dòng 215–248 — Khóa thao tác bằng `grab`

```python
    def _lock_input(self) -> None:
        # ◄ `grab_set()` của Tk: mọi sự kiện chuột trong ứng dụng chỉ đến widget giữ grab và các con của nó.
        """Dồn mọi thao tác chuột/bàn phím của ứng dụng vào khung chờ (modal)."""
        if not self.block_main_window or self._overlay is None:  # ◄ người gọi không muốn chặn, hoặc chưa có khung
            return
        overlay = self._overlay
        try:
            overlay.update_idletasks()        # ◄ để Tk xếp chỗ xong cho khung vừa đặt
            if overlay.winfo_viewable():      # ◄ chỉ grab được widget đang hiện
                self._grab(overlay)
                return
        except TclError:                      # ◄ lỗi thì thử cách chờ bên dưới
            pass
        # Chưa hiển thị được (cửa sổ đang ẩn/thu nhỏ): khóa ngay khi khung chờ xuất hiện
        try:
            # ◄ Gọi thẳng `bind` của tkinter vì `CTkFrame.bind` gắn vào canvas bên trong; "+" nghĩa là thêm, không ghi đè.
            tkinter.Misc.bind(overlay, "<Map>", self._on_overlay_mapped, "+")
        except TclError:
            pass

    def _on_overlay_mapped(self, _event=None) -> None:
        if self._is_showing and self._overlay is not None:  # ◄ có thể đã `hide()` trước khi khung kịp hiện
            try:
                self._grab(self._overlay)     # ◄ khóa ngay khi khung xuất hiện
            except TclError:
                pass

    def _grab(self, overlay) -> None:
        if self._previous_focus is None:      # ◄ chỉ nhớ lần đầu, tránh ghi đè bằng chính khung chờ
            try:
                self._previous_focus = overlay.winfo_toplevel().focus_get()  # ◄ widget đang giữ tiêu điểm bàn phím
            except (KeyError, TclError):
                # focus_get có thể lỗi khi tiêu điểm đang ở hộp thoại hệ thống
                self._previous_focus = None
        overlay.grab_set()                    # ◄ dồn chuột vào khung chờ
        overlay.focus_set()                   # ◄ chuyển bàn phím sang khung để phím không rơi vào ô nhập đang dở
```

Grab ở đây là grab cục bộ: chỉ chặn trong ứng dụng này, thanh tiêu đề vẫn kéo và thu nhỏ được. Tk chỉ có một grab hiện hành, không xếp chồng. Nếu hai đối tượng popup (hai trang) cùng hiện, khung hiện sau giành grab; khi nó đóng, grab được nhả hẳn dù khung trước vẫn còn trên màn hình.

### Dòng 250–276 — `_teardown()`: nhả khóa, dừng GIF, hủy khung, trả tiêu điểm

```python
    def _teardown(self) -> None:
        """Nhả khóa, dừng GIF, hủy khung chờ và trả tiêu điểm về widget trước đó."""
        # ◄ lấy ra và xóa tham chiếu trong một dòng, gọi lại lần nữa sẽ không làm gì
        overlay, self._overlay = self._overlay, None
        label, self._gif_label = self._gif_label, None  # ◄ tương tự cho label
        previous_focus, self._previous_focus = self._previous_focus, None  # ◄ tương tự cho tiêu điểm đã nhớ

        if overlay is not None:
            try:
                overlay.grab_release()        # ◄ nhả khóa trước tiên
            except TclError:
                pass
        if label is not None:
            try:
                label.unload()                # ◄ hủy hẹn giờ ảnh động và trả khung hình cho bộ nhớ đệm
            except Exception as e:  # pylint: disable=broad-except  # ◄ lỗi ở đây không được cản việc hủy khung
                logger.debug("Lỗi unload GIF (bỏ qua): %s", e)
        if overlay is not None:
            try:
                overlay.destroy()             # ◄ hủy khung, label con bị hủy theo
            except TclError:
                pass
        if previous_focus is not None:
            try:
                if previous_focus.winfo_exists():  # ◄ widget cũ có thể đã bị hủy trong lúc chờ
                    previous_focus.focus_set()  # ◄ trả bàn phím về chỗ cũ
            except TclError:
                pass
```

**Tóm tắt luồng chạy**

- `run_async(loading=True)` → `BasePage.show_loading()` tăng bộ đếm; lượt đầu tạo popup (nếu chưa có) và gọi `show()`.
- `__init__` gọi `preload_gif()` để giải mã trước.
- `show()` → `_build()` → `_lock_input()` → `_grab()`.
- Tác vụ xong → `hide_loading()`; bộ đếm về 0 → `hide()` → `_teardown()`.
- Trang bị hủy → `cleanup()` gọi `hide()`.

**Lưu ý khi sửa tệp này**

- Khung là con của cửa sổ chứ không phải của `parent`: hủy `parent` không tự gỡ khung. Nơi dùng trực tiếp lớp này phải gọi `hide()` trước khi hủy, nếu không khung và grab còn lại, người dùng không bấm được gì.
- Muốn đếm lượt (nhiều tác vụ cùng chờ) thì dùng `BasePage.show_loading()`; bản thân lớp này chỉ có bật/tắt.

---

## `src/utils/loading_gif.py`

**Vai trò.** `LoadingGifLabel` là một `CTkLabel` phát ảnh GIF bằng cách đổi ảnh theo hẹn giờ `after`. Khung hình được giải mã ở luồng nền và giữ trong bộ nhớ đệm dùng chung `_FRAME_CACHE`. Trong phần mềm, chỉ `src/utils/modal_loading.py` dùng nó: `preload_gif()` trong `ModalLoadingPopup.__init__`, còn `load()`/`unload()` trong `_build()`/`_teardown()`. Tệp dựa vào Pillow và `get_dispatcher()`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–37 | Giới hạn bộ nhớ và tốc độ |
| `decode_gif_frames()` | 39–68 | GIF → danh sách ảnh đã thu nhỏ |
| `_GifFrameCache` | 71–155 | Bộ nhớ đệm có đếm người dùng và tự giải phóng |
| `_FRAME_CACHE`, `_source_pixel_size()`, `preload_gif()` | 158–173 | Đối tượng dùng chung và hàm tiện ích |
| `LoadingGifLabel` | 176–289 | Widget phát ảnh động |
| Khối `__main__` | 292–300 | Chạy thử riêng tệp |

### Dòng 1–37 — Docstring, import và các hằng số

```python
# ◄ Docstring: giải mã một lần, thu nhỏ, tự giải phóng, không để sót hẹn giờ.
"""
Label hiển thị ảnh GIF động với customtkinter (dùng cho màn hình chờ).

- Khung hình được giải mã MỘT lần trong luồng nền rồi dùng lại cho mọi label khác (cùng tệp GIF và cùng kích thước hiển thị).
- Khung hình được thu nhỏ về đúng kích thước hiển thị và giảm số khung -> ít bộ nhớ, ít CPU.
- Bộ nhớ đệm tự giải phóng sau một lúc không dùng (ứng dụng nằm dưới khay hệ thống không giữ ảnh).
- Vòng lặp `after` luôn được hủy khi unload/destroy -> không còn lỗi "invalid command name".
"""
import logging                                # ◄ ghi log
import math                                   # ◄ dùng `ceil` (làm tròn lên)
import threading                              # ◄ khóa, luồng giải mã và hẹn giờ `Timer`
import time                                   # ◄ đồng hồ `monotonic` để đo thời gian rảnh
from tkinter import TclError                  # ◄ lỗi Tk
from typing import Callable, Dict, List, Optional, Tuple  # ◄ khai báo kiểu

import customtkinter                          # ◄ giao diện
from PIL import Image                         # ◄ Pillow: đọc và thu nhỏ ảnh

from core.ui_dispatcher import get_dispatcher  # ◄ hàng đợi về luồng giao diện

# Ghi lại nhật ký hoạt động
logger = logging.getLogger(__name__)

# Kích thước mặc định khi không truyền `resize`
DEFAULT_GIF_SIZE = (30, 30)                   # ◄ đơn vị: điểm ảnh ở tỉ lệ 100%
# Số khung hình tối đa giữ trong bộ nhớ; GIF nhiều khung hơn sẽ được lấy cách quãng
MAX_FRAMES = 60
# Khoảng cách tối thiểu giữa hai khung hình (mili giây) ~ tối đa 20 khung/giây
MIN_FRAME_DELAY_MS = 50
# Giữ khung hình gốc lớn hơn kích thước hiển thị tối đa bấy nhiêu lần để nét trên màn hình DPI cao
MAX_SOURCE_SCALE = 1.5
# Sau bấy nhiêu giây không còn label nào dùng thì giải phóng khung hình khỏi bộ nhớ
IDLE_EVICT_SECONDS = 120.0                    # ◄ 2 phút

FrameKey = Tuple[str, int, int]               # ◄ khóa bộ đệm: (đường dẫn, rộng, cao) tính bằng điểm ảnh
# ◄ kết quả giải mã của một khóa
FrameSet = Tuple[List[Image.Image], int]   # (danh sách khung hình PIL, độ trễ giữa hai khung - ms)

```

### Dòng 39–69 — `decode_gif_frames()`: giải mã và thu nhỏ

```python
def decode_gif_frames(source, pixel_size: Tuple[int, int]) -> FrameSet:
    # ◄ Chỉ dùng Pillow, không đụng Tk, nên chạy được ở luồng nền.
    """
    Giải mã GIF thành danh sách khung hình PIL đã thu nhỏ về `pixel_size`.
    Hàm thuần PIL nên chạy được trong luồng nền.
    """
    should_close = isinstance(source, str)    # ◄ chuỗi = đường dẫn do hàm này mở, nên cũng phải tự đóng
    image = Image.open(source) if should_close else source  # ◄ không phải chuỗi thì coi là ảnh PIL đã mở sẵn
    try:
        total = max(1, int(getattr(image, "n_frames", 1)))  # ◄ số khung của GIF; ảnh tĩnh tính là 1
        base_delay = image.info.get("duration") or 100  # ◄ thời gian hiện mỗi khung (ms), thiếu thì 100
        try:
            base_delay = max(10, int(base_delay))  # ◄ ít nhất 10 ms
        except (TypeError, ValueError):       # ◄ giá trị trong tệp không phải số
            base_delay = 100

        # Lấy cách quãng để vừa không vượt MAX_FRAMES vừa không nhanh hơn MIN_FRAME_DELAY_MS
        # ◄ `step` = cứ bao nhiêu khung gốc thì giữ một khung
        step = max(1, math.ceil(total / MAX_FRAMES), math.ceil(MIN_FRAME_DELAY_MS / base_delay))
        # ◄ kích thước đích, tối thiểu 1 điểm ảnh
        width, height = max(1, int(pixel_size[0])), max(1, int(pixel_size[1]))

        frames: List[Image.Image] = []
        for index in range(0, total, step):   # ◄ duyệt 0, step, 2*step...
            image.seek(index)                 # ◄ nhảy tới khung số `index`
            frame = image.convert("RGBA")     # ◄ RGBA: có kênh trong suốt, ra một bản sao độc lập
            if frame.width > width or frame.height > height:  # ◄ chỉ thu nhỏ khi ảnh lớn hơn đích
                # ◄ LANCZOS: thuật toán thu nhỏ cho ảnh nét
                frame = frame.resize((width, height), Image.Resampling.LANCZOS)
            frames.append(frame)
        return frames, base_delay * step      # ◄ giãn độ trễ theo `step` để tốc độ tổng thể không đổi
    finally:                                  # ◄ luôn chạy, kể cả khi lỗi
        if should_close:
            image.close()                     # ◄ trả tệp lại cho Windows

```

**Ví dụ thật.** GIF mặc định (`assets/images/loading/loading_gif.gif`) rộng 600×600, 120 khung, mỗi khung 30 ms. `step = max(1, ceil(120/60)=2, ceil(50/30)=2) = 2`, nên giữ 60 khung, mỗi khung 60 ms. Thu về 150×150 thì chiếm khoảng 5 MB (60 × 150 × 150 × 4 byte), 225×225 thì khoảng 12 MB; để nguyên 600×600 và đủ 120 khung sẽ là khoảng 170 MB. Độ trễ chỉ lấy từ khung đầu, nên GIF có khung nhanh khung chậm sẽ phát đều nhịp.

### Dòng 71–80 — `_GifFrameCache`: các sổ theo dõi

```python
class _GifFrameCache:
    # ◄ Một đối tượng dùng chung; `_lock` bảo vệ các từ điển khi luồng giao diện, luồng giải mã và Timer cùng truy cập.
    """Bộ nhớ đệm khung hình GIF dùng chung cho mọi LoadingGifLabel (an toàn đa luồng)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frames: Dict[FrameKey, FrameSet] = {}  # ◄ khóa → khung hình đã giải mã
        # ◄ khóa → các hàm đang chờ luồng giải mã trả kết quả
        self._waiters: Dict[FrameKey, List[Callable[[Optional[FrameSet]], None]]] = {}
        self._users: Dict[FrameKey, int] = {}  # ◄ khóa → số label đang dùng
        self._idle_since: Dict[FrameKey, float] = {}  # ◄ khóa → thời điểm người dùng cuối cùng rời đi
        self._evict_timer: Optional[threading.Timer] = None  # ◄ hẹn giờ dọn bộ nhớ (None = chưa hẹn)
```

### Dòng 82–104 — `request()`: xin khung hình

```python
    def request(self, key: FrameKey, callback: Callable[[Optional[FrameSet]], None]) -> None:
        """
        Lấy khung hình cho `key`. `callback(frame_set)` được gọi NGAY nếu đã có trong bộ nhớ đệm,
        ngược lại được gọi từ luồng nền sau khi giải mã xong (frame_set=None nếu lỗi).
        Mỗi lần request thành công phải đi kèm một lần release().
        """
        with self._lock:
            self._users[key] = self._users.get(key, 0) + 1  # ◄ thêm một người dùng
            self._idle_since.pop(key, None)   # ◄ đang được dùng lại, không còn "rảnh"
            cached = self._frames.get(key)    # ◄ đã giải mã từ trước chưa
            if cached is None:
                waiters = self._waiters.get(key)
                if waiters is not None:
                    # ◄ nhập vào danh sách chờ, không mở luồng thứ hai
                    waiters.append(callback)   # Đang có luồng giải mã -> chờ chung
                    return
                self._waiters[key] = [callback]  # ◄ người đầu tiên: tạo danh sách chờ
        if cached is not None:
            # ◄ gọi NGOÀI khóa: hàm gọi lại có thể gọi `release()`, mà `Lock` không cho cùng luồng khóa hai lần
            callback(cached)
            return
        # Nạp sẵn các bộ đọc định dạng ảnh của PIL ngay trên luồng đang gọi (chỉ tốn ở lần đầu):
        # nếu để luồng giải mã nạp, luồng giao diện mở ảnh cùng lúc sẽ phải chờ khóa import của nó.
        Image.preinit()                       # ◄ đăng ký sẵn các bộ đọc định dạng cơ bản của Pillow
        # ◄ `daemon=True`: không cản chương trình thoát
        threading.Thread(target=self._decode, args=(key,), name="GifDecode", daemon=True).start()
```

### Dòng 106–120 — `_decode()`: chạy trong luồng `GifDecode`

```python
    def _decode(self, key: FrameKey) -> None:
        frame_set: Optional[FrameSet] = None
        try:
            # ◄ `key[0]` là đường dẫn, `key[1], key[2]` là rộng và cao
            frame_set = decode_gif_frames(key[0], (key[1], key[2]))
        except Exception as exc:  # pylint: disable=broad-except  # ◄ tệp thiếu/hỏng: kết quả giữ là None
            logger.error("Không thể giải mã GIF '%s': %s", key[0], exc)
        with self._lock:
            if frame_set is not None:
                self._frames[key] = frame_set  # ◄ chỉ lưu khi thành công, lần sau lỗi sẽ được thử lại
            waiters = self._waiters.pop(key, [])  # ◄ lấy và xóa danh sách chờ trong cùng một lần khóa, không sót ai
        for callback in waiters:              # ◄ gọi ngoài khóa
            try:
                callback(frame_set)
            # ◄ một hàm lỗi không được làm những người chờ còn lại mất kết quả
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi khi trả khung hình GIF")
```

### Dòng 122–148 — `release()` và `_evict_idle()`: giải phóng khi không ai dùng

```python
    def release(self, key: FrameKey) -> None:
        """Báo một label không còn dùng `key`. Hết người dùng thì hẹn giờ giải phóng bộ nhớ."""
        with self._lock:
            remaining = self._users.get(key, 0) - 1  # ◄ số người dùng còn lại sau khi trừ mình
            if remaining > 0:                 # ◄ vẫn còn label khác dùng
                self._users[key] = remaining
                return
            self._users.pop(key, None)
            self._idle_since[key] = time.monotonic()  # ◄ bắt đầu tính thời gian rảnh
            if self._evict_timer is None:     # ◄ chỉ cần một Timer cho cả bộ đệm
                # ◄ `threading.Timer` chạy một hàm sau số giây cho trước, ở luồng riêng.
                self._evict_timer = threading.Timer(IDLE_EVICT_SECONDS + 1.0, self._evict_idle)
                self._evict_timer.daemon = True
                self._evict_timer.start()

    def _evict_idle(self) -> None:
        with self._lock:                      # ◄ chạy ở luồng của Timer nên phải khóa
            self._evict_timer = None
            now = time.monotonic()            # ◄ thời gian đơn điệu, không bị ảnh hưởng khi đổi giờ máy
            for key, since in list(self._idle_since.items()):  # ◄ `list(...)` sao ra để xóa được trong lúc duyệt
                if now - since >= IDLE_EVICT_SECONDS:  # ◄ rảnh đủ 120 giây
                    self._idle_since.pop(key, None)
                    self._frames.pop(key, None)  # ◄ bỏ khung hình, Python thu hồi bộ nhớ
            if self._idle_since:
                # Vẫn còn mục chưa đủ thời gian rảnh -> kiểm tra lại sau
                # ◄ hẹn kiểm tra lại sau 60 giây
                self._evict_timer = threading.Timer(IDLE_EVICT_SECONDS / 2, self._evict_idle)
                self._evict_timer.daemon = True
                self._evict_timer.start()
```

### Dòng 150–173 — `preload()`, bộ đệm dùng chung và hai hàm tiện ích

```python
    def preload(self, path: Optional[str], pixel_size: Tuple[int, int]) -> None:
        """Giải mã trước trong luồng nền để lần hiển thị đầu tiên không phải chờ."""
        if not path:                          # ◄ không có đường dẫn thì thôi
            return
        key = (path, int(pixel_size[0]), int(pixel_size[1]))
        # ◄ Xin rồi trả ngay khi có kết quả: khung hình ở lại bộ đệm thêm ít nhất 120 giây. `_key=key` chốt giá trị khóa.
        self.request(key, lambda _frames, _key=key: self.release(_key))


_FRAME_CACHE = _GifFrameCache()               # ◄ một bộ đệm cho toàn chương trình


def _source_pixel_size(widget, size: Tuple[int, int]) -> Tuple[int, int]:
    """Kích thước điểm ảnh cần giữ cho khung hình gốc, theo tỉ lệ co giãn (DPI) của cửa sổ."""
    try:
        # ◄ hệ số phóng DPI mà CustomTkinter đang dùng cho cửa sổ này
        scaling = float(customtkinter.ScalingTracker.get_widget_scaling(widget))
    except Exception:  # pylint: disable=broad-except  # ◄ widget chưa được CustomTkinter theo dõi
        scaling = 1.0
    scaling = min(max(scaling, 1.0), MAX_SOURCE_SCALE)  # ◄ kẹp trong khoảng 1.0 đến 1.5
    return max(1, round(size[0] * scaling)), max(1, round(size[1] * scaling))  # ◄ kích thước điểm ảnh thật cần giữ


def preload_gif(widget, path: Optional[str], size: Tuple[int, int]) -> None:
    """Giải mã trước GIF `path` (hiển thị ở kích thước `size`) trong luồng nền."""
    # ◄ dùng cùng cách tính với `load()` để trúng đúng khóa
    _FRAME_CACHE.preload(path, _source_pixel_size(widget, size))
```

Ví dụ kích thước hiển thị 150×150: màn hình 100% giữ khung 150×150; 125% giữ 188×188; từ 150% trở lên giữ 225×225 (ở 200% ảnh được phóng lên nên hơi mềm).

### Dòng 176–194 — `LoadingGifLabel.__init__`

```python
class LoadingGifLabel(customtkinter.CTkLabel):
    """
    Label hiển thị ảnh gif với customtkinter
    """
    def __init__(self, master=None, background_color="#3cb371", resize=None, text='', **kwargs):
        super().__init__(master, **kwargs)    # ◄ `master`: widget cha; `**kwargs` chuyển tiếp cho `CTkLabel`
        self.configure(text=text, fg_color=background_color)  # ◄ chữ và màu nền
        self.resize = resize or DEFAULT_GIF_SIZE  # ◄ kích thước hiển thị
        self.frames: List[customtkinter.CTkImage] = []  # ◄ các khung hình dạng `CTkImage`
        self.loc = 0                          # ◄ chỉ số khung đang hiện
        self.delay = 100                      # ◄ số mili giây giữa hai khung
        self._after_id: Optional[str] = None  # ◄ mã lời hẹn `after` đang chờ, để hủy được
        self._cache_key: Optional[FrameKey] = None  # ◄ khóa bộ đệm đang giữ, để trả lại
        self._load_token = 0      # Tăng mỗi lần load/unload để bỏ qua kết quả giải mã cũ
        self._destroyed = False
        try:
            self._dispatcher = get_dispatcher(self)  # ◄ hàng đợi của cửa sổ gốc
        except (TclError, AttributeError):
            self._dispatcher = None
```

### Dòng 196–223 — `load()`: nạp GIF

```python
    def load(self, im):
        """
        Tải ảnh gif và hiển thị lên label theo vòng lặp.
        `im` là đường dẫn tệp GIF (khuyên dùng, có bộ nhớ đệm) hoặc đối tượng PIL.Image.
        Không chặn giao diện: nếu khung hình chưa sẵn sàng thì GIF tự chạy khi giải mã xong.
        """
        self.unload()                         # ◄ dừng ảnh cũ và tăng `_load_token`
        size = self.resize or DEFAULT_GIF_SIZE
        self.resize = size
        token = self._load_token              # ◄ "số phiếu" của lần nạp này

        if not isinstance(im, str):           # ◄ nhận cả đối tượng `PIL.Image`
            # Đối tượng ảnh do nơi gọi tự mở: giải mã trực tiếp, không dùng bộ nhớ đệm
            # ◄ giải mã ngay trên luồng đang gọi (có chặn giao diện)
            frames, delay = decode_gif_frames(im, _source_pixel_size(self, size))
            self._start(frames, delay)
            return

        key = (im, *_source_pixel_size(self, size))  # ◄ `*` trải cặp (rộng, cao) vào tuple khóa
        self._cache_key = key                 # ◄ nhớ khóa để `unload()` gọi `release()`

        # ◄ Hàm lồng bên trong: giữ được `self` và `token` của lần gọi này.
        def on_frames(frame_set: Optional[FrameSet]) -> None:
            # Có thể được gọi từ luồng nền -> chuyển về luồng giao diện
            if self._dispatcher is not None:
                # ◄ `run`: chạy ngay nếu đang ở luồng giao diện, không thì xếp hàng
                self._dispatcher.run(self._on_frames_ready, token, frame_set)
            else:
                self._on_frames_ready(token, frame_set)

        _FRAME_CACHE.request(key, on_frames)  # ◄ trúng bộ đệm thì `on_frames` chạy ngay trong dòng này
```

### Dòng 225–249 — `_on_frames_ready()` và `_start()`

```python
    def _on_frames_ready(self, token: int, frame_set: Optional[FrameSet]) -> None:
        if self._destroyed or token != self._load_token:  # ◄ label đã hủy, hoặc kết quả thuộc lần nạp cũ
            return
        if not frame_set or not frame_set[0]:  # ◄ giải mã lỗi hoặc không có khung nào
            try:
                if not self.cget("text"):     # ◄ không đè chữ nơi gọi đã đặt
                    self.configure(text="Đang xử lý...")
            except TclError:
                pass
            return
        self._start(frame_set[0], frame_set[1])  # ◄ (khung hình, độ trễ)

    def _start(self, pil_frames: List[Image.Image], delay: int) -> None:
        size = self.resize or DEFAULT_GIF_SIZE
        # ◄ `CTkImage` tự co theo DPI; phải tạo trên luồng giao diện
        self.frames = [customtkinter.CTkImage(frame, size=size) for frame in pil_frames]
        self.delay = max(MIN_FRAME_DELAY_MS, int(delay))  # ◄ không nhanh hơn 20 khung/giây
        self.loc = 0
        if not self.frames:
            return
        try:
            self.configure(image=self.frames[0])  # ◄ hiện khung đầu
        except TclError:                      # ◄ label đã bị hủy
            return
        if len(self.frames) > 1:              # ◄ GIF một khung thì không cần hẹn giờ
            self._after_id = self.after(self.delay, self.next_frame)  # ◄ hẹn đổi khung tiếp theo
```

`_load_token` giải quyết tình huống: giải mã còn đang chạy thì khung chờ đã đóng. Kết quả về muộn mang số phiếu cũ nên bị bỏ, không chạm vào label đã hủy.

### Dòng 251–267 — `unload()`: dừng ảnh và trả bộ nhớ

```python
    def unload(self):
        """
        Dừng hoạt ảnh và giải phóng khung hình của label này.
        Nên gọi trước khi hủy label (destroy() cũng tự gọi).
        """
        self._load_token += 1                 # ◄ làm vô hiệu mọi kết quả giải mã đang chờ
        after_id, self._after_id = self._after_id, None  # ◄ lấy mã hẹn giờ và xóa luôn
        if after_id is not None:
            try:
                self.after_cancel(after_id)   # ◄ không để `after` gọi vào label sắp hủy
            except (TclError, ValueError):
                pass
        self.frames = []                      # ◄ bỏ tham chiếu tới các ảnh
        self.loc = 0
        key, self._cache_key = self._cache_key, None
        if key is not None:                   # ◄ chỉ trả khi thật sự đã xin, mỗi `request` đúng một `release`
            _FRAME_CACHE.release(key)         # ◄ báo bộ đệm là label này không dùng nữa
```

### Dòng 269–289 — `next_frame()` và `destroy()`

```python
    def next_frame(self):
        """
        Hiển thị khung hình tiếp theo trong ảnh GIF
        """
        self._after_id = None                 # ◄ lời hẹn vừa chạy xong
        if self._destroyed or not self.frames:  # ◄ đã dừng thì không hẹn tiếp
            return
        self.loc = (self.loc + 1) % len(self.frames)  # ◄ `%` quay về khung 0 sau khung cuối
        try:
            self.configure(image=self.frames[self.loc])  # ◄ đổi ảnh
            self._after_id = self.after(self.delay, self.next_frame)  # ◄ tự hẹn lần sau: đó là vòng lặp ảnh động
        except TclError:
            # Label đã bị hủy giữa chừng
            self.frames = []

    def destroy(self):
        """Hủy label: dừng hoạt ảnh trước để không còn lời gọi `after` treo."""
        if not self._destroyed:               # ◄ chỉ dọn một lần
            self._destroyed = True
            self.unload()                     # ◄ hủy hẹn giờ và trả khung hình
        super().destroy()                     # ◄ hủy widget thật
```

Khi `_teardown()` gọi `overlay.destroy()`, Tk hủy lần lượt các widget con và gọi `destroy()` này, nên ảnh động luôn được dừng kể cả khi quên `unload()`.

### Dòng 292–300 — Chạy thử riêng tệp

```python
if __name__ == "__main__":                    # ◄ chỉ chạy khi gọi trực tiếp tệp, không chạy khi được import
    # Chạy thử trực tiếp tệp này: python src/utils/loading_gif.py
    from utils.resource import resource_path  # ◄ import tại đây vì chỉ phần chạy thử cần

    root = customtkinter.CTk()                # ◄ cửa sổ thử
    lbl = LoadingGifLabel(root, resize=(200, 200))
    lbl.pack(fill='both', expand=True)
    lbl.load(resource_path("assets\\images\\loading\\loading_gif.gif"))  # ◄ đường dẫn GIF mặc định
    root.mainloop()                           # ◄ vòng lặp sự kiện của cửa sổ thử
```

**Lưu ý về khối chạy thử.** Lệnh ghi trong chú thích (`python src/utils/loading_gif.py`) chỉ đưa thư mục `src/utils` vào đường dẫn tìm module, nên dòng 19 (`from core.ui_dispatcher ...`) sẽ báo `ModuleNotFoundError`, trừ khi đã đặt `PYTHONPATH=src`.

**Tóm tắt luồng chạy**

- `preload_gif()` → `request()` → luồng `GifDecode` → `decode_gif_frames()` → `release()`.
- `load()` → `request()`: có sẵn thì dùng ngay, chưa thì chờ luồng giải mã.
- `_on_frames_ready()` (luồng giao diện) → `_start()` → `next_frame()` lặp bằng `after`.
- `unload()`/`destroy()` → hủy hẹn giờ, `release()`; 2–3 phút không ai dùng thì khung hình bị xóa khỏi bộ nhớ.

**Lưu ý khi sửa tệp này**

- Mỗi `request()` phải có đúng một `release()`; thiếu thì khung hình nằm trong RAM mãi, thừa thì có thể bị xóa khi label khác còn đang tính là người dùng.
- Đổi cách tính kích thước phải sửa ở `_source_pixel_size()` để `preload` và `load` vẫn cùng một khóa.
- Không tạo `CTkImage` hay gọi widget trong `_decode()` (luồng nền).
