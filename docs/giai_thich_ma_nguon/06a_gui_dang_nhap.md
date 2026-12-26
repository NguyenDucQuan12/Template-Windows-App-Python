# Giao diện đăng nhập (cửa sổ LoginWindow)

Tệp này dựng cửa sổ đăng nhập — cửa sổ đầu tiên người dùng thấy khi mở phần mềm. Trong một cửa sổ có ba biểu mẫu thay nhau (đăng nhập, quên mật khẩu bằng mã OTP gửi qua email, tạo tài khoản), nút đăng nhập bằng Google qua trình duyệt và việc tự đăng nhập lại bằng phiên đã ghi nhớ. Mọi việc phải chờ máy chủ (CSDL, email, Google) đều chạy ở luồng nền, có thời hạn chờ và hủy được; cửa sổ chỉ nhận kết quả qua một hàng đợi nên không bị đứng.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/gui/login_gui.py`](../../src/gui/login_gui.py) | 1157 | Lớp `LoginWindow`: ba biểu mẫu, đăng nhập bằng mật khẩu / Google / phiên đã lưu, OTP, cơ chế chạy nền có thời hạn |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Các mô-đun mà cửa sổ này gọi tới có tài liệu riêng; ở đây chỉ nhắc tên và dẫn sang:

| Mô-đun | Dùng để làm gì ở đây | Tài liệu |
|---|---|---|
| `src/gui/images.py`, `src/gui/dpi.py` | Nạp ảnh; ẩn/hiện thanh tiến trình | `04_gui_ha_tang.md` |
| `src/core/paths.py` | `app_file()`: đường dẫn trong thư mục cài đặt | `02_core.md` |
| `src/utils/resource.py`, `src/utils/secure_session_store.py` | Đường dẫn tài nguyên; nơi lưu phiên ghi nhớ (`SessionStore`) | `03_utils.md` |
| `src/services/auth_adapter.py` | `DatabaseAuthAdapter`, `AuthSession`, các lớp lỗi | `12b_xac_thuc.md` |
| `src/services/database_service.py` | `MyDatabase`: OTP, đổi mật khẩu, đăng ký | `12a_database_service.md` |
| `src/auth/google_auth.py` | `GoogleAuthService`: bước đăng nhập trên trình duyệt | `15b_tac_vu_va_oauth.md` |
| Mô-đun `services.email_service` | `InternalEmailSender`: gửi thư chứa mã OTP | `12e_email_service.md` |
| `src/main.py` | Nơi tạo cửa sổ này và nhận kết quả đăng nhập | `05_main.md` |

### Kiến thức nền cần nắm trước khi đọc

**1. Hai luồng và một hàng đợi.** Tk chỉ cho luồng giao diện đụng vào widget, còn luồng giao diện thì không được làm việc lâu (giải thích kỹ ở phần "Kiến thức nền" của `04_gui_ha_tang.md`). Cửa sổ đăng nhập là một `AppToplevel` (cửa sổ phụ dùng chung của ứng dụng, xem `04_gui_ha_tang.md`), không kế thừa `BasePage`, nên nó có cơ chế chạy nền của riêng mình, gồm thêm ba thứ: hạn chờ, hủy giữa chừng và thu hồi token đã cấp nhưng không dùng tới. MỌI thao tác trong tệp đều đi theo một đường:

```text
LUỒNG GIAO DIỆN (Tk)                                    LUỒNG NỀN "Authentication"
────────────────────                                    ──────────────────────────
bấm nút → check_login() / reset_password() / ...
  └─ _submit(hàm, đối số, kind=...)
       ├─ _begin(): tăng mã thao tác, tạo tín hiệu hủy,
       │            đặt hạn 45 giây, khóa biểu mẫu
       └─ tạo luồng nền  ──────────────────────────────►  worker(): gọi hàm (CSDL, email...)
                                                             │ trả kết quả hoặc ném lỗi
_poll()  (50 ms chạy một lần)  ◄── hàng đợi self._events ──  put((mã thao tác, loại, kết quả))
  ├─ quá hạn?         → bật tín hiệu hủy, mở biểu mẫu, báo "Hết thời gian chờ"
  ├─ mã thao tác cũ?  → bỏ kết quả (thu hồi token nếu vừa được cấp)
  └─ rẽ theo loại     → auth / error / message / otp_sent / oauth_info
```

Hàm chạy ở luồng nền không bao giờ đụng widget; nó chỉ `return` một giá trị hoặc `raise` một lỗi. Mọi hộp thoại, mọi thay đổi trên biểu mẫu đều do `_poll()` làm trên luồng giao diện.

**2. Mã thao tác và tín hiệu hủy.** Python không dừng được một luồng đang chạy. Vì vậy "hủy" trong tệp này nghĩa là "không nhận kết quả nữa", làm bằng hai lớp chắn:

- `self._operation` là một số đếm. Mỗi thao tác mới lấy số kế tiếp và gắn số đó vào kết quả của mình. Khi hết hạn, bị hủy hay cửa sổ đóng, số đếm được tăng thêm 1, nên kết quả mang số cũ tới muộn sẽ bị `_poll()` bỏ.
- `self._cancel` là một `threading.Event` (cờ dùng chung giữa các luồng) tạo riêng cho từng thao tác. Luồng nền xem cờ này ngay trước khi bỏ kết quả vào hàng đợi; cờ đã bật thì nó tự bỏ kết quả, và nếu kết quả là một phiên vừa được cấp token thì thu hồi token đó trên CSDL để không còn token "mồ côi".

**3. Các cờ trạng thái của cửa sổ.**

| Thuộc tính | Ý nghĩa | Đổi ở đâu |
|---|---|---|
| `_busy` | Đang có thao tác chạy, biểu mẫu bị khóa | `_set_busy()` |
| `_operation` | Mã thao tác hiện hành | `_begin()`; tăng thêm ở mỗi lần hết hạn / hủy / đóng |
| `_cancel` | Tín hiệu hủy của thao tác hiện hành | Tạo mới ở `_begin()`; bật ở `_poll()` (hết hạn), `_cancel_oauth_wait()`, `destroy()` |
| `_deadline` | Hạn chót của thao tác, tính theo `time.monotonic()` | `_begin()` (+45 giây), `_start_oauth()` (+130 giây), `_poll()` khi OAuth sang bước 2 (+45 giây) |
| `_thread` | Luồng nền gần nhất | `_submit()` |
| `_oauth_waiting` | Đang chờ người dùng đăng nhập trên trình duyệt | `_start_oauth()`, `_poll()`, `_cancel_oauth_wait()` |
| `_completed` | Đã đăng nhập xong, không nhận thêm thao tác | `_complete_login()` |
| `_closed` | Cửa sổ đã đóng | `destroy()` |
| `_auto_login_allowed` | Còn được phép tự đăng nhập bằng phiên đã lưu | Tắt ngay khi người dùng tự thao tác |

**4. Năm loại kết quả.** Luồng nền gửi về bộ ba `(mã thao tác, loại, kết quả)`; `_poll()` rẽ nhánh theo loại:

| Loại (`kind`) | Kết quả mang theo | Ai gửi | `_poll()` làm gì |
|---|---|---|---|
| `"auth"` | Một `AuthSession` | `adapter.password_login`, `adapter.restore`, `adapter.oauth_login` | `_complete_login()`: lưu/xóa phiên ghi nhớ, gọi `on_success`, đóng cửa sổ |
| `"error"` | Một `AuthError` | Mọi hàm nền khi ném lỗi; callback `failure` của OAuth | Hộp cảnh báo; riêng `InvalidSession` thì xóa tệp phiên đã lưu |
| `"message"` | Chuỗi thông báo | Đổi mật khẩu, tạo tài khoản | Hộp thông báo |
| `"otp_sent"` | Chuỗi thông báo | Gửi mã OTP | Khóa nút "Lấy OTP" 30 giây rồi hộp thông báo |
| `"oauth_info"` | Bộ `(provider, remember, info)` | Callback `success` của OAuth | Chạy tiếp bước kiểm tra với CSDL; biểu mẫu vẫn khóa |

**5. Phiên đăng nhập và "ghi nhớ".** Đăng nhập thành công cho ra một `AuthSession` (`src/services/auth_adapter.py`) gồm `email`, `permission`, `provider`, `token`, `expires_at`, `warning`, `newly_issued`, `remembered`. Có tích "Ghi nhớ" thì token có hạn 30 ngày, được Windows mã hóa (DPAPI) rồi ghi vào `%LOCALAPPDATA%\<APP_NAME_SYSTEM>\Auth\remembered-session.bin`; không tích thì token có hạn 1 ngày và chỉ nằm trong bộ nhớ. Lần mở phần mềm sau, cửa sổ đọc tệp đó và hỏi lại CSDL xem token còn dùng được không — đó là "tự đăng nhập".

**6. Cặp màu (sáng, tối).** Widget CustomTkinter nhận màu dạng một cặp `("màu khi giao diện sáng", "màu khi giao diện tối")`, tự chọn đúng màu và tự vẽ lại khi người dùng đổi chế độ. Vì vậy trong tệp không có dòng nào hỏi "đang sáng hay tối".

---

## `src/gui/login_gui.py`

**Vai trò.** Lớp `LoginWindow` được tạo ở đúng một nơi trong phần mềm: `App.open_window_login()` của `src/main.py`, kèm hai hàm gọi lại `on_success(AuthSession)` và `on_close()` (cả hai chỉ xếp việc vào hàng đợi giao diện của `App`). Bộ test `tests/test_gui_smoke.py` (lớp `LoginWindowTests`) cũng tạo cửa sổ này với CSDL giả. Tệp dựa vào `DatabaseAuthAdapter` để kiểm tra mật khẩu / phiên đã lưu / danh tính Google, vào `MyDatabase` cho OTP và đăng ký, vào `SessionStore` để lưu phiên ghi nhớ, vào `GoogleAuthService` cho bước trình duyệt và vào `InternalEmailSender` để gửi thư OTP.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Import, `logger` | 1–36 | Thư viện chuẩn và các mô-đun của dự án |
| Hằng số OTP, thời hạn, độ dài mật khẩu | 38–52 | Độ dài/bảng ký tự OTP, thời gian chờ, giới hạn mật khẩu |
| Hằng số màu | 54–64 | Cặp màu (sáng, tối) của cửa sổ |
| `NewAccountError` | 67–68 | Lỗi có thông báo hiện được cho người dùng |
| `LoginWindow.__init__` | 74–163 | Trạng thái, nơi lưu phiên, dựng cửa sổ, cho cửa sổ hiện, các lời hẹn đầu tiên |
| `_load_image`, `_make_card`, `_make_entry`, `_make_link_button` | 165–195 | Bốn hàm dựng widget dùng chung |
| `_schedule` | 197–219 | Hẹn giờ có ghi sổ |
| `create_login_frame` | 221–313 | Biểu mẫu đăng nhập |
| `_open_database_setup` | 315–322 | Liên kết "Cấu hình kết nối CSDL" |
| `open_forgot_password_frame` | 324–369 | Biểu mẫu quên mật khẩu |
| `open_create_account_frame` | 371–408 | Biểu mẫu tạo tài khoản |
| `toggle_password`, `_current_frame` | 410–428 | Hiện/che mật khẩu; biểu mẫu nào đang mở |
| `_set_busy`, `_apply_otp_cooldown` | 430–478 | Khóa/mở biểu mẫu; khóa nút "Lấy OTP" theo giờ |
| `_begin`, `_submit` | 480–550 | Bắt đầu một thao tác; chạy hàm ở luồng nền |
| `_poll` | 552–637 | Kiểm tra hạn chờ, nhận kết quả từ hàng đợi |
| `check_login`, `try_auto_login_from_session` | 639–708 | Đăng nhập bằng mật khẩu; tự đăng nhập bằng phiên đã lưu |
| `_revoke_later`, `_complete_login` | 710–793 | Thu hồi token thừa; hoàn tất đăng nhập |
| `_start_oauth`, `_cancel_oauth_wait`, hai hàm bấm nút | 795–893 | Đăng nhập Google/Facebook, hủy chờ |
| `password_too_long` | 895–901 | Mật khẩu có vượt giới hạn của CSDL không |
| `is_valid_email`, `back_to_login_frame` | 903–928 | Kiểm tra dạng email; quay về biểu mẫu đăng nhập |
| `generate_random_otp`, `get_otp_for_reset_password`, `get_otp_for_reset_password_in_thread` | 930–1005 | Sinh, lưu và gửi mã OTP |
| `reset_password`, `update_password_for_user_in_thread` | 1007–1048 | Đổi mật khẩu bằng OTP |
| `create_new_account`, `create_new_account_login_in_thread` | 1050–1096 | Đăng ký tài khoản |
| `on_closing`, `destroy` | 1098–1149 | Đóng cửa sổ và dọn dẹp |
| Khối `if __name__ == "__main__"` | 1151–1157 | Mở riêng cửa sổ để xem thử |

### Dòng 1–14 — Docstring đầu tệp và import thư viện

```python
"""
Giao diện đăng nhập chương trình
"""
from __future__ import annotations      # ◄ hoãn việc tính các ghi chú kiểu (type hint): chúng không chạy lúc định nghĩa hàm
import queue                            # ◄ hàng đợi an toàn luồng: luồng nền bỏ kết quả vào, luồng giao diện lấy ra
import threading                        # ◄ tạo luồng nền, tín hiệu hủy `Event` và khóa `Lock`
import time                             # ◄ `time.monotonic()`: đồng hồ chỉ tăng, dùng để tính hạn chờ
import logging                          # ◄ ghi nhật ký
import string                           # ◄ bảng chữ cái và chữ số có sẵn, dùng để dựng bảng ký tự của OTP
import secrets                          # ◄ nguồn ngẫu nhiên an toàn của hệ điều hành, dùng để sinh mã OTP
from datetime import datetime, timedelta, timezone    # ◄ tính thời điểm hết hạn của OTP theo giờ UTC
import re                               # ◄ biểu thức chính quy, dùng để kiểm tra dạng email
# ◄ `messagebox`: hộp thoại thông báo chuẩn của Windows; `TclError`: lỗi Tk ném ra khi widget/lệnh không còn hợp lệ
from tkinter import messagebox, TclError
import customtkinter as ctk             # ◄ thư viện giao diện: khung, nhãn, ô nhập, nút bấm của cửa sổ đăng nhập
```

`time.monotonic()` khác `time.time()` ở chỗ nó không bị ảnh hưởng khi người dùng hoặc Windows chỉnh lại giờ máy, nên hợp để đo "đã trôi qua bao lâu". Mọi hạn chờ trong tệp (`_deadline`, `_otp_cooldown_until`) đều tính bằng đồng hồ này.

### Dòng 16–19 — Mẹo chạy thử trực tiếp tệp này (đang tắt)

```python
# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
# import os,sys
# PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(PROJECT_DIR)
```

Bốn dòng này đều là chú thích nên không chạy. Khi phần mềm chạy bình thường (`python src/main.py`), Python tự đưa thư mục `src` vào đường dẫn tìm mô-đun, nên các dòng `from core...`, `from gui...` bên dưới chạy được. Nếu chạy thẳng `python src/gui/login_gui.py` thì Python chỉ đưa `src/gui` vào, và `from core.paths import app_file` sẽ báo `ModuleNotFoundError`. Bỏ dấu `#` ở ba dòng cuối thì `PROJECT_DIR` là thư mục `src` (lùi hai cấp từ `src/gui/login_gui.py`) và được thêm vào `sys.path`; khi đó khối chạy thử ở cuối tệp (dòng 1151–1157) mới mở được cửa sổ.

### Dòng 21–36 — Import các mô-đun của dự án và tạo logger

```python
from core.paths import app_file                             # ◄ đường dẫn tới một tệp nằm trong thư mục cài đặt
from gui.app_toplevel import AppToplevel                    # ◄ lớp cha của cửa sổ đăng nhập: cửa sổ phụ hiện một lần, đúng icon
from gui.dpi import hide_grid_widget, show_grid_widget      # ◄ ẩn/hiện widget đặt bằng `grid` mà không bị tự hiện lại khi đổi DPI
from gui.images import load_ctk_image                       # ◄ nạp ảnh đã thu nhỏ, có bản cho giao diện sáng và tối
# ◄ bảng đường dẫn tệp, tệp cấu hình OAuth của Google, phạm vi quyền xin Google cấp, bảng đường dẫn ảnh
from utils.constants import FILE_PATH, GOOGLE_CLIENT_SECRET_FILE, GOOGLE_OAUTH_SCOPES, IMAGE
from utils.resource import resource_path                    # ◄ đổi đường dẫn tài nguyên thành tuyệt đối, đúng cả khi đã đóng gói exe
# ◄ nơi lưu phiên ghi nhớ (mã hóa bằng DPAPI), lớp lỗi của nó, và hàm dọn mật khẩu/token khỏi tệp cấu hình đời cũ
from utils.secure_session_store import SessionStore, StoreError, scrub_legacy_config
# ◄ lớp xác thực với CSDL, kiểu kết quả `AuthSession`, ba lớp lỗi và số ngày ghi nhớ đăng nhập (30)
from services.auth_adapter import DatabaseAuthAdapter, AuthSession, AuthError, InvalidSession, BackendUnavailable, REMEMBER_DAYS
from services import app_notices                            # ◄ các thông báo do phần mềm tự tạo; ở đây dùng `notify_new_account()` sau khi đăng ký
from services.database_service import MyDatabase            # ◄ dịch vụ CSDL; tên lớp chỉ dùng làm ghi chú kiểu ở `__init__`
from services.email_service import InternalEmailSender      # ◄ bộ gửi thư tự động (thư chứa mã OTP)
from auth.google_auth import GoogleAuthError, GoogleAuthService    # ◄ đăng nhập Google qua trình duyệt và lớp lỗi của nó



logger = logging.getLogger(__name__)    # ◄ logger tên "gui.login_gui", ghi chung tệp log do `src/main.py` cấu hình
```

Ba lớp lỗi được nhập về có quan hệ cha–con: `InvalidSession` và `BackendUnavailable` đều kế thừa `AuthError`. Quy ước của dự án là thông báo trong một `AuthError` "đã làm sạch", tức được viết sẵn cho người dùng đọc và không chứa chuỗi kết nối, câu SQL hay token; vì thế `_poll()` hiện nguyên văn nó lên hộp thoại.

### Dòng 38–52 — Hằng số của OTP, các thời hạn chờ và độ dài mật khẩu

