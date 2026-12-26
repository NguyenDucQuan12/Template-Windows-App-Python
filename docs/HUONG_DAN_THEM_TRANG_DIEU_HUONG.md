# Hướng dẫn thêm một trang mới vào thanh điều hướng

Tài liệu dành cho lập trình viên dùng dự án mẫu này. Mỗi chức năng của phần mềm là **một trang**: một nút ở thanh
điều hướng bên trái, bấm vào thì trang hiện ở vùng bên phải. Tài liệu đi qua một ví dụ hoàn chỉnh, trang **"Báo cáo"**,
từ lúc chưa có gì tới lúc có kiểm thử và đóng gói được.

Mã của ví dụ nằm sẵn trong [`docs/vi_du/them_trang/`](vi_du/them_trang/), bạn chép vào dự án là chạy:

| Tệp ví dụ | Chép tới |
|---|---|
| [`report_window.py`](vi_du/them_trang/report_window.py) | `src/gui/report_window.py` |
| `report_light.png`, `report_dark.png` | `assets/images/navigation/` |
| [`test_gui_report.py`](vi_du/them_trang/test_gui_report.py) | `tests/test_gui_report.py` |

## Mục lục

1. [Bố cục cửa sổ chính](#1-bố-cục-cửa-sổ-chính)
2. [Tổng quan: ba bước, không sửa `main.py`](#2-tổng-quan-ba-bước-không-sửa-mainpy)
3. [Bước 1 — Khai báo tên và biểu tượng](#3-bước-1--khai-báo-tên-và-biểu-tượng)
4. [Bước 2 — Viết lớp giao diện của trang](#4-bước-2--viết-lớp-giao-diện-của-trang)
5. [Bước 3 — Thêm `NavItem`](#5-bước-3--thêm-navitem)
6. [Phân quyền: ai thấy trang này](#6-phân-quyền-ai-thấy-trang-này)
7. [Công cụ có sẵn của `BasePage`](#7-công-cụ-có-sẵn-của-basepage)
8. [Dùng dịch vụ chung qua `self.context`](#8-dùng-dịch-vụ-chung-qua-selfcontext)
9. [Trang nặng: nạp khi mở bằng `frame_loader`](#9-trang-nặng-nạp-khi-mở-bằng-frame_loader)
10. [Viết kiểm thử cho trang](#10-viết-kiểm-thử-cho-trang)
11. [Đóng gói và phát hành](#11-đóng-gói-và-phát-hành)
12. [Danh sách kiểm tra và lỗi thường gặp](#12-danh-sách-kiểm-tra-và-lỗi-thường-gặp)

---

## 1. Bố cục cửa sổ chính

![Bố cục cửa sổ chính với năm vùng được đánh số](images/them_trang/bo_cuc_dark.png)

*Hình 1. Năm vùng của cửa sổ chính.*

| Vùng | Là gì | Mã nguồn | Bạn có phải sửa khi thêm trang? |
|---|---|---|---|
| 1 | Các nút điều hướng, mỗi nút một trang | `NavigationBar` trong [`src/gui/navigation.py`](../src/gui/navigation.py) | Không. Nút tự sinh ra từ danh sách `NavItem` |
| 2 | Nút "Đăng xuất" và ô chọn giao diện sáng/tối | cùng tệp | Không |
| 3 | Thanh trên cùng: tên trang đang mở | [`src/gui/top_bar.py`](../src/gui/top_bar.py) | Không. Tên lấy từ `NavItem.name` |
| 4 | Thẻ tài khoản và chuông thông báo | `top_bar.py`, [`notification_bell.py`](../src/gui/notification_bell.py) | Không |
| 5 | **Vùng nội dung: trang của bạn** | một lớp trong `src/gui/` | **Có. Đây là phần bạn viết** |

Vùng 5 là một `CTkFrame` chiếm trọn phần còn lại của cửa sổ. Trang được tạo **lần đầu người dùng bấm vào nút** (không
tạo lúc khởi động), rồi được giữ lại cho tới khi đăng xuất.

---

## 2. Tổng quan: ba bước, không sửa `main.py`

```mermaid
flowchart LR
    I["assets/images/navigation/<br/>report_light.png, report_dark.png"] --> C
    C["Bước 1 · utils/constants.py<br/>REPORT_NAV, hai khóa trong IMAGE"] --> N
    W["Bước 2 · gui/report_window.py<br/>class ReportPage(BasePage)"] --> N
    N["Bước 3 · gui/navigation.py<br/>NavItem trong build_nav_items()"] --> M
    M["main.py (không sửa)<br/>dựng nút, kiểm tra quyền, mở trang"]
```

| Bước | Tệp | Thêm gì |
|---|---|---|
| 1 | [`src/utils/constants.py`](../src/utils/constants.py) + 2 tệp ảnh | Tên hiển thị của trang và đường dẫn hai biểu tượng |
| 2 | `src/gui/<tên>_window.py` (tệp mới) | Lớp giao diện kế thừa `BasePage` |
| 3 | [`src/gui/navigation.py`](../src/gui/navigation.py) | Một `NavItem` trong `build_nav_items()` |

`main.py` đọc danh sách `NavItem` và tự làm phần còn lại. Khi người dùng bấm nút:

```mermaid
sequenceDiagram
    autonumber
    actor U as Người dùng
    participant N as NavigationBar
    participant A as App trong main.py
    participant R as ReportPage

    U->>N: bấm nút "Báo cáo"
    N->>A: show_nav("Báo cáo")
    A->>A: quyền của người dùng có trong required_permissions?
    alt mở lần đầu trong phiên đăng nhập
        A->>R: tạo ReportPage(parent, database_service, app_context)
    end
    A->>A: ẩn trang đang xem, gọi on_hide() của trang đó
    A->>R: đặt vào vùng nội dung, gọi on_show()
    R-->>U: trang hiện ra, thanh trên cùng ghi "Báo cáo"
```

---

## 3. Bước 1 — Khai báo tên và biểu tượng

### 3.1. Hai tệp biểu tượng

Mỗi trang cần hai ảnh PNG nền trong suốt, đặt trong `assets/images/navigation/`:

| Tệp | Dùng khi | Màu nét vẽ |
|---|---|---|
| `report_light.png` | Giao diện **sáng** | Tối (đen) để nổi trên nền sáng |
| `report_dark.png` | Giao diện **tối** | Sáng (trắng) để nổi trên nền tối |

Ảnh có sẵn của mẫu là 256 × 256 điểm ảnh; phần mềm tự thu về 20 × 20 khi hiển thị, nên ảnh vuông từ 64 điểm ảnh trở
lên đều dùng được. Chép hai ảnh mẫu:

```powershell
Copy-Item docs\vi_du\them_trang\report_light.png assets\images\navigation\
Copy-Item docs\vi_du\them_trang\report_dark.png  assets\images\navigation\
```

### 3.2. Khai báo trong `constants.py`

Mở [`src/utils/constants.py`](../src/utils/constants.py), thêm tên trang cạnh các tên có sẵn:

```python
HOME_NAV = "Trang chủ"
CHAT_NAV = "Trò chuyện"
DATABASE_NAV = "Cơ sở dữ liệu"
REPORT_NAV = "Báo cáo"            # <-- thêm dòng này
SCHEDULE_NAV = "Lập lịch"
LOGOUT_NAV = "Đăng xuất"
```

và hai đường dẫn ảnh trong dict `IMAGE`:

```python
IMAGE = {
    ...
    "DATABASE_NAVIGATION_LIGHT_IMG": "assets\\images\\navigation\\database_light.png",
    "DATABASE_NAVIGATION_DARK_IMG": "assets\\images\\navigation\\database_dark.png",
    "REPORT_NAVIGATION_LIGHT_IMG": "assets\\images\\navigation\\report_light.png",     # <-- thêm
    "REPORT_NAVIGATION_DARK_IMG": "assets\\images\\navigation\\report_dark.png",       # <-- thêm
    ...
}
```

Ghi nhớ:

- `REPORT_NAV` vừa là chữ trên nút, vừa là tiêu đề ở thanh trên cùng, vừa là **khóa** của trang trong chương trình.
  Hai trang không được trùng tên.
- Đường dẫn ảnh tính từ gốc dự án. Mọi ảnh phải khai báo trong `IMAGE`: lúc phát hành, phần mềm tự kiểm tra từng
  đường dẫn trong dict này có tồn tại trong bản đóng gói không (mục 11).

---

## 4. Bước 2 — Viết lớp giao diện của trang

Chép tệp mẫu:

```powershell
Copy-Item docs\vi_du\them_trang\report_window.py src\gui\report_window.py
```

Trang "Báo cáo" đếm số tài khoản theo quyền hạn. Nó nhỏ nhưng dùng đủ bốn quy ước mà trang thật nào cũng cần. Dưới
đây là từng phần của [`report_window.py`](vi_du/them_trang/report_window.py).

### 4.1. Khung của lớp

```python
import customtkinter as ctk

from gui.base_page import BasePage
from gui.widgets import create_table, replace_rows


class ReportPage(BasePage):
    """Trang báo cáo: số tài khoản theo quyền hạn."""

    def __init__(self, parent, database_service, app_context=None):
        super().__init__(parent, database_service, app_context=app_context)
        self._loaded = False
```

- **Kế thừa `BasePage`** (bản thân nó là một `CTkFrame`) để có sẵn công cụ chạy nền, hẹn giờ, hộp thoại và dọn dẹp.
- **Chữ ký `__init__` phải đúng ba tham số này.** Chương trình tạo trang bằng
  `ReportPage(parent=..., database_service=..., app_context=...)`. Sau lời gọi `super().__init__()` bạn có
  `self.db` (đối tượng CSDL dùng chung) và `self.context` (các dịch vụ chung, mục 8).
- Import tính từ thư mục `src/`: viết `from gui.base_page import ...`, không viết `from src.gui...`.

### 4.2. Dựng giao diện

```python
        # Trang chiếm trọn vùng bên phải: cột 0 giãn ngang, hàng 1 (bảng) giãn dọc
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Hàng 0: tiêu đề, dòng trạng thái và nút tải lại
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))
        ctk.CTkLabel(toolbar, text="Số tài khoản theo quyền hạn",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
        self.reload_button = ctk.CTkButton(toolbar, text="Tải lại", width=100, command=self.reload)
        self.reload_button.pack(side="right")
        self.status_label = ctk.CTkLabel(toolbar, text="", text_color=("gray40", "gray65"))
        self.status_label.pack(side="right", padx=12)

        # Hàng 1: bảng kết quả
        table_frame = ctk.CTkFrame(self)
        table_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(0, weight=1)
        self.tree, scrollbar = create_table(table_frame, [
            ("role", "Quyền hạn", 260, "w"),
            ("total", "Số tài khoản", 160, "e"),
            ("active", "Đang hoạt động", 160, "e"),
        ])
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)
```

- Màu viết thành **cặp `(sáng, tối)`** như `("gray40", "gray65")`: CustomTkinter tự chọn theo giao diện đang dùng, nên
  trang đúng màu ở cả hai chế độ mà không cần mã riêng.
- **Bảng** tạo bằng `create_table(khung_cha, cột)`; mỗi cột là `(khóa, tiêu đề, độ rộng, căn lề)` với căn lề `"w"`
  (trái), `"center"` hoặc `"e"` (phải). Hàm trả về bảng và thanh cuộn; bạn tự đặt chúng vào lưới. Bảng tự đổi màu theo
  giao diện và tự co giãn theo tỉ lệ màn hình.
- Chưa có lệnh nào truy vấn CSDL ở đây. Hàm khởi tạo chỉ dựng giao diện, nên bấm nút là trang hiện ra ngay.

### 4.3. Tải dữ liệu ở luồng nền

```python
    def on_show(self) -> None:
        """Mỗi lần người dùng mở trang: lần đầu thì tải dữ liệu, các lần sau giữ nguyên bảng."""
        if not self._loaded:
            self.reload()

    def reload(self) -> None:
        """Tải lại dữ liệu. Truy vấn chạy ở luồng nền nên cửa sổ không bị đứng."""
        self.reload_button.configure(state="disabled")
        self.status_label.configure(text="Đang tải...")
        self.run_async(
            self.db.get_information_all_user,       # chạy trong luồng nền
            on_success=self._show_result,           # ba hàm dưới chạy trên luồng giao diện
            on_error=self._show_failure,
            on_done=lambda: self.reload_button.configure(state="normal"),
        )
```

Đây là quy ước quan trọng nhất của mẫu:

> **Việc chậm (truy vấn CSDL, gọi mạng, đọc tệp lớn) chạy ở luồng nền bằng `self.run_async()`. Mọi thao tác với
> widget chạy trên luồng giao diện.**

Gọi thẳng `self.db.get_information_all_user()` trong hàm xử lý nút bấm thì cửa sổ đứng im cho tới khi CSDL trả lời;
mạng chậm là người dùng thấy "Not Responding". Với `run_async`:

| Tham số | Chạy ở đâu | Khi nào |
|---|---|---|
| hàm đầu tiên (và các tham số theo sau) | Luồng nền | Ngay |
| `on_success(kết_quả)` | Luồng giao diện | Hàm chạy xong không lỗi |
| `on_error(lỗi)` | Luồng giao diện | Hàm ném lỗi. Không truyền thì hiện hộp thoại lỗi mặc định |
| `on_done()` | Luồng giao diện | Luôn chạy sau cùng, dù thành công hay lỗi. Chỗ đúng để mở lại nút |

Thêm `loading=True` nếu muốn che trang bằng màn hình chờ trong lúc tải. Nếu người dùng đăng xuất trước khi có kết
quả, các hàm `on_...` bị bỏ qua, nên bạn không phải lo chuyện chạm vào widget đã hủy.

`on_show()` được chương trình gọi **mỗi lần** trang được đưa ra hiển thị. Cờ `_loaded` làm trang chỉ tự tải ở lần đầu;
các lần sau người dùng chủ động bấm "Tải lại".

### 4.4. Nhận kết quả

```python
    def _show_result(self, result: dict) -> None:
        """Nhận dict chuẩn của services.database_service ({'success', 'message', 'data', ...})."""
        if not result.get("success"):
            self.status_label.configure(text="")
            self.show_error("Báo cáo", result.get("message") or "Không tải được dữ liệu.")
            return
        rows = count_by_role(result.get("data") or [])
        replace_rows(self.tree, rows)
        self._loaded = True
        self.status_label.configure(text=f"{sum(row[1] for row in rows)} tài khoản")

    def _show_failure(self, error: BaseException) -> None:
        """Lỗi ngoài dự kiến ở luồng nền (đã được ghi nhật ký kèm traceback)."""
        logger.error("Không tải được báo cáo: %s", type(error).__name__)
        self.status_label.configure(text="")
        self.show_error("Báo cáo", "Không tải được dữ liệu. Hãy thử lại sau.")
```

- Mọi hàm của `MyDatabase` trả về **một dict cùng dạng**:
  `{'success', 'code', 'message', 'data', 'columns', 'records', 'result_sets'}`. Lỗi nghiệp vụ và lỗi kết nối
  **không ném ngoại lệ** mà trả `success=False` kèm `message` tiếng Việt đã sẵn sàng để hiển thị. Vì vậy luôn kiểm
  tra `success` trước.
- `data` là danh sách tuple theo thứ tự cột; `records` là cùng dữ liệu ở dạng danh sách dict theo tên cột.
- `replace_rows(bảng, dòng)` xóa bảng rồi đổ dữ liệu mới.
- Hộp thoại dùng `self.show_error(...)` / `show_info` / `show_warning` thay cho `tkinter.messagebox`: hộp thoại gắn
  đúng cửa sổ chính và bị bỏ qua nếu trang đã đóng.
- Thông báo cho người dùng là câu tiếng Việt chung. Chi tiết kỹ thuật chỉ ghi vào log, và chỉ ghi **tên loại lỗi**:
  nội dung lỗi của trình điều khiển CSDL có thể chứa câu lệnh SQL hoặc dữ liệu cá nhân.

### 4.5. Tách phần tính toán khỏi giao diện

```python
def count_by_role(rows):
    """Đếm tài khoản theo quyền hạn. Trả về danh sách (quyền, tổng số, số đang hoạt động), xếp theo tên quyền."""
    total, active = Counter(), Counter()
    for _user_id, _name, _email, is_active, _activated_at, role, *_rest in rows:
        role = role or NO_ROLE_TEXT
        total[role] += 1
        if is_active:
            active[role] += 1
    return [(role, total[role], active[role]) for role in sorted(total)]
```

Hàm này không đụng tới widget nào, nên kiểm thử được như một hàm thường (mục 10). Nên viết mọi phép tính của trang
theo cách này.

---

## 5. Bước 3 — Thêm `NavItem`

Mở [`src/gui/navigation.py`](../src/gui/navigation.py). Thêm hai dòng import:

```python
from gui.report_window import ReportPage           # cạnh các dòng import trang khác
from utils.constants import (
    ...
    REPORT_NAV,                                    # thêm vào danh sách import từ constants
    ...
)
```

rồi thêm một `NavItem` vào danh sách trong `build_nav_items()`. **Thứ tự trong danh sách là thứ tự nút trên màn hình**;
ở đây trang được đặt giữa "Cơ sở dữ liệu" và "Lập lịch":

```python
        NavItem(
            name=REPORT_NAV,
            icon_light="REPORT_NAVIGATION_LIGHT_IMG",       # tên KHÓA trong IMAGE, không phải đường dẫn
            icon_dark="REPORT_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"]),
            frame_class=ReportPage,
        ),
```

| Trường | Ý nghĩa |
|---|---|
| `name` | Tên trang (hằng số ở bước 1) |
| `icon_light`, `icon_dark` | Tên hai khóa trong `IMAGE` |
| `required_permissions` | Những quyền được thấy và mở trang (mục 6) |
| `frame_class` | Lớp giao diện. Để `None` nếu chưa viết: trang hiện dòng "đang được phát triển" |
| `frame_loader` | Dùng thay `frame_class` cho trang nặng (mục 9) |

Chạy phần mềm (`python src/main.py`) và đăng nhập bằng tài khoản Admin:

![Trang Báo cáo hoàn chỉnh, giao diện tối](images/them_trang/them_trang_sau_dark.png)

*Hình 2. Trang "Báo cáo" sau ba bước. Nút mới nằm giữa "Cơ sở dữ liệu" và "Lập lịch"; thanh trên cùng tự ghi tên trang.*

![Trang Báo cáo, giao diện sáng](images/them_trang/them_trang_sau_light.png)

*Hình 3. Cùng trang đó ở giao diện sáng. Biểu tượng và màu chữ tự đổi, không cần mã riêng.*

**Muốn thấy nút trước khi viết trang?** Làm bước 1 và bước 3 trước, để `frame_class=None` (và chưa thêm dòng import
`ReportPage`). Chương trình hiện một trang giữ chỗ:

![Trang giữ chỗ khi chưa có lớp giao diện](images/them_trang/them_trang_tam_dark.png)

*Hình 4. `frame_class=None`: nút và tiêu đề đã có, nội dung là dòng "Báo cáo đang được phát triển…".*

---

## 6. Phân quyền: ai thấy trang này

Mẫu có ba quyền, khai báo trong `PERMISSION` của `constants.py`: `Admin`, `User`, `Guest`. `required_permissions`
liệt kê những quyền được dùng trang:

```python
required_permissions=(PERMISSION["ADMIN"],)                                          # chỉ Admin
required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"])                       # Admin và User
required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"], PERMISSION["GUEST"])  # mọi người
```

Một quyền duy nhất vẫn phải có dấu phẩy cuối `(PERMISSION["ADMIN"],)`; thiếu dấu phẩy thì Python hiểu đó là một
chuỗi chứ không phải tuple.

![Tài khoản quyền User: chỉ thấy các trang được phép](images/them_trang/them_trang_quyen_user_dark.png)

*Hình 5. Đăng nhập bằng tài khoản quyền User: "Trang chủ" và "Lập lịch" (chỉ dành cho Admin) không hiện; "Báo cáo" vẫn có.*

Chương trình làm ba việc với danh sách này:

1. **Ẩn nút** của trang người dùng không có quyền.
2. **Kiểm tra lại khi mở trang** (`show_nav()`), phòng trường hợp trang được mở bằng mã chứ không qua nút.
3. Sau khi đăng nhập, **mở trang đầu tiên trong danh sách mà người dùng có quyền**. Với hình 5, người dùng quyền User
   vào thẳng "Trò chuyện".

> **Ẩn nút không phải là bảo mật dữ liệu.** Đây chỉ là lớp giao diện. Tài khoản SQL của phần mềm gọi được mọi thủ tục
> đã được cấp quyền, bất kể người đang đăng nhập có quyền gì; các thủ tục `usp_User_*` có sẵn của mẫu cũng không tự
> kiểm tra người gọi. Với dữ liệu nhạy cảm của nghiệp vụ mới, hãy để thủ tục nhận mã của người thực hiện và tự kiểm
> tra quyền, đồng thời giữ kín mật khẩu kết nối. Xem
> [HUONG_DAN_CO_SO_DU_LIEU.md, mục 7](HUONG_DAN_CO_SO_DU_LIEU.md#7-phân-quyền-sql).

Cần phân quyền chi tiết hơn bên trong một trang (ví dụ User chỉ xem, Admin được sửa) thì đọc quyền hiện tại:

```python
if self.context is not None and self.context.permission == PERMISSION["ADMIN"]:
    self.delete_button.pack(side="right")
```

---

## 7. Công cụ có sẵn của `BasePage`

| Công cụ | Dùng để |
|---|---|
| `self.db` | Đối tượng `MyDatabase` dùng chung. **Không tự tạo thêm** đối tượng CSDL khác trong trang |
| `self.context` | Các dịch vụ chung (mục 8). Là `None` khi trang được dựng riêng trong kiểm thử |
| `self.run_async(hàm, *tham_số, on_success=, on_error=, on_done=, loading=False)` | Chạy việc chậm ở luồng nền (mục 4.3) |
| `self.ui(hàm, *tham_số)` | Từ luồng nền, nhờ luồng giao diện chạy một hàm (ví dụ cập nhật thanh tiến độ giữa chừng) |
| `self.later(ms, hàm, *tham_số)` | Hẹn giờ chạy một lần. Tự hủy khi trang đóng. Dùng thay `self.after()` |
| `self.debounce(khóa, ms, hàm, *tham_số)` | Gom sự kiện dồn dập (gõ phím trong ô tìm kiếm): chỉ chạy sau khi ngừng `ms` mili giây |
| `self.show_info / show_warning / show_error(tiêu_đề, nội_dung)` | Hộp thoại thông báo |
| `self.ask_yes_no / ask_ok_cancel(tiêu_đề, nội_dung)` | Hộp thoại hỏi, trả về `True` / `False` |
| `self.show_loading()` / `self.hide_loading()` | Màn hình chờ che trang (thường dùng `loading=True` của `run_async` là đủ) |
| `self.is_alive` | Trang còn dùng được không (chưa bị đóng) |

Ba hàm vòng đời để ghi đè khi cần:

| Hàm | Được gọi khi | Thường dùng để |
|---|---|---|
| `on_show()` | Mỗi lần trang được đưa ra hiển thị | Tải dữ liệu lần đầu, làm mới số liệu |
| `on_hide()` | Người dùng chuyển sang trang khác | Tạm dừng việc tự làm mới |
| `cleanup()` | Đăng xuất hoặc thoát, trước khi trang bị hủy | Đóng kết nối, dừng luồng riêng. **Phải gọi `super().cleanup()`** |

Ví dụ ô tìm kiếm lọc bảng mà không truy vấn theo từng phím gõ:

```python
self.search_entry.bind("<KeyRelease>", lambda _event: self.debounce("search", 300, self.reload))
```

Ba điều **không làm** trong một trang:

- Không gọi `configure()`, `messagebox`, `after()` từ luồng nền. Từ luồng nền chỉ dùng `self.ui(...)`.
- Không dùng `grid_remove()` để ẩn widget của CustomTkinter (nó tự hiện lại khi cửa sổ sang màn hình có tỉ lệ khác).
  Dùng `hide_grid_widget()` / `show_grid_widget()` trong `gui/dpi.py`, hoặc `grid_forget()`.
- Không viết thẳng mật khẩu, địa chỉ máy chủ vào mã. Xem [HUONG_DAN_KHOA_BI_MAT.md](HUONG_DAN_KHOA_BI_MAT.md).

---

## 8. Dùng dịch vụ chung qua `self.context`

Trang khai báo tham số `app_context` thì nhận được `self.context`
([`src/core/context.py`](../src/core/context.py)):

| Thuộc tính | Là gì |
|---|---|
| `self.context.notifications` | Kho thông báo của chuông ở thanh trên cùng |
| `self.context.user_email`, `self.context.permission` | Email và quyền của người đang đăng nhập |
| `self.context.session` | Phiên đăng nhập hiện tại (hoặc `None`) |
| `self.context.scheduler` | Bộ lập lịch: chạy việc hằng ngày, hằng tuần, theo chu kỳ |
| `self.context.task_manager` | Đăng ký tác vụ để Admin bật/tắt ở trang "Lập lịch" |
| `self.context.database` | Cùng đối tượng với `self.db` |

**Báo cho người dùng qua chuông** khi một việc chạy nền kết thúc (người dùng có thể đã chuyển sang trang khác):

```python
def export_report(self):
    self.run_async(self._write_report_file, on_success=self._on_exported)

def _on_exported(self, path):
    self.context.notifications.add("Xuất báo cáo xong", f"Tệp nằm ở {path}", severity="success")
```

Chi tiết về chuông: [HUONG_DAN_THONG_BAO.md](HUONG_DAN_THONG_BAO.md).

**Chạy một việc hằng ngày** khi trang được tạo:

```python
self.context.scheduler.add_daily_job(self.export_report, hour=7, minute=30, job_id="report.daily_export")
```

Việc đăng ký kiểu này chỉ tồn tại sau khi người dùng đã mở trang ít nhất một lần trong phiên. Việc phải chạy dù không
ai mở trang (và để Admin tự đổi giờ) thì khai báo thành tác vụ trong `src/schedule_work/builtin_tasks.py`.

---

## 9. Trang nặng: nạp khi mở bằng `frame_loader`

`from gui.report_window import ReportPage` ở đầu `navigation.py` làm tệp của trang, cùng mọi thư viện nó import, được
nạp **lúc khởi động phần mềm**. Trang dùng thư viện lớn (matplotlib, pandas, openpyxl...) sẽ làm phần mềm mở chậm
với cả những người không bao giờ vào trang đó. Khi ấy thay `frame_class` bằng `frame_loader`:

```python
def _load_report_page():
    """Chỉ import khi người dùng mở trang lần đầu."""
    from gui.report_window import ReportPage  # pylint: disable=import-outside-toplevel
    return ReportPage


        NavItem(
            name=REPORT_NAV,
            icon_light="REPORT_NAVIGATION_LIGHT_IMG",
            icon_dark="REPORT_NAVIGATION_DARK_IMG",
            required_permissions=(PERMISSION["ADMIN"], PERMISSION["USER"]),
            frame_loader=_load_report_page,         # thay cho frame_class=ReportPage
        ),
```

và **bỏ** dòng `from gui.report_window import ReportPage` ở đầu tệp. Trang "Trò chuyện" của mẫu dùng cách này (xem
`_load_chat_page()` trong `navigation.py`).

---

## 10. Viết kiểm thử cho trang

Chép tệp kiểm thử mẫu rồi chạy:

```powershell
Copy-Item docs\vi_du\them_trang\test_gui_report.py tests\test_gui_report.py
python -m unittest tests.test_gui_report -v
```

Kiểm thử không cần SQL Server và không cần đăng nhập: trang được dựng trên một cửa sổ ẩn với **CSDL giả lập**.

```python
from tests.test_gui_smoke import FakeDatabase, GuiTestCase     # nhập dòng này TRƯỚC các import từ src

from gui.report_window import NO_ROLE_TEXT, ReportPage, count_by_role


class ReportPageTests(GuiTestCase):
    def make_page(self, database):
        page = ReportPage(self.root, database)
        page.pack(fill="both", expand=True)
        self.addCleanup(page.destroy)
        # Không bật hộp thoại thật trong lúc kiểm thử: ghi lại để kiểm tra
        self.dialogs = []
        page.show_error = lambda title, message: self.dialogs.append((title, message))
        return page

    def rows(self, page):
        return [page.tree.item(item, "values") for item in page.tree.get_children()]

    def test_first_show_loads_the_table_in_the_background(self):
        database = FakeDatabase()
        page = self.make_page(database)
        page.on_show()
        self.assertEqual(str(page.reload_button.cget("state")), "disabled", "đang tải thì khóa nút")
        self.assertTrue(self.pump(lambda: len(self.rows(page)) == 2))
        self.assertEqual(self.rows(page), [("Admin", "1", "1"), ("User", "1", "0")])
        self.assert_no_tk_errors()
```

| Công cụ của `GuiTestCase` | Tác dụng |
|---|---|
| `self.root` | Cửa sổ gốc dùng chung cho mọi kiểm thử giao diện |
| `self.pump(điều_kiện, timeout)` | Cho vòng lặp giao diện chạy tới khi điều kiện đúng; trả `False` nếu hết giờ. Dùng để chờ kết quả từ luồng nền |
| `self.settle(giây)` | Cho giao diện chạy thêm một lúc (để chắc **không** có gì xảy ra) |
| `self.assert_no_tk_errors()` | Không có lỗi nào bị Tkinter nuốt trong lúc chạy. Gọi ở cuối mỗi kiểm thử |
| `FakeDatabase()` | CSDL giả lập: trả dữ liệu mẫu, ghi lại tên hàm đã được gọi vào `database.calls` |

Ba loại kiểm thử nên có cho một trang:

1. **Phần tính toán** (`count_by_role`): lớp `unittest.TestCase` thường, không cần cửa sổ, chạy trong vài mili giây.
2. **Đường đi thuận lợi**: mở trang, chờ dữ liệu, so nội dung bảng và trạng thái các nút.
3. **Đường lỗi**: CSDL trả `success=False` thì người dùng thấy đúng câu thông báo và nút được mở lại.

Tên tệp phải bắt đầu bằng `test_` và **có chữ `gui`**: bộ kiểm tra của mẫu dựa vào tên để xếp tệp vào nhóm cần màn
hình. Chạy toàn bộ trước khi coi là xong:

```powershell
python .claude\skills\python-windows-app-template\scripts\run_checks.py
```

**Trang mới còn được mở thử trong kịch bản chạy cả phần mềm.** Ca
[`tests/test_app_smoke.py`](../tests/test_app_smoke.py) (kịch bản nằm ở
[`tests/app_smoke_harness.py`](../tests/app_smoke_harness.py)) đăng nhập bằng từng quyền rồi mở **mọi trang** khai báo
trong `build_nav_items()`, kể cả trang bạn vừa thêm; bạn không phải sửa kịch bản. Chỉ cần nhớ một điều: nếu trang gọi
một hàm **mới** của `MyDatabase` ngay khi mở, hãy thêm hàm cùng tên vào lớp `FakeDatabase` ở đầu
`tests/app_smoke_harness.py`, trả về dict cùng cấu trúc với hàm thật. Thiếu nó, lớp giả lập ném `AttributeError`, lỗi
được ghi vào log, và kịch bản coi mọi dòng log mức lỗi là thất bại.

Ghi chú: [`tests/test_gui_doc_examples.py`](../tests/test_gui_doc_examples.py) chạy chính các tệp trong
`docs/vi_du/them_trang/`, để ví dụ của tài liệu này luôn chạy được với mã nguồn hiện tại. Khi bạn đã chép ví dụ vào
`src/gui/report_window.py`, tệp đó tự bỏ qua và nhường cho kiểm thử của riêng bạn.

---

## 11. Đóng gói và phát hành

| Việc | Cần làm gì |
|---|---|
| Ảnh đặt trong `assets/images/` | Không cần làm gì: cả thư mục đã nằm trong cấu hình đóng gói (`assets/pyinstaller/exe_config.json`) |
| Tệp tài nguyên ở thư mục khác (mẫu Excel, tệp âm thanh...) | Khai báo đường dẫn trong `constants.py` **và** thêm một mục `datas` vào `exe_config.json` |
| Thư viện mới trang dùng | Thêm vào `requirements.txt`. Thư viện nạp động mà PyInstaller không tự thấy thì thêm vào `hiddenimports` |

Trước khi phát hành, công cụ phát hành chạy bản exe vừa đóng gói với cờ `--update-self-test`. Bước này **không mở
giao diện**; nó kiểm tra:

- mọi đường dẫn trong `IMAGE` đều có trong bản đóng gói;
- mọi `frame_loader` đều import được (tức là thư viện của trang nặng đã được đóng gói đủ).

Thiếu thứ gì thì việc phát hành dừng lại, bản lỗi không tới máy người dùng. Updater chạy lại đúng bước này trên máy
người dùng sau khi thay tệp; không đạt thì tự trả về bản cũ. Tự chạy thử:

```powershell
.\output\TenApp.exe --update-self-test
echo $LASTEXITCODE      # 0 = đạt, 1 = thiếu tài nguyên hoặc không nạp được trang
```

Chi tiết: [HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md](HUONG_DAN_PHAT_HANH_VA_CAI_DAT.md).

---

## 12. Danh sách kiểm tra và lỗi thường gặp

**Trước khi coi là xong:**

- [ ] Hai ảnh `*_light.png`, `*_dark.png` nằm trong `assets/images/navigation/`.
- [ ] `constants.py` có `XXX_NAV` và hai khóa `XXX_NAVIGATION_LIGHT_IMG` / `..._DARK_IMG` trong `IMAGE`.
- [ ] Lớp trang kế thừa `BasePage`, chữ ký `__init__(self, parent, database_service, app_context=None)`.
- [ ] Không có truy vấn CSDL hay lời gọi mạng nào chạy trực tiếp trên luồng giao diện.
- [ ] `NavItem` đã thêm vào `build_nav_items()` với đúng `required_permissions`.
- [ ] Đã thử ở cả giao diện sáng và tối, và với một tài khoản không có quyền.
- [ ] Có kiểm thử `tests/test_gui_<tên>.py`; `run_checks.py` báo ĐẠT.

**Lỗi thường gặp:**

| Hiện tượng | Nguyên nhân | Cách sửa |
|---|---|---|
| Phần mềm không khởi động, báo `KeyError: 'REPORT_NAVIGATION_LIGHT_IMG'` | `icon_light` / `icon_dark` ghi sai tên khóa, hoặc chưa thêm khóa vào `IMAGE` | So lại tên khóa giữa `NavItem` và `IMAGE` |
| Nút hiện nhưng không có biểu tượng | Sai đường dẫn ảnh hoặc ảnh hỏng. Log có dòng "Không nạp được ảnh ..." | Sửa đường dẫn trong `IMAGE` |
| Không thấy nút sau khi đăng nhập | Quyền của tài khoản không nằm trong `required_permissions` | Thêm quyền, hoặc đăng nhập bằng tài khoản khác |
| Bấm nút thì hiện hộp thoại "Không mở được trang ..." | Hàm `__init__` của trang ném lỗi. Trang đang xem được giữ nguyên | Xem log: có traceback đầy đủ ngay dưới dòng "Không tạo được trang ..." |
| Log ghi `TypeError: ... got an unexpected keyword argument 'database_service'` | Chữ ký `__init__` của trang không đúng | Dùng đúng `(self, parent, database_service, app_context=None)` |
| `self.context` là `None` | `__init__` không khai báo `app_context`, hoặc không chuyển nó cho `super().__init__()` | Thêm tham số và viết `super().__init__(parent, database_service, app_context=app_context)` |
| Cửa sổ đứng im khi tải dữ liệu | Truy vấn chạy trên luồng giao diện | Chuyển vào `self.run_async(...)` |
| Lỗi `RuntimeError: main thread is not in main loop` hoặc phần mềm tự thoát ngẫu nhiên | Chạm vào widget từ luồng nền | Trong luồng nền chỉ gọi `self.ui(...)`; cập nhật widget trong `on_success` |
| Hai nút cùng tên, một nút không mở được | Hai `NavItem` trùng `name` | Mỗi trang một hằng số `..._NAV` khác nhau |
| Dữ liệu cũ khi quay lại trang | `on_show()` chỉ tải lần đầu (cờ `_loaded`) | Bỏ cờ nếu muốn tải lại mỗi lần mở, hoặc để người dùng bấm "Tải lại" |
| Chạy mã nguồn được, bản exe báo lỗi khi mở trang | Thiếu tài nguyên hoặc thư viện trong bản đóng gói | Chạy `--update-self-test` (mục 11) |

**Đi tiếp:**

- Trang có nhiều mục con (thanh chọn bên trái, mỗi mục một khung): xem cách làm của trang "Cơ sở dữ liệu" trong
  `src/gui/database_window.py` và thư mục `src/gui/backup_page/`.
- Trang cần bảng và stored procedure mới: [HUONG_DAN_CO_SO_DU_LIEU.md](HUONG_DAN_CO_SO_DU_LIEU.md).
- Giải thích từng dòng mã: `BasePage` và các công cụ bảng ở
  [giai_thich_ma_nguon/04_gui_ha_tang.md](giai_thich_ma_nguon/04_gui_ha_tang.md); thanh điều hướng ở
  [giai_thich_ma_nguon/06c_gui_dieu_huong_thong_bao.md](giai_thich_ma_nguon/06c_gui_dieu_huong_thong_bao.md).
