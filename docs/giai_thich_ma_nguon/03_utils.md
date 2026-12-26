# Tiện ích dùng chung (src/utils)

Nhóm tệp này là các tiện ích nhỏ, không gắn với màn hình nào, được nhiều phần của phần mềm dùng lại: tìm tài nguyên, liệt kê driver ODBC, bảo đảm chỉ một bản phần mềm chạy, bảo vệ bí mật bằng Windows DPAPI, và mô tả máy đang chạy phần mềm để ghi cùng phiên đăng nhập. Ba tệp `check_running.py`, `secret_box.py`, `secure_session_store.py` gắn chặt với Windows (mutex, event, DPAPI) và gọi thẳng hàm của hệ điều hành qua `ctypes`, nên tài liệu giải thích kỹ từng lời gọi. Thư mục `src/utils` còn những tệp khác (`constants.py`, `app_config.py`, `loading_gif.py`, `modal_loading.py`...) không thuộc tài liệu này.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/utils/resource.py`](../../src/utils/resource.py) | 42 | Đổi đường dẫn tương đối của tài nguyên thành đường dẫn tuyệt đối; thay ảnh thiếu bằng ảnh mặc định |
| [`src/utils/utils.py`](../../src/utils/utils.py) | 50 | Liệt kê ODBC Driver cho SQL Server; tính cỡ chữ theo DPI màn hình |
| [`src/utils/check_running.py`](../../src/utils/check_running.py) | 178 | Chỉ cho một bản phần mềm chạy (mutex) và gọi bản đang chạy hiện cửa sổ (event) |
| [`src/utils/secret_box.py`](../../src/utils/secret_box.py) | 170 | Mã hóa chuỗi bí mật thành dạng `dpapi:...`; đọc/ghi tệp JSON có trường bí mật |
| [`src/utils/secure_session_store.py`](../../src/utils/secure_session_store.py) | 330 | Lớp bọc Windows DPAPI, hàm ghi tệp kiểu nguyên tử, kho lưu phiên "ghi nhớ đăng nhập" |
| [`src/utils/device_info.py`](../../src/utils/device_info.py) | 102 | Tạo và tách chuỗi mô tả thiết bị (tên máy, người dùng Windows, hệ điều hành, cách đăng nhập) ghi cùng mỗi phiên đăng nhập |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: trong các khối mã, phần sau dấu `# ◄` là lời giải thích của tài liệu, không có trong tệp nguồn. Chú thích bắt đầu bằng `#` thường (không có `◄`) là chú thích gốc của tác giả. Các tệp khác được nhắc bằng tên hàm hoặc tên lớp; chỗ nào có kèm số dòng thì số đó tính theo mã nguồn ngày 2026-12-25. Danh sách nơi gọi lấy bằng Grep và không tính `src/services/email_service.py` (tệp đó không được mở trong đợt viết tài liệu này). Các tệp `src/core/...` được nhắc ở đây đã có giải thích trong [`02_core.md`](02_core.md).

---

## `src/utils/resource.py`

**Vai trò.** Tệp có một hàm duy nhất, `resource_path()`. Hàm đổi đường dẫn tương đối của một tài nguyên (ảnh, biểu tượng, gif, tệp cấu hình đi kèm) thành đường dẫn tuyệt đối, dùng được cả khi chạy mã nguồn lẫn khi chạy bản `.exe`. Việc tìm tệp do `find_resource()` trong `src/core/paths.py` làm. Tệp này thêm hai việc: ghi một dòng cảnh báo vào log khi thiếu tài nguyên, và thay ảnh thiếu bằng ảnh mặc định `IMAGE["DEFAULT_IMG"]` để giao diện không sập chỉ vì một tấm ảnh.

Nơi gọi:

| Nơi gọi | Dùng để |
|---|---|
| `App.__init__` và `App._set_window_icon` trong `src/main.py` | Biểu tượng ở khay hệ thống (truyền cho `TrayIcon`), biểu tượng cửa sổ chính |
| `AppToplevel.__init__` trong `src/gui/app_toplevel.py` | Biểu tượng của mọi cửa sổ phụ (đăng nhập, cấu hình CSDL, tạo tài khoản, đổi tên cuộc trò chuyện) |
| `load_pil_image()` trong `src/gui/images.py` | Nạp ảnh cho giao diện; `load_ctk_image()` cùng tệp gọi hàm này |
| `LoginWindow._start_oauth` trong `src/gui/login_gui.py`, và `src/gui/home_window.py` | Tìm tệp `GOOGLE_CLIENT_SECRET_FILE` cho đăng nhập bằng Google |
| `src/utils/modal_loading.py` | Tìm ảnh gif của khung chờ (`IMAGE["LOADING_GIF"]`) |
| `src/gui/sonla_window.py` | Biểu tượng cửa sổ (bốn chỗ) |
| `PathsTests` trong `tests/test_core.py` | Kiểm thử cả ba kiểu kết quả |

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng | 1–15 | Danh sách đuôi ảnh, tập ghi nhớ tài nguyên đã cảnh báo |
| `resource_path()` | 18–42 | Tìm tài nguyên; thiếu thì cảnh báo và trả ảnh mặc định hoặc `None` |

### Dòng 1–15 — Docstring, import và hai biến cấp mô-đun

```python
# ◄ Docstring của tệp: một câu nêu việc tệp làm.
"""
Tìm đường dẫn tệp tài nguyên (ảnh, gif, tệp cấu hình đi kèm) của ứng dụng.
"""
import logging
import os

from core.paths import bundle_dir, find_resource    # ◄ hai hàm của src/core/paths.py: thư mục gói tài nguyên, và tìm tệp theo đường dẫn tương đối
from utils.constants import IMAGE    # ◄ bảng đường dẫn các ảnh của app; ở đây chỉ dùng IMAGE["DEFAULT_IMG"]

logger = logging.getLogger(__name__)    # ◄ logger tên "utils.resource"; bản ghi đi về logger gốc do setup_logging() cấu hình

# Các đuôi tệp ảnh sẽ được thay bằng ảnh mặc định khi không tìm thấy
_IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.ico')    # ◄ để ở dạng bộ (tuple) vì str.endswith() nhận thẳng một bộ; không có '.gif'
# Mỗi tài nguyên thiếu chỉ cảnh báo một lần để không làm đầy tệp log
_reported_missing = set()    # ◄ tập các đường dẫn đã cảnh báo; sống suốt thời gian chương trình chạy
```

### Dòng 18–42 — `resource_path()`: tìm tài nguyên, có phương án dự phòng cho ảnh

```python
def resource_path(relative_path):
    """
    Trả về đường dẫn tuyệt đối tới tệp tài nguyên, dùng được cả khi chạy mã nguồn lẫn khi
    đóng gói bằng PyInstaller, và KHÔNG phụ thuộc thư mục đang đứng khi mở chương trình.

    - Tìm thấy                        -> đường dẫn tuyệt đối (str)
    - Không thấy, là ảnh png/jpg/ico  -> đường dẫn ảnh mặc định IMAGE["DEFAULT_IMG"]
    - Không thấy, loại tệp khác       -> None
    """
    found = find_resource(relative_path)    # ◄ tìm lần lượt trong gói tài nguyên, thư mục cài đặt, thư mục đang đứng; không thấy thì None
    if found is not None:
        return str(found)    # ◄ đổi Path thành chuỗi vì nơi gọi (iconbitmap, Image.open...) đang dùng chuỗi

    key = str(relative_path)    # ◄ str() để None hay Path cũng làm khóa được
    if key not in _reported_missing:
        _reported_missing.add(key)
        logger.warning("Không tìm thấy tài nguyên: %s", relative_path)    # ◄ mỗi tài nguyên thiếu chỉ ghi một dòng trong cả phiên chạy

    if key.lower().endswith(_IMAGE_EXTENSIONS):    # ◄ đúng nếu tên tệp (đã đổi sang chữ thường) kết thúc bằng một trong các đuôi ảnh
        default_image = find_resource(IMAGE["DEFAULT_IMG"])    # ◄ tìm ảnh "không có ảnh" đi kèm chương trình
        if default_image is not None:
            return str(default_image)
        return os.path.join(str(bundle_dir()), IMAGE["DEFAULT_IMG"])    # ◄ ảnh mặc định cũng thiếu: vẫn trả một đường dẫn (không tồn tại) chứ không trả None

    return None    # ◄ tệp thiếu không phải ảnh (gif, json...): nơi gọi phải tự xử lý None
```

`find_resource()` tìm theo thứ tự: gói tài nguyên chỉ đọc (`sys._MEIPASS` khi đã đóng gói, thư mục gốc dự án khi chạy mã nguồn), rồi thư mục cài đặt cạnh tệp exe, rồi thư mục đang đứng. Chi tiết nằm ở phần `src/core/paths.py` của `02_core.md`.

Ba kiểu kết quả, lấy từ chính bộ kiểm thử `PathsTests`:

| Lời gọi | Kết quả |
|---|---|
| `resource_path("assets\\images\\ico\\ico.ico")` (tệp có thật) | Đường dẫn tuyệt đối tới tệp đó |
| `resource_path("assets\\images\\khong_co.png")` (ảnh thiếu) | Đường dẫn kết thúc bằng `not_found_image.png` |
| `resource_path("assets\\khong_co.txt")` (tệp khác thiếu) | `None` |

Hai hệ quả đáng nhớ:

- Đuôi `.ico` nằm trong danh sách ảnh, nên biểu tượng thiếu được thay bằng một tệp PNG. Lệnh `iconbitmap()` của Tk trên Windows không nhận tệp PNG và ném `TclError`. Vì vậy `App._set_window_icon` và `AppToplevel.__init__` đều bọc lời gọi trong `try ... except (TclError, OSError, TypeError)`.
- Đuôi `.gif` không nằm trong danh sách, nên ảnh gif thiếu cho kết quả `None`. Nơi nhận phải chịu được `None`: hàm `preload()` trong `src/utils/loading_gif.py` bỏ qua khi đường dẫn rỗng, và `GoogleAuthService.__init__` (`src/auth/google_auth.py`) chấp nhận `client_secret_file` là `None`.

Tập `_reported_missing` không có khóa. Nếu hai luồng cùng hỏi một tài nguyên thiếu trong cùng một khoảnh khắc thì hậu quả nặng nhất là có hai dòng cảnh báo giống nhau.

**Tóm tắt luồng chạy**
- Nơi gọi đưa vào một đường dẫn tương đối, ví dụ `IMAGE["ICO_IMG"]`.
- `find_resource()` tìm thấy tệp: trả ngay đường dẫn tuyệt đối dạng chuỗi.
- Không thấy: ghi cảnh báo (một lần cho mỗi đường dẫn).
- Nếu là ảnh `.png`, `.jpg`, `.jpeg`, `.ico`: trả đường dẫn ảnh mặc định.
- Loại tệp khác: trả `None`.

**Lưu ý khi sửa tệp này**
- Hàm trả `str` hoặc `None`, không trả `Path`. Nhiều nơi gọi đang kiểm `if not path` hoặc truyền thẳng cho Tk và Pillow.
- Thêm một đuôi vào `_IMAGE_EXTENSIONS` nghĩa là tệp thiếu thuộc loại đó sẽ được thay bằng một ảnh PNG. Hãy chắc rằng nơi nhận đọc được PNG.

---

## `src/utils/utils.py`

**Vai trò.** Tệp chứa hai hàm rời nhau. `get_odbc_drivers_for_sql_server()` liệt kê các ODBC Driver cho SQL Server đã cài trên máy, xếp theo số phiên bản. Hàm được gọi khi tạo kết nối CSDL (`MyDatabase.__init__` trong `src/services/database_service.py`) và khi dựng ô chọn driver: hộp thoại cấu hình kết nối (`src/gui/db_setup_dialog.py`), trang sao lưu (`src/gui/database_window.py`, `src/gui/backup_page/connection_frame.py`). `get_screen_dpi()` hỏi Windows DPI của màn hình để tính cỡ chữ và chiều cao dòng; hiện không có nơi nào trong dự án gọi hàm này (Grep chỉ thấy chỗ định nghĩa).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–6 | Nhập `ctypes`, `re`, `pyodbc` |
| `get_odbc_drivers_for_sql_server()` | 8–19 | Danh sách driver ODBC, bản mới nhất nằm cuối |
| `get_screen_dpi()` | 21–50 | Cỡ chữ và chiều cao dòng theo DPI |

### Dòng 1–6 — Docstring và import

```python
# ◄ Docstring của tệp.
"""
Các hàm tiện ích dùng chung trong project
"""
import ctypes    # ◄ gọi hàm của Windows (user32, gdi32) để hỏi DPI màn hình
import re    # ◄ biểu thức chính quy, dùng để nhận ra tên driver ODBC
import pyodbc    # ◄ thư viện kết nối SQL Server; ở đây chỉ dùng pyodbc.drivers()
```

### Dòng 8–19 — `get_odbc_drivers_for_sql_server()`: driver ODBC, xếp theo số phiên bản

```python
def get_odbc_drivers_for_sql_server():
    """
    Lấy danh sách các ODBC Driver đã cài trên máy tính
    Sắp xếp theo SỐ phiên bản, tránh sắp xếp 9 cao hơn 18 bằng chuỗi.
    Trả về danh sách tên driver, ví dụ: ['ODBC Driver 17 for SQL Server', 'ODBC Driver 18 for SQL Server']
    """
    pairs = []    # ◄ danh sách các cặp (số phiên bản, tên driver)
    for name in pyodbc.drivers():    # ◄ pyodbc.drivers() hỏi Windows tên mọi driver ODBC đã cài
        match = re.fullmatch(r'ODBC Driver (\d+) for SQL Server', name)    # ◄ fullmatch: CẢ chuỗi phải khớp mẫu; (\d+) bắt lấy số phiên bản
        if match:
            pairs.append((int(match.group(1)), name))    # ◄ đổi "18" thành số 18 để so sánh theo số
    return [name for _, name in sorted(pairs)]    # ◄ sắp tăng dần theo số rồi chỉ giữ tên: driver mới nhất nằm cuối danh sách
```

Vì sao phải đổi sang số: nếu sắp theo chuỗi thì `'ODBC Driver 9 ...'` đứng sau `'ODBC Driver 18 ...'` (ký tự `9` lớn hơn ký tự `1`), và "phần tử cuối" không còn là bản mới nhất. Các nơi gọi dựa vào đúng thứ tự này: `MyDatabase.__init__` lấy `drivers[-1]` khi không được chỉ định driver, `connection_frame.py` cũng chọn sẵn `drivers[-1]`.

Mẫu `fullmatch` chỉ nhận tên có dạng `ODBC Driver <số> for SQL Server`. Các driver đời cũ có tên kiểu khác (ví dụ `SQL Server`, `SQL Server Native Client 11.0`) bị loại. Python 64-bit chỉ nhìn thấy driver 64-bit.

Danh sách rỗng nghĩa là máy chưa cài driver phù hợp. Khi đó `MyDatabase.__init__` ném `DatabaseError('Chưa cài ODBC Driver for SQL Server')`; `run_app()` trong `src/main.py` bắt lỗi lúc tạo dịch vụ CSDL và hiện hộp thoại báo lỗi khởi động.

### Dòng 21–50 — `get_screen_dpi()`: cỡ chữ và chiều cao dòng theo DPI

```python
def get_screen_dpi(base_font_size=10, base_row_height=28):
    """
    Lấy DPI của màn hình chính và tính toán font size và row height phù hợp.
    Trả về font size và row height phù hợp với DPI hệ thống Windows.

    Trên Windows, DPI được đọc từ màn hình chính. Nếu API không khả dụng
    hoặc trả về giá trị không hợp lệ, kích thước cơ sở được sử dụng.
    """
    fallback = (int(base_font_size), int(base_row_height))    # ◄ giá trị trả về khi không hỏi được DPI
    if not hasattr(ctypes, "windll"):    # ◄ ctypes.windll chỉ có trên Windows
        return fallback

    user32 = ctypes.windll.user32    # ◄ thư viện quản lý cửa sổ của Windows
    gdi32 = ctypes.windll.gdi32    # ◄ thư viện vẽ (GDI) của Windows
    device_context = user32.GetDC(0)    # ◄ GetDC(0): xin "ngữ cảnh thiết bị" (device context) của toàn màn hình
    if not device_context:
        return fallback    # ◄ Windows trả 0 nghĩa là xin không được

    try:
        vertical_dpi = gdi32.GetDeviceCaps(device_context, 90)  # LOGPIXELSY    # ◄ chỉ số 90 (LOGPIXELSY): số điểm ảnh trên một inch theo chiều dọc
    finally:
        user32.ReleaseDC(0, device_context)    # ◄ luôn trả lại ngữ cảnh thiết bị, kể cả khi lệnh trên lỗi, để không rò tài nguyên GDI

    if vertical_dpi <= 0:
        return fallback

    scale = vertical_dpi / 96    # ◄ 96 DPI là mức 100% của Windows; 120 DPI là 125%, 144 DPI là 150%
    font_size = max(1, round(base_font_size * scale))    # ◄ phóng theo tỉ lệ, làm tròn, không nhỏ hơn 1
    row_height = max(1, round(base_row_height * scale))
    return font_size, row_height
```

Ví dụ: màn hình đặt 150% cho 144 DPI, tỉ lệ là 1,5, nên với tham số mặc định hàm trả `(15, 42)`. Giá trị Windows trả về còn phụ thuộc việc tiến trình có khai báo "nhận biết DPI" hay không: tiến trình không khai báo luôn nhận 96 dù màn hình đặt bao nhiêu phần trăm. Hàm đọc DPI tại thời điểm gọi và không tự cập nhật khi cửa sổ được kéo sang màn hình khác.

**Tóm tắt luồng chạy**
- `get_odbc_drivers_for_sql_server()`: hỏi `pyodbc` danh sách driver, lọc theo mẫu tên, sắp theo số phiên bản, trả danh sách tên.
- Nơi gọi lấy phần tử cuối làm driver mới nhất, hoặc đổ cả danh sách vào ô chọn.
- `get_screen_dpi()`: xin ngữ cảnh thiết bị của màn hình, đọc DPI dọc, trả lại ngữ cảnh, rồi nhân cỡ chữ và chiều cao dòng với `DPI / 96`.
- Không phải Windows, không xin được ngữ cảnh, hoặc DPI không hợp lệ: trả nguyên kích thước cơ sở.