```python
# Sau khi gửi OTP, khóa nút "Lấy OTP" bấy nhiêu giây để tránh gửi mail liên tục
OTP_RESEND_COOLDOWN_SECONDS = 30        # ◄ dùng ở `_poll()` khi nhận kết quả loại "otp_sent"
# Mã OTP gửi qua email dài bấy nhiêu ký tự: (OTP_LENGTH - 1) chữ/số + 1 ký hiệu ở cuối
OTP_LENGTH = 8                          # ◄ dùng ở `generate_random_otp()`
# Chữ và số dùng trong OTP, đã bỏ các ký tự dễ nhìn nhầm khi đọc từ email rồi gõ lại: 0/O và 1/l/I
# ◄ biểu thức sinh (generator): duyệt 62 ký tự a–z, A–Z, 0–9 và chỉ giữ ký tự không nằm trong "0O1lI" → còn 57 ký tự
OTP_ALPHABET = "".join(char for char in string.ascii_letters + string.digits if char not in "0O1lI")
# Ký hiệu cuối mã OTP: chỉ dùng ký hiệu gõ được trên mọi bàn phím
OTP_SYMBOLS = "*%#$@"                   # ◄ ký tự cuối của mã OTP được chọn trong 5 ký hiệu này
# Thời gian tối đa (giây) để người dùng đăng nhập Google/Facebook xong trên trình duyệt: chọn tài khoản,
# nhập mật khẩu, xác thực 2 bước. Trang chủ cũng chờ 120 giây khi liên kết tài khoản Google.
OAUTH_TIMEOUT_SECONDS = 120             # ◄ truyền cho dịch vụ OAuth trong `_start_oauth()`
# Thời gian tối đa (giây) cho một thao tác với máy chủ (đăng nhập, gửi OTP, đổi mật khẩu...)
OPERATION_TIMEOUT_SECONDS = 45          # ◄ `_begin()` cộng số này vào đồng hồ để ra hạn chót của mỗi thao tác
# Giới hạn độ dài mật khẩu của CSDL (services/database_service.py kiểm tra cùng con số này)
MAX_PASSWORD_LENGTH = 1024              # ◄ dùng ở `password_too_long()`; tính theo đơn vị UTF-16, không theo số ký tự nhìn thấy
```

Một mã OTP có dạng 7 ký tự chữ/số + 1 ký hiệu, ví dụ `kT7pWq3#`. Số mã có thể có là 57⁷ × 5 ≈ 9,8 nghìn tỉ, trong khi CSDL chỉ cho nhập sai tối đa 5 lần cho mỗi mã (`verify_and_consume_otp()` trong `src/services/database_service.py`), nên không đoán mò được.

Ba hằng số thời gian liên quan nhau như sau:

| Tình huống | Hạn chờ | Ai báo hết hạn |
|---|---|---|
| Thao tác thường (đăng nhập, OTP, đổi mật khẩu, đăng ký) | 45 giây | `_poll()` của cửa sổ |
| Chờ người dùng đăng nhập trên trình duyệt | 120 giây | Dịch vụ OAuth tự báo lỗi qua callback |
| Dự phòng cho trường hợp dịch vụ OAuth không báo gì | 120 + 10 = 130 giây | `_poll()` của cửa sổ |

### Dòng 54–64 — Bảng màu của cửa sổ

```python
# Màu của cửa sổ đăng nhập. Mỗi màu là một cặp (giao diện sáng, giao diện tối): CustomTkinter tự lấy
# đúng màu theo chế độ đang dùng và tự vẽ lại khi người dùng đổi chế độ (xem gui/appearance.py).
# ◄ `WINDOW_COLOR` vừa là nền cửa sổ, vừa là màu "phía sau góc bo" của khung biểu mẫu (xem `_make_card`)
WINDOW_COLOR = ("#ffffff", "#242424")           # Nền cửa sổ = màu viền của ảnh nền tương ứng
CARD_COLOR = ("#D9D9D9", "#333333")             # Khung bo góc chứa biểu mẫu
TEXT_COLOR = ("black", "#f2f2f2")               # Chữ trên khung
MUTED_TEXT_COLOR = ("#404040", "#b5b5b5")       # Chữ phụ (liên kết cấu hình CSDL)
ENTRY_COLOR = ("black", "#161616")              # Nền ô nhập
ENTRY_TEXT_COLOR = ("white", "white")           # Chữ trong ô nhập
ENTRY_PLACEHOLDER_COLOR = ("white", "#c8c8c8")  # Chữ gợi ý khi ô nhập còn trống
LINK_HOVER_COLOR = ("#c4c4c4", "#454545")       # Nền của nút dạng liên kết khi rê chuột vào
# ◄ chỉ là MỘT chuỗi chứ không phải cặp: nút chính có cùng màu xanh ở cả hai chế độ
PRIMARY_COLOR = "#0085FF"                       # Nút hành động chính (Đăng nhập, Lấy OTP...)
```

Màu viết được theo hai cách: mã `#RRGGBB` (ví dụ `#D9D9D9` là xám nhạt) hoặc tên màu của Tk (`"black"`, `"white"`). `WINDOW_COLOR` được chọn trùng với màu viền của hai ảnh nền (`background_login_light.jpg` nền trắng, `background_login_dark.jpg` nền tối) để mép ảnh hòa vào cửa sổ. Chế độ sáng/tối do `src/gui/appearance.py` áp dụng lúc khởi động và khi người dùng đổi ở thanh điều hướng; tệp này chỉ khai báo màu.

### Dòng 67–68 — `NewAccountError`: lỗi có thông báo cho người dùng

```python
# ◄ kế thừa `AuthError`, nên luồng nền chuyển NGUYÊN VĂN thông báo của lỗi này lên hộp thoại (xem `_submit`)
class NewAccountError(AuthError):
    """Thông báo đã làm sạch, có thể hiển thị cho user."""
```

Dù mang tên "tài khoản mới", lớp này được cả ba hàm chạy nền trong tệp dùng để báo lỗi: gửi OTP (dòng 963), đổi mật khẩu (dòng 1026) và đăng ký (dòng 1065). Thân lớp chỉ có docstring, tức nó không thêm gì ngoài một cái tên riêng.

### Dòng 70–77 — Lớp `LoginWindow` và chữ ký của `__init__`

```python
class LoginWindow(AppToplevel):         # ◄ `AppToplevel`: cửa sổ phụ của ứng dụng (kế thừa `CTkToplevel`), sống nhờ cửa sổ gốc `master`
    """
    Giao diện đăng nhập chương trình
    """
    # ◄ dấu `*` buộc mọi tham số đứng sau nó phải truyền theo tên (auto_login=..., session_store=...)
    def __init__(self, master, on_success, on_close, software_name="Quan", *,
                 auto_login=True, session_store=None, account_service=None,
                 oauth_factories=None, database_service: MyDatabase = None,
                 on_configure_database=None):
```

| Tham số | `App.open_window_login()` truyền gì | Ý nghĩa |
|---|---|---|
| `master` | Chính cửa sổ `App` (đang ẩn lúc chưa đăng nhập) | Cửa sổ gốc sở hữu cửa sổ đăng nhập |
| `on_success` | `lambda auth: self.ui.post(self._on_login_result, generation, auth)` | Được gọi MỘT lần với `AuthSession` khi đăng nhập xong |
| `on_close` | `lambda: self.ui.post(self._on_login_closed, generation)` | Được gọi khi người dùng bấm X mà chưa đăng nhập |
| `software_name` | `APP_NAME_SYSTEM` | Tên phần mềm, in trong thư chứa mã OTP |
| `auto_login` | `self._allow_auto_login` | Có thử tự đăng nhập bằng phiên đã lưu không. `App` chỉ để `True` ở lần mở đầu tiên và ngay sau khi lưu cấu hình CSDL mới; sau khi đăng xuất là `False` |
| `session_store` | `self.session_store` (có thể `None`) | Nơi lưu phiên ghi nhớ; `None` thì cửa sổ tự tạo |
| `account_service` | Không truyền | Chỉ được cất vào `self.account_service`; trong tệp không có chỗ nào dùng |
| `oauth_factories` | Không truyền | Từ điển `{"google": hàm_tạo_dịch_vụ, ...}` để nơi gọi thay dịch vụ OAuth mặc định |
| `database_service` | `self.database_service` | Đối tượng `MyDatabase` dùng chung của cả phần mềm |
| `on_configure_database` | Một hàm, hoặc `None` khi quản trị viên đã khóa cấu hình | `None` thì không hiện liên kết "⚙ Cấu hình kết nối CSDL" |

Nhờ `from __future__ import annotations` ở dòng 4, ghi chú kiểu `database_service: MyDatabase` chỉ là thông tin cho người đọc và công cụ kiểm tra mã; Python không kiểm tra kiểu lúc chạy, nên bộ test truyền được một CSDL giả.

### Dòng 79–103 — `__init__` (1/4): các biến trạng thái

```python
        super().__init__(master)        # ◄ tạo cửa sổ Tk thật; phải gọi trước khi dùng bất kỳ hàm nào của widget
        # Khởi tạo các trạng thái
        # ◄ bật trong `destroy()`; `_schedule()`, `_begin()` và luồng nền đều xem cờ này trước khi làm tiếp
        self._closed = False                                                    # Cửa sổ này đã đóng hay chưa
        # ◄ bật trong `_complete_login()` ngay trước khi gọi `on_success`
        self._completed = False                                                 # Đã hoàn tất quá trình đăng nhập chưa, tránh đăng nhập nhiều lần
        # ◄ True = ĐANG BẬN (có thao tác chạy, biểu mẫu bị khóa); chỉ đổi qua `_set_busy()`
        self._busy = False                                                      # Giao diện có đang rảnh để xử lý các thao tác mới hay không
        # ◄ mã thao tác hiện hành; kết quả mang mã khác bị `_poll()` bỏ
        self._operation = 0                                                     # Đánh số các thao tác để loại các thao tác cũ
        # ◄ luồng nền gần nhất do `_submit()` tạo; nó còn chạy thì chưa cho bắt đầu thao tác mới
        self._thread = None                                                     # Dùng để theo dõi thread xác thực chính
        # ◄ `threading.Event`: cờ dùng chung giữa các luồng — `set()` để bật, `is_set()` để hỏi; mỗi thao tác có một cờ riêng
        self._cancel = threading.Event()                                        # Tín hiệu hủy thread
        # ◄ `threading.Lock`: khóa loại trừ, mỗi lúc chỉ một luồng giữ được; canh đoạn "xem đã hủy/đã đóng chưa rồi mới giao kết quả"
        self._delivery_lock = threading.Lock()                                  # Khóa luồng
        # ◄ `queue.Queue`: hàng đợi an toàn luồng, chứa các bộ ba (mã thao tác, loại, kết quả)
        self._events = queue.Queue()                                            # Tạo hàng đợi lưu trữ kết quả từ luồng
        # ◄ thực chất là một TẬP HỢP (`set`) các mã lời hẹn, không phải list
        self._timers = set()                                                    # List chứa các ID lệnh self.after(), dùng khi đóng cửa sổ sẽ hủy các lệnh này
        # ◄ tính theo `time.monotonic()`; `_poll()` so đồng hồ với mốc này
        self._deadline = 0.0                                                    # Mốc hết thời gian của thao tác
        # ◄ True trong lúc chờ người dùng đăng nhập trên trình duyệt
        self._oauth_waiting = False                                             # Đang đợi kết quả từ oauth
        # ◄ ở đây chưa tạo gì; `_start_oauth()` gán dịch vụ đang dùng vào để `destroy()` gọi được `cancel()` của nó (nếu có)
        self._oauth_service = None                                              # Tạo service xác thực bằng tài khoản MXH
        # ◄ tắt ngay khi người dùng tự thao tác (đăng nhập tay, đổi biểu mẫu) để việc tự đăng nhập không chen ngang
        self._auto_login_allowed = auto_login                                   # Cho phép tự đăng nhập nếu có lưu trữ thông tin đăng nhập
        # ◄ gán hai thuộc tính trên một dòng; `on_close` là hàm báo "người dùng ĐÓNG cửa sổ khi chưa đăng nhập"
        self.on_success, self.on_close = on_success, on_close                   # Hàm đăng nhập thành công, thất bại
        # ◄ chỉ dùng một chỗ: làm tên phần mềm trong thư chứa mã OTP
        self.software_name = software_name                                      # Tên chương trình
        # ◄ được gọi thẳng cho OTP / đổi mật khẩu / đăng ký (các hàm `..._in_thread`)
        self.database = database_service                                        # Dịch vụ cơ sở dữ liệu
        # ◄ gói ba cách đăng nhập (mật khẩu, phiên đã lưu, danh tính Google) và việc thu hồi token; dùng chung `database_service`
        self.adapter = DatabaseAuthAdapter(database_factory= database_service)  # Class xử lý các thao tác xác thực với backend
        # ◄ chỉ được cất lại; trong tệp không có chỗ nào dùng tới thuộc tính này
        self.account_service = account_service                                  # Nơi quản lý các tài khoản
        # ◄ `or {}`: không truyền thì dùng từ điển rỗng, để `self.oauth_factories.get(provider)` luôn gọi được
        self.oauth_factories = oauth_factories or {}                            # Cấu hình thông tin đăng nhập bằng Google hoặc Facebook
        # ◄ có thể là None; khối `try` ngay bên dưới sẽ tự tạo
        self.store = session_store                                              # Lưu phiên đăng nhập
        # ◄ khác None = nơi lưu phiên có vấn đề → không tự đăng nhập, không cho tích "Ghi nhớ"
        self._storage_warning = None                                            # Cảnh báo nếu có vấn đề với phiên đăng nhập
        # ◄ 0.0 = không phải chờ; `_poll()` đặt thành "bây giờ + 30 giây" mỗi khi gửi OTP xong
        self._otp_cooldown_until = 0.0                                          # Mốc thời gian được phép lấy OTP lần kế tiếp
        self.on_configure_database = on_configure_database                      # Mở hộp thoại cấu hình kết nối CSDL (None = không hiện liên kết)
```

Hai chú thích gốc dễ gây hiểu lầm, nên đọc theo mã:

- `_busy` mang nghĩa "đang bận": `False` là rảnh, `True` là biểu mẫu đang bị khóa.
- `on_close` không phải "đăng nhập thất bại". Đăng nhập sai chỉ hiện hộp cảnh báo và cho thử lại; `on_close` chỉ được gọi khi người dùng bấm nút X (xem `on_closing()` ở dòng 1098).

Toàn bộ các biến này chỉ được đọc/ghi trên luồng giao diện, trừ ba thứ có luồng nền đụng tới: `_cancel` (luồng nền chỉ hỏi `is_set()`), `_closed` (luồng nền chỉ đọc, và đọc trong lúc giữ `_delivery_lock`), `_events` (hàng đợi vốn an toàn luồng).

### Dòng 105–114 — `__init__` (2/4): nơi lưu phiên ghi nhớ và dọn tệp cấu hình đời cũ

```python
        # Kiểm tra nếu chưa truyền store thì tạo store mặc định
        try:
            if self.store is None:
                # Mặc định nơi lưu trữ phiên đăng nhập là: AppData\Local\<APP_NAME_SYSTEM>\Auth\remembered-session.bin
                self.store = SessionStore()             # ◄ ném `StoreError` nếu không xác định được thư mục LOCALAPPDATA
            # Tiến hành dọn các trường quan trọng như password, token khỏi file cấu hình
            # (đường dẫn tính từ thư mục cài đặt, không phụ thuộc thư mục đang đứng khi mở chương trình)
            # ◄ mở `src\config\login_information.json` trong thư mục cài đặt; còn khóa "password"/"session_token" thì xóa rồi ghi lại
            scrub_legacy_config(app_file(FILE_PATH["LOGIN_CONFIG"]))
        except (OSError, StoreError):                   # ◄ lỗi đọc/ghi tệp hoặc tệp cũ bị hỏng: không sập, chỉ ghi lại câu cảnh báo
            # ◄ có câu này thì: lúc mở hiện hộp cảnh báo, không tự đăng nhập, và không cho tích "Ghi nhớ đăng nhập"
            self._storage_warning = "Chưa xử lý được nơi lưu phiên/cấu hình cũ. Hãy kiểm tra hướng dẫn trước khi dùng ghi nhớ."
```

**Giá trị đi từ đâu tới đâu.**

- `App.__init__` (`src/main.py`) đã thử tạo `SessionStore()` từ trước và truyền vào đây. Nếu ở đó thất bại (`None`) thì cửa sổ thử lại một lần nữa; tạo xong cửa sổ, `App` lấy lại `self._login_window.store` để hai bên dùng chung một đối tượng.
- `FILE_PATH["LOGIN_CONFIG"]` là `src\config\login_information.json` (`src/utils/constants.py`). Đây là tệp của các bản phần mềm đời cũ, từng lưu thẳng mật khẩu và token. `scrub_legacy_config()` (`src/utils/secure_session_store.py`) chỉ xóa hai khóa `password`, `session_token` trong từng mục của danh sách `Login`; tệp không tồn tại, hoặc không còn hai khóa đó, thì không ghi gì cả.

**Tình huống lỗi.** Hai việc nằm chung một `try`, nên nếu `SessionStore()` ném lỗi thì bước dọn tệp cũ cũng bị bỏ qua trong lần mở này. Khối `except` chỉ bắt `OSError` và `StoreError`; hai loại này đã gồm cả tệp cấu hình cũ bị hỏng, vì `scrub_legacy_config()` đổi lỗi JSON và lỗi bảng mã (tệp không phải UTF-8) thành `StoreError`.

### Dòng 116–135 — `__init__` (3/4): chỗ giữ sẵn cho khung, ô nhập và bộ gửi thư

```python
        # Khởi tạo các frame
        # ◄ ba khung biểu mẫu; mỗi lúc chỉ MỘT khung tồn tại, `_current_frame()` dựa vào ba biến này để biết đang ở biểu mẫu nào
        self.forgot_password_frame = None
        self.create_account_frame = None
        self.login_frame = None

        # Khởi tạo các nút bấm và ô nhập
        # ◄ năm widget của biểu mẫu "quên mật khẩu" (tạo trong `open_forgot_password_frame`)
        self.email_account = None
        self.otp_reset = None
        self.get_otp_button = None
        self.new_password = None
        self.new_password_again = None
        # ◄ bốn ô nhập của biểu mẫu "tạo tài khoản" (tạo trong `open_create_account_frame`)
        self.email_entry = None
        self.username_entry = None
        self.password_entry = None
        self.password_confirm_entry = None

        # Gửi thư tự động (thông số lấy từ cấu hình của máy, không nằm trong mã nguồn)
        self.email_sender = InternalEmailSender()   # ◄ tạo sẵn; chỉ được dùng trong luồng nền của việc gửi OTP (dòng 970)
        # Người dùng đang ngồi chờ mã OTP: tối đa 2 lượt thử để kết quả về trước mốc 45 giây của _begin()
        self.email_sender.max_attempts = 2          # ◄ ghi đè số lượt thử gửi của riêng đối tượng này
```

Khai báo trước bằng `None` để những hàm chạy sớm hơn lúc biểu mẫu được tạo vẫn hỏi được "widget này có chưa" mà không gặp `AttributeError`. Ví dụ `_apply_otp_cooldown()` được gọi mỗi lần mở khóa biểu mẫu, kể cả khi người dùng chưa từng mở biểu mẫu quên mật khẩu; lúc đó `self.get_otp_button` là `None` và hàm thoát ngay. Các widget của biểu mẫu đăng nhập (`email_login`, `passwd_entry`, `status_label`, `progress`...) không cần khai báo ở đây vì `create_login_frame()` luôn được gọi ngay trong `__init__` (dòng 152).

### Dòng 137–163 — `__init__` (4/4): dựng cửa sổ, ảnh nền, biểu mẫu và các lời hẹn đầu tiên

