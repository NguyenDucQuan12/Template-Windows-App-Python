# Trang chủ: quản lý tài khoản và phiên đăng nhập (src/gui/home_window.py, src/gui/home_sessions.py)

Tài liệu này giải thích từng dòng của trang chủ — trang mà một tài khoản quyền Admin thấy đầu tiên sau khi đăng nhập. Trang liệt kê mọi tài khoản đăng nhập phần mềm, cho tìm kiếm, lọc, sắp xếp, xuất danh sách ra tệp CSV và thực hiện các thao tác quản trị: tạo, kích hoạt, khóa, đổi quyền, đổi mật khẩu, đăng xuất mọi thiết bị, liên kết Google, xóa. Nửa dưới của trang là khung "Phiên đăng nhập" (tệp thứ hai): tài khoản nào đang đăng nhập ở máy nào, lịch sử đăng nhập, và nút đăng xuất từng thiết bị có tác dụng trong vài giây. Mọi truy vấn CSDL chạy ở luồng nền nhờ các công cụ của lớp cha `BasePage`, nên cửa sổ không bị đứng trong lúc chờ SQL Server trả lời.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/home_window.py`](../../src/gui/home_window.py) | 1421 | Trang chủ `HomePage`, ô số liệu `StatTile`, hộp thoại `CreateAccountDialog` và các hàm xử lý dữ liệu tài khoản (đổi giờ, bỏ dấu tiếng Việt, đếm số liệu, ghi CSV) |
| [`src/gui/home_sessions.py`](../../src/gui/home_sessions.py) | 552 | Khung "Phiên đăng nhập" `SessionsPanel` đặt trong trang chủ, bản ghi `LoginSession` và các hàm đổi dữ liệu phiên thành chữ (cách đăng nhập, trạng thái, "3 giờ trước") |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

### Kiến thức nền cần nắm trước khi đọc

**1. Công cụ thừa hưởng từ `BasePage`.** `HomePage` kế thừa `BasePage` (`src/gui/base_page.py`, giải thích từng dòng trong [04_gui_ha_tang.md](04_gui_ha_tang.md)). Tệp này gọi lại các công cụ sau mà không định nghĩa chúng:

| Gọi trong tệp này | Ý nghĩa ngắn gọn |
|---|---|
| `self.db` | Đối tượng `MyDatabase` dùng chung (`src/services/database_service.py`, xem [12a_database_service.md](12a_database_service.md)). Mọi hàm của nó đều CHẶN (gọi qua mạng tới SQL Server) nên chỉ được gọi trong luồng nền |
| `self.context` | `AppContext` (`src/core/context.py`, xem [02_core.md](02_core.md)); trang chỉ dùng `user_email` để biết ai đang đăng nhập. Là `None` khi chạy thử riêng tệp này |
| `self.run_async(func, ..., on_success, on_error, on_done, loading, name)` | Chạy `func` ở luồng nền; ba hàm `on_...` chạy trên luồng giao diện; `loading=True` tự bật và tắt màn hình chờ |
| `self.ui(func, ...)` | Chuyển một lời gọi từ luồng bất kỳ về luồng giao diện; bị bỏ qua nếu trang đã hủy |
| `self.debounce(key, ms, func)`, `self.cancel_debounce(key)` | Gộp các lời gọi dồn dập: chỉ chạy `func` khi đã yên `ms` mili giây |
| `self.show_info()`, `show_warning()`, `show_error()`, `ask_ok_cancel()`, `ask_yes_no()` | Hộp thoại gắn với cửa sổ chính; tự bỏ qua (hoặc trả `False`) khi trang đã hủy |
| `self.is_alive`, `self._dialog_parent()` | Trang còn dùng được không; cửa sổ làm "cha" cho hộp thoại |

Quy tắc xuyên suốt: chỉ **luồng giao diện** (luồng chạy `mainloop`) được đụng vào widget; việc chậm (SQL, mạng) phải chạy ở **luồng nền** và tuyệt đối không đụng widget ở đó.

**2. Dữ liệu đi qua trang thế nào.**

```text
SQL Server ──usp_User_List──► MyDatabase.get_information_all_user()         (luồng nền)
                                   │  dict {"success", "message", "data", "records", ...}
                                   ▼
                 process_data_all_user() ──► build_accounts()               (luồng giao diện)
                                   │
     self._all_accounts = toàn bộ tài khoản, mỗi phần tử là một SelectedAccount (chưa lọc)
                                   │  visible_accounts(): lọc theo ô tìm kiếm + hai ô lọc, rồi sắp xếp
                                   ▼
     bảng Treeview  +  self._accounts = {mã dòng của bảng → SelectedAccount}
                                   │  người dùng bấm một dòng
                                   ▼
     self._selected = tài khoản đang chọn ──► khung chi tiết + bảy nút thao tác
```

Trang không bao giờ đọc ngược dữ liệu từ các ô của bảng. Bảng chỉ để nhìn; dữ liệu thật nằm trong ba biến `_all_accounts`, `_accounts`, `_selected`.

**3. Ba trạng thái của một tài khoản.** CSDL chỉ có hai cột liên quan (`IsActivate`, `ActivatedAt` của bảng `dbo.Users`); trang suy ra ba trạng thái hiển thị:

| `IsActivate` | `ActivatedAt` | Chữ ở cột "Trạng thái" | Ý nghĩa |
|---|---|---|---|
| 1 | có giá trị | Đã kích hoạt | Được phép đăng nhập |
| 0 | `NULL` | Chờ kích hoạt | Vừa đăng ký, chưa từng được kích hoạt |
| 0 | có giá trị | Đã khóa | Từng được kích hoạt, sau đó bị khóa (procedure khóa giữ nguyên `ActivatedAt`) |

**4. Giờ trong CSDL là giờ UTC.** Các procedure ghi thời gian bằng `SYSUTCDATETIME()`. Trang đổi sang giờ của máy trước khi hiển thị, sắp xếp và xuất CSV (hàm `to_local()`); riêng dòng "cập nhật lúc ..." phía trên bảng là giờ máy lúc nạp xong.

---

## `src/gui/home_window.py`

**Vai trò.** Tệp định nghĩa trang `HomePage` — mục "Trang chủ" trên thanh điều hướng, chỉ quyền Admin mới mở được (khai báo `required_permissions=(PERMISSION["ADMIN"],)` trong `build_nav_items()` của `src/gui/navigation.py`, xem [06c_gui_dieu_huong_thong_bao.md](06c_gui_dieu_huong_thong_bao.md)). Nơi tạo trang là `create_page()` (`src/gui/navigation.py`), do `App._ensure_frame()` trong `src/main.py` gọi khi người dùng mở mục này lần đầu; sau đó `App.show_nav()` gọi `on_show()` mỗi lần trang được đưa ra, và `App._clear_session_frames()` gọi `cleanup()` rồi `destroy()` khi đăng xuất hoặc thoát (xem [05_main.md](05_main.md)). Tệp dựa vào: `BasePage` cho luồng nền, hẹn giờ và hộp thoại; `MyDatabase` cho mọi thao tác CSDL; `create_table()` (`src/gui/widgets.py`) và `scaled()` (`src/gui/theme.py`) cho bảng; `GoogleAuthService` (`src/auth/google_auth.py`, xem [15b_tac_vu_va_oauth.md](15b_tac_vu_va_oauth.md)) cho việc liên kết Google; `resource_path()` (`src/utils/resource.py`) để tìm tệp icon và tệp cấu hình Google; các hằng số trong `src/utils/constants.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, `logger` | 1–67 | Mô tả bố cục trang; nạp thư viện và các module của dự án |
| Hằng số cấp module | 69–106 | Câu thông báo liên kết Google, chữ trạng thái, độ rộng cột, màu, mẫu email |
| `_column_layout()` | 109–111 | Tra (độ rộng, căn lề) của một cột |
| `SelectedAccount` | 114–145 | Bản ghi bất biến của một tài khoản; tự suy ra `active`, `status_text` |
| `to_local()`, `format_moment()` | 148–170 | Đổi giờ UTC sang giờ máy; định dạng `dd/mm/yyyy HH:MM` |
| `fold_text()` | 173–177 | Chữ thường, bỏ dấu tiếng Việt — phục vụ tìm kiếm và sắp xếp |
| `build_accounts()` | 180–209 | Đổi dict kết quả của `MyDatabase` thành danh sách `SelectedAccount` |
| `summarize()`, `csv_safe()` | 212–229 | Đếm số liệu cho năm ô; chống công thức độc hại trong CSV |
| `StatTile` | 232–270 | Một ô số liệu bấm được |
| `CreateAccountDialog` | 273–390 | Hộp thoại "Tạo tài khoản": biểu mẫu, kiểm tra, trạng thái bận, đóng an toàn |
| `HomePage.__init__` | 393–437 | Khai báo trạng thái của trang và dựng năm vùng giao diện |
| `on_show()`, `on_hide()` | 442–451 | Tự nạp danh sách khi trang được mở lần đầu; bật và tắt việc tự nạp lại của khung phiên đăng nhập |
| `create_summary_tiles()`, `create_toolbar()` | 456–511 | Hàng ô số liệu; ô tìm kiếm, hai ô lọc, ba nút |
| `create_treeview_account_login_frame()`, `create_treeview_table()`, `_fit_columns()` | 513–595 | Khung bảng, bảng `Treeview`, chia bề ngang cho các cột |
| `create_setting_account_login_frame()` | 597–670 | Khung bên phải: chi tiết tài khoản và các nút thao tác |
| `_action_buttons()` … `_show_account_details()` | 675–758 | Theo dõi dòng đang chọn, bật/tắt nút, điền khung chi tiết, nhận biết "chính mình" |
| `get_info_all_user()` … `process_data_all_user()` | 763–825 | Nạp danh sách ở luồng nền, xử lý kết quả và lỗi |
| `set_filters()` … `_update_summary()` | 830–939 | Tìm kiếm, lọc, sắp xếp, vẽ lại bảng, dòng trạng thái |
| `export_accounts()` | 944–978 | Xuất các dòng đang hiển thị ra CSV |
| `open_create_account_dialog()` … `_close_create_dialog()` | 983–1063 | Mở hộp thoại, tạo tài khoản ở luồng nền, báo kết quả |
| `_run_account_action()`, `_block_self_action()`, `_relogin_note()` | 1068–1115 | Khuôn chung cho mọi thao tác với tài khoản; chốt tự bảo vệ; câu báo trước khi thao tác lên chính mình |
| `activate_account_user()` … `change_password_user()` | 1117–1265 | Sáu nút: kích hoạt, khóa, xóa, đổi quyền, đăng xuất mọi thiết bị, đổi mật khẩu |
| `_get_google_service()` … `_show_database_result()` | 1270–1398 | Liên kết tài khoản Google với tài khoản đang chọn |
| `cleanup()` | 1403–1407 | Dọn dẹp khi đăng xuất/thoát |
| Khối `if __name__ == "__main__":` | 1410–1421 | Chạy thử riêng trang này |

### Dòng 1–29 — Docstring đầu tệp: bố cục và chức năng của trang

```python
# ◄ docstring của module: bản vẽ bố cục, danh sách chức năng và hai quy ước (SQL chạy ở luồng nền, giờ CSDL là UTC)
"""
Trang chủ: quản lý tài khoản đăng nhập phần mềm (dành cho Admin).

Bố cục của trang (từ trên xuống):

    ┌───────────────┬───────────────┬───────────────┬───────────────┬───────────────┐
    │ Tổng tài khoản│ Đang hoạt động│ Chờ kích hoạt │ Đã khóa       │ Quản trị viên │   5 ô số liệu
    ├───────────────┴───────────────┴───────────────┴───────────────┴───────────────┤   (bấm để lọc bảng)
    │ [Tìm theo tên/email…] [Trạng thái ▾] [Quyền ▾]   Làm mới  Xuất CSV  + Tạo tài khoản │
    ├──────────────────────────────────────────────────┬────────────────────────────┤
    │ Bảng tài khoản (bấm tiêu đề cột để sắp xếp)      │ Tài khoản đang chọn        │
    │                                                  │ chi tiết + các nút thao tác│
    ├──────────────────────────────────────────────────┤                            │
    │ Phiên đăng nhập: ai đang đăng nhập ở máy nào,    │                            │
    │ lịch sử đăng nhập, đăng xuất từng thiết bị       │                            │
    └──────────────────────────────────────────────────┴────────────────────────────┘

Các chức năng:
- Tự nạp danh sách khi mở trang lần đầu; nút "Làm mới" nạp lại.
- Tìm kiếm không phân biệt hoa/thường và dấu tiếng Việt; lọc theo trạng thái, theo quyền.
- Tạo tài khoản, kích hoạt / khóa, đổi quyền, đổi mật khẩu, đăng xuất mọi thiết bị, liên kết Google, xóa.
- Xuất danh sách đang hiển thị ra tệp CSV (mở được bằng Excel).
- Khung "Phiên đăng nhập" (gui/home_sessions.py): tài khoản nào đang đăng nhập ở máy nào, lịch sử đăng nhập,
  đăng xuất từng thiết bị; phần mềm đang mở ở máy bị đăng xuất tự quay về màn hình đăng nhập sau vài giây.
- Chặn thao tác tự khóa / tự xóa / tự hạ quyền chính tài khoản đang đăng nhập (tránh mất quyền quản trị).

Mọi truy vấn CSDL chạy ở luồng nền qua self.run_async (xem gui/base_page.py); giao diện không bị đơ.
Thời gian trong CSDL là giờ UTC, trang đổi sang giờ của máy trước khi hiển thị.
"""
```

Hình vẽ khớp với lưới (grid) dựng trong `HomePage.__init__`: hàng 0 là ô số liệu, hàng 1 là thanh công cụ, hàng 2 gồm bảng (cột 0) và khung thao tác (cột 1), hàng 3 là khung phiên đăng nhập (cột 0). Khung thao tác trải qua cả hàng 2 và hàng 3.

### Dòng 30–67 — Import thư viện, module của dự án và tạo `logger`

```python
import csv                                                # ◄ ghi tệp CSV đúng chuẩn (tự bọc dấu nháy khi ô có dấu phẩy, xuống dòng)
import logging                                            # ◄ ghi nhật ký hoạt động của trang
import re                                                 # ◄ biểu thức chính quy, dùng cho mẫu kiểm tra email
import unicodedata                                        # ◄ tách chữ có dấu thành chữ gốc + dấu, để tìm kiếm không phân biệt dấu
import uuid                                               # ◄ sinh mã ngẫu nhiên cho mỗi lần liên kết Google
from dataclasses import dataclass                         # ◄ decorator tự sinh `__init__`, `__eq__`... cho lớp chỉ chứa dữ liệu
from datetime import date, datetime, timezone             # ◄ kiểu ngày giờ và múi giờ UTC
from tkinter import TclError, filedialog                  # ◄ `TclError`: lỗi khi đụng vào widget đã hủy; `filedialog`: hộp thoại "Lưu thành..."
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple  # ◄ chú thích kiểu, giúp IDE gợi ý; không ảnh hưởng lúc chạy

import customtkinter                                      # ◄ thư viện giao diện: các widget bo góc, có chế độ sáng/tối

# ◄ bốn dòng đang tắt: thêm `src` vào đường tìm module, chỉ cần khi chạy thẳng tệp này mà Python không thấy `gui`, `services`...
# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
# import os,sys
# PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(PROJECT_DIR)

from auth.google_auth import GoogleAuthService            # ◄ chạy đăng nhập Google (OAuth) trong một luồng riêng
from gui.app_toplevel import AppToplevel                  # ◄ lớp cha của hộp thoại "Tạo tài khoản": cửa sổ phụ hiện một lần, đúng icon
from gui.base_page import BasePage                        # ◄ lớp cha của mọi trang: luồng nền, hẹn giờ, hộp thoại
from gui.home_sessions import SessionsPanel               # ◄ khung "Phiên đăng nhập" ở nửa dưới của trang (tệp thứ hai của tài liệu này)
from gui.theme import MISSING_VALUE_FOREGROUND, scaled    # ◄ màu chữ cho dòng cần chú ý; hàm nhân kích thước theo tỉ lệ màn hình
from gui.widgets import create_table                      # ◄ tạo bảng `Treeview` kèm thanh cuộn
from services import app_notices                          # ◄ các thông báo do phần mềm tự tạo; ở đây dùng `resolve_new_account()` sau khi kích hoạt
from services.database_service import MyDatabase          # ◄ lớp truy cập SQL Server
# ◄ các hằng số dùng chung cho toàn phần mềm
from utils.constants import (
    ACCOUNT_DISPLAY_TABLE_COLUMN_LIST,                    # ◄ các cột được HIỂN THỊ của bảng và thứ tự của chúng
    ACCOUNT_TABLE_COLUMN_LIST,                            # ◄ mọi cột có trong bảng, kể cả hai cột ẩn (ID, phiên bản xác thực)
    COLOR,                                                # ◄ bảng màu, ở đây dùng màu nút cảnh báo và nút nguy hiểm
    GOOGLE_CLIENT_SECRET_FILE,                            # ◄ đường dẫn tương đối tới tệp cấu hình OAuth của Google
    GOOGLE_OAUTH_SCOPES,                                  # ◄ các quyền xin Google: định danh, email, hồ sơ
    LIST_PERMISSION,                                      # ◄ danh sách quyền: Admin, User, Guest
    PERMISSION,                                           # ◄ từ điển tên quyền, để không gõ tay chuỗi "Admin" nhiều nơi
    SESSION_CHECK_SECONDS,                                # ◄ chu kỳ (giây) phần mềm đang mở hỏi lại CSDL "phiên của tôi còn dùng được không"
)
from utils.resource import resource_path                  # ◄ đổi đường dẫn tương đối thành tuyệt đối, đúng cả khi đã đóng gói exe

logger = logging.getLogger(__name__)                      # ◄ nhật ký mang tên module này, tiện lọc trong tệp log
```

`GoogleAuthService` và `MyDatabase` được import ngay đầu tệp nhưng chưa làm gì. Kết nối SQL chỉ mở khi gọi hàm, dịch vụ Google chỉ tạo khi người dùng bấm "Liên kết Google".

### Dòng 69–83 — Câu thông báo liên kết Google và chữ trạng thái

```python
# Thông báo tương ứng với mã kết quả của procedure liên kết tài khoản (usp_User_LinkExternal)
# ◄ khóa là mã do procedure trả về, giá trị là câu tiếng Việt cho người dùng; được tra ở `_show_database_result()`
_LINK_RESULT_MESSAGES = {
    "EXTERNAL_ACCOUNT_IN_USE": "Tài khoản Google này đã liên kết với một tài khoản nội bộ khác.",  # ◄ tài khoản Google này đã thuộc về một người khác trong hệ thống
    # ◄ tài khoản nội bộ đã gắn sẵn một Google khác
    "PROVIDER_ALREADY_LINKED": "Tài khoản nội bộ của bạn đã liên kết với một tài khoản Google khác.",
    "USER_NOT_FOUND": "Tài khoản nội bộ không còn tồn tại. Hãy đăng nhập lại.",  # ◄ tài khoản nội bộ bị xóa trong lúc đang thao tác
    "USER_INACTIVE": "Tài khoản nội bộ chưa được kích hoạt hoặc đã bị khóa.",  # ◄ tài khoản nội bộ đang bị khóa hoặc chờ kích hoạt
}

# Chữ ở cột "Trạng thái"
STATUS_ACTIVE = "Đã kích hoạt"                            # ◄ được phép đăng nhập
STATUS_PENDING = "Chờ kích hoạt"        # Vừa đăng ký, chờ quản trị viên kích hoạt  # ◄ chưa từng được kích hoạt (`ActivatedAt` là `NULL`)
STATUS_LOCKED = "Đã khóa"               # Từng được kích hoạt, sau đó bị khóa  # ◄ đã có ngày kích hoạt nhưng hiện không được phép đăng nhập
# Lựa chọn "không lọc" của hai ô lọc
ALL_STATUSES = "Tất cả trạng thái"                        # ◄ lựa chọn đầu tiên của ô lọc trạng thái
ALL_ROLES = "Tất cả quyền"                                # ◄ lựa chọn đầu tiên của ô lọc quyền
```

Các chuỗi `STATUS_*` vừa là chữ hiển thị vừa là giá trị đem so sánh khi lọc (`_matches()`) và khi đếm (`summarize()`). Vì vậy phải dùng hằng số, không gõ lại chuỗi ở chỗ khác.

### Dòng 85–106 — Độ rộng cột, màu và mẫu email

```python
# Độ rộng VỪA ĐỦ để đọc trọn nội dung và tiêu đề kèm mũi tên sắp xếp (ở tỉ lệ 100%), cùng căn lề
# từng cột của bảng; cột không có ở đây dùng (100, "center")
# ◄ khóa phải trùng tên cột trong `ACCOUNT_TABLE_COLUMN_LIST`; giá trị là (độ rộng ở tỉ lệ 100%, căn lề)
_COLUMN_LAYOUT: Dict[str, Tuple[int, str]] = {
    "ID": (70, "center"),                                 # ◄ cột ẩn
    "Người dùng": (140, "w"),                             # ◄ "w" (west) = căn trái, hợp với chữ dài ngắn khác nhau
    "Tài khoản": (195, "w"),                              # ◄ rộng nhất vì chứa email
    "Trạng thái": (105, "center"),                        # ◄ căn giữa cho các cột có nội dung ngắn, đều nhau
    "Ngày kích hoạt": (120, "center"),                    # ◄ đủ cho `dd/mm/yyyy HH:MM`
    "Quyền hạn": (90, "center"),                          # ◄ quyền Admin/User/Guest
    "Phiên bản xác thực": (80, "center"),                 # ◄ cột ẩn
    "Đăng nhập gần nhất": (150, "center"),                # ◄ tiêu đề dài và còn phải chừa chỗ cho mũi tên sắp xếp
}
# Cột phụ: cửa sổ hẹp, không đủ chỗ cho mọi cột thì các cột này được ẩn trước (theo thứ tự khai báo).
# Thông tin của cột ẩn vẫn xem được ở khung "Tài khoản đang chọn".
_OPTIONAL_COLUMNS = ("Ngày kích hoạt",)                   # ◄ tuple một phần tử nên phải có dấu phẩy ở cuối

# Màu trạng thái (kèm chữ, không dùng màu một mình): tốt / cần chú ý / nghiêm trọng
TILE_GOOD_COLOR = "#0aac23"                               # ◄ xanh lá: đang hoạt động
TILE_WARNING_COLOR = "#fbb315"                            # ◄ vàng: chờ kích hoạt
TILE_CRITICAL_COLOR = "#dc3c3d"                           # ◄ đỏ: đã khóa
SECONDARY_TEXT = ("#5f5f5f", "#a3a3a3")                   # ◄ chữ phụ màu xám; cặp giá trị (chế độ sáng, chế độ tối) của CustomTkinter
# ◄ có đúng một `@`, trước và sau đều có chữ, tên miền có ít nhất một dấu chấm, không có khoảng trắng
EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
```

Mẫu email chỉ bắt lỗi gõ nhầm rõ ràng như `an@congty` hay `an congty.com`. Nó không chứng minh hộp thư có thật.

### Dòng 109–111 — `_column_layout()`: tra độ rộng và căn lề

```python
def _column_layout(name: str) -> Tuple[int, str]:         # ◄ nhận tên cột, trả cặp (độ rộng, căn lề)
    """(độ rộng ở tỉ lệ 100%, căn lề) của cột `name`."""
    return _COLUMN_LAYOUT.get(name, (100, "center"))      # ◄ cột mới chưa khai báo vẫn có giá trị mặc định, không gây `KeyError`
```

### Dòng 114–145 — `SelectedAccount`: bản ghi của một tài khoản

```python
@dataclass(frozen=True)                                   # ◄ `frozen=True`: tạo xong thì không sửa được, nên luồng nền đọc an toàn
class SelectedAccount:
    """
    Một tài khoản trong bảng (cũng là tài khoản đang được chọn).
    Được "chụp" lại tại thời điểm bấm nút nên luồng nền không phải đọc trạng thái giao diện.
    """
    # ◄ bảy trường đầu là các cột bắt buộc, lấy từ `data` của kết quả truy vấn
    user_id: str                                          # ◄ khóa chính trong bảng `dbo.Users`
    username: str                                         # ◄ tên hiển thị
    email: str                                            # ◄ email, cũng là tên đăng nhập
    is_active: Any                                        # ◄ cột `IsActivate`: có thể là `True`/`False` hoặc 1/0 tùy driver
    activated_at: Any                                     # ◄ lần đầu được kích hoạt (UTC; procedure giữ nguyên giá trị cũ khi kích hoạt lại), `None` nếu chưa bao giờ
    role: str                                             # ◄ Admin / User / Guest
    auth_version: Any                                     # ◄ số phiên bản xác thực; tăng lên thì mọi phiên đăng nhập cũ mất hiệu lực
    # Thông tin thêm lấy từ `records` của usp_User_List; None nếu nguồn dữ liệu không trả về
    full_name: Optional[str] = None                       # ◄ từ đây là trường có giá trị mặc định, nên phải đứng sau các trường bắt buộc
    phone_number: Optional[str] = None                    # ◄ số điện thoại trong hồ sơ
    created_at: Any = None                                # ◄ lúc tạo tài khoản (UTC)
    last_login_at: Any = None                             # ◄ lần đăng nhập gần nhất (UTC)
    has_local_password: Optional[bool] = None             # ◄ ba trạng thái: có / không có / không biết (`None`)
    has_details: bool = False           # True: các trường "thông tin thêm" ở trên là dữ liệu thật  # ◄ phân biệt "chưa đăng nhập bao giờ" với "nguồn dữ liệu không cho biết"

    @property                                             # ◄ cho phép gọi `account.active` như một thuộc tính, không cần dấu ngoặc
    def active(self) -> bool:
        """Tài khoản đang được phép đăng nhập."""
        return self.is_active in (True, 1)                # ◄ chấp nhận cả `True` lẫn số 1; giá trị khác, kể cả `None`, coi là không hoạt động

    @property                                             # ◄ tính lại mỗi lần đọc, nên không bao giờ lệch với `is_active`
    def status_text(self) -> str:
        """Chữ hiển thị ở cột "Trạng thái"."""
        if self.active:                                   # ◄ đang hoạt động thì không cần xét ngày kích hoạt
            return STATUS_ACTIVE
        return STATUS_LOCKED if self.activated_at is not None else STATUS_PENDING  # ◄ bị tắt: từng kích hoạt thì là "Đã khóa", chưa từng thì là "Chờ kích hoạt"
```

**Vì sao "chụp" lại tài khoản.** Người dùng có thể bấm sang dòng khác trong lúc SQL đang chạy. Mỗi thao tác giữ biến `account` riêng nên vẫn tác động đúng tài khoản đã xác nhận, không phụ thuộc `self._selected` lúc đó.

### Dòng 148–177 — `to_local()`, `format_moment()`, `fold_text()`: đổi giờ, định dạng, bỏ dấu