**Lưu ý khi sửa tệp này**
- Giữ thứ tự tăng dần của danh sách driver. Nhiều nơi lấy `drivers[-1]` và coi đó là bản mới nhất.
- Tệp nhập `pyodbc` ngay đầu tệp, nên bất cứ mô-đun nào nhập `utils.utils` cũng kéo theo `pyodbc`.

---

## `src/utils/check_running.py`

**Vai trò.** Tệp làm hai việc. `single_instance()` bảo đảm mỗi lúc chỉ có một bản phần mềm chạy, bằng một mutex có tên của Windows. Lớp `ActivationSignal` cho lần mở thứ hai một cách gọi bản đang chạy hiện cửa sổ lên, bằng một event có tên của Windows. Nơi dùng duy nhất là hàm `run_app()` trong `src/main.py`. Tệp chỉ dựa vào thư viện chuẩn (`ctypes`, `threading`, `contextlib`) và hai thư viện của Windows là `kernel32.dll`, `user32.dll`.

Cách `run_app()` trong `src/main.py` dùng tệp này:

| Lúc nào | Gọi gì | Kết quả |
|---|---|---|
| Mở đầu `run_app()` | `with single_instance(APP_MUTEX_NAME):` | Bản đầu tiên vào được thân khối `with`; cả chương trình chạy trong thân khối đó |
| Sau khi tạo cửa sổ chính `App` | `ActivationSignal(ACTIVATION_SIGNAL_NAME)`, rồi `listen(lambda: app.ui.post(app.restore_window))` | Bản đang chạy bắt đầu nghe lời gọi "hiện cửa sổ" |
| Khi `app.mainloop()` kết thúc | `activation.close()` | Dừng nghe, trả handle của event |
| Lần mở thứ hai | `single_instance()` ném `AlreadyRunningError`; `run_app()` bắt lỗi rồi gọi `ActivationSignal.notify(ACTIVATION_SIGNAL_NAME)` | Bản đang chạy hiện cửa sổ; lần mở thứ hai thoát với mã 0 |

Hai tên được truyền vào khai báo ở tệp khác: `APP_MUTEX_NAME` là `Local\Quan.SingleInstance` (trong `src/utils/constants.py`), `ACTIVATION_SIGNAL_NAME` là `APP_MUTEX_NAME + ".Activate"` (trong `src/main.py`).

Ba khái niệm của Windows dùng suốt tệp:

- **Đối tượng có tên.** Mutex và event là các đối tượng do Windows giữ, không nằm trong bộ nhớ riêng của chương trình nào. Khi đối tượng có tên, tiến trình khác dùng đúng tên đó sẽ gặp đúng đối tượng đó. Hai lần mở chương trình nhận ra nhau bằng cách này.
- **Handle.** Con số Windows cấp cho tiến trình để chỉ tới một đối tượng. Dùng xong phải trả bằng `CloseHandle`. Khi không còn tiến trình nào giữ handle, Windows tự hủy đối tượng. Tiến trình thoát hay bị tắt ngang thì mọi handle của nó cũng được trả.
- **Tiền tố `Local\`.** Tên bắt đầu bằng `Local\` chỉ có nghĩa trong một phiên đăng nhập Windows. Vì vậy hai người dùng Windows cùng đăng nhập trên một máy (đổi nhanh người dùng, Remote Desktop) mỗi người vẫn mở được một bản.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số Windows | 1–19 | Nhập `ctypes`, khai báo bốn con số của Windows |
| `AlreadyRunningError` | 22–23 | Ngoại lệ "đã có bản khác đang chạy" |
| `_kernel32()` | 26–47 | Nạp `kernel32.dll`, khai báo kiểu tham số cho sáu hàm |
| `single_instance()` | 50–76 | Context manager giữ mutex suốt thời gian chương trình chạy |
| `ActivationSignal.__init__` | 79–96 | Tạo event tự đặt lại, cờ dừng |
| `ActivationSignal.listen()` | 98–114 | Luồng nền chờ event rồi gọi callback |
| `ActivationSignal.close()` | 116–124 | Dừng luồng nền, đóng handle |
| `ActivationSignal.notify()` | 126–146 | Lần mở thứ hai bật event |
| `run_app()`, `main()` | 149–178 | Ví dụ chạy thử khi chạy thẳng tệp này |

### Dòng 1–20 — Docstring, import và năm hằng số của Windows

```python
# ◄ Docstring của tệp: hai việc tệp làm (phát hiện mở hai lần, gọi bản đang chạy hiện cửa sổ).
"""
Kiểm tra chương trình có được mở hai lần không, và báo cho phiên đang chạy hiện cửa sổ lên
khi người dùng mở chương trình lần thứ hai (thường do cửa sổ đang ẩn dưới khay hệ thống).
"""
import ctypes    # ◄ thư viện chuẩn cho phép Python gọi thẳng hàm nằm trong DLL của Windows
import logging
import multiprocessing    # ◄ chỉ dùng ở dòng 177, trong phần chạy thử cuối tệp
import sys    # ◄ để hỏi sys.platform: có đang chạy trên Windows không
import threading    # ◄ luồng nền và cờ dừng của ActivationSignal
from contextlib import contextmanager    # ◄ decorator biến một hàm có yield thành thứ dùng được với lệnh with
from ctypes import wintypes    # ◄ tên các kiểu dữ liệu của Windows: HANDLE, BOOL, DWORD, LPCWSTR
from typing import Callable, Optional    # ◄ chỉ để ghi chú kiểu, không ảnh hưởng lúc chạy

logger = logging.getLogger(__name__)    # ◄ logger tên "utils.check_running"; chỉ dùng một lần, ở dòng 111

ERROR_ALREADY_EXISTS = 183    # ◄ mã lỗi của Windows: "đối tượng tên này đã có từ trước"
ERROR_ACCESS_DENIED = 5    # ◄ mã lỗi của Windows: "không đủ quyền" (mutex đã có nhưng do một tiến trình quyền cao hơn tạo)
EVENT_MODIFY_STATE = 0x0002    # ◄ quyền cần xin khi mở một event để được phép bật nó bằng SetEvent
WAIT_OBJECT_0 = 0x00000000    # ◄ giá trị WaitForSingleObject trả về khi đối tượng đang chờ đã được bật
ASFW_ANY = 0xFFFFFFFF    # ◄ tham số của AllowSetForegroundWindow, nghĩa là "mọi tiến trình"
```

Năm hằng số là các con số lấy từ tài liệu của Windows. Python không có sẵn tên cho chúng, nên tệp tự đặt tên để mã phía dưới dễ đọc.

### Dòng 23–24 — `AlreadyRunningError`: ngoại lệ "đã có bản khác đang chạy"

```python
class AlreadyRunningError(RuntimeError):    # ◄ kiểu ngoại lệ riêng, để nơi gọi tách tình huống "đã có bản khác chạy" khỏi mọi lỗi khác
    """Một phiên bản khác của ứng dụng đang chạy."""
```

Lớp không thêm gì ngoài cái tên. `run_app()` trong `src/main.py` bắt đúng kiểu này để chuyển sang việc gọi bản đang chạy.

### Dòng 27–48 — `_kernel32()`: nạp `kernel32.dll` và khai báo kiểu cho sáu hàm

```python
def _kernel32():
    """Nạp kernel32 và khai báo kiểu tham số cho các hàm sử dụng (an toàn với Python 64-bit)."""
    # ◄ WinDLL nạp một DLL theo quy ước gọi hàm của Windows. use_last_error=True: sau mỗi lời gọi, ctypes giữ
    # ◄ lại mã lỗi của Windows để đọc bằng ctypes.get_last_error(). Mỗi lần gọi _kernel32() tạo một đối tượng mới.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    # ◄ argtypes là kiểu của từng tham số, restype là kiểu của giá trị trả về.
    # ◄ Ba tham số của CreateMutexW: (thuộc tính bảo mật, có chiếm quyền sở hữu ngay không, tên mutex)
    kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateMutexW.restype = wintypes.HANDLE    # ◄ trả về handle; thất bại thì trả NULL, phía Python nhận được None

    # ◄ Bốn tham số của CreateEventW: (thuộc tính bảo mật, có phải đặt lại bằng tay không, có bật sẵn không, tên event)
    kernel32.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateEventW.restype = wintypes.HANDLE

    # ◄ Ba tham số của OpenEventW: (quyền muốn xin, tiến trình con có thừa hưởng handle không, tên event)
    kernel32.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.OpenEventW.restype = wintypes.HANDLE

    kernel32.SetEvent.argtypes = (wintypes.HANDLE,)    # ◄ một tham số: handle của event cần bật (dấu phẩy cuối tạo bộ một phần tử)
    kernel32.SetEvent.restype = wintypes.BOOL    # ◄ khác 0 là thành công

    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)    # ◄ (handle cần chờ, số mili giây chờ tối đa)
    kernel32.WaitForSingleObject.restype = wintypes.DWORD    # ◄ mã kết quả: 0 là đối tượng đã bật, 258 là hết giờ chờ

    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)    # ◄ một tham số: handle cần trả
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32
```

**Vì sao viết như vậy.** `ctypes` không biết gì về hàm trong DLL. Nếu không khai báo, nó coi mọi hàm trả về số nguyên 32-bit. Trên Python 64-bit, handle là giá trị 64-bit, nên kết quả có thể bị cắt cụt. `restype = wintypes.HANDLE` giữ đủ giá trị, và đổi NULL thành `None` để viết được `if not handle`. `argtypes` giúp `ctypes` đổi đúng kiểu: chuỗi `str` của Python thành chuỗi Unicode của Windows (`LPCWSTR`), `None` thành con trỏ NULL.

Chữ `W` ở cuối `CreateMutexW`, `CreateEventW`, `OpenEventW` là bản nhận tên dạng Unicode của mỗi hàm.

Mỗi lần gọi, `_kernel32()` tạo một đối tượng `WinDLL` mới. Các khai báo kiểu gắn vào đối tượng đó, không gắn vào `ctypes.windll.kernel32` dùng chung của cả tiến trình. Thư viện khác trong chương trình có khai báo kiểu khác cho cùng hàm cũng không bị ảnh hưởng.

| Hàm của Windows | Dùng ở | Việc làm |
|---|---|---|
| `CreateMutexW` | `single_instance()` | Tạo mutex có tên; nếu tên đã có thì mở cái đã có |
| `CreateEventW` | `ActivationSignal.__init__` | Tạo event có tên; nếu tên đã có thì mở cái đã có |
| `OpenEventW` | `ActivationSignal.notify()` | Mở event đã có; không bao giờ tạo mới |
| `SetEvent` | `ActivationSignal.notify()` | Bật event |
| `WaitForSingleObject` | `ActivationSignal.listen()` | Chờ tới khi event bật hoặc hết giờ |
| `CloseHandle` | `single_instance()`, `ActivationSignal.close()`, `ActivationSignal.notify()` | Trả handle |

### Dòng 51–81 — `single_instance()`: giữ mutex suốt thời gian chương trình chạy

```python
@contextmanager    # ◄ phần trước yield chạy khi vào khối with, phần sau yield chạy khi rời khối
def single_instance(name: str):
    """
    Chỉ cho phép một phiên bản chạy trong phạm vi tên mutex.

    Phải giữ context này suốt thời gian ứng dụng hoạt động.
    Chỉ hỗ trợ Windows.
    """
    if sys.platform != "win32":    # ◄ sys.platform là "win32" trên mọi bản Windows, kể cả Windows 64-bit
        raise RuntimeError("single_instance chỉ hỗ trợ Windows.")

    kernel32 = _kernel32()

    ctypes.set_last_error(0)    # ◄ xóa mã lỗi cũ, để giá trị đọc ở dòng 65 chắc chắn là của lời gọi ở dòng 64
    handle = kernel32.CreateMutexW(None, False, name)    # ◄ None: bảo mật mặc định; False: không chiếm quyền sở hữu; name: tên mutex
    error = ctypes.get_last_error()    # ◄ đọc ngay sau lời gọi: 183 nếu mutex đã có từ trước, 0 nếu vừa tạo mới

    if not handle:
        if error == ERROR_ACCESS_DENIED:    # ◄ không mở được vì thiếu quyền: tức là mutex ĐÃ CÓ, do tiến trình khác giữ
            # Mutex cùng tên ĐÃ CÓ nhưng tiến trình này không đủ quyền mở nó: bản đang chạy được mở bằng
            # "Run as administrator" còn bản này chạy quyền thường. Vẫn là "đã có một bản đang chạy".
            raise AlreadyRunningError("Ứng dụng đã được mở ở một phiên bản khác (đang chạy bằng quyền quản trị).")
        # Không tạo/mở được mutex: báo lỗi, không tự cho app chạy tiếp.
        raise ctypes.WinError(error)    # ◄ đổi mã lỗi Windows thành ngoại lệ OSError, kèm lời mô tả lỗi của hệ điều hành

    try:
        if error == ERROR_ALREADY_EXISTS:    # ◄ có handle, nhưng mutex do tiến trình khác tạo từ trước: đã có bản đang chạy
            raise AlreadyRunningError("Ứng dụng đã được mở ở một phiên bản khác.")
        yield    # ◄ hàm tạm dừng ở đây; thân khối with (tức cả chương trình) chạy trong lúc mutex còn được giữ
    finally:
        kernel32.CloseHandle(handle)    # ◄ luôn trả handle: khi app thoát, khi thân khối ném lỗi, và cả ở nhánh "đã có bản khác"
```

`@contextmanager` biến hàm có một lệnh `yield` thành thứ đặt được sau `with`. Khi chương trình tới dòng `with single_instance(...)`, Python chạy hàm từ đầu tới `yield`, tạm dừng hàm ở đó và chạy thân khối `with`. Khi thân khối kết thúc (chạy hết, gặp `return`, hay ném ngoại lệ), Python cho hàm chạy tiếp từ `yield`, tức là chạy khối `finally`.

Bốn kết quả có thể có của `CreateMutexW`:

| `handle` | `error` | Ý nghĩa | Hàm làm gì |
|---|---|---|---|
| có | 0 | Mutex vừa được tạo: đây là bản đầu tiên | `yield`, cho chương trình chạy |
| có | 183 | Mutex đã có: một bản khác đang chạy | Ném `AlreadyRunningError`, đóng handle của mình |
| NULL | 5 | Mutex đã có nhưng không đủ quyền mở: bản đang chạy được mở bằng "Run as administrator" | Ném `AlreadyRunningError` |
| NULL | mã khác | Không tạo được và cũng không mở được | Ném `OSError` |

Trường hợp mã 5 trước đây rơi vào dòng cuối: lần mở thứ hai kết thúc bằng một `PermissionError` không ai bắt
(`run_app()` trong `src/main.py` chỉ bắt `AlreadyRunningError`) và lỗi không vào tệp log, vì lúc đó bộ ghi log
chưa được bật. `tests/test_safety_guards.py` kiểm tra cả bốn dòng của bảng.

**Vì sao viết như vậy.**

- Mutex ở đây không khóa cái gì cả. Tham số thứ hai là `False` (không chiếm quyền sở hữu), và tệp không gọi hàm chờ hay hàm nhả mutex nào. Thứ duy nhất được dùng là câu trả lời của Windows cho câu hỏi "tên này đã có ai tạo chưa".
- Không có chuyện "khóa bị bỏ quên". Nếu dùng một tệp khóa trên đĩa, chương trình bị tắt ngang sẽ để lại tệp và lần sau không mở được. Với mutex, tiến trình chết thì Windows trả handle, mutex biến mất, lần mở sau chạy bình thường.
- Ở nhánh "đã có bản khác", `CloseHandle` chỉ trả handle của lần mở thứ hai. Bản đang chạy vẫn giữ handle của nó, nên mutex vẫn còn.
- Mutex được trả khi rời khối `with`, tức là lúc `run_app()` sắp kết thúc, sớm hơn một chút so với lúc tiến trình thoát hẳn.

Hàng thứ ba của bảng (không có handle) cần chú ý. `run_app()` trong `src/main.py` chỉ bắt `AlreadyRunningError`, không bắt `OSError`. Lúc đó `setup_logging()` cũng chưa được gọi (nó nằm bên trong khối `with`), nên lỗi không vào tệp log. Theo tài liệu của `CreateMutexW`, hàm thất bại với mã 5 (bị từ chối truy cập) khi mutex đã có mà tiến trình gọi không đủ quyền với nó. Đã chạy thử đúng điều kiện đó với một mutex thử nghiệm chỉ cấp quyền hạn chế: `single_instance()` ném `PermissionError` (một loại `OSError`, mã Windows 5), không phải `AlreadyRunningError`. Tình huống thực tế dễ dẫn tới điều kiện này: bản thứ nhất được mở bằng "Run as administrator", bản thứ hai mở theo cách thường. Riêng tình huống đó chưa được chạy thử khi viết tài liệu.

### Dòng 84–101 — `ActivationSignal`: docstring của lớp và hàm khởi tạo

```python
class ActivationSignal:
    # ◄ Docstring của lớp: cách dùng ở hai phía, và lời nhắc rằng callback chạy trên luồng nền.
    """
    Kênh báo hiệu "hãy hiện cửa sổ lên" giữa các lần mở ứng dụng (Windows named event).

    - Phiên đang chạy:  signal = ActivationSignal(name); signal.listen(callback)
    - Lần mở thứ hai:   ActivationSignal.notify(name)

    `callback` được gọi từ LUỒNG NỀN -> phải tự chuyển về luồng giao diện
    (ví dụ `lambda: app.ui.post(app.restore_window)`).
    """

    def __init__(self, name: str) -> None:
        self.name = name    # ◄ tên event; trong app là "Local\Quan.SingleInstance.Activate"
        self._kernel32 = _kernel32()    # ◄ giữ lại đối tượng DLL để luồng nền và close() dùng
        # Auto-reset event: mỗi lần SetEvent đánh thức đúng một lần chờ
        # ◄ (None: bảo mật mặc định, False: tự đặt lại, False: ban đầu tắt, name: tên). Lỗi thì _handle là None.
        self._handle = self._kernel32.CreateEventW(None, False, False, name)
        self._stop = threading.Event()    # ◄ cờ dừng dùng chung giữa các luồng: close() bật, luồng nền đọc
        self._thread: Optional[threading.Thread] = None    # ◄ luồng nghe; None nghĩa là chưa bắt đầu nghe