```python
        # Thiết lập thông tin chương trình
        self.title("Đăng nhập phần mềm")            # ◄ chữ trên thanh tiêu đề
        self.configure(fg_color=WINDOW_COLOR)       # ◄ màu nền cửa sổ theo cặp (sáng, tối)
        self.resizable(False, False)                # ◄ không cho kéo giãn theo cả chiều ngang lẫn chiều dọc: bố cục có kích thước cố định

        # Lắng nghe sự kiện đóng cửa sổ
        # ◄ `WM_DELETE_WINDOW`: người dùng bấm nút X thì Tk gọi `on_closing` thay vì tự hủy cửa sổ
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Background cho giao diện đăng nhập (ảnh được thu nhỏ về vừa kích thước hiển thị để đỡ tốn bộ nhớ).
        # Có hai ảnh: nền trắng cho giao diện sáng, nền tối cho giao diện tối; CustomTkinter tự chọn ảnh.
        # ◄ (500, 500) là kích thước hiển thị; giữ ảnh trong thuộc tính của cửa sổ; nạp lỗi thì nhận None và nhãn bên dưới để trống
        self._bg_image = self._load_image(IMAGE["LOGIN_BACKGROUND_LIGHT_IMG"], (500, 500),
                                          dark_image_path=IMAGE["LOGIN_BACKGROUND_DARK_IMG"])
        # ◄ nhãn không có chữ, chỉ để hiện ảnh; `grid(row=0, column=0)`: đặt vào ô hàng 0, cột 0 của lưới cửa sổ
        ctk.CTkLabel(self, image=self._bg_image, text="", width=500, height=500).grid(row=0, column=0)

        # Tạo frame đăng nhập
        self.create_login_frame()                   # ◄ dựng biểu mẫu đăng nhập vào cột 1, bên phải ảnh
        # Nội dung đã dựng xong: cho cửa sổ hiện giữa màn hình, một lần, đã có icon của ứng dụng (xem AppToplevel)
        self.present()                              # ◄ từ lúc tạo tới dòng này cửa sổ vẫn ẩn (lý do: xem bên dưới)
        # Kiểm tra hàng đợi sau 50ms
        self._schedule(50, self._poll)              # ◄ khởi động vòng `_poll()`; từ đây nó tự hẹn lại chính nó mỗi 50 ms

        # Nếu có cảnh báo thì hiển thị
        if self._storage_warning:
            # ◄ `lambda`: hàm không tên, gói sẵn lời gọi hộp cảnh báo để 100 ms sau mới chạy (khi cửa sổ đã hiện ra)
            self._schedule(100, lambda: messagebox.showwarning("Lưu đăng nhập", self._storage_warning, parent=self))
        elif auto_login:
            # Thử tiến hành đăng nhập nếu có dữ liệu được lưu
            self._schedule(200, self.try_auto_login_from_session)   # ◄ chỉ thử khi nơi lưu phiên không có cảnh báo
```

Bố cục của cửa sổ là một lưới (`grid`) một hàng hai cột:

```text
┌───────────────────── cửa sổ "Đăng nhập phần mềm" (không co giãn) ─────────────────────┐
│  cột 0: ảnh nền 500 × 500              │  cột 1: khung bo góc chứa MỘT trong ba biểu mẫu │
│  (bản sáng hoặc bản tối)               │  đăng nhập / quên mật khẩu / tạo tài khoản      │
└────────────────────────────────────────┴────────────────────────────────────────────────┘
```

**Vì sao phải gọi `present()`.** Một `CTkToplevel` dùng trực tiếp sẽ tự hiện ra 5 ms sau khi tạo, lúc biểu mẫu còn chưa dựng xong; lệnh `resizable()` làm nó ẩn đi rồi hiện lại; và 200 ms sau thư viện đặt biểu tượng CustomTkinter lên thanh tiêu đề. Người dùng thấy một cửa sổ nháy hai lần và đổi biểu tượng ba lần. Lớp cha `AppToplevel` chặn cả ba việc đó: cửa sổ ẩn suốt lúc `__init__` dựng nội dung, mang sẵn biểu tượng của phần mềm, và chỉ hiện khi `present()` được gọi. Vì vậy `present()` phải đứng SAU `create_login_frame()`. Không truyền `center_on` nên cửa sổ đăng nhập là một cửa sổ độc lập nằm giữa màn hình (lúc này cửa sổ chính còn ẩn). Cách `present()` làm việc được giải thích ở mục `src/gui/app_toplevel.py` của `04_gui_ha_tang.md`.

**Thứ tự các lời hẹn sau khi `__init__` kết thúc.**

| Thời điểm | Việc | Điều kiện |
|---|---|---|
| 50 ms | `_poll()` lần đầu, rồi lặp mãi mỗi 50 ms | Luôn có |
| 100 ms | Hộp cảnh báo "Lưu đăng nhập" | Chỉ khi `_storage_warning` khác `None` |
| 200 ms | `try_auto_login_from_session()` | Chỉ khi không có cảnh báo và `auto_login=True` |

Mọi lời hẹn đều đi qua `_schedule()` (dòng 197) chứ không gọi thẳng `self.after()`, để khi cửa sổ đóng thì hủy được hết.

### Dòng 165–175 — `_load_image()`: nạp ảnh, hỏng thì trả `None`

```python
    @staticmethod       # ◄ decorator `@staticmethod`: hàm nằm trong lớp nhưng không nhận `self`, vì nó không cần dữ liệu nào của cửa sổ
    def _load_image(image_path, size, dark_image_path=None):
        """
        Nạp ảnh cho giao diện; ảnh thiếu/hỏng thì trả None thay vì làm sập cửa sổ đăng nhập.
        `dark_image_path`: ảnh dùng riêng cho giao diện tối (bỏ trống = dùng chung một ảnh).
        """
        try:
            # ◄ `load_ctk_image` (src/gui/images.py): thu nhỏ ảnh, ghép bản sáng/tối thành một `CTkImage` và nhớ lại kết quả
            return load_ctk_image(image_path, dark_image_path, size)
        except (OSError, ValueError) as error:      # ◄ tệp không mở được, hoặc thư viện ảnh từ chối dữ liệu
            logger.error("Không nạp được ảnh %s: %s", image_path, error)
            return None                             # ◄ widget nhận `image=None` vẫn tạo được, chỉ là không có ảnh
```

Chú ý thứ tự đối số: hàm này nhận `(ảnh_sáng, kích_thước, ảnh_tối)` nhưng gọi `load_ctk_image(ảnh_sáng, ảnh_tối, kích_thước)`. Vì `load_ctk_image` nhớ kết quả theo bộ đối số, mỗi lần quay về biểu mẫu đăng nhập, logo Google/Facebook được lấy lại từ bộ nhớ chứ không đọc tệp nữa. Khi thiếu một tệp ảnh, `resource_path()` trả về ảnh mặc định `not_found_image.png`; chỉ khi cả ảnh mặc định cũng không mở được thì mới rơi vào nhánh `except`.

### Dòng 177–181 — `_make_card()`: khung bo góc chứa biểu mẫu

```python
    def _make_card(self):
        """Khung bo góc chứa biểu mẫu (dùng chung cho đăng nhập, quên mật khẩu, tạo tài khoản)."""
        # bg_color là màu phía sau bốn góc bo tròn: phải trùng màu nền cửa sổ thì góc mới không lộ viền
        # ◄ `fg_color`: màu của chính khung; `corner_radius=20`: bán kính bo góc; khung con của `self` (cửa sổ)
        return ctk.CTkFrame(self, fg_color=CARD_COLOR, bg_color=WINDOW_COLOR, height=350, width=300,
                            corner_radius=20)
```

`height=350, width=300` chỉ là kích thước lúc khung còn rỗng. Khi các widget con được đặt vào bằng `grid`, Tk tự co giãn khung cho vừa nội dung, nên ba biểu mẫu có kích thước thật khác nhau. Hàm chỉ TẠO khung; việc đặt khung vào cột 1 của cửa sổ do nơi gọi làm (`.grid(row=0, column=1, ...)`).

### Dòng 183–188 — `_make_entry()`: ô nhập dùng chung

```python
    @staticmethod
    def _make_entry(parent, placeholder, width=200, show=""):
        """Ô nhập dùng chung cho cả ba biểu mẫu. `show="*"`: che ký tự (ô mật khẩu)."""
        # ◄ `placeholder_text`: chữ gợi ý hiện khi ô còn trống; `font=("", 16, "bold")`: họ phông mặc định, cỡ 16, in đậm
        return ctk.CTkEntry(parent, placeholder_text=placeholder, width=width, height=45, corner_radius=15,
                            font=("", 16, "bold"), show=show, fg_color=ENTRY_COLOR,
                            text_color=ENTRY_TEXT_COLOR, placeholder_text_color=ENTRY_PLACEHOLDER_COLOR)
```

Chữ gợi ý không phải là nội dung của ô: khi ô còn trống, `CTkEntry.get()` trả về chuỗi rỗng. Nhờ vậy các hàm kiểm tra bên dưới chỉ cần viết `not password`, `not otp`.

### Dòng 190–195 — `_make_link_button()`: nút trông như một dòng chữ

```python
    @staticmethod
    def _make_link_button(parent, text, command, font_size=12, anchor="center"):
        """Nút trông như một dòng chữ (không nền); rê chuột vào thì nền đổi màu nhẹ."""
        # ◄ `cursor="hand2"`: con trỏ hình bàn tay; `fg_color="transparent"`: không tô nền; `anchor`: chữ dồn về phía nào trong nút
        return ctk.CTkButton(parent, text=text, cursor="hand2", text_color=TEXT_COLOR, font=("", font_size),
                             fg_color="transparent", hover_color=LINK_HOVER_COLOR, anchor=anchor,
                             command=command)       # ◄ `command`: hàm mà Tk gọi khi nút được bấm
```

Hàm được dùng ba lần: "Tạo tài khoản!" (dòng 269) và hai nút "Quay về trang đăng nhập" (dòng 365, 407). Vì đây là `CTkButton` thật, `_set_busy()` khóa được nó trong lúc có thao tác đang chạy — khác với hai "liên kết" làm bằng nhãn ("Quên mật khẩu?", "⚙ Cấu hình kết nối CSDL").

### Dòng 197–219 — `_schedule()`: hẹn giờ có ghi sổ

```python
    def _schedule(self, delay, callback):           # ◄ `delay` tính bằng mili giây; `callback` là hàm không đối số
        """
        Lên lịch thực hiện 1 hàm sau 1 khoảng thời gian `delay`
        """
        # Nếu cửa sổ đã đóng thì tắt
        if self._closed:
            return

        # Khởi tạo id cho hàm này
        timer = None                                # ◄ khai báo trước để hàm lồng `run` bên dưới dùng được biến này
        def run():                                  # ◄ hàm lồng (closure): tự nhớ `callback` và `timer` của đúng lần hẹn này
            """
            Hàm chính để chạy
            """
            # Khi bắt đầu chạy thì xóa ID khỏi bộ lập lịch đang chờ
            self._timers.discard(timer)             # ◄ `discard`: có thì xóa, không có cũng không báo lỗi
            # Kiểm tra lần nữa nếu chương trình chưa đóng thì mới tiến hành chạy hàm
            if not self._closed:
                callback()

        # Đặt lịch chạy và gán ID vào bộ lập lịch
        timer = self.after(delay, run)              # ◄ `after` của Tk: gọi `run` MỘT lần sau `delay` ms trên luồng giao diện, trả về mã lời hẹn
        self._timers.add(timer)                     # ◄ ghi sổ, để `destroy()` hủy được lời hẹn còn đang chờ
```

**Vì sao viết như vậy.** Lời hẹn `after` thuộc về cả ứng dụng chứ không thuộc riêng cửa sổ: cửa sổ bị hủy rồi thì lời hẹn vẫn tới giờ và chạm vào widget đã chết (`TclError`). Hàm này chặn chuyện đó bằng hai lớp: `destroy()` (dòng 1121–1129) hủy mọi mã còn trong `self._timers`; và nếu vẫn có lời hẹn lọt lưới thì `run()` xem lại `_closed` trước khi gọi `callback`.

Chi tiết đáng chú ý là biến `timer`. Lúc định nghĩa `run`, `timer` còn là `None`; nhưng closure nhớ BIẾN chứ không nhớ giá trị, nên tới lúc `run` thật sự chạy (sau `delay` ms) thì `timer` đã mang mã thật do dòng 218 gán, ví dụ `"after#27"`. Nhờ đó `run` tự gạch tên mình khỏi sổ.

### Dòng 221–249 — `create_login_frame()` (1/4): khung, lời chào, hai ô nhập, ô "Hiện mật khẩu"

```python
    def create_login_frame(self):
        """
        Tạo giao diện đăng nhập
        """
        # Frame đăng nhập
        self.login_frame = self._make_card()                    # ◄ khung mới; mỗi lần quay về biểu mẫu đăng nhập đều dựng lại từ đầu
        self.login_frame.grid(row=0, column=1, padx=40)         # ◄ cột 1 của cửa sổ (bên phải ảnh), cách hai bên 40 điểm

        # Thông báo chào mừng login
        # ◄ `\n` trong chuỗi là xuống dòng: lời chào hiện thành hai dòng, cỡ chữ 25 in đậm
        self.welcome_label = ctk.CTkLabel(self.login_frame, text="Chào mừng quay trở lại! \nĐăng nhập để tiếp tục", text_color=TEXT_COLOR, font=("",25,"bold"))
        # ◄ `sticky="nw"`: bám góc trên-trái của ô lưới (n = trên, s = dưới, w = trái, e = phải)
        self.welcome_label.grid(row=0, column=0, sticky="nw", pady=30, padx=10)

        # Ô nhập tên đăng nhập
        self.email_login = self._make_entry(self.login_frame, "Email đăng nhập")
        self.email_login.grid(row=1,column=0,sticky="nwe",padx=30)      # ◄ `nwe`: bám mép trên và giãn hết bề ngang ô lưới

        # Ô nhập password
        self.show_password_var = ctk.BooleanVar()               # ◄ biến Tk kiểu đúng/sai, gắn với ô tích "Hiện mật khẩu" bên dưới
        self.passwd_entry = self._make_entry(self.login_frame, "Mật khẩu", show="*")    # ◄ mỗi ký tự gõ vào hiện thành dấu sao
        self.passwd_entry.grid(row=2,column=0,sticky="nwe",padx=30,pady=(20,0))         # ◄ `pady=(20,0)`: cách phía trên 20, phía dưới 0

        # Gắn sự kiện Enter cho cả hai ô nhập: email và password, khi nhấn enter tự động đăng nhập
        # ◄ `bind("<Return>", hàm)`: nhấn phím Enter khi con trỏ đang ở ô này thì Tk gọi `hàm(event)`; `lambda` nhận `event` rồi bỏ qua
        self.email_login.bind("<Return>", lambda event: self.check_login())   # Khi nhấn Enter trên email
        self.passwd_entry.bind("<Return>", lambda event: self.check_login())  # Khi nhấn Enter trên password

        # Hiển thị password
        # ◄ ô tích: mỗi lần tích/bỏ tích, Tk cập nhật `show_password_var` rồi gọi `command` → `toggle_password(...)`
        self.show_password = ctk.CTkCheckBox(master=self.login_frame, text="Hiện mật khẩu", font=('', 12), text_color=TEXT_COLOR, height=10,
                                             command=lambda: self.toggle_password(self.passwd_entry, self.show_password_var), variable=self.show_password_var)
        self.show_password.grid(row=3,column=0,sticky="nw", padx=(30,0))    # ◄ hàng 3, bám trái
```

Từ đây trở xuống, mọi widget của biểu mẫu là con của `self.login_frame`, nên các số `row`/`column` là hàng/cột BÊN TRONG khung (khung này chỉ có một cột), không phải của cửa sổ.

### Dòng 251–276 — `create_login_frame()` (2/4): "Quên mật khẩu?", "Ghi nhớ", "Tạo tài khoản!", "Đăng nhập"

```python
        # Quên mật khẩu
        # ◄ đây là NHÃN chứ không phải nút: `_set_busy()` không khóa được, nên hàm xử lý phải tự xem đang bận hay không
        self.forget_password_label = ctk.CTkLabel(master=self.login_frame, text="Quên mật khẩu?", font=('', 10), text_color=TEXT_COLOR)
        self.forget_password_label.grid(row=3,column=0,sticky="ne", padx= (0,10))   # ◄ cùng ô lưới với "Hiện mật khẩu" nhưng bám phải

        # Chuyển đổi hình dạng chuột khi di chuyển vào label và quay về hình dạng ban đầu khi di chuột rời label
        # ◄ `<Enter>` / `<Leave>`: con trỏ chuột đi vào / rời khỏi vùng của nhãn (không liên quan tới phím Enter)
        self.forget_password_label.bind("<Enter>", lambda event: self.forget_password_label.configure(cursor="hand2"))
        self.forget_password_label.bind("<Leave>", lambda event: self.forget_password_label.configure(cursor="arrow"))

        # Mở cửa sổ quên mật khẩu khi ấn vào nút quên mật khẩu
        # ◄ `<Button-1>`: bấm chuột trái; Tk truyền đối tượng sự kiện vào tham số `_event` của hàm
        self.forget_password_label.bind("<Button-1>", self.open_forgot_password_frame)

        # Biến boolean để lưu trạng thái checkbox
        self.remember_var = ctk.BooleanVar(value=False)         # ◄ mặc định KHÔNG ghi nhớ
        # Checkbox ghi nhớ đăng nhập
        # ◄ chuỗi f chèn số ngày `REMEMBER_DAYS` (30) vào nhãn → "Ghi nhớ đăng nhập 30 ngày"
        self.remember_check = ctk.CTkCheckBox(master=self.login_frame, text=f"Ghi nhớ đăng nhập {REMEMBER_DAYS} ngày", variable=self.remember_var, text_color=TEXT_COLOR)
        self.remember_check.grid(row=4, column=0, columnspan=2, sticky = "nw", padx=(30, 0))

        # Mở cửa sổ tạo tài khoản mới
        create_acc_btn = self._make_link_button(self.login_frame, "Tạo tài khoản!", self.open_create_account_frame,
                                                font_size=15, anchor="nw")
        create_acc_btn.grid(row=5,column=0,sticky="w",pady=20,padx=20)      # ◄ hàng 5, bám trái

        # Nút đăng nhập
        # ◄ nút chính màu xanh; `command` nhận TÊN hàm (không có ngoặc) để Tk gọi sau này, khi nút được bấm
        login_btn = ctk.CTkButton(self.login_frame, text="Đăng nhập", font=("",15,"bold"), height=40, width=60, fg_color=PRIMARY_COLOR, cursor="hand2",
                        corner_radius=15, command= self.check_login)
        login_btn.grid(row=5,column=0,sticky="ne",pady=20, padx=35)         # ◄ cùng hàng 5 với "Tạo tài khoản!", bám phải
```

Mẹo bố cục dùng ba lần trong biểu mẫu này: đặt HAI widget vào cùng một ô lưới, một cái bám trái (`w`/`nw`), một cái bám phải (`e`/`ne`). Tk cho phép nhiều widget chung một ô; chúng chỉ đè lên nhau nếu ô không đủ rộng.

`REMEMBER_DAYS` được nhập từ `src/services/auth_adapter.py`, nên con số trên nhãn luôn khớp với hạn thật của token ghi nhớ mà CSDL cấp.