```python
def to_local(value: Any) -> Any:                          # ◄ dùng khi hiển thị, sắp xếp và xuất CSV
    """Thời gian trong CSDL là giờ UTC (không kèm múi giờ) -> đổi sang giờ của máy này."""
    if isinstance(value, datetime):                       # ◄ chỉ xử lý ngày giờ; kiểu khác đi thẳng xuống `return value`
        # ◄ driver trả ngày giờ không kèm múi giờ: gắn nhãn UTC; giá trị đã có múi giờ thì giữ nguyên
        moment = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        try:
            # ◄ đổi sang múi giờ của máy rồi bỏ nhãn, để mọi giá trị so sánh được với nhau
            return moment.astimezone().replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):      # ◄ ba kiểu lỗi mà `astimezone()` có thể ném với ngày quá xa
            # Windows không đổi được múi giờ cho ngày trước 1970 hoặc quá xa (OSError 22). Giữ nguyên giờ UTC
            # thay vì để một dòng dữ liệu lạ làm việc vẽ cả bảng dừng giữa chừng.
            return moment.replace(tzinfo=None)            # ◄ vẫn bỏ nhãn múi giờ để so sánh được với các dòng khác
    return value                                          # ◄ `None`, `date`, chuỗi... trả lại y nguyên


def format_moment(value: Any) -> str:                     # ◄ dùng cho ô trong bảng, khung chi tiết và CSV
    """Ngày giờ dạng 05/01/2026 15:30 (đã đổi sang giờ của máy); None -> chuỗi rỗng."""
    if value is None:                                     # ◄ cột trống trong CSDL
        return ""                                         # ◄ chuỗi rỗng để nơi gọi dùng được `or "chưa đăng nhập"`
    value = to_local(value)                               # ◄ đổi giờ trước khi định dạng
    if isinstance(value, datetime):                       # ◄ phải xét `datetime` trước, vì `datetime` là lớp con của `date`
        return value.strftime("%d/%m/%Y %H:%M")           # ◄ ngày/tháng/năm giờ:phút theo thói quen Việt Nam
    if isinstance(value, date):                           # ◄ chỉ có ngày, không có giờ
        return value.strftime("%d/%m/%Y")                 # ◄ không thêm "00:00" giả
    return str(value)                                     # ◄ kiểu lạ: hiển thị nguyên dạng thay vì báo lỗi


def fold_text(value: Any) -> str:                         # ◄ áp dụng cho cả từ khóa lẫn dữ liệu, nên hai bên so được với nhau
    """Chữ thường, bỏ dấu tiếng Việt: "Nguyễn Đức" -> "nguyen duc". Dùng để tìm kiếm và sắp xếp."""
    # ◄ `casefold()` đưa về chữ thường; chuẩn NFD tách "ễ" thành "e" + dấu mũ + dấu ngã
    text = unicodedata.normalize("NFD", str(value or "").casefold())
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")  # ◄ loại "Mn" là các dấu đứng riêng: bỏ chúng, giữ chữ gốc
    return text.replace("đ", "d")                         # ◄ "đ" là một chữ cái riêng, NFD không tách được nên phải thay bằng tay
```

Ví dụ trên máy đặt giờ Việt Nam (UTC+7): CSDL lưu `2026-01-05 08:30`, `format_moment()` trả `05/01/2026 15:30`. Còn `fold_text("Nguyễn Đức")` trả `nguyen duc`.

Với một ngày bất thường như `1900-01-01 00:00` (thường do nhập liệu hoặc chuyển dữ liệu cũ), `to_local()` trả nguyên `1900-01-01 00:00`: giờ hiển thị là giờ UTC, lệch vài tiếng, nhưng cả danh sách vẫn hiện được.

### Dòng 180–209 — `build_accounts()`: từ kết quả truy vấn thành danh sách tài khoản

```python
def build_accounts(result: Dict[str, Any]) -> List[SelectedAccount]:  # ◄ `process_data_all_user()` gọi trên luồng giao diện; hàm chỉ tính toán, không đụng widget
    """
    Đổi kết quả của MyDatabase.get_information_all_user() thành danh sách tài khoản.
    - data   : các dòng (UserId, UserName, Email, IsActivate, ActivatedAt, Privilege, AuthVersion)
    - records: các dòng đầy đủ dạng dict (có thêm LastLoginAt, CreatedAt, FullName...), có thể rỗng.
    """
    details = {}                                          # ◄ tra cứu nhanh: mã tài khoản -> dòng đầy đủ
    for record in result.get("records") or []:            # ◄ `or []`: chịu được khi thiếu khóa hoặc giá trị là `None`
        if isinstance(record, dict) and record.get("UserId") is not None:  # ◄ bỏ qua phần tử sai dạng thay vì làm hỏng cả danh sách
            details[str(record["UserId"])] = record       # ◄ khóa đổi về chuỗi để khớp dù hai nguồn trả kiểu khác nhau

    accounts: List[SelectedAccount] = []                  # ◄ danh sách kết quả, giữ nguyên thứ tự CSDL trả về
    for row in result.get("data") or []:                  # ◄ mỗi dòng là bảy giá trị theo thứ tự ghi trong docstring
        values = tuple(row)                               # ◄ dòng của pyodbc hay list đều đổi về tuple
        if len(values) < 7:                               # ◄ thiếu cột thì các chỉ số bên dưới sẽ lỗi
            logger.warning("Bỏ qua dòng tài khoản thiếu cột: nhận %d cột", len(values))  # ◄ chỉ ghi số cột, không ghi dữ liệu cá nhân vào log
            continue                                      # ◄ các dòng còn lại vẫn được hiển thị
        extra = details.get(str(values[0]))               # ◄ phần thông tin thêm của đúng tài khoản này, hoặc `None`
        accounts.append(SelectedAccount(                  # ◄ tạo bản ghi bất biến
            user_id=values[0], username=values[1], email=values[2], is_active=values[3],  # ◄ bốn cột đầu
            activated_at=values[4], role=values[5], auth_version=values[6],  # ◄ ba cột còn lại
            full_name=extra.get("FullName") if extra else None,  # ◄ không có phần thêm thì để `None`
            phone_number=extra.get("PhoneNumber") if extra else None,  # ◄ số điện thoại từ hồ sơ
            created_at=extra.get("CreatedAt") if extra else None,  # ◄ ngày tạo tài khoản
            last_login_at=extra.get("LastLoginAt") if extra else None,  # ◄ lần đăng nhập gần nhất
            # ◄ có giá trị thì đổi 0/1 thành `bool`; không có thông tin thì giữ `None`, không đoán là "không có mật khẩu"
            has_local_password=(bool(extra["HasLocalPassword"])
                                if extra and extra.get("HasLocalPassword") is not None else None),
            has_details=extra is not None,                # ◄ đánh dấu các trường thêm là dữ liệu thật
        ))
    return accounts                                       # ◄ trả về cả danh sách, chưa lọc
```

`get_information_all_user()` gọi `usp_User_List` theo từng trang 200 dòng, rồi trả hai dạng của cùng dữ liệu: `data` (tuple bảy cột cố định) và `records` (dict đủ cột). Hàm này ghép hai dạng lại theo `UserId`.

### Dòng 212–229 — `summarize()` và `csv_safe()`

```python
def summarize(accounts: Sequence[SelectedAccount]) -> Dict[str, int]:  # ◄ tính từ danh sách CHƯA lọc, nên số liệu không đổi khi người dùng tìm kiếm
    """Số liệu cho các ô ở đầu trang."""
    return {                                              # ◄ các khóa phải trùng mã ô trong `create_summary_tiles()`
        "total": len(accounts),                           # ◄ ô "Tổng tài khoản"
        "active": sum(1 for account in accounts if account.active),  # ◄ cộng 1 cho mỗi tài khoản thỏa điều kiện, không cần tạo danh sách phụ
        "pending": sum(1 for account in accounts if account.status_text == STATUS_PENDING),  # ◄ chờ kích hoạt
        "locked": sum(1 for account in accounts if account.status_text == STATUS_LOCKED),  # ◄ đã khóa
        "admins": sum(1 for account in accounts if account.role == PERMISSION["ADMIN"]),  # ◄ đếm cả quản trị viên đang bị khóa
    }


def csv_safe(value: Any) -> str:                          # ◄ mọi ô dữ liệu của tệp CSV đều đi qua đây
    """
    Giá trị ghi vào CSV. Ô bắt đầu bằng = + - @ bị Excel hiểu là CÔNG THỨC (tên người dùng do chính họ
    đặt lúc đăng ký), nên thêm dấu nháy đơn phía trước để Excel coi là chữ.
    """
    text = "" if value is None else str(value)            # ◄ `None` thành ô trống, không ghi chữ "None"
    # ◄ `text[:1]` an toàn với chuỗi rỗng; tab và xuống dòng ở đầu cũng có thể dẫn tới công thức
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text
```

**An toàn.** Người dùng tự đặt tên khi đăng ký, chẳng hạn `=HYPERLINK(...)`. Nếu ghi thẳng, máy của quản trị viên sẽ chạy công thức đó khi mở tệp. Sau `csv_safe()`, ô bắt đầu bằng `'=` nên Excel chỉ coi là chữ. Đổi lại, số điện thoại dạng `+84...` nếu sau này được xuất cũng sẽ có dấu nháy ở đầu.

### Dòng 232–270 — `StatTile`: một ô số liệu bấm được

```python
class StatTile(customtkinter.CTkFrame):                   # ◄ kế thừa khung của CustomTkinter, nên đặt vào lưới như một widget thường
    """Một ô số liệu: nhãn nhỏ ở trên, con số lớn ở dưới. Bấm vào ô để lọc bảng theo số liệu đó."""

    def __init__(self, master, label: str, *, dot_color: Optional[str] = None,  # ◄ dấu `*`: các tham số sau nó phải gọi kèm tên
                 command: Optional[Callable[[], None]] = None):  # ◄ hàm chạy khi bấm vào ô; `None` = ô chỉ để xem
        # Nền của ô lấy theo màu "khung nằm trên khung" của bộ giao diện, giống khung bảng bên dưới
        super().__init__(master, corner_radius=10,        # ◄ khởi tạo phần khung, góc bo 10
                         fg_color=customtkinter.ThemeManager.theme["CTkFrame"]["top_fg_color"])  # ◄ lấy màu từ bộ giao diện đang dùng, tự đúng ở cả sáng và tối
        self._command = command                           # ◄ giữ lại để `_on_click()` gọi
        self.grid_columnconfigure(1, weight=1)            # ◄ cột 1 (nhãn chữ) nhận phần bề ngang còn dư
        column = 0                                        # ◄ vị trí cột của nhãn khi không có chấm màu
        widgets: List[Any] = [self]                       # ◄ gom mọi thành phần của ô để gắn sự kiện bấm chuột
        if dot_color:                                     # ◄ chỉ ba ô trạng thái có chấm màu
            # Chấm màu đi kèm NHÃN CHỮ: trạng thái không bao giờ chỉ thể hiện bằng màu
            dot = customtkinter.CTkLabel(self, text="●", text_color=dot_color, width=12,  # ◄ chấm tròn là một ký tự chữ, không cần ảnh
                                         font=customtkinter.CTkFont(size=11))  # ◄ cỡ nhỏ hơn nhãn một chút
            dot.grid(row=0, column=0, padx=(14, 0), pady=(10, 0), sticky="w")  # ◄ hàng trên cùng, sát mép trái
            widgets.append(dot)                           # ◄ bấm trúng chấm cũng tính là bấm ô
            column = 1                                    # ◄ nhường cột 0 cho chấm, nhãn sang cột 1
        self.label = customtkinter.CTkLabel(self, text=label, anchor="w", text_color=SECONDARY_TEXT,  # ◄ nhãn nhỏ, màu xám
                                            font=customtkinter.CTkFont(size=12))  # ◄ chữ 12, nhỏ hơn hẳn con số
        self.label.grid(row=0, column=column, columnspan=2 - column, sticky="w",  # ◄ không có chấm thì nhãn chiếm cả hai cột, có chấm thì một cột
                        padx=(6 if dot_color else 14, 10), pady=(10, 0))  # ◄ có chấm thì sát lại 6, không có thì lùi 14 cho thẳng với con số
        self.value_label = customtkinter.CTkLabel(self, text="–", anchor="w",  # ◄ gạch ngang nghĩa là chưa nạp dữ liệu, khác với số 0
                                                  # ◄ con số lớn, đậm để đọc lướt
                                                  font=customtkinter.CTkFont(size=26, weight="bold"))
        self.value_label.grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 10))  # ◄ hàng dưới, trải hai cột
        widgets += [self.label, self.value_label]         # ◄ hoàn tất danh sách thành phần nhận sự kiện bấm
        if command is not None:                           # ◄ ô không có lệnh thì không giả vờ bấm được
            for widget in widgets:                        # ◄ Tk gửi sự kiện cho đúng widget dưới chuột, nên phải gắn cho từng thành phần
                widget.bind("<Button-1>", self._on_click)  # ◄ `<Button-1>` là nhấn chuột trái
                widget.configure(cursor="hand2")          # ◄ con trỏ hình bàn tay báo hiệu bấm được

    def _on_click(self, _event=None) -> None:             # ◄ `_event` do Tk truyền vào, ở đây không dùng
        if self._command is not None:                     # ◄ kiểm tra lại cho chắc trước khi gọi
            self._command()                               # ◄ thực chất là gọi `HomePage.set_filters(...)`

    def set_value(self, value: Optional[int]) -> None:    # ◄ `process_data_all_user()` gọi sau mỗi lần nạp xong
        """Đổi con số (None = chưa có dữ liệu)."""
        # ◄ định dạng nhóm hàng nghìn kiểu Mỹ `1,234` rồi đổi thành kiểu Việt Nam `1.234`
        self.value_label.configure(text="–" if value is None else f"{value:,}".replace(",", "."))
```

### Dòng 273–302 — `CreateAccountDialog`: khung hộp thoại và bốn ô nhập

```python
class CreateAccountDialog(AppToplevel):                   # ◄ `AppToplevel`: cửa sổ phụ của ứng dụng, ẩn cho tới khi gọi `present()`
    """Hộp thoại "Tạo tài khoản": quản trị viên tạo tài khoản cho người khác, chọn quyền và kích hoạt luôn."""

    def __init__(self, master, *, on_submit: Callable[[Dict[str, Any]], None]):  # ◄ hộp thoại không biết gì về CSDL, chỉ giao dữ liệu cho `on_submit`
        """on_submit nhận dict {email, username, password, role, activate} khi biểu mẫu hợp lệ."""
        super().__init__(master)                          # ◄ tạo cửa sổ con, chủ là trang chủ
        self._on_submit = on_submit                       # ◄ ở đây là `HomePage.create_account`
        self._closed = False                              # ◄ cờ tự quản: `True` khi đã đóng, tránh đụng vào widget đã hủy
        self.title("Tạo tài khoản")                       # ◄ chữ trên thanh tiêu đề
        self.resizable(False, False)                      # ◄ khóa kích thước cả hai chiều
        self.protocol("WM_DELETE_WINDOW", self.close)     # ◄ nút X của cửa sổ cũng phải đi qua `close()` để dọn hẹn giờ
        self.bind("<Escape>", lambda _event: self.close())  # ◄ phím Esc = Hủy
        self.bind("<Return>", lambda _event: self.submit())  # ◄ phím Enter = Tạo tài khoản

        body = customtkinter.CTkFrame(self, corner_radius=0)  # ◄ khung nền phủ kín cửa sổ
        body.pack(fill="both", expand=True)               # ◄ `fill` + `expand`: giãn theo cửa sổ
        customtkinter.CTkLabel(body, text="Tạo tài khoản mới",  # ◄ tiêu đề lớn bên trong hộp thoại, không cần giữ biến vì không đổi nữa
                               font=customtkinter.CTkFont(size=18, weight="bold")) \
            .grid(row=0, column=0, columnspan=2, padx=20, pady=(18, 10), sticky="w")

        def add_entry(row: int, label: str, placeholder: str, show: str = ""):  # ◄ hàm lồng nhau: tạo một cặp nhãn + ô nhập, tránh lặp mã bốn lần
            # ◄ nhãn ở cột 0
            customtkinter.CTkLabel(body, text=label).grid(row=row, column=0, padx=(20, 10), pady=6, sticky="w")
            entry = customtkinter.CTkEntry(body, width=300, placeholder_text=placeholder, show=show)  # ◄ `show="*"` che ký tự khi là ô mật khẩu
            entry.grid(row=row, column=1, padx=(0, 20), pady=6, sticky="w")  # ◄ ô nhập ở cột 1
            return entry                                  # ◄ trả ô nhập để giữ lại, sau này đọc giá trị

        self.ent_email = add_entry(1, "Email đăng nhập:", "ten@congty.com")  # ◄ hàng 1
        self.ent_username = add_entry(2, "Tên hiển thị:", "Nguyễn Văn A")  # ◄ hàng 2
        # ◄ hàng 3, che ký tự
        self.ent_password = add_entry(3, "Mật khẩu:", "Mật khẩu tạm, người dùng nên đổi sau", show="*")
        self.ent_confirm = add_entry(4, "Nhập lại mật khẩu:", "Nhập lại mật khẩu", show="*")  # ◄ hàng 4, để phát hiện gõ nhầm mật khẩu
```

### Dòng 304–327 — `CreateAccountDialog`: quyền, kích hoạt, dòng lỗi, nút bấm và lệnh hiện hộp thoại

```python
        # ◄ nhãn cho ô chọn quyền
        customtkinter.CTkLabel(body, text="Quyền:").grid(row=5, column=0, padx=(20, 10), pady=6, sticky="w")
        self.role = customtkinter.StringVar(value=PERMISSION["USER"])  # ◄ `StringVar`: biến gắn với widget, chọn ở giao diện thì biến tự đổi theo; mặc định User
        customtkinter.CTkOptionMenu(body, values=LIST_PERMISSION, variable=self.role, width=140) \  # ◄ chỉ chọn được một trong các quyền có sẵn
            .grid(row=5, column=1, padx=(0, 20), pady=6, sticky="w")

        self.activate = customtkinter.BooleanVar(value=True)  # ◄ mặc định bật kích hoạt ngay
        customtkinter.CTkCheckBox(body, text="Kích hoạt ngay (người dùng đăng nhập được liền)",  # ◄ ô đánh dấu gắn với biến `self.activate`
                                  variable=self.activate) \
            .grid(row=6, column=0, columnspan=2, padx=20, pady=(8, 4), sticky="w")

        # ◄ dòng báo lỗi ngay trong hộp thoại; dài quá 440 thì tự xuống dòng
        self.lbl_status = customtkinter.CTkLabel(body, text="", wraplength=440, justify="left", anchor="w",
                                                 text_color=("#b91c1c", "#f87171"))  # ◄ đỏ đậm cho nền sáng, đỏ nhạt cho nền tối
        self.lbl_status.grid(row=7, column=0, columnspan=2, padx=20, pady=(4, 4), sticky="ew")  # ◄ nằm giữa biểu mẫu và hàng nút

        buttons = customtkinter.CTkFrame(body, fg_color="transparent")  # ◄ khung trong suốt để gom hai nút
        buttons.grid(row=8, column=0, columnspan=2, padx=20, pady=(4, 16), sticky="e")  # ◄ `sticky="e"`: sát mép phải
        self.btn_cancel = customtkinter.CTkButton(buttons, text="Hủy", width=90, fg_color="gray40",  # ◄ màu xám: hành động phụ
                                                  hover_color="gray30", command=self.close)  # ◄ cùng một đường đóng với nút X và Esc
        self.btn_cancel.grid(row=0, column=0, padx=(0, 10))  # ◄ đứng bên trái, cách nút chính 10
        # ◄ nút chính; `set_busy()` sẽ khóa nút này khi đang tạo
        self.btn_create = customtkinter.CTkButton(buttons, text="Tạo tài khoản", width=140, command=self.submit)
        self.btn_create.grid(row=0, column=1)             # ◄ bên phải nút Hủy

        # Nội dung đã dựng xong: hiện hộp thoại phía trên cửa sổ chính, giữ quyền nhập liệu (xem AppToplevel)
        self.present(center_on=master, modal=True, focus=self.ent_email)  # ◄ luôn là dòng cuối của `__init__`
```

`present()` là hàm của lớp cha `AppToplevel` (giải thích ở mục `src/gui/app_toplevel.py` của [04_gui_ha_tang.md](04_gui_ha_tang.md)). Từ lúc `super().__init__(master)` chạy cho tới dòng này hộp thoại vẫn ẩn, nên người dùng không thấy biểu mẫu đang dựng dở, cũng không thấy cửa sổ hiện rồi biến mất rồi hiện lại như khi dùng thẳng `CTkToplevel`. Ba tham số:

- `center_on=master`: đặt hộp thoại phía trên cửa sổ chứa trang chủ, cân giữa theo chiều ngang, và gắn nó làm cửa sổ con của cửa sổ đó (luôn nằm trên, không có nút riêng trên thanh tác vụ).
- `modal=True`: giữ quyền nhập liệu, tức chặn thao tác với cửa sổ chính cho tới khi hộp thoại đóng.
- `focus=self.ent_email`: con trỏ nằm sẵn ở ô email.

Icon của ứng dụng do lớp cha đặt ngay lúc tạo cửa sổ, hộp thoại không phải tự làm.

### Dòng 329–362 — `collect()` và `submit()`: kiểm tra biểu mẫu rồi gửi đi

```python
    def collect(self) -> Dict[str, Any]:                  # ◄ tách riêng khỏi `submit()` để kiểm thử được mà không cần bấm nút
        """Đọc và kiểm tra biểu mẫu. Ném ValueError (thông báo tiếng Việt) nếu thiếu/sai."""
        email = self.ent_email.get().strip()              # ◄ bỏ khoảng trắng thừa hai đầu, thường gặp khi dán
        username = self.ent_username.get().strip()        # ◄ tên hiển thị cũng vậy
        password = self.ent_password.get()                # ◄ KHÔNG cắt khoảng trắng: có thể là một phần của mật khẩu
        if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):  # ◄ 254 là độ dài tối đa thực tế của một địa chỉ email
            raise ValueError("Email không hợp lệ.")       # ◄ dừng ở lỗi đầu tiên, báo từng lỗi một
        if not username:                                  # ◄ rỗng hoặc chỉ có khoảng trắng
            raise ValueError("Hãy nhập tên hiển thị.")
        if len(username) > 200:                           # ◄ khớp giới hạn 200 của `create_new_user()`
            raise ValueError("Tên hiển thị dài quá 200 ký tự.")
        if not password:                                  # ◄ bắt buộc có mật khẩu
            raise ValueError("Hãy nhập mật khẩu.")
        # ◄ cùng giới hạn và cùng cách đếm với tầng CSDL: một biểu tượng cảm xúc tính là 2 đơn vị
        if len(password.encode("utf-16-le", "surrogatepass")) // 2 > 1024:    # đếm đơn vị UTF-16 như tầng CSDL
            raise ValueError("Mật khẩu vượt giới hạn độ dài của ứng dụng.")
        if password != self.ent_confirm.get():            # ◄ hai ô phải giống hệt nhau
            raise ValueError("Hai lần nhập mật khẩu không khớp.")
        role = self.role.get()                            # ◄ quyền đang chọn
        if role not in LIST_PERMISSION:                   # ◄ phòng thủ: ô chọn vốn chỉ cho giá trị hợp lệ
            raise ValueError("Quyền không hợp lệ.")
        # ◄ trả dict đã sạch để nơi nhận không phải đọc widget
        return {"email": email, "username": username, "password": password, "role": role,
                "activate": bool(self.activate.get())}

    def submit(self) -> None:                             # ◄ chạy khi bấm nút hoặc nhấn Enter
        """Nút "Tạo tài khoản": kiểm tra rồi giao cho trang thực hiện (trang sẽ đóng hộp thoại khi xong)."""
        # ◄ nút đang khóa nghĩa là đang tạo dở: Enter lần nữa không được gửi trùng
        if self._closed or str(self.btn_create.cget("state")) == "disabled":
            return
        try:
            values = self.collect()                       # ◄ đọc và kiểm tra
        except ValueError as exc:                         # ◄ lỗi nhập liệu, đã có câu tiếng Việt
            self.set_status(str(exc))                     # ◄ hiện ngay trong hộp thoại
            return                                        # ◄ giữ hộp thoại mở để người dùng sửa
        self.set_status("")                               # ◄ xóa lỗi của lần trước
        self._on_submit(values)                           # ◄ chuyển cho `HomePage.create_account()`
```

Phím Enter không đi qua nút bấm, nên dù nút đã bị khóa thì `submit()` vẫn được gọi. Vì thế dòng 354 phải tự kiểm tra trạng thái nút.

### Dòng 364–390 — `is_open`, `set_status()`, `set_busy()`, `close()`

```python
    @property                                             # ◄ đọc như thuộc tính: `dialog.is_open`
    def is_open(self) -> bool:
        """Hộp thoại còn mở (chưa bị đóng bằng nút Hủy, dấu X hay phím Esc)."""
        return not self._closed                           # ◄ dựa vào cờ, không hỏi Tk

    def set_status(self, text: str) -> None:              # ◄ dùng cho cả lỗi nhập liệu lẫn lỗi từ CSDL
        """Hiện thông báo lỗi ngay trong hộp thoại."""
        if not self._closed:                              # ◄ có thể được gọi sau khi người dùng đã đóng hộp thoại
            self.lbl_status.configure(text=text)          # ◄ chuỗi rỗng = xóa lỗi cũ

    def set_busy(self, busy: bool) -> None:               # ◄ `True` khi bắt đầu gửi, `False` khi thất bại
        """Khóa/mở nút trong lúc đang tạo tài khoản."""
        if self._closed:                                  # ◄ đã đóng thì không còn nút để sửa
            return
        self.btn_create.configure(state="disabled" if busy else "normal",  # ◄ khóa để không gửi hai lần
                                  text="Đang tạo…" if busy else "Tạo tài khoản")  # ◄ đổi chữ cho biết đang xử lý

    def close(self) -> None:                              # ◄ mọi đường đóng đều tới đây
        """Đóng hộp thoại (gọi nhiều lần vẫn an toàn)."""
        if self._closed:                                  # ◄ lần gọi thứ hai không làm gì
            return
        self._closed = True                               # ◄ đặt cờ TRƯỚC khi dọn, để callback đang chờ biết mà dừng
        try:
            self.grab_release()                           # ◄ trả quyền thao tác lại cho cửa sổ chính
        except TclError:                                  # ◄ chưa kịp giữ quyền hoặc đã mất cửa sổ
            pass
        self.destroy()                                    # ◄ hủy thật sự cửa sổ và mọi widget con; lớp cha tự hủy lệnh hẹn còn chờ của nó
```

Đóng hộp thoại lúc đang tạo KHÔNG hủy việc tạo tài khoản: câu lệnh SQL đã gửi vẫn chạy tới cùng, kết quả được báo bằng hộp thoại thông thường.

### Dòng 393–437 — `HomePage.__init__`: trạng thái của trang và thứ tự dựng giao diện