```

Event của Windows là một lá cờ có hai trạng thái, bật và tắt, mà nhiều tiến trình cùng nhìn thấy. Luồng nào gọi hàm chờ trên event sẽ ngủ cho tới khi cờ bật. Event ở đây thuộc loại tự đặt lại (auto-reset): ngay khi một luồng đang chờ được đánh thức, Windows tự tắt cờ. Hai hệ quả:

- Nếu `SetEvent` được gọi lúc chưa có luồng nào đang chờ, cờ giữ trạng thái bật cho tới lần chờ kế tiếp. Lời gọi không bị mất.
- Nếu `SetEvent` được gọi nhiều lần liền nhau trước khi luồng nghe kịp chờ, chúng gộp thành một lần đánh thức. Với việc "hiện cửa sổ", một lần là đủ.

`threading.Event` ở dòng 95 là lá cờ cùng kiểu nhưng của Python, chỉ dùng giữa các luồng trong một tiến trình. Đừng nhầm nó với event của Windows ở dòng 94.

Tên event phải khác tên mutex. Mọi đối tượng có tên của Windows dùng chung một không gian tên, không phân biệt loại, nên không thể có một event trùng tên với một mutex đang tồn tại. Đó là lý do `src/main.py` nối thêm đuôi `.Activate`.

Hàm khởi tạo không báo lỗi khi `CreateEventW` thất bại. Khi đó `_handle` là `None`, `listen()` lặng lẽ không làm gì, và không có dòng log nào. Chương trình vẫn chạy bình thường, chỉ mất khả năng được lần mở thứ hai gọi lên.

### Dòng 103–119 — `listen()`: luồng nền chờ event

```python
    def listen(self, callback: Callable[[], None]) -> None:
        """Bắt đầu lắng nghe trong một luồng nền (gọi nhiều lần vẫn chỉ có một luồng)."""
        if not self._handle or self._thread is not None:    # ◄ không có event, hoặc đã có luồng nghe: không làm gì
            return

        def loop() -> None:    # ◄ thân của luồng nền; là hàm lồng nên dùng được self và callback của lần gọi này
            while not self._stop.is_set():    # ◄ lặp cho tới khi close() bật cờ dừng
                # Chờ tối đa 0,5 giây để còn kiểm tra cờ dừng
                # ◄ luồng ngủ bên trong Windows cho tới khi event bật hoặc hết 500 mili giây; lúc ngủ không tốn CPU
                result = self._kernel32.WaitForSingleObject(self._handle, 500)
                if result == WAIT_OBJECT_0 and not self._stop.is_set():    # ◄ event đã bật (không phải hết giờ), và app chưa đóng
                    try:
                        callback()    # ◄ chạy ngay trên LUỒNG NỀN này
                    except Exception:  # pylint: disable=broad-except    # ◄ bắt mọi lỗi của callback để luồng nghe không chết
                        logger.exception("Lỗi khi xử lý yêu cầu hiện cửa sổ")    # ◄ ghi lỗi kèm traceback rồi lặp tiếp

        # ◄ daemon=True: luồng này không giữ tiến trình sống; name: tên hiện trong log và trình gỡ lỗi
        self._thread = threading.Thread(target=loop, name="ActivationSignal", daemon=True)
        self._thread.start()
```

`WaitForSingleObject` trả một trong ba giá trị: 0 (`WAIT_OBJECT_0`, event đã bật), 258 (hết giờ chờ), `0xFFFFFFFF` (lời gọi lỗi). Vòng lặp chỉ hành động khi gặp giá trị 0. Hai giá trị kia đều đưa về đầu vòng lặp. Riêng giá trị lỗi được trả về ngay, không chờ 500 mili giây, nên nếu lỗi lặp lại mãi thì vòng lặp sẽ quay không nghỉ. Điều đó chỉ xảy ra khi handle hết hợp lệ trong lúc cờ `_stop` chưa bật, và thứ tự trong `close()` (xem bên dưới) đã tránh trường hợp này.

Thời hạn 500 mili giây không dùng để hỏi event theo chu kỳ. Khi event bật, luồng thức dậy ngay. Thời hạn chỉ để luồng định kỳ nhìn lại cờ `_stop`, nhờ đó `close()` chờ nhiều nhất khoảng nửa giây.

Callback chạy trên luồng nền, mà Tk chỉ cho đụng vào cửa sổ từ luồng giao diện. Vì vậy `run_app()` truyền vào `lambda: app.ui.post(app.restore_window)`. `post()` của `UiDispatcher` (tệp `src/core/ui_dispatcher.py`, xem `02_core.md`) chỉ xếp lời gọi vào một hàng đợi an toàn giữa các luồng. Luồng giao diện lấy ra và chạy `App.restore_window()`: chưa đăng nhập thì đưa cửa sổ đăng nhập lên, đã đăng nhập thì `deiconify()`, `lift()`, `focus_force()` cửa sổ chính.

### Dòng 121–129 — `close()`: dừng luồng nền rồi mới đóng handle

```python
    def close(self) -> None:
        """Dừng lắng nghe và giải phóng handle."""
        self._stop.set()    # ◄ bật cờ dừng: vòng lặp của luồng nền thoát ở lần kiểm tra kế tiếp, chậm nhất sau 0,5 giây
        thread, self._thread = self._thread, None    # ◄ lấy luồng ra biến cục bộ và xóa thuộc tính trong cùng một lệnh
        if thread is not None and thread is not threading.current_thread():    # ◄ có luồng, và không phải chính luồng đang gọi close()
            thread.join(timeout=1.5)    # ◄ chờ luồng nền kết thúc, nhiều nhất 1,5 giây (ba nhịp chờ 0,5 giây)
        handle, self._handle = self._handle, None
        if handle:
            self._kernel32.CloseHandle(handle)    # ◄ trả handle của event sau khi luồng nền đã dừng
```

Thứ tự ở đây có chủ ý: dừng luồng trước, đóng handle sau. Làm ngược lại thì luồng nền có thể đang chờ trên một handle đã bị đóng.

Điều kiện `thread is not threading.current_thread()` đề phòng trường hợp `close()` bị gọi từ bên trong callback. Một luồng không thể `join()` chính nó; Python sẽ ném `RuntimeError`.

Sau `close()`, đối tượng không dùng lại được: `_handle` đã là `None` nên `listen()` trả về ngay. Khi bản đang chạy đóng handle, không còn ai giữ event, Windows hủy event. Lần mở thứ hai tới đúng lúc này sẽ không mở được event và `notify()` trả `False`.

### Dòng 131–151 — `notify()`: lần mở thứ hai bật event

```python
    @staticmethod    # ◄ phương thức tĩnh: gọi thẳng qua tên lớp; lần mở thứ hai không có đối tượng ActivationSignal nào
    def notify(name: str) -> bool:
        """Gửi yêu cầu hiện cửa sổ tới phiên đang chạy. Trả True nếu gửi được."""
        if sys.platform != "win32":
            return False
        try:
            kernel32 = _kernel32()
            # ◄ MỞ event đã có, không tạo mới; chỉ xin quyền đổi trạng thái; False: tiến trình con không thừa hưởng handle
            handle = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, name)
            if not handle:
                return False    # ◄ không mở được: bản đang chạy chưa kịp tạo event, đã đóng event, hoặc không cho phép mở
            try:
                # Cho phép phiên đang chạy đưa cửa sổ của nó lên trước (Windows mặc định chặn)
                try:
                    # ◄ tiến trình này vừa được người dùng mở nên có quyền đưa cửa sổ lên trước; nó nhường quyền đó cho mọi tiến trình
                    ctypes.WinDLL("user32").AllowSetForegroundWindow(ASFW_ANY)
                except OSError:
                    pass    # ◄ không gọi được thì vẫn gửi tín hiệu; chỉ có thể cửa sổ không lên trên cùng
                return bool(kernel32.SetEvent(handle))    # ◄ bật event: luồng nghe ở bản đang chạy thức dậy; True nếu Windows báo thành công
            finally:
                kernel32.CloseHandle(handle)    # ◄ chạy cả khi đã return ở dòng 142: trả handle vừa mở
        except OSError:
            return False    # ◄ lỗi khi nạp DLL hay khi gọi hàm: coi như không gửi được
```

**Vì sao cần `AllowSetForegroundWindow`.** Windows không cho một chương trình đang chạy nền tự nhảy lên trước mặt người dùng. Bản đang chạy lại đúng là chương trình nền (thường đang ẩn dưới khay hệ thống), nên `focus_force()` của nó dễ chỉ làm nút trên thanh tác vụ nhấp nháy. Lần mở thứ hai thì vừa được người dùng mở, nên có quyền đưa cửa sổ lên trước, và hàm này chuyển quyền đó đi. Tham số là `ASFW_ANY` vì lần mở thứ hai không biết mã tiến trình của bản đang chạy.

**Vì sao dùng `OpenEventW` chứ không dùng `CreateEventW`.** `CreateEventW` sẽ tạo event mới khi chưa có. Lần mở thứ hai khi đó bật một event không ai nghe, rồi báo "gửi được". `OpenEventW` thất bại khi chưa có event, nhờ vậy `notify()` trả `False` đúng sự thật.

`run_app()` trong `src/main.py` dùng giá trị trả về như sau: `True` thì thoát lặng lẽ, `False` thì `print()` thông báo của `AlreadyRunningError` rồi thoát. Bản đóng gói được dựng không có cửa sổ dòng lệnh (`console` là `false` trong `assets/pyinstaller/exe_config.json`), nên dòng `print()` đó không hiện ra ở đâu. Một trường hợp `False` dễ gặp: người dùng nhấp đúp hai lần liền nhau, lần thứ hai tới khi bản thứ nhất đã giữ mutex nhưng chưa khởi động xong để tạo event. Khi đó lần thứ hai thoát mà không báo gì, còn bản thứ nhất vẫn hiện cửa sổ khi khởi động xong.

Toàn bộ quá trình khi người dùng mở chương trình lần thứ hai:

| Thứ tự | Bản đang chạy | Lần mở thứ hai |
|---|---|---|
| 1 | Đã giữ mutex; luồng `ActivationSignal` đang chờ event | |
| 2 | | `CreateMutexW` trả handle kèm mã 183; `single_instance()` ném `AlreadyRunningError` |
| 3 | | `notify()`: `OpenEventW`, `AllowSetForegroundWindow`, `SetEvent`, `CloseHandle` |
| 4 | Luồng nghe thức dậy, gọi callback; callback xếp `restore_window` vào hàng đợi giao diện | Thoát với mã 0 |
| 5 | Luồng giao diện chạy `App.restore_window()`: cửa sổ hiện lên | |

### Dòng 154–183 — Ví dụ chạy thử khi chạy thẳng tệp

```python
def run_app():    # ◄ hàm mẫu của phần chạy thử; KHÔNG phải run_app() của src/main.py
    """
    Đặt phần khởi tạo và vòng lặp chính của ứng dụng tại đây.
    Ví dụ: root.mainloop() hoặc app.exec().
    """
    print("Ứng dụng đang chạy.")
    input("Nhấn Enter để thoát...")    # ◄ đứng chờ ở đây, đóng vai "ứng dụng đang chạy" để thử mở lần thứ hai


def main() -> int:
    """
    Ví dụ chạy thử
    """
    # Giữ tên này cố định giữa các lần mở ứng dụng.
    mutex_name = r"Local\Quan.SingleInstance.Demo"    # ◄ tên riêng của bản chạy thử, khác tên của app thật nên không chặn app thật

    try:
        with single_instance(mutex_name):
            run_app()    # ◄ mutex được giữ suốt lúc hàm này chạy

    except AlreadyRunningError as exc:
        print(exc)    # ◄ lần chạy thứ hai rơi vào đây và in "Ứng dụng đã được mở ở một phiên bản khác."
        return 0

    return 0


if __name__ == "__main__":    # ◄ chỉ đúng khi chạy thẳng tệp này, không đúng khi tệp được import
    multiprocessing.freeze_support()    # ◄ cần cho bản .exe có dùng multiprocessing; chạy mã nguồn thì không có tác dụng
    raise SystemExit(main())    # ◄ thoát tiến trình với mã do main() trả về
```

Phần này không được chương trình chính dùng tới. Nó chỉ chạy khi gõ `python src/utils/check_running.py`. Mở hai cửa sổ dòng lệnh và chạy lệnh đó ở cả hai: cửa sổ thứ nhất in "Ứng dụng đang chạy." và chờ phím Enter, cửa sổ thứ hai in thông báo đã mở rồi thoát. Ví dụ không thử `ActivationSignal`.

**Tóm tắt luồng chạy**
- Bản đầu tiên: `run_app()` trong `src/main.py` vào `with single_instance(APP_MUTEX_NAME)`. `CreateMutexW` tạo mutex mới (mã lỗi 0), hàm dừng ở `yield`, chương trình chạy.
- Sau khi tạo cửa sổ chính, `ActivationSignal(...)` tạo event, `listen()` mở luồng nền tên `ActivationSignal` chờ event theo từng nhịp 0,5 giây.
- Lần mở thứ hai: `CreateMutexW` trả handle kèm mã 183. `single_instance()` ném `AlreadyRunningError` và đóng handle của mình.
- `run_app()` bắt lỗi đó, gọi `ActivationSignal.notify()`: mở event, nhường quyền đưa cửa sổ lên trước, `SetEvent`, rồi thoát với mã 0.
- Ở bản đang chạy, luồng nền thức dậy và gọi callback. Callback xếp `App.restore_window` vào hàng đợi của luồng giao diện.
- Khi thoát: `activation.close()` dừng luồng nền và đóng event. Rời khối `with` thì `CloseHandle` trả mutex; lần mở sau lại là "bản đầu tiên".

**Lưu ý khi sửa tệp này**
- Tên mutex phải giữ nguyên giữa các lần mở, và mỗi phần mềm dựng từ mẫu này phải có tên riêng. Hai phần mềm trùng tên mutex sẽ chặn nhau. Script `new_app.py` của skill `python-windows-app-template` đặt lại `APP_MUTEX_NAME` theo tên app mới.
- Callback truyền cho `listen()` chạy trên luồng nền. Đừng gọi thẳng hàm của Tk trong đó; hãy đi qua `app.ui.post(...)`.
- `single_instance()` ném hai loại lỗi: `AlreadyRunningError` và `OSError`. `run_app()` hiện chỉ bắt loại đầu.
- Trong `close()`, giữ thứ tự dừng luồng trước, đóng handle sau.

---

## `src/utils/secret_box.py`

**Vai trò.** Tệp đổi một chuỗi bí mật (mật khẩu, khóa) thành chuỗi dạng `dpapi:<base64>` để ghi được vào tệp cấu hình hay tệp `.env`, và đổi ngược lại khi cần dùng. Việc mã hóa thật do lớp `DPAPIProtector` trong `src/utils/secure_session_store.py` làm (phần kế tiếp của tài liệu này). Tệp này thêm bốn thứ quanh lớp đó: tiền tố nhận biết `dpapi:`, khái niệm "mục đích" (`purpose`), hai hàm đọc/ghi tệp JSON có trường bí mật, và một công cụ dòng lệnh để tạo chuỗi mã hóa.

DPAPI (Data Protection API) là dịch vụ mã hóa có sẵn của Windows. Chương trình đưa dữ liệu cho Windows, Windows mã hóa bằng khóa gắn với tài khoản Windows đang đăng nhập. Chương trình không phải tự giữ khóa nào.

Nơi gọi:

| Nơi gọi | Dùng gì | `purpose` |
|---|---|---|
| `decode_secret()` trong `src/core/env.py` (`env_secret()` gọi hàm này) | `is_protected`, `unprotect_text` | `ENV_SECRET_PURPOSE`, tức `"Env"` |
| `DatabaseSettings.save()` và `_read_config_file()` trong `src/services/db_config.py` | `save_protected_json`, `load_protected_json`, `SecretUnavailableError` | `"DatabaseConfig"` |
| `_user_values()` và `set_user_secret()` trong `src/services/secret_store.py` | `is_protected`, `unprotect_text`, `protect_text` | `"AppSecrets"` |
| `_transform_secrets()` trong `src/utils/app_config.py` | `protect_text`, `unprotect_text` | `"BackupConfig"` |
| `EnvironmentTests`, `SecretAndConfigTests`, `ProtectedJsonTests` trong `tests/test_core.py` | Mọi hàm công khai của tệp | `"UnitTest"`, `"MucDichKhac"` |

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring đầu tệp | 1–20 | Định dạng chuỗi mã hóa, ý nghĩa của `purpose`, cách tạo chuỗi cho `.env`, mức bảo vệ |
| Import, thêm `src` vào `sys.path` | 21–33 | Để tệp chạy được cả khi được import lẫn khi chạy thẳng |
| `PROTECTED_PREFIX`, `ENV_SECRET_PURPOSE` | 35–38 | Tiền tố `dpapi:` và mục đích dùng cho `.env` |
| `SecretUnavailableError` | 41–47 | Ngoại lệ "trường bí mật không giải mã được" |
| `_protector()`, `is_protected()` | 50–59 | Tạo bộ mã hóa theo mục đích; nhận biết chuỗi đã mã hóa |
| `protect_text()` | 62–74 | Chuỗi thường thành chuỗi `dpapi:...` |
| `unprotect_text()` | 77–89 | Chuỗi `dpapi:...` thành chuỗi thường |
| `load_protected_json()` | 92–136 | Đọc tệp JSON, giải mã trường bí mật, mã hóa tại chỗ trường còn ở dạng thường |
| `save_protected_json()` | 139–147 | Ghi tệp JSON với trường bí mật đã mã hóa |
| `_main()` | 150–170 | Công cụ dòng lệnh `python -m utils.secret_box` |

### Dòng 1–20 — Docstring đầu tệp

```python
# ◄ Docstring của tệp: định dạng chuỗi mã hóa, ý nghĩa của purpose, cách tạo chuỗi cho .env, và giới hạn của cách bảo vệ này.
"""
Mã hóa các chuỗi bí mật (mật khẩu) trước khi ghi ra tệp cấu hình bằng Windows DPAPI.

- Chuỗi đã mã hóa có dạng  "dpapi:<base64>"  và CHỈ giải mã được bởi đúng tài khoản Windows
  trên đúng máy đã mã hóa nó. Sao chép tệp cấu hình sang máy khác thì phải nhập lại mật khẩu.
- `purpose` tách biệt các loại dữ liệu: chuỗi mã hóa cho mục đích này không giải mã được bằng
  mục đích khác.
- load_protected_json() / save_protected_json(): đọc/ghi tệp cấu hình JSON có các trường bí mật.
  Mật khẩu viết dạng thường trong tệp sẽ được TỰ ĐỘNG mã hóa ngay ở lần đọc đầu tiên.

Tạo chuỗi mã hóa để dán vào tệp .env (ví dụ DB_PASSWORD=dpapi:....):

    cd src
    python -m utils.secret_box

Lưu ý về mức độ bảo vệ: DPAPI chống được việc lộ mật khẩu khi tệp cấu hình bị sao chép, sao lưu,
đẩy nhầm lên git hay bị tài khoản Windows KHÁC đọc. Nó KHÔNG chống được chính người đang đăng nhập
Windows (chương trình chạy dưới quyền của họ thì giải mã được). Vì vậy tài khoản SQL cấp cho máy
người dùng vẫn phải là tài khoản quyền tối thiểu.
"""
```

Đoạn cuối của docstring là điều quan trọng nhất khi đánh giá mức an toàn. DPAPI bảo vệ tệp cấu hình khi tệp rời khỏi máy, hoặc khi một tài khoản Windows khác đọc nó. Nó không bảo vệ trước chính người đang đăng nhập: mọi chương trình chạy dưới tài khoản đó đều gọi được DPAPI để giải mã.

Ngoài việc chép tệp sang máy khác, còn một tình huống nữa làm chuỗi `dpapi:` hết giải mã được, theo cách DPAPI của Windows hoạt động: mật khẩu của tài khoản Windows cục bộ bị quản trị viên đặt lại (khác với việc người dùng tự đổi mật khẩu của mình).

### Dòng 21–33 — Import và việc thêm thư mục `src` vào `sys.path`

```python
import base64    # ◄ đổi dữ liệu nhị phân thành chuỗi chữ và số, để ghi được vào JSON và .env
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Iterable    # ◄ chỉ để ghi chú kiểu