### Dòng 278–304 — `create_login_frame()` (3/4): nút Google/Facebook, dòng trạng thái, thanh tiến trình

```python
        # Phương thức đăng nhập khác
        another_login = ctk.CTkLabel(master=self.login_frame, text="Hoặc đăng nhập bằng:", font=("",15), text_color=TEXT_COLOR, anchor= "center")
        another_login.grid(row=6,column=0, padx= (0,10))

        # Google login (logo được nạp một lần và dùng lại mỗi khi quay về form đăng nhập).
        # Hai nút Google/Facebook giữ nền trắng chữ đen ở cả hai giao diện cho hợp với logo của hãng.
        g_logo = self._load_image(IMAGE["GOOGLE_LOGO_IMG"], (20, 20))       # ◄ logo hiển thị 20 × 20 điểm
        # ◄ `compound="left"`: ảnh nằm bên trái chữ; màu nền/chữ viết cứng một giá trị nên không đổi theo chế độ sáng/tối
        self.g_button = ctk.CTkButton(master=self.login_frame, width=100, image=g_logo, text="Google", corner_radius=6, fg_color="white",
                                      text_color="black", compound="left", hover_color="#f0f0f0", anchor="w", cursor="hand2", command= self.login_with_google_click)
        self.g_button.grid(row=7,column=0,sticky="w",pady=(0,20), padx=35)  # ◄ hàng 7, bám trái

        # Facebook login
        fb_logo = self._load_image(IMAGE["FACEBOOK_LOGO_IMG"], (20, 20))
        # ◄ nút vẫn hiện, nhưng bấm vào hiện chỉ nhận được thông báo "chưa thể cấu hình" (xem `_start_oauth`)
        self.fb_button = ctk.CTkButton(master=self.login_frame, width=100, image=fb_logo, text="Facebook", corner_radius=6, fg_color="white",
                                       text_color="black", compound="left", hover_color="#f0f0f0", anchor="w", cursor="hand2", command= self.login_with_facebook_click)
        self.fb_button.grid(row=7,column=0,sticky="e",pady=(0,20), padx=35) # ◄ cùng hàng 7, bám phải

        # Một khoảng đệm để sau này hiện thông báo đang xác thực và đi kèm là thanh tiến trình hiển thị
        # ◄ nhãn rỗng: nơi hiện "Đang xác thực…"; `wraplength=300`: chữ dài quá 300 điểm thì tự xuống dòng
        self.status_label = ctk.CTkLabel(self.login_frame, text="", text_color=TEXT_COLOR, wraplength=300)
        self.status_label.grid(row=8, column=0, padx=20, pady=5)
        # Trong lúc chờ đăng nhập Google trên trình duyệt, bấm vào dòng trạng thái để thôi chờ
        self.status_label.bind("<Button-1>", self._cancel_oauth_wait)      # ◄ hàm này tự bỏ qua nếu không phải đang chờ trình duyệt
        # ◄ `mode="indeterminate"`: một đoạn sáng chạy qua lại, chỉ cho biết "đang làm", không thể hiện phần trăm
        self.progress = ctk.CTkProgressBar(self.login_frame, mode="indeterminate")
        self.progress.grid(row=9, column=0, padx=20, pady=5, sticky="ew")  # ◄ `ew`: giãn hết bề ngang
        # Ẩn bằng hide_grid_widget thay cho grid_remove(): CustomTkinter tự hiện lại widget ẩn bằng
        # grid_remove() khi cửa sổ sang màn hình có DPI khác (xem gui/dpi.py)
        hide_grid_widget(self.progress)                         # ◄ đặt xong thì ẩn ngay; `_set_busy(True)` sẽ hiện lại
```

Lý do có `hide_grid_widget()` thay cho `grid_remove()` được giải thích ở phần `src/gui/dpi.py` của `04_gui_ha_tang.md`: CustomTkinter nhớ lệnh `grid` cuối cùng của widget và gọi lại nó khi tỉ lệ màn hình đổi, khiến widget đang ẩn bỗng hiện ra.

### Dòng 306–313 — `create_login_frame()` (4/4): liên kết "Cấu hình kết nối CSDL"

```python
        # Liên kết mở hộp thoại cấu hình kết nối CSDL (đổi máy chủ / đổi mật khẩu kết nối trên máy này).
        # Là nhãn chứ không phải nút nên không bị _set_busy() khóa; bản thân hàm xử lý tự bỏ qua khi bận.
        if self.on_configure_database is not None:              # ◄ nơi gọi không truyền hàm này thì không tạo liên kết
            self.database_setup_label = ctk.CTkLabel(
                master=self.login_frame, text="⚙ Cấu hình kết nối CSDL", font=("", 11),
                text_color=MUTED_TEXT_COLOR, cursor="hand2")    # ◄ chữ nhỏ, màu nhạt, con trỏ hình bàn tay
            self.database_setup_label.grid(row=10, column=0, sticky="e", padx=(0, 14), pady=(0, 8))     # ◄ hàng cuối, bám phải
            self.database_setup_label.bind("<Button-1>", self._open_database_setup)
```

Biểu mẫu đăng nhập sau khi dựng xong (mọi widget ở cột 0 của khung):

| Hàng | Widget | Ghi chú |
|---|---|---|
| 0 | `welcome_label` | Lời chào hai dòng |
| 1 | `email_login` | Ô email; Enter = đăng nhập |
| 2 | `passwd_entry` | Ô mật khẩu (che bằng `*`); Enter = đăng nhập |
| 3 | `show_password` (trái), `forget_password_label` (phải) | Ô tích hiện mật khẩu; nhãn mở biểu mẫu quên mật khẩu |
| 4 | `remember_check` | "Ghi nhớ đăng nhập 30 ngày" |
| 5 | "Tạo tài khoản!" (trái), "Đăng nhập" (phải) | Nút dạng liên kết; nút chính |
| 6 | "Hoặc đăng nhập bằng:" | Nhãn |
| 7 | `g_button` (trái), `fb_button` (phải) | Đăng nhập qua nhà cung cấp |
| 8 | `status_label` | Rỗng lúc rảnh; "Đang xác thực…" hoặc lời nhắc chờ trình duyệt lúc bận |
| 9 | `progress` | Ẩn lúc rảnh |
| 10 | `database_setup_label` | Chỉ có khi `on_configure_database` khác `None` |

### Dòng 315–322 — `_open_database_setup()`: bấm liên kết cấu hình CSDL

```python
    def _open_database_setup(self, _event=None):    # ◄ `_event`: đối tượng sự kiện do `bind` truyền vào, không dùng tới
        """
        Người dùng bấm "Cấu hình kết nối CSDL": báo cho cửa sổ chính mở hộp thoại cấu hình.
        Bỏ qua khi đang xử lý đăng nhập để không cắt ngang thao tác đang chạy.
        """
        # ◄ bốn trường hợp bỏ qua: cửa sổ đã đóng, đang có thao tác chạy, đã đăng nhập xong, hoặc không có hàm để gọi
        if self._closed or self._busy or self._completed or self.on_configure_database is None:
            return
        self.on_configure_database()                # ◄ chỉ báo cho `App`; cửa sổ đăng nhập không tự mở hộp thoại nào
```

Phía `src/main.py`, hàm được truyền vào là `lambda: self.ui.post(self._request_database_setup, generation)`. Nó dẫn tới `App.open_database_setup()`: hủy cửa sổ đăng nhập này rồi mở hộp thoại `DatabaseSetupDialog` (xem `07a_gui_cau_hinh_csdl_lap_lich.md`). Lưu cấu hình xong, `App` tạo một cửa sổ đăng nhập MỚI với `auto_login=True`.

`App._request_database_setup()` còn so số lượt đăng nhập (`generation`) với lượt hiện hành, nên một lần bấm thuộc cửa sổ đã đóng sẽ bị bỏ qua. Liên kết này cũng không hiện khi hằng số `ALLOW_DATABASE_SETUP_FROM_LOGIN` tắt hoặc khi quản trị viên đã khóa cấu hình.

### Dòng 324–339 — `open_forgot_password_frame()` (1/2): thay biểu mẫu đăng nhập bằng khung quên mật khẩu

```python
    def open_forgot_password_frame(self, _event=None):    # ◄ được gọi khi bấm nhãn "Quên mật khẩu?" (dòng 270)
        """
        Tạo một frame để thực hiện thay đổi mật khẩu
        """
        # _event là biến sự kiện được truyền từ bind, nhưng không sử dụng trong hàm nên đặt tên là _event để tránh cảnh báo pylint
        # Kiểm tra chương trình có đang thực hiện thao tác khác không
        if self._busy or (self._thread and self._thread.is_alive()):    # ◄ đang bận, hoặc luồng nền cũ chưa kết thúc (kể cả sau khi đã hết hạn chờ) → không đổi biểu mẫu
            return                          # ◄ thoát lặng lẽ: người dùng không nhận được thông báo nào

        # Xóa bỏ frame đăng nhập
        self._auto_login_allowed = False    # ◄ người dùng đã tự thao tác: từ đây không tự đăng nhập bằng phiên đã lưu nữa
        self.login_frame.destroy()          # ◄ hủy cả khung lẫn mọi widget con; biến `self.login_frame` vẫn còn nhưng `winfo_exists()` của nó thành 0

        # Tạo frame quên mật khẩu
        self.forgot_password_frame = self._make_card()    # ◄ khung bo góc mới, dùng chung kiểu với biểu mẫu đăng nhập
        self.forgot_password_frame.grid(row=0, column=1, padx=(10,40))    # ◄ cùng cột 1 như khung vừa hủy; lề trái 10, lề phải 40
```

Hàm phải tự kiểm tra trạng thái bận vì "Quên mật khẩu?" là nhãn, `_set_busy()` không khóa được nó. Điều kiện thứ hai (`self._thread.is_alive()`) dành cho tình huống thao tác trước đã hết hạn 45 giây: biểu mẫu mở lại rồi nhưng luồng nền cũ vẫn đang kẹt chờ CSDL.

### Dòng 341–369 — `open_forgot_password_frame()` (2/2): các ô nhập và nút

```python
        # Tiêu đề và các trường nhập mật khẩu mới
        # ◄ tiêu đề của biểu mẫu
        title = ctk.CTkLabel(self.forgot_password_frame, text="Thay đổi mật khẩu", text_color=TEXT_COLOR, font=("",25,"bold"))
        # ◄ `columnspan = 2`: trải qua cả hai cột, vì khung này có HAI cột (hàng OTP cần hai cột)
        title.grid(row=0, column=0, columnspan = 2, sticky="nwes", pady=20, padx=10)

        # ◄ email của tài khoản cần đặt lại mật khẩu; dùng cho cả "Lấy OTP" lẫn "Đặt lại mật khẩu"
        self.email_account = self._make_entry(self.forgot_password_frame, "Email đã đăng ký", width=260)
        # ◄ hàng 1, trải hai cột
        self.email_account.grid(row=1, column=0, columnspan = 2, padx = 5, pady=(20, 10))

        # ◄ ô nhập mã 8 ký tự nhận qua email; hẹp hơn để chừa chỗ cho nút bên phải
        self.otp_reset = self._make_entry(self.forgot_password_frame, "Nhập OTP", width=150)
        self.otp_reset.grid(row=2, column=0, padx = 5, pady=5)    # ◄ hàng 2, cột trái

        # ◄ giữ vào `self` vì `_apply_otp_cooldown()` cần khóa/mở riêng nút này; bấm → `get_otp_for_reset_password()`
        self.get_otp_button = ctk.CTkButton(self.forgot_password_frame, text="Lấy OTP", font=("", 15, "bold"), fg_color=PRIMARY_COLOR, cursor="hand2",
                                   corner_radius=15, width= 100, command= self.get_otp_for_reset_password)
        self.get_otp_button.grid(row=2, column=1, pady=5)    # ◄ hàng 2, cột phải: nằm cạnh ô OTP

        # ◄ mật khẩu mới, ký tự bị che
        self.new_password = self._make_entry(self.forgot_password_frame, "Mật khẩu mới", width=260, show="*")
        # ◄ hàng 3
        self.new_password.grid(row=3, column=0, columnspan = 2, padx = 5, pady=5)

        # ◄ nhập lại lần hai để phát hiện gõ nhầm
        self.new_password_again = self._make_entry(self.forgot_password_frame, "Nhập lại mật khẩu", width=260, show="*")
        # ◄ hàng 4
        self.new_password_again.grid(row=4, column=0, columnspan = 2, padx = 5, pady=10)

        # ◄ nút chính; biến cục bộ là đủ vì không nơi nào cần gọi lại nó; bấm → `reset_password()`
        reset_btn = ctk.CTkButton(self.forgot_password_frame, text="Đặt lại mật khẩu", font=("", 15, "bold"), fg_color=PRIMARY_COLOR, cursor="hand2",
                                   corner_radius=15, command= self.reset_password)
        reset_btn.grid(row=5, column=0, columnspan = 2, pady=5)    # ◄ hàng 5

        # ◄ nút dạng chữ, đưa về biểu mẫu đăng nhập
        back_btn = self._make_link_button(self.forgot_password_frame, "Quay về trang đăng nhập", self.back_to_login_frame)
        back_btn.grid(row=6, column=0, columnspan = 2, pady=5)    # ◄ hàng 6

        # Nếu vừa gửi OTP ít giây trước rồi quay lại form này thì nút "Lấy OTP" vẫn phải khóa
        self._apply_otp_cooldown()          # ◄ nút vừa tạo luôn ở trạng thái mở; dòng này khóa lại nếu chưa hết 30 giây kể từ lần gửi trước
```

Nếu thiếu dòng 369, người dùng chỉ cần quay về trang đăng nhập rồi mở lại biểu mẫu này là lách được thời gian chờ 30 giây. Mốc chờ nằm ở `self._otp_cooldown_until` của cửa sổ chứ không nằm ở nút, nên không mất khi nút bị hủy.

### Dòng 371–408 — `open_create_account_frame()`: biểu mẫu tạo tài khoản

```python
    def open_create_account_frame(self):
        """
        Tạo frame để tạo một tài khoản mới
        """
        # Xóa bỏ frame đăng nhập
        if self._busy or (self._thread and self._thread.is_alive()):    # ◄ cùng điều kiện như `open_forgot_password_frame()`
            return                          # ◄ còn việc đang chạy thì giữ nguyên biểu mẫu
        self._auto_login_allowed = False    # ◄ không cho việc tự đăng nhập chen ngang lúc người dùng đang điền
        self.login_frame.destroy()          # ◄ hủy khung đăng nhập

        # Tạo frame tạo tài khoản
        self.create_account_frame = self._make_card()    # ◄ khung mới cho biểu mẫu đăng ký
        self.create_account_frame.grid(row=0, column=1, padx=40)    # ◄ đặt vào cột 1 của cửa sổ

        # Tiêu đề và các trường nhập tài khoản mới
        # ◄ tiêu đề của biểu mẫu
        title = ctk.CTkLabel(self.create_account_frame, text="Tạo tài khoản mới", font=("", 20, "bold"), text_color=TEXT_COLOR)
        title.grid(row=0, column=0, pady=20, padx = 20)    # ◄ hàng 0; khung này chỉ có một cột

        # Các mục để nhập thông tin tài khoản
        # ◄ email sẽ dùng để đăng nhập
        self.email_entry = self._make_entry(self.create_account_frame, "Email đăng ký")
        self.email_entry.grid(row=1, column=0, pady=(5,10), padx = 40)    # ◄ hàng 1

        # ◄ tên hiển thị của tài khoản, không dùng để đăng nhập
        self.username_entry = self._make_entry(self.create_account_frame, "Tên người dùng")
        # ◄ hàng 2
        self.username_entry.grid(row=2, column=0, pady=(10,10), padx = 40)

        # ◄ mật khẩu, bị che
        self.password_entry = self._make_entry(self.create_account_frame, "Mật khẩu", show="*")
        # ◄ hàng 3
        self.password_entry.grid(row=3, column=0, pady=(10,10), padx = 40)

        # ◄ ô xác nhận; `create_new_account()` so nó với ô trên
        self.password_confirm_entry = self._make_entry(self.create_account_frame, "Xác nhận mật khẩu", show="*")
        # ◄ hàng 4
        self.password_confirm_entry.grid(row=4, column=0, pady=(10,20), padx = 40)

        # Nút bấm tạo tài khoản và quay trở về trang đăng nhập
        # ◄ nút chính; bấm → `create_new_account()`
        create_btn = ctk.CTkButton(self.create_account_frame, text="Tạo tài khoản", font=("", 15, "bold"), fg_color=PRIMARY_COLOR, cursor="hand2",
                                    corner_radius=15 , command= self.create_new_account)
        create_btn.grid(row=5, column=0, pady=(10,5), padx = 20)    # ◄ hàng 5

        # ◄ nút dạng chữ, đưa về biểu mẫu đăng nhập
        back_btn = self._make_link_button(self.create_account_frame, "Quay về trang đăng nhập", self.back_to_login_frame)
        back_btn.grid(row=6, column=0, pady=(5,10), padx = 20)    # ◄ hàng 6
```

### Dòng 410–428 — `toggle_password()` và `_current_frame()`

```python
    # ◄ nhận ô nhập và biến của ô tích qua tham số, nên dùng lại được cho ô mật khẩu khác
    def toggle_password(self, pwd_entry: ctk.CTkEntry, show_password_var: ctk.BooleanVar):
        """
        Hiển thị mật khẩu khi người dùng chọn chức năng hiển thị mật khẩu
        """
        if show_password_var.get():         # ◄ True = ô "Hiện mật khẩu" đang được tích
            pwd_entry.configure(show="")    # ◄ chuỗi rỗng = hiện đúng ký tự đã gõ
        else:
            pwd_entry.configure(show="*")    # ◄ mỗi ký tự hiện thành một dấu sao; nội dung thật của ô không đổi

    def _current_frame(self):
        """
        Tìm form hiện tại
        """
        # Duyệt qua ba form chính là đăng nhập, quên mật khẩu, tạo mật khẩu mới
        # ◄ thứ tự duyệt không quan trọng: mỗi lúc chỉ một khung còn sống
        for frame in (self.forgot_password_frame, self.create_account_frame, self.login_frame):
            # frame nào đã được tạo và widget TK vẫn còn tồn tại thì trả về frame đó, nếu không thì trả về none
            if frame is not None and frame.winfo_exists():    # ◄ `winfo_exists()`: hỏi Tk widget còn tồn tại không; khung đã `destroy()` thì trả về 0
                return frame                # ◄ khung đang hiện trên màn hình
        return None                         # ◄ không còn khung nào (chỉ gặp khi cửa sổ đang được dọn)
```

Phải hỏi `winfo_exists()` chứ không chỉ so với `None`, vì sau `self.login_frame.destroy()` biến Python vẫn trỏ tới đối tượng cũ. Gọi `configure()` trên một widget đã hủy sẽ gây `TclError`.

### Dòng 430–460 — `_set_busy()`: khóa hoặc mở biểu mẫu