```python
class HomePage(BasePage):                                 # ◄ trang chủ, là một khung nằm trong cửa sổ chính
    """
    Tạo giao diện cho trang chủ của phần mềm
    """
    def __init__(self, parent, database_service: MyDatabase, app_context=None):  # ◄ `create_page()` trong `src/gui/navigation.py` truyền các tham số này

        # Truyền vào đối tượng của phần mềm chính
        super().__init__(parent, database_service, app_context=app_context)  # ◄ lớp cha giữ `self.db`, `self.context` và chuẩn bị công cụ luồng nền

        # Lưới của trang: cột 0 (bảng) co giãn, cột 1 (khung thao tác) rộng cố định; hàng 2 (bảng tài khoản)
        # và hàng 3 (phiên đăng nhập) chia nhau chiều cao còn lại theo tỉ lệ 3 : 2
        self.grid_columnconfigure(0, weight=1)            # ◄ bề ngang dư dồn cho bảng
        self.grid_rowconfigure(2, weight=3)               # ◄ bảng tài khoản nhận 3 phần chiều cao dư
        self.grid_rowconfigure(3, weight=2)               # ◄ khung phiên đăng nhập nhận 2 phần

        # Tài khoản đang chọn và dữ liệu gốc của từng dòng trong bảng (khóa là mã dòng của Treeview)
        self._selected: Optional[SelectedAccount] = None  # ◄ `None` = chưa chọn dòng nào
        self._accounts: Dict[str, SelectedAccount] = {}   # ◄ tra từ mã dòng (như `I001`) ra tài khoản
        # Toàn bộ tài khoản đã nạp (chưa lọc) và thời điểm nạp
        self._all_accounts: List[SelectedAccount] = []    # ◄ nguồn dữ liệu gốc, lọc bao nhiêu lần cũng không mất
        self._loaded_at: Optional[datetime] = None        # ◄ giờ máy lúc nạp xong
        self._loaded_once = False                         # ◄ đã nạp thành công ít nhất một lần chưa
        self._loading = False                             # ◄ đang có một lượt nạp chạy ở luồng nền
        # True: có yêu cầu nạp lại tới trong lúc đang nạp dở -> nạp thêm một lượt ngay khi lượt hiện tại xong
        self._reload_pending = False                      # ◄ xem `get_info_all_user()`
        # Cột đang sắp xếp (None = giữ thứ tự của CSDL: tài khoản mới tạo đứng trước)
        self._sort_column: Optional[str] = None           # ◄ tên cột đang sắp xếp
        self._sort_descending = False                     # ◄ `False` = tăng dần
        self._create_dialog: Optional[CreateAccountDialog] = None  # ◄ hộp thoại tạo tài khoản đang mở, nếu có

        # Dịch vụ đăng nhập Google chỉ được tạo khi người dùng bấm "Liên kết Google"
        self._google_service: Optional[GoogleAuthService] = None  # ◄ tạo muộn (lazy) để mở trang nhanh
        # Mã của thao tác liên kết Google đang chạy (None = không có). Kết quả của thao tác cũ bị bỏ qua.
        self._link_operation: Optional[str] = None        # ◄ mã ngẫu nhiên của lần liên kết hiện tại

        self.create_summary_tiles(row=0)                  # ◄ năm ô số liệu
        self.create_toolbar(row=1)                        # ◄ tìm kiếm, lọc, nút
        self.treeview_account = self.create_treeview_account_login_frame(  # ◄ giữ bảng lại vì hầu hết các hàm sau đều dùng
            row=2, column=0, title="Danh sách tài khoản")
        # ◄ `rowspan=2`: khung thao tác bên phải cao bằng cả bảng tài khoản lẫn khung phiên đăng nhập
        self.create_setting_account_login_frame(row=2, column=1, rowspan=2, title="Tài khoản đang chọn")
        # Khung phiên đăng nhập nằm dưới bảng tài khoản; chọn một tài khoản thì khung chỉ hiện phiên của tài khoản đó
        self.sessions_panel = SessionsPanel(self, format_moment=format_moment)  # ◄ truyền hàm định dạng giờ của tệp này để hai bảng ghi giờ giống nhau
        self.sessions_panel.grid(row=3, column=0, padx=5, pady=(0, 6), sticky="nsew")  # ◄ hàng 3, cột 0: ngay dưới bảng tài khoản
        self._refresh_action_buttons()                    # ◄ chưa chọn gì nên khóa hết nút
        self._show_account_details(None)                  # ◄ hiện câu hướng dẫn "Bấm một dòng..."
```

Thứ tự dựng có ý nghĩa: hai lời gọi cuối dùng các nút và nhãn do `create_setting_account_login_frame()` tạo ra. Hàm khởi tạo không truy vấn CSDL, nên trang hiện lên ngay; việc nạp để cho `on_show()`.

### Dòng 439–451 — `on_show()`, `on_hide()`: tự nạp ở lần mở đầu tiên, bật và tắt việc tự nạp phiên

```python
    # ◄ phần chú thích gốc phân nhóm các hàm trong lớp
    # ------------------------------------------------------------------
    # Vòng đời của trang
    # ------------------------------------------------------------------
    def on_show(self) -> None:                            # ◄ `App.show_nav()` gọi mỗi khi trang được đưa ra
        """Mở trang lần đầu thì tự nạp danh sách (không bật màn hình chờ, không bật hộp thoại)."""
        if not self._loaded_once and not self._loading:   # ◄ quay lại trang lần sau không nạp lại; lần đầu bị lỗi thì mở lại sẽ thử lại
            self.get_info_all_user(silent=True)           # ◄ nạp lặng lẽ: lỗi chỉ ghi ở dòng trạng thái
        # Nạp phiên đăng nhập và tự nạp lại định kỳ trong lúc trang đang hiện
        self.sessions_panel.on_show()                     # ◄ MỖI lần trang được đưa ra, không chỉ lần đầu

    def on_hide(self) -> None:                            # ◄ `App.show_nav()` gọi khi người dùng chuyển sang trang khác
        """Chuyển sang trang khác: khung phiên đăng nhập thôi tự nạp lại."""
        self.sessions_panel.on_hide()                     # ◄ hủy lịch hẹn; không ai nhìn thì không truy vấn CSDL
```

Danh sách tài khoản chỉ tự nạp một lần vì nó hiếm khi đổi. Danh sách phiên thì đổi liên tục (người khác đăng nhập, tắt phần mềm), nên khung phiên nạp lại mỗi lần trang được mở và sau đó cứ `SESSION_LIST_REFRESH_SECONDS` giây một lần cho tới khi `on_hide()` được gọi.

### Dòng 453–476 — `create_summary_tiles()`: hàng ô số liệu

```python
    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
    def create_summary_tiles(self, row: int) -> None:     # ◄ gọi một lần từ `__init__`
        """Hàng ô số liệu ở đầu trang. Bấm một ô để lọc bảng theo đúng nhóm tài khoản đó."""
        frame = customtkinter.CTkFrame(self, fg_color="transparent")  # ◄ khung trong suốt chứa năm ô
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=5, pady=(6, 0))  # ◄ trải qua cả hai cột của trang
        # Mỗi ô: (mã số liệu, nhãn, màu chấm trạng thái, lọc theo trạng thái, lọc theo quyền khi bấm vào ô)
        # ◄ bảng khai báo: thêm một ô mới chỉ cần thêm một dòng ở đây và một khóa trong `summarize()`
        definitions = (
            ("total", "Tổng tài khoản", None, ALL_STATUSES, ALL_ROLES),  # ◄ bấm vào thì bỏ mọi bộ lọc
            ("active", "Đang hoạt động", TILE_GOOD_COLOR, STATUS_ACTIVE, ALL_ROLES),  # ◄ chấm xanh, lọc "Đã kích hoạt"
            ("pending", STATUS_PENDING, TILE_WARNING_COLOR, STATUS_PENDING, ALL_ROLES),  # ◄ nhãn trùng chữ trạng thái
            ("locked", STATUS_LOCKED, TILE_CRITICAL_COLOR, STATUS_LOCKED, ALL_ROLES),  # ◄ chấm đỏ
            ("admins", "Quản trị viên", None, ALL_STATUSES, PERMISSION["ADMIN"]),  # ◄ lọc theo quyền thay vì trạng thái
        )
        self.tiles: Dict[str, StatTile] = {}              # ◄ mã số liệu -> ô, để cập nhật con số sau này
        for index, (key, label, color, status, role) in enumerate(definitions):  # ◄ `enumerate` cho thêm số thứ tự, dùng làm số cột
            # uniform="tiles": năm ô luôn rộng bằng nhau dù nhãn dài ngắn khác nhau
            frame.grid_columnconfigure(index, weight=1, uniform="tiles")  # ◄ cùng nhóm `uniform` và cùng `weight` thì rộng như nhau
            # status=status, role=role: "chụp" giá trị của vòng lặp hiện tại cho hàm lambda
            tile = StatTile(frame, label, dot_color=color,  # ◄ tạo ô
                            # ◄ giá trị mặc định của tham số được tính ngay lúc tạo lambda; thiếu nó thì cả năm ô đều lọc theo giá trị của vòng lặp cuối
                            command=lambda status=status, role=role: self.set_filters(status, role))
            tile.grid(row=0, column=index, sticky="ew", padx=(0 if index == 0 else 6, 0))  # ◄ ô đầu sát mép trái, các ô sau cách nhau 6
            self.tiles[key] = tile                        # ◄ `process_data_all_user()` tra theo mã này
```

### Dòng 478–511 — `create_toolbar()`: ô tìm kiếm, hai ô lọc và ba nút

```python
    def create_toolbar(self, row: int) -> None:
        """Thanh công cụ: tìm kiếm, hai ô lọc và các nút Làm mới / Xuất CSV / Tạo tài khoản."""
        frame = customtkinter.CTkFrame(self, fg_color="transparent")  # ◄ khung chứa cả thanh công cụ
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=5, pady=(8, 2))  # ◄ hàng ngay dưới ô số liệu
        # Cột 3 là khoảng trống co giãn: đẩy ba nút bấm sang sát mép phải
        frame.grid_columnconfigure(3, weight=1)           # ◄ cột trống hút hết bề ngang dư

        self.search_entry = customtkinter.CTkEntry(frame, width=250,  # ◄ ô tìm kiếm
                                                   placeholder_text="Tìm theo tên hoặc email…")  # ◄ chữ mờ gợi ý khi ô còn trống
        self.search_entry.grid(row=0, column=0, padx=(0, 6))  # ◄ cột 0
        # Gõ tới đâu lọc tới đó, nhưng chờ người dùng ngừng gõ 200 ms để không lọc lại ở từng phím
        # ◄ `<KeyRelease>`: nhả phím, lúc này ký tự đã vào ô; gõ liên tục thì chỉ lọc một lần sau phím cuối
        self.search_entry.bind("<KeyRelease>", lambda _event: self.debounce("filter", 200, self._apply_filters))
        self.search_entry.bind("<Return>", lambda _event: self._apply_filters())  # ◄ Enter: lọc ngay, không chờ
        self.search_entry.bind("<Escape>", lambda _event: self._clear_search())  # ◄ Esc: xóa từ khóa

        self.status_filter = customtkinter.CTkOptionMenu(  # ◄ ô lọc trạng thái
            frame, width=150, values=[ALL_STATUSES, STATUS_ACTIVE, STATUS_PENDING, STATUS_LOCKED],  # ◄ "Tất cả" đứng đầu nên là giá trị mặc định
            command=lambda _value: self._apply_filters())  # ◄ chọn xong lọc ngay; giá trị được đọc lại trong `visible_accounts()`
        self.status_filter.grid(row=0, column=1, padx=(0, 6))  # ◄ cột 1
        self.role_filter = customtkinter.CTkOptionMenu(   # ◄ ô lọc quyền
            frame, width=125, values=[ALL_ROLES] + list(LIST_PERMISSION),  # ◄ tạo danh sách mới, không sửa `LIST_PERMISSION` dùng chung
            command=lambda _value: self._apply_filters())  # ◄ giống ô lọc trạng thái
        self.role_filter.grid(row=0, column=2, padx=(0, 6))  # ◄ cột 2

        self.refresh_button = customtkinter.CTkButton(    # ◄ nút nạp lại, giữ biến để khóa trong lúc nạp
            frame, text="Làm mới", width=90, anchor="center", command=self.get_info_all_user)  # ◄ gọi không tham số nên `silent=False`: có màn hình chờ
        self.refresh_button.grid(row=0, column=4, padx=(0, 6))  # ◄ cột 4, sau khoảng trống
        self.export_button = customtkinter.CTkButton(     # ◄ nút xuất tệp
            frame, text="Xuất CSV", width=90, fg_color="transparent", border_width=1,  # ◄ chỉ có viền: hành động phụ
            # ◄ chữ và nền khi rê chuột cho hai chế độ sáng/tối
            text_color=("gray10", "gray90"), hover_color=("gray80", "gray30"), command=self.export_accounts)
        self.export_button.grid(row=0, column=5, padx=(0, 6))  # ◄ cột 5
        self.create_account_button = customtkinter.CTkButton(  # ◄ nút chính của thanh công cụ
            frame, text="+ Tạo tài khoản", width=130, command=self.open_create_account_dialog)  # ◄ mở hộp thoại
        self.create_account_button.grid(row=0, column=6)  # ◄ cột 6, ngoài cùng bên phải
```

Lọc không truy vấn CSDL. Mọi tài khoản đã nằm trong `_all_accounts`, nên gõ phím chỉ tốn công lọc và vẽ lại bảng.

### Dòng 513–544 — `create_treeview_account_login_frame()`: khung chứa tiêu đề, dòng trạng thái và bảng

```python
    def create_treeview_account_login_frame(self, row, column, rowspan=1, columnspan=1,  # ◄ vị trí đặt khung do nơi gọi quyết định
                                            title="Tiêu đề của bảng"):  # ◄ tiêu đề mặc định, thực tế được truyền "Danh sách tài khoản"
        # ◄ docstring (bản gốc mở đầu bằng bốn dấu nháy, dấu thứ tư chỉ là một ký tự thừa trong nội dung)
        """"
        Tạo frame bao gồm hàng đầu tiên là tiêu đề và hàng thứ hai là Treeview để hiển thị danh sách
        """
        # Tạo frame để chứa Treeview và tiêu đề
        frame_configure = customtkinter.CTkFrame(self)    # ◄ khung bo góc bao quanh bảng
        frame_configure.grid(row=row, rowspan=rowspan, column=column, columnspan=columnspan,  # ◄ đặt vào lưới của trang
                             padx=5, pady=6, sticky="nsew")  # ◄ `nsew`: kéo dãn theo cả bốn phía

        # Hàng đầu tiên là tiêu đề không cần kéo dãn, hàng thứ hai là Treeview sẽ kéo dãn theo kích thước của frame
        frame_configure.grid_rowconfigure(1, weight=1)    # ◄ chỉ hàng chứa bảng được cao thêm
        frame_configure.grid_columnconfigure(0, weight=1)  # ◄ cột bảng giãn, cột thanh cuộn giữ nguyên

        # Tạo tiêu đề cho bảng
        label_treeview = customtkinter.CTkLabel(          # ◄ tiêu đề của khung
            frame_configure, bg_color="transparent", anchor="w", text=title,  # ◄ căn trái
            font=customtkinter.CTkFont(size=15, weight="bold"))  # ◄ chữ 15 đậm
        label_treeview.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 0))  # ◄ bám mép trái (`w`)

        # Dòng trạng thái nằm cùng hàng với tiêu đề, sát mép phải: số tài khoản đang hiển thị, giờ nạp, lỗi nạp
        self.summary_label = customtkinter.CTkLabel(      # ◄ giữ biến vì chữ thay đổi liên tục
            # ◄ câu ban đầu khi chưa nạp
            frame_configure, text="Chưa nạp danh sách tài khoản.", anchor="e", text_color=SECONDARY_TEXT)
        # ◄ cùng ô lưới với tiêu đề nhưng bám mép phải (`e`), nên hai nhãn nằm hai đầu của một hàng
        self.summary_label.grid(row=0, column=0, columnspan=2, sticky="e", padx=12, pady=(8, 0))

        # Tạo treeview table đưa vào frame
        treeview = self.create_treeview_table(parent=frame_configure, number_value=10)  # ◄ chiều cao gợi ý 10 dòng

        # Gọi hàm xử lý khi lựa chọn thay đổi, kể cả bằng bàn phím.
        treeview.bind("<<TreeviewSelect>>", self.on_treeview_select)  # ◄ sự kiện ảo của Treeview: báo khi dòng được chọn thay đổi

        return treeview                                   # ◄ `__init__` cất vào `self.treeview_account`
```

### Dòng 546–569 — `create_treeview_table()`: tạo bảng, cột ẩn, sắp xếp, màu dòng

```python
    def create_treeview_table(self, parent, number_value):  # ◄ `parent` là khung ở hàm trên
        """
        Tạo treeview để hiển thị danh sách dữ liệu theo bảng.
        Màu sắc/phông chữ của bảng được cấu hình một lần cho toàn ứng dụng trong gui/theme.py.
        """
        # ◄ mỗi cột thành (mã, tiêu đề, độ rộng, căn lề); mã cột chính là tiêu đề cho dễ tra; dấu `*` trải cặp giá trị ra
        columns = [(name, name, *_column_layout(name)) for name in ACCOUNT_TABLE_COLUMN_LIST]
        # Chỉ cho chọn một tài khoản mỗi lần; số hàng muốn hiển thị = number_value
        # ◄ `browse`: mỗi lần chọn một dòng
        treeview, scrollbar = create_table(parent, columns, selectmode="browse", height=number_value)
        # Cột ID và "Phiên bản xác thực" là cột ẩn: vẫn có trong dữ liệu nhưng không hiển thị
        treeview.configure(displaycolumns=ACCOUNT_DISPLAY_TABLE_COLUMN_LIST)  # ◄ chỉ ẩn ở phần nhìn, dữ liệu trong dòng vẫn đủ tám giá trị
        # Bấm tiêu đề cột để sắp xếp theo cột đó; bấm lần nữa để đảo chiều
        for name in ACCOUNT_TABLE_COLUMN_LIST:            # ◄ gắn lệnh cho mọi cột, kể cả cột ẩn
            treeview.heading(name, command=lambda column=name: self.sort_by(column))  # ◄ `column=name` giữ đúng tên cột của từng vòng lặp
        # Mỗi khi bề ngang của bảng đổi (mở trang, kéo giãn cửa sổ) thì chia lại bề ngang cho các cột
        # ◄ `<Configure>`: kích thước đổi; chờ yên 50 ms rồi mới chia lại
        treeview.bind("<Configure>", lambda _event: self.debounce("fit_columns", 50, self._fit_columns),
                      add="+")                            # ◄ thêm vào, không thay các hàm đã gắn từ trước

        # Đặt Treeview xuống hàng (row=1) để không đè tiêu đề
        treeview.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=8)  # ◄ hàng 1, dưới tiêu đề
        scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 6), pady=10)  # ◄ thanh cuộn dọc nằm ở cột bên cạnh

        # Màu đỏ cho tài khoản chưa đăng nhập được (chờ kích hoạt / đã khóa) để admin chú ý
        treeview.tag_configure('missing', foreground=MISSING_VALUE_FOREGROUND)  # ◄ thẻ `missing` = chữ đỏ; `_apply_filters()` gắn thẻ này cho dòng chưa đăng nhập được
        return treeview                                   # ◄ trả bảng cho hàm gọi
```

### Dòng 571–595 — `_fit_columns()`: chia bề ngang cho các cột

```python
    def _fit_columns(self) -> None:                       # ◄ chạy qua `debounce` nên không dồn dập khi kéo cửa sổ
        """
        Chia bề ngang của bảng cho các cột để bảng luôn vừa khít, không cột nào bị che mất:
        1. Không đủ chỗ cho mọi cột (cửa sổ hẹp) -> tạm ẩn các cột phụ khai báo ở _OPTIONAL_COLUMNS.
        2. Chia hết bề ngang cho các cột còn lại theo đúng tỉ lệ độ rộng khai báo ở _COLUMN_LAYOUT.
        Cần tự làm vì Treeview không tự co cột ở lần hiển thị đầu tiên khi chỗ trống hẹp hơn tổng độ rộng cột.
        """
        treeview = self.treeview_account                  # ◄ tên ngắn cho dễ đọc
        # ◄ số điểm ảnh thật trên màn hình
        available = treeview.winfo_width()      # Bề ngang thực của bảng, tính bằng điểm ảnh màn hình
        if available <= 1:                      # Bảng chưa được vẽ lần nào  # ◄ Tk trả 1 khi widget chưa hiện
            return                                        # ◄ chờ lần `<Configure>` sau
        names = list(ACCOUNT_DISPLAY_TABLE_COLUMN_LIST)   # ◄ bản sao để bớt cột mà không sửa hằng số chung
        # scaled(): đổi độ rộng khai báo ở tỉ lệ 100% sang điểm ảnh theo tỉ lệ màn hình hiện tại (125%, 150%...)
        needed = sum(scaled(_column_layout(name)[0]) for name in names)  # ◄ tổng bề ngang mong muốn, đã nhân theo tỉ lệ màn hình
        for optional in _OPTIONAL_COLUMNS:                # ◄ xét lần lượt các cột được phép ẩn
            if needed <= available:                       # ◄ đã đủ chỗ
                break                                     # ◄ không ẩn thêm
            if optional in names:                         # ◄ cột đó đang nằm trong danh sách hiển thị
                names.remove(optional)                    # ◄ bỏ khỏi phần hiển thị
                needed -= scaled(_column_layout(optional)[0])  # ◄ trừ phần bề ngang vừa tiết kiệm được
        if list(treeview.cget("displaycolumns")) != names:  # ◄ chỉ cấu hình lại khi có thay đổi, tránh vẽ thừa
            treeview.configure(displaycolumns=names)      # ◄ cửa sổ rộng trở lại thì cột cũng tự hiện lại, vì `names` luôn bắt đầu từ danh sách đầy đủ
        total = sum(_column_layout(name)[0] for name in names)  # ◄ tổng độ rộng khai báo của các cột còn lại
        for name in names:                                # ◄ chia theo tỉ lệ
            treeview.column(name, width=max(40, available * _column_layout(name)[0] // total))  # ◄ `//` chia lấy phần nguyên; mỗi cột tối thiểu 40 điểm ảnh
```

Ví dụ: bảng rộng 800, tổng khai báo 800 thì cột "Tài khoản" (195) được 195. Bảng rộng 1600 thì cột đó được 390.

### Dòng 597–633 — `create_setting_account_login_frame()`: phần chi tiết và ba nút đầu

```python
    def create_setting_account_login_frame(self, row, column, rowspan, title):  # ◄ dựng khung bên phải
        """
        Khung bên phải: chi tiết tài khoản đang chọn và các nút thao tác với tài khoản đó
        """
        frame_configure = customtkinter.CTkFrame(self)    # ◄ khung bo góc
        # ◄ cột 1 của trang, cao bằng bảng
        frame_configure.grid(row=row, column=column, rowspan=rowspan, padx=(0, 5), pady=6, sticky="nsew")
        frame_configure.grid_columnconfigure((0, 1), weight=1, uniform="actions")  # ◄ hai cột nút luôn rộng bằng nhau

        title_label = customtkinter.CTkLabel(master=frame_configure, text=title, anchor="w",  # ◄ tiêu đề khung
                                             bg_color="transparent",
                                             font=customtkinter.CTkFont(size=15, weight="bold"))  # ◄ cùng cỡ chữ với tiêu đề của bảng
        title_label.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 2))  # ◄ trải hai cột

        # Chi tiết tài khoản đang chọn
        # ◄ tên tài khoản đang chọn
        self.detail_name = customtkinter.CTkLabel(frame_configure, text="", anchor="w", justify="left",
                                                  wraplength=300,  # ◄ tên dài quá 300 thì xuống dòng
                                                  # ◄ chữ đậm
                                                  font=customtkinter.CTkFont(size=14, weight="bold"))
        self.detail_name.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12)  # ◄ hàng 1
        # height=118: giữ sẵn chỗ cho 6 dòng chữ để các nút bên dưới không nhảy lên xuống khi đổi tài khoản
        # ◄ các dòng chi tiết; `nw` = bám góc trên bên trái
        self.detail_info = customtkinter.CTkLabel(frame_configure, text="", anchor="nw", justify="left",
                                                  # ◄ màu xám, chiều cao dành sẵn
                                                  wraplength=300, height=118, text_color=SECONDARY_TEXT)
        self.detail_info.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 6))  # ◄ hàng 2

        self.activate_account_button = customtkinter.CTkButton(  # ◄ mọi nút thao tác khởi đầu ở trạng thái khóa
            frame_configure, text="Kích hoạt tài khoản", anchor="center", state="disabled",  # ◄ sáng lên khi có dòng được chọn
            command=self.activate_account_user)           # ◄ gọi không tham số nên `activate=True`
        self.activate_account_button.grid(row=3, column=0, padx=(12, 4), pady=6, sticky="ew")  # ◄ hàng 3, nửa trái

        self.disable_account_button = customtkinter.CTkButton(  # ◄ nút khóa dùng chung hàm với nút kích hoạt
            frame_configure, text="Khóa tài khoản", anchor="center", state="disabled",
            command=lambda: self.activate_account_user(activate=False))  # ◄ bọc lambda để truyền `activate=False`
        self.disable_account_button.grid(row=3, column=1, padx=(4, 12), pady=6, sticky="ew")  # ◄ hàng 3, nửa phải

        self.change_role_account_button = customtkinter.CTkButton(  # ◄ đổi quyền sang giá trị ở ô chọn bên cạnh
            frame_configure, text="Thay đổi quyền", anchor="center", state="disabled",
            fg_color="#b9770e", text_color="black", command=self.change_role_user)  # ◄ màu cam: cần cân nhắc
        self.change_role_account_button.grid(row=4, column=0, padx=(12, 4), pady=6, sticky="ew")  # ◄ hàng 4, nửa trái
```

### Dòng 635–670 — `create_setting_account_login_frame()`: chọn quyền, phiên, Google, mật khẩu, xóa

```python
        # OptionMenu hiển thị danh sách quyền hạn người dùng
        self.optionmenu_privilege_user = customtkinter.StringVar(value=LIST_PERMISSION[-1])  # ◄ mặc định là quyền cuối danh sách (Guest), thấp nhất, để lỡ tay không cấp thừa quyền
        optionmenu = customtkinter.CTkOptionMenu(         # ◄ không giữ trong `self` vì chỉ cần đọc biến gắn kèm
            frame_configure, values=LIST_PERMISSION, anchor="center",  # ◄ Admin / User / Guest
            variable=self.optionmenu_privilege_user)      # ◄ chọn gì thì `optionmenu_privilege_user` đổi theo
        optionmenu.grid(row=4, column=1, padx=(4, 12), pady=6, sticky="ew")  # ◄ hàng 4, nửa phải

        self.revoke_sessions_button = customtkinter.CTkButton(  # ◄ thu hồi mọi phiên của tài khoản
            frame_configure, text="Đăng xuất mọi thiết bị", anchor="center", state="disabled",  # ◄ khóa khi chưa chọn dòng
            command=self.revoke_sessions_user)            # ◄ xem `revoke_sessions_user()`
        self.revoke_sessions_button.grid(row=5, column=0, padx=(12, 4), pady=6, sticky="ew")  # ◄ hàng 5, nửa trái

        self.link_google_button = customtkinter.CTkButton(  # ◄ gắn tài khoản Google
            frame_configure, text="Liên kết Google", anchor="center", state="disabled",  # ◄ khóa khi chưa chọn dòng
            command=self.start_link_account)              # ◄ mở trình duyệt để xác thực Google
        self.link_google_button.grid(row=5, column=1, padx=(4, 12), pady=6, sticky="ew")  # ◄ hàng 5, nửa phải

        # input để nhập đổi mật khẩu
        self.input_change_password = customtkinter.CTkEntry(  # ◄ ô mật khẩu mới
            frame_configure, placeholder_text="Nhập mật khẩu mới", show="*", width=150)  # ◄ che ký tự
        self.input_change_password.grid(row=6, column=0, padx=(12, 4), pady=(12, 6), sticky="ew")  # ◄ hàng 6, nửa trái
        # input để nhập lại mật khẩu
        self.input_change_password_again = customtkinter.CTkEntry(  # ◄ ô nhập lại
            frame_configure, placeholder_text="Nhập lại mật khẩu mới", show="*", width=150)  # ◄ cũng che ký tự
        # ◄ hàng 6, nửa phải
        self.input_change_password_again.grid(row=6, column=1, padx=(4, 12), pady=(12, 6), sticky="ew")

        self.change_password_account_button = customtkinter.CTkButton(  # ◄ nút đổi mật khẩu
            frame_configure, text="Đổi mật khẩu", anchor="center", state="disabled",  # ◄ khóa khi chưa chọn dòng
            fg_color=COLOR["WARNING_BUTTON_COLOR"], text_color="black",  # ◄ màu vàng cảnh báo, chữ đen cho dễ đọc
            command=self.change_password_user)            # ◄ hai ô nhập được đọc sau khi người dùng xác nhận
        # ◄ hàng 7, trải hai cột
        self.change_password_account_button.grid(row=7, column=0, columnspan=2, padx=12, pady=6, sticky="ew")

        self.delete_account_button = customtkinter.CTkButton(  # ◄ nút nguy hiểm nhất
            frame_configure, text="Xóa tài khoản", anchor="center", state="disabled",  # ◄ khóa khi chưa chọn dòng
            fg_color=COLOR["DANGER_BUTTON_COLOR"], command=self.delete_account_user)  # ◄ màu đỏ
        # ◄ cách nút phía trên 18 để khó bấm nhầm
        self.delete_account_button.grid(row=8, column=0, columnspan=2, padx=12, pady=(18, 10), sticky="ew")