SRC_DIR = Path(__file__).resolve().parents[1]    # ◄ thư mục src: tệp này là src/utils/secret_box.py nên parents[0] là utils, parents[1] là src
sys.path.insert(0, str(SRC_DIR))    # ◄ đưa src lên đầu danh sách nơi Python tìm mô-đun, để dòng import ngay dưới luôn chạy được

from utils.secure_session_store import DPAPIProtector, StoreError, atomic_write    # ◄ lớp gọi DPAPI, ngoại lệ của nó, hàm ghi tệp kiểu nguyên tử

logger = logging.getLogger(__name__)    # ◄ logger tên "utils.secret_box"
```

**Vì sao có dòng 28–29.** Khi chạy thẳng tệp (`python src/utils/secret_box.py`), Python đặt thư mục chứa tệp, tức `src/utils`, lên đầu `sys.path`. Trong thư mục đó có tệp `utils.py`. Nếu không có dòng 29, `utils` sẽ được hiểu là tệp `utils.py` chứ không phải gói `src/utils`, và dòng 31 hỏng với lỗi `'utils' is not a package`. Dòng 29 đặt `src` lên trước, nên `utils` là gói.

Khi chương trình chính nhập tệp này, `src` đã có sẵn trong `sys.path`. Dòng 29 khi đó chỉ thêm một mục trùng lặp, không gây hại. Dòng này chạy một lần cho mỗi tiến trình, ở lần nhập đầu tiên.

### Dòng 35–38 — Hai hằng

```python
# Tiền tố nhận biết giá trị đã mã hóa bằng DPAPI
PROTECTED_PREFIX = "dpapi:"    # ◄ mọi chuỗi đã mã hóa bắt đầu bằng 6 ký tự này; chuỗi không có tiền tố được coi là chuỗi thường
# Mục đích dùng cho các giá trị bí mật đặt trong biến môi trường / tệp .env (xem core/env.py)
ENV_SECRET_PURPOSE = "Env"    # ◄ src/core/env.py (lúc giải mã) và _main() cuối tệp (lúc mã hóa) dùng chung hằng này
```

### Dòng 41–47 — `SecretUnavailableError`: trường bí mật không giải mã được

```python
class SecretUnavailableError(ValueError):    # ◄ kế thừa ValueError: nơi đang bắt ValueError cho "tệp cấu hình hỏng" cũng bắt được lỗi này
    """Trường bí mật trong tệp cấu hình không giải mã được (tệp tạo trên máy/tài khoản Windows khác)."""

    def __init__(self, field: str, path: Path) -> None:
        super().__init__(f"Không giải mã được trường '{field}' trong tệp {path}")    # ◄ thông báo chỉ có tên trường và đường dẫn, không có giá trị bí mật
        self.field = field    # ◄ tên trường hỏng, để nơi bắt lỗi biết phải xin nhập lại trường nào
        self.path = path
```

Vì lớp này là con của `ValueError`, thứ tự các nhánh `except` ở nơi gọi có ý nghĩa. `_read_config_file()` trong `src/services/db_config.py` đặt `except SecretUnavailableError` trước `except (OSError, ValueError)`. Đặt ngược lại thì nhánh riêng không bao giờ chạy.

### Dòng 50–59 — `_protector()` và `is_protected()`

```python
def _protector(purpose: str) -> DPAPIProtector:
    protector = DPAPIProtector()    # ◄ bộ mã hóa DPAPI với cờ mặc định của lớp: chỉ tài khoản Windows hiện tại giải mã được
    # Entropy là phần "muối" phân tách mục đích sử dụng, không phải khóa bí mật
    # ◄ gán trên ĐỐI TƯỢNG này nên che thuộc tính ENTROPY của lớp; ví dụ purpose "Env" cho b"Quan.Env.v1"
    protector.ENTROPY = f"Quan.{purpose}.v1".encode("utf-8")
    return protector


def is_protected(value) -> bool:
    """Giá trị đã ở dạng mã hóa DPAPI hay chưa."""
    return isinstance(value, str) and value.startswith(PROTECTED_PREFIX)    # ◄ chỉ xét kiểu và tiền tố, không thử giải mã; None hay số cho False
```

Entropy là một chuỗi byte được trộn thêm vào phép mã hóa của DPAPI. Lúc giải mã phải đưa đúng chuỗi byte đó, nếu không Windows từ chối. Entropy nằm ngay trong mã nguồn nên không phải bí mật. Tác dụng của nó là ngăn dùng lẫn: một chuỗi `dpapi:` chép từ tệp cấu hình sao lưu sang tệp `.env` sẽ không giải mã được, dù cùng máy và cùng tài khoản. Bộ kiểm thử `test_secret_roundtrip` xác nhận điều này: giải mã với mục đích khác cho chuỗi rỗng.

| `purpose` | Entropy thu được | Dữ liệu được bảo vệ |
|---|---|---|
| `"Env"` | `b"Quan.Env.v1"` | Giá trị bí mật trong tệp `.env` |
| `"DatabaseConfig"` | `b"Quan.DatabaseConfig.v1"` | Mật khẩu trong tệp cấu hình CSDL của máy |
| `"AppSecrets"` | `b"Quan.AppSecrets.v1"` | Kho khóa bí mật của người dùng (`secret_store.py`) |
| `"BackupConfig"` | `b"Quan.BackupConfig.v1"` | Mật khẩu trong cấu hình sao lưu (`app_config.py`) |

Giá trị mặc định của lớp là `DPAPIProtector.ENTROPY = b"Quan.RememberLogin.v1"`, dùng cho tệp phiên ghi nhớ đăng nhập. Nó trùng với công thức trên khi `purpose` là `"RememberLogin"`, nên đừng lấy tên đó làm mục đích cho dữ liệu khác.

### Dòng 62–74 — `protect_text()`: chuỗi thường thành chuỗi `dpapi:...`

```python
def protect_text(value: str, purpose: str) -> str:
    """
    Mã hóa một chuỗi. Không mã hóa được (không phải Windows, lỗi hệ thống) thì trả lại chuỗi gốc
    để không làm mất cấu hình của người dùng, đồng thời ghi cảnh báo vào log.
    """
    if not isinstance(value, str) or not value or is_protected(value):    # ◄ không phải chuỗi, chuỗi rỗng, hoặc đã mã hóa rồi: trả nguyên
        return value
    try:
        blob = _protector(purpose).protect(value.encode("utf-8"))    # ◄ chuỗi thành byte UTF-8, rồi DPAPI mã hóa thành một khối byte nhị phân
        return PROTECTED_PREFIX + base64.b64encode(blob).decode("ascii")    # ◄ khối byte thành chữ base64, gắn tiền tố "dpapi:" phía trước
    except (StoreError, OSError, ValueError) as exc:
        logger.warning("Không mã hóa được dữ liệu bí mật, lưu dạng thường: %s", exc)    # ◄ chỉ ghi lý do lỗi, không ghi giá trị bí mật
        return value    # ◄ trả chuỗi GỐC chưa mã hóa: nơi gọi sẽ ghi nó ra tệp ở dạng thường
```

| Đầu vào | Kết quả |
|---|---|
| `None`, số, kiểu khác chuỗi | Trả nguyên |
| `""` | `""` |
| Chuỗi đã có tiền tố `dpapi:` | Trả nguyên, không mã hóa hai lần |
| Chuỗi thường | `"dpapi:"` nối với phần base64 |
| Chuỗi thường, nhưng DPAPI báo lỗi | Chuỗi gốc, kèm một dòng cảnh báo trong log |

Vài điều đo được khi chạy thử trên máy viết tài liệu:

- Chuỗi kết quả dài hơn nhiều so với chuỗi gốc: `"abc"` cho ra chuỗi 374 ký tự.
- Mọi kết quả đều mở đầu bằng `dpapi:AQAAANCMnd8B`, vì khối DPAPI nào cũng có cùng phần đầu.
- Mã hóa cùng một chuỗi hai lần cho hai kết quả khác nhau, và cả hai đều giải mã ra chuỗi gốc. Vì vậy không thể so hai chuỗi `dpapi:` để biết mật khẩu có đổi hay không.

**Vì sao trả chuỗi gốc khi lỗi.** Tác giả chọn giữ được cấu hình của người dùng hơn là làm mất nó: thà lưu dạng thường và ghi cảnh báo, còn hơn không lưu gì. Cái giá là khi DPAPI hỏng, mật khẩu nằm dạng thường trên đĩa và dấu hiệu duy nhất là dòng cảnh báo trong log. Trên Windows, chuyện này hiếm gặp.

### Dòng 77–89 — `unprotect_text()`: chuỗi `dpapi:...` thành chuỗi thường

```python
def unprotect_text(value: str, purpose: str) -> str:
    """
    Giải mã chuỗi đã mã hóa bằng protect_text(). Chuỗi chưa mã hóa được trả lại nguyên vẹn.
    Không giải mã được (đổi máy / đổi tài khoản Windows) thì trả chuỗi rỗng và ghi cảnh báo.
    """
    if not is_protected(value):
        return value    # ◄ chuỗi thường (cả None, số): trả nguyên; nhờ vậy tệp cấu hình cũ chưa mã hóa vẫn đọc được
    try:
        # ◄ cắt bỏ tiền tố "dpapi:", đổi phần base64 về khối byte; validate=True: gặp ký tự lạ thì báo lỗi chứ không lặng lẽ bỏ qua
        blob = base64.b64decode(value[len(PROTECTED_PREFIX):].encode("ascii"), validate=True)
        return _protector(purpose).unprotect(blob).decode("utf-8")    # ◄ DPAPI giải mã (phải đúng purpose lúc mã hóa), rồi byte UTF-8 thành chuỗi
    except (StoreError, OSError, ValueError) as exc:
        logger.warning("Không giải mã được dữ liệu bí mật; cần nhập lại: %s", exc)
        return ""    # ◄ chuỗi rỗng là tín hiệu "không giải mã được"; hàm không ném lỗi, nơi gọi phải tự kiểm tra
```

Ba kiểu lỗi được bắt ứng với ba chỗ có thể hỏng. `StoreError`: Windows từ chối giải mã (máy khác, tài khoản khác, sai `purpose`, dữ liệu bị sửa), hoặc không phải Windows. `ValueError`: phần sau tiền tố không phải base64 hợp lệ, có ký tự ngoài ASCII, hoặc kết quả giải mã không phải UTF-8 (các lỗi cụ thể này đều là lớp con của `ValueError`). `OSError`: lỗi của lời gọi hệ thống.

| Đầu vào | Kết quả |
|---|---|
| `"abc"` (chuỗi thường) | `"abc"` |
| Chuỗi `dpapi:...` hợp lệ, đúng máy, đúng tài khoản, đúng `purpose` | Chuỗi gốc |
| Chuỗi `dpapi:...` sai `purpose`, từ máy khác, hoặc hỏng (ví dụ `"dpapi:khong-hop-le"`) | `""`, kèm một dòng cảnh báo trong log |

Mỗi nơi gọi xử lý chuỗi rỗng theo cách riêng:

| Nơi gọi | Khi nhận `""` |
|---|---|
| `decode_secret()` trong `src/core/env.py` | Trả `None` và ghi cảnh báo có tên biến |
| `load_protected_json()` ngay bên dưới | Ném `SecretUnavailableError` |
| `_user_values()` trong `src/services/secret_store.py` | Bỏ qua khóa đó |
| `_transform_secrets()` trong `src/utils/app_config.py` | Gán luôn `""` vào cấu hình: mật khẩu thành rỗng, người dùng phải nhập lại |

### Dòng 92–114 — `load_protected_json()`: mở và đọc tệp

```python
# ---------------------------------------------------------------------------
# Tệp cấu hình JSON có trường bí mật
# ---------------------------------------------------------------------------

# ◄ Dấu * trong danh sách tham số: encrypt_in_place chỉ truyền được theo tên, ví dụ encrypt_in_place=False.
def load_protected_json(path: Path, secret_fields: Iterable[str], purpose: str, *,
                        encrypt_in_place: bool = True) -> Dict[str, Any]:
    """
    Đọc tệp cấu hình JSON (một object) và trả về dict với các trường bí mật Ở DẠNG THƯỜNG.

    - Tệp không tồn tại -> {}.
    - Tệp hỏng / không phải object -> ValueError (OSError nếu không mở được tệp).
    - Trường bí mật dạng "dpapi:..." không giải mã được -> SecretUnavailableError.
    - Trường bí mật viết dạng thường: giữ nguyên giá trị trả về và (encrypt_in_place=True) ghi lại
      tệp với giá trị đã mã hóa, để mật khẩu không nằm dạng thường trên đĩa sau lần chạy đầu tiên.
    """
    path = Path(path)    # ◄ nhận cả chuỗi lẫn Path
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:    # ◄ utf-8-sig: đọc UTF-8 và tự bỏ dấu BOM mà Notepad hay thêm ở đầu tệp
            raw = json.load(stream)
    except FileNotFoundError:
        return {}    # ◄ chưa có tệp là chuyện bình thường (lần chạy đầu): trả dict rỗng, không báo lỗi
    if not isinstance(raw, dict):
        raise ValueError(f"Tệp {path} phải chứa một JSON object")    # ◄ JSON hợp lệ nhưng là danh sách, số, chuỗi: coi như tệp hỏng
```

Khối `try` chỉ bắt `FileNotFoundError`. Các lỗi khác đi thẳng ra nơi gọi: tệp không phải JSON cho `json.JSONDecodeError`, tệp sai bảng mã cho `UnicodeDecodeError` (cả hai là lớp con của `ValueError`), không có quyền đọc cho `PermissionError` (lớp con của `OSError`). Đây chính là điều docstring hứa.

### Dòng 116–136 — `load_protected_json()`: giải mã, rồi mã hóa tại chỗ

```python
    values = dict(raw)    # ◄ bản sao để sửa; đây cũng là dict sẽ trả về
    needs_rewrite = False    # ◄ thành True khi gặp một trường bí mật còn ở dạng thường
    for field in secret_fields:
        value = values.get(field)
        if not isinstance(value, str) or not value:
            continue    # ◄ trường không có, là null, rỗng, hoặc không phải chuỗi: để nguyên
        if is_protected(value):
            plain = unprotect_text(value, purpose)
            if not plain:    # ◄ unprotect_text trả "" nghĩa là không giải mã được
                raise SecretUnavailableError(field, path)
            values[field] = plain    # ◄ thay chuỗi "dpapi:..." bằng chuỗi thường trong kết quả trả về
        else:
            needs_rewrite = True    # ◄ mật khẩu đang nằm dạng thường trên đĩa: đánh dấu để ghi lại tệp

    if needs_rewrite and encrypt_in_place:
        try:
            save_protected_json(path, values, secret_fields, purpose)    # ◄ ghi lại CẢ tệp, mọi trường bí mật đều được mã hóa
            logger.info("Đã mã hóa thông tin bí mật trong tệp %s", path)
        except OSError as exc:
            # ◄ không ghi được (thư mục chỉ đọc, tệp đang bị khóa): chỉ cảnh báo, vẫn trả kết quả cho nơi gọi
            logger.warning("Không ghi lại được tệp %s để mã hóa thông tin bí mật: %s", path, exc)
    return values    # ◄ dict với các trường bí mật ở dạng thường; chỉ nằm trong bộ nhớ