```python
    def _set_busy(self, busy):
        """
        Đánh dấu là giao diện đang bận xử lý hoặc không bận  
        Ví dụ khi đang xác thực đăng nhập thì phải set giao diện đang bận, và khóa các nút bấm lại
        """
        # Khóa/ mở form
        self._busy = busy                   # ◄ cờ mà mọi hàm xử lý nút đều xem trước khi làm việc

        # lấy form hiện tại
        frame = self._current_frame()       # ◄ chỉ khóa biểu mẫu đang hiện
        if frame:                           # ◄ không có khung nào thì bỏ qua việc khóa
            # duyệt qua các widget con trực tiếp của frame này
            for child in frame.winfo_children():    # ◄ `winfo_children()`: danh sách widget con trực tiếp của khung
                # Xử lý trạng thái các nút, ô nhập và checkbox
                # ◄ chỉ ba loại này có trạng thái khóa cần dùng; nhãn và thanh tiến trình được bỏ qua
                if isinstance(child, (ctk.CTkButton, ctk.CTkEntry, ctk.CTkCheckBox)):
                    # ◄ "disabled": không bấm/gõ được; "normal": dùng bình thường
                    child.configure(state="disabled" if busy else "normal")

            # Vừa gửi OTP xong thì nút "Lấy OTP" vẫn phải khóa cho tới hết thời gian chờ
            if not busy:                    # ◄ vòng lặp trên vừa mở TẤT CẢ các nút, kể cả "Lấy OTP"
                self._apply_otp_cooldown()    # ◄ nên phải khóa lại nút đó nếu chưa hết thời gian chờ

        # Nếu đang là form login
        # ◄ dòng trạng thái và thanh tiến trình chỉ có ở biểu mẫu đăng nhập
        if self.login_frame is not None and self.login_frame.winfo_exists():
            # Hiện thị trạng thái đang xác thực lên màn hình
            # ◄ có chữ khi bận, xóa chữ khi rảnh
            self.status_label.configure(text="Đang xác thực…" if busy else "")
            if busy:
                show_grid_widget(self.progress)    # ◄ hiện lại thanh tiến trình đã ẩn bằng `hide_grid_widget()`
                self.progress.start()        # Cho thanh tiến trình chạy qua lại để nhận biết
            else:
                self.progress.stop()        # ◄ dừng hoạt ảnh trước khi ẩn để không vẽ vô ích
                hide_grid_widget(self.progress)  # Ẩn thanh tiến trình
```

Hệ quả của điều kiện ở dòng 452: khi đang gửi OTP, đổi mật khẩu hay đăng ký, người dùng chỉ thấy các nút và ô nhập bị khóa, không có chữ "Đang xác thực…" hay thanh tiến trình.

### Dòng 462–478 — `_apply_otp_cooldown()`: giữ nút "Lấy OTP" khóa đủ 30 giây

```python
    def _apply_otp_cooldown(self):
        """
        Khóa nút "Lấy OTP" nếu còn trong thời gian chờ sau lần gửi trước, và hẹn giờ mở lại.
        Luôn chạy trên luồng giao diện.
        """
        button = self.get_otp_button        # ◄ lấy tham chiếu một lần để dùng trong cả hàm
        try:
            if button is None or not button.winfo_exists():    # ◄ chưa từng mở biểu mẫu quên mật khẩu, hoặc biểu mẫu đó đã bị hủy
                return                      # ◄ không có nút thì không có gì để khóa
        except TclError:                    # ◄ cửa sổ đang bị hủy: Tk không còn trả lời được
            return                          # ◄ bỏ qua, không phải lỗi cần báo
        remaining = self._otp_cooldown_until - time.monotonic()    # ◄ số giây còn phải chờ; số âm nghĩa là đã hết hạn chờ
        if remaining > 0:                   # ◄ vẫn còn trong thời gian chờ
            button.configure(state="disabled")    # ◄ khóa nút
            # ◄ đổi giây sang mili giây, cộng 50 ms để lúc chạy lại chắc chắn đã qua mốc; lần đó sẽ rơi vào nhánh `elif`
            self._schedule(int(remaining * 1000) + 50, self._apply_otp_cooldown)
        elif not self._busy:                # ◄ hết thời gian chờ và cũng không có thao tác nào đang chạy
            button.configure(state="normal")    # ◄ mở nút
```

Nếu lời hẹn tới đúng lúc cửa sổ đang bận, hàm không làm gì cả. Nút vẫn được mở sau đó, vì khi thao tác xong `_set_busy(False)` mở mọi nút rồi gọi lại chính hàm này.

### Dòng 480–500 — `_begin()`: xin bắt đầu một thao tác

```python
    def _begin(self):
        """
        Bắt đầu 1 thao tác mới
        """
        # nếu chương trình đã hoàn tất nhiệm vụ, đang bận xử lý hoặc đã đóng giao diện thì không làm gì hết
        if self._closed or self._completed or self._busy:    # ◄ ba lý do từ chối trong im lặng
            return None                     # ◄ `None` = không được phép bắt đầu; nơi gọi phải dừng lại

        # Nếu thread chưa kết thúc, có nghĩa là đang có tác vụ hoạt động, vì vậy thông báo cảnh báo không chạy nữa
        if self._thread is not None and self._thread.is_alive():    # ◄ biểu mẫu đã mở lại (do hết hạn hoặc hủy) nhưng luồng nền cũ còn chạy
            # ◄ báo cho người dùng biết vì sao bấm nút không có tác dụng
            messagebox.showinfo("Đang xử lý", "Kết nối trước chưa kết thúc. Vui lòng chờ hoặc đóng cửa sổ.", parent=self)
            return None                     # ◄ không chồng thêm luồng mới lên luồng còn kẹt

        # Đánh số thao tác, ví dụ lần đầu = 1, lần tiếp theo = 2, ....
        self._operation += 1                # ◄ từ đây mọi kết quả mang số nhỏ hơn đều là kết quả cũ
        # Tạo tín hiệu hủy cho lần chạy này và đặt thời gian chờ cho thao tác này là 45s
        self._cancel = threading.Event()    # ◄ cờ MỚI cho mỗi thao tác: luồng cũ vẫn giữ cờ cũ đã bật, không bị "tắt" nhầm
        self._deadline = time.monotonic() + OPERATION_TIMEOUT_SECONDS    # ◄ hạn chót = bây giờ + 45 giây
        # Đánh dấu là chương trình bận để bắt đầu thao tác này
        self._set_busy(True)                # ◄ khóa biểu mẫu
        return self._operation              # ◄ trả mã thao tác để nơi gọi gắn vào kết quả
```

Nếu ở dòng 496 dùng lại cờ cũ và gọi `clear()`, một luồng đã bị hủy nhưng chưa kịp xem cờ sẽ tưởng mình chưa bị hủy và gửi kết quả về. Tạo đối tượng `Event` mới tránh hẳn chuyện đó.

### Dòng 502–519 — `_submit()` (1/2): nhận việc và lấy mã thao tác

```python
    def _submit(self, function, *args, kind="auth", operation=None):    # ◄ `*args` gom đối số cho `function`; `kind`, `operation` phải truyền theo tên
        """
        Chạy hàm trên worker  
        - function: hàm cần chạy.
        - *args: gom các đối số vị trí thành tuple.
        - kind: loại kết quả, mặc định là xác thực.
        - operation: ID thao tác có sẵn, dùng khi tiếp tục OAuth.
        """
        # Nếu chưa có ID thì tiến hành tạo ID thao tác
        if operation is None:               # ◄ trường hợp thường: đây là một thao tác mới
            operation = self._begin()       # ◄ xin mã; cũng là lúc biểu mẫu bị khóa và đồng hồ 45 giây bắt đầu chạy

        # Nếu không thể tạo được ID thì không thực hiện hàm
        if operation is None or self._closed:    # ◄ `_begin()` từ chối, hoặc cửa sổ đã đóng
            return                          # ◄ không tạo luồng

        # Lấy tham chiếu cho tín hiệu hủy thread, vì nếu có lỡ bị thay thế biến khác thì event stop cũ (self._cancel) đã được lưu ở cancel rồi
        cancel = self._cancel               # ◄ biến cục bộ được `worker` nhớ lại, nên `worker` luôn xem đúng cờ của thao tác này
```

Trường hợp duy nhất truyền sẵn `operation` là bước 2 của đăng nhập Google (dòng 594): bước trình duyệt và bước CSDL là cùng một thao tác, nên phải dùng chung mã và chung tín hiệu hủy.

### Dòng 520–550 — `_submit()` (2/2): `worker()` chạy ở luồng nền

```python
        def worker():                       # ◄ hàm lồng: nhớ `function`, `args`, `operation`, `kind`, `cancel` của đúng lần gọi này
            """
            Hàm chạy chính
            """
            try:
                # Chạy hàm với các tham số arg (*arg sẽ bung tuple ra các tham số)
                result = function(*args)    # ◄ việc lâu diễn ra ở đây: truy vấn CSDL, băm mật khẩu, gửi thư
                # Đóng gói kết quả thành một tuple
                event = (operation, kind, result)    # ◄ bộ ba mà `_poll()` sẽ tách ra

            except AuthError as error:      # ◄ lỗi có thông báo viết sẵn cho người dùng (kể cả `NewAccountError`)
                event = (operation, "error", error)    # ◄ chuyển nguyên đối tượng lỗi, loại đổi thành "error"

            # ◄ mọi lỗi còn lại, để luồng nền không chết lặng và cửa sổ không phải chờ tới hết hạn
            except Exception as e:     # pylint: disable=broad-except
                # Không đưa lỗi DB/connection string/token vào log hoặc UI.
                # ◄ bọc thành `BackendUnavailable`; lưu ý: nội dung `str(e)` VẪN được đưa lên màn hình
                event = (operation, "error", BackendUnavailable(f"Không thể hoàn tất thao tác. Lỗi: {str(e)}"))

            # Giữ khóa trong đoạn kiểm tra
            with self._delivery_lock:       # ◄ `with khóa`: giữ khóa trong khối lệnh, tự nhả khi ra khỏi khối; `destroy()` cũng lấy khóa này
                # Nếu thao tác bị hủy hoặc cửa sổ đóng thì không gửi kết quả đến queue _event
                discard = cancel.is_set() or self._closed    # ◄ thao tác bị hủy/hết hạn, hoặc cửa sổ đã đóng
                if not discard:             # ◄ kết quả còn được mong đợi
                    self._events.put(event)    # ◄ giao cho luồng giao diện

            # Nếu kết quả bị hủy (discard == true) và đã tạo token mới thì tiến hành thu hồi token mới
            # ◄ chỉ xử lý phiên có token VỪA cấp; phiên đọc lại từ tệp (`restore`) có `newly_issued=False` nên không bị thu hồi oan
            if discard and isinstance(event[2], AuthSession) and event[2].newly_issued:
                self.adapter.revoke(event[2].token)    # ◄ đang ở luồng nền nên gọi CSDL trực tiếp được

        # Bắt đầu chạy nhiệm vụ trong thread
        # ◄ `daemon=True`: luồng không giữ chương trình sống khi thoát; đặt tên để dễ nhận ra khi gỡ lỗi
        self._thread = threading.Thread(target=worker, daemon=True, name="Authentication")
        self._thread.start()                # ◄ bắt đầu chạy; `_submit()` trở về ngay
```

**An toàn luồng.** Đoạn "xem cờ rồi mới gửi" phải nằm trong `_delivery_lock`. Không có khóa thì có thể xảy ra: luồng nền thấy cửa sổ còn mở → cửa sổ đóng và dọn sạch hàng đợi → luồng nền bỏ một phiên mới vào hàng đợi không còn ai đọc, và token đó sống tới hết hạn trên CSDL. Có khóa thì chỉ còn hai khả năng: kết quả vào hàng đợi trước khi `destroy()` dọn (dòng 1131–1138 thu hồi), hoặc luồng nền thấy `_closed` và tự thu hồi.

**Chú thích gốc và mã không khớp.** Dòng 534 viết "Không đưa lỗi DB... vào log hoặc UI", nhưng dòng 535 ghép `str(e)` vào thông báo và `_poll()` vừa hiện vừa ghi log câu đó. Phần lớn lỗi CSDL đã được `MyDatabase` đổi thành dict lỗi an toàn từ trước, nên thứ lọt tới đây thường là `ValueError`/`DatabaseError` có câu tiếng Việt. Dù vậy, một ngoại lệ lạ vẫn sẽ hiện nguyên văn.

### Dòng 552–564 — `_poll()` (1/3): kiểm tra hạn chờ

```python
    def _poll(self):
        """
        Xử lý giao diện khi hàng đợi có sự kiện cần xử lý
        """
        # Nếu thao tác vượt qua mốc chờ thì tiến hành hủy lệnh này
        if self._busy and time.monotonic() >= self._deadline:    # ◄ chỉ xét hạn khi có thao tác đang chạy
            # ◄ luồng nền xong muộn sẽ thấy cờ này và bỏ kết quả
            self._cancel.set()                              # Đánh dấu hủy và không nhận kết quả nữa
            # ◄ lớp chắn thứ hai: kết quả đã nằm sẵn trong hàng đợi cũng thành kết quả cũ
            self._operation += 1                            # Tăng ID lên 1 để đánh dấu id trước đó là cũ rồi
            # ◄ cho người dùng thao tác lại
            self._set_busy(False)                           # Mở Form
            # ◄ nếu đang chờ trình duyệt thì cũng thôi chờ
            self._oauth_waiting = False                     # Đánh dấu không đợi xác thực nữa
            messagebox.showwarning("Hết thời gian chờ",    # ◄ hộp thoại chặn tới khi người dùng bấm OK; lời nhắc nói rõ dữ liệu CÓ THỂ đã đổi
                "Dịch vụ phản hồi quá chậm. Bạn có thể đóng cửa sổ. "
                "Nếu là thao tác đổi dữ liệu, hãy kiểm tra kết quả trước khi thử lại.", parent=self)
```

Hết hạn không có nghĩa là thao tác thất bại. Luồng nền vẫn chạy tiếp, ví dụ mật khẩu có thể đổi xong ở giây thứ 50. Vì vậy thông báo khuyên kiểm tra kết quả trước khi thử lại.

### Dòng 566–596 — `_poll()` (2/3): lấy kết quả, loại kết quả cũ, nối bước 2 của OAuth

```python
        # Duyệt tối đa 30 sự kiện
        for _ in range(30):                 # ◄ giới hạn số lượng mỗi lượt để không chiếm luồng giao diện quá lâu
            try:
                # Lấy kết quả từ event Queue
                operation, kind, result = self._events.get_nowait()    # ◄ `get_nowait()`: lấy ngay, không chờ; đồng thời tách bộ ba thành ba biến

            except queue.Empty:             # ◄ hàng đợi rỗng
                break                       # ◄ xong lượt này

            # Nếu operation này đã cũ thì xóa nó
            if operation != self._operation or self._closed:    # ◄ kết quả của thao tác đã hết hạn/bị hủy, hoặc cửa sổ đã đóng
                # Nếu là token thì cố gắng thu hồi nó
                # ◄ kết quả bị bỏ là một phiên vừa được cấp token
                if isinstance(result, AuthSession) and result.newly_issued:
                    self._revoke_later(result.token)    # ◄ thu hồi ở luồng nền khác, vì đang đứng trên luồng giao diện

                continue                    # ◄ sang kết quả kế tiếp

            # Xử lý oauth khi người dùng đăng nhập bằng Google/Facebook
            if kind == "oauth_info":        # ◄ trình duyệt đã trả danh tính Google; chưa phải là đăng nhập xong
                # Nếu vẫn đang chờ kết quả xác thực thì tiến hành lấy thông tin
                if self._oauth_waiting:     # ◄ bỏ qua nếu không còn chờ
                    self._oauth_waiting = False    # ◄ bước trình duyệt kết thúc: từ đây không hủy bằng dòng trạng thái được nữa
                    provider, remember, info = result    # ◄ tách bộ ba do callback `success` gói lại (dòng 852)
                    # Bước trên trình duyệt đã xong: tính lại mốc hết giờ cho bước kiểm tra với CSDL,
                    # để người dùng đăng nhập chậm trên trình duyệt không làm bước này bị cắt ngang
                    # ◄ đặt lại đồng hồ 45 giây cho bước CSDL
                    self._deadline = time.monotonic() + OPERATION_TIMEOUT_SECONDS
                    self.status_label.configure(text="Đang xác thực…")    # ◄ thay lời nhắc "Đang chờ bạn đăng nhập trên trình duyệt…"
                    # Xác thực đăng nhập
                    # ◄ dùng lại mã thao tác cũ nên `_begin()` không chạy và biểu mẫu vẫn khóa
                    self._submit(self.adapter.oauth_login, provider, info, remember, operation=operation)

                continue                    # ◄ chưa có kết quả cuối nên không chạy phần bên dưới
```

`info` là từ điển danh tính Google trả về (`sub`, `email`, `email_verified`, `name`...). `oauth_login()` trong `src/services/auth_adapter.py` quyết định tài khoản đó có được vào hay không (xem [12b_xac_thuc.md](12b_xac_thuc.md)).

### Dòng 598–637 — `_poll()` (3/3): xử lý theo loại kết quả và hẹn lượt sau

```python
            # Mở lại form
            self._set_busy(False)           # ◄ mọi loại còn lại đều là kết quả cuối: mở khóa biểu mẫu trước khi hiện hộp thoại
            # Thao tác đã kết thúc (thành công hay lỗi) nên chắc chắn không còn chờ trình duyệt nữa. Thiếu dòng
            # này thì sau một lần đăng nhập Google báo lỗi, bấm vào dòng trạng thái "Đang xác thực…" ở lần đăng
            # nhập kế tiếp sẽ bị hiểu là "hủy chờ Google" và lần đăng nhập đó bị hủy mà không báo gì.
            self._oauth_waiting = False     # ◄ đặt chung cho mọi loại kết quả cuối, không riêng nhánh "error"

            # Xử lý đăng nhập
            if kind == "auth":              # ◄ đăng nhập được
                self._complete_login(result)    # ◄ lưu phiên, báo cho `App`, đóng cửa sổ

            # Xử lý lỗi
            elif kind == "error":           # ◄ thao tác thất bại
                if isinstance(result, InvalidSession) and self.store:    # ◄ chỉ khi CSDL nói rõ phiên không còn hợp lệ
                    try:
                        logger.error("Không thể đăng nhập thành công, tiến hành xóa phiên đăng nhập")
                        # Xóa file chứa thông tin
                        self.store.clear()    # ◄ xóa tệp phiên đã lưu, để lần mở sau không thử lại phiên hỏng
                    except StoreError:      # ◄ không xóa được tệp (ví dụ thiếu quyền)
                        logger.error("Không thể xóa phiên đăng nhập")    # ◄ chỉ ghi log; người dùng vẫn đăng nhập tay được

                # Mất mạng giữ phiên để lần sau thử lại; invalid session thì xóa.
                # ◄ `str(result)`: câu thông báo của `AuthError`; tiêu đề luôn là "Đăng nhập" dù lỗi đến từ OTP hay đăng ký
                messagebox.showwarning("Đăng nhập", str(result), parent=self)
                logger.error("Đăng nhập thất bại. Lỗi: %s", str(result))    # ◄ ghi lại cùng câu đó vào tệp log

            # Xử lý thông báo
            elif kind == "message":         # ◄ đổi mật khẩu hoặc tạo tài khoản xong
                # ◄ hiện câu do hàm nền trả về
                messagebox.showinfo("Thông báo", str(result), parent=self)

            # Đã gửi OTP: khóa nút "Lấy OTP" một lúc rồi mới thông báo
            elif kind == "otp_sent":        # ◄ thư OTP đã được gửi
                # ◄ đặt mốc được phép lấy OTP lần sau
                self._otp_cooldown_until = time.monotonic() + OTP_RESEND_COOLDOWN_SECONDS
                self._apply_otp_cooldown()    # ◄ khóa nút ngay và hẹn giờ mở lại
                # ◄ báo sau khi đã khóa nút, vì hộp thoại có thể mở rất lâu
                messagebox.showinfo("Thông báo", str(result), parent=self)

            if self._closed:                # ◄ `_complete_login()` đã đóng cửa sổ, hoặc cửa sổ bị đóng trong lúc hộp thoại đang mở
                return                      # ◄ không hẹn lượt sau nữa

        # Lên lịch kiểm tra hàng đợi Queue cho lần tiếp theo sau 50ms
        self._schedule(50, self._poll)      # ◄ tự hẹn lại: đây là thứ tạo thành vòng lặp 50 ms
```