```

Ô chọn quyền không tự nhảy theo quyền hiện tại của tài khoản. Nó giữ lựa chọn trước đó, nên hộp xác nhận mới ghi rõ quyền sẽ đổi thành gì.

### Dòng 672–696 — Bật/tắt nhóm nút thao tác

```python
    # ------------------------------------------------------------------
    # Lựa chọn trong bảng và trạng thái nút bấm
    # ------------------------------------------------------------------
    def _action_buttons(self) -> Sequence[customtkinter.CTkButton]:  # ◄ một nơi duy nhất liệt kê các nút, thêm nút mới thì thêm vào đây
        """Các nút chỉ dùng được khi đang chọn một tài khoản."""
        # ◄ bảy nút trả về dưới dạng tuple
        return (
            self.activate_account_button,                 # ◄ kích hoạt
            self.disable_account_button,                  # ◄ khóa
            self.delete_account_button,                   # ◄ xóa
            self.change_role_account_button,              # ◄ đổi quyền
            self.change_password_account_button,          # ◄ đổi mật khẩu
            self.revoke_sessions_button,                  # ◄ đăng xuất mọi thiết bị
            self.link_google_button,                      # ◄ liên kết Google
        )

    def _set_action_buttons(self, state: str) -> None:    # ◄ `state` là "normal" hoặc "disabled"
        for button in self._action_buttons():             # ◄ áp dụng cho cả bảy nút
            button.configure(state=state)                 # ◄ đổi trạng thái từng nút

    def _refresh_action_buttons(self) -> None:            # ◄ gọi mỗi khi lựa chọn đổi hoặc một thao tác kết thúc
        """Mở các nút thao tác khi có tài khoản được chọn, khóa khi không có."""
        self._set_action_buttons("normal" if self._selected is not None else "disabled")  # ◄ có tài khoản được chọn thì mở
        # Đang liên kết Google dở thì giữ nút liên kết ở trạng thái khóa
        if self._link_operation is not None:              # ◄ đang chờ người dùng xác thực trên trình duyệt
            self.link_google_button.configure(state="disabled")  # ◄ không cho bắt đầu lần liên kết thứ hai
```

### Dòng 698–734 — Theo dõi dòng đang chọn và nhận ra "chính mình"

```python
    def on_treeview_select(self, _event=None):            # ◄ Tk gọi kèm sự kiện; `_apply_filters()` gọi không tham số
        """
        Xử lý sự kiện chọn dòng trong Treeview (bằng chuột hoặc bàn phím)
        """
        selected_items = self.treeview_account.selection()  # ◄ tuple các mã dòng đang chọn
        account = self._accounts.get(selected_items[0]) if selected_items else None  # ◄ chỉ xét dòng đầu; `get` trả `None` nếu mã không còn
        # Không cho thao tác nếu không có dòng nào được chọn hoặc dòng không có UserId.
        self._selected = account if account is not None and account.user_id else None  # ◄ không có `UserId` thì không thể thao tác an toàn
        self._refresh_action_buttons()                    # ◄ mở hoặc khóa nút
        self._show_account_details(self._selected)        # ◄ cập nhật khung chi tiết
        self.sessions_panel.set_account(self._selected)   # ◄ khung phiên chuyển sang chỉ hiện phiên của tài khoản này (`None` = mọi tài khoản)

    def clear_selected_account(self):                     # ◄ tiện ích đưa về trạng thái chưa chọn
        """
        Xóa thông tin tài khoản đang chọn và khóa các nút thao tác.
        """
        self._selected = None                             # ◄ quên tài khoản cũ
        self._refresh_action_buttons()                    # ◄ khóa các nút
        self._show_account_details(None)                  # ◄ hiện câu hướng dẫn
        self.sessions_panel.set_account(None)             # ◄ khung phiên quay về hiện mọi tài khoản

    def _require_selection(self) -> Optional[SelectedAccount]:  # ◄ mọi nút thao tác gọi hàm này đầu tiên
        """Trả về tài khoản đang chọn; nếu chưa chọn thì nhắc người dùng."""
        if self._selected is None:                        # ◄ bình thường nút đã khóa, đây là lớp phòng thứ hai
            # ◄ nhắc chọn trước
            self.show_warning("Chưa chọn tài khoản", "Vui lòng chọn một tài khoản trước khi thao tác.")
        return self._selected                             # ◄ `None` nếu chưa chọn, nơi gọi tự dừng

    def _current_user_email(self) -> str:                 # ◄ lấy từ phiên đăng nhập hiện tại
        """Email (chữ thường) của tài khoản đang đăng nhập; "" khi trang chạy riêng, không có phiên."""
        # self.context là None khi trang được mở riêng để chạy thử (xem cuối tệp)
        email = self.context.user_email if self.context is not None else None  # ◄ phiên có thể đã mất, khi đó cũng là `None`
        return str(email or "").strip().casefold()        # ◄ chuẩn hóa để so sánh không phân biệt hoa thường

    def _is_current_user(self, account: SelectedAccount) -> bool:  # ◄ nền tảng của chốt tự bảo vệ
        """`account` có phải chính tài khoản đang đăng nhập phần mềm không."""
        current = self._current_user_email()              # ◄ email đang đăng nhập
        # ◄ `bool(current)`: không biết ai đang đăng nhập thì trả `False`, nếu không hai chuỗi rỗng sẽ bị coi là trùng nhau
        return bool(current) and str(account.email or "").strip().casefold() == current
```

`clear_selected_account()` hiện không được gọi ở đâu trong `src` và `tests`; việc bỏ chọn thường ngày đi qua `on_treeview_select()`.

### Dòng 736–758 — `_show_account_details()`: điền khung chi tiết

```python
    def _show_account_details(self, account: Optional[SelectedAccount]) -> None:  # ◄ nhận `None` khi không chọn dòng nào
        """Điền khung chi tiết bên phải theo tài khoản đang chọn."""
        if account is None:                               # ◄ trạng thái trống
            self.detail_name.configure(text="Chưa chọn tài khoản")  # ◄ thay cho tên
            self.detail_info.configure(text="Bấm một dòng trong bảng để xem chi tiết và thao tác.")  # ◄ câu hướng dẫn
            return                                        # ◄ xong
        name = account.full_name or account.username or ""  # ◄ ưu tiên họ tên trong hồ sơ, rồi tới tên hiển thị
        if self._is_current_user(account):                # ◄ tài khoản của chính người đang dùng
            name += "  (bạn)"                             # ◄ nhắc quản trị viên đang xem chính mình
        lines = [str(account.email or ""), f"Quyền: {account.role}   •   {account.status_text}"]  # ◄ hai dòng luôn có: email, rồi quyền và trạng thái
        if account.activated_at is not None:              # ◄ chưa kích hoạt thì bỏ dòng này
            lines.append(f"Kích hoạt lúc: {format_moment(account.activated_at)}")  # ◄ đã đổi sang giờ máy
        if account.has_details:                           # ◄ chỉ kết luận khi có dữ liệu thật
            lines.append("Đăng nhập gần nhất: "           # ◄ dòng lần đăng nhập gần nhất
                         + (format_moment(account.last_login_at) or "chưa đăng nhập lần nào"))  # ◄ chuỗi rỗng nghĩa là chưa từng đăng nhập
            if account.created_at is not None:            # ◄ có ngày tạo
                lines.append(f"Tạo lúc: {format_moment(account.created_at)}")  # ◄ thêm dòng ngày tạo
            if account.phone_number:                      # ◄ có số điện thoại trong hồ sơ
                lines.append(f"Điện thoại: {account.phone_number}")  # ◄ thêm dòng điện thoại
            if account.has_local_password is False:       # ◄ `is False` chứ không phải `not`: giá trị `None` nghĩa là không biết
                lines.append("Chưa có mật khẩu nội bộ (đăng nhập bằng Google)")  # ◄ tài khoản chỉ đăng nhập qua Google
        self.detail_name.configure(text=name)             # ◄ tên ở nhãn đậm
        self.detail_info.configure(text="\n".join(lines))  # ◄ ghép các dòng thành một nhãn nhiều dòng
```

### Dòng 760–796 — `get_info_all_user()`: nạp danh sách ở luồng nền

```python
    # ------------------------------------------------------------------
    # Tải danh sách tài khoản
    # ------------------------------------------------------------------
    def get_info_all_user(self, silent: bool = False):    # ◄ nút "Làm mới", `on_show()` và các thao tác thành công đều gọi
        """
        Nạp danh sách tài khoản từ CSDL và hiển thị lên bảng.
        silent=True (tự nạp khi mở trang): không bật màn hình chờ, lỗi chỉ ghi ở dòng trạng thái.
        """
        if not silent:                                    # ◄ lượt tự nạp lúc mở trang không qua đây: `on_show()` đã tự nạp khung phiên
            # Bấm "Làm mới" hoặc vừa thao tác xong với một tài khoản (khóa, đổi quyền, đăng xuất mọi thiết bị...):
            # phiên đăng nhập cũng có thể vừa đổi theo
            self.sessions_panel.reload()                  # ◄ nạp lại danh sách phiên ở luồng nền, không chờ
        if self._loading:                                 # ◄ không chạy hai lượt nạp song song
            # Đang nạp dở (ví dụ lượt tự nạp lúc mở trang) mà dữ liệu vừa thay đổi: ghi nhớ để nạp thêm
            # một lượt nữa, vì lượt đang chạy có thể đã đọc CSDL TRƯỚC thay đổi đó.
            self._reload_pending = True                   # ◄ ghi nhớ yêu cầu, `finished()` sẽ xử lý
            return                                        # ◄ lượt hiện tại vẫn chạy tiếp
        self._loading = True                              # ◄ bắt đầu một lượt
        self._reload_pending = False                      # ◄ yêu cầu tới từ đây trở đi mới cần nạp thêm
        self.refresh_button.configure(state="disabled")   # ◄ khóa nút "Làm mới"
        # ◄ báo đang nạp
        self.summary_label.configure(text="Đang nạp danh sách tài khoản…", text_color=SECONDARY_TEXT)

        def finished() -> None:                           # ◄ chạy trên luồng giao diện, dù thành công hay lỗi
            self._loading = False                         # ◄ cho phép lượt mới
            self.refresh_button.configure(state="normal")  # ◄ mở lại nút
            if self._reload_pending:                      # ◄ có người yêu cầu trong lúc nạp dở
                self.get_info_all_user(silent=True)       # ◄ nạp thêm một lượt lặng lẽ

        # Truy vấn trong luồng nền, kết quả trả về luồng giao diện
        self.run_async(                                   # ◄ trả về ngay, không chờ SQL
            self.db.get_information_all_user,             # ◄ truyền HÀM, không có dấu ngoặc: luồng nền mới là nơi gọi nó
            on_success=lambda result: self.process_data_all_user(result, silent=silent),  # ◄ kết quả về tới luồng giao diện
            on_error=lambda error: self._on_load_error(error, silent=silent),  # ◄ có ngoại lệ trong luồng nền
            on_done=finished,                             # ◄ luôn chạy cuối cùng
            loading=not silent,                           # ◄ nạp lặng lẽ thì không che màn hình
            name="LoadAccounts",                          # ◄ tên tác vụ, hiện trong nhật ký
        )
```

**Vì sao cần `_reload_pending`.** Giả sử trang đang tự nạp thì quản trị viên tạo xong một tài khoản. Lượt nạp có thể đã đọc CSDL trước khi tài khoản đó tồn tại. Nếu bỏ qua yêu cầu nạp lại, bảng sẽ thiếu dòng mới.

### Dòng 798–825 — Xử lý lỗi nạp và kết quả nạp

```python
    def _on_load_error(self, error: BaseException, silent: bool = False) -> None:  # ◄ lỗi ném ra từ luồng nền
        self._show_load_failure(f"Xảy ra lỗi: {error}. \nVui lòng thử lại sau.", silent)  # ◄ gói thành câu thông báo

    def _show_load_failure(self, message: str, silent: bool) -> None:  # ◄ dùng chung cho ngoại lệ và kết quả báo thất bại
        """Không nạp được danh sách: báo ở dòng trạng thái, và bằng hộp thoại nếu người dùng tự bấm nạp."""
        # ◄ dòng trạng thái luôn được cập nhật
        self.summary_label.configure(text="Không nạp được danh sách tài khoản. Bấm \"Làm mới\" để thử lại.",
                                     text_color=("#b91c1c", "#f87171"))  # ◄ chữ đỏ
        # Lượt nạp lại sau một thao tác (kích hoạt, đổi quyền...) mà thất bại: các nút thao tác vẫn đang bị
        # khóa từ lúc bấm. Mở lại theo dòng đang chọn, nếu không chúng kẹt tới khi người dùng chọn dòng khác.
        self._refresh_action_buttons()                    # ◄ còn dòng đang chọn thì mở nút, không thì giữ khóa
        if not silent:                                    # ◄ người dùng tự bấm nạp thì cần phản hồi rõ
            self.show_error("Lỗi truy vấn", message)      # ◄ hộp thoại lỗi

    def process_data_all_user(self, result, silent: bool = False):  # ◄ nhận dict chuẩn của `MyDatabase`
        """
        Hiển thị dữ liệu người dùng lên treeview (chạy trên luồng giao diện)
        """
        if not isinstance(result, dict) or result.get("success") is not True:  # ◄ `MyDatabase` thường báo lỗi bằng dict, không ném ngoại lệ
            message = result.get("message") if isinstance(result, dict) else None  # ◄ lấy câu báo lỗi nếu có
            # ◄ báo lỗi, có câu dự phòng
            self._show_load_failure(message or "Không thể truy vấn dữ liệu người dùng từ CSDL.", silent)
            return                                        # ◄ giữ nguyên bảng và số liệu cũ

        self._all_accounts = build_accounts(result)       # ◄ thay toàn bộ dữ liệu gốc
        self._loaded_at = datetime.now()                  # ◄ giờ máy, để hiện "cập nhật lúc"
        self._loaded_once = True                          # ◄ các lần mở trang sau không tự nạp nữa
        for key, value in summarize(self._all_accounts).items():  # ◄ năm số liệu
            self.tiles[key].set_value(value)              # ◄ khóa của `summarize()` trùng khóa của `self.tiles`
        self._apply_filters()                             # ◄ vẽ lại bảng theo bộ lọc đang đặt
```

### Dòng 827–850 — `set_filters()`, `_clear_search()`, `_matches()`

```python
    # ------------------------------------------------------------------
    # Tìm kiếm, lọc, sắp xếp
    # ------------------------------------------------------------------
    def set_filters(self, status: str, role: str) -> None:  # ◄ lệnh của các ô số liệu
        """Đặt hai ô lọc (dùng khi bấm một ô số liệu) rồi lọc lại bảng."""
        self.status_filter.set(status)                    # ◄ `set()` không tự kích hoạt `command` của ô chọn
        self.role_filter.set(role)                        # ◄ nên phải lọc bằng tay ở dòng dưới
        self._apply_filters()                             # ◄ lọc một lần cho cả hai thay đổi

    def _clear_search(self) -> None:                      # ◄ phím Esc trong ô tìm kiếm
        self.search_entry.delete(0, "end")                # ◄ xóa từ đầu tới cuối
        self._apply_filters()                             # ◄ hiện lại các dòng

    def _matches(self, account: SelectedAccount, keyword: str, status: str, role: str) -> bool:  # ◄ xét một tài khoản
        """Tài khoản có khớp từ khóa và hai ô lọc hiện tại không."""
        if status not in (ALL_STATUSES, account.status_text):  # ◄ hợp lệ khi ô lọc là "Tất cả" hoặc trùng trạng thái
            return False                                  # ◄ loại sớm, khỏi xử lý chữ
        if role not in (ALL_ROLES, account.role):         # ◄ tương tự với quyền
            return False                                  # ◄ không khớp quyền
        if not keyword:                                   # ◄ không gõ từ khóa
            return True                                   # ◄ qua hai bộ lọc là đủ
        # Mọi từ trong ô tìm kiếm đều phải xuất hiện trong tên hoặc email (không cần đúng thứ tự)
        haystack = fold_text(f"{account.username} {account.email} {account.full_name or ''}")  # ◄ gộp tên, email, họ tên rồi bỏ dấu
        return all(part in haystack for part in keyword.split())  # ◄ gõ "duc nguyen" vẫn tìm ra "Nguyễn Đức"
```

Bấm ô số liệu không xóa từ khóa tìm kiếm. Nếu ô tìm kiếm còn chữ, bảng có thể hiện ít dòng hơn con số trên ô.

### Dòng 852–877 — `_sort_value()` và `sort_by()`

```python
    def _sort_value(self, account: SelectedAccount):      # ◄ làm `key` cho hàm sắp xếp
        """Giá trị đem ra so sánh ở cột đang sắp xếp; None nếu ô đó trống."""
        column = self._sort_column                        # ◄ cột đang sắp xếp
        if column in ("Ngày kích hoạt", "Đăng nhập gần nhất"):  # ◄ cột ngày giờ: so bằng thời gian thật, không so bằng chữ
            moment = account.activated_at if column == "Ngày kích hoạt" else account.last_login_at  # ◄ chọn đúng trường
            return to_local(moment) if isinstance(moment, datetime) else None  # ◄ đưa về cùng dạng không múi giờ để so được
        # ◄ các cột chữ: tra trường tương ứng theo tên cột
        text = {
            "Người dùng": account.username, "Tài khoản": account.email,  # ◄ tên và email
            "Trạng thái": account.status_text, "Quyền hạn": account.role,  # ◄ trạng thái và quyền
        }.get(column)                                     # ◄ cột khác (hai cột ẩn) cho `None`
        return fold_text(text) if text not in (None, "") else None  # ◄ bỏ dấu để "Đức" đứng gần "Duy", không bị đẩy xuống sau "Z"

    def sort_by(self, column: str) -> None:               # ◄ lệnh của tiêu đề cột
        """Bấm tiêu đề cột: sắp xếp tăng dần; bấm lần nữa: giảm dần; lần thứ ba: về thứ tự ban đầu."""
        if self._sort_column != column:                   # ◄ bấm sang cột khác
            self._sort_column, self._sort_descending = column, False  # ◄ bắt đầu bằng tăng dần
        elif not self._sort_descending:                   # ◄ cùng cột, đang tăng
            self._sort_descending = True                  # ◄ chuyển sang giảm
        else:                                             # ◄ cùng cột, đang giảm
            self._sort_column, self._sort_descending = None, False  # ◄ trả về thứ tự của CSDL
        for name in ACCOUNT_TABLE_COLUMN_LIST:            # ◄ cập nhật mọi tiêu đề để xóa mũi tên cũ
            arrow = ""                                    # ◄ cột thường không có mũi tên
            if name == self._sort_column:                 # ◄ cột đang sắp xếp
                arrow = " ▼" if self._sort_descending else " ▲"  # ◄ xuống = giảm dần, lên = tăng dần
            self.treeview_account.heading(name, text=name + arrow)  # ◄ chỉ đổi chữ, mã cột giữ nguyên
        self._apply_filters()                             # ◄ vẽ lại bảng theo thứ tự mới
```

### Dòng 879–889 — `visible_accounts()`: những dòng được phép hiển thị

```python
    def visible_accounts(self) -> List[SelectedAccount]:  # ◄ dùng chung cho bảng và xuất CSV, nên hai nơi luôn khớp nhau
        """Các tài khoản khớp ô tìm kiếm + bộ lọc, theo thứ tự sắp xếp đang chọn."""
        keyword = fold_text(self.search_entry.get().strip())  # ◄ bỏ dấu từ khóa một lần, dùng cho mọi dòng
        status, role = self.status_filter.get(), self.role_filter.get()  # ◄ giá trị hiện tại của hai ô lọc
        # ◄ tạo danh sách mới, giữ nguyên `_all_accounts`
        accounts = [account for account in self._all_accounts if self._matches(account, keyword, status, role)]
        if self._sort_column is not None:                 # ◄ không sắp xếp thì giữ thứ tự CSDL (mới tạo đứng trước)
            filled = [account for account in accounts if self._sort_value(account) is not None]  # ◄ dòng có giá trị ở cột này
            empty = [account for account in accounts if self._sort_value(account) is None]  # ◄ dòng trống, tách riêng vì `None` không so sánh được
            filled.sort(key=self._sort_value, reverse=self._sort_descending)  # ◄ chỉ sắp xếp phần có giá trị
            accounts = filled + empty       # Dòng thiếu giá trị luôn nằm cuối, dù tăng hay giảm dần
        return accounts                                   # ◄ danh sách cuối cùng
```

### Dòng 891–924 — `_apply_filters()`: vẽ lại bảng

```python
    def _apply_filters(self) -> None:                     # ◄ mọi thay đổi về lọc, sắp xếp, dữ liệu đều kết thúc ở đây
        """Vẽ lại bảng theo ô tìm kiếm, bộ lọc và cột sắp xếp; giữ nguyên dòng đang chọn nếu còn hiển thị."""
        self.cancel_debounce("filter")                    # ◄ đã lọc ngay thì bỏ lượt lọc đang chờ của ô tìm kiếm
        accounts = self.visible_accounts()                # ◄ các dòng cần hiện
        # Mã của tài khoản đang chọn: vẽ lại bảng xong thì chọn lại đúng dòng đó
        keep_user_id = self._selected.user_id if self._selected is not None else None  # ◄ nhớ theo `UserId`, vì mã dòng của bảng sẽ đổi

        treeview = self.treeview_account                  # ◄ tên ngắn
        self._accounts.clear()                            # ◄ quên ánh xạ cũ
        children = treeview.get_children()                # ◄ mọi dòng đang có
        if children:                                      # ◄ bảng trống thì không cần xóa
            treeview.delete(*children)                    # ◄ xóa một lần cho nhanh

        reselect_item = None                              # ◄ dòng mới ứng với tài khoản đang chọn
        for account in accounts:                          # ◄ chèn từng tài khoản
            last_login = format_moment(account.last_login_at)  # ◄ chuỗi rỗng nếu không có
            if not last_login and account.has_details:    # ◄ chắc chắn là chưa đăng nhập, không phải thiếu dữ liệu
                last_login = "Chưa đăng nhập"             # ◄ ghi rõ thay vì để trống
            # Thứ tự giá trị trùng với ACCOUNT_TABLE_COLUMN_LIST trong utils/constants.py
            # ◄ đủ tám giá trị, kể cả hai cột ẩn
            values = (account.user_id, account.username, account.email, account.status_text,
                      format_moment(account.activated_at), account.role, account.auth_version, last_login)
            # Tài khoản chưa đăng nhập được (chờ kích hoạt / đã khóa) tô đỏ để admin chú ý
            # ◄ `None` đổi thành chuỗi rỗng để bảng không hiện chữ "None"
            item_id = treeview.insert("", "end", values=["" if value is None else value for value in values],
                                      tags=('' if account.active else 'missing',))  # ◄ thẻ `missing` tô chữ đỏ
            self._accounts[item_id] = account             # ◄ nối mã dòng với tài khoản
            if keep_user_id is not None and account.user_id == keep_user_id:  # ◄ đúng tài khoản đang chọn trước đó
                reselect_item = item_id                   # ◄ nhớ mã dòng mới

        if reselect_item is not None:                     # ◄ tài khoản còn trong kết quả lọc
            treeview.selection_set(reselect_item)         # ◄ chọn lại
            treeview.see(reselect_item)                   # ◄ cuộn tới để nhìn thấy
        # Cập nhật ngay trạng thái nút/khung chi tiết (sự kiện <<TreeviewSelect>> tới chậm hơn một nhịp)
        self.on_treeview_select()                         # ◄ đọc lại lựa chọn; bị lọc mất thì `_selected` thành `None`
        self._update_summary(len(accounts))               # ◄ cập nhật dòng "Hiển thị x/y"
```

Sau khi nạp lại, `on_treeview_select()` gán `_selected` bằng bản ghi MỚI của cùng tài khoản. Nhờ đó khung chi tiết và `auth_version` luôn theo dữ liệu vừa nạp. Tài khoản đã xóa thì tự động bị bỏ chọn.

### Dòng 926–939 — `_update_summary()`: dòng trạng thái phía trên bảng

```python
    def _update_summary(self, shown: int) -> None:        # ◄ `shown` là số dòng sau khi lọc
        """Dòng trạng thái phía trên bảng: đang hiển thị bao nhiêu tài khoản, nạp lúc nào."""
        total = len(self._all_accounts)                   # ◄ tổng số chưa lọc
        if not self._loaded_once:                         # ◄ chưa nạp thành công lần nào
            text = "Chưa nạp danh sách tài khoản."
        elif total == 0:                                  # ◄ nạp được nhưng CSDL chưa có ai
            text = "Chưa có tài khoản nào."
        elif shown == 0:                                  # ◄ có dữ liệu nhưng bộ lọc loại hết
            text = f"Không có tài khoản nào khớp bộ lọc (tổng {total})."  # ◄ nhắc tổng số để biết nguyên nhân là bộ lọc
        else:
            text = f"Hiển thị {shown}/{total} tài khoản"  # ◄ trường hợp thường gặp
        if self._loaded_once and self._loaded_at is not None:  # ◄ có giờ nạp
            text += f"  •  cập nhật lúc {self._loaded_at:%H:%M:%S}"  # ◄ phần sau dấu `:` là định dạng giờ:phút:giây
        self.summary_label.configure(text=text, text_color=SECONDARY_TEXT)  # ◄ trả lại màu xám, vì lần lỗi trước có thể đã đổi sang đỏ