```

Ví dụ lấy từ bộ kiểm thử `ProtectedJsonTests`. Tệp trước lần đọc đầu tiên:

```json
{"host": "may-chu", "password": "bi-mat-123", "token": ""}
```

Gọi `load_protected_json(path, ("password", "token"), "UnitTest")`:

- Hàm trả về đúng dict trên, `password` vẫn là `"bi-mat-123"`.
- Tệp trên đĩa được ghi lại: `password` thành chuỗi `dpapi:...`, `token` rỗng nên giữ nguyên `""`.
- Lần đọc sau giải mã ra `"bi-mat-123"` và không ghi lại tệp nữa (bộ kiểm thử so thời điểm sửa tệp).

Người quản trị nhờ vậy có thể gõ mật khẩu dạng thường vào tệp cấu hình bằng Notepad; lần chạy đầu tiên của phần mềm sẽ tự mã hóa nó.

| Tình huống | Kết quả |
|---|---|
| Không có tệp | `{}` |
| Tệp không phải JSON, hoặc JSON không phải object | `ValueError` |
| Không mở được tệp | `OSError` |
| Trường bí mật dạng `dpapi:...` không giải mã được | `SecretUnavailableError`; tệp không bị đụng tới |
| Trường bí mật dạng thường | Trả giá trị; ghi lại tệp nếu `encrypt_in_place=True` |

`_read_config_file()` trong `src/services/db_config.py` dùng cả hai chế độ. Với tệp cấu hình của máy, nó truyền `("password",)` và để mặc định, nên mật khẩu dạng thường được mã hóa tại chỗ. Với tệp mặc định đi kèm chương trình, nó truyền `()` và `encrypt_in_place=False`: không trường nào được giải mã, tệp không bao giờ bị ghi lại.

Bốn điều cần biết về đoạn mã này:

- `secret_fields` được duyệt hai lần: một lần ở vòng lặp dòng 118, một lần nữa bên trong `save_protected_json()`. Hãy truyền tuple hoặc list. Một generator sẽ cạn sau lần duyệt đầu, và tệp bị ghi lại mà không trường nào được mã hóa.
- Chỉ các trường ở cấp ngoài cùng của JSON được xét. Trường bí mật nằm lồng bên trong phải do nơi gọi tự xử lý, như `_transform_secrets()` trong `src/utils/app_config.py` làm.
- Khi ghi lại, mọi trường bí mật được mã hóa lại từ đầu, kể cả trường vốn đã mã hóa. Chuỗi `dpapi:` của chúng vì thế đổi, dù mật khẩu không đổi.
- Nếu DPAPI không mã hóa được, `protect_text()` trả chuỗi gốc. Tệp vẫn được ghi lại ở dạng thường, và dòng log "Đã mã hóa thông tin bí mật" vẫn xuất hiện, đứng ngay sau dòng cảnh báo của `protect_text()`. Việc này lặp lại ở mỗi lần đọc.

### Dòng 139–147 — `save_protected_json()`: ghi tệp với trường bí mật đã mã hóa

```python
def save_protected_json(path: Path, data: Dict[str, Any], secret_fields: Iterable[str],
                        purpose: str) -> None:
    """Ghi dict ra tệp JSON, các trường bí mật được mã hóa bằng DPAPI. Ghi kiểu nguyên tử."""
    payload = dict(data)    # ◄ mã hóa trên bản sao: dict của nơi gọi vẫn giữ mật khẩu dạng thường để dùng tiếp
    for field in secret_fields:
        value = payload.get(field)
        if isinstance(value, str) and value:    # ◄ chỉ mã hóa chuỗi không rỗng; None và "" được ghi nguyên
            payload[field] = protect_text(value, purpose)    # ◄ chuỗi đã có tiền tố "dpapi:" thì protect_text trả nguyên
    # ◄ ensure_ascii=False: giữ chữ tiếng Việt nguyên dạng; indent=2: thụt lề cho dễ đọc; kết quả đổi sang byte UTF-8 rồi ghi
    atomic_write(Path(path), json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
```

`dict(data)` là bản sao nông, đủ dùng vì hàm chỉ thay giá trị ở cấp ngoài cùng. `atomic_write()` tự tạo thư mục cha nếu thiếu, ghi qua tệp tạm rồi đổi tên; chi tiết nằm ở phần `src/utils/secure_session_store.py`. Lỗi ghi tệp (`OSError`) đi thẳng ra nơi gọi. `DatabaseSettings.save()` trong `src/services/db_config.py` ghi rõ điều này trong docstring của nó.

### Dòng 150–170 — `_main()`: công cụ dòng lệnh tạo chuỗi cho tệp `.env`

```python
def _main() -> int:
    """Hỏi một chuỗi bí mật (không hiện khi gõ) rồi in ra dạng mã hóa để dán vào tệp .env."""
    # ◄ nhập trong hàm vì chỉ công cụ dòng lệnh cần; getpass đọc bàn phím mà không hiện ký tự lên màn hình
    import getpass  # pylint: disable=import-outside-toplevel

    print("Mã hóa một giá trị bí mật để đặt vào tệp .env (ví dụ DB_PASSWORD, PASSWORD_EMAIL_SENDER).")
    print("Chuỗi kết quả chỉ dùng được với tài khoản Windows hiện tại trên máy này.")
    secret = getpass.getpass("Nhập giá trị cần mã hóa (không hiện khi gõ): ")
    if not secret:
        print("Không có giá trị nào được nhập.")
        return 1    # ◄ mã thoát 1: không có gì để mã hóa
    protected = protect_text(secret, ENV_SECRET_PURPOSE)    # ◄ đúng purpose "Env" mà src/core/env.py dùng lúc giải mã
    if not is_protected(protected):    # ◄ protect_text trả lại chuỗi gốc nghĩa là mã hóa thất bại
        print("Không mã hóa được trên máy này (cần Windows).")
        return 1
    print("\nDán nguyên dòng sau vào sau dấu '=' của biến trong tệp .env:\n")
    print(protected)
    return 0    # ◄ mã thoát 0: đã in chuỗi mã hóa


if __name__ == "__main__":    # ◄ đúng khi chạy "python -m utils.secret_box" hoặc chạy thẳng tệp; sai khi tệp được import
    raise SystemExit(_main())
```

Cách dùng, gõ ở thư mục gốc dự án:

```text
cd src
python -m utils.secret_box
```

Công cụ in ra một dòng bắt đầu bằng `dpapi:`. Dán dòng đó vào tệp `.env`, ví dụ `DB_PASSWORD=dpapi:AQAAANCMnd8B...`. Lúc chạy, `env_secret()` trong `src/core/env.py` nhận ra tiền tố và giải mã bằng cùng `purpose`.

Phải chạy công cụ trên chính máy sẽ chạy phần mềm, dưới chính tài khoản Windows sẽ mở phần mềm. Chuỗi tạo trên máy lập trình rồi chép sang máy người dùng sẽ không giải mã được.

**Tóm tắt luồng chạy**
- Ghi cấu hình: nơi gọi có mật khẩu dạng thường trong bộ nhớ, gọi `save_protected_json()` (hoặc gọi thẳng `protect_text()`).
- `protect_text()` tạo bộ mã hóa bằng `_protector(purpose)`, DPAPI mã hóa, kết quả được đổi sang base64 và gắn tiền tố `dpapi:`. `atomic_write()` ghi tệp.
- Đọc cấu hình: `load_protected_json()` mở tệp. Trường `dpapi:...` được `unprotect_text()` giải mã. Trường dạng thường làm tệp được ghi lại với giá trị đã mã hóa.
- Tệp `.env`: người quản trị chạy `python -m utils.secret_box`, dán chuỗi vào `.env`. Lúc chạy, `env_secret()` gọi `decode_secret()`, rồi `unprotect_text(value, "Env")`.
- Không giải mã được: `unprotect_text()` trả `""` và ghi cảnh báo. Từng nơi gọi quyết định bước tiếp theo, thường là yêu cầu nhập lại mật khẩu.

**Lưu ý khi sửa tệp này**
- Đổi `PROTECTED_PREFIX`, đổi công thức `Quan.{purpose}.v1`, hay đổi tên một `purpose` đang dùng đều làm mọi chuỗi đã lưu hết giải mã được. Người dùng phải nhập lại toàn bộ mật khẩu.
- `unprotect_text()` báo thất bại bằng chuỗi rỗng, không ném lỗi. Nơi gọi mới phải tự kiểm tra chuỗi rỗng, nếu không mật khẩu rỗng sẽ được dùng như mật khẩu thật.
- Một mật khẩu thật bắt đầu bằng đúng sáu ký tự `dpapi:` sẽ bị coi là đã mã hóa: `protect_text()` không mã hóa nó, và `unprotect_text()` trả `""`.
- `SecretUnavailableError` là lớp con của `ValueError`. Ở nơi gọi, nhánh `except` cho nó phải đứng trước nhánh bắt `ValueError`.

---

## `src/utils/secure_session_store.py`

**Vai trò.** Tên tệp nói về phiên đăng nhập, nhưng tệp chứa bốn thành phần, và hai thành phần đầu là hạ tầng dùng chung của cả dự án. `StoreError` là ngoại lệ chung của cả bốn. Thứ được lưu trong tệp phiên là remember-token do máy chủ cấp, không bao giờ là mật khẩu.

| Thành phần | Việc làm | Nơi gọi |
|---|---|---|
| `DPAPIProtector` | Gọi hai hàm `CryptProtectData` và `CryptUnprotectData` của Windows để mã hóa, giải mã một khối byte | `SessionStore` trong chính tệp này; `_protector()` trong `src/utils/secret_box.py`; hai lớp con `_MachineProtector` trong `src/services/db_machine_config.py` và `src/gui/backup_page/schedule_frame.py` |
| `atomic_write()` | Ghi tệp qua một tệp tạm rồi đổi tên, để không bao giờ có tệp ghi dở | `SessionStore.save()` và `scrub_legacy_config()` trong tệp này; `save_protected_json()` (`src/utils/secret_box.py`); `save_config()` (`src/utils/app_config.py`); `ScheduledTaskManager._save()` (`src/schedule_work/tasks.py`); `save_mode()` (`src/gui/appearance.py`); `write_machine_config()` (`src/services/db_machine_config.py`); bốn hàm ghi kho khóa trong `src/services/secret_store.py` |
| `SessionStore` | Kho lưu "phiên ghi nhớ đăng nhập" đã mã hóa, tại `%LOCALAPPDATA%\<APP_NAME_SYSTEM>\Auth\remembered-session.bin` | `App.__init__` và `App.logout` trong `src/main.py`; lớp `LoginWindow` trong `src/gui/login_gui.py` (các hàm `try_auto_login_from_session`, `_complete_login`, `_poll`) |
| `scrub_legacy_config()` | Xóa mật khẩu và token còn sót trong tệp cấu hình đăng nhập kiểu cũ | `LoginWindow.__init__` trong `src/gui/login_gui.py` |

Bộ kiểm thử của `SessionStore` là `SessionStorePathTests` trong `tests/test_core.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, `StoreError` | 1–20 | Nhập `ctypes`, khai báo ngoại lệ chung |
| `DPAPIProtector`: `ENTROPY`, `FLAGS` | 22–29 | Hai thuộc tính lớp chọn cách dùng DPAPI |
| `DPAPIProtector._transform()` | 31–120 | Một hàm chung cho cả mã hóa và giải mã |
| `protect()`, `unprotect()` | 122–132 | Hai tên gọi công khai của `_transform()` |
| `atomic_write()` | 134–158 | Ghi tệp kiểu nguyên tử |
| `SessionStore.__init__` | 160–184 | Dấu nhận diện tệp, giới hạn kích thước, đường dẫn mặc định, khóa |
| `SessionStore._validate()` | 186–219 | Kiểm tra bản ghi phiên |
| `SessionStore.load()` | 221–248 | Đọc, giải mã, kiểm tra |
| `SessionStore.save()` | 250–274 | Kiểm tra, mã hóa, ghi |
| `SessionStore.clear()` | 276–284 | Xóa tệp phiên |
| `scrub_legacy_config()` | 287–330 | Dọn mật khẩu và token khỏi tệp cấu hình cũ |

### Dòng 1–20 — Docstring, import và `StoreError`

```python
# ◄ Docstring của tệp: thứ được bảo vệ là remember-token (không lưu mật khẩu); vị trí tệp phiên chỉ phụ thuộc tên app.
"""
Bảo vệ remember-token bằng Windows DPAPI (CurrentUser); không lưu password.
Path cố định theo tên app (APP_NAME_SYSTEM), độc lập với vị trí exe hoặc thư mục giải nén.
"""
from __future__ import annotations    # ◄ giữ mọi ghi chú kiểu ở dạng chuỗi, không tính lúc chạy; phải là lệnh đầu tiên sau docstring
import ctypes    # ◄ gọi hàm trong crypt32.dll và kernel32.dll của Windows
from datetime import datetime    # ◄ để đọc chuỗi hạn dùng của phiên trong _validate()
from ctypes import wintypes    # ◄ tên các kiểu dữ liệu của Windows: DWORD, BOOL, LPCWSTR
import json
import os
from pathlib import Path
import tempfile    # ◄ tạo tệp tạm cho atomic_write()
import threading    # ◄ khóa RLock của SessionStore

from utils.constants import APP_NAME_SYSTEM    # ◄ tên app, dùng làm tên thư mục chứa tệp phiên

class StoreError(RuntimeError):    # ◄ ngoại lệ chung của tệp: mọi lỗi mã hóa, giải mã, đọc, ghi, xóa phiên đều được đổi về kiểu này
    """
    Lỗi
    """
```

`StoreError` kế thừa `RuntimeError`, không phải `OSError` hay `ValueError`. Nơi gọi muốn bắt nó phải ghi rõ tên. Ví dụ `protect_text()` trong `src/utils/secret_box.py` viết `except (StoreError, OSError, ValueError)`.

### Dòng 22–29 — `DPAPIProtector`: hai thuộc tính lớp

```python
class DPAPIProtector:
    """
    Lớp mã hóa và giải mã session của Window
    """
    ENTROPY = b"Quan.RememberLogin.v1"  # Domain separation; KHÔNG phải khóa bí mật.    # ◄ chuỗi byte trộn thêm vào phép mã hóa; lúc giải mã phải đưa đúng chuỗi này
    # Cờ của CryptProtectData: 0x1 = UI_FORBIDDEN (mặc định, phạm vi tài khoản Windows hiện tại).
    # Lớp con có thể thêm 0x4 = LOCAL_MACHINE để mọi tài khoản trên CÙNG máy giải mã được.
    FLAGS = 0x1    # ◄ 0x1: cấm Windows hiện hộp thoại hỏi người dùng; nếu Windows cần hỏi thì lời gọi thất bại
```

DPAPI mã hóa bằng khóa mà Windows giữ cho từng tài khoản. Lớp này không có khóa nào của riêng nó. Hai thuộc tính lớp chỉ chọn cách dùng DPAPI:

- `ENTROPY` tách các loại dữ liệu khỏi nhau: khối mã hóa với entropy này không giải mã được bằng entropy khác. Xem thêm phần `_protector()` của `src/utils/secret_box.py` ở trên.
- `FLAGS` chọn phạm vi. Không có cờ `0x4`, chỉ đúng tài khoản Windows đã mã hóa mới giải mã được. Có cờ `0x4`, mọi tài khoản trên cùng máy đều giải mã được.

`_transform()` đọc hai giá trị này qua `self.ENTROPY` và `self.FLAGS`. Vì vậy có hai cách đổi chúng: lớp con khai báo lại thuộc tính lớp, hoặc gán thẳng lên một đối tượng. Dự án dùng cả hai cách:

| Nơi dùng | `ENTROPY` | `FLAGS` | Ai giải mã được |
|---|---|---|---|
| `SessionStore` (giá trị mặc định của lớp) | `b"Quan.RememberLogin.v1"` | `0x1` | Đúng tài khoản Windows đã mã hóa |
| `_protector(purpose)` trong `secret_box.py` (gán lên đối tượng) | `Quan.<purpose>.v1` | `0x1` | Đúng tài khoản Windows đã mã hóa |
| Lớp con `_MachineProtector` trong `db_machine_config.py` | `b"Quan.DatabaseConfig.Machine.v1"` | `0x1` và `0x4` | Mọi tài khoản trên cùng máy |
| Lớp con `_MachineProtector` trong `schedule_frame.py` | `b"Quan.BackupSqlCredential.v1"` | `0x1` và `0x4` | Mọi tài khoản trên cùng máy |

### Dòng 31–48 — `_transform()`: kiểm tra hệ điều hành, cấu trúc `Blob`, nạp hai DLL

```python
    def _transform(self, data: bytes, decrypt: bool) -> bytes:
        """
        Hàm chung cho giải mã và mã hóa
        """
        # TRánh chạy DPAPI trên hệ điều hành khác
        if os.name != "nt":    # ◄ os.name là "nt" trên mọi bản Windows
            raise StoreError("DPAPI chỉ hỗ trợ Windows")

        # ◄ ctypes.Structure mô tả một struct của C. Lớp này khớp với kiểu DATA_BLOB của Windows: (số byte, con trỏ tới các byte).
        class Blob(ctypes.Structure):
            """
            Class mô tả vùng dữ liệu cho Window
            """
            _fields_ = [("cbData", wintypes.DWORD),                         # số byte
                        ("pbData", ctypes.POINTER(ctypes.c_ubyte))]         # Địa chỉ vùng nhớ chứa các byte

        # Nạp DLL của windows
        # ◄ Hai dòng dưới tạo đối tượng DLL MỚI ở mỗi lần gọi, nên các khai báo argtypes phía sau không ảnh hưởng tới mã khác.
        crypt = ctypes.WinDLL("crypt32", use_last_error=True)       # chứa các hàm DPAPI. use_last_error=True: cho phép lấy mã lỗi Windows của lời gọi.
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)     # cung cấp LocalFree. use_last_error=True: cho phép lấy mã lỗi Windows của lời gọi.
```

Mã hóa và giải mã đi chung một hàm vì hai hàm của Windows có cùng hình dạng: bảy tham số, dữ liệu vào và ra đều là cặp (số byte, con trỏ). Chỉ có tên hàm và tham số thứ hai khác nhau.

Windows gọi cặp (số byte, con trỏ) đó là `DATA_BLOB`. Hai tên trường `cbData` (số byte) và `pbData` (con trỏ tới byte) giữ đúng tên trong tài liệu Windows.

Lớp `Blob` được khai báo bên trong hàm, nên mỗi lần gọi `_transform()` Python tạo một lớp `Blob` mới. Ở Python 3.12 mà dự án đang dùng, `ctypes` giữ kiểu con trỏ của từng lớp như vậy trong một bảng nội bộ không bao giờ được dọn. Đo trên máy viết tài liệu: mỗi lần gọi `protect()` hay `unprotect()` làm bảng đó dài thêm một mục, khoảng 5–6 KB bộ nhớ không được trả lại. Các lời gọi chỉ xảy ra theo sự kiện (đăng nhập, đọc hay ghi cấu hình), không nằm trong vòng lặp nào, nên lượng bộ nhớ mất đi là nhỏ.

### Dòng 50–79 — `_transform()`: khai báo kiểu cho ba hàm của Windows

```python
        # Lấy hàm mã hóa và khai báo 7 kiểu tham số
        protect = crypt.CryptProtectData    # ◄ lấy hàm mã hóa ra khỏi DLL; chưa gọi
        protect.argtypes = [ctypes.POINTER(Blob),       # con trỏ tới dữ liệu đầu vào
                            wintypes.LPCWSTR,           # Chuỗi mô tả Unicode
                            ctypes.POINTER(Blob),       # Con trỏ tới entropy
                            ctypes.c_void_p,            # Tham số dự phòng
                            ctypes.c_void_p,            # Cấu hình hộp thoại
                            wintypes.DWORD,             # Cờ tùy chọn
                            ctypes.POINTER(Blob)]       # Con trỏ tới cấu trúc nhận kết quả

        # Kết quả trả về cho biết thành công/thất bại. Dữ liệu mã hóa được ghi qua tham số thứ bảy.
        protect.restype = wintypes.BOOL    # ◄ BOOL: khác 0 là thành công, 0 là thất bại

        # Lấy hàm giải mã
        unprotect = crypt.CryptUnprotectData    # ◄ hàm giải mã: cũng 7 tham số, chỉ khác ý nghĩa của tham số thứ hai
        unprotect.argtypes = [ctypes.POINTER(Blob),
                              ctypes.c_void_p,          # Nơi nhận mô tả
                              ctypes.POINTER(Blob),
                              ctypes.c_void_p,
                              ctypes.c_void_p,
                              wintypes.DWORD,
                              ctypes.POINTER(Blob)]

        # Khai báo kết quả thành công hay thất bại
        unprotect.restype = wintypes.BOOL

        # Khai báo hàm giải phóng vùng nhớ Windows cấp cho kết quả. Các khai báo kiểu này giúp tránh truyền sai kích thước/con trỏ, đặc biệt với Python 64-bit
        free = kernel.LocalFree    # ◄ LocalFree: hàm trả lại vùng nhớ do Windows cấp
        free.argtypes = [ctypes.c_void_p]
        free.restype = ctypes.c_void_p    # ◄ khai báo kiểu con trỏ để giá trị 64-bit không bị cắt thành số 32-bit
```

Đoạn này chỉ khai báo kiểu, chưa gọi hàm nào. Lý do phải khai báo giống ở `_kernel32()` của `src/utils/check_running.py`: không khai báo thì `ctypes` có thể hiểu con trỏ 64-bit thành số nguyên 32-bit.

Bảy tham số của hai hàm, theo thứ tự:

| Thứ tự | `CryptProtectData` (mã hóa) | `CryptUnprotectData` (giải mã) | Giá trị truyền ở dòng 98–106 |
|---|---|---|---|
| 1 | Dữ liệu gốc | Dữ liệu đã mã hóa | `byref(incoming)` |
| 2 | Chuỗi mô tả đính kèm | Nơi nhận lại chuỗi mô tả | `"Quan remembered session"` khi mã hóa, `None` khi giải mã |
| 3 | Entropy | Entropy, phải giống lúc mã hóa | `byref(entropy)` |
| 4 | Dự phòng, để trống | Dự phòng, để trống | `None` |
| 5 | Cấu hình hộp thoại hỏi người dùng | Cấu hình hộp thoại hỏi người dùng | `None` |
| 6 | Cờ | Cờ | `self.FLAGS` |
| 7 | Nơi nhận kết quả | Nơi nhận kết quả | `byref(outgoing)` |

Giá trị trả về của cả hai hàm chỉ cho biết thành công hay thất bại. Kết quả thật là một khối byte, được Windows ghi vào cấu trúc ở tham số thứ bảy, trong vùng nhớ do Windows tự cấp. Đó là lý do cần `LocalFree`: chương trình phải trả vùng nhớ đó sau khi chép xong.

### Dòng 81–96 — `_transform()`: chuẩn bị vùng nhớ và chọn hàm

```python
        # Tạo vùng nhớ chứa dữ liệu để hàm Windows đọc
        buf = ctypes.create_string_buffer(data)    # ◄ bản sao của data trong vùng nhớ kiểu C (có thêm một byte 0 ở cuối)
        # Tạo vùng nhớ chứa entropy
        entropy_buf = ctypes.create_string_buffer(self.ENTROPY)    # ◄ self.ENTROPY: lấy của đối tượng nếu đã gán, nếu không thì của lớp hoặc lớp con

        # Tạo cấu trúc mô tả đầu vào, lấy số byte thực và biểu diễn địa chỉ buffer dưới dạng con trỏ byte
        incoming = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)))    # ◄ len(data): số byte thật, không tính byte 0 thêm vào
        # Tương tự với entropy
        entropy = Blob(len(self.ENTROPY), ctypes.cast(entropy_buf, ctypes.POINTER(ctypes.c_ubyte)))
        # Tạo 1 cấu trúc rỗng để Window ghi địa chỉ và kích thước kết quả
        outgoing = Blob()    # ◄ cbData = 0, pbData = NULL; Windows điền hai trường này khi lời gọi thành công

        # Chọn giải mã hay mã hóa
        fn = unprotect if decrypt else protect    # ◄ chọn một trong hai hàm đã khai báo ở trên; chưa gọi
        # Mô tả khi mã hóa, còn giải mã thì không cần mô tả
        description = None if decrypt else "Quan remembered session"    # ◄ None khi giải mã nghĩa là không xin lại chuỗi mô tả
```

`ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))` không chép dữ liệu. Nó chỉ cho `ctypes` nhìn vùng nhớ `buf` dưới dạng con trỏ tới byte, đúng kiểu mà trường `pbData` cần.

Chuỗi mô tả `"Quan remembered session"` được đính vào mọi khối do lớp này mã hóa, kể cả khi dữ liệu là mật khẩu CSDL đi qua `secret_box.py`. Chuỗi nằm ở dạng đọc được bên trong khối kết quả (đã kiểm tra bằng cách tìm chuỗi trong một khối vừa mã hóa). Nó chỉ là nhãn, và lúc giải mã không cần tới nó.

### Dòng 98–120 — `_transform()`: gọi Windows, chép kết quả, dọn vùng nhớ

```python
        # ◄ fn(...) trả BOOL. "if not fn(...)": gọi hàm, và nếu Windows báo thất bại thì vào nhánh báo lỗi bên dưới.
        if not fn(
            ctypes.byref(incoming),         # địa chỉ cấu trúc để Windows đọc/ghi.
            description,
            ctypes.byref(entropy),
            None,                           # Không dùng tham số dự phòng
            None,                           # Không dùng hộp thoại
            self.FLAGS,                     # cờ CRYPTPROTECT_* (mặc định UI_FORBIDDEN).
            ctypes.byref(outgoing)          # nhận kết quả.
        ):  # UI_FORBIDDEN
            # Nếu lỗi thì lấy lỗi và thông báo
            code = ctypes.get_last_error()    # ◄ mã lỗi Windows của lời gọi vừa rồi (đọc được nhờ use_last_error=True)
            raise StoreError(f"Windows không thể bảo vệ/đọc phiên (mã {code})")    # ◄ thông báo chỉ có mã lỗi, không có dữ liệu

        # Nếu thành công thì sao chép kết quả từ vùng nhớ Window sang 1 đối tượng bytwa của Python
        try:
            return ctypes.string_at(outgoing.pbData, outgoing.cbData)    # ◄ chép đúng cbData byte từ địa chỉ pbData thành một đối tượng bytes của Python
        finally:
            # Trước khi return thì chạy finally
            # Nếu có vùng nhớ đầu ra thì ghi số 0 lên vùng đó và giải phóng bộ nhớ
            # Windows yêu cầu giải phóng đầu ra DPAPI bằng LocalFree
            if outgoing.pbData:
                ctypes.memset(outgoing.pbData, 0, outgoing.cbData)    # ◄ ghi đè số 0 lên vùng nhớ kết quả của Windows trước khi trả nó
                free(outgoing.pbData)    # ◄ LocalFree: trả vùng nhớ Windows đã cấp cho kết quả; không gọi thì rò bộ nhớ
```

Thứ tự chạy ở đoạn cuối: lệnh `return` tính xong giá trị trả về (chép kết quả thành `bytes`), rồi khối `finally` chạy (ghi đè số 0, trả vùng nhớ), sau đó hàm mới thật sự trả về.

Mọi nguyên nhân thất bại đều thành một `StoreError` chỉ mang mã lỗi của Windows. Vài mã đo được trên máy viết tài liệu:

| Tình huống | Mã lỗi |
|---|---|
| Giải mã với entropy khác lúc mã hóa (sai `purpose`) | 13 |
| Khối đã mã hóa bị sửa một byte, hoặc bị cắt bớt | 13 |
| Dữ liệu đưa vào không phải khối DPAPI, hoặc rỗng | 87 |

Khối mã hóa từ máy khác hoặc tài khoản Windows khác cũng thất bại tại đây. Trường hợp đó không thử được trên một máy, nên bảng không ghi mã.

Vì lớp được dùng chung, thông báo "Windows không thể bảo vệ/đọc phiên" xuất hiện cả khi dữ liệu là mật khẩu CSDL chứ không phải phiên đăng nhập. Gặp dòng này trong log thì hãy nhìn tên logger để biết nơi gọi.

Việc ghi đè số 0 chỉ xóa bản sao nằm trong vùng nhớ của Windows. Các bản sao phía Python (`data`, `buf`, và chính giá trị `bytes` trả về) vẫn tồn tại cho tới khi Python thu gom chúng.

Hàm không dùng biến chung nào. Mỗi lần gọi có đối tượng DLL riêng và vùng nhớ riêng, còn mã lỗi thì `ctypes` giữ riêng cho từng luồng. Nhiều luồng gọi `protect()` và `unprotect()` cùng lúc là an toàn.

### Dòng 122–132 — `protect()` và `unprotect()`

```python
    def protect(self, data: bytes) -> bytes:
        """
        Mã hóa session
        """
        return self._transform(data, False)    # ◄ decrypt=False: gọi CryptProtectData

    def unprotect(self, data: bytes) -> bytes:
        """
        Giải mã session
        """
        return self._transform(data, True)    # ◄ decrypt=True: gọi CryptUnprotectData
```

Hai hàm này là mặt công khai của lớp. Vài số đo: 3 byte dữ liệu cho khối 276 byte, 1.000 byte cho khối 1.268 byte, tức khối kết quả lớn hơn dữ liệu gốc khoảng 270 byte. Mã hóa cùng một dữ liệu hai lần cho hai khối khác nhau, và cả hai đều giải mã được.

### Dòng 134–158 — `atomic_write()`: ghi qua tệp tạm rồi đổi tên

```python
def atomic_write(path: Path, data: bytes) -> None:
    """
    Ghi file tạm và sau đó ghi đè lên file gốc
    Tránh viết dở trực tiếp lên file phiên đang dùng
    """
    # Tạo thư mục tạm
    path.parent.mkdir(parents=True, exist_ok=True)    # ◄ thực ra là tạo thư mục CHỨA tệp đích, cùng các thư mục cha còn thiếu; đã có thì thôi
    temporary = None    # ◄ đường dẫn tệp tạm; None nghĩa là chưa tạo được, để khối finally biết có gì phải dọn không

    try:
        # Tạo file tạm trùng tên nhưng có đuôi là .tmp
        # ◄ Tệp tạm nằm CÙNG thư mục với tệp đích, tên dạng "<tên tệp đích>.<chuỗi ngẫu nhiên>.tmp". delete=False: đóng tệp xong không tự xóa.
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            # Đẩy dữ liệu khỏi bộ đệm python xuống hệ điều hành
            stream.flush()
            # đồng bộ dữ liệu của file qua hệ điều hành
            os.fsync(stream.fileno())    # ◄ yêu cầu Windows ghi hẳn dữ liệu xuống đĩa, không để nằm trong bộ đệm của hệ điều hành

        # Sau khi file tạm hoàn thành thì thay thế file chính bằng file này
        os.replace(temporary, path)    # ◄ đổi tên tệp tạm thành tệp đích, đè lên tệp cũ, trong một thao tác của hệ điều hành
    finally:
        # Dọn file tạm nếu vẫn tồn tại. Nếu đã được chuyển thành file đích thì không báo lỗi.
        if temporary is not None:
            temporary.unlink(missing_ok=True)    # ◄ thành công thì tệp tạm đã mang tên mới, không còn gì để xóa; thất bại thì xóa tệp tạm dở dang
```

**"Nguyên tử" nghĩa là gì.** Tệp đích chỉ có hai trạng thái: còn nguyên nội dung cũ, hoặc đã có đủ nội dung mới. Không lúc nào nó chứa một nửa nội dung. Nếu máy mất điện hay chương trình bị tắt giữa lúc ghi, thứ bị dở là tệp tạm, còn tệp đích vẫn như cũ. Ghi thẳng lên tệp đích thì khác: tệp bị cắt về rỗng trước rồi mới được ghi, tắt ngang đúng lúc đó là mất cấu hình.

**Vì sao tệp tạm nằm cùng thư mục với tệp đích.** Đổi tên chỉ là một thao tác đơn khi hai tệp ở cùng ổ đĩa. Tệp tạm cũng thừa hưởng quyền truy cập của thư mục chứa nó. `write_machine_config()` trong `src/services/db_machine_config.py` dựa vào điều này: nó giới hạn quyền của thư mục trước, rồi mới gọi `atomic_write()`.

Ví dụ: khi ghi `remembered-session.bin`, tệp tạm có tên kiểu `remembered-session.bin._orveky7.tmp` (phần giữa là ngẫu nhiên).

Hàm nhận `data` là `bytes`. Nơi gọi tự đổi chuỗi sang byte, thường bằng `json.dumps(...).encode("utf-8")`.

Hai hệ quả trên Windows:

- Nếu tệp đích đang được một chương trình hay một luồng khác mở theo cách thông thường (ví dụ bằng `open()` của Python), `os.replace()` ném `PermissionError` (mã Windows 5). Đã chạy thử: tệp tạm được dọn, tệp đích giữ nguyên nội dung cũ. Hàm không tự thử lại. Nơi gọi nhận `OSError` và tự quyết định bước tiếp theo.
- Sau khi ghi, tệp đích là một tệp mới (chính là tệp tạm được đổi tên). Quyền truy cập từng được đặt riêng cho tệp cũ, không phải thừa hưởng từ thư mục, sẽ không còn.

### Dòng 160–184 — `SessionStore`: hai hằng và hàm khởi tạo

```python
class SessionStore:
    """
    Session Store
    """
    # Dấu nhận diện định dạng file. Phần này được lưu công khai ở đầu file
    MAGIC = b"QUAN-DPAPI-1\n"    # ◄ 13 byte đầu tệp phiên, không mã hóa; tệp không mở đầu bằng đúng dấu này thì bị từ chối ngay
    # Giới hạn file phiên 65.536 byte, tức 64 KiB.
    MAX_BYTES = 65536

    def __init__(self, path=None, protector=None):
        if path is None:
            # Nếu không chỉ định đường dẫn cụ thể thì sử dụng thu mục local trên window của user hiện tại
            local = os.environ.get("LOCALAPPDATA")    # ◄ biến môi trường của Windows, thường là C:\Users\<tài khoản>\AppData\Local
            if not local or not Path(local).is_absolute():    # ◄ thiếu biến, hoặc giá trị không phải đường dẫn tuyệt đối: không đoán bừa nơi lưu
                raise StoreError("Không xác định được LOCALAPPDATA")

            # Tạo đường dẫn hoàn chỉnh như sau: C:/Users/<tài khoản>/AppData/Local/<APP_NAME_SYSTEM>/Auth/remembered-session.bin
            # Mỗi app một thư mục: các app dựng từ cùng mẫu mà dùng chung tệp thì ghi đè/xóa phiên của nhau.
            path = Path(local) / APP_NAME_SYSTEM / "Auth" / "remembered-session.bin"    # ◄ toán tử / của Path nối các phần đường dẫn; APP_NAME_SYSTEM được đọc lúc hàm chạy

        self.path = Path(path)    # ◄ nhận cả chuỗi lẫn Path
        # Bộ mã hóa truyền vào hoặc dùng DPAPIProtector
        self.protector = protector or DPAPIProtector()    # ◄ cho phép truyền bộ mã hóa khác (ví dụ khi kiểm thử); mặc định là DPAPI, phạm vi tài khoản Windows
        # Tạo khóa có thể được cùng một thread lấy lại nhiều lần.
        self._lock = threading.RLock()    # ◄ RLock: khóa mà cùng một luồng lấy lại được nhiều lần; bảo vệ việc đọc, ghi, xóa tệp phiên qua đối tượng này
```

Hàm khởi tạo không đụng tới đĩa. Thư mục `Auth` chỉ được tạo ở lần `save()` đầu tiên, do `atomic_write()` làm.

Cấu trúc tệp phiên:

```text
[ QUAN-DPAPI-1\n ][ khối DPAPI: JSON của phiên, đã mã hóa ]
  13 byte, đọc được    chỉ đúng tài khoản Windows đã ghi mới giải mã được
```

**Vì sao chọn `%LOCALAPPDATA%\<APP_NAME_SYSTEM>\Auth`.**

- Thư mục này riêng cho từng tài khoản Windows và nằm lại trên máy, khớp với phạm vi của DPAPI: đúng tài khoản, đúng máy.
- Nó không phụ thuộc nơi đặt tệp exe, nên cập nhật hay chuyển thư mục cài đặt không làm mất phiên.
- Tên app nằm trong đường dẫn, nên hai phần mềm dựng từ cùng mẫu không ghi đè và không xóa phiên của nhau. Bộ kiểm thử `test_apps_do_not_overwrite_or_clear_each_other` kiểm tra đúng điều này. Đổi `APP_NAME_SYSTEM` thì người dùng phải đăng nhập lại một lần.

Khi không xác định được `%LOCALAPPDATA%`, hàm ném `StoreError`. `App.__init__` trong `src/main.py` bắt lỗi và đặt `self.session_store = None`. `LoginWindow.__init__` thử tạo lại; vẫn lỗi thì ghi một lời cảnh báo và từ chối việc ghi nhớ đăng nhập.

Khóa `_lock` chỉ có tác dụng trong phạm vi một đối tượng `SessionStore`. `App` tạo một đối tượng rồi truyền chính nó cho `LoginWindow` (`session_store=self.session_store`), nên cả chương trình dùng chung một đối tượng và một khóa.

### Dòng 186–219 — `_validate()`: kiểm tra bản ghi phiên

```python
    @staticmethod    # ◄ phương thức tĩnh: không dùng self, chỉ kiểm tra dữ liệu được đưa vào
    def _validate(record):
        """
        Xác thực dữ liệu trước khi lưu và sau khi đọc
        """
        # Yêu cầu dictionary và phiên bản 1.
        if not isinstance(record, dict) or record.get("version") != 1:    # ◄ phải là dict, và trường "version" phải bằng 1
            raise StoreError("Phiên đã lưu sai định dạng")

        # Danh sách các trường được phép lưu
        required = {"version", "email", "provider", "session_token", "expires_at"}
        # Thiếu trường hoặc thêm trường đều bị từ chối.
        if set(record) != required:    # ◄ set(record) là tập các khóa của dict; phải trùng khít với tập required
            raise StoreError("Phiên chứa trường không hợp lệ")

        for field in ("email", "provider", "session_token", "expires_at"):
            # Validation các trường, không rỗng và không quá dài
            if not isinstance(record[field], str) or not record[field] or len(record[field]) > 8192:
                raise StoreError("Phiên chứa giá trị không hợp lệ")

        # Chỉ chấp nhận 3 provider tương ứng với 3 cách đăng nhập
        if record["provider"] not in {"local", "google", "facebook"}:
            raise StoreError("Provider không hợp lệ")

        # Phân tích thời hạn
        try:
            expiry = datetime.fromisoformat(record["expires_at"])    # ◄ đọc chuỗi ngày giờ dạng ISO, ví dụ "2026-10-09T08:00:00+00:00"
        except ValueError as exc:
            raise StoreError("Hạn phiên không hợp lệ") from exc    # ◄ "from exc": giữ lỗi gốc làm nguyên nhân trong traceback

        if expiry.tzinfo is None:    # ◄ chuỗi không ghi múi giờ: từ chối, vì không biết đó là giờ ở đâu
            raise StoreError("Hạn phiên phải có múi giờ")

        return record    # ◄ trả lại chính dict đã qua kiểm tra, để viết gọn được self._validate(...)
```

Bản ghi phiên do `AuthSession.record()` trong `src/services/auth_adapter.py` tạo ra, gồm đúng năm trường:

| Trường | Giá trị | Ý nghĩa |
|---|---|---|
| `version` | số `1` | Phiên bản của định dạng bản ghi |
| `email` | chuỗi | Tài khoản đã đăng nhập |
| `provider` | `"local"`, `"google"` hoặc `"facebook"` | Cách đăng nhập |
| `session_token` | chuỗi | Remember-token do máy chủ cấp |
| `expires_at` | chuỗi ngày giờ ISO có múi giờ | Hạn dùng của token |

Hàm được gọi ở cả hai chiều. Trước khi ghi, để không bao giờ lưu ra thứ sai định dạng. Sau khi đọc, vì tệp có thể do một phiên bản khác của phần mềm ghi.

Điều kiện "đúng năm trường, không thừa" là một hàng rào có chủ ý. Sau này nếu ai đó thêm trường `password` vào bản ghi, `save()` sẽ từ chối ngay chứ không lặng lẽ ghi mật khẩu ra đĩa.

Hàm chỉ kiểm tra định dạng của `expires_at`, không so nó với giờ hiện tại. Kết quả chạy thử:

| Bản ghi | Kết quả |
|---|---|
| Đủ năm trường, `expires_at` là `"2099-01-01T00:00:00+00:00"` | Hợp lệ |
| `expires_at` là `"2000-01-01T00:00:00+00:00"` (đã quá hạn từ lâu) | Vẫn hợp lệ |
| `expires_at` là `"2099-01-01T00:00:00"` (thiếu múi giờ) | `StoreError("Hạn phiên phải có múi giờ")` |
| Thừa một trường | `StoreError("Phiên chứa trường không hợp lệ")` |
| `provider` là một giá trị khác ba giá trị trên | `StoreError("Provider không hợp lệ")` |

Việc phiên còn hạn hay không do máy chủ quyết định. `try_auto_login_from_session()` gửi token cho `DatabaseAuthAdapter.restore()`. Nếu máy chủ trả lỗi `InvalidSession`, hàm `_poll()` của `LoginWindow` gọi `clear()` để xóa tệp phiên.

### Dòng 221–248 — `load()`: đọc, giải mã, kiểm tra

```python
    def load(self):
        """
        Đọc, giải mã và kiểm tra
        """
        # Giữ khóa
        with self._lock:    # ◄ lệnh with lấy khóa khi vào và trả khóa khi ra, kể cả khi ra bằng return hay ngoại lệ
            try:
                # Mở file nhị phân để đọc
                with self.path.open("rb") as stream:
                    blob = stream.read(self.MAX_BYTES + 1)    # ◄ đọc nhiều nhất 65.537 byte: dư một byte để nhận ra tệp vượt giới hạn mà không phải đọc hết tệp
            except FileNotFoundError:
                return None    # ◄ chưa có tệp phiên (chưa từng ghi nhớ, hoặc đã đăng xuất): không phải lỗi
            except OSError as exc:
                raise StoreError("Không đọc được phiên đã lưu") from exc    # ◄ tệp có nhưng không đọc được (thiếu quyền, đang bị khóa...)

            try:
                # Kiểm tra kích thước và đầu nhận diện, nếu đầu nhận diện khác thì hủy
                if len(blob) > self.MAX_BYTES or not blob.startswith(self.MAGIC):    # ◄ quá 64 KiB, hoặc 13 byte đầu không phải dấu nhận diện
                    raise StoreError("Tệp phiên không hợp lệ")

                # Cắt bỏ phần nhận diện và tiến hành giải mã
                plaintext = self.protector.unprotect(blob[len(self.MAGIC):])    # ◄ DPAPI giải mã phần sau dấu nhận diện; sai máy, sai tài khoản hay tệp bị sửa thì ném StoreError
                return self._validate(json.loads(plaintext.decode("utf-8")))    # ◄ byte thành chuỗi, chuỗi JSON thành dict, rồi kiểm tra bằng _validate(); kết quả là dict của phiên

            except StoreError:
                raise    # ◄ lỗi đã đúng kiểu StoreError: ném tiếp nguyên trạng
            except Exception as exc:
                raise StoreError("Không giải mã được phiên; hãy đăng nhập lại") from exc    # ◄ mọi lỗi khác (JSON hỏng, sai bảng mã...) cũng được đổi về StoreError
```

Hàm có đúng ba kiểu kết quả, và nơi gọi chỉ cần phân biệt ba kiểu đó:

| Kết quả của `load()` | Ý nghĩa | `try_auto_login_from_session()` làm gì |
|---|---|---|
| `None` | Chưa có tệp phiên | Không làm gì; người dùng tự đăng nhập |
| Một dict | Đọc và giải mã được | Điền email vào ô nhập, gửi bản ghi cho `adapter.restore` để máy chủ xác thực lại |
| Ném `StoreError` | Tệp hỏng, sai định dạng, hoặc không giải mã được | Báo "Không đọc được phiên đã lưu. Hãy đăng nhập lại." |

Cặp `except StoreError: raise` rồi `except Exception` là cách gom mọi loại lỗi về một kiểu. Nhánh thứ nhất để lỗi đã đúng kiểu đi qua nguyên vẹn. Nhánh thứ hai bọc mọi lỗi còn lại. Nhờ vậy nơi gọi chỉ cần một nhánh `except StoreError`.

`load()` không xóa tệp hỏng. Tệp chỉ được thay ở lần đăng nhập thành công kế tiếp: `_complete_login()` gọi `save()` (ghi đè) hoặc `clear()` (xóa).

### Dòng 250–274 — `save()`: kiểm tra, mã hóa, ghi

```python
    def save(self, record):
        """
        Ghi phiên đăng nhập đã mã hóa
        """
        # Trong suốt quá trình thao tác thì giữ khóa
        with self._lock:
            try:
                # Validation dữ liệu và lấy các trường cần thiết
                validated = self._validate(dict(record))    # ◄ dict(record): làm việc trên bản sao; kiểm tra trước khi mã hóa
                # Chuyển Dictionary thành chuỗi JSON và sau đó lại chuyển tiếp thành bytes UTF-8
                plaintext = json.dumps(validated, ensure_ascii=False).encode("utf-8")    # ◄ ensure_ascii=False: giữ ký tự Unicode nguyên dạng
                # Mã hóa bytes utf-8 thành DPAPI
                ciphertext = self.protector.protect(plaintext)    # ◄ kết quả là khối byte nhị phân của DPAPI
                # Ghép thêm chuỗi nhận diện
                blob = self.MAGIC + ciphertext    # ◄ 13 byte nhận diện đứng trước, khối mã hóa đứng sau
                # Kiểm tra độ dài
                if len(blob) > self.MAX_BYTES:    # ◄ cùng giới hạn với load(): không ghi ra tệp mà chính load() sẽ từ chối
                    raise StoreError("Phiên quá lớn")
                # Ghi file đã mã hóa vào window
                atomic_write(self.path, blob)    # ◄ tạo thư mục nếu thiếu, ghi qua tệp tạm rồi đổi tên

            except StoreError:
                raise
            except Exception as exc:
                raise StoreError("Không lưu được phiên đã mã hóa") from exc    # ◄ ví dụ PermissionError của atomic_write() cũng được đổi về StoreError
```

Nơi gọi là `_complete_login()` của `LoginWindow`: `self.store.save(session.record())`, và chỉ khi người dùng chọn ghi nhớ đăng nhập. Chạy thử với bản ghi mẫu của bộ kiểm thử cho một tệp 417 byte. Tìm chuỗi token trong tệp đó không thấy.

Khi `save()` ném `StoreError`, `_complete_login()` thử `clear()` để không sót lại phiên của tài khoản cũ. Xóa được thì người dùng vẫn vào phần mềm, kèm lời báo rằng lần này không ghi nhớ được.

### Dòng 276–284 — `clear()`: xóa tệp phiên

```python
    def clear(self):
        """
        Xóa file phiên
        """
        with self._lock:
            try:
                self.path.unlink(missing_ok=True)    # ◄ xóa tệp phiên; missing_ok=True: tệp vốn không có thì coi như đã xóa xong
            except OSError as exc:
                raise StoreError("Không xóa được phiên đã lưu") from exc    # ◄ không xóa được (thiếu quyền, tệp đang bị khóa): báo cho nơi gọi
```

Ba nơi gọi: `App.logout` trong `src/main.py` (đăng xuất), `_poll()` của `LoginWindow` (máy chủ báo phiên không còn hợp lệ), và `_complete_login()` (đăng nhập không chọn ghi nhớ). Ở `App.logout`, nếu `clear()` ném `StoreError` thì việc đăng xuất dừng lại kèm một hộp báo lỗi, để tài khoản cũ không tự đăng nhập lại ở lần mở sau.

Xóa tệp trên máy không thu hồi token ở phía máy chủ. Thu hồi là việc riêng của `DatabaseAuthAdapter.revoke()` trong `src/services/auth_adapter.py`, do nơi gọi tự lo.

### Dòng 287–308 — `scrub_legacy_config()`: đọc tệp cấu hình đăng nhập kiểu cũ

```python
def scrub_legacy_config(path):
    """
    Xóa password/raw token cũ; KHÔNG nhập token cũ vào phiên tự đăng nhập.
    Không tạo backup chứa bí mật; không tự ghi đè JSON hỏng.
    Việc xóa local không thu hồi token đã lộ trên server.
    """
    path = Path(path)    # ◄ nhận cả chuỗi lẫn Path
    try:
        # Đọc JSON cũ, giới hạn khoảng một triệu ký tự. Vì mở ở chế độ văn bản, đây là giới hạn ký tự đọc, không phải chính xác một MiB dữ liệu UTF-8
        # "utf-8-sig": tệp được lưu kèm BOM (Notepad đời cũ) vẫn đọc được như UTF-8 thường
        with path.open("r", encoding="utf-8-sig") as stream:    # ◄ mở ở chế độ văn bản; "utf-8-sig" tự bỏ 3 byte BOM ở đầu tệp nếu có
            text = stream.read(1024 * 1024 + 1)    # ◄ đọc nhiều nhất 1.048.577 ký tự: dư một ký tự để nhận ra tệp quá lớn
    # Nếu không có file thì không cần làm gì hết
    except FileNotFoundError:
        return    # ◄ máy cài mới không có tệp cấu hình cũ: không có gì để dọn
    # Tệp không phải UTF-8 (ví dụ lưu dạng UTF-16): báo như cấu hình hỏng để nơi gọi xử lý, không để lỗi lạ làm dừng phần mềm
    except UnicodeDecodeError as exc:    # ◄ lỗi giải mã ký tự; là lớp con của ValueError nên nơi gọi (chỉ bắt OSError, StoreError) sẽ KHÔNG bắt được
        raise StoreError("Cấu hình cũ hỏng: cần xử lý tệp này thủ công") from exc    # ◄ đổi thành StoreError: cửa sổ đăng nhập hiện cảnh báo và chạy tiếp

    # Nếu quá lớn thì lỗi
    if len(text) > 1024 * 1024:
        raise StoreError("Cấu hình cũ quá lớn")    # ◄ tệp lớn bất thường: không xử lý tiếp
```

Các phiên bản cũ của phần mềm từng ghi thông tin đăng nhập vào một tệp JSON trong thư mục cài đặt. Hàm này dọn những gì nhạy cảm còn sót trong tệp đó. `LoginWindow.__init__` gọi nó mỗi lần cửa sổ đăng nhập mở, với đường dẫn `app_file(FILE_PATH["LOGIN_CONFIG"])`, tức tệp `src\config\login_information.json` tính từ thư mục cài đặt.

Docstring nêu bốn nguyên tắc:

- Token cũ bị bỏ đi, không được chuyển sang kho phiên mới.
- Không tạo bản sao lưu của tệp cũ, vì bản sao đó lại chứa mật khẩu.
- Tệp JSON hỏng không bị ghi đè; hàm báo lỗi và để nguyên tệp cho người dùng xử lý.
- Xóa trên máy không thu hồi được token đã lộ ở phía máy chủ.

### Dòng 310–334 — `scrub_legacy_config()`: xóa trường bí mật rồi ghi lại

```python
    # Bắt đầu phân tích
    try:
        config = json.loads(text)    # ◄ chuỗi JSON thành đối tượng Python; JSON hỏng ném json.JSONDecodeError, là một loại ValueError
        # Phải là dict và trường login phải là danh sách
        if not isinstance(config, dict) or not isinstance(config.get("Login", []), list):
            raise ValueError()    # ◄ ném ValueError để rơi vào nhánh except cuối hàm, chung chỗ với lỗi JSON hỏng

        # Biến đánh dấu đã thay đổi dữ liệu
        changed = False
        # Duyệt từng tài khoản
        for account in config.get("Login", []):    # ◄ không có khóa "Login" thì duyệt danh sách rỗng: không làm gì
            if not isinstance(account, dict):
                raise ValueError()

            # Lấy ra 2 key password và session để không còn lưu
            for key in ("password", "session_token"):
                if key in account:
                    account.pop(key)    # ◄ bỏ hẳn trường bí mật khỏi dict; giá trị cũ không được dùng vào việc gì
                    changed = True

        if changed:
            # ◄ chỉ ghi lại khi thật sự có trường bị xóa; các trường khác giữ nguyên; ghi kiểu nguyên tử
            atomic_write(path, json.dumps(config, ensure_ascii=False, indent=2).encode("utf-8"))

    except (ValueError, TypeError) as exc:
        raise StoreError("Cấu hình cũ hỏng: cần xử lý tệp này thủ công") from exc    # ◄ JSON hỏng hoặc sai cấu trúc: không tự sửa, không tự xóa tệp
```

Tệp cũ có dạng một object với khóa `Login` là danh sách các tài khoản, mỗi tài khoản là một object. Hàm bỏ hai khóa `password` và `session_token` khỏi từng tài khoản, giữ nguyên mọi khóa khác.

Kết quả chạy thử với từng kiểu tệp:

| Tệp cấu hình cũ | Kết quả |
|---|---|
| Không có tệp | Trả về ngay, không làm gì |
| JSON đúng, có `password` hoặc `session_token` trong `Login` | Xóa hai trường đó, ghi lại tệp |
| JSON đúng, không có khóa `Login`, hoặc không tài khoản nào có hai trường đó | Tệp giữ nguyên |
| JSON là một danh sách, hoặc JSON hỏng | `StoreError` |
| Tệp UTF-8 có BOM (Notepad có thể lưu kiểu này) | `StoreError`: dòng 296 mở tệp bằng `utf-8`, không bỏ BOM, nên `json.loads()` từ chối |
| Tệp không phải UTF-8 (UTF-16, hoặc bảng mã Windows cũ có chữ có dấu) | `UnicodeDecodeError` thoát thẳng ra khỏi hàm |

Ngoài ra, thiếu quyền đọc hay quyền ghi cho `OSError` (ví dụ `PermissionError`) đi thẳng ra nơi gọi.

Hàng cuối của bảng là chỗ hở. Lỗi giải mã ký tự phát sinh ở dòng 297, bên trong khối `try` thứ nhất, mà khối đó chỉ bắt `FileNotFoundError`. Khối `try` thứ hai (dòng 307–330) có bắt `ValueError`, nhưng lúc đó chưa tới lượt nó. `UnicodeDecodeError` là lớp con của `ValueError`, không phải `OSError` hay `StoreError`.

`LoginWindow.__init__` xử lý ba loại lỗi này như sau:

| Lỗi từ `scrub_legacy_config()` | `LoginWindow.__init__` |
|---|---|
| `StoreError`, `OSError` | Bắt được. Ghi lời cảnh báo, hiện hộp cảnh báo mỗi lần mở cửa sổ đăng nhập, không thử tự đăng nhập, và từ chối khi người dùng chọn ghi nhớ đăng nhập |
| `UnicodeDecodeError` | Không bắt. Lỗi thoát khỏi hàm khởi tạo cửa sổ đăng nhập. Lúc khởi động, cửa sổ này được tạo ngay trong `App.__init__` (khi máy đã có cấu hình CSDL), và `run_app()` cũng không bắt lỗi đó, nên phần mềm không mở được |

Cả hai tình huống chỉ hết khi tệp cấu hình cũ được sửa hoặc xóa bằng tay.

**Tóm tắt luồng chạy**
- Mở phần mềm: `App.__init__` tạo một `SessionStore()`. Không xác định được `%LOCALAPPDATA%` thì kho là `None`.
- Mở cửa sổ đăng nhập: `LoginWindow.__init__` gọi `scrub_legacy_config()` để dọn tệp cấu hình cũ. Không có cảnh báo thì hẹn chạy `try_auto_login_from_session()`.
- Tự đăng nhập: `load()` đọc tệp, kiểm dấu nhận diện, DPAPI giải mã, `_validate()` kiểm tra. Bản ghi được gửi cho máy chủ xác thực lại.
- Đăng nhập thành công có chọn ghi nhớ: `save()` kiểm tra bản ghi, đổi sang JSON, DPAPI mã hóa, ghép dấu nhận diện, rồi `atomic_write()` ghi tệp.
- Đăng nhập không chọn ghi nhớ, máy chủ báo phiên không hợp lệ, hoặc đăng xuất: `clear()` xóa tệp phiên.
- Song song với các việc trên, phần còn lại của dự án dùng hai thành phần hạ tầng: tệp cấu hình JSON được ghi qua `atomic_write()`, chuỗi `dpapi:` đi qua `DPAPIProtector`.

**Lưu ý khi sửa tệp này**
- Đổi `ENTROPY` mặc định, `MAGIC`, hay `APP_NAME_SYSTEM` làm tệp phiên cũ hết đọc được: mọi người dùng phải đăng nhập lại một lần. Đổi `FLAGS` mặc định còn ảnh hưởng tới mọi chuỗi `dpapi:` của `secret_box.py`.
- Tập trường trong `_validate()` phải khớp với `AuthSession.record()` trong `src/services/auth_adapter.py`. Thêm trường ở một bên mà quên bên kia thì `save()` luôn ném "Phiên chứa trường không hợp lệ", và chức năng ghi nhớ đăng nhập ngừng hoạt động.
- `atomic_write()` được nhiều mô-đun gọi (cấu hình CSDL, lịch tác vụ, giao diện, kho khóa). Đổi chữ ký hay cách báo lỗi của nó là đổi hành vi ghi tệp của tất cả.
- Đưa lớp `Blob` ra ngoài hàm `_transform()` sẽ hết phần bộ nhớ không được trả lại đã nêu ở trên. Khi làm vậy, các khai báo `argtypes` phải dùng đúng lớp đó.

---

## `src/utils/device_info.py`

**Vai trò.** Tệp tạo và tách chuỗi mô tả thiết bị ghi ở cột `DeviceInfo` của bảng `dbo.AuthSessions`. Nhờ chuỗi này, quản trị viên nhìn bảng "Phiên đăng nhập" ở trang chủ là biết một tài khoản đang đăng nhập ở máy nào, bằng tài khoản Windows nào.

```text
PHONG-KETOAN-03 | CONGTY\an.nguyen | Windows 11 | DucQuan (local, Remember) | 192.168.1.57
└── tên máy ──┘   └ người dùng ──┘   └ hệ điều ┘   └ ứng dụng (cách đăng     └ địa chỉ IP,
                    Windows            hành         nhập, kiểu phiên) ┘        do MÁY CHỦ CSDL nối thêm
```

| Hàm | Nơi gọi | Chạy lúc nào |
|---|---|---|
| `describe_device()` | `AuthAdapter._remember()` trong `src/services/auth_adapter.py` | Mỗi lần đăng nhập thành công, ngay trước khi cấp phiên |
| `parse_device_info()` | `build_sessions()` trong `src/gui/home_sessions.py`; `new_device_notice()` trong `src/services/app_notices.py` | Mỗi lần trang chủ nạp danh sách phiên; sau mỗi lần đăng nhập, để biết máy này đã từng dùng chưa |
| `machine_name()` | `describe_device()`; `App._add_login_notices()` trong `src/main.py` | Khi ghép chuỗi; khi ghi tên máy vào thông báo "đã cập nhật lên phiên bản mới" |

Bốn phần đầu do máy người dùng tự khai. Chúng giúp quản trị viên nhận ra máy, không phải bằng chứng an ninh: một người cố ý có thể đổi tên máy. Phần địa chỉ IP thì do SQL Server ghi nhận từ chính kết nối (xem `_DEVICE_INFO_WITH_ADDRESS` trong [12a_database_service.md](12a_database_service.md)).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–23 | Định dạng của chuỗi; thư viện chuẩn để hỏi tên máy, người dùng, hệ điều hành |
| Hằng số | 25–33 | Dấu phân cách, giá trị "chạy trên máy chủ", độ dài tối đa của từng phần |
| `DeviceInfo` | 36–49 | Bản ghi năm phần đã tách; `address_text` để hiển thị |
| `_clean()` | 52–56 | Làm sạch một phần trước khi ghép |
| `_machine_name()`, `_windows_user()` | 59–72 | Hỏi Windows tên máy và tên người dùng |
| `machine_name()` | 75–77 | Tên máy đã làm sạch, đúng như được ghi trong chuỗi |
| `describe_device()` | 80–92 | Ghép bốn phần thành chuỗi gửi xuống CSDL |
| `parse_device_info()` | 95–102 | Tách chuỗi đọc từ CSDL; chịu được chuỗi kiểu cũ |

### Dòng 1–23 — Docstring và import

```python
# ◄ docstring của module: định dạng chuỗi và ai tạo phần nào
"""
Mô tả máy đang chạy phần mềm, để ghi vào cột DeviceInfo của phiên đăng nhập (bảng dbo.AuthSessions).

Quản trị viên đọc cột này ở bảng "Phiên đăng nhập" của trang chủ để biết một tài khoản đang đăng nhập ở
máy nào. Chuỗi gồm các phần cách nhau bằng " | ", theo đúng thứ tự:

    <tên máy> | <người dùng Windows> | <hệ điều hành> | <ứng dụng (cách đăng nhập, kiểu phiên)> | <địa chỉ IP>

Bốn phần đầu do describe_device() tạo trên máy người dùng. Phần địa chỉ IP do máy chủ CSDL nối thêm lúc lưu
phiên (create_session_by_email trong services/database_service.py), vì máy chủ thấy địa chỉ thật của kết nối.

Phiên do bản phần mềm cũ tạo chỉ có một phần ("Quan Desktop (local, Remember)"): parse_device_info() trả
phần đó ở trường `app`, các trường còn lại rỗng.
"""
from __future__ import annotations                          # ◄ cho phép viết kiểu dữ liệu dưới dạng ghi chú

import getpass                                              # ◄ `getpass.getuser()`: tên người dùng đang đăng nhập Windows
import os                                                   # ◄ đọc biến môi trường `COMPUTERNAME`, `USERDOMAIN`
import platform                                             # ◄ tên và phiên bản hệ điều hành
import socket                                               # ◄ `socket.gethostname()`: tên máy, dùng khi không có biến môi trường
from dataclasses import dataclass                           # ◄ tạo lớp chỉ chứa dữ liệu

from utils.constants import APP_NAME_SYSTEM                 # ◄ tên nội bộ của phần mềm, ghi vào phần "ứng dụng"
```

### Dòng 25–33 — Hằng số: dấu phân cách và độ dài tối đa

```python
SEPARATOR = " | "                                           # ◄ có khoảng trắng hai bên cho dễ đọc khi xem thẳng trong SSMS
# Giá trị SQL Server trả về khi phần mềm chạy ngay trên máy chủ CSDL (kết nối không qua mạng)
LOCAL_MACHINE_ADDRESS = "<local machine>"                   # ◄ `CONNECTIONPROPERTY('client_net_address')` trả đúng chuỗi này khi kết nối không qua mạng
# Độ dài tối đa của từng phần. Tổng bốn phần + dấu cách phải chừa chỗ cho địa chỉ IP (tối đa 48 ký tự)
# trong cột DeviceInfo NVARCHAR(256).
_MAX_MACHINE = 48                                           # ◄ tên máy NetBIOS dài nhất 15 ký tự; tên DNS có thể dài hơn
_MAX_USER = 64                                              # ◄ đủ cho dạng `MIỀN\người_dùng`
_MAX_SYSTEM = 32
_MAX_APP = 48                                               # ◄ tên phần mềm + cách đăng nhập + kiểu phiên
```

**Phép cộng bảo đảm vừa cột.** Cột `DeviceInfo` là `NVARCHAR(256)`.

| Phần | Tối đa |
|---|---|
| Tên máy + người dùng + hệ điều hành + ứng dụng | 48 + 64 + 32 + 48 = 192 |
| Ba dấu phân cách giữa bốn phần | 3 × 3 = 9 |
| Dấu phân cách và địa chỉ IP do máy chủ nối thêm | 3 + 48 = 51 |
| Tổng | 252 ký tự |

Biểu thức SQL còn bọc `LEFT(..., 256)` làm lớp phòng thứ hai.

### Dòng 36–49 — `DeviceInfo`: năm phần đã tách

```python
@dataclass(frozen=True)                                     # ◄ bất biến; mọi trường mặc định là chuỗi rỗng nên không bao giờ là `None`
class DeviceInfo:
    """Các phần của một chuỗi DeviceInfo đã tách ra; phần không có là chuỗi rỗng."""

    machine: str = ""           # Tên máy tính
    windows_user: str = ""      # Người dùng Windows đang mở phần mềm
    system: str = ""            # Hệ điều hành
    app: str = ""               # Ứng dụng, cách đăng nhập, kiểu phiên
    address: str = ""           # Địa chỉ IP mà máy chủ CSDL nhìn thấy

    @property
    def address_text(self) -> str:
        """Địa chỉ IP để hiển thị cho người dùng (phần mềm chạy ngay trên máy chủ CSDL thì không có IP)."""
        return "Máy chủ CSDL" if self.address == LOCAL_MACHINE_ADDRESS else self.address  # ◄ người đọc thấy "Máy chủ CSDL" thay cho chuỗi kỹ thuật `<local machine>`
```

### Dòng 52–56 — `_clean()`: làm sạch một phần

```python
def _clean(value, maximum: int) -> str:
    """Bỏ ký tự điều khiển và dấu "|" (dấu phân cách), gộp khoảng trắng, cắt bớt cho vừa `maximum` ký tự."""
    text = "".join(" " if (character == "|" or not character.isprintable()) else character  # ◄ dấu `|` và ký tự không in được (xuống dòng, tab, ký tự điều khiển) thành khoảng trắng
                   for character in str(value or ""))       # ◄ `value or ""`: `None` thành chuỗi rỗng
    return " ".join(text.split())[:maximum].rstrip()        # ◄ gộp khoảng trắng liền nhau, cắt cho vừa, bỏ khoảng trắng cuối sau khi cắt
```

Dấu `|` phải bị thay vì nó là dấu phân cách: một tên máy chứa `|` sẽ làm `parse_device_info()` tách sai số phần. Thứ tự "gộp khoảng trắng rồi mới cắt" bảo đảm phần giữ lại chứa nhiều chữ nhất có thể.

### Dòng 59–72 — `_machine_name()` và `_windows_user()`

```python
def _machine_name() -> str:
    return os.environ.get("COMPUTERNAME") or socket.gethostname()  # ◄ Windows luôn đặt `COMPUTERNAME`; `gethostname()` là đường lùi


def _windows_user() -> str:
    try:
        user = getpass.getuser()                            # ◄ đọc các biến môi trường `LOGNAME`, `USER`, `LNAME`, `USERNAME` theo thứ tự
    except (KeyError, OSError, ImportError):                # ◄ không biến nào có giá trị: bỏ qua phần này thay vì làm hỏng việc đăng nhập
        return ""
    domain = os.environ.get("USERDOMAIN", "")               # ◄ tên miền Windows, hoặc tên máy nếu máy không thuộc miền nào
    # Máy trong miền: thêm tên miền để phân biệt hai người trùng tên ở hai miền
    if domain and domain.casefold() != _machine_name().casefold():  # ◄ tài khoản cục bộ: `USERDOMAIN` trùng tên máy, thêm vào chỉ lặp chữ
        return f"{domain}\\{user}"                          # ◄ trong mã nguồn, hai dấu `\\` liền nhau là MỘT dấu gạch chéo ngược
    return user
```

| Máy | `USERDOMAIN` | Kết quả |
|---|---|---|
| Thuộc miền `CONGTY` | `CONGTY` | `CONGTY\an.nguyen` |
| Máy cá nhân tên `LAPTOP-AN` | `LAPTOP-AN` | `an.nguyen` |

### Dòng 75–77 — `machine_name()`: tên máy đúng như trong chuỗi

```python
def machine_name() -> str:
    """Tên máy này, viết đúng như trong chuỗi DeviceInfo (để so với lịch sử đăng nhập, ghi vào thông báo)."""
    return _clean(_machine_name(), _MAX_MACHINE)            # ◄ cùng phép làm sạch và cắt mà `describe_device()` dùng cho phần 1
```

Hàm công khai (không có dấu gạch dưới) vì mô-đun khác cần đúng tên máy đã ghi vào CSDL. Thông báo "Đăng nhập trên thiết bị mới" so tên máy trong lịch sử đăng nhập; nếu một nơi dùng tên thô, nơi kia dùng tên đã cắt 48 ký tự thì hai tên của cùng một máy sẽ khác nhau.

### Dòng 80–92 — `describe_device()`: ghép chuỗi gửi xuống CSDL

```python
def describe_device(provider: str, kind: str) -> str:
    """
    Chuỗi mô tả máy này, chưa có địa chỉ IP.
    - provider: cách đăng nhập ("local", "google"...).
    - kind    : kiểu phiên ("Remember" = có ghi nhớ đăng nhập, "Session" = chỉ trong lần mở này).
    """
    parts = (
        machine_name(),                                     # ◄ phần 1: tên máy (đã làm sạch và cắt cho vừa)
        _clean(_windows_user(), _MAX_USER),                 # ◄ phần 2: người dùng Windows
        _clean(f"{platform.system()} {platform.release()}", _MAX_SYSTEM),  # ◄ phần 3: ví dụ `Windows 11`
        _clean(f"{APP_NAME_SYSTEM} ({provider}, {kind})", _MAX_APP),  # ◄ phần 4: ví dụ `DucQuan (local, Remember)`
    )
    return SEPARATOR.join(parts)                            # ◄ bốn phần luôn có mặt, kể cả khi một phần rỗng
```

Hàm luôn trả đủ bốn phần. Phần rỗng vẫn giữ vị trí (hai dấu phân cách đứng liền nhau), nên `parse_device_info()` không bao giờ đọc lệch cột.

Phần 4 là nơi `login_method()` của `src/gui/home_sessions.py` đọc ra cột "Đăng nhập bằng": `local` thành "Mật khẩu", `Remember` thành "(ghi nhớ)".

### Dòng 95–102 — `parse_device_info()`: tách chuỗi đọc từ CSDL

```python
def parse_device_info(text) -> DeviceInfo:
    """Tách chuỗi DeviceInfo đọc từ CSDL. Chuỗi kiểu cũ (không đủ bốn phần) nằm trọn trong trường `app`."""
    raw = str(text or "").strip()                           # ◄ `None` (cột NULL) thành chuỗi rỗng
    parts = [part.strip() for part in raw.split(SEPARATOR.strip())]  # ◄ tách theo dấu `|` rồi bỏ khoảng trắng hai đầu từng phần
    if len(parts) < 4:
        return DeviceInfo(app=raw)                          # ◄ chuỗi kiểu cũ: giữ nguyên văn trong `app`, các trường khác rỗng
    return DeviceInfo(machine=parts[0], windows_user=parts[1], system=parts[2], app=parts[3],
                      address=parts[4] if len(parts) > 4 else "")  # ◄ phần thứ năm (địa chỉ IP) có thể chưa có
```

| Chuỗi trong CSDL | Kết quả |
|---|---|
| `PC-01 \| an \| Windows 11 \| DucQuan (local, Session) \| 10.0.0.5` | Đủ năm trường |
| `PC-01 \| an \| Windows 11 \| DucQuan (local, Session)` | Bốn trường, `address` rỗng |
| `Remember` (phiên do bản phần mềm cũ tạo) | `app = "Remember"`, bốn trường còn lại rỗng |
| `NULL` | Cả năm trường rỗng |

Trường hợp thứ ba là lý do bảng phiên ở trang chủ hiện "(không rõ)" ở cột "Máy tính" cho các phiên tạo trước khi cập nhật phần mềm.

**Kiểm thử.** Lớp `DeviceInfoTests` trong `tests/test_login_sessions.py`: ghép rồi tách phải ra đúng các phần, dấu `|` trong tên máy bị thay, chuỗi kiểu cũ và giá trị `None` không ném lỗi, tổng độ dài không vượt cột.