**Phân biệt hai loại lỗi phiên.** `InvalidSession` (token hết hạn, bị thu hồi, tài khoản bị khóa) → xóa tệp phiên. `BackendUnavailable` (mất mạng, máy chủ tắt) → giữ tệp để lần mở sau thử lại.

**Vì sao hạ cờ `_oauth_waiting` ở đây.** Khi bước trình duyệt báo lỗi, kết quả tới thẳng đây dưới loại "error" chứ không qua nhánh "oauth_info", nơi cờ thường được hạ. Nếu cờ còn bật, lần đăng nhập bằng mật khẩu ngay sau đó có thể bị `_cancel_oauth_wait()` hủy nhầm chỉ vì người dùng bấm vào dòng "Đang xác thực…".

**Vòng lặp chỉ hẹn lại ở dòng cuối.** Một ngoại lệ không được bắt trong hàm này sẽ làm vòng lặp dừng hẳn: các thao tác sau không nhận được kết quả, cũng không có ai kiểm tra hạn chờ.

### Dòng 639–667 — `check_login()`: đăng nhập bằng email và mật khẩu

```python
    def check_login(self):                  # ◄ được gọi khi bấm "Đăng nhập" hoặc nhấn Enter ở hai ô nhập
        """
        Tiến hành đăng nhập khi người dùng sử dụng tài khoản nội bộ
        """
        if self._busy or self._closed:      # ◄ phím Enter không bị `_set_busy()` chặn như nút, nên phải tự kiểm tra
            return                          # ◄ bỏ qua lần bấm lặp

        # Lấy dữ liệu đăng nhập từ ô nhập của người dùng
        email = self.email_login.get().strip()    # ◄ bỏ khoảng trắng thừa hai đầu, hay gặp khi dán email
        password = self.passwd_entry.get()    # ◄ KHÔNG cắt khoảng trắng: nó có thể là một phần của mật khẩu
        remember = bool(self.remember_var.get())    # ◄ có tích "Ghi nhớ đăng nhập" không

        # Xác thực thông tin
        if not self.is_valid_email(email) or not password:    # ◄ chặn sớm trường hợp rõ ràng sai, đỡ một lượt gọi CSDL
            # ◄ một câu chung cho cả hai lỗi
            messagebox.showwarning("Đăng nhập", "Hãy nhập email hợp lệ và mật khẩu.", parent=self)
            return                          # ◄ chờ người dùng nhập lại

        if self.password_too_long(password):    # ◄ chặn chuỗi quá dài trước khi băm; `MyDatabase._hash_password()` cũng dùng giới hạn 1024
            # ◄ báo lý do
            messagebox.showwarning("Đăng nhập", "Mật khẩu vượt giới hạn độ dài của ứng dụng.", parent=self)
            return                          # ◄ không gửi đi

        if remember and (self.store is None or self._storage_warning):    # ◄ muốn ghi nhớ nhưng nơi lưu phiên không dùng được
            # ◄ yêu cầu bỏ tích thay vì âm thầm không ghi nhớ
            messagebox.showwarning("Lưu đăng nhập", "Chưa thể lưu phiên an toàn. Bỏ chọn ghi nhớ để đăng nhập lần này.", parent=self)
            return                          # ◄ người dùng quyết định rồi bấm lại

        # Bỏ tự động đăng nhập để không chạy tiếp
        self._auto_login_allowed = False    # ◄ đã đăng nhập tay thì thôi tự đăng nhập
        # Tạo sự kiện kiểm tra thông tin đăng nhập
        # ◄ không truyền `kind` nên dùng mặc định "auth": thành công thì `_poll()` gọi `_complete_login()`
        self._submit(self.adapter.password_login, email, password, remember)
```

`password_login()` luôn trả một `AuthSession` khi mật khẩu đúng, kể cả khi không cấp được token; lúc đó phiên mang `token=None` và một câu `warning`. Sai mật khẩu, tài khoản chưa kích hoạt và tài khoản không hỗ trợ mật khẩu đều thành `InvalidCredentials`, hiện ở hộp cảnh báo của `_poll()`.

### Dòng 669–708 — `try_auto_login_from_session()`: tự đăng nhập bằng phiên đã lưu

````python
    def try_auto_login_from_session(self):    # ◄ `__init__` hẹn chạy sau 200 ms khi `auto_login=True` và nơi lưu phiên không có cảnh báo
        """
        Thử đăng nhập bằng session được lưu trữ trên máy người dùng  
        Giải mã session có dạng:  
        ```
        record = {
            "version": 1,
            "email": "quan@example.com",
            "provider": "local",
            "session_token": "<token đã lưu>",
            "expires_at": "2026-10-09T08:00:00+00:00",
        }
        ```
        """
        # Không chạy nếu giao diện bị tắt, đang bận, đã đóng hoặc không có store.
        # ◄ người dùng đã tự thao tác, đang bận, đã đóng, hoặc không có nơi lưu
        if not self._auto_login_allowed or self._busy or self._closed or self.store is None:
            return                          # ◄ không thử

        # Đánh dấu là lần này đã thử, không được phép tự lặp lại trong cửa sổ này
        self._auto_login_allowed = False    # ◄ mỗi cửa sổ chỉ thử một lần

        # Tiến hành Đọc và giải mã file DPAPI trong máy tính người dùng
        try:
            record = self.store.load()      # ◄ đọc tệp và giải mã bằng DPAPI (cơ chế mã hóa của Windows gắn với tài khoản người dùng)
        except StoreError:                  # ◄ tệp hỏng, sai định dạng, hoặc không giải mã được (ví dụ chép từ máy khác sang)
            logger.error("Không thể đọc được file chứa phiên đăng nhập")    # ◄ ghi log
            # ◄ báo để người dùng biết vì sao phải đăng nhập lại
            messagebox.showwarning("Phiên đã lưu", "Không đọc được phiên đã lưu. Hãy đăng nhập lại.", parent=self)
            return                          # ◄ ở lại biểu mẫu đăng nhập

        # Nếu chưa có file lưu thông tin đăng nhập thì trả về để người dùng đăng nhập bằng tài khoản nội bộ
        if record is None:                  # ◄ không có tệp: chưa từng ghi nhớ, hoặc đã đăng xuất
            return                          # ◄ không cần thông báo gì

        # Thay thế email hiện tại bằng email đọc được từ session
        self.email_login.delete(0, "end")    # ◄ xóa nội dung ô email từ vị trí 0 tới cuối
        self.email_login.insert(0, record["email"])    # ◄ điền email của phiên, để nếu phiên hết hạn người dùng chỉ phải gõ mật khẩu
        self.remember_var.set(True)         # ◄ giữ lựa chọn ghi nhớ của lần trước

        # Gửi token đi kiểm tra
        self._submit(self.adapter.restore, record)    # ◄ hỏi CSDL xem token còn dùng được không, chạy ở luồng nền
````

Các dòng 673–681 nằm trong docstring, chỉ là ví dụ về dữ liệu sau khi giải mã, không chạy.

`restore()` đối chiếu token với CSDL và so email trong tệp với email CSDL trả về, nên sửa email trong tệp cũng không vào được tài khoản khác. Việc đọc tệp làm ngay trên luồng giao diện vì tệp rất nhỏ (tối đa 64 KiB); việc hỏi CSDL thì phải ra luồng nền.

### Dòng 710–716 — `_revoke_later()`: thu hồi token không cần chờ

```python
    def _revoke_later(self, token):         # ◄ gọi từ luồng giao diện nên không được đứng chờ CSDL
        """
        thu hồi token mà không chặn UI
        """
        if token:                           # ◄ không có token thì không có gì để thu hồi
            # ◄ `args=(token,)`: dấu phẩy bắt buộc, để Python hiểu đây là tuple một phần tử
            threading.Thread(target=self.adapter.revoke, args=(token,), daemon=True,
                             name="RevokeUnusedSession").start()
```

Đây là việc "cố gắng hết sức": `adapter.revoke()` trả `False` khi thất bại và không ai đọc kết quả đó. Luồng là `daemon`, nên phần mềm thoát ngay sau đó thì việc thu hồi có thể chưa kịp chạy; khi ấy token tự hết hạn sau 1 hoặc 30 ngày.

### Dòng 718–745 — `_complete_login()` (1/3): kiểm tra kết quả và đọc phiên cũ

````python
    def _complete_login(self, session):     # ◄ chỉ được `_poll()` gọi, trên luồng giao diện
        """
        Lưu phiên đăng nhập và mở ứng dụng. Ví dụ  
        ```
        | Phiên cũ     | Đăng nhập mới   | Xử lý                |
        | ------------ | --------------- | -------------------- |
        | A có ghi nhớ | B có ghi nhớ    | Ghi token B thay A   |
        | A có ghi nhớ | B không ghi nhớ | Xóa token A          |
        | Không có     | B không ghi nhớ | Không giữ file phiên |
        ```
        """
        # Nếu đã thành công thì bỏ qua
        if self._closed or self._completed:    # ◄ chặn việc hoàn tất hai lần
            return                          # ◄ đã xong hoặc đã đóng

        # Chỉ nhận phiên đúng cấu trúc mà đã tạo ra, nếu người dùng tạo giả cấu trúc khác thì loại
        if not isinstance(session, AuthSession):    # ◄ chốt chặn lỗi lập trình: hàm nền loại "auth" phải trả đúng kiểu này
            # ◄ báo lỗi thay vì mở phần mềm với dữ liệu lạ
            messagebox.showerror("Đăng nhập", "Kết quả xác thực không hợp lệ.", parent=self)
            return                          # ◄ chưa đánh dấu hoàn tất nên người dùng thử lại được

        # Biến này lưu giữ phiên bản cũ
        previous = None                     # ◄ sẽ là từ điển của phiên đang nằm trong tệp, nếu có
        # Nếu có phiên đăng nhập được lưu thì đọc nó để thu hồi
        if self.store:                      # ◄ có nơi lưu phiên
            try:
                previous = self.store.load()    # ◄ đọc TRƯỚC khi ghi đè, vì sau đó không còn biết token cũ để thu hồi
            except StoreError:              # ◄ tệp cũ không đọc được
                pass                        # ◄ coi như không có phiên cũ
````

Bảng trong docstring gốc cho thấy ba tình huống của việc ghi nhớ; hai khối tiếp theo thực hiện đúng bảng này.

### Dòng 747–773 — `_complete_login()` (2/3): lưu phiên mới hoặc xóa tệp phiên

```python
        # Giữ cảnh báo từ adapter, ví dụ xác thực thành công nhưng không tạo được token ghi nhớ.
        warning = session.warning           # ◄ thường là `None`
        try:
            # Chỉ phiên GHI NHỚ mới mã hóa/lưu ra đĩa. Phiên ngắn (không tích ghi nhớ) vẫn có token
            # để dùng cho trang Trò chuyện nhưng chỉ giữ trong bộ nhớ.
            # ◄ bốn điều kiện để ghi ra đĩa: có ghi nhớ, có token, có nơi lưu, nơi lưu không có cảnh báo
            if session.remembered and session.token and self.store is not None and not self._storage_warning:
                self.store.save(session.record())    # ◄ `record()` tạo từ điển 5 trường; `save()` mã hóa rồi ghi tệp
            elif self.store is not None:    # ◄ không ghi nhớ (hoặc không cấp được token ghi nhớ)
                self.store.clear()  # Không ghi nhớ thì xóa file cũ.

        except StoreError:                  # ◄ ghi hoặc xóa tệp thất bại
            # ◄ không ghi token vào log
            logger.error("Có lỗi xảy ra khi cố gắng lưu hoặc xóa token khi đăng nhập")
            # Có lỗi xảy ra thì cố xóa phiên cũ để gây nhầm tài khoản
            try:
                self.store.clear()          # ◄ thử xóa tệp để lần sau không tự vào nhầm tài khoản cũ
            except StoreError:              # ◄ xóa cũng không được
                # Nếu vẫn không xóa được, cố thu hồi token mới.
                if session.newly_issued:    # ◄ token vừa cấp, chưa ai dùng
                    self._revoke_later(session.token)    # ◄ thu hồi vì lần đăng nhập này sẽ bị từ chối
                messagebox.showerror("Lưu đăng nhập",    # ◄ chỉ rõ hướng xử lý: quyền thư mục
                    "Không thể lưu hoặc xóa phiên cũ. Hãy kiểm tra quyền thư mục trước khi đăng nhập.", parent=self)

                # Không mở ứng dụng trong trạng thái lưu trữ không rõ ràng. Return luôn
                return                      # ◄ cửa sổ vẫn mở, `_completed` vẫn là `False`

            # Cho đăng nhập lần này và báo không ghi nhớ được.
            # ◄ xóa được tệp thì vẫn cho vào, chỉ báo là không ghi nhớ được; câu này thay cho `warning` của phiên
            warning = "Đăng nhập thành công nhưng không thể ghi nhớ trên đăng nhập trên thiết bị này."
```

**Vì sao xóa không được thì không cho vào.** Trên đĩa có thể còn phiên của người A trong khi người B đang đăng nhập. Nếu bỏ qua, lần mở phần mềm sau sẽ tự vào tài khoản của A.

### Dòng 775–793 — `_complete_login()` (3/3): thu hồi token cũ, báo cho `App`, đóng cửa sổ

```python
        # Nếu có token cũ khác token mới, yêu cầu thu hồi.
        if previous and previous["session_token"] != session.token:    # ◄ tự đăng nhập lại bằng chính phiên đã lưu thì hai token giống nhau → không thu hồi
            self._revoke_later(previous["session_token"])    # ◄ tệp đã bị thay/xóa nên token cũ không còn ai dùng

        # Đánh dấu đã hoàn tất
        self._completed = True              # ◄ từ đây `_begin()` từ chối mọi thao tác mới
        # Xóa thông tin password trên ô nhập
        # ◄ ô mật khẩu còn tồn tại
        if self.passwd_entry is not None and self.passwd_entry.winfo_exists():
            self.passwd_entry.configure(state="normal")    # ◄ bảo đảm ô đang mở, vì ô bị khóa thì lệnh xóa không có tác dụng
            self.passwd_entry.delete(0, "end")    # ◄ không để mật khẩu nằm lại trong ô

        if warning:                         # ◄ có điều cần báo dù đã đăng nhập được
            # ◄ chờ người dùng đọc xong rồi mới mở phần mềm
            messagebox.showwarning("Ghi nhớ đăng nhập", warning, parent=self)

        # Main nhận cả email/token/quyền; không suy đoán tài khoản từ JSON.
        self.on_success(session)            # ◄ `App` nhận phiên qua hàng đợi giao diện → `App.login_success(auth)`

        # Dọn và hủy cửa sổ đăng nhập
        self.destroy()                      # ◄ dọn dẹp và đóng cửa sổ này
```

`on_success` chỉ xếp việc vào hàng đợi của `App` (`self.ui.post(...)`), nên `login_success()` chạy sau khi `destroy()` ở dòng 793 đã xong. `App` cũng gọi `_destroy_login_window()`; gọi hai lần vẫn an toàn (xem [05_main.md](05_main.md)).

### Dòng 795–817 — `_start_oauth()` (1/3): kiểm tra và chuyển sang trạng thái chờ trình duyệt

```python
    def _start_oauth(self, provider):       # ◄ `provider` là "google" hoặc "facebook"
        """
        Bắt đầu đăng nhập bằng Google hoặc Facebook
        """
        # Lấy thông tin người dùng có chọn ghi nhớ đăng nhập hay không
        remember = bool(self.remember_var.get())    # ◄ đọc ngay bây giờ và mang theo tới bước cuối
        # Không cho ghi nhớ phiên đăng nhập khi store chưa sẵn sàng
        if remember and (self.store is None or self._storage_warning):    # ◄ cùng quy tắc như `check_login()`
            # ◄ yêu cầu bỏ tích
            messagebox.showwarning("Lưu đăng nhập", "Bỏ chọn ghi nhớ đăng nhập khi nơi lưu phiên chưa sẵn sàng.", parent=self)
            return                          # ◄ chưa bắt đầu gì

        # Bắt đầu thao tác, lấy ID
        operation = self._begin()           # ◄ khóa biểu mẫu, đặt hạn 45 giây (sẽ thay ở dòng 823)
        if operation is None:               # ◄ đang bận hoặc luồng cũ chưa xong
            return                          # ◄ không mở trình duyệt

        # Tắt autologin và chuyển sang chờ kết quả từ Oauth
        self._auto_login_allowed = False    # ◄ người dùng đã chọn cách đăng nhập
        self._oauth_waiting = True          # ◄ cho phép bấm dòng trạng thái để hủy
        # Mốc hết giờ của cửa sổ này dài hơn thời gian chờ của dịch vụ OAuth 10 giây, để dịch vụ kịp tự
        # báo "hết giờ" trước; người dùng không muốn chờ có thể bấm vào dòng trạng thái để hủy.
        self._deadline = time.monotonic() + OAUTH_TIMEOUT_SECONDS + 10    # ◄ ghi đè hạn 45 giây thành 130 giây
        # ◄ ghi đè chữ "Đang xác thực…" mà `_set_busy(True)` vừa đặt
        self.status_label.configure(text="Đang chờ bạn đăng nhập trên trình duyệt…\n(bấm vào dòng này để hủy)")
```

### Dòng 818–837 — `_start_oauth()` (2/3): chọn dịch vụ đăng nhập

```python
        try:
            # Lấy hàm service nếu được truyền vào
            factory = self.oauth_factories.get(provider)    # ◄ nơi gọi có truyền dịch vụ riêng cho nhà cung cấp này không
            # Nếu được truyền vào thì dùng nó
            if factory is not None:         # ◄ có truyền
                service = factory()         # ◄ gọi hàm tạo để lấy đối tượng dịch vụ

            # Nếu sử dụng google thì chạy
            elif provider == "google":      # ◄ mặc định chỉ có Google

                service = GoogleAuthService(    # ◄ mỗi lần bấm tạo một dịch vụ mới (xem `src/auth/google_auth.py`)
                    # ◄ tệp `google_client_secret.json`; không thấy tệp thì dịch vụ tự báo lỗi qua `failure`
                    client_secret_file=resource_path(GOOGLE_CLIENT_SECRET_FILE),
                    scopes=GOOGLE_OAUTH_SCOPES)    # ◄ phạm vi thông tin xin Google cấp
            else:                           # ◄ Facebook, khi không truyền `oauth_factories`
                # Không nhúng FACEBOOK_APP_SECRET thật vào exe.
                # ◄ nhảy tới `except` ở dòng 871: mở biểu mẫu và hiện câu này
                raise AuthError("Đăng nhập Facebook hiện tại chưa thể cấu hình đăng nhập")

            # Giữ service và Event để có thể xử lý kết quả hoặc hủy
            self._oauth_service = service    # ◄ để `destroy()` tìm được mà hủy (nếu dịch vụ có hàm `cancel`)
            cancel = self._cancel           # ◄ cờ của đúng thao tác này, cho hai callback bên dưới nhớ
```