```

### Dòng 941–978 — `export_accounts()`: xuất CSV

```python
    # ------------------------------------------------------------------
    # Xuất danh sách ra tệp CSV
    # ------------------------------------------------------------------
    def export_accounts(self, path: Optional[str] = None) -> Optional[str]:  # ◄ tham số `path` giúp kiểm thử không phải mở hộp thoại
        """
        Ghi các tài khoản ĐANG HIỂN THỊ (sau khi lọc) ra tệp CSV. Không truyền `path` thì hỏi nơi lưu.
        Trả về đường dẫn đã ghi, hoặc None nếu người dùng hủy / không có gì để xuất / ghi lỗi.
        """
        accounts = self.visible_accounts()                # ◄ đúng những dòng đang thấy, đúng thứ tự
        if not accounts:                                  # ◄ không có gì để ghi
            # ◄ giải thích lý do
            self.show_warning("Xuất CSV", "Không có tài khoản nào để xuất. Hãy nạp danh sách hoặc bỏ bớt bộ lọc.")
            return None                                   # ◄ báo cho nơi gọi là không có tệp
        if path is None:                                  # ◄ chạy từ nút bấm
            path = filedialog.asksaveasfilename(          # ◄ hộp thoại "Lưu thành" của Windows, tự hỏi khi trùng tên
                # ◄ tự thêm đuôi `.csv` nếu người dùng không gõ
                parent=self._dialog_parent(), title="Lưu danh sách tài khoản", defaultextension=".csv",
                initialfile=f"tai_khoan_{datetime.now():%Y%m%d_%H%M}.csv",  # ◄ tên gợi ý có ngày giờ, khó trùng
                filetypes=[("Tệp CSV (mở bằng Excel)", "*.csv"), ("Mọi tệp", "*.*")])  # ◄ các loại tệp cho chọn
            if not path:                                  # ◄ người dùng bấm Hủy
                return None                               # ◄ thoát lặng lẽ
        # ◄ tiêu đề tám cột; có mã tài khoản và ngày tạo, hai thứ không hiện trong bảng
        header = ["Mã tài khoản", "Người dùng", "Tài khoản", "Trạng thái", "Quyền hạn",
                  "Ngày kích hoạt", "Đăng nhập gần nhất", "Ngày tạo"]
        try:
            # utf-8-sig: có dấu BOM để Excel nhận đúng tiếng Việt khi mở thẳng tệp
            # ◄ `newline=""` để module csv tự lo xuống dòng, nếu không Windows sẽ chèn dòng trống xen kẽ
            with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)               # ◄ bộ ghi CSV, ngăn cột bằng dấu phẩy
                writer.writerow(header)                   # ◄ dòng tiêu đề
                for account in accounts:                  # ◄ mỗi tài khoản một dòng
                    writer.writerow([csv_safe(value) for value in (  # ◄ mọi ô đều qua `csv_safe()`
                        # ◄ năm cột chữ
                        account.user_id, account.username, account.email, account.status_text, account.role,
                        format_moment(account.activated_at), format_moment(account.last_login_at),  # ◄ giờ máy, giống trên bảng
                        format_moment(account.created_at))])  # ◄ ngày tạo
        except OSError as exc:                            # ◄ tệp đang mở trong Excel, hết quyền ghi, đầy đĩa...
            logger.error("Không ghi được tệp CSV %s: %s", path, exc)  # ◄ ghi lại nguyên nhân
            self.show_error("Xuất CSV", f"Không ghi được tệp:\n{path}\n\n{exc}")  # ◄ báo cho người dùng kèm đường dẫn
            return None                                   # ◄ báo thất bại
        logger.info("Đã xuất %d tài khoản ra tệp CSV", len(accounts))  # ◄ chỉ ghi số lượng, không ghi danh sách
        self.show_info("Xuất CSV", f"Đã xuất {len(accounts)} tài khoản ra:\n{path}")  # ◄ báo thành công
        return path                                       # ◄ đường dẫn đã ghi
```

Việc ghi tệp chạy ngay trên luồng giao diện. Vài nghìn dòng vẫn rất nhanh, nhưng lưu vào ổ mạng chậm thì cửa sổ có thể khựng trong lúc ghi.

### Dòng 980–994 — `open_create_account_dialog()`: mở hộp thoại, mỗi lúc một cái

```python
    # ------------------------------------------------------------------
    # Tạo tài khoản
    # ------------------------------------------------------------------
    def open_create_account_dialog(self) -> None:         # ◄ lệnh của nút "+ Tạo tài khoản"
        """Mở hộp thoại "Tạo tài khoản" (mỗi lúc chỉ một hộp thoại)."""
        dialog = self._create_dialog                      # ◄ hộp thoại đã tạo trước đó, có thể đã đóng
        if dialog is not None:                            # ◄ từng mở rồi
            try:                                          # ◄ hỏi Tk về một cửa sổ có thể đã hủy
                if dialog.winfo_exists():                 # ◄ cửa sổ còn tồn tại
                    dialog.lift()                         # ◄ đưa lên trên
                    dialog.focus_force()                  # ◄ trả bàn phím cho nó
                    return                                # ◄ không mở thêm cái thứ hai
            except TclError:                              # ◄ cửa sổ đã bị hủy
                pass                                      # ◄ coi như chưa có, tạo mới bên dưới
        self._create_dialog = CreateAccountDialog(self, on_submit=self.create_account)  # ◄ khi gửi biểu mẫu, hộp thoại gọi `create_account()`
```

### Dòng 996–1015 — `_create_account_work()`: ba bước CSDL ở luồng nền

```python
    def _create_account_work(self, values: Dict[str, Any]) -> Tuple[bool, str]:  # ◄ không đụng widget nào trong hàm này
        """
        Chạy trong LUỒNG NỀN: tạo tài khoản (luôn là quyền User), rồi kích hoạt và cấp quyền nếu được yêu cầu.
        Trả (thành công?, ghi chú). Tài khoản đã tạo mà bước sau lỗi vẫn là thành công, kèm ghi chú việc còn dở.
        """
        email = values["email"]                           # ◄ dùng cho cả ba bước
        created = self.db.create_new_user(username=values["username"], email=email,  # ◄ bước 1: tạo tài khoản, tầng CSDL tự băm mật khẩu
                                          password=values["password"])  # ◄ mật khẩu gốc chỉ nằm trong bộ nhớ, không ghi log
        if not created.get("success"):                    # ◄ trùng email, mất kết nối...
            return False, str(created.get("message") or "Không tạo được tài khoản.")  # ◄ dừng hẳn: chưa có gì được tạo
        notes = []                                        # ◄ gom các việc phụ bị lỗi
        if values["activate"]:                            # ◄ bước 2, nếu có đánh dấu "Kích hoạt ngay"
            activated = self.db.activate_user(email=email, activate=True)  # ◄ tài khoản mới mặc định ở trạng thái chờ kích hoạt
            if not activated.get("success"):              # ◄ lỗi ở bước này không làm mất tài khoản đã tạo
                notes.append(f"chưa kích hoạt được ({activated.get('message') or 'lỗi không rõ'})")  # ◄ ghi chú để quản trị viên làm lại bằng tay
        if values["role"] != PERMISSION["USER"]:          # ◄ bước 3, chỉ cần khi quyền khác User
            changed = self.db.change_role_user(privilege=values["role"], email=email)  # ◄ đổi quyền sau khi tạo
            if not changed.get("success"):                # ◄ lỗi đổi quyền
                # ◄ cũng chỉ ghi chú
                notes.append(f"chưa cấp được quyền {values['role']} ({changed.get('message') or 'lỗi không rõ'})")
        return True, "; ".join(notes)                     # ◄ thành công, kèm ghi chú (rỗng nếu trọn vẹn)
```

**Vì sao tách ba bước.** `create_new_user()` chỉ cho phép quyền User và ném `ValueError` với quyền khác. Ba bước là ba giao dịch riêng, không hoàn tác cùng nhau. Vì vậy trường hợp "tạo được nhưng chưa cấp quyền" phải được báo rõ.

### Dòng 1017–1054 — `create_account()`: gửi việc và báo kết quả

```python
    def create_account(self, values: Dict[str, Any]) -> None:  # ◄ hộp thoại gọi, trên luồng giao diện
        """Hộp thoại gửi biểu mẫu hợp lệ: tạo tài khoản ở luồng nền rồi nạp lại danh sách."""
        dialog = self._create_dialog                      # ◄ giữ tham chiếu riêng cho các hàm lồng nhau bên dưới
        if dialog is not None:                            # ◄ kiểm thử có thể gọi thẳng hàm này mà không có hộp thoại
            dialog.set_busy(True)                         # ◄ khóa nút, đổi chữ thành "Đang tạo…"

        def report_failure(message: str) -> None:         # ◄ dùng chung cho hai kiểu thất bại
            # Hộp thoại còn mở: báo ngay trong hộp thoại để người dùng sửa và bấm lại.
            # Người dùng đã đóng hộp thoại trong lúc chờ: báo bằng hộp thoại lỗi thông thường.
            if dialog is not None and dialog.is_open:     # ◄ người dùng vẫn đang chờ ở hộp thoại
                dialog.set_busy(False)                    # ◄ mở lại nút
                dialog.set_status(message)                # ◄ nội dung đã gõ còn nguyên, chỉ cần sửa rồi gửi lại
            else:                                         # ◄ hộp thoại đã đóng
                self.show_error("Tạo tài khoản", message)  # ◄ hiện hộp thoại lỗi riêng

        def on_success(outcome: Tuple[bool, str]) -> None:  # ◄ chạy trên luồng giao diện
            created, note = outcome                       # ◄ tách cặp (thành công?, ghi chú)
            if not created:                               # ◄ CSDL từ chối
                report_failure(note)                      # ◄ `note` lúc này là câu báo lỗi
                return                                    # ◄ giữ hộp thoại mở
            logger.info("Quản trị viên đã tạo tài khoản mới với quyền %s", values["role"])  # ◄ ghi quyền, không ghi email hay mật khẩu
            # Đóng đúng hộp thoại ĐÃ GỬI yêu cầu này. Người dùng có thể đã đóng nó rồi mở một hộp thoại mới
            # trong lúc chờ: không được đóng nhầm hộp thoại mới đang nhập dở.
            self._close_create_dialog(dialog)             # ◄ đóng hộp thoại trước khi hiện thông báo
            message = f"Đã tạo tài khoản {values['email']}."  # ◄ câu chính
            if note:                                      # ◄ còn việc dở
                self.show_warning("Tạo tài khoản", f"{message}\nLưu ý: {note}.")  # ◄ cảnh báo kèm việc cần làm tiếp
            else:                                         # ◄ trọn vẹn
                self.show_info("Tạo tài khoản", message)  # ◄ thông báo thường
            self.get_info_all_user()                      # ◄ nạp lại để thấy dòng mới

        def on_error(error: BaseException) -> None:       # ◄ `func` ném ngoại lệ
            # ValueError từ tầng CSDL là lỗi nhập liệu (email sai dạng, tên quá dài...)
            report_failure(str(error) or "Không tạo được tài khoản.")  # ◄ câu của `ValueError` đã là tiếng Việt; có câu dự phòng khi rỗng

        self.run_async(self._create_account_work, values, on_success=on_success, on_error=on_error,  # ◄ `values` được chuyển làm tham số cho `_create_account_work`
                       name="CreateAccount")              # ◄ không bật màn hình chờ vì hộp thoại đã báo "Đang tạo…"

```

`dialog` được giữ lại từ lúc gửi yêu cầu, nên `report_failure()` và `on_success()` luôn nói tới đúng hộp thoại đó, dù `self._create_dialog` đã trỏ sang hộp thoại khác.

### Dòng 1055–1063 — `_close_create_dialog()`: đóng đúng hộp thoại

```python
    # ◄ `create_account()` gọi kèm `dialog`; `cleanup()` gọi không đối số
    def _close_create_dialog(self, dialog: Optional[CreateAccountDialog] = None) -> None:
        """Đóng hộp thoại tạo tài khoản: `dialog` nếu được chỉ rõ, không thì hộp thoại đang mở."""
        if dialog is None or dialog is self._create_dialog:  # ◄ cần đóng chính hộp thoại trang đang ghi nhớ
            dialog, self._create_dialog = self._create_dialog, None  # ◄ lấy ra rồi xóa tham chiếu trong một lệnh
        if dialog is not None:                            # ◄ có thể chưa từng mở
            try:
                dialog.close()                            # ◄ gọi lại lần nữa vẫn an toàn
            except TclError:                              # ◄ cửa sổ đã bị hủy theo cửa sổ chính
                pass                                      # ◄ không còn gì để đóng
```

Tình huống mà tham số `dialog` xử lý: người dùng bấm "Tạo", đóng hộp thoại trong lúc chờ rồi mở hộp thoại mới và gõ dở. Lần tạo cũ thành công thì chỉ hộp thoại cũ được đóng (gọi lại vẫn an toàn); hộp thoại mới và tham chiếu `self._create_dialog` của nó còn nguyên.

### Dòng 1065–1093 — `_run_account_action()`: khuôn chung cho thao tác với tài khoản

```python
    # ------------------------------------------------------------------
    # Thao tác với tài khoản đang chọn
    # ------------------------------------------------------------------
    def _run_account_action(self, work: Callable[[], Any], *, success_message: str,  # ◄ `work` là hàm không tham số, chạy ở luồng nền
                            error_prefix: str, on_completed: Optional[Callable[[], None]] = None):  # ◄ `on_completed`: việc thêm khi thành công, như xóa ô mật khẩu
        """
        Chạy một thao tác CSDL với tài khoản trong luồng nền rồi báo kết quả.
        `work` trả về dict kết quả chuẩn của MyDatabase ({"success": ..., "message": ...}).
        Thành công thì nạp lại danh sách; dòng đang chọn được giữ nguyên (xem _apply_filters).
        """
        self._set_action_buttons("disabled")              # ◄ khóa cả bảy nút, tránh bấm hai lần

        def on_success(result):                           # ◄ chạy trên luồng giao diện
            if isinstance(result, dict) and result.get("success"):  # ◄ CSDL xác nhận thành công
                if on_completed is not None:              # ◄ chỉ nút đổi mật khẩu dùng tới
                    on_completed()                        # ◄ xóa mật khẩu vừa gõ khỏi màn hình
                self.show_info("Thành công", success_message)  # ◄ người dùng bấm OK thì mới chạy tiếp
                # Cập nhật lại dữ liệu trên Treeview
                self.get_info_all_user()                  # ◄ bảng vẽ lại xong thì nút được mở lại trong `_apply_filters()`
                return                                    # ◄ xong nhánh thành công
            message = result.get("message") if isinstance(result, dict) else None  # ◄ câu báo lỗi từ `MyDatabase`
            # ◄ báo lỗi; tiêu đề ghi "Lỗi kết nối" cho mọi loại lỗi CSDL
            self.show_error("Lỗi kết nối", f"{message or 'Không thể xử lý yêu cầu'}.\nVui lòng thử lại sau.")
            self._refresh_action_buttons()                # ◄ mở lại nút để thử lại

        def on_error(error):                              # ◄ `work` ném ngoại lệ, ví dụ dữ liệu không hợp lệ
            self.show_error("Lỗi kết nối", f"{error_prefix}: {error}.\nVui lòng thử lại sau.")  # ◄ câu mở đầu riêng của từng thao tác
            self._refresh_action_buttons()                # ◄ mở lại nút

        self.run_async(work, on_success=on_success, on_error=on_error, loading=True)  # ◄ màn hình chờ tự bật và tự tắt trước khi gọi `on_success`/`on_error`
```

Ở nhánh thành công, các nút sáng lại khi lượt nạp danh sách kết thúc: nạp được thì `_apply_filters()` mở, nạp lỗi (ví dụ mất mạng ngay sau khi thao tác xong) thì `_show_load_failure()` mở.

### Dòng 1095–1105 — `_block_self_action()`: chốt tự bảo vệ

```python
    def _block_self_action(self, account: SelectedAccount, action: str) -> bool:  # ◄ `action` là cụm động từ để ghép vào câu thông báo
        """
        Không cho quản trị viên tự khóa / xóa / hạ quyền / thu hồi phiên của CHÍNH tài khoản đang đăng nhập:
        làm vậy có thể khiến hệ thống không còn ai quản trị được. Trả True nếu đã chặn (và đã báo người dùng).
        """
        if not self._is_current_user(account):            # ◄ tài khoản của người khác
            return False                                  # ◄ cho phép làm tiếp
        self.show_warning("Không thực hiện được",         # ◄ là chính mình: giải thích lý do
                          # ◄ câu đầu nêu thao tác bị chặn
                          f"Bạn đang đăng nhập bằng chính tài khoản này nên không thể tự {action}.\n"
                          "Hãy nhờ một quản trị viên khác thực hiện.")  # ◄ gợi ý cách làm đúng
        return True                                       # ◄ nơi gọi thấy `True` thì dừng
```

Đây là chốt ở giao diện. Nó dựa vào email của phiên hiện tại; khi không có phiên (chạy thử riêng trang) thì không chặn gì.

### Dòng 1107–1115 — `_relogin_note()`: báo trước khi thao tác lên chính mình

```python
    def _relogin_note(self, account: SelectedAccount) -> str:  # ◄ `change_role_user()` và `change_password_user()` nối kết quả vào câu hỏi xác nhận
        """
        Câu thêm vào hộp xác nhận khi thao tác (đổi mật khẩu, đặt lại quyền) nhắm vào CHÍNH tài khoản đang đăng
        nhập: thao tác làm phiên hiện tại hết hiệu lực, phần mềm sẽ đưa người dùng về màn hình đăng nhập.
        """
        if not self._is_current_user(account):              # ◄ thao tác lên tài khoản của người khác: không thêm gì
            return ""                                       # ◄ chuỗi rỗng nối vào câu hỏi thì câu hỏi giữ nguyên
        return ("\n\nĐây là tài khoản bạn đang dùng: làm xong, phần mềm sẽ quay về màn hình đăng nhập "  # ◄ hai dấu xuống dòng: câu báo đứng thành đoạn riêng trong hộp thoại
                "và bạn phải đăng nhập lại.")
```

Đổi mật khẩu và đặt lại quyền đều làm CSDL tăng `AuthVersion`, nên phiên đang dùng của chính quản trị viên cũng hết hiệu lực. Bộ theo dõi phiên (`SessionWatcher`) sẽ đưa họ về màn hình đăng nhập trong vài giây. Câu này báo trước điều đó ngay trong hộp xác nhận, để quản trị viên không bị bất ngờ và có thể bấm "Cancel" nếu đang làm dở việc khác.

### Dòng 1117–1145 — `activate_account_user()`: kích hoạt hoặc khóa

```python
    def activate_account_user(self, activate=True):       # ◄ hai nút dùng chung hàm này
        """
        Nút bấm kích hoạt (activate=True) hoặc khóa (activate=False) tài khoản người dùng
        """
        account = self._require_selection()               # ◄ chụp tài khoản tại thời điểm bấm
        if account is None:                               # ◄ chưa chọn, đã được nhắc
            return                                        # ◄ dừng
        if not activate and self._block_self_action(account, "khóa tài khoản"):  # ◄ chỉ cấm tự KHÓA; tự kích hoạt thì vô hại
            return                                        # ◄ đã báo lý do
        action = "kích hoạt" if activate else "khóa"      # ◄ chữ ghép vào mọi câu bên dưới
        # Hiển popup xác nhận lại yêu cầu với người dùng
        if not self.ask_ok_cancel("Kích hoạt/ khóa tài khoản",  # ◄ hộp OK/Cancel
                                  # ◄ nêu tên để tránh nhầm người
                                  f"Bạn có chắc chắn muốn {action} tài khoản người dùng: {account.username}"):
            return                                        # ◄ người dùng bấm Cancel

        logger.info("Sử dụng chức năng %s tài khoản với người dùng: %s", action, account.username)  # ◄ lưu vết thao tác quản trị

        def work():                                       # ◄ chạy ở luồng nền: hai lượt gọi CSDL nối tiếp nhau
            result = self.db.activate_user(email=account.email, activate=activate, user_id=account.user_id)  # ◄ truyền cả `user_id` để procedure không phải tra lại theo email
            if activate and isinstance(result, dict) and result.get("success"):  # ◄ chỉ khi KÍCH HOẠT và đã thành công
                # Tài khoản đã được kích hoạt: thông báo "chờ kích hoạt" của các quản trị viên khác coi như xong
                app_notices.resolve_new_account(self.db, account.user_id)  # ◄ đánh dấu đã đọc cho mọi người nhận; không bao giờ ném lỗi
            return result                                 # ◄ kết quả của việc kích hoạt, không phải của việc dọn thông báo

        self._run_account_action(                         # ◄ giao cho khuôn chung
            work,                                         # ◄ hàm vừa định nghĩa ở trên
            success_message=f"Tài khoản {account.username} đã được {action} thành công",  # ◄ câu khi thành công
            error_prefix=f"Không thể {action} tài khoản người dùng",  # ◄ đầu câu khi lỗi
        )
```

**Dọn thông báo "chờ kích hoạt".** Khi có người tự đăng ký, mọi quản trị viên nhận thông báo "Tài khoản mới chờ kích hoạt" (xem [12f_luu_thong_bao.md](12f_luu_thong_bao.md)). Một người kích hoạt xong thì những người còn lại không cần mở thông báo đó nữa, nên `work()` gọi thêm `resolve_new_account()` để đánh dấu đã đọc cho tất cả. Việc dọn này thất bại (ví dụ CSDL chưa có bảng thông báo) cũng không ảnh hưởng: hàm trả `False` và `work()` vẫn trả kết quả của việc kích hoạt.

Procedure khóa đặt `IsActivate=0` và tăng `AuthVersion`, nên các phiên đang ghi nhớ của tài khoản đó cũng mất hiệu lực. Phần mềm đang mở bằng tài khoản đó ở máy khác quay về màn hình đăng nhập trong vòng `SESSION_CHECK_SECONDS` giây, kèm câu "Tài khoản của bạn đã bị khóa" (xem `src/services/session_watcher.py` trong [12b_xac_thuc.md](12b_xac_thuc.md)).

### Dòng 1147–1166 — `delete_account_user()`: xóa tài khoản

```python
    def delete_account_user(self):                        # ◄ lệnh của nút màu đỏ
        """
        Nút bấm xóa tài khoản người dùng
        """
        account = self._require_selection()               # ◄ tài khoản đang chọn
        if account is None:                               # ◄ chưa chọn
            return                                        # ◄ dừng
        if self._block_self_action(account, "xóa tài khoản"):  # ◄ không cho tự xóa mình
            return                                        # ◄ đã báo lý do
        if not self.ask_ok_cancel("Xóa tài khoản người dùng",  # ◄ luôn hỏi lại
                                  # ◄ nêu rõ tên
                                  f"Bạn có chắc chắn muốn xóa tài khoản người dùng: {account.username}\n"
                                  "Thao tác này không hoàn tác được."):  # ◄ nhấn mạnh hậu quả
            return                                        # ◄ người dùng đổi ý

        logger.info("Sử dụng chức năng xóa tài khoản với người dùng: %s", account.username)  # ◄ lưu vết
        self._run_account_action(                         # ◄ khuôn chung
            lambda: self.db.delete_account(email=account.email, user_id=account.user_id),  # ◄ xóa theo `UserId`, email chỉ dự phòng
            success_message=f"Tài khoản {account.username} đã được xóa khỏi CSDL.",  # ◄ câu khi thành công
            error_prefix="Không thể xóa tài khoản người dùng",  # ◄ đầu câu khi lỗi
        )
```

Procedure xóa vĩnh viễn. Hồ sơ và liên kết Google bị xóa theo nhờ khóa ngoại `ON DELETE CASCADE`; bảng khác có tham chiếu tới tài khoản thì có thể làm lệnh xóa bị từ chối.

### Dòng 1168–1192 — `change_role_user()`: đổi quyền

```python
    def change_role_user(self):                           # ◄ lệnh của nút "Thay đổi quyền"
        """
        Nút bấm thay đổi quyền hạn người dùng
        """
        account = self._require_selection()               # ◄ tài khoản đang chọn
        if account is None:                               # ◄ chưa chọn
            return                                        # ◄ dừng
        privilege = self.optionmenu_privilege_user.get()  # ◄ quyền ở ô chọn bên cạnh
        if privilege not in LIST_PERMISSION:              # ◄ phòng khi biến bị gán giá trị lạ
            self.show_error("Thay đổi quyền hạn", f"Quyền \"{privilege}\" không hợp lệ.")  # ◄ báo và không gọi CSDL
            return                                        # ◄ dừng
        # ◄ tự đặt lại thành Admin không bị coi là hạ quyền
        if privilege != PERMISSION["ADMIN"] and self._block_self_action(account, "hạ quyền của mình"):
            return                                        # ◄ tự hạ quyền thì bị chặn
        if not self.ask_ok_cancel(                        # ◄ hỏi lại
                "Thay đổi quyền hạn",                     # ◄ tiêu đề hộp thoại
                f"Bạn có chắc chắn muốn thay đổi quyền hạn người dùng: {account.username} thành {privilege}"  # ◄ nêu rõ tên và quyền mới
                + self._relogin_note(account)):           # ◄ đặt lại quyền Admin cho chính mình: thêm câu "bạn phải đăng nhập lại"
            return                                        # ◄ người dùng đổi ý

        logger.info("Sử dụng chức năng thay đổi quyền hạn người dùng: %s", account.username)  # ◄ lưu vết
        self._run_account_action(                         # ◄ khuôn chung
            # ◄ `change_role_user()` của tầng CSDL kiểm tra quyền thêm một lần nữa
            lambda: self.db.change_role_user(privilege=privilege, email=account.email, user_id=account.user_id),
            success_message=f"Đã thay đổi quyền hạn {account.username}.",  # ◄ câu khi thành công
            error_prefix="Không thể thay đổi quyền hạn người dùng",  # ◄ đầu câu khi lỗi
        )
```

Mỗi lần đổi quyền, CSDL tăng `AuthVersion`. Mọi phiên của tài khoản đó hết hiệu lực, kể cả khi quyền mới giống quyền cũ; phần mềm đang mở bằng tài khoản đó quay về màn hình đăng nhập sau vài giây, và lần đăng nhập lại nhận quyền mới.

### Dòng 1194–1219 — `revoke_sessions_user()`: đăng xuất mọi thiết bị

```python
    def revoke_sessions_user(self):                       # ◄ lệnh của nút "Đăng xuất mọi thiết bị"
        """
        Nút "Đăng xuất mọi thiết bị": thu hồi mọi phiên đăng nhập của tài khoản đang chọn
        (dùng khi người dùng mất máy, nghỉ việc, hoặc nghi lộ tài khoản). Tài khoản vẫn đăng nhập lại được.
        """
        account = self._require_selection()               # ◄ tài khoản đang chọn
        if account is None:                               # ◄ chưa chọn
            return                                        # ◄ dừng
        if not account.email:                             # ◄ hàm CSDL bên dưới chỉ nhận email, không nhận `UserId`
            # ◄ dữ liệu thiếu
            self.show_error("Lỗi dữ liệu", "Không thể xác định email của người dùng. Vui lòng thử lại sau.")
            return                                        # ◄ dừng
        if self._block_self_action(account, "thu hồi phiên của mình (hãy dùng nút Đăng xuất)"):  # ◄ muốn tự thoát thì dùng nút Đăng xuất
            return                                        # ◄ đã báo lý do
        if not self.ask_ok_cancel(                        # ◄ hỏi lại
                "Đăng xuất mọi thiết bị",                 # ◄ tiêu đề
                f"Thu hồi mọi phiên đăng nhập của {account.username}?\n\n"  # ◄ nêu tên
                f"Phần mềm đang mở bằng tài khoản này ở mọi máy sẽ quay về màn hình đăng nhập trong khoảng "  # ◄ nêu hậu quả với máy đang mở
                f"{SESSION_CHECK_SECONDS} giây; máy đang ghi nhớ đăng nhập sẽ phải đăng nhập lại."):  # ◄ con số lấy từ hằng số, không gõ tay
            return                                        # ◄ người dùng đổi ý

        # ◄ lưu vết
        logger.info("Sử dụng chức năng thu hồi mọi phiên đăng nhập của người dùng: %s", account.username)
        self._run_account_action(                         # ◄ khuôn chung
            lambda: self.db.revoke_all_sessions_by_email(account.email),  # ◄ tăng `AuthVersion` và ghi `RevokedAt` cho mọi phiên còn hiệu lực, trong cùng một giao dịch
            success_message=f"Đã thu hồi mọi phiên đăng nhập của {account.username}.",  # ◄ câu khi thành công
            error_prefix="Không thể thu hồi phiên đăng nhập",  # ◄ đầu câu khi lỗi
        )