Dự án có sẵn `src/auth/facebook_auth.py`, nhưng cửa sổ này không tạo dịch vụ đó. Đăng nhập Facebook cần khóa bí mật của ứng dụng (`FACEBOOK_APP_SECRET`), mà khóa nhúng trong tệp exe thì người khác lấy ra được. Muốn bật, truyền `oauth_factories={"facebook": hàm_tạo}` khi tạo `LoginWindow`. Chi tiết hai dịch vụ ở [15b_tac_vu_va_oauth.md](15b_tac_vu_va_oauth.md).

### Dòng 839–869 — `_start_oauth()` (3/3): hai callback, bắt đầu chạy, lỗi khởi tạo

```python
            def success(info):              # ◄ chạy trên LUỒNG OAUTH, nên không được đụng widget
                """
                Khi chạy thành công thì đưa kết quả vào hàng đợi để xử lý
                """
                with self._delivery_lock:    # ◄ cùng khóa với `worker()` và `destroy()`
                    if not cancel.is_set() and not self._closed:    # ◄ người dùng chưa hủy và cửa sổ còn mở
                        # ◄ gửi danh tính về; `_poll()` sẽ chạy tiếp bước CSDL
                        self._events.put((operation, "oauth_info", (provider, remember, info)))

            def failure(error):             # ◄ cũng chạy trên luồng OAuth
                """
                Nếu lỗi thì đưa thông tin lỗi vào hàng đợi để hiển thị thông báo
                """
                # Thông báo của GoogleAuthError đã được viết sẵn cho người dùng (không chứa URL hay token),
                # ví dụ "Không tìm thấy cấu hình đăng nhập Google." -> hiện nguyên văn để biết đường xử lý.
                # Lỗi loại khác có thể mang thông tin nhạy cảm: chỉ ghi tên loại lỗi và báo chung chung.
                known = isinstance(error, GoogleAuthError)    # ◄ `GoogleAuthError` có thông báo viết sẵn cho người dùng
                # ◄ lỗi lạ thì chỉ ghi TÊN lớp lỗi, không ghi nội dung
                logger.error("Đăng nhập qua %s thất bại: %s", provider, error if known else type(error).__name__)
                # ◄ câu sẽ hiện lên hộp thoại
                message = str(error) if known else "Không thể đăng nhập qua nhà cung cấp. Hãy thử lại."
                with self._delivery_lock:    # ◄ giữ khóa trong lúc kiểm tra rồi gửi
                    if not cancel.is_set() and not self._closed:    # ◄ đã hủy thì không làm phiền bằng hộp lỗi nữa
                        # ◄ đổi về `AuthError` để đi chung nhánh "error" của `_poll()`
                        self._events.put((operation, "error", AuthError(message)))

            # Bắt đầu Oauth; dịch vụ tự báo lỗi nếu quá OAUTH_TIMEOUT_SECONDS mà trình duyệt chưa trả kết quả
            # ◄ trả về ngay; dịch vụ tự tạo luồng riêng, mở trình duyệt và chờ tối đa 120 giây
            service.start_login(on_success=success, on_error=failure, timeout_seconds=OAUTH_TIMEOUT_SECONDS)

        # ◄ lỗi ngay lúc khởi tạo: chưa có luồng nào chạy nên xử lý thẳng tại đây
        except Exception as error:     # pylint: disable=broad-except
            # Nếu lỗi thì thoát trạng thái chờ và mở form để người dùng thao tác mới
            self._oauth_waiting = False     # ◄ thôi chờ
            self._set_busy(False)           # ◄ mở lại biểu mẫu
            # ◄ chỉ hiện nguyên văn khi lỗi là `AuthError`; loại khác thì báo chung chung
            messagebox.showwarning("Đăng nhập", str(error) if isinstance(error, AuthError)
                                   else "Không thể khởi tạo đăng nhập OAuth.", parent=self)
```

Đường đi của một lần đăng nhập Google:

```text
bấm "Google" → _start_oauth("google") → GoogleAuthService.start_login() → luồng OAuth mở trình duyệt
   người dùng chọn tài khoản → Google trả về cổng tạm trên 127.0.0.1 → lấy thông tin tài khoản
   → success(info) → hàng đợi ("oauth_info") → _poll() → _submit(adapter.oauth_login, ...)
   → luồng "Authentication" hỏi CSDL → hàng đợi ("auth" hoặc "error") → _poll()
```

**Về các mốc thời gian.** 120 giây chỉ giới hạn việc chờ trình duyệt. Sau đó dịch vụ còn hai lượt gọi mạng: đổi mã lấy token và lấy thông tin tài khoản, mỗi lượt cho phép 5 giây kết nối và 15 giây chờ đọc. Người dùng xác nhận sát giây 120 trên mạng chậm thì có thể chạm mốc 130 giây của cửa sổ và bị báo hết giờ.

### Dòng 871–893 — `_cancel_oauth_wait()` và hai hàm bấm nút

```python
    def _cancel_oauth_wait(self, _event=None):    # ◄ gắn với cú bấm chuột vào dòng trạng thái (dòng 306)
        """
        Người dùng bấm vào dòng trạng thái trong lúc chờ đăng nhập trên trình duyệt: thôi chờ, mở lại biểu mẫu.
        Luồng OAuth tự kết thúc khi hết giờ; kết quả tới muộn bị bỏ qua vì tín hiệu hủy đã bật.
        """
        if not self._oauth_waiting or self._closed:    # ◄ chỉ có tác dụng trong lúc chờ trình duyệt
            return                          # ◄ bấm vào dòng trạng thái lúc khác thì bỏ qua
        self._cancel.set()              # Đánh dấu hủy: callback của OAuth sẽ không gửi kết quả về nữa
        self._operation += 1            # Mọi kết quả mang mã thao tác cũ đều bị _poll() bỏ qua
        self._oauth_waiting = False         # ◄ không còn chờ
        self._set_busy(False)           # Mở lại biểu mẫu, xóa dòng trạng thái, ẩn thanh tiến trình

    def login_with_google_click(self):      # ◄ gắn với nút "Google"
        """
        Đăng nhập bằng dịch vụ Google
        """
        self._start_oauth("google")         # ◄ dùng chung một luồng xử lý, chỉ khác tên nhà cung cấp

    def login_with_facebook_click(self):    # ◄ gắn với nút "Facebook"
        """
        Đăng nhập bằng dịch vụ Facebook
        """
        self._start_oauth("facebook")       # ◄ hiện sẽ nhận thông báo chưa cấu hình được
```

Hủy ở đây chỉ là thôi nhận kết quả. `GoogleAuthService` không có hàm `cancel()`, nên luồng OAuth và cổng tạm trên máy vẫn tồn tại tới khi trình duyệt trả lời hoặc hết 120 giây. Người dùng vẫn đăng nhập lại được ngay, vì luồng này không phải `self._thread` và lần bấm sau tạo dịch vụ mới với cổng khác.

### Dòng 895–901 — `password_too_long()`: giới hạn độ dài mật khẩu

```python
    @staticmethod                           # ◄ hàm tĩnh: chỉ tính toán trên đối số, không cần `self`
    def password_too_long(password):        # ◄ dùng chung cho đăng nhập, đặt lại mật khẩu và đăng ký
        """
        Mật khẩu có vượt giới hạn của CSDL không. Đếm theo đơn vị UTF-16 giống cột NVARCHAR
        (một biểu tượng cảm xúc tính là 2), khớp với cách services/database_service.py kiểm tra.
        """
        # ◄ mỗi đơn vị UTF-16 chiếm 2 byte nên chia 2; "surrogatepass" để ký tự lạ (nửa cặp UTF-16) không gây lỗi mã hóa
        return len(password.encode("utf-16-le", "surrogatepass")) // 2 > MAX_PASSWORD_LENGTH
```

`len(password)` của Python đếm một biểu tượng cảm xúc là 1, còn SQL Server tính là 2. Mật khẩu gồm 600 biểu tượng vì thế dài 1200 đơn vị: đếm kiểu Python thì lọt, tới tầng CSDL mới bị từ chối.

### Dòng 903–928 — `is_valid_email()` và `back_to_login_frame()`

```python
    @staticmethod                           # ◄ không cần `self`, gọi được cả qua lớp lẫn qua đối tượng
    def is_valid_email(email):
        """
        Kiểm tra email hợp lệ hay không 1 cách đơn giản
        """
        # Kiểm tra UX cơ bản, không thay xác minh email ở server.
        # ◄ tối đa 254 ký tự và có dạng `phần_đầu@tên_miền.đuôi`, không chứa khoảng trắng
        return len(email) <= 254 and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) is not None

    def back_to_login_frame(self):          # ◄ gắn với hai nút "Quay về trang đăng nhập"
        """
        Quay trở lại frame đăng nhập
        """
        # Nếu giao diện đang bận xử lý thao tác khác thì không cho phép quay lại giao diện đăng nhập
        if self._busy or (self._thread and self._thread.is_alive()):    # ◄ cùng điều kiện như lúc mở biểu mẫu
            return                          # ◄ không đổi biểu mẫu khi còn việc đang chạy

        # Duyệt danh sách frame và hủy nó
        for name in ("forgot_password_frame", "create_account_frame"):    # ◄ tên thuộc tính của hai khung có thể đang mở
            frame = getattr(self, name, None)    # ◄ `getattr(..., None)`: đọc thuộc tính theo tên, thiếu thì được `None`
            if frame is not None and frame.winfo_exists():    # ◄ khung đã tạo và còn sống
                frame.destroy()             # ◄ hủy khung cùng các ô nhập bên trong (mật khẩu đang gõ cũng mất theo)

            setattr(self, name, None)       # ◄ đặt lại `None` để `_current_frame()` không xét tới nữa

        # tạo lại frame đăng nhập
        self.create_login_frame()           # ◄ dựng biểu mẫu đăng nhập mới; các ô đều trống
```

`re.fullmatch` đòi khớp cả chuỗi. Mẫu đọc như sau: một hoặc nhiều ký tự không phải khoảng trắng hay `@`, rồi `@`, rồi phần tên miền, một dấu chấm, và phần đuôi. Ví dụ `an@congty.vn` hợp lệ; `an@congty` và `an @congty.vn` không hợp lệ. Hàm chỉ bắt lỗi gõ nhầm, không chứng minh email có thật.

### Dòng 930–940 — `generate_random_otp()`: sinh mã OTP

```python
    def generate_random_otp(self):
        """
        Tạo OTP (One Time Password) ngẫu nhiên dài OTP_LENGTH ký tự: chữ/số, kết thúc bằng một ký hiệu.
        Dùng thư viện `secrets` (nguồn ngẫu nhiên an toàn của hệ điều hành) chứ không dùng `random`,
        vì số của `random` đoán trước được.
        """
        # (OTP_LENGTH - 1) ký tự đầu lấy từ bảng chữ/số đã bỏ ký tự dễ nhìn nhầm (xem OTP_ALPHABET ở đầu tệp)
        # ◄ 7 lần chọn ngẫu nhiên trong 57 chữ/số; `_` là biến đếm không dùng tới
        otp = "".join(secrets.choice(OTP_ALPHABET) for _ in range(OTP_LENGTH - 1))

        # Thêm 1 ký tự đặc biệt vào sau cùng
        return otp + secrets.choice(OTP_SYMBOLS)    # ◄ nối thêm 1 trong 5 ký hiệu, thành 8 ký tự
```

Ký hiệu ở cuối là một phần của mã. Người dùng chép thiếu nó thì mã bị coi là sai.

### Dòng 942–961 — `get_otp_for_reset_password()`: bấm "Lấy OTP"

```python
    def get_otp_for_reset_password(self):
        """
        Lấy mã OTP cho việc đặt lại mật khẩu
        """
        email = self.email_account.get().strip()    # ◄ đọc ô nhập trên luồng giao diện, trước khi chuyển sang luồng nền
        # Kiểm tra địa chỉ email có hợp lệ hay không
        if not self.is_valid_email(email):    # ◄ chặn địa chỉ gõ sai
            # ◄ báo ngay
            messagebox.showwarning("Cảnh báo","Địa chỉ email không hợp lệ.", parent=self)
            return                          # ◄ không sinh mã

        # Tạo ngẫu nhiên 1 OTP và cập nhật lên CSDL
        gen_otp = self.generate_random_otp()    # ◄ mã dạng rõ, chỉ nằm trong bộ nhớ và trong thư gửi đi

        # Tạo thời gian hết hạn của OTP sau 10 phút
        current_time = datetime.now(timezone.utc)    # ◄ giờ UTC có kèm múi giờ; `update_otp_and_time_expired()` từ chối thời gian không có múi giờ
        expired_otp_time = current_time + timedelta(minutes=10)    # ◄ mã dùng được trong 10 phút

        # Mã được sinh tại đây và gửi qua email; CSDL chỉ giữ bản băm của mã và tự tính hạn dùng theo giờ máy chủ.
        # Kết quả loại "otp_sent" được xử lý trên luồng giao diện (khóa nút Lấy OTP 30 giây).
        # ◄ thành công thì trả loại "otp_sent" để `_poll()` khóa nút 30 giây
        self._submit(self.get_otp_for_reset_password_in_thread, gen_otp, expired_otp_time, email, kind="otp_sent")
```

**Mã sinh ở đâu, lưu ở đâu.** Mã OTP được sinh ngay trong phần mềm (dòng 953), không phải ở máy chủ. CSDL chỉ giữ bản băm của mã, và phần mềm không bao giờ đọc lại OTP từ CSDL.

**Không phụ thuộc đồng hồ máy người dùng.** `expired_otp_time` chỉ dùng để tính ra *thời lượng* 10 phút. `update_otp_and_time_expired()` gửi thời lượng đó cho SQL Server, và máy chủ tự cộng nó vào giờ của chính mình (xem [12a_database_service.md](12a_database_service.md)). Máy người dùng chạy nhanh hay chậm bao nhiêu thì mã vẫn dùng được đúng 10 phút, và việc xin mã không bị từ chối vì lệch giờ.

### Dòng 963–986 — `get_otp_for_reset_password_in_thread()` (1/2): kiểm tra trước khi tạo mã

```python
    # ◄ chạy ở luồng nền "Authentication"
    def get_otp_for_reset_password_in_thread(self, otp, expired_otp_time, email):
        """
        Lưu mã OTP vào CSDL và gửi nó đến email người dùng trong 1 luồng riêng
        """
        # Chưa cấu hình gửi mail thì báo ngay, không tạo mã OTP mà người dùng sẽ không bao giờ nhận được
        mail_problem = self.email_sender.configuration_problem()    # ◄ trả câu mô tả điều còn thiếu trong cấu hình gửi thư; rỗng là đủ
        if mail_problem:                    # ◄ còn thiếu cấu hình
            logger.error("Không gửi được mã OTP: %s", mail_problem)    # ◄ lý do cụ thể chỉ ghi vào log cho bộ phận IT
            # ◄ `raise` → `_submit()` chuyển thành kết quả "error" → hộp cảnh báo
            raise NewAccountError("Chương trình chưa được cấu hình gửi email nên không gửi được mã OTP.\n"
                                  "Vui lòng liên hệ bộ phận IT.")

        # Kiểm tra email đã tồn tại hay chưa
        check_mail_result = self.database.get_username(email= email)    # ◄ hỏi CSDL tài khoản theo email; trả dict có `success`, `message`, `data`

        # Nếu truy vấn thành công
        if check_mail_result["success"]:    # ◄ truy vấn thành công
            # Kiểm tra xem có tồn tại kết quả trả về không
            if not check_mail_result["data"]:    # ◄ thành công nhưng không có dòng dữ liệu nào
                # ◄ email chưa đăng ký
                raise NewAccountError(f"Tài khoản {email} chưa được đăng ký trên CSDL.")
        elif check_mail_result.get("code") == "NOT_FOUND":    # ◄ truy vấn chạy được nhưng không có tài khoản này
            # get_username() báo "không tìm thấy" bằng success=False + mã NOT_FOUND: đây không phải sự cố
            raise NewAccountError(f"Tài khoản {email} chưa được đăng ký trên CSDL.")
        else:                               # ◄ truy vấn thất bại thật: mất mạng, máy chủ lỗi...
            # ◄ ghép câu lỗi của CSDL
            raise NewAccountError(f"Xảy ra lỗi: {check_mail_result['message']}. \nVui lòng liên hệ bộ phận IT")
```

`MyDatabase.get_username()` trả `success=False` với mã `NOT_FOUND` khi không có tài khoản. Vì vậy email chưa đăng ký đi vào nhánh `elif` và người dùng được báo đúng "chưa được đăng ký", thay vì bị bảo đi tìm bộ phận IT. Câu giống hệt trong nhánh `success` chỉ là lớp dự phòng.

### Dòng 988–1005 — `get_otp_for_reset_password_in_thread()` (2/2): lưu mã rồi gửi thư

```python
        # Cập nhật mã OTP lên CSDL
        # ◄ băm mã rồi lưu vào bảng `UserOTP`, đồng thời xóa mã cũ của tài khoản này
        update_otp_result = self.database.update_otp_and_time_expired(otp= otp, time_expired= expired_otp_time, email= email)
        if update_otp_result["success"]:    # ◄ đã lưu được
            # Gửi email có chứa mã OTP. Hàm này đang chạy trong luồng nền nên gửi đồng bộ (wait=True) để
            # biết chắc thư đã đi; bản cũ luôn báo "đã gửi" kể cả khi máy chủ mail từ chối.
            sent = self.email_sender.send_email_for_password_reset(    # ◄ gửi thư và CHỜ kết quả
                # ◄ `data[0][0]`: cột đầu của dòng đầu, tức tên người dùng để chào trong thư
                to_email= email, name= check_mail_result["data"][0][0], website_name= self.software_name,
                OTP= otp, wait=True)        # ◄ `wait=True`: trả về đúng/sai thật thay vì gửi ngầm
            if not sent:                    # ◄ máy chủ thư từ chối hoặc không kết nối được
                # Lý do chi tiết (sai mật khẩu mail, không kết nối được...) đã nằm trong tệp log
                # ◄ người dùng chỉ cần biết phải làm gì tiếp
                raise NewAccountError("Không gửi được email chứa mã OTP. Hãy thử lại sau ít phút; "
                                      "nếu vẫn lỗi, vui lòng liên hệ bộ phận IT.")
        else:                               # ◄ không lưu được mã
            # ◄ không gửi thư, vì mã đó sẽ không dùng được
            raise NewAccountError(f"{update_otp_result['message']}. \nHãy thử lại sau.")

        # Hàm này chạy trong luồng nền nên KHÔNG chạm vào widget ở đây.
        # Việc khóa nút "Lấy OTP" rồi mở lại sau 30 giây do _poll() xử lý trên luồng giao diện (kind="otp_sent").
        # ◄ câu này đi theo loại "otp_sent" tới hộp thông báo
        return f"Mã OTP đã được gửi đến email {email}. Hãy kiểm tra hộp thư đến hoặc thư mục spam."
```