```

**Nút này có đăng xuất ngay người đang dùng không.** Có, sau tối đa `SESSION_CHECK_SECONDS` giây (mặc định 5). Bản thân nút chỉ ghi vào CSDL. Phần còn lại do phần mềm ở máy kia làm: bộ theo dõi phiên (`SessionWatcher`) hỏi CSDL theo chu kỳ, thấy phiên của mình đã bị thu hồi thì đưa người dùng về màn hình đăng nhập và nói lý do. Trước khi có bộ theo dõi, phần mềm đang mở vẫn dùng tiếp được cho tới khi đóng; chỉ lần mở sau mới bị từ chối.

| Nút | Thu hồi | Phạm vi |
|---|---|---|
| "Đăng xuất mọi thiết bị" (hàm này) | Mọi phiên của tài khoản, và tăng `AuthVersion` | Dùng khi mất máy, nghỉ việc, nghi lộ tài khoản |
| "Đăng xuất thiết bị đã chọn" (khung phiên đăng nhập, `src/gui/home_sessions.py`) | Đúng một phiên, không tăng `AuthVersion` | Các máy khác của cùng tài khoản không bị ảnh hưởng |

### Dòng 1221–1251 — `change_password_user()`: hỏi lại và kiểm tra dữ liệu

```python
    def change_password_user(self):                       # ◄ lệnh của nút "Đổi mật khẩu"
        """
        Nút bấm thay đổi mật khẩu người dùng
        """
        account = self._require_selection()               # ◄ tài khoản đang chọn
        if account is None:                               # ◄ chưa chọn
            return                                        # ◄ dừng
        if not self.ask_ok_cancel("Thay đổi mật khẩu",    # ◄ ở đây hỏi xác nhận trước, kiểm tra ô nhập sau
                                  f"Bạn có chắc chắn muốn thay đổi mật khẩu người dùng: {account.username}"
                                  + self._relogin_note(account)):  # ◄ tự đổi mật khẩu của mình: thêm câu "bạn phải đăng nhập lại"
            return                                        # ◄ người dùng đổi ý

        new_password = self.input_change_password.get()   # ◄ đọc trên luồng giao diện, trước khi sang luồng nền
        new_password_again = self.input_change_password_again.get()  # ◄ ô nhập lại

        # Kiểm tra xem người dùng đã nhập mật khẩu mới hay chưa
        if not new_password or not new_password_again:    # ◄ một trong hai ô còn trống
            self.show_error("Lỗi nhập liệu", "Vui lòng nhập mật khẩu mới và xác nhận mật khẩu.")  # ◄ báo thiếu
            return                                        # ◄ dừng, chưa gọi CSDL
        # Kiểm tra xem mật khẩu mới và xác nhận mật khẩu có khớp nhau không
        if new_password != new_password_again:            # ◄ gõ nhầm
            self.show_error("Lỗi nhập liệu", "Mật khẩu không khớp. Vui lòng nhập lại.")  # ◄ báo không khớp
            return                                        # ◄ dừng
        if not account.email:                             # ◄ thiếu email
            # ◄ báo dữ liệu lỗi
            self.show_error("Lỗi dữ liệu", "Không thể xác định email của người dùng. Vui lòng thử lại sau.")
            return                                        # ◄ dừng
        try:                                              # ◄ giá trị từ CSDL có thể trống
            auth_version = int(account.auth_version)      # ◄ tầng CSDL đòi đúng kiểu `int`
        except (TypeError, ValueError):                   # ◄ `None` hoặc chữ không phải số
            # ◄ báo lỗi dữ liệu
            self.show_error("Lỗi dữ liệu", "Không thể xác định phiên bản xác thực của người dùng. Vui lòng thử lại sau.")
            return                                        # ◄ dừng
```

### Dòng 1253–1265 — `change_password_user()`: gửi mật khẩu mới

```python
        def clear_password_inputs():                      # ◄ chỉ chạy khi đổi thành công
            self.input_change_password.delete(0, "end")   # ◄ xóa ô thứ nhất
            self.input_change_password_again.delete(0, "end")  # ◄ xóa ô thứ hai

        logger.info("Sử dụng chức năng thay đổi mật khẩu người dùng: %s", account.username)  # ◄ chỉ ghi tên người dùng, không ghi mật khẩu
        self._run_account_action(                         # ◄ khuôn chung
            lambda: self.db.update_password_user(email=account.email, password=new_password,  # ◄ tầng CSDL băm mật khẩu bằng scrypt trước khi lưu
                                                 user_id=account.user_id,  # ◄ xác định đúng tài khoản
                                                 expected_auth_version=auth_version),  # ◄ phiên bản xác thực lúc nạp danh sách
            success_message=f"Đã thay đổi mật khẩu cho tài khoản {account.username}.",  # ◄ câu khi thành công
            error_prefix="Không thể thay đổi mật khẩu tài khoản người dùng",  # ◄ đầu câu khi lỗi
            on_completed=clear_password_inputs,           # ◄ thất bại thì giữ mật khẩu đã gõ để thử lại
        )
```

**Vì sao gửi `expected_auth_version`.** Nếu quản trị viên khác vừa đổi mật khẩu hoặc quyền của tài khoản này, phiên bản trong CSDL đã khác. Procedure sẽ từ chối thay vì ghi đè. Cách xử lý là bấm "Làm mới" rồi làm lại.

Đổi mật khẩu thành công cũng tăng `AuthVersion`, nên mọi phiên của tài khoản đó hết hiệu lực và phần mềm đang mở bằng tài khoản đó quay về màn hình đăng nhập sau vài giây. Nút này không chặn đổi mật khẩu của chính mình: hộp xác nhận báo trước (`_relogin_note()`), và sau khi đóng hộp thông báo thành công, quản trị viên được đưa về màn hình đăng nhập để đăng nhập bằng mật khẩu mới.

### Dòng 1267–1291 — Liên kết Google: tạo dịch vụ và bắt đầu thao tác

```python
    # ------------------------------------------------------------------
    # Liên kết tài khoản Google
    # ------------------------------------------------------------------
    def _get_google_service(self) -> GoogleAuthService:   # ◄ chỉ `start_link_account()` gọi
        if self._google_service is None:                  # ◄ lần bấm đầu tiên
            self._google_service = GoogleAuthService(     # ◄ tạo một lần rồi dùng lại
                client_secret_file=resource_path(GOOGLE_CLIENT_SECRET_FILE),  # ◄ trả `None` nếu thiếu tệp; lỗi sẽ được báo khi bắt đầu xác thực
                scopes=GOOGLE_OAUTH_SCOPES)               # ◄ các quyền cần xin
        return self._google_service                       # ◄ các lần sau dùng lại cùng đối tượng

    def start_link_account(self):                         # ◄ lệnh của nút "Liên kết Google"
        """
        Bắt đầu quá trình liên kết tài khoản Google với tài khoản nội bộ đang chọn.
        """
        if self._link_operation is not None:              # ◄ đang có một lần liên kết chưa xong
            return                                        # ◄ bỏ qua
        account = self._selected                          # ◄ chụp tài khoản lúc bấm
        if account is None or not account.email:          # ◄ cần email để ghi liên kết
            self.show_warning("Liên kết Google", "Hãy chọn tài khoản nội bộ trước.")  # ◄ nhắc chọn
            return                                        # ◄ dừng

        # Tạo một ID duy nhất cho thao tác hiện tại; khóa nút liên kết trong lúc chờ Google.
        operation = uuid.uuid4().hex                      # ◄ chuỗi 32 ký tự, không trùng giữa các lần bấm
        self._link_operation = operation                  # ◄ đánh dấu đây là thao tác hiện tại
        self.link_google_button.configure(state="disabled")  # ◄ khóa nút; các nút khác vẫn dùng được
```

### Dòng 1293–1313 — Liên kết Google: hai callback và khởi chạy OAuth

```python
        # Hai callback dưới chạy trong luồng OAuth -> chỉ chuyển kết quả về luồng giao diện.
        def on_success(info):                             # ◄ `info` là thông tin tài khoản Google
            self.ui(self._on_google_identity, operation, account, info)  # ◄ chuyển về luồng giao diện, kèm mã thao tác và tài khoản đã chụp

        def on_error(error):                              # ◄ hủy, quá giờ hoặc lỗi mạng
            logger.error("Xảy ra lỗi trong lúc liên kết Google: %s", error)  # ◄ ghi log ở luồng nào cũng được
            self.ui(self._on_google_error, operation, str(error))  # ◄ chỉ chuyển chuỗi thông báo

        try:                                              # ◄ việc khởi động có thể lỗi ngay
            started = self._get_google_service().start_login(  # ◄ trả về ngay sau khi tạo luồng OAuth
                on_success=on_success, on_error=on_error, timeout_seconds=120, port=0)  # ◄ chờ tối đa 120 giây; `port=0` để hệ điều hành chọn cổng trống
        except Exception as error:  # pylint: disable=broad-except  # ◄ bắt rộng vì lỗi có thể từ nhiều thư viện
            logger.error("Xảy ra lỗi trong lúc bắt đầu liên kết Google: %s", error)  # ◄ chi tiết nằm trong log
            self._finish_link(operation)                  # ◄ mở lại nút
            self.show_error("Liên kết Google", "Không khởi động được xác thực Google.")  # ◄ câu chung cho người dùng
            return                                        # ◄ dừng

        if started is False:                              # ◄ dịch vụ còn bận với lần xác thực trước
            self._finish_link(operation)                  # ◄ hủy đánh dấu thao tác này
            self.show_warning("Liên kết Google",          # ◄ báo cho người dùng
                              # ◄ gợi ý thử lại sau
                              "Lần xác thực Google trước chưa kết thúc. Vui lòng thử lại sau ít phút.")
```

### Dòng 1315–1325 — `_finish_link()` và `_on_google_error()`

```python
    def _finish_link(self, operation: str) -> None:       # ◄ mọi kết cục của thao tác đều qua đây
        """Kết thúc thao tác liên kết (nếu vẫn là thao tác hiện tại) và mở lại nút bấm."""
        if self._link_operation == operation:             # ◄ kết quả đến muộn của lần cũ không được xóa đánh dấu của lần mới
            self._link_operation = None                   # ◄ sẵn sàng cho lần sau
            self._refresh_action_buttons()                # ◄ mở lại nút nếu còn tài khoản được chọn

    def _on_google_error(self, operation: str, message: str) -> None:  # ◄ chạy trên luồng giao diện, do `self.ui` chuyển tới
        if self._link_operation != operation:             # ◄ thao tác đã bị hủy hoặc thay thế
            return                                        # ◄ bỏ qua lặng lẽ
        self._finish_link(operation)                      # ◄ kết thúc trước rồi mới báo
        self.show_error("Liên kết Google", f"Xảy ra lỗi trong lúc liên kết Google: {message}")  # ◄ `message` đã được dịch vụ Google lọc bớt chi tiết nhạy cảm
```

### Dòng 1327–1365 — `_on_google_identity()`: xác nhận rồi lưu liên kết

```python
    def _on_google_identity(self, operation: str, account: SelectedAccount, info) -> None:  # ◄ chạy trên luồng giao diện sau khi Google xác thực xong
        """
        Google đã xác thực xong: hiển thị hai tài khoản để người dùng kiểm tra trước khi lưu.
        """
        if self._link_operation != operation:             # ◄ không còn là thao tác hiện tại
            return                                        # ◄ bỏ qua
        google_id = info.get("sub") if isinstance(info, dict) else None  # ◄ `sub` là mã định danh cố định của tài khoản Google, không đổi khi đổi email
        if not isinstance(google_id, str) or not google_id:  # ◄ thiếu hoặc sai kiểu
            self._finish_link(operation)                  # ◄ kết thúc thao tác
            self.show_error("Liên kết Google", "Không nhận được định danh tài khoản Google.")  # ◄ báo lỗi
            return                                        # ◄ dừng

        google_email = info.get("email")                  # ◄ email chỉ để hiển thị và lưu kèm
        google_label = (google_email if isinstance(google_email, str) and google_email  # ◄ ưu tiên hiện email cho dễ nhận ra
                        else f"Google ID: {google_id}")   # ◄ không có email thì hiện mã

        accepted = self.ask_yes_no(                       # ◄ người dùng có thể đã chọn nhầm tài khoản Google trên trình duyệt
            "Xác nhận liên kết Google",                   # ◄ tiêu đề
            f"Tài khoản nội bộ:\n{account.email}\n\n"     # ◄ bên nội bộ
            f"Tài khoản Google:\n{google_label}\n\n"      # ◄ bên Google
            "Bạn có muốn liên kết hai tài khoản này không?",  # ◄ câu hỏi
        )

        # Hộp thoại chạy vòng lặp sự kiện lồng nhau -> phải kiểm tra lại sau khi nó đóng.
        if self._link_operation != operation or not self.is_alive:  # ◄ trong lúc hỏi, phiên có thể đã bị đăng xuất
            return                                        # ◄ trang không còn dùng được thì dừng
        if not accepted:                                  # ◄ người dùng chọn "No"
            self._finish_link(operation)                  # ◄ mở lại nút
            return                                        # ◄ không lưu gì

        self.run_async(                                   # ◄ sang luồng nền để ghi CSDL
            lambda: self.db.link_google_account(user_email=account.email, google_id=google_id,  # ◄ dùng tài khoản đã chụp lúc bấm nút, không phải dòng đang chọn hiện giờ
                                                google_email=google_email),  # ◄ email Google đi kèm
            on_success=lambda result: self._show_database_result(result, account),  # ◄ kèm tài khoản vừa liên kết, để nói đúng ai phải đăng nhập lại
            on_error=lambda _error: self._show_database_result(None),  # ◄ `None` dẫn vào nhánh "chưa xác nhận được"
            on_done=lambda: self._finish_link(operation),  # ◄ luôn mở lại nút
            loading=True,                                 # ◄ có màn hình chờ
            name="LinkGoogle",                            # ◄ tên tác vụ trong nhật ký
        )
```

Hộp thoại của Tk dừng hàm này lại nhưng vẫn xử lý sự kiện khác. Vì vậy điều kiện ở dòng 1331 phải được kiểm tra lại ở dòng 1351.

### Dòng 1367–1398 — `_show_database_result()`: đọc mã kết quả của procedure

```python
    def _show_database_result(self, result, account: Optional[SelectedAccount] = None):  # ◄ chạy trên luồng giao diện; `account` là `None` khi lời gọi CSDL ném lỗi
        """
        Hiển thị kết quả từ cơ sở dữ liệu sau khi cố gắng liên kết tài khoản Google với `account`.
        """
        if not isinstance(result, dict) or result.get("success") is not True:  # ◄ lỗi kết nối hoặc ngoại lệ
            self.show_error(                              # ◄ không khẳng định là thất bại
                "Liên kết Google",                        # ◄ tiêu đề
                # ◄ mất kết nối giữa chừng thì có thể đã lưu rồi; thử lại vẫn an toàn vì sẽ nhận `ALREADY_LINKED`
                "Chưa xác nhận được kết quả lưu liên kết. Hãy kiểm tra kết nối và thử lại với cùng tài khoản Google.")
            return                                        # ◄ dừng

        # Cột đầu tiên của dòng đầu tiên là mã kết quả do procedure trả về
        rows = result.get("data") or []                   # ◄ các dòng procedure trả về
        code = rows[0][0] if rows and rows[0] else None   # ◄ tránh lỗi chỉ số khi kết quả trống

        if code == "LINKED":                              # ◄ vừa liên kết xong
            # Procedure tăng AuthVersion của tài khoản khi liên kết: mọi phiên đăng nhập đã cấp trước đó hết hiệu
            # lực, phần mềm đang mở bằng tài khoản đó tự quay về màn hình đăng nhập (services/session_watcher.py).
            # Phải nói trước điều này, nếu không người dùng bị đưa ra mà không biết vì sao.
            if account is not None and self._is_current_user(account):  # ◄ quản trị viên vừa liên kết cho chính mình
                note = ("Vì lý do an toàn, phiên đăng nhập hiện tại của bạn không còn hiệu lực: phần mềm sẽ tự "  # ◄ báo trước việc sắp bị đưa về màn hình đăng nhập
                        "quay về màn hình đăng nhập sau ít giây. Hãy đăng nhập lại để dùng tiếp.")
            else:                                         # ◄ liên kết cho tài khoản của người khác
                note = ("Vì lý do an toàn, mọi phiên đăng nhập của tài khoản này không còn hiệu lực: "  # ◄ báo để quản trị viên nhắc người đó
                        "người dùng đó sẽ phải đăng nhập lại.")
            self.show_info("Liên kết Google", f"Liên kết tài khoản Google thành công.\n\n{note}")  # ◄ báo thành công kèm lời nhắc
        elif code == "ALREADY_LINKED":                    # ◄ đã liên kết từ trước với đúng tài khoản này
            self.show_info("Liên kết Google", "Tài khoản Google này đã được liên kết với bạn.")  # ◄ không phải lỗi; `AuthVersion` không tăng nên không cần nhắc đăng nhập lại
        else:                                             # ◄ mọi mã còn lại
            self.show_warning(                            # ◄ dùng cảnh báo
                "Liên kết Google",                        # ◄ tiêu đề
                _LINK_RESULT_MESSAGES.get(                # ◄ tra câu tương ứng ở đầu tệp
                    # ◄ mã lạ: procedure mới hơn phần mềm
                    code, "Không thể liên kết tài khoản. Server trả về trạng thái chưa được hỗ trợ."))
```

**Vì sao liên kết xong lại phải đăng nhập lại.** Procedure `usp_User_LinkExternal` tăng `AuthVersion` của tài khoản khi trả `LINKED`. Mỗi phiên đăng nhập ghi lại số này lúc được cấp, và cả `get_user_by_session()` (`src/services/database_service.py`) lẫn `usp_Chatbot_ResolveSession` đều đòi hai số bằng nhau. Vì vậy mọi phiên cấp trước đó hết hiệu lực: tính năng ghi nhớ đăng nhập không dùng được, và máy chủ Chatbot từ chối token mà trang Trò chuyện gửi đi. Không báo trước thì người dùng chỉ thấy lỗi phiên mà không biết lý do.

**Điều xảy ra sau đó.** Phần mềm không tự cấp phiên mới sau khi liên kết. Trong vòng `SESSION_CHECK_SECONDS` giây (mặc định 5), bộ theo dõi phiên của phần mềm đang mở bằng tài khoản đó (`src/services/session_watcher.py`, xem [12b_xac_thuc.md](12b_xac_thuc.md)) thấy phiên ở trạng thái `CHANGED` và đưa người dùng về màn hình đăng nhập kèm lý do. Nếu đó là chính quản trị viên đang thao tác, việc này xảy ra ngay sau khi họ đóng hộp thông báo "Liên kết tài khoản Google thành công": bộ theo dõi chờ mọi hộp thoại đóng rồi mới đăng xuất.

### Dòng 1400–1407 — `cleanup()`: dọn dẹp khi đăng xuất hoặc thoát

```python
    # ------------------------------------------------------------------
    # Dọn dẹp
    # ------------------------------------------------------------------
    def cleanup(self):                                    # ◄ `App._clear_session_frames()` gọi, sau đó hủy trang
        """Bỏ qua kết quả liên kết Google còn đang chờ, đóng hộp thoại tạo tài khoản rồi dọn dẹp như mọi trang khác."""
        self._link_operation = None                       # ◄ kết quả Google tới sau sẽ không khớp mã nên bị bỏ qua
        self._close_create_dialog()                       # ◄ hộp thoại đang mở cũng đóng theo
        super().cleanup()                                 # ◄ BẮT BUỘC gọi: lớp cha hủy hẹn giờ và tác vụ nền
```

### Dòng 1410–1421 — Chạy thử riêng trang chủ

```python
if __name__ == "__main__":                                # ◄ chỉ đúng khi chạy thẳng tệp này, không đúng khi được import
    root = customtkinter.CTk()                            # ◄ cửa sổ gốc tạm
    root.title("Test chức năng")                          # ◄ tiêu đề cửa sổ
    root.geometry("1200x700")                             # ◄ kích thước ban đầu

    # Thông số kết nối lấy từ cấu hình của máy (.env hoặc hộp thoại cấu hình), không viết trong mã nguồn
    from services.db_config import DatabaseSettings  # pylint: disable=import-outside-toplevel  # ◄ import tại chỗ vì chỉ cần khi chạy thử
    app_frame = HomePage(root, MyDatabase.from_settings(DatabaseSettings.load()))  # ◄ không truyền `app_context`, nên trang không biết ai đang đăng nhập
    app_frame.pack(fill="both", expand=True)              # ◄ phủ kín cửa sổ
    app_frame.on_show()                                   # ◄ tự gọi vì không có `App.show_nav()`

    root.mainloop()                                       # ◄ vòng lặp sự kiện, chạy tới khi đóng cửa sổ
```

Trang chạy thử vẫn nối tới CSDL thật trong cấu hình của máy. Khi đó chốt tự bảo vệ không hoạt động, nên hãy dùng CSDL thử nghiệm.

**Tóm tắt luồng chạy**

- Quản trị viên mở "Trang chủ": `App._ensure_frame()` tạo `HomePage`, `__init__` dựng giao diện, rồi `App.show_nav()` gọi `on_show()`.
- `on_show()` gọi `get_info_all_user(silent=True)`; luồng nền chạy `MyDatabase.get_information_all_user()`.
- Kết quả về luồng giao diện: `process_data_all_user()` → `build_accounts()` → cập nhật ô số liệu → `_apply_filters()` vẽ bảng.
- Gõ tìm kiếm, đổi ô lọc, bấm ô số liệu hay tiêu đề cột đều kết thúc ở `_apply_filters()`, không truy vấn lại CSDL.
- Chọn một dòng: `on_treeview_select()` đặt `_selected`, mở nút và điền khung chi tiết.
- Bấm một nút thao tác: kiểm tra lựa chọn → chốt tự bảo vệ (khóa, xóa, hạ quyền, thu hồi phiên) → hỏi xác nhận → `_run_account_action()` → nạp lại danh sách.
- Tạo tài khoản: `CreateAccountDialog.submit()` → `create_account()` → `_create_account_work()` ở luồng nền → báo kết quả, nạp lại.
- Đăng xuất hoặc thoát: `cleanup()` bỏ kết quả Google đang chờ, đóng hộp thoại, dừng hẹn giờ và tác vụ nền.

**Lưu ý khi sửa tệp này**

- Thêm cột vào bảng: sửa `ACCOUNT_TABLE_COLUMN_LIST` (và danh sách cột hiển thị) trong `src/utils/constants.py`, bộ `values` trong `_apply_filters()`, `_COLUMN_LAYOUT` và `_sort_value()`. Sai thứ tự trong `values` thì dữ liệu nằm nhầm cột mà không báo lỗi.
- Thêm nút thao tác: khai báo trong `_action_buttons()`, nếu không nút sẽ không được mở và khóa theo lựa chọn. Thao tác có thể làm mất quyền quản trị thì phải gọi `_block_self_action()`.
- Không đọc hay sửa widget trong hàm chạy ở luồng nền (`work`, `_create_account_work`). Hãy đọc giá trị trước rồi truyền vào.
- Giá trị ghi ra CSV luôn phải đi qua `csv_safe()`.

---

## `src/gui/home_sessions.py`

**Vai trò.** Lớp `SessionsPanel` là khung "Phiên đăng nhập" nằm dưới bảng tài khoản của trang chủ. Khung cho quản trị viên biết tài khoản nào đang đăng nhập ở máy nào, xem lịch sử đăng nhập, và đăng xuất một thiết bị cụ thể từ xa. Khung không tự làm việc "đưa người kia ra": nó chỉ ghi vào CSDL. Phần mềm đang mở ở máy kia tự phát hiện nhờ `SessionWatcher` (`src/services/session_watcher.py`, xem [12b_xac_thuc.md](12b_xac_thuc.md)).

**Khung không phải là một trang.** `SessionsPanel` kế thừa `CTkFrame`, không kế thừa `BasePage`. Nó mượn công cụ của trang chứa nó qua `self._page`: `run_async()`, `later()`, `cancel_later()`, `debounce()` và các hộp thoại. Nhờ vậy truy vấn CSDL vẫn chạy ở luồng nền, và khi trang bị hủy (đăng xuất, thoát) thì mọi việc đang chờ của khung tự dừng theo mà khung không cần hàm `cleanup()` riêng.

**Hai khái niệm dễ nhầm.**

| Khái niệm | Nghĩa | Nguồn dữ liệu |
|---|---|---|
| Đang đăng nhập (phiên còn hiệu lực) | Token của máy đó còn dùng được. Người chọn "ghi nhớ đăng nhập" vẫn ở trạng thái này cả khi đã tắt phần mềm, tối đa 30 ngày | `dbo.AuthSessions`, cột `State = 'ACTIVE'` |
| Đang mở phần mềm | Phiên còn hiệu lực VÀ phần mềm ở máy đó vừa ghi nhịp hoạt động trong `SESSION_ONLINE_SECONDS` giây (90) gần đây | `dbo.AuthSessionActivity`, cột `LastSeenAt` |

Bảng `AuthSessionActivity` là bảng tùy chọn, tạo bằng `docs/database/07_table_auth_session_activity.sql`. CSDL chưa có bảng này thì khung vẫn liệt kê phiên và đăng xuất được; chỉ không biết phiên nào đang mở phần mềm, và dòng trạng thái dưới bảng nói rõ điều đó.

**Dữ liệu đi qua khung thế nào.**

```text
MyDatabase.list_login_sessions()                                      (luồng nền)
        │  dict {"success", "records", "activity_available", ...}
        ▼
_on_loaded() ──► build_sessions() ──► self._sessions = mọi phiên vừa nạp      (luồng giao diện)
        │  _shown_sessions(): lọc theo tài khoản + chế độ xem; phiên đang mở phần mềm lên đầu
        ▼
bảng Treeview  +  self._rows = {mã dòng (= mã phiên) → LoginSession}
        │  quản trị viên chọn một dòng rồi bấm "Đăng xuất thiết bị đã chọn"
        ▼
MyDatabase.revoke_session_by_id()  ──►  máy kia tự quay về màn hình đăng nhập sau tối đa 5 giây
```

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, `logger` | 1–46 | Mô tả khung; nạp thư viện và các module của dự án |
| Hằng số cấp module | 48–75 | Tên hai chế độ xem, giới hạn số dòng, cột của bảng, màu, mẫu tách cách đăng nhập |
| `LoginSession` | 78–103 | Bản ghi bất biến của một phiên; tự suy ra `active`, `online` |
| `build_sessions()` | 106–130 | Đổi dict kết quả của `MyDatabase` thành danh sách `LoginSession` |
| `describe_age()`, `login_method()`, `status_text()` | 133–183 | Ba hàm đổi dữ liệu thành chữ cho người đọc |
| `SessionsPanel.__init__` | 186–222 | Trạng thái của khung và thứ tự dựng giao diện |
| `_build_header()`, `_build_table()`, `_fit_columns()` | 227–282 | Hàng tiêu đề có công tắc và hai nút; bảng; chia bề ngang cho các cột |
| `supported`, `view`, `visible_sessions()`, `selected_session()`, `_current_token()`, `_update_scope_label()` | 287–314 | Đọc trạng thái hiện tại của khung |
| `on_show()`, `on_hide()`, `_schedule_auto_refresh()`, `_auto_refresh_tick()` | 319–350 | Tự nạp lại định kỳ trong lúc trang chủ đang hiện |
| `set_account()`, `_on_view_changed()`, `_on_select()` | 355–378 | Đổi phạm vi xem, đổi chế độ xem, mở/khóa nút đăng xuất |
| `reload()`, `_on_loaded()` | 383–427 | Nạp ở luồng nền; bỏ kết quả về muộn; đếm lượt lỗi |
| `_shown_sessions()`, `_row_values()`, `_render()`, `_set_status()`, `_update_status()` | 432–503 | Lọc, sắp xếp, vẽ bảng, dòng tóm tắt dưới bảng |
| `revoke_selected()` | 508–552 | Nút "Đăng xuất thiết bị đã chọn" |

### Dòng 1–29 — Docstring đầu tệp: ba câu hỏi khung trả lời và cách hoạt động

```python
# ◄ docstring của module: mục đích, bản vẽ bố cục, cách hoạt động
"""
Khung "Phiên đăng nhập" của trang chủ (dành cho Admin).

Khung trả lời ba câu hỏi:
- Tài khoản nào đang đăng nhập, ở máy nào (tên máy, người dùng Windows, địa chỉ IP)?
- Lịch sử đăng nhập của một tài khoản?
- Đăng xuất một thiết bị cụ thể từ xa, có tác dụng ngay.

    ┌──────────────────────────────────────────────────────────────────────────────────────────┐
    │ Phiên đăng nhập  · mọi tài khoản    [Đang đăng nhập | Lịch sử]  Làm mới  Đăng xuất thiết bị │
    ├──────────────────────────────────────────────────────────────────────────────────────────┤
    │ Tài khoản │ Máy tính │ Người dùng Windows │ Địa chỉ IP │ Đăng nhập bằng │ Lúc │ Trạng thái │
    ├──────────────────────────────────────────────────────────────────────────────────────────┤
    │ 3 phiên đang đăng nhập · 2 đang mở phần mềm · cập nhật lúc 14:03:22                        │
    └──────────────────────────────────────────────────────────────────────────────────────────┘

Cách hoạt động
- Dữ liệu lấy từ MyDatabase.list_login_sessions() (bảng dbo.AuthSessions + dbo.AuthSessionActivity).
- Chọn một tài khoản ở bảng tài khoản phía trên: khung chỉ hiện phiên của tài khoản đó (set_account).
  Không chọn tài khoản nào: hiện phiên của mọi tài khoản.
- "Đang mở phần mềm" = phiên còn hiệu lực VÀ phần mềm ở máy đó vừa ghi nhịp hoạt động trong
  SESSION_ONLINE_SECONDS giây gần đây (services/session_watcher.py ghi nhịp).
- Nút "Đăng xuất thiết bị đã chọn" thu hồi đúng một phiên (revoke_session_by_id). Phần mềm đang mở ở máy đó
  tự phát hiện trong khoảng SESSION_CHECK_SECONDS giây và quay về màn hình đăng nhập.
- Khi trang chủ đang hiện, khung tự nạp lại sau mỗi SESSION_LIST_REFRESH_SECONDS giây.

Khung không phải là một trang: nó mượn run_async / later / hộp thoại của trang chứa nó (BasePage), nên mọi
truy vấn CSDL vẫn chạy ở luồng nền và tự dừng khi trang bị hủy.
"""
```

Dòng 27–28 là quyết định thiết kế quan trọng nhất của tệp: khung dùng lại công cụ luồng nền của trang chứa nó thay vì tự tạo luồng.

### Dòng 30–46 — Import và `logger`

```python
from __future__ import annotations                          # ◄ cho phép viết kiểu dữ liệu dưới dạng ghi chú, không được tính lúc nạp tệp

import logging                                              # ◄ ghi nhật ký
import re                                                   # ◄ biểu thức chính quy: tách cách đăng nhập khỏi mô tả thiết bị
from dataclasses import dataclass                           # ◄ tạo lớp chỉ chứa dữ liệu
from datetime import datetime                               # ◄ kiểu thời gian
from tkinter import TclError                                # ◄ lỗi của Tk khi hỏi một widget đã bị hủy
from typing import Any, Callable, Dict, List, Optional      # ◄ kiểu dữ liệu để ghi chú

import customtkinter                                        # ◄ bộ widget giao diện

from gui.theme import scaled                                # ◄ đổi kích thước khai báo ở tỉ lệ 100% sang điểm ảnh thật theo tỉ lệ màn hình
from gui.widgets import create_table                        # ◄ tạo bảng `Treeview` kèm thanh cuộn
from utils.constants import SESSION_CHECK_SECONDS, SESSION_LIST_REFRESH_SECONDS, SESSION_ONLINE_SECONDS  # ◄ ba chu kỳ (giây), khai báo trong `src/utils/constants.py`
from utils.device_info import DeviceInfo, parse_device_info  # ◄ tách chuỗi `DeviceInfo` thành tên máy, người dùng Windows, hệ điều hành, ứng dụng, địa chỉ

logger = logging.getLogger(__name__)                        # ◄ nhật ký mang tên module này
```

### Dòng 48–75 — Hằng số: chế độ xem, cột của bảng, màu, mẫu tách cách đăng nhập

```python
VIEW_ACTIVE = "Đang đăng nhập"                              # ◄ nhãn của nút thứ nhất trên công tắc; cũng là giá trị dùng để so sánh
VIEW_HISTORY = "Lịch sử"                                    # ◄ nhãn của nút thứ hai
# Số phiên tối đa nạp cho một lần xem
SESSION_LIST_LIMIT = 300                                    # ◄ truyền cho `list_login_sessions(limit=...)`

STATE_ACTIVE = "ACTIVE"                                     # ◄ giá trị cột `State` của phiên còn hiệu lực
# (mã cột, tiêu đề, độ rộng VỪA ĐỦ đọc trọn nội dung ở tỉ lệ 100%, căn lề)
_COLUMNS = (                                                # ◄ đúng dạng mà `create_table()` nhận
    ("account", "Tài khoản", 140, "w"),
    ("machine", "Máy tính", 140, "w"),
    ("windows_user", "Người dùng Windows", 150, "w"),
    ("address", "Địa chỉ IP", 110, "center"),
    ("method", "Đăng nhập bằng", 135, "center"),
    ("created", "Đăng nhập lúc", 125, "center"),
    ("status", "Trạng thái", 240, "w"),                     # ◄ cột rộng nhất: chứa câu dài như "Hết hiệu lực (đổi mật khẩu / quyền)"
)
# Cột phụ: bảng hẹp hơn hẳn tổng độ rộng khai báo thì các cột này được ẩn trước (theo thứ tự khai báo)
_OPTIONAL_COLUMNS = ("method", "address")                   # ◄ ẩn "Đăng nhập bằng" trước, rồi mới tới "Địa chỉ IP"
# Bảng được phép hẹp hơn tổng độ rộng khai báo tới mức này (các cột co đều) trước khi phải ẩn cột phụ
_SQUEEZE_LIMIT = 0.9                                        # ◄ 90%
SECONDARY_TEXT = ("#5f5f5f", "#a3a3a3")                     # ◄ cặp màu (nền sáng, nền tối) cho chữ phụ
ERROR_TEXT = ("#b91c1c", "#f87171")                         # ◄ cặp màu cho dòng báo lỗi
# Màu chữ của phiên đã kết thúc trong bảng (đọc được trên cả nền sáng và nền tối)
ENDED_FOREGROUND = "#8a8a8a"                                # ◄ một màu duy nhất: bảng `ttk` dùng chung một kiểu nền trắng cho cả giao diện sáng lẫn tối

# "DucQuan (local, Remember)" -> ("local", "Remember")
_METHOD_PATTERN = re.compile(r"\(([^,()]+),\s*([^,()]+)\)\s*$")  # ◄ bắt cặp ngoặc Ở CUỐI chuỗi, bên trong có đúng hai phần cách nhau bằng dấu phẩy
_PROVIDER_NAMES = {"local": "Mật khẩu", "google": "Google"}  # ◄ tên cách đăng nhập viết cho người đọc
```

**Đọc mẫu `_METHOD_PATTERN`.** Phần "ứng dụng" của `DeviceInfo` do `describe_device()` ghi có dạng `DucQuan (local, Remember)`.

| Mảnh | Nghĩa |
|---|---|
| `\(` | Dấu mở ngoặc |
| `([^,()]+)` | Nhóm 1: một đoạn không chứa dấu phẩy hay dấu ngoặc (`local`) |
| `,\s*` | Dấu phẩy và khoảng trắng nếu có |
| `([^,()]+)` | Nhóm 2 (`Remember`) |
| `\)\s*$` | Dấu đóng ngoặc ở cuối chuỗi |

Tên phần mềm có chứa dấu ngoặc cũng không làm sai, vì mẫu chỉ khớp cặp ngoặc cuối cùng.

### Dòng 78–103 — `LoginSession`: bản ghi của một phiên

```python
@dataclass(frozen=True)                                     # ◄ `frozen=True`: tạo xong không sửa được, an toàn khi nằm trong nhiều danh sách
class LoginSession:
    """Một dòng của bảng phiên đăng nhập."""

    session_id: int                                         # ◄ khóa chính của `dbo.AuthSessions`; cũng là mã dòng trong bảng
    user_id: str
    username: str
    email: str                                              # ◄ email HIỆN TẠI của tài khoản; dùng khi thu hồi phiên
    device: DeviceInfo                                      # ◄ mô tả thiết bị đã tách sẵn thành từng phần
    created_at: Optional[datetime]
    expires_at: Optional[datetime]
    revoked_at: Optional[datetime]
    state: str                          # ACTIVE / REVOKED / EXPIRED / LOCKED / CHANGED
    is_current: bool                    # Chính là phiên đang dùng phần mềm này
    # Số giây từ lần ghi nhịp hoạt động gần nhất (theo đồng hồ máy chủ CSDL). None = chưa ghi nhịp lần nào
    idle_seconds: Optional[float] = None                    # ◄ mặc định `None`

    @property
    def active(self) -> bool:
        """Phiên còn hiệu lực (còn đăng nhập)."""
        return self.state == STATE_ACTIVE                   # ◄ một phép so sánh chuỗi

    @property
    def online(self) -> bool:
        """Phần mềm ở máy đó đang mở (vừa ghi nhịp hoạt động)."""
        return self.active and self.idle_seconds is not None and self.idle_seconds <= SESSION_ONLINE_SECONDS  # ◄ ba điều kiện cùng đúng: còn hiệu lực, đã từng ghi nhịp, lần ghi gần nhất không quá 90 giây
```

**Vì sao ngưỡng là 90 giây.** Phần mềm đang mở ghi nhịp 30 giây một lần (`SESSION_HEARTBEAT_SECONDS`). Ngưỡng bằng ba lần chu kỳ cho phép lỡ hai nhịp liên tiếp (mạng chập chờn, máy chủ bận) mà phiên chưa bị coi là "không mở phần mềm". Đổi lại, một máy vừa tắt phần mềm đột ngột (mất điện) còn hiện "đang mở" tối đa 90 giây.

Người dùng thoát phần mềm bình thường thì khác: phiên không ghi nhớ bị thu hồi lúc thoát và biến khỏi danh sách "Đang đăng nhập" ở lần nạp kế tiếp.

### Dòng 106–130 — `build_sessions()`: từ kết quả truy vấn thành danh sách phiên

```python
def build_sessions(result: Dict[str, Any]) -> List[LoginSession]:
    """Đổi kết quả của MyDatabase.list_login_sessions() thành danh sách LoginSession (giữ nguyên thứ tự)."""
    sessions: List[LoginSession] = []
    for record in result.get("records") or ():              # ◄ kết quả không có `records` (lượt nạp lỗi) thì duyệt một bộ rỗng
        idle: Optional[float] = None
        now, seen = record.get("NowUtc"), record.get("LastSeenAt")  # ◄ hai mốc thời gian đều theo đồng hồ của máy chủ CSDL
        if isinstance(now, datetime) and isinstance(seen, datetime):  # ◄ `LastSeenAt` là `None` khi phiên chưa ghi nhịp lần nào
            try:
                idle = max(0.0, (now - seen).total_seconds())  # ◄ `max(0.0, ...)`: không bao giờ âm
            except TypeError:       # Một giá trị có múi giờ, một giá trị không: coi như chưa biết
                idle = None
        sessions.append(LoginSession(
            session_id=record.get("SessionId"),
            user_id=str(record.get("UserId") or ""),        # ◄ `or ""`: giá trị `None` thành chuỗi rỗng
            username=str(record.get("UserName") or ""),
            email=str(record.get("UserEmail") or ""),
            device=parse_device_info(record.get("DeviceInfo")),  # ◄ tách chuỗi một lần ở đây, các hàm vẽ bảng chỉ việc đọc
            created_at=record.get("CreatedAt"),
            expires_at=record.get("ExpiresAt"),
            revoked_at=record.get("RevokedAt"),
            state=str(record.get("State") or ""),
            is_current=bool(record.get("IsCurrent")),       # ◄ CSDL trả 0 hoặc 1
            idle_seconds=idle,
        ))
    return sessions
```

Hàm trừ `NowUtc` cho `LastSeenAt`, cả hai do cùng một câu truy vấn trả về. Đồng hồ của máy quản trị viên không tham gia phép tính, nên máy lệch giờ vài phút vẫn thấy đúng phiên nào đang mở phần mềm.

### Dòng 133–159 — `describe_age()` và `login_method()`

```python
def describe_age(seconds: float) -> str:
    """Khoảng thời gian đã trôi qua, viết cho người đọc: "vừa xong", "5 phút trước", "3 giờ trước"..."""
    minutes = int(seconds // 60)                            # ◄ chia lấy phần nguyên: 119 giây là 1 phút
    if minutes < 1:
        return "vừa xong"                                   # ◄ dưới một phút
    if minutes < 60:
        return f"{minutes} phút trước"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} giờ trước"
    return f"{hours // 24} ngày trước"                      # ◄ từ 24 giờ trở lên tính theo ngày


def login_method(app: str) -> str:
    """
    Cách đăng nhập, lấy từ phần "ứng dụng" của DeviceInfo:
    "DucQuan (local, Remember)" -> "Mật khẩu (ghi nhớ)";  "DucQuan (google, Session)" -> "Google".
    "(ghi nhớ)" = người dùng chọn ghi nhớ đăng nhập: phiên còn hiệu lực cả khi đã tắt phần mềm.
    """
    match = _METHOD_PATTERN.search(app or "")               # ◄ `app or ""`: `None` cũng tìm được, không ném lỗi
    if match is None:
        return app or ""                                    # ◄ không đúng mẫu (phiên do bản phần mềm cũ tạo): trả nguyên văn
    provider, kind = match.group(1).strip(), match.group(2).strip().casefold()  # ◄ `casefold()`: so sánh không phân biệt hoa thường
    name = _PROVIDER_NAMES.get(provider.casefold(), provider)  # ◄ nhà cung cấp lạ thì giữ nguyên tên gốc
    if kind == "session":
        return name                                         # ◄ phiên chỉ sống trong lúc phần mềm mở: chỉ ghi tên cách đăng nhập
    return f"{name} (ghi nhớ)" if kind == "remember" else f"{name} ({kind})"  # ◄ loại phiên lạ thì ghi nguyên văn trong ngoặc
```

| Phần "ứng dụng" trong `DeviceInfo` | Cột "Đăng nhập bằng" |
|---|---|
| `DucQuan (local, Session)` | Mật khẩu |
| `DucQuan (local, Remember)` | Mật khẩu (ghi nhớ) |
| `DucQuan (google, Session)` | Google |
| `DucQuan (google, Remember)` | Google (ghi nhớ) |
| `Remember` (bản phần mềm cũ) | Remember |

### Dòng 162–183 — `status_text()`: chữ ở cột "Trạng thái"

```python
def status_text(session: LoginSession, format_moment: Callable[[Any], str]) -> str:
    """Cột "Trạng thái" của một phiên."""
    if session.state == STATE_ACTIVE:                       # ◄ nhánh của phiên còn hiệu lực
        if session.online:                                  # ◄ vừa ghi nhịp trong 90 giây gần đây
            # Có dấu ● đi kèm chữ: không dựa vào màu để phân biệt
            return "● Đang mở phần mềm" + (" (máy này)" if session.is_current else "")  # ◄ thêm "(máy này)" nếu là phiên của chính người đang xem
        if session.is_current:                              # ◄ phiên của máy này nhưng chưa có nhịp (CSDL chưa có bảng ghi nhịp, hoặc vừa đăng nhập xong)
            return "Còn hiệu lực (máy này)"
        if session.idle_seconds is not None:                # ◄ đã từng ghi nhịp, nhưng lần gần nhất quá 90 giây
            # Còn đăng nhập (đã chọn ghi nhớ) nhưng phần mềm ở máy đó không còn ghi nhịp: đã tắt, máy ngủ, mất mạng
            return f"Không mở phần mềm · {describe_age(session.idle_seconds)}"
        # Chưa ghi nhịp lần nào: CSDL chưa có bảng ghi nhịp, hoặc máy đó chạy bản phần mềm cũ
        return "Còn hiệu lực"
    if session.state == "REVOKED":
        return f"Đã đăng xuất lúc {format_moment(session.revoked_at)}".rstrip()  # ◄ `rstrip()`: không có giờ thì bỏ khoảng trắng thừa ở cuối
    if session.state == "EXPIRED":
        return f"Hết hạn lúc {format_moment(session.expires_at)}".rstrip()
    if session.state == "LOCKED":
        return "Tài khoản bị khóa"
    if session.state == "CHANGED":
        return "Hết hiệu lực (đổi mật khẩu / quyền)"
    return session.state                                    # ◄ trạng thái lạ: hiện nguyên mã để dễ tra
```

| Trạng thái của phiên | Chữ hiển thị | Ý nghĩa với quản trị viên |
|---|---|---|
| Còn hiệu lực, vừa ghi nhịp | ● Đang mở phần mềm | Có người đang dùng ở máy đó; đăng xuất thì họ bị đưa ra sau vài giây |
| Còn hiệu lực, nhịp đã cũ | Không mở phần mềm · 3 giờ trước | Máy đó đã chọn ghi nhớ đăng nhập; lần mở sau vào thẳng không hỏi mật khẩu |
| Còn hiệu lực, chưa có nhịp | Còn hiệu lực | CSDL chưa có bảng ghi nhịp, hoặc máy đó chạy bản phần mềm cũ |
| Đã thu hồi | Đã đăng xuất lúc 25/12/2026 14:03 | Người dùng tự đăng xuất, hoặc bị đăng xuất từ xa |
| Hết hạn | Hết hạn lúc ... | Hết 1 ngày (không ghi nhớ) hoặc 30 ngày (ghi nhớ) |
| Tài khoản bị khóa | Tài khoản bị khóa | Phiên chưa bị thu hồi nhưng không dùng được |
| Lệch `AuthVersion` | Hết hiệu lực (đổi mật khẩu / quyền) | Tài khoản vừa đổi mật khẩu, quyền hoặc liên kết Google |

Dấu ● đi cùng chữ để người không phân biệt được màu vẫn nhận ra phiên đang mở phần mềm.

### Dòng 186–222 — `SessionsPanel.__init__`: trạng thái của khung

```python
class SessionsPanel(customtkinter.CTkFrame):                # ◄ một khung CTk thường, đặt được trong mọi trang kế thừa `BasePage`
    """Bảng phiên đăng nhập kèm nút đăng xuất từng thiết bị. Đặt trong một trang kế thừa BasePage."""

    def __init__(self, page, *, format_moment: Callable[[Any], str]):  # ◄ dấu `*`: `format_moment` phải truyền theo tên
        """
        - page: trang chứa khung (BasePage): khung dùng page.db, page.context, page.run_async, page.later,
          page.debounce và các hộp thoại của trang.
        - format_moment: hàm đổi thời gian trong CSDL (giờ UTC) thành chữ theo giờ của máy.
        """
        super().__init__(page)                              # ◄ khung là widget con của trang
        self._page = page                                   # ◄ giữ trang lại để mượn `run_async()`, `later()`, hộp thoại
        self._format = format_moment                        # ◄ hàm định dạng giờ của trang chủ, để hai bảng ghi giờ giống nhau
        # Các phiên nạp lần gần nhất, và phiên ứng với từng dòng đang hiện trong bảng (khóa là mã dòng)
        self._sessions: List[LoginSession] = []             # ◄ kết quả nạp gần nhất, CHƯA lọc theo chế độ xem
        self._rows: Dict[str, LoginSession] = {}            # ◄ tra từ mã dòng ra phiên; chỉ gồm các dòng đang hiện
        # Tài khoản đang xem (None = mọi tài khoản)
        self._scope_user_id: Optional[str] = None           # ◄ `None` = xem mọi tài khoản
        self._scope_name = ""
        self._activity_available = True                     # ◄ coi như có bảng ghi nhịp cho tới khi CSDL báo khác
        self._limit_reached = False                         # ◄ số phiên nạp về đã chạm `SESSION_LIST_LIMIT` chưa
        self._loaded_at: Optional[datetime] = None          # ◄ giờ máy lúc nạp xong; `None` = chưa nạp lần nào
        # Số thứ tự của lượt nạp mới nhất: kết quả của lượt cũ hơn (về muộn) bị bỏ qua
        self._request = 0                                   # ◄ tăng một đơn vị ở mỗi lượt nạp
        self._loading = 0                                   # ◄ SỐ lượt nạp đang chạy (bộ đếm, không phải cờ đúng/sai)
        # Số lượt nạp thất bại liên tiếp: càng nhiều thì lượt tự nạp kế tiếp càng thưa (mất mạng không làm đầy log)
        self._failures = 0
        self._auto_refresh = False                          # ◄ `True` khi trang chủ đang hiện
        self._auto_job: Optional[str] = None                # ◄ mã của lịch hẹn tự nạp, để hủy được

        self.grid_columnconfigure(0, weight=1)              # ◄ cột 0 (bảng) nhận hết bề ngang dư
        self.grid_rowconfigure(1, weight=1)                 # ◄ hàng 1 (bảng) nhận hết chiều cao dư
        self._build_header()                                # ◄ hàng 0
        self._build_table()                                 # ◄ hàng 1
        self.status_label = customtkinter.CTkLabel(self, text="Chưa nạp phiên đăng nhập.", anchor="w",
                                                   justify="left", text_color=SECONDARY_TEXT)
        self.status_label.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 6))  # ◄ hàng 2: dòng tóm tắt dưới bảng
        self._update_scope_label()                          # ◄ ghi "· mọi tài khoản"
```

Hàm khởi tạo không truy vấn CSDL. Lượt nạp đầu tiên do `on_show()` gọi khi trang chủ được đưa ra.

`_loading` là bộ đếm vì hai lượt nạp có thể chồng lên nhau: quản trị viên đổi chế độ xem trong lúc lượt tự nạp chưa xong. Nếu dùng cờ đúng/sai, lượt xong trước sẽ mở lại nút "Làm mới" trong khi lượt sau còn chạy.

### Dòng 224–250 — `_build_header()`: tiêu đề, công tắc chế độ xem và hai nút

```python
    # ------------------------------------------------------------------
    # Dựng giao diện
    # ------------------------------------------------------------------
    def _build_header(self) -> None:
        header = customtkinter.CTkFrame(self, fg_color="transparent")  # ◄ khung trong suốt chứa cả hàng tiêu đề
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(8, 0))  # ◄ trải qua cả cột bảng lẫn cột thanh cuộn
        # Cột 2 là khoảng trống co giãn: đẩy công tắc và các nút sang sát mép phải
        header.grid_columnconfigure(2, weight=1)

        title = customtkinter.CTkLabel(header, text="Phiên đăng nhập", anchor="w",  # ◄ chữ đậm cỡ 15
                                       font=customtkinter.CTkFont(size=15, weight="bold"))
        title.grid(row=0, column=0, sticky="w")
        self.scope_label = customtkinter.CTkLabel(header, text="", anchor="w", text_color=SECONDARY_TEXT)  # ◄ nhãn phạm vi: "· mọi tài khoản" hoặc "· của <tên>"
        self.scope_label.grid(row=0, column=1, sticky="w", padx=(8, 0))

        self.view_switch = customtkinter.CTkSegmentedButton(  # ◄ công tắc hai nấc
            header, values=[VIEW_ACTIVE, VIEW_HISTORY], command=self._on_view_changed)  # ◄ bấm nấc nào thì gọi `_on_view_changed()`
        self.view_switch.set(VIEW_ACTIVE)                   # ◄ chọn sẵn "Đang đăng nhập"; gọi `set()` từ mã thì KHÔNG kích hoạt `command`
        self.view_switch.grid(row=0, column=3, padx=(0, 8))
        self.refresh_button = customtkinter.CTkButton(      # ◄ nút phụ: nền trong suốt, viền mảnh
            header, text="Làm mới", width=80, fg_color="transparent", border_width=1,
            text_color=("gray10", "gray90"), hover_color=("gray80", "gray30"), command=self.reload)
        self.refresh_button.grid(row=0, column=4, padx=(0, 8))
        self.revoke_button = customtkinter.CTkButton(       # ◄ nút chính của khung
            header, text="Đăng xuất thiết bị đã chọn", width=190, state="disabled",  # ◄ khóa sẵn; chỉ mở khi đang chọn một phiên còn hiệu lực
            command=self.revoke_selected)
        self.revoke_button.grid(row=0, column=5)