Phải lưu trước, gửi sau. Nếu gửi trước mà lưu thất bại thì người dùng nhận được một mã vô dụng. Đổi lại, nếu gửi thư thất bại thì mã cũ (nếu có) cũng đã mất hiệu lực và người dùng phải lấy mã khác.

### Dòng 1007–1048 — Đổi mật khẩu: `reset_password()` và `update_password_for_user_in_thread()`

```python
    def reset_password(self):               # ◄ gắn với nút "Đặt lại mật khẩu"
        """
        Đặt lại mật khẩu
        """
        # Lấy thông tin từ ô nhập
        email = self.email_account.get().strip()    # ◄ email phải là email đã nhận mã
        otp = self.otp_reset.get().strip()    # ◄ bỏ khoảng trắng thừa khi dán mã
        password = self.new_password.get()    # ◄ giữ nguyên mật khẩu, không cắt
        confirm = self.new_password_again.get()    # ◄ lần gõ thứ hai
        # ◄ thiếu bất kỳ mục nào hoặc hai mật khẩu khác nhau
        if not self.is_valid_email(email) or not otp or not password or password != confirm:
            # ◄ một câu chung cho mọi trường hợp
            messagebox.showwarning("Đặt lại mật khẩu", "Kiểm tra email, OTP và hai mật khẩu phải trùng nhau.", parent=self)
            return                          # ◄ chưa gọi CSDL nên chưa tốn lượt thử OTP
        if self.password_too_long(password):    # ◄ cùng giới hạn với `check_login()`
            # Kiểm tra TRƯỚC khi gửi đi: mã OTP chỉ dùng được một lần, để CSDL từ chối mật khẩu sau khi
            # đã kiểm OTP thì người dùng mất mã và phải xin mã mới.
            messagebox.showwarning("Đặt lại mật khẩu", "Mật khẩu vượt giới hạn độ dài của ứng dụng.", parent=self)
            return                          # ◄ mã OTP còn nguyên, chỉ cần gõ mật khẩu ngắn hơn
        # ◄ loại "message": thành công thì chỉ hiện hộp thông báo
        self._submit(self.update_password_for_user_in_thread, email, otp, password, kind="message")

    # ◄ chạy ở luồng nền
    def update_password_for_user_in_thread(self, email, otp_code, password):
        """
        Kiểm tra thông tin mật khẩu, OTP và cập nhật mật khẩu trong 1 luồng riêng
        """
        # Kiểm tra email đã tồn tại trong CSDL chưa, đã tồn tại thì mới tiến hành cập nhật mật khẩu
        check_user = self.database.get_username(email= email)    # ◄ tài khoản có tồn tại không

        if check_user["success"]:           # ◄ có
            # Lấy mã OTP và thời gian hết hạn của nó
            # ◄ so mã; đúng thì đánh dấu ĐÃ DÙNG ngay trong cùng giao dịch, sai thì tính một lượt thử
            get_otp = self.database.verify_and_consume_otp(email= email, otp= otp_code)

            # Kiểm tra kết quả trả về
            if get_otp["success"]:          # ◄ mã đúng, còn hạn, chưa quá 5 lượt thử
                # Nếu OTP đúng và chưa hết hạn, tiến hành thay đổi mật khẩu
                # ◄ `expected_auth_version`: chỉ đổi khi tài khoản chưa bị ai đổi thông tin xác thực từ lúc kiểm mã
                confirm_change_pw = self.database.update_password_user(email=email, password=password, user_id= get_otp["user_id"], expected_auth_version= get_otp["auth_version"])

                # Thông báo thành công
                if confirm_change_pw["success"]:    # ◄ CSDL đã lưu mật khẩu mới
                    # ◄ trả về cho hộp thông báo
                    return "Mật khẩu của bạn đã được cập nhật thành công!"
                # ◄ mã đã dùng mất rồi, nên "thử lại" nghĩa là phải lấy mã mới
                raise NewAccountError(f"{confirm_change_pw['message']}, vui lòng thử lại.")

            # ◄ mã sai, hết hạn, đã dùng, hoặc đã thử 5 lần
            raise NewAccountError(f"{get_otp['message']}. Không thể cập nhật mật khẩu \nLiên hệ bộ phận IT để xử lý.")
        # ◄ không có tài khoản hoặc không truy vấn được
        raise NewAccountError(f"{check_user['message']} \nVui lòng thử lại sau.")
```

Đổi mật khẩu thành công làm `AuthVersion` của tài khoản tăng thêm 1, khiến các phiên cũ hết hiệu lực. Sau hộp thông báo, cửa sổ vẫn ở biểu mẫu này; người dùng tự bấm "Quay về trang đăng nhập".

Thứ tự kiểm tra ở `reset_password()` là có chủ ý. `verify_and_consume_otp()` đánh dấu mã đã dùng trước khi `update_password_user()` lưu mật khẩu, nên lỗi nào biết trước được (ô trống, hai mật khẩu khác nhau, mật khẩu quá dài) phải chặn ngay trên biểu mẫu.

### Dòng 1050–1096 — Đăng ký: `create_new_account()` và `create_new_account_login_in_thread()`

```python
    def create_new_account(self):           # ◄ gắn với nút "Tạo tài khoản"
        """
        Đăng ký tài khoản mới
        """
        email = self.email_entry.get().strip()    # ◄ email đăng nhập
        username = self.username_entry.get().strip()    # ◄ tên hiển thị
        password = self.password_entry.get()    # ◄ mật khẩu giữ nguyên
        # ◄ thiếu mục nào hoặc hai mật khẩu khác nhau
        if not self.is_valid_email(email) or not username or not password or password != self.password_confirm_entry.get():
            # ◄ một câu chung
            messagebox.showwarning("Đăng ký", "Kiểm tra lại thông tin và mật khẩu xác nhận.", parent=self)
            return                          # ◄ chờ người dùng sửa
        if self.password_too_long(password):    # ◄ báo ngay trên biểu mẫu, đỡ một lượt gọi CSDL chắc chắn bị từ chối
            messagebox.showwarning("Đăng ký", "Mật khẩu vượt giới hạn độ dài của ứng dụng.", parent=self)
            return
        # ◄ chạy nền, thành công thì hiện hộp thông báo
        self._submit(self.create_new_account_login_in_thread, email, username, password, kind="message")

    # ◄ chạy ở luồng nền; docstring bên dưới nói "tệp cấu hình" là chữ cũ, thực tế lưu vào CSDL
    def create_new_account_login_in_thread(self, email, username, password):
        """
        Lưu thông tin tài khoản mới vào tệp cấu hình trong một luồng riêng
        """
        # Thêm thông tin người dùng mới vào CSDL
        # Kiểm tra email đã tồn tại trong CSDL chưa
        check_user = self.database.get_username(email= email)    # ◄ kiểm tra trước để báo lỗi dễ hiểu
        # Truy vấn thành công nghĩa là email đã có tài khoản
        if check_user["success"]:           # ◄ tìm thấy tài khoản, tức là email đã có người dùng
            # ◄ dừng lại
            raise NewAccountError(f"Email {email} đã được đăng ký. \nVui lòng sử dụng email khác.")

        # Không tìm thấy (hoặc không kiểm tra được): để procedure đăng ký tự kiểm tra trùng và báo lỗi cụ thể.
        # Lưu thông tin tài khoản mới vào CSDL
        # ◄ băm mật khẩu rồi gọi procedure `usp_User_RegisterLocal`; quyền luôn là `User`
        create_new_user_result = self.database.create_new_user(username= username, email= email, password= password)
        if create_new_user_result["success"]:    # ◄ đã tạo
            # Procedure đăng ký tạo tài khoản ở trạng thái CHƯA kích hoạt (IsActivate=0): đăng nhập ngay sẽ bị
            # từ chối. Đọc trạng thái từ kết quả trả về để nói đúng việc người dùng cần làm tiếp theo.
            records = create_new_user_result.get("records") or [{}]    # ◄ thiếu hoặc rỗng thì dùng một dòng giả, để `records[0]` không lỗi
            activated = isinstance(records[0], dict) and bool(records[0].get("IsActivate"))    # ◄ không đọc được thì coi như chưa kích hoạt
            if activated:                   # ◄ chỉ xảy ra khi dự án sửa procedure để kích hoạt sẵn
                # ◄ `\n` xuống dòng trong hộp thông báo; chuỗi trả về đi theo loại "message"
                return f"Bạn đã tạo tài khoản thành công với email: {email}. \nHãy đăng nhập để sử dụng phần mềm."
            # Báo cho các quản trị viên (chuông thông báo) rằng có tài khoản đang chờ họ kích hoạt.
            # Không báo được cũng không sao: tài khoản đã tạo xong.
            app_notices.notify_new_account(    # ◄ ghi một thông báo cho mọi quản trị viên; hàm không bao giờ ném lỗi
                self.database, username, email,
                records[0].get("UserId") if isinstance(records[0], dict) else None)    # ◄ `UserId` làm mã thông báo: một tài khoản chỉ sinh một thông báo
            # ◄ trường hợp thường gặp của mẫu này
            return (f"Bạn đã tạo tài khoản thành công với email: {email}. \n"
                    "Tài khoản cần được quản trị viên kích hoạt; sau khi được kích hoạt bạn mới đăng nhập được.")

        else:                               # ◄ procedure từ chối (ví dụ email vừa bị người khác đăng ký) hoặc lỗi CSDL
            # Nếu có lỗi xảy ra trong quá trình tạo tài khoản, thông báo lỗi
            # ◄ hiện câu lỗi đã định nghĩa sẵn trong `ERRORS`
            raise NewAccountError(f"{create_new_user_result['message']} \nVui lòng thử lại sau.")
```

Kiểm tra trùng ở dòng 1071 chỉ để có thông báo đẹp. Hai máy đăng ký cùng email cùng lúc đều có thể qua được bước này; procedure mới là nơi chặn thật vì nó giữ khóa trong lúc kiểm tra.

**Ai kích hoạt, và làm sao họ biết.** Tài khoản chờ kích hoạt sẽ nằm im nếu không quản trị viên nào để ý. Vì vậy ngay sau khi tạo, `notify_new_account()` ghi thông báo "Tài khoản mới chờ kích hoạt" cho mọi quản trị viên vào bảng `dbo.UserNotifications` (xem [12f_luu_thong_bao.md](12f_luu_thong_bao.md)). Hàm chạy trong chính luồng nền này, sau khi tài khoản đã được tạo, và nuốt mọi lỗi: CSDL chưa có bảng thông báo thì việc đăng ký vẫn thành công như trước.

**Vì sao có hai câu thông báo.** Procedure của mẫu tạo tài khoản với `IsActivate = 0`, tức là phải chờ quản trị viên kích hoạt ở Trang chủ. Nếu mời "Hãy đăng nhập", người dùng làm theo sẽ gặp ngay "Email hoặc mật khẩu không đúng, hoặc tài khoản chưa được phép đăng nhập" và tưởng mình gõ sai. Đọc `IsActivate` từ kết quả còn giúp câu báo tự đúng khi dự án đổi procedure sang kích hoạt sẵn.

### Dòng 1098–1116 — `on_closing()` và phần đầu `destroy()`

```python
    def on_closing(self):                   # ◄ gắn với nút X của cửa sổ (dòng 143)
        """
        Xử lý thao tác đóng chương trình
        """
        if not self._closed:                # ◄ chặn lần gọi thứ hai
            self.destroy()                  # ◄ dọn dẹp trước
            self.on_close()                 # ◄ rồi mới báo cho `App`; `App` sẽ thoát phần mềm vì chưa ai đăng nhập

    def destroy(self):                      # ◄ ghi đè `destroy()` của lớp cha, nên mọi cách đóng cửa sổ đều đi qua đây
        """
        Dọn dẹp tài nguyên khi đóng phần mềm
        """
        if self._closed:                    # ◄ gọi nhiều lần vẫn an toàn
            return                          # ◄ đã dọn rồi

        # Đánh dấu đóng và báo hủy dưới cùng khóa worker
        with self._delivery_lock:           # ◄ đợi luồng nền nào đang giao kết quả làm xong (rất nhanh)
            self._closed = True             # ◄ từ đây không luồng nào được gửi kết quả nữa
            self._cancel.set()              # ◄ báo cho luồng nền đang chạy tự bỏ kết quả
```

`destroy()` được gọi từ hai phía: từ cửa sổ này (bấm X, đăng nhập xong) và từ `App` (mở cấu hình CSDL, thoát phần mềm). Chỉ bấm X mới gọi `on_close`; nếu gọi cả khi đăng nhập xong thì phần mềm sẽ tự thoát.

### Dòng 1118–1149 — `destroy()` (tiếp): hủy lời hẹn, thu hồi token, hủy cửa sổ thật

```python
        # Tăng ID lên 1 để làm mọi thao tác trước nó đều là cũ
        self._operation += 1                # ◄ mọi mã thao tác đã phát ra đều thành cũ
        # Duyệt danh sách các nhiệm vụ chưa xong
        for timer in tuple(self._timers):    # ◄ `tuple(...)`: duyệt trên bản sao, vì tập gốc có thể bị sửa trong lúc duyệt
            try:
                # Hủy lập lịch
                self.after_cancel(timer)    # ◄ lời hẹn này sẽ không chạy nữa
            except TclError:                # ◄ lời hẹn không còn hoặc Tk đang tắt
                pass                        # ◄ không cần xử lý

        # Xóa danh sách ID
        self._timers.clear()                # ◄ sổ lời hẹn trống
        # Duyệt hàng đợi cho đến khi hết kết quả
        while True:                         # ◄ lặp tới khi hàng đợi rỗng
            try:
                _, _, result = self._events.get_nowait()    # ◄ chỉ cần phần kết quả; hai dấu `_` nhận những giá trị không dùng
            except queue.Empty:             # ◄ hết kết quả
                break                       # ◄ ra khỏi vòng lặp
            # Token mới chưa dùng thì tiến hành thu hồi
            if isinstance(result, AuthSession) and result.newly_issued:    # ◄ đăng nhập đã xong nhưng cửa sổ đóng trước khi kịp nhận
                self._revoke_later(result.token)    # ◄ thu hồi ở luồng nền

        # Nếu service hỗ trợ cancel(), gọi trên worker; không join chặn UI.
        cancel = getattr(self._oauth_service, "cancel", None)    # ◄ lấy hàm `cancel` của dịch vụ OAuth nếu có; `GoogleAuthService` không có nên được `None`
        if callable(cancel):                # ◄ dịch vụ có hỗ trợ hủy
            threading.Thread(target=cancel, daemon=True).start()    # ◄ gọi ở luồng nền vì hủy có thể phải chờ mạng
        if hasattr(self, "progress"):       # ◄ cửa sổ có thể bị hủy khi `__init__` chưa dựng xong biểu mẫu
            try:
                self.progress.stop()        # ◄ dừng hoạt ảnh, nếu không nó còn tự hẹn chạy tiếp
            except TclError:                # ◄ thanh tiến trình đã bị hủy cùng khung đăng nhập
                pass                        # ◄ bỏ qua
        super().destroy()                   # ◄ hủy cửa sổ Tk và mọi widget con
```

Thứ tự ở đây là bắt buộc: đánh dấu đóng trước, dọn hàng đợi sau. Làm ngược lại thì một kết quả có thể chen vào hàng đợi sau khi đã dọn.

### Dòng 1151–1157 — Chạy thử riêng cửa sổ này

```python
if __name__ == "__main__":                  # ◄ chỉ đúng khi chạy thẳng tệp này, không chạy khi được `import`

    root = ctk.CTk()                        # ◄ cửa sổ gốc, bắt buộc phải có để tạo cửa sổ phụ
    root.title("Test chức năng")            # ◄ tiêu đề cửa sổ gốc
    # Tạo cửa sổ đăng nhập
    # ◄ hai callback chỉ in ra màn hình dòng lệnh
    login_window = LoginWindow(master = root, on_success=lambda session: print(f"Đăng nhập thành công với email: {session.email}"), on_close=lambda: print("Đóng cửa sổ đăng nhập"))
    root.mainloop()                         # ◄ vòng lặp sự kiện của Tk; chạy tới khi đóng cửa sổ gốc
```

Muốn chạy khối này phải bỏ dấu `#` ở các dòng 17–19 trước. Khối không truyền `database_service`, nên chỉ xem được giao diện: đăng nhập sẽ báo "Chưa cấu hình kết nối cơ sở dữ liệu cho xác thực."

**Tóm tắt luồng chạy**

- `App.open_window_login()` tạo `LoginWindow`; `__init__` dựng ảnh nền, biểu mẫu đăng nhập và khởi động vòng `_poll()` mỗi 50 ms.
- Sau 200 ms, `try_auto_login_from_session()` đọc phiên đã lưu (nếu có) và gửi `adapter.restore` ra luồng nền.
- Người dùng bấm nút: `check_login()`, `reset_password()`... kiểm tra ô nhập rồi gọi `_submit()`; `_begin()` khóa biểu mẫu và đặt hạn 45 giây.
- Luồng nền chạy xong, bỏ `(mã thao tác, loại, kết quả)` vào hàng đợi; `_poll()` nhận, mở biểu mẫu và rẽ nhánh theo loại.
- Đăng nhập Google đi qua hai bước: trình duyệt (`_start_oauth()`, tối đa 120 giây) rồi CSDL (`adapter.oauth_login`, thêm 45 giây).
- Quên mật khẩu: "Lấy OTP" lưu bản băm và gửi thư → người dùng nhập mã → kiểm tra ô nhập và độ dài mật khẩu → `verify_and_consume_otp()` rồi `update_password_user()`.
- Đăng nhập được: `_complete_login()` lưu hoặc xóa tệp phiên, thu hồi token cũ, gọi `on_success`, đóng cửa sổ.
- Đóng cửa sổ bằng cách nào cũng qua `destroy()`: chặn kết quả mới, hủy lời hẹn, thu hồi token chưa dùng.

**Lưu ý khi sửa tệp này**

- Hàm chạy nền (tên kết thúc bằng `_in_thread`, `worker`, `success`, `failure`) không được đụng widget hay `messagebox`. Hãy `return` hoặc `raise`; cần cách xử lý mới thì thêm một `kind` và một nhánh trong `_poll()`.
- Câu trong `AuthError`/`NewAccountError` hiện nguyên văn cho người dùng và được ghi log. Không đưa mật khẩu, token hay chuỗi kết nối vào đó.
- Dùng `_schedule()` thay cho `self.after()`, và tránh để ngoại lệ thoát ra khỏi `_poll()`: vòng lặp chỉ được hẹn lại ở dòng cuối của hàm.
- `_set_busy()` chỉ khóa nút, ô nhập và ô tích nằm TRỰC TIẾP trong khung. Nhãn bấm được, hoặc widget đặt trong khung con, phải tự kiểm tra `self._busy`.