```

### Dòng 252–282 — `_build_table()` và `_fit_columns()`: bảng và bề ngang các cột

```python
    def _build_table(self) -> None:
        self.table, scrollbar = create_table(self, _COLUMNS, selectmode="browse", height=5)  # ◄ `browse`: mỗi lúc chỉ chọn một dòng; `height=5`: cao tối thiểu năm dòng
        self.table.grid(row=1, column=0, sticky="nsew", padx=(8, 0), pady=8)  # ◄ bảng co giãn theo cả hai chiều
        scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 6), pady=10)
        self.table.tag_configure("ended", foreground=ENDED_FOREGROUND)  # ◄ phiên đã kết thúc viết chữ xám
        self.table.bind("<<TreeviewSelect>>", self._on_select)  # ◄ chọn dòng thì mở hoặc khóa nút đăng xuất
        # Bề ngang của bảng đổi (mở trang, kéo giãn cửa sổ): chia lại bề ngang cho các cột
        self.table.bind("<Configure>",
                        lambda _event: self._page.debounce("fit_session_columns", 50, self._fit_columns),  # ◄ kéo giãn cửa sổ sinh hàng chục sự kiện; chỉ tính lại khi đã yên 50 mili giây
                        add="+")                            # ◄ `add="+"`: thêm vào, không thay các hàm xử lý đã gắn sẵn

    def _fit_columns(self) -> None:
        """
        Chia hết bề ngang của bảng cho các cột theo tỉ lệ độ rộng khai báo, để không cột nào bị che.
        Bảng quá hẹp (cửa sổ nhỏ) thì tạm ẩn các cột phụ khai báo ở _OPTIONAL_COLUMNS.
        """
        available = self.table.winfo_width()    # Bề ngang thực của bảng, tính bằng điểm ảnh màn hình
        if available <= 1:                      # Bảng chưa được vẽ lần nào
            return
        widths = {column[0]: column[2] for column in _COLUMNS}  # ◄ {mã cột: độ rộng khai báo}
        names = list(widths)                                # ◄ danh sách cột sẽ hiển thị; ban đầu là đủ bảy cột
        for optional in _OPTIONAL_COLUMNS:
            # scaled(): đổi độ rộng khai báo ở tỉ lệ 100% sang điểm ảnh theo tỉ lệ màn hình hiện tại
            if available >= _SQUEEZE_LIMIT * sum(scaled(widths[name]) for name in names):  # ◄ đã đủ rộng (ít nhất 90% tổng độ rộng khai báo): thôi không ẩn nữa
                break
            names.remove(optional)                          # ◄ chưa đủ: bỏ cột phụ này rồi xét tiếp
        if list(self.table.cget("displaycolumns")) != names:  # ◄ chỉ đặt lại khi danh sách cột thật sự đổi, tránh vẽ lại thừa
            self.table.configure(displaycolumns=names)
        total = sum(widths[name] for name in names)
        for name in names:
            self.table.column(name, width=max(40, available * widths[name] // total))  # ◄ chia theo tỉ lệ; không cột nào hẹp dưới 40 điểm ảnh
```

**Ví dụ ở tỉ lệ màn hình 100%.** Bảy cột khai báo tổng cộng 1040 điểm ảnh.

| Bề ngang của bảng | Phép so | Kết quả |
|---|---|---|
| 1200 | 1200 ≥ 0,9 × 1040 = 936 | Hiện đủ bảy cột, mỗi cột nở theo tỉ lệ |
| 900 | 900 < 936; bỏ "Đăng nhập bằng" còn 905; 900 ≥ 0,9 × 905 = 814,5 | Hiện sáu cột |
| 700 | 700 < 814,5; bỏ tiếp "Địa chỉ IP" còn 795; hết cột phụ | Hiện năm cột, co theo tỉ lệ |

Cột bị ẩn chỉ không được vẽ; dữ liệu của nó vẫn nằm trong dòng, và cột hiện lại khi cửa sổ được kéo rộng ra.

### Dòng 284–314 — Đọc trạng thái của khung

```python
    # ------------------------------------------------------------------
    # Trạng thái
    # ------------------------------------------------------------------
    @property
    def supported(self) -> bool:
        """Dịch vụ CSDL có hàm liệt kê phiên không (dịch vụ giả lập trong kiểm thử có thể không có)."""
        return callable(getattr(self._page.db, "list_login_sessions", None))  # ◄ dịch vụ CSDL thật luôn có hàm này

    @property
    def view(self) -> str:
        """Chế độ xem đang chọn: VIEW_ACTIVE hoặc VIEW_HISTORY."""
        return self.view_switch.get() or VIEW_ACTIVE        # ◄ `or VIEW_ACTIVE`: công tắc trả chuỗi rỗng thì coi như chế độ mặc định

    def visible_sessions(self) -> List[LoginSession]:
        """Các phiên đang hiện trong bảng, đúng thứ tự trên màn hình."""
        return [self._rows[item] for item in self.table.get_children() if item in self._rows]  # ◄ kiểm thử dùng hàm này để đọc nội dung bảng

    def selected_session(self) -> Optional[LoginSession]:
        """Phiên của dòng đang chọn trong bảng, hoặc None."""
        selection = self.table.selection()                  # ◄ tuple các mã dòng đang chọn (nhiều nhất một)
        return self._rows.get(selection[0]) if selection else None  # ◄ `get`: mã dòng không còn trong bảng thì trả `None`

    def _current_token(self) -> Optional[str]:
        """Token của phiên đang dùng phần mềm này (để đánh dấu "máy này"); None khi trang chạy riêng."""
        context = getattr(self._page, "context", None)      # ◄ `getattr(..., None)`: trang không có `context` cũng không ném lỗi
        session = context.session if context is not None else None  # ◄ phiên đăng nhập hiện tại của phần mềm
        return getattr(session, "token", None)              # ◄ token gốc; chỉ gửi xuống CSDL dưới dạng mã băm

    def _update_scope_label(self) -> None:
        self.scope_label.configure(
            text=f"· của {self._scope_name}" if self._scope_user_id else "· mọi tài khoản")  # ◄ có phạm vi thì ghi tên tài khoản
```

### Dòng 316–350 — Tự nạp lại định kỳ: `on_show()`, `on_hide()`, `_schedule_auto_refresh()`, `_auto_refresh_tick()`

```python
    # ------------------------------------------------------------------
    # Vòng đời (trang chứa khung gọi)
    # ------------------------------------------------------------------
    def on_show(self) -> None:                              # ◄ `HomePage.on_show()` gọi
        """Trang vừa được đưa ra hiển thị: nạp lại và bắt đầu tự nạp định kỳ."""
        self._auto_refresh = True                           # ◄ cho phép tự nạp
        self.reload()                                       # ◄ nạp ngay một lượt
        self._schedule_auto_refresh()                       # ◄ hẹn lượt tự nạp đầu tiên

    def on_hide(self) -> None:                              # ◄ `HomePage.on_hide()` gọi
        """Người dùng chuyển sang trang khác: thôi tự nạp."""
        self._auto_refresh = False
        self._page.cancel_later(self._auto_job)             # ◄ hủy lịch đang chờ; `cancel_later(None)` không làm gì
        self._auto_job = None

    def _schedule_auto_refresh(self) -> None:
        self._page.cancel_later(self._auto_job)             # ◄ luôn hủy lịch cũ trước: không bao giờ có hai lịch chạy song song
        self._auto_job = None
        if self._auto_refresh and self.supported:           # ◄ trang đang ẩn hoặc dịch vụ CSDL không hỗ trợ thì không hẹn
            # Bình thường: SESSION_LIST_REFRESH_SECONDS giây. Đang lỗi: gấp đôi sau mỗi lần, tối đa 16 lần chu kỳ
            delay = SESSION_LIST_REFRESH_SECONDS * min(2 ** self._failures, 16)  # ◄ 0 lỗi: 20 giây; 1 lỗi: 40; 2 lỗi: 80; 3 lỗi: 160; từ 4 lỗi: 320 giây
            self._auto_job = self._page.later(delay * 1000, self._auto_refresh_tick)  # ◄ `later()` của trang nhận mili giây; lịch tự hủy khi trang bị hủy

    def _auto_refresh_tick(self) -> None:
        self._auto_job = None                               # ◄ lịch này đã chạy xong
        if not self._auto_refresh:
            return                                          # ◄ trang vừa bị ẩn giữa chừng: dừng hẳn
        try:
            on_screen = bool(self.winfo_viewable())     # False khi cửa sổ đang ẩn ở khay hệ thống
        except TclError:
            on_screen = False
        # Không hỏi CSDL khi không ai nhìn, và không xếp thêm lượt mới khi lượt trước chưa xong
        if on_screen and self._loading == 0:
            self.reload()                                   # ◄ nạp một lượt
        self._schedule_auto_refresh()                       # ◄ luôn hẹn lượt kế tiếp, kể cả khi lượt này bị bỏ qua
```

**Ba trường hợp không truy vấn CSDL.**

1. Người dùng đang ở trang khác: `on_hide()` đã hủy lịch.
2. Cửa sổ đang ẩn ở khay hệ thống: `winfo_viewable()` trả `False`. Lịch vẫn chạy 20 giây một lần nhưng chỉ kiểm tra rồi hẹn tiếp, nên khi cửa sổ hiện lại, bảng được cập nhật trong vòng 20 giây.
3. Lượt nạp trước chưa xong (`_loading` khác 0): CSDL đang chậm thì không xếp thêm việc.

Khi CSDL không nối được, khoảng cách giữa hai lượt tăng gấp đôi sau mỗi lần lỗi, tối đa 320 giây. Một lượt thành công đưa `_failures` về 0 và khoảng cách về 20 giây.

### Dòng 352–378 — `set_account()`, `_on_view_changed()`, `_on_select()`

```python
    # ------------------------------------------------------------------
    # Chọn tài khoản / chế độ xem
    # ------------------------------------------------------------------
    def set_account(self, account: Any) -> None:            # ◄ `HomePage.on_treeview_select()` gọi mỗi khi dòng đang chọn ở bảng tài khoản đổi
        """
        Chỉ hiện phiên của `account` (đối tượng có user_id, username, email); None = mọi tài khoản.
        Gọi mỗi khi dòng đang chọn ở bảng tài khoản thay đổi.
        """
        user_id = (getattr(account, "user_id", None) or None) if account is not None else None  # ◄ không có tài khoản, hoặc tài khoản không có `user_id`: xem mọi tài khoản
        if user_id == self._scope_user_id:
            return                                          # ◄ phạm vi không đổi: không làm gì
        self._scope_user_id = user_id
        self._scope_name = str(getattr(account, "username", "") or getattr(account, "email", "") or "") \
            if user_id else ""                              # ◄ ưu tiên tên hiển thị, không có thì dùng email
        self._update_scope_label()                          # ◄ cập nhật nhãn "· của <tên>"
        # Hiện ngay phần đã có trong bộ nhớ cho đỡ trống, rồi nạp đúng phạm vi mới từ CSDL.
        # debounce: bấm phím mũi tên lướt qua nhiều tài khoản thì chỉ truy vấn cho tài khoản dừng lại.
        self._render()                                      # ◄ lọc ngay trên dữ liệu đang có trong bộ nhớ
        self._page.debounce("sessions_scope", 250, self.reload)  # ◄ 250 mili giây sau khi dừng chọn mới truy vấn CSDL

    def _on_view_changed(self, _value: Optional[str] = None) -> None:
        self._render()                                      # ◄ vẽ lại ngay từ dữ liệu đang có
        self.reload()                                       # ◄ rồi nạp đúng chế độ xem mới

    def _on_select(self, _event=None) -> None:
        session = self.selected_session()
        self.revoke_button.configure(state="normal" if session is not None and session.active else "disabled")  # ◄ chỉ phiên còn hiệu lực mới đăng xuất được
```

`set_account()` làm hai việc theo thứ tự có chủ ý. `_render()` lọc tức thì trên dữ liệu đã nạp, nên bảng đổi ngay khi quản trị viên bấm một tài khoản. `reload()` chạy sau 250 mili giây để lấy dữ liệu đúng phạm vi: lượt nạp "mọi tài khoản" có thể đã bị cắt ở 300 dòng và thiếu các phiên cũ của tài khoản vừa chọn.

Chuyển từ "Đang đăng nhập" sang "Lịch sử" cũng theo cách đó. Dữ liệu trong bộ nhớ lúc ấy chỉ có phiên còn hiệu lực, nên bảng hiện tạm các phiên đó rồi được thay bằng lịch sử đầy đủ khi lượt nạp về.

### Dòng 380–427 — `reload()` và `_on_loaded()`: nạp ở luồng nền, bỏ kết quả về muộn

```python
    # ------------------------------------------------------------------
    # Nạp dữ liệu
    # ------------------------------------------------------------------
    def reload(self) -> None:
        """Nạp phiên đăng nhập từ CSDL (luồng nền) theo tài khoản và chế độ xem đang chọn."""
        lister = getattr(self._page.db, "list_login_sessions", None)  # ◄ lấy hàm của dịch vụ CSDL; `None` nếu dịch vụ không có
        if not callable(lister):
            self._set_status("Dịch vụ CSDL của phần mềm không hỗ trợ xem phiên đăng nhập.")
            return
        self._request += 1                                  # ◄ số thứ tự của lượt nạp mới nhất
        request = self._request                             # ◄ ghi nhớ số của CHÍNH lượt này
        user_id = self._scope_user_id                       # ◄ đọc trạng thái giao diện tại đây, trên luồng giao diện
        include_ended = self.view == VIEW_HISTORY           # ◄ "Lịch sử" thì lấy cả phiên đã kết thúc
        token = self._current_token()                       # ◄ để CSDL đánh dấu phiên của máy này
        self._loading += 1                                  # ◄ thêm một lượt đang chạy
        self.refresh_button.configure(state="disabled")     # ◄ khóa nút "Làm mới"

        def work():                                         # ◄ chạy ở LUỒNG NỀN: chỉ dùng các biến đã đọc sẵn ở trên, không đụng widget
            return lister(user_id, include_ended=include_ended, limit=SESSION_LIST_LIMIT, current_token=token)

        def finished() -> None:                             # ◄ chạy trên luồng giao diện, dù thành công hay lỗi
            self._loading = max(0, self._loading - 1)
            if self._loading == 0:
                self.refresh_button.configure(state="normal")  # ◄ chỉ mở lại nút khi không còn lượt nào chạy

        self._page.run_async(                               # ◄ không truyền `loading=True`: không che màn hình khi nạp
            work,
            on_success=lambda result: self._on_loaded(request, result),  # ◄ kết quả về luồng giao diện, kèm số thứ tự của lượt
            on_error=lambda _error: self._on_loaded(request, None),  # ◄ luồng nền ném ngoại lệ: xử lý như một lượt thất bại
            on_done=finished,
            name="LoadLoginSessions",                       # ◄ tên tác vụ, hiện trong nhật ký
        )

    def _on_loaded(self, request: int, result: Any) -> None:
        """Kết quả của một lượt nạp (chạy trên luồng giao diện)."""
        if request != self._request:        # Đã có lượt nạp mới hơn: bỏ kết quả về muộn này
            return
        if not isinstance(result, dict) or result.get("success") is not True:  # ◄ `None` (ngoại lệ) hoặc dict báo thất bại
            message = result.get("message") if isinstance(result, dict) else None
            self._failures += 1                             # ◄ lượt tự nạp kế tiếp sẽ thưa hơn
            self._set_status(f"Không nạp được phiên đăng nhập: {message or 'lỗi kết nối CSDL'}", error=True)  # ◄ báo ở dòng dưới bảng; KHÔNG bật hộp thoại vì hàm này còn chạy tự động
            return                                          # ◄ giữ nguyên bảng đang hiện
        self._failures = 0                                  # ◄ thành công: khoảng cách tự nạp về mức bình thường
        self._sessions = build_sessions(result)
        self._activity_available = result.get("activity_available", True) is not False  # ◄ thiếu khóa này (dịch vụ giả lập) thì coi như có bảng ghi nhịp
        self._limit_reached = len(self._sessions) >= SESSION_LIST_LIMIT  # ◄ nạp về đúng bằng giới hạn: có thể còn phiên chưa hiện
        self._loaded_at = datetime.now()                    # ◄ giờ máy, chỉ dùng cho chữ "cập nhật lúc"
        self._render()
```

**Vì sao cần số thứ tự `request`.** Quản trị viên bấm tài khoản A rồi bấm ngay tài khoản B. Hai lượt nạp chạy ở hai luồng nền, và lượt của A có thể về SAU lượt của B. Không có chốt ở dòng 415 thì bảng đang ghi "của B" lại hiện phiên của A. Mỗi lượt mang theo số của mình; chỉ lượt có số bằng `self._request` (lượt mới nhất) được vẽ.

**Lượt nạp lỗi không xóa bảng.** Mất mạng vài giây thì quản trị viên vẫn thấy dữ liệu của lượt trước, kèm dòng chữ đỏ báo không nạp được. Dòng "cập nhật lúc" cho biết dữ liệu đó có từ khi nào.

### Dòng 429–453 — `_shown_sessions()` và `_row_values()`: lọc, sắp xếp, dựng một dòng

```python
    # ------------------------------------------------------------------
    # Hiển thị
    # ------------------------------------------------------------------
    def _shown_sessions(self) -> List[LoginSession]:
        """Lọc các phiên đã nạp theo tài khoản và chế độ xem đang chọn, rồi sắp thứ tự hiển thị."""
        sessions = [session for session in self._sessions
                    if self._scope_user_id is None or session.user_id == self._scope_user_id]  # ◄ lọc theo tài khoản đang xem
        if self.view == VIEW_HISTORY:
            return sessions                 # CSDL đã trả về theo thứ tự mới nhất trước
        sessions = [session for session in sessions if session.active]  # ◄ chế độ "Đang đăng nhập": chỉ phiên còn hiệu lực
        # Đang mở phần mềm đứng trước; trong mỗi nhóm thì phiên đăng nhập gần đây hơn đứng trước
        # (sắp xếp ổn định: giữ thứ tự "mới nhất trước" của CSDL)
        return sorted(sessions, key=lambda session: not session.online)  # ◄ khóa `False` (đang mở) đứng trước khóa `True`

    def _row_values(self, session: LoginSession) -> tuple:
        device = session.device
        return (
            session.username or session.email,              # ◄ tài khoản chưa có tên hiển thị thì hiện email
            device.machine or "(không rõ)",     # Phiên do bản phần mềm cũ tạo không ghi tên máy
            device.windows_user,                            # ◄ ví dụ `CONGTY\an.nguyen`
            device.address_text,                            # ◄ "Máy chủ CSDL" khi phần mềm chạy ngay trên máy chủ
            login_method(device.app),
            self._format(session.created_at),               # ◄ giờ đăng nhập, đã đổi sang giờ của máy
            status_text(session, self._format),
        )
```

`sorted()` của Python là sắp xếp ổn định: các phần tử có khóa bằng nhau giữ nguyên thứ tự ban đầu. CSDL đã trả phiên mới nhất trước, nên sau khi sắp, nhóm "đang mở phần mềm" đứng trên, và trong mỗi nhóm phiên đăng nhập gần đây hơn vẫn đứng trước.

Thứ tự bảy giá trị trong `_row_values()` phải trùng thứ tự khai báo ở `_COLUMNS`.

### Dòng 455–503 — `_render()`, `_set_status()`, `_update_status()`: vẽ bảng và dòng tóm tắt

```python
    def _render(self) -> None:
        """Vẽ lại bảng theo dữ liệu đang có; giữ nguyên dòng đang chọn và vị trí cuộn."""
        table = self.table
        selection = table.selection()
        selected = selection[0] if selection else None      # ◄ mã dòng đang chọn trước khi vẽ lại
        top = table.yview()[0]                              # ◄ vị trí cuộn hiện tại (0.0 = đầu bảng)

        children = table.get_children()
        if children:
            table.delete(*children)                         # ◄ xóa mọi dòng trong một lời gọi
        self._rows = {}
        for session in self._shown_sessions():
            item = str(session.session_id)                  # ◄ mã dòng = mã phiên: lần vẽ sau tìm lại được đúng dòng đang chọn
            if item in self._rows:          # Không thể có hai phiên trùng mã; phòng dữ liệu lạ
                continue
            self._rows[item] = session
            table.insert("", "end", iid=item, values=self._row_values(session),
                         tags=() if session.active else ("ended",))  # ◄ phiên đã kết thúc mang thẻ `ended` (chữ xám)

        if selected is not None and selected in self._rows:
            table.selection_set(selected)                   # ◄ phiên đang chọn vẫn còn trong bảng: chọn lại
        table.yview_moveto(top)                             # ◄ trả bảng về vị trí cuộn cũ
        self._on_select()                                   # ◄ mở hoặc khóa nút đăng xuất theo dòng đang chọn
        self._update_status()

    def _set_status(self, text: str, *, error: bool = False) -> None:
        self.status_label.configure(text=text, text_color=ERROR_TEXT if error else SECONDARY_TEXT)

    def _update_status(self) -> None:
        """Dòng tóm tắt dưới bảng."""
        if self._loaded_at is None:
            return                                          # ◄ chưa nạp được lần nào: giữ câu đang hiện ("Chưa nạp..." hoặc câu báo lỗi)
        shown = list(self._rows.values())
        if self.view == VIEW_HISTORY:
            parts = [f"{len(shown)} lần đăng nhập" if shown else "Chưa có lần đăng nhập nào được ghi lại"]
            if self._limit_reached:
                parts.append(f"chỉ hiện {SESSION_LIST_LIMIT} lần mới nhất")
            parts.append("phiên đã kết thúc quá 30 ngày được dọn tự động")  # ◄ nhắc giới hạn của lịch sử
        else:
            parts = [f"{len(shown)} phiên đang đăng nhập" if shown else "Không có phiên nào đang đăng nhập"]
            if shown and self._activity_available:          # ◄ chỉ đếm "đang mở phần mềm" khi CSDL có bảng ghi nhịp
                parts.append(f"{sum(1 for session in shown if session.online)} đang mở phần mềm")
            if self._limit_reached:
                parts.append(f"chỉ hiện {SESSION_LIST_LIMIT} phiên mới nhất")
        parts.append(f"cập nhật lúc {self._loaded_at:%H:%M:%S}")  # ◄ giờ:phút:giây của lượt nạp gần nhất
        if not self._activity_available:                    # ◄ CSDL chưa có bảng ghi nhịp: nói rõ cách bật
            parts.append("CSDL chưa chạy docs/database/07_table_auth_session_activity.sql "
                         "nên chưa biết phiên nào đang mở phần mềm")
        self._set_status(" · ".join(parts))                 # ◄ ghép các phần bằng dấu chấm giữa
```

Bảng được vẽ lại 20 giây một lần trong lúc quản trị viên có thể đang chọn một dòng để chuẩn bị bấm đăng xuất. Vì mã dòng là mã phiên, `_render()` chọn lại được đúng phiên đó sau khi vẽ. Nếu phiên đã biến khỏi bảng (người kia vừa tự đăng xuất), không còn dòng nào được chọn và nút đăng xuất tự khóa.

Ví dụ dòng tóm tắt: `3 phiên đang đăng nhập · 2 đang mở phần mềm · cập nhật lúc 14:03:22`.

### Dòng 505–552 — `revoke_selected()`: đăng xuất một thiết bị

```python
    # ------------------------------------------------------------------
    # Đăng xuất một thiết bị
    # ------------------------------------------------------------------
    def revoke_selected(self) -> None:                      # ◄ lệnh của nút "Đăng xuất thiết bị đã chọn"
        """Nút "Đăng xuất thiết bị đã chọn": thu hồi đúng phiên của dòng đang chọn."""
        page = self._page
        session = self.selected_session()
        if session is None:                                 # ◄ bình thường nút đã khóa; đây là lớp phòng thứ hai
            page.show_warning("Chưa chọn phiên", "Hãy chọn một dòng trong bảng phiên đăng nhập.")
            return
        if not session.active:                              # ◄ phiên vừa kết thúc trong lúc quản trị viên đang nhìn
            page.show_info("Phiên đã kết thúc", "Phiên này đã kết thúc nên không cần đăng xuất nữa.")
            return
        if session.is_current:                              # ◄ không tự đăng xuất chính mình bằng nút này
            page.show_warning("Không thực hiện được",
                              "Đây là phiên bạn đang dùng trên máy này.\n"
                              "Muốn đăng xuất, hãy dùng nút Đăng xuất của phần mềm.")
            return
        revoke = getattr(page.db, "revoke_session_by_id", None)  # ◄ hàm thu hồi một phiên của dịch vụ CSDL
        if not callable(revoke):
            page.show_error("Không thực hiện được", "Dịch vụ CSDL của phần mềm không hỗ trợ đăng xuất từng thiết bị.")
            return
        name = session.username or session.email            # ◄ tên dùng trong câu hỏi và câu báo kết quả
        machine = session.device.machine or "thiết bị đã chọn"
        if not page.ask_ok_cancel(                          # ◄ hỏi lại trước khi làm
                "Đăng xuất thiết bị",
                f"Đăng xuất tài khoản {name} khỏi {machine}?\n\n"
                f"Nếu phần mềm đang mở ở máy đó, nó sẽ quay về màn hình đăng nhập trong khoảng "
                f"{SESSION_CHECK_SECONDS} giây. Tài khoản vẫn đăng nhập lại được."):  # ◄ con số lấy từ hằng số, không gõ tay
            return

        logger.info("Đăng xuất từ xa phiên %s của người dùng %s", session.session_id, name)  # ◄ lưu vết: mã phiên và tên tài khoản, không ghi token
        self.revoke_button.configure(state="disabled")      # ◄ khóa nút trong lúc chờ, tránh bấm hai lần

        def on_success(result) -> None:                     # ◄ chạy trên luồng giao diện
            if isinstance(result, dict) and result.get("success"):
                page.show_info("Thành công", f"Đã đăng xuất tài khoản {name} khỏi {machine}.")
            else:
                message = result.get("message") if isinstance(result, dict) else None
                page.show_error("Lỗi kết nối", f"{message or 'Không thể đăng xuất thiết bị'}.\nVui lòng thử lại sau.")
            self.reload()                                   # ◄ nạp lại để phiên vừa thu hồi biến khỏi danh sách "Đang đăng nhập"

        def on_error(error) -> None:
            page.show_error("Lỗi kết nối", f"Không thể đăng xuất thiết bị: {error}.\nVui lòng thử lại sau.")
            self._on_select()                               # ◄ lỗi: mở lại nút theo dòng đang chọn

        page.run_async(lambda: revoke(session.session_id, session.email),  # ◄ luồng nền; truyền mã phiên và email của tài khoản sở hữu phiên
                       on_success=on_success, on_error=on_error, loading=True, name="RevokeLoginSession")  # ◄ `loading=True`: che màn hình trong lúc chờ
```

**Bốn chốt trước khi ghi vào CSDL.**

| Chốt | Dòng | Lý do |
|---|---|---|
| Chưa chọn dòng nào | 512 | Không có gì để thu hồi |
| Phiên đã kết thúc | 515 | Thu hồi lần nữa không có tác dụng |
| Phiên của chính máy này | 518 | Quản trị viên sẽ tự đưa mình ra; đã có nút Đăng xuất làm việc đó gọn hơn |
| Người dùng bấm "Cancel" ở câu hỏi | 529 | Thao tác ảnh hưởng tới người khác |

Chốt thứ ba chỉ chặn phiên đang dùng trên máy này. Quản trị viên vẫn đăng xuất được phiên của chính mình ở MÁY KHÁC (ví dụ quên đăng xuất ở máy phòng họp).

**Điều xảy ra ở máy bị đăng xuất.** `revoke_session_by_id()` đặt `RevokedAt` cho đúng một dòng của `dbo.AuthSessions`. Trong vòng `SESSION_CHECK_SECONDS` giây, `SessionWatcher` ở máy đó hỏi `check_session()`, nhận trạng thái `REVOKED`, và `App` đưa người dùng về màn hình đăng nhập kèm câu "Tài khoản của bạn vừa bị đăng xuất khỏi máy này từ xa". Máy đang tắt phần mềm thì ở lần mở sau, phiên ghi nhớ bị từ chối và người dùng phải nhập lại mật khẩu.

**Kiểm thử.** `tests/test_gui_home_sessions.py` (29 ca) dựng trang chủ thật với dịch vụ CSDL giả lập: liệt kê, lọc theo tài khoản, kết quả về muộn, tự nạp lại, bốn chốt ở trên và việc gọi đúng `revoke_session_by_id()`. Lớp `SessionRowTests` trong `tests/test_login_sessions.py` kiểm tra các hàm cấp module của tệp này mà không cần Tk.

**Lưu ý khi sửa tệp này**

- Thêm cột: sửa `_COLUMNS` và bộ giá trị trong `_row_values()` theo cùng thứ tự; cột có thể ẩn khi bảng hẹp thì thêm vào `_OPTIONAL_COLUMNS`.
- Hàm `work` trong `reload()` chạy ở luồng nền. Mọi giá trị nó cần phải được đọc trước, trên luồng giao diện.
- Câu báo trong dòng trạng thái không được dùng hộp thoại: `reload()` còn chạy tự động 20 giây một lần.
- Đổi chu kỳ: sửa `SESSION_*` trong `src/utils/constants.py`, không gõ số vào tệp này.
