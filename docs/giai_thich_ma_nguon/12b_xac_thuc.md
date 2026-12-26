# Xác thực: bộ nối đăng nhập, băm mật khẩu và theo dõi phiên

Ba tệp này quyết định một người có được vào phần mềm, và có được ở lại, hay không. `auth_adapter.py` nhận yêu cầu từ màn hình đăng nhập
(mật khẩu, Google/Facebook, phiên đã ghi nhớ), hỏi cơ sở dữ liệu qua lớp `MyDatabase`, rồi trả về một đối tượng
`AuthSession` hoặc ném một lỗi mang sẵn câu thông báo cho người dùng. `hash.py` băm mật khẩu bằng scrypt và so mật khẩu
lúc đăng nhập. `session_watcher.py` kiểm tra lại phiên trong suốt lúc phần mềm mở, để một phiên bị thu hồi từ máy khác
có tác dụng ngay. Vì đây là mã bảo mật, tài liệu nói rõ mỗi phép kiểm tra chặn điều gì và chuyện gì xảy ra khi nó thất bại.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/auth_adapter.py`](../../src/services/auth_adapter.py) | 444 | Lớp `DatabaseAuthAdapter`: đăng nhập bằng mật khẩu, bằng Google/Facebook, mở lại phiên đã ghi nhớ, cấp và thu hồi token phiên; kiểu kết quả `AuthSession`; họ lỗi `AuthError` |
| [`src/services/hash.py`](../../src/services/hash.py) | 171 | Lớp `Hash`: băm và kiểm tra mật khẩu bằng scrypt; kèm ba hàm AES hiện không nơi nào dùng |
| [`src/services/session_watcher.py`](../../src/services/session_watcher.py) | 160 | Lớp `SessionWatcher`: luồng nền để phần mềm đang mở tự kiểm tra phiên của mình và ghi nhịp hoạt động; phiên bị thu hồi từ máy khác thì báo cho cửa sổ chính |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/services/auth_adapter.py`

**Vai trò.** Tệp định nghĩa lớp `DatabaseAuthAdapter`, kiểu kết quả `AuthSession` và họ lỗi `AuthError`. Nơi gọi chính là
màn hình đăng nhập `src/gui/login_gui.py`: `check_login()` gọi `password_login()`, `try_auto_login_from_session()` gọi
`restore()`, `_poll()` gọi `oauth_login()` khi Google trả thông tin về, và các chỗ bỏ kết quả gọi `revoke()`; ba hàm đầu
luôn chạy trong luồng nền "Authentication" do `_submit()` tạo, không chạy trên luồng giao diện. `src/main.py` tạo thêm
một adapter riêng chỉ để thu hồi token khi đăng xuất (`logout()`) và khi thoát (`_revoke_unremembered_session()`), đồng
thời giữ `AuthSession` của người đang dùng trong `self.current_auth` cho các trang đọc qua `AppContext.session`
(`src/core/context.py`). Tệp dựa vào `MyDatabase` (`src/services/database_service.py`, xem
[`12a_database_service.md`](12a_database_service.md)) cho mọi thao tác CSDL và vào `Hash.verify()`
(`src/services/hash.py`, nửa sau tài liệu này) để so mật khẩu; nó không tự viết SQL và không đụng tới giao diện.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, `REMEMBER_DAYS`, `SESSION_DAYS`, `LEGACY_DB_TIMEZONE` | 1–19 | Nạp thư viện; hạn của hai loại phiên; múi giờ dự phòng |
| `AuthError` và sáu lớp con | 21–54 | Các loại lỗi xác thực, mỗi lỗi mang một câu hiển thị được cho người dùng |
| `AuthSession`, `record()` | 57–85 | Kết quả đăng nhập (không sửa được sau khi tạo); dữ liệu để ghi phiên ra đĩa |
| `expiry_utc()`, `active()`, `role()` | 87–121 | Đổi hạn phiên về UTC; kiểm tra cờ "đang hoạt động"; kiểm tra quyền |
| `DatabaseAuthAdapter.__init__()`, `_db()` | 123–150 | Giữ đối tượng CSDL; bộ lọc lỗi dùng với `with` |
| `_rows()` | 152–170 | Lấy danh sách dòng từ dict kết quả của `MyDatabase` |
| `_restore()` | 172–197 | Hỏi CSDL để đổi một token thành `AuthSession` |
| `restore()` | 199–210 | Mở lại phiên đã ghi nhớ trên máy |
| `_remember()` | 212–255 | Cấp token phiên sau khi đã xác thực xong |
| `password_login()` | 257–303 | Đăng nhập bằng email và mật khẩu |
| `oauth_login()` | 305–416 | Đăng nhập bằng Google/Facebook |
| `_revoke()`, `revoke()` | 418–444 | Thu hồi token |

### Dòng 1–19 — Docstring, import và ba hằng số

```python
"""
Adapter xử lý các quá trình đăng nhập của người dùng
"""
# ◄ giữ mọi chú thích kiểu ở dạng chuỗi, không tính khi nạp tệp; nhờ vậy cách viết `str | None` chạy được cả trên Python cũ hơn 3.10
from __future__ import annotations
from contextlib import contextmanager    # ◄ biến một hàm có `yield` thành thứ dùng được sau chữ `with` (xem `_db()` ở dòng 133)
# ◄ `dataclass`: tự sinh `__init__`/`__repr__`/`__eq__` cho lớp chứa dữ liệu; `field`: chỉnh riêng một trường; `replace`: tạo bản sao có sửa vài trường
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone    # ◄ thời điểm, khoảng thời gian, múi giờ: dùng cho hạn của phiên
from services import app_notices    # ◄ các thông báo do phần mềm tự tạo; ở đây dùng `notify_new_account()` khi Google/Facebook vừa tạo tài khoản chờ duyệt
from services.database_service import MyDatabase    # ◄ lớp truy cập CSDL; trong tệp này chỉ dùng làm chú thích kiểu ở `__init__`
from services.hash import Hash    # ◄ `Hash.verify()` so mật khẩu người dùng gõ với mã băm lưu trong CSDL
from utils.device_info import describe_device    # ◄ dựng chuỗi "tên máy | người dùng Windows | hệ điều hành | ứng dụng" cho cột `DeviceInfo`

# Thời gian ghi nhớ đăng nhập (ngày)
REMEMBER_DAYS = 30    # ◄ hạn của phiên khi người dùng tích "Ghi nhớ đăng nhập"
# Không chọn "ghi nhớ" vẫn cấp một phiên NGẮN (chỉ giữ trong bộ nhớ, không ghi ra đĩa).
# Token này để các dịch vụ khác (ví dụ Chatbot) biết ai đang dùng app. Thoát app thì thu hồi.
SESSION_DAYS = 1    # ◄ hạn của phiên khi KHÔNG tích ghi nhớ
# Nếu DB lưu UTC naive: đổi thành timezone.utc. Tốt nhất API trả ISO 8601 có offset.
# ◄ múi giờ gán cho một thời điểm KHÔNG ghi múi giờ ("naive"); chỉ `expiry_utc()` ở dòng 103 dùng tới
LEGACY_DB_TIMEZONE = timezone(timedelta(hours=7)) # Múi giờ +7 của Vietnam
```

**Ba con số này đi đâu.**
- `REMEMBER_DAYS` còn được `src/gui/login_gui.py` import để ghi nhãn ô tích ("Ghi nhớ đăng nhập 30 ngày"), nên nhãn luôn
  khớp với hạn thật. Số này không tăng tùy ý được: `create_session_by_email()` trong `src/services/database_service.py`
  chỉ nhận số ngày từ 1 tới 30. Đặt 31 thì hàm đó ném `ValueError`, `_remember()` nuốt lỗi, và người dùng vẫn vào được
  nhưng lần nào cũng gặp cảnh báo "chưa thể ghi nhớ". Muốn hạn dài hơn phải nới cả giới hạn bên kia.
- `SESSION_DAYS`: phiên ngắn vẫn là một dòng thật trong bảng `AuthSessions`. Bình thường nó bị thu hồi lúc thoát phần mềm
  (`_revoke_unremembered_session()` trong `src/main.py`). Con số 1 ngày là lưới đỡ cho lúc phần mềm bị tắt ngang hoặc mất
  kết nối khi thoát: token tự chết sau tối đa một ngày.
- `LEGACY_DB_TIMEZONE`: xem "cái bẫy múi giờ" ở phần `expiry_utc()` bên dưới.

### Dòng 21–54 — `AuthError` và sáu loại lỗi cụ thể

```python
class AuthError(RuntimeError):    # ◄ lớp gốc: nơi gọi viết `except AuthError` là bắt được cả sáu loại bên dưới
    """
    Thông báo đã làm sạch, có thể hiển thị cho user.
    """

# ◄ sai email/mật khẩu, tài khoản không được phép vào, hoặc dữ liệu Google/Facebook gửi về không dùng được
class InvalidCredentials(AuthError):
    """
    email/mật khẩu sai hoặc tài khoản không được phép đăng nhập
    """

# ◄ phiên đã ghi nhớ không còn dùng được; màn hình đăng nhập gặp lỗi NÀY thì xóa tệp phiên trên máy
class InvalidSession(AuthError):
    """
    phiên hết hạn, bị thu hồi hoặc không hợp lệ.
    """

# ◄ "chưa biết được đúng sai": CSDL không trả lời hoặc trả dữ liệu lạ; tệp phiên trên máy được GIỮ để thử lại sau
class BackendUnavailable(AuthError):
    """
    DB không truy cập được hoặc kết quả backend sai định dạng.
    """

# ◄ đăng nhập Google/Facebook nhưng email đó đã thuộc một tài khoản nội bộ chưa liên kết
class AccountLinkRequired(AuthError):
    """
    Cần đăng nhập tài khoản nội bộ để liên kết provider.
    """

# ◄ đăng nhập Google/Facebook lần đầu: tài khoản vừa được tạo nhưng chưa dùng được
class AccountPendingApproval(AuthError):
    """
    Tài khoản mới đã tạo, đang chờ admin kích hoạt.
    """

# ◄ tài khoản đã liên kết nhưng đang bị khóa hoặc chưa được kích hoạt
class AccountInactive(AuthError):
    """
    Tài khoản hiện chưa được kích hoạt hoặc đã bị khóa.
    """
```

Một lớp chỉ có docstring là đủ hợp lệ, không cần `pass`. Cả bảy lớp không thêm hành vi gì; chúng là NHÃN để nơi gọi
phân loại lỗi.

**Lời hứa của `AuthError`.** Câu chữ trong mọi `AuthError` do tệp này viết sẵn, hoặc lấy từ các câu tiếng Việt viết sẵn
của `MyDatabase`. Nó không bao giờ chứa câu SQL, chuỗi kết nối, mật khẩu hay token. Nhờ lời hứa đó
`src/gui/login_gui.py` đưa thẳng `str(error)` vào hộp thoại và vào log.

**Màn hình đăng nhập phản ứng thế nào.** Luồng nền trong `_submit()` bắt `AuthError` rồi gửi nó về luồng giao diện;
`_poll()` hiện câu thông báo trong hộp cảnh báo "Đăng nhập". Hiện chỉ MỘT lớp được xử lý khác đi:

| Lỗi | `_poll()` làm thêm gì |
|---|---|
| `InvalidSession` | xóa tệp phiên đã ghi nhớ (`SessionStore.clear()`), để lần mở sau không thử lại token đã chết |
| mọi lớp còn lại | không làm gì thêm; tệp phiên (nếu có) được giữ nguyên |

Vì vậy chọn sai lớp khi `raise` có hậu quả thật. Ném `InvalidSession` khi chỉ mất mạng làm người dùng mất phiên ghi nhớ.
Ném `BackendUnavailable` khi phiên đã chết làm phần mềm thử lại mãi một token vô dụng (xem phần `_restore()`).

### Dòng 57–85 — `AuthSession`: kết quả của một lần đăng nhập

```python
# ◄ decorator: Python tự viết `__init__`, `__repr__`, `__eq__` từ danh sách trường bên dưới; `frozen=True` cấm gán lại trường sau khi tạo
@dataclass(frozen=True)
class AuthSession:
    """
    Lớp chứa kết quả đăng nhập
    Không cho phép người dùng sửa đổi thông tin của các trường khi đã khởi tạo nó với frozen
    """
    # ◄ với phiên có token, đây là email đúng như CSDL đang lưu (đọc lại ở `_restore()`), không phải chuỗi người dùng gõ
    email: str                                              # Email của tài khoản
    # ◄ giá trị cột `Privilege`; `login_success()` trong `src/main.py` dựa vào nó để ẩn/hiện các nút điều hướng
    permission: str                                         # Quyền do DB trả về
    # ◄ một trong ba chữ thường "local", "google", "facebook"
    provider: str = "local"                                 # Mặc định đăng nhập bằng mật khẩu; có thể là Google/Facebook
    # ◄ `field(...)` chỉnh riêng trường này: mặc định `None`, và `repr=False` loại nó khỏi chuỗi in ra của đối tượng
    token: str | None = field(default=None, repr=False)     # Token ghi nhớ; mặc định không có; ẩn khỏi repr()
    # ◄ thời điểm UTC có kèm múi giờ, lấy từ cột `ExpiresAt` của CSDL
    expires_at: datetime | None = None                      # Thời điểm hết hạn token
    # ◄ khác `None` thì `_complete_login()` (login_gui) hiện câu này trong một hộp cảnh báo, rồi vẫn cho vào phần mềm
    warning: str | None = None                              # Cảnh báo đi kèm dù đăng nhập thành công
    # ◄ `True`: token sinh ra trong chính lần gọi này; nếu kết quả bị bỏ (hết giờ, cửa sổ đã đóng) thì nơi gọi phải thu hồi nó
    newly_issued: bool = False                              # Đánh dấu token vừa được cấp trong thao tác này
    # ◄ `False`: token chỉ sống trong bộ nhớ và bị thu hồi khi thoát phần mềm
    remembered: bool = False                                # True = người dùng chọn ghi nhớ -> được lưu ra đĩa

    def record(self):
        """
        Hàm lấy dữ liệu để ghi một phiên ghi nhớ đăng nhập
        """
        if not self.token or not self.expires_at:    # ◄ phiên không có token (loại chỉ mang cảnh báo) thì không có gì để ghi nhớ
            raise ValueError("Không có remember-token hợp lệ")

        # ◄ đúng 5 khóa mà `SessionStore._validate()` (src/utils/secure_session_store.py) đòi hỏi; thừa hay thiếu một khóa là bị từ chối
        return {
            "version": 1,    # ◄ số phiên bản của định dạng tệp phiên; nơi đọc chỉ nhận số 1
            "email": self.email,
            "provider": self.provider,
            "session_token": self.token,    # ◄ token gốc; `SessionStore` mã hóa cả dict bằng DPAPI của Windows trước khi ghi ra đĩa
            "expires_at": self.expires_at.isoformat()    # ◄ chuỗi ISO 8601 có múi giờ, ví dụ "2026-10-09T08:00:00+00:00"
        }
```

**`@dataclass(frozen=True)` là gì.** `dataclass` là decorator của thư viện chuẩn: chỉ cần liệt kê các trường kèm kiểu,
Python sinh hàm khởi tạo nhận đúng các trường đó theo thứ tự (`AuthSession(email, permission, provider, token,
expires_at, ...)`). Thêm `frozen=True`, mọi lệnh gán kiểu `session.permission = "Admin"` ném `FrozenInstanceError`. Ở đây
có hai cái lợi. Đối tượng được tạo trong luồng nền rồi chuyển qua hàng đợi cho luồng giao diện; đã không sửa được thì hai
luồng không thể giẫm lên nhau. Và không đoạn mã nào lỡ tay nâng quyền của một phiên đang chạy. Cần "sửa" thì tạo bản sao
bằng `replace()` (dòng 210).

**`repr=False` che token ở đâu.** In đối tượng ra log hay màn hình cho kết quả dạng
`AuthSession(email='a@example.com', permission='User', provider='local', expires_at=..., warning=None,
newly_issued=False, remembered=False)`: không có `token`. Đây là lưới an toàn chống lộ token qua một dòng
`logger.info(session)` vô ý. Nó chỉ che lúc IN. Thuộc tính `session.token` vẫn đọc được bình thường, và `record()` vẫn
đưa token vào dict vì đó chính là việc của nó.

**Bốn dạng `AuthSession` gặp trong thực tế**

| Tình huống | `token` | `newly_issued` | `remembered` | `warning` |
|---|---|---|---|---|
| Đăng nhập, có tích ghi nhớ | có | `True` | `True` | `None` |
| Đăng nhập, không tích | có | `True` | `False` | `None` |
| Đăng nhập được nhưng không cấp được phiên | `None` | `False` | `False` | câu cảnh báo |
| Mở lại bằng phiên đã ghi nhớ (`restore()`) | có (token cũ) | `False` | `True` | `None` |

Ba nơi đọc các cờ này. `_complete_login()` trong `src/gui/login_gui.py` chỉ gọi `record()` và lưu ra đĩa khi
`remembered` đúng, có `token` và nơi lưu sẵn sàng. `_submit()` và `_poll()` cùng tệp thu hồi token của một kết quả bị bỏ
khi `newly_issued` đúng. `_revoke_unremembered_session()` trong `src/main.py` thu hồi token lúc thoát nếu `remembered`
sai. Trong lúc dùng phần mềm, trang Trò chuyện lấy `session.token` gửi cho máy chủ Chatbot
(`src/services/chatbot_client.py`).

### Dòng 87–121 — `expiry_utc()`, `active()`, `role()`: ba hàm kiểm tra dữ liệu CSDL trả về

```python
def expiry_utc(value):
    """
    Chuẩn hóa thời gian về UTC
    Ví dụ:
    `"2026-10-09T08:00:00Z"` được chuyển thành `"2026-10-09T08:00:00+00:00"`
    """
    if isinstance(value, str):    # ◄ nhánh cho nguồn trả hạn phiên dạng chữ (ví dụ một API); `MyDatabase` trả `datetime` nên không vào đây
        try:
            # ◄ đổi đuôi "Z" (nghĩa là UTC) thành "+00:00" để Python trước 3.11 cũng đọc được
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            # ◄ `from exc`: gắn lỗi gốc làm "nguyên nhân" của lỗi mới, để người gỡ lỗi lần ra
            raise BackendUnavailable("Dữ liệu hạn phiên không hợp lệ") from exc

    if not isinstance(value, datetime):    # ◄ `None`, số hay kiểu lạ: coi như máy chủ trả thiếu dữ liệu
        raise BackendUnavailable("Server chưa trả hạn phiên")

    # Nếu thiếu múi giờ thì giả định múi giờ đó là +7
    if value.tzinfo is None:    # ◄ thời điểm "naive": chỉ có ngày giờ, không nói thuộc múi giờ nào
        value = value.replace(tzinfo=LEGACY_DB_TIMEZONE)    # ◄ dán nhãn +7 lên, KHÔNG đổi con số ngày giờ

    return value.astimezone(timezone.utc)    # ◄ quy về UTC để so được với `datetime.now(timezone.utc)` ở dòng 190

def active(value):
    """
    Kiểm tra trạng thái tài khoản
    """
    # Không dùng truthiness: chuỗi "False" cũng là truthy.
    # ◄ chỉ nhận đúng `True` hoặc số nguyên 1; mọi thứ khác (kể cả "1", 1.0, 2) là "không hoạt động"
    return value is True or (type(value) is int and value == 1)

def role(value):
    """
    Kiểm tra quyền có giá trị
    """
    if not isinstance(value, str) or not value.strip():    # ◄ quyền phải là chuỗi có chữ; `None` hay chuỗi toàn dấu cách là dữ liệu hỏng
        raise BackendUnavailable("Server chưa trả quyền hợp lệ")
    return value    # ◄ trả lại nguyên giá trị (không cắt dấu cách) để nơi gọi dùng ngay trong biểu thức
```

**`expiry_utc()` nhận gì trong thực tế.** Nơi gọi duy nhất là `_restore()` (dòng 190), với cột `ExpiresAt`.
`get_user_by_session()` của `MyDatabase` đã đổi cột này thành `datetime` có múi giờ UTC trước khi trả về, nên hàm chỉ
đi qua dòng 106 và không đổi gì. Hai nhánh "chuỗi" và "thiếu múi giờ" để hàm vẫn đúng khi lớp CSDL bị thay bằng nguồn
khác (một API trả chuỗi ISO, một lớp giả trong bài test).

**Cái bẫy múi giờ của `LEGACY_DB_TIMEZONE`.** SQL Server của dự án ghi `ExpiresAt` bằng `SYSUTCDATETIME()`, tức giờ UTC,
và pyodbc trả nó về KHÔNG kèm múi giờ. Nếu một ngày giá trị "naive" đó lọt thẳng tới đây (chẳng hạn ai đó bỏ bước đổi
múi giờ trong `get_user_by_session()`), dòng 104 sẽ dán nhãn +7 lên một giờ vốn là UTC:

| CSDL lưu (UTC) | Dòng 102 hiểu là | Kết quả sau dòng 104 | Sai lệch |
|---|---|---|---|
| `08:00` | `08:00+07:00` | `01:00` UTC | hạn bị kéo SỚM 7 giờ |

Phiên 1 ngày khi đó chỉ sống 17 giờ. Chú thích gốc ở dòng 18 đã nói đúng cách chữa: CSDL lưu UTC không kèm múi giờ thì
hằng số phải là `timezone.utc`. Lỗi này chưa lộ ra chỉ vì `MyDatabase` đã đổi múi giờ trước.

**`active()` nghiêm ngặt có chủ ý.** pyodbc trả cột kiểu `BIT` thành `True`/`False` của Python (đã thử với pyodbc 5.2.0),
nên vế `value is True` là vế chạy thật. Hàm không viết `if value:` vì khi đó chuỗi `"False"`, chuỗi `"0"` hay số `2` đều
thành "đang hoạt động". `type(value) is int` (không phải `isinstance`) để chỉ nhận số nguyên thật.

### Dòng 123–150 — `DatabaseAuthAdapter`: khởi tạo và bộ lọc lỗi `_db()`

```python
class DatabaseAuthAdapter:
    """
    Lớp xác thực đăng nhập
    """
    # ◄ hai nơi tạo đối tượng (`LoginWindow` và `src/main.py`) chỉ truyền tham số đầu; chưa nơi nào truyền `verifier`
    def __init__(self, database_factory: MyDatabase | None = None, verifier=None):
        """
        Khởi tạo DB
        """
        self.database_factory = database_factory    # ◄ đối tượng `MyDatabase` dùng chung của phần mềm (xem ghi chú về cái tên "factory" bên dưới)
        self.verifier = verifier    # ◄ hàm so mật khẩu dùng thay `Hash.verify`; `None` = dùng `Hash.verify`

    @contextmanager    # ◄ decorator biến hàm có `yield` bên dưới thành "trình quản lý ngữ cảnh": thứ đứng sau chữ `with`
    def _db(self):
        """
        Tạo DB và chuẩn hóa lỗi
        """
        db = None
        try:
            # ◄ chỉ lấy lại đối tượng đã giữ từ `__init__`; ở đây KHÔNG mở kết nối nào
            db = self.database_factory  # Kết nối được tạo và sử dụng trong cùng worker.
            if db is None:
                # Thiếu dịch vụ CSDL là lỗi cấu hình: báo rõ thay vì âm thầm trả kết quả sai
                raise BackendUnavailable("Chưa cấu hình kết nối cơ sở dữ liệu cho xác thực.")
            yield db    # ◄ trao `db` cho biến sau chữ `as`, rồi DỪNG ở đây cho tới khi khối `with` của nơi gọi chạy xong
        except AuthError:    # ◄ lỗi do chính tệp này ném trong khối `with`: câu chữ đã an toàn, cho đi tiếp nguyên vẹn
            raise
        except Exception as exc:    # ◄ mọi lỗi khác: lỗi lập trình, dữ liệu sai kiểu, lỗi ném thẳng ra từ lớp CSDL
            # Không trả connection string/SQL/password ra UI/log.
            # ◄ thay bằng một câu chung; `from exc` vẫn gắn lỗi gốc vào thuộc tính `__cause__` cho người gỡ lỗi
            raise BackendUnavailable("Không thể kết nối hoặc xử lý xác thực. Vui lòng thử lại.") from exc
```

**Cách `with self._db() as db:` chạy.** `@contextmanager` cắt hàm `_db()` làm hai nửa tại chữ `yield`. Khi gặp `with`,
nửa trên chạy tới `yield db` và trao `db` cho nơi gọi. Thân khối `with` chạy. Nếu thân ném lỗi, lỗi đó được ném lại
đúng tại dòng `yield` (dòng 145), nên hai nhánh `except` ở dòng 146 và 148 bắt được lỗi phát sinh TRONG THÂN KHỐI `with`
của nơi gọi. Nói cách khác, `_db()` là một bộ lọc lỗi bọc quanh các hàm công khai của lớp:

| Lỗi phát sinh trong khối `with` | Ra khỏi `_db()` thành |
|---|---|
| Bất kỳ `AuthError` nào | chính nó, nguyên câu chữ |
| Lỗi nào khác (`ValueError`, `KeyError`, `TypeError`, `DatabaseError`...) | `BackendUnavailable("Không thể kết nối hoặc xử lý xác thực. Vui lòng thử lại.")` |

**"Lỗi nào khác" đến từ đâu.** Lỗi SQL hay mất kết nối KHÔNG đi đường này: `MyDatabase` tự bắt chúng và trả dict
`success=False`, rồi `_rows()` đổi dict đó thành `BackendUnavailable` kèm câu của `MyDatabase`. Thứ rơi vào dòng 148 là
các lỗi ném thẳng ra: `ValueError` từ các hàm kiểm tra đầu vào của `MyDatabase` (email sai dạng, token rỗng, `UserId`
lạ), lỗi bung 10 biến ở dòng 371 khi stored procedure trả khác số cột, `KeyError` khi bản ghi phiên thiếu khóa.

**Lưu ý khi gỡ lỗi.** Lỗi gốc được gắn vào `__cause__` nhưng hiện KHÔNG ai ghi nó ra: tệp này không có logger, còn
`src/gui/login_gui.py` chỉ ghi `str(error)`, tức đúng câu chung ở trên. Khi người dùng báo gặp câu "Không thể kết nối
hoặc xử lý xác thực", log không cho biết đó là lỗi lập trình hay lỗi dữ liệu. Cần lần ra thì thêm tạm một dòng ghi
`type(exc).__name__` ngay trước dòng 150 (đừng ghi `str(exc)` khi chưa chắc nó không chứa dữ liệu nhạy cảm).

**Về cái tên `database_factory` và chú thích ở dòng 141.** Tham số tên là "factory" (nhà máy) nhưng thứ được truyền vào
là chính đối tượng `MyDatabase` dùng chung: `LoginWindow` truyền `database_service`, `src/main.py` truyền
`self.database_service`. `_db()` không gọi nó như một hàm, không mở và không đóng kết nối. Việc mở và đóng kết nối do
từng hàm của `MyDatabase` tự làm, mỗi lần gọi một kết nối, ngay trong luồng đang gọi. Câu "Kết nối được tạo và sử dụng
trong cùng worker" vì vậy đúng về kết quả, nhưng không phải do dòng 141 làm.

**An toàn luồng.** Adapter chỉ giữ hai thuộc tính gán một lần trong `__init__` và không ghi gì thêm, nên nhiều luồng
dùng chung một adapter được: luồng "Authentication" (đăng nhập), "RevokeUnusedSession", "ExitRevoke" và tác vụ nền
"LogoutRevoke" (thu hồi). Việc giới hạn số kết nối chạy cùng lúc thuộc về `MyDatabase` (xem `src/utils/db_concurrency.py`
trong [`11b_sql_agent_va_phien_sql.md`](11b_sql_agent_va_phien_sql.md)).

### Dòng 152–170 — `_rows()`: đọc dict kết quả của `MyDatabase`

```python
    @staticmethod    # ◄ decorator: hàm không dùng tới `self`; vẫn gọi được qua đối tượng (`self._rows(...)`)
    def _rows(result):
        """
        Kiểm tra kết quả trả về và lấy dữ liệu từ trường "data"
        """
        # Chỉ chấp nhận phản hồi dictionary với success là đúng Boolean True.
        if result.get("success") is not True:    # ◄ `is not True`: số 1 hay chuỗi "ok" cũng bị coi là thất bại
            # ◄ lấy câu thông báo của `MyDatabase` làm câu hiển thị; thiếu thì dùng câu dự phòng
            raise BackendUnavailable(result.get("message", "Không thể lấy dữ liệu từ backend"))

        # Lấy dữ liệu từ DB
        data = result.get("data")    # ◄ danh sách các dòng, mỗi dòng là một bộ giá trị theo thứ tự cột
        if data is None:
            return []    # ◄ thành công mà không có `data`: coi như không có dòng nào

        # Chỉ chấp nhận dữ liệu là list hoặc tuple, không chấp nhận dict hoặc các kiểu khác.
        if not isinstance(data, (list, tuple)):
            raise BackendUnavailable("Kết quả xác thực sai định dạng")

        return data
```

`MyDatabase` trả mọi kết quả dưới dạng một dict chuẩn 7 khóa (`success`, `code`, `message`, `data`, `columns`,
`records`, `result_sets`; xem [`12a_database_service.md`](12a_database_service.md)). `_rows()` là cửa duy nhất mà tệp
này dùng để đọc dict đó, và nó chỉ nhìn ba khóa.

- `is not True` chặt hơn `not ...`. Với mã bảo mật, "không chắc là thành công" phải được xử lý như thất bại.
- Câu trong `message` được đưa thẳng cho người dùng. Điều đó an toàn vì các câu thất bại của `MyDatabase` đều là câu
  tiếng Việt viết sẵn (ví dụ "Không thể xử lý cơ sở dữ liệu."), không chứa văn bản lỗi của SQL Server.
- MỌI kết quả `success=False` đều thành `BackendUnavailable`, bất kể `code` là gì; hàm không đọc `code`. Đây là gốc của
  một hành vi ngoài ý muốn ở `_restore()`, nói ngay dưới đây.
- Nếu `result` không phải dict (ví dụ `None`), `result.get` ném `AttributeError` và `_db()` đổi nó thành câu chung.

### Dòng 172–197 — `_restore()`: đổi một token thành `AuthSession`

```python
    def _restore(self, db, token, provider):
        """
        Kiểm tra token với DB
        """
        # Lấy thông tin người dùng từ token
        # ◄ CSDL băm token rồi tìm phiên còn sống ứng với mã băm đó; `_rows()` ném `BackendUnavailable` nếu kết quả không thành công
        rows = self._rows(db.get_user_by_session(token))
        if not rows:    # ◄ thành công nhưng không có dòng nào: token không ứng với phiên còn sống nào
            raise InvalidSession("Phiên đã hết hạn hoặc bị thu hồi. Hãy đăng nhập lại.")

        if len(rows) != 1:    # ◄ một token chỉ được ứng với đúng một phiên; nhiều hơn là dữ liệu hỏng
            raise BackendUnavailable("Dữ liệu phiên không đúng cấu trúc")

        # User_Name, Email, IsActive, Privilege, Status, ExpiresAt.
        row = rows[0]    # ◄ một bộ giá trị đọc theo VỊ TRÍ cột: [1] Email, [2] IsActivate, [3] Privilege, [5] ExpiresAt
        if not active(row[2]):    # ◄ tài khoản đã bị khóa thì phiên cũ cũng vô hiệu
            raise InvalidSession("Tài khoản không còn được phép đăng nhập")

        # Kiểm tra tài khoản có bị khóa hay không
        # ◄ chú thích gốc phía trên đặt nhầm chỗ: hai dòng dưới kiểm tra HẠN của phiên (việc "bị khóa" đã xét ở dòng 185)
        expires = expiry_utc(row[5])
        if expires <= datetime.now(timezone.utc):    # ◄ so với đồng hồ của MÁY NÀY; đã tới hạn thì từ chối
            raise InvalidSession("Phiên đã hết hạn. Hãy đăng nhập lại.")

        if not isinstance(row[1], str) or not row[1]:    # ◄ không có email thì không biết phiên của ai
            raise BackendUnavailable("Server chưa trả danh tính hợp lệ")

        # ◄ email và quyền lấy từ CSDL tại thời điểm này; `newly_issued` và `remembered` để mặc định `False`, nơi gọi tự chỉnh
        return AuthSession(row[1], role(row[3]), provider, token, expires)
```

**`get_user_by_session(token)` làm gì.** Hàm này của `MyDatabase` băm token bằng SHA-256 rồi tìm trong bảng
`AuthSessions` (nối với `Users`) một dòng thỏa cả năm điều kiện: đúng mã băm, chưa bị thu hồi, chưa hết hạn theo đồng hồ
máy chủ SQL, tài khoản đang hoạt động, và `AuthVersion` ghi trong phiên bằng `AuthVersion` hiện tại của tài khoản. Điều
kiện cuối làm mọi phiên cũ chết ngay khi tài khoản đổi mật khẩu, đổi quyền, bị khóa hoặc bị "thu hồi mọi phiên". Dòng
trả về có 9 cột theo thứ tự `UserName, Email, IsActivate, Privilege, Status, ExpiresAt, UserId, AuthVersion, SessionId`;
chú thích gốc ở dòng 184 liệt kê 6 cột đầu với tên hơi khác.

**Kiểm tra hai lớp.** Dòng 186 và 191 lặp lại hai điều kiện mà câu SQL đã lọc. Đó là chủ ý: nếu sau này lớp CSDL bị thay
hoặc câu SQL bị nới, tệp này vẫn tự chặn được tài khoản bị khóa và phiên quá hạn.

**Dòng 191 dùng đồng hồ của máy trạm.** `ExpiresAt` do máy chủ SQL tính, còn `datetime.now()` là giờ của máy đang chạy
phần mềm. Nếu đồng hồ máy trạm chạy NHANH hơn máy chủ nhiều hơn thời gian sống còn lại của phiên, một phiên còn hạn
trong CSDL vẫn bị từ chối tại đây. Với phiên ngắn `SESSION_DAYS = 1`, một máy đặt ngày sớm hơn thực tế từ một ngày trở
lên sẽ luôn trượt bước xác nhận trong `_remember()`: người dùng vẫn vào được nhưng gặp cảnh báo "chưa tạo được phiên làm
việc" và trang Trò chuyện không dùng được. Gặp triệu chứng đó, hãy xem ngày giờ của máy trước.

**Điều cần biết: với `MyDatabase` hiện tại, nhánh `InvalidSession` ở dòng 178–179 không bao giờ chạy.** Khi không tìm
thấy phiên còn sống, `get_user_by_session()` không trả "thành công, 0 dòng". Nó trả `success=False`,
`code='INVALID_SESSION'`, kèm câu "Phiên không hợp lệ hoặc đã hết hạn.". `_rows()` thấy `success` không phải `True` nên
ném `BackendUnavailable` với câu đó ngay ở dòng 177, trước khi tới dòng 178. Hậu quả nằm ở màn hình đăng nhập:

| | Lỗi ném ra khi phiên đã chết | `_poll()` trong `login_gui.py` làm gì |
|---|---|---|
| Ý định của mã | `InvalidSession` | xóa tệp phiên trên máy |
| Thực tế hiện nay | `BackendUnavailable("Phiên không hợp lệ hoặc đã hết hạn.")` | coi như "tạm thời chưa hỏi được", GIỮ tệp phiên |

Vì tệp phiên không bị xóa, mỗi lần mở phần mềm sau đó `try_auto_login_from_session()` lại gửi đúng token đã chết, và
người dùng lại thấy hộp cảnh báo "Phiên không hợp lệ hoặc đã hết hạn.". Tình trạng chỉ hết khi họ đăng nhập lại thành
công (lúc đó `_complete_login()` ghi đè hoặc xóa tệp). Trường hợp dễ gặp nhất: phiên ghi nhớ đã quá 30 ngày, hoặc tài
khoản vừa đổi mật khẩu ở máy khác. Hướng chữa gọn nhất nằm ngay trong `_restore()`: đọc dict kết quả trước khi đưa cho
`_rows()`, thấy `code` là `INVALID_SESSION` thì ném `InvalidSession`. Bài test hiện có (`tests/test_chatbot_client.py`)
dùng một lớp CSDL giả luôn trả đúng một dòng hợp lệ, nên không bắt được chỗ lệch này.

### Dòng 199–210 — `restore()`: mở lại phiên đã ghi nhớ trên máy

```python
    def restore(self, record):
        """
        Đối chiếu thông tin session ở local và DB
        Token từ file đã giải mã và xác thực lại.
        """
        with self._db() as db:    # ◄ mọi lỗi phát sinh trong khối này đi qua bộ lọc `_db()`
            # ◄ `record` là dict đọc từ tệp phiên trên máy; chỉ token trong đó được dùng để hỏi CSDL
            session = self._restore(db, record["session_token"], record["provider"])
            # ◄ email ghi trong tệp phải đúng là email mà CSDL nói là chủ của token
            if session.email.casefold() != record["email"].casefold():
                raise InvalidSession("Danh tính phiên không khớp; hãy đăng nhập lại")

            # Phiên đọc từ file đã lưu = phiên ghi nhớ
            return replace(session, remembered=True)    # ◄ đối tượng không sửa được nên tạo bản sao, chỉ khác ở `remembered=True`
```

**Ai gọi, với dữ liệu gì.** Lúc cửa sổ đăng nhập mở, `try_auto_login_from_session()` trong `src/gui/login_gui.py` đọc tệp
phiên bằng `SessionStore.load()` (`src/utils/secure_session_store.py`). Tệp được giải mã bằng DPAPI và kiểm tra hình
dạng: đúng 5 khóa, `version` là 1, `provider` thuộc ba tên cho phép, `expires_at` là chuỗi ISO có múi giờ. Dict đó được
chuyển cho `restore()` trong luồng nền.

**Tệp trên máy chỉ là "vé"; CSDL mới là nơi quyết định.**
- `record["expires_at"]` không được dùng ở đây. Hạn thật là cột `ExpiresAt` trong CSDL; sửa ngày trong tệp không kéo dài
  được phiên.
- Quyền (`permission`) được đọc lại từ CSDL ở mỗi lần mở, không lấy từ tệp.
- Mở lại phiên KHÔNG gia hạn phiên: `get_user_by_session()` chỉ đọc. Sau đúng `REMEMBER_DAYS` ngày kể từ lần đăng nhập,
  người dùng phải đăng nhập lại, dù ngày nào cũng mở phần mềm.

**Vì sao so email (dòng 206).** Trước khi gọi hàm này, màn hình đăng nhập đã điền `record["email"]` vào ô email. Phép so
bảo đảm tài khoản hiện trên màn hình đúng là tài khoản mà token mở ra. `casefold()` là bản mạnh hơn của `lower()`, dành
cho việc so chuỗi không phân biệt hoa thường (ví dụ chữ `ß` của tiếng Đức thành `ss`).

**Hai cờ sau khi mở lại.** `remembered=True` khiến `_complete_login()` ghi lại tệp phiên (vẫn token đó) và khiến
`src/main.py` không thu hồi token lúc thoát. `newly_issued` vẫn là `False`: nếu kết quả tới muộn và bị bỏ, token này
KHÔNG bị thu hồi. Như vậy là đúng, vì đây là phiên dài hạn của người dùng chứ không phải một token vừa sinh ra rồi bị bỏ
rơi.

### Dòng 212–231 — `_remember()`: chọn hạn dùng và xin CSDL cấp phiên

```python
    def _remember(self, db, session, remember, expected_auth_version = 1):
        """
        Cấp token phiên đăng nhập (luôn cấp, kể cả khi không chọn ghi nhớ):
        - remember=True : hạn REMEMBER_DAYS ngày, màn hình đăng nhập lưu token (mã hóa) ra đĩa.
        - remember=False: hạn SESSION_DAYS ngày, token chỉ nằm trong bộ nhớ, thoát app thì thu hồi.
        Token dùng để các dịch vụ khác (Chatbot) xác định người dùng: gửi kèm header
        "Authorization: Bearer <token>", dịch vụ tra mã băm token trong bảng AuthSessions.
        """
        remember = bool(remember)    # ◄ ép về đúng `True`/`False`, vì giá trị này còn được ghi vào cờ `remembered` của kết quả
        days = REMEMBER_DAYS if remember else SESSION_DAYS    # ◄ 30 ngày nếu ghi nhớ, 1 ngày nếu không
        kind = "Remember" if remember else "Session"    # ◄ chữ đưa vào nhãn thiết bị, để phân biệt hai loại phiên khi xem trong CSDL

        # Tạo token
        token = None    # ◄ đặt trước khối `try` để nhánh `except` biết đã có token nào được sinh ra hay chưa
        try:
            # Tạo thông tin lưu trữ trên DB. Mô tả thiết bị (tên máy, người dùng Windows, hệ điều hành) để
            # quản trị viên biết tài khoản đang đăng nhập ở máy nào (trang chủ, bảng "Phiên đăng nhập").
            # ◄ `MyDatabase` sinh token ngẫu nhiên, kiểm tra tài khoản rồi ghi MÃ BĂM của token vào bảng `AuthSessions`;
            # ◄ `device_info` ghi vào cột `DeviceInfo`: tên máy, người dùng Windows, hệ điều hành, rồi tên ứng dụng kèm
            # ◄ "(local, Remember)", "(google, Session)"...; máy chủ CSDL tự nối thêm địa chỉ IP của kết nối
            result = db.create_session_by_email(email=session.email, days=days,
                                                device_info=describe_device(session.provider, kind),
                                                expected_auth_version=expected_auth_version)
```

**Đầu vào của hàm.** Khi chạy tới đây, việc xác thực ĐÃ xong. `session` là một `AuthSession` tạm, chưa có token, do
`password_login()` hoặc `oauth_login()` dựng sau khi kiểm tra mật khẩu hoặc danh tính Google. `expected_auth_version` là
giá trị `AuthVersion` mà nơi gọi đọc được lúc xác thực. Cả hai nơi gọi đều truyền giá trị thật; đừng dựa vào giá trị
mặc định 1 (đó chỉ là `AuthVersion` của một tài khoản vừa tạo).

**`create_session_by_email()` làm gì** (chi tiết trong [`12a_database_service.md`](12a_database_service.md)). Hàm sinh
token bằng `secrets.token_urlsafe(32)` (43 ký tự ngẫu nhiên), mở một giao dịch, khóa dòng tài khoản, rồi kiểm tra hai
điều: tài khoản đang hoạt động, và `AuthVersion` hiện tại bằng `expected_auth_version`. Đạt thì nó ghi một dòng vào
`AuthSessions` gồm mã băm SHA-256 của token (CSDL không bao giờ giữ token gốc) và hạn dùng tính theo đồng hồ máy chủ SQL.
Không đạt thì nó trả mã `AUTH_CHANGED` và không ghi gì.

**Mô tả thiết bị.** `describe_device()` (`src/utils/device_info.py`, xem [`03_utils.md`](03_utils.md)) trả về một chuỗi
dạng `KETOAN-01 | CONGTY\binh.tt | Windows 11 | DucQuan (local, Remember)`. Quản trị viên đọc chuỗi này ở bảng "Phiên
đăng nhập" của trang chủ để biết một tài khoản đang đăng nhập ở máy nào. Phiên do bản phần mềm cũ tạo chỉ có phần cuối
(`Quan Desktop (local, Remember)`); bảng hiện "(không rõ)" ở cột máy tính cho các phiên đó.

**Vì sao cần `expected_auth_version`.** Giữa lúc "mật khẩu đúng" và lúc "cấp phiên" có một khoảng hở vài phần nghìn
giây. Nếu đúng lúc đó quản trị viên khóa tài khoản, đổi mật khẩu hay bấm "thu hồi mọi phiên", `AuthVersion` tăng lên và
CSDL từ chối cấp phiên dựa trên lần xác thực đã cũ.

### Dòng 233–255 — `_remember()`: kiểm tra token, hỏi lại CSDL, và lối ra khi thất bại

```python
            # Nếu không được thì báo lỗi
            if not isinstance(result, dict) or result.get("success") is not True:    # ◄ chỉ đi tiếp khi `success` đúng là `True`
                raise BackendUnavailable("Không thể tạo phiên đăng nhập")

            # Lấy dữ liệu token vừa tạo
            token = result.get("token")    # ◄ token gốc; đây là lần DUY NHẤT nó rời khỏi lớp CSDL
            # ◄ cùng giới hạn 8192 ký tự với nơi băm token (`MyDatabase`) và nơi lưu tệp phiên (`SessionStore`)
            if not isinstance(token, str) or not token or len(token) > 8192:
                raise BackendUnavailable("Token trả về không hợp lệ")

            # Xác nhận phiên vừa cấp, quyền/danh tính và hạn từ DB
            # ◄ dùng ngay token mới để hỏi lại CSDL, đi đúng con đường của một lần mở lại phiên
            confirmed = self._restore(db, token, session.provider)
            # ◄ phiên vừa cấp phải thuộc đúng tài khoản vừa xác thực
            if confirmed.email.casefold() != session.email.casefold(): # So sánh không phân biệt hoa vs thường
                raise InvalidSession("Phiên mới không khớp tài khoản")

            # ◄ kết quả chính thức: email, quyền và hạn lấy từ bước xác nhận (tức từ CSDL), kèm token và hai cờ
            return AuthSession(confirmed.email, confirmed.permission, session.provider,
                               token, confirmed.expires_at, newly_issued=True, remembered=remember)
        except Exception: # pylint: disable=broad-except    # ◄ BẤT KỲ lỗi nào ở trên, kể cả các `AuthError` vừa ném, đều dừng tại đây
            if token:    # ◄ token đã sinh ra nhưng bước sau hỏng: thu hồi ngay để CSDL không còn một token dùng được mà không ai giữ
                self._revoke(db, token)
            # ◄ câu mở đầu khác nhau tùy người dùng có tích ghi nhớ hay không
            warning = ("Đăng nhập thành công nhưng chưa thể ghi nhớ. Lần sau cần nhập lại mật khẩu. "
                       if remember else "Đăng nhập thành công nhưng chưa tạo được phiên làm việc. ")
            # ◄ vẫn trả một `AuthSession`: không token, không hạn, chỉ có danh tính, quyền và câu cảnh báo
            return AuthSession(session.email, session.permission, session.provider,
                warning=warning + "Trang Trò chuyện sẽ không dùng được cho tới lần đăng nhập sau.")
```

**Hàm này không bao giờ làm hỏng một lần đăng nhập đã thành công.** Người dùng đã chứng minh được danh tính trước khi
vào đây. Vì thế khi việc cấp token trục trặc, hàm không ném lỗi mà trả một `AuthSession` không có token, kèm `warning`.
`_complete_login()` hiện câu cảnh báo trong hộp "Ghi nhớ đăng nhập" rồi vẫn mở phần mềm. Người dùng mất hai thứ: trang
Trò chuyện (cần token để nói chuyện với máy chủ Chatbot) và việc ghi nhớ đăng nhập.

**Những nguyên nhân rơi vào nhánh `except`:**
- CSDL trả `AUTH_CHANGED` (tài khoản vừa bị khóa, đổi mật khẩu, bị thu hồi mọi phiên), báo lỗi, hoặc hết thời gian chờ
  lượt kết nối.
- `REMEMBER_DAYS` hay `SESSION_DAYS` nằm ngoài khoảng 1–30, hoặc `expected_auth_version` không phải số nguyên dương:
  `create_session_by_email()` ném `ValueError`.
- Tài khoản SQL mà phần mềm dùng thiếu quyền trên bảng `AuthSessions`.
- Bước xác nhận ở dòng 243 thất bại, ví dụ vì đồng hồ máy trạm chạy quá nhanh (xem phần `_restore()`).

**Vì sao hỏi lại CSDL ngay sau khi cấp (dòng 243).** `create_session_by_email()` có trả kèm hạn dùng, nhưng hàm cố ý
không dùng kết quả đó mà đi lại đúng con đường của một lần mở lại phiên. Nhờ vậy token chỉ được trao cho giao diện khi
chắc chắn nó dùng được, và `email`, `permission`, `expires_at` của phiên luôn là giá trị CSDL đang giữ. Một hệ quả nhỏ:
người dùng gõ `An@Example.com` thì phiên mang email đúng kiểu chữ CSDL lưu, ví dụ `an@example.com`.

**Điểm cần cân nhắc: hàm "mở khi lỗi".** Vì `AUTH_CHANGED` cũng đi vào nhánh `except`, một lần đăng nhập trùng đúng lúc
tài khoản bị khóa vẫn vào được phần mềm (không có token). Khoảng hở chỉ vài phần nghìn giây và lần đăng nhập kế tiếp sẽ
bị chặn, nên rủi ro thấp. Muốn chặt hơn thì tách riêng trường hợp `result.get("code") == "AUTH_CHANGED"` và ném
`InvalidCredentials`; nhớ thêm nhánh `except InvalidCredentials: raise` phía trên dòng 249, nếu không lỗi đó lại bị
`except Exception` nuốt.

### Dòng 257–283 — `password_login()`: đọc tài khoản theo email

```python
    def password_login(self, email, password, remember):
        """
        Kiểm tra email và mật khẩu
        """
        with self._db() as db:
            # ◄ đọc mã băm, salt, cờ hoạt động, quyền, mã tài khoản và `AuthVersion` theo email; CSDL không tự so mật khẩu
            rows = self._rows(db.get_password_salt_password_privilege_user(email=email))

            if not rows:    # ◄ không có tài khoản nào mang email này
                # ◄ cố ý dùng đúng câu của trường hợp sai mật khẩu (dòng 292), để người thử không biết email có tồn tại hay không
                raise InvalidCredentials("Email hoặc mật khẩu không đúng, hoặc tài khoản chưa được phép đăng nhập")

            # Cột: PasswordHash, PasswordSalt, IsActivate, ActivatedAt, Privilege, UserId, AuthVersion
            if len(rows) != 1 or len(rows[0]) < 7:    # ◄ phải đúng một tài khoản và đủ 7 cột, vì bên dưới đọc theo vị trí tới `row[6]`
                raise BackendUnavailable("Dữ liệu tài khoản không đúng cấu trúc")

            # Lấy dữ liệu và xác thực mật khẩu
            row = rows[0]
            stored_hash = row[0]    # ◄ mã băm scrypt của mật khẩu (128 ký tự hex)
            stored_salt = row[1]    # ◄ salt đã dùng khi băm (32 ký tự hex)
            stored_user_id = row[5]    # ◄ mã tài khoản, dùng để ghi nhận lần đăng nhập
            stored_auth_version = row[6]    # ◄ "số phiên bản xác thực" của tài khoản tại thời điểm đọc

            # Khi đăng nhập bằng google/facebook thì 2 trường này Null
            if stored_hash is None or stored_salt is None:    # ◄ tài khoản tạo qua Google/Facebook chưa từng có mật khẩu
                raise InvalidCredentials(
                    "Email hoặc mật khẩu không đúng, "
                    "hoặc tài khoản chưa hỗ trợ đăng nhập bằng mật khẩu."
                )
```

**Trước khi tới đây.** `check_login()` trong `src/gui/login_gui.py` đã kiểm tra tại chỗ: email đúng dạng, mật khẩu không
rỗng và không quá 1024 ký tự. Sau đó nó gọi hàm này trong luồng nền, vì bên trong có nhiều lượt hỏi CSDL và một phép
băm scrypt chậm có chủ ý.

**`get_password_salt_password_privilege_user()` trả gì.** Hàm gọi stored procedure `usp_User_GetLocalCredentials` để
lấy mã băm, salt, cờ hoạt động và `AuthVersion` theo email (không phân biệt hoa thường), rồi gọi `get_user()` để lấy
thêm `ActivatedAt` và `Privilege`. Kết quả là đúng một dòng 7 cột, theo thứ tự ghi ở chú thích dòng 267. Email chưa đăng
ký thì kết quả là "thành công, 0 dòng" và hàm rơi vào dòng 264.

**Ba câu trả lời và điều chúng tiết lộ.**

| Trường hợp | Câu người dùng thấy |
|---|---|
| Email chưa đăng ký (dòng 262) | "Email hoặc mật khẩu không đúng, hoặc tài khoản chưa được phép đăng nhập" |
| Sai mật khẩu, hoặc tài khoản bị khóa (dòng 290) | đúng câu trên |
| Tài khoản không có mật khẩu (dòng 277–280) | "Email hoặc mật khẩu không đúng, hoặc tài khoản chưa hỗ trợ đăng nhập bằng mật khẩu." |

Hai dòng đầu dùng chung một câu để người thử không dò được email nào có tài khoản. Dòng thứ ba dùng câu khác. Nó tiện
cho người dùng thật (họ hiểu là phải bấm nút Google), nhưng cũng cho người ngoài biết email đó CÓ một tài khoản tạo qua
Google/Facebook. Đó là cái giá của một câu thông báo dễ hiểu hơn; muốn kín hoàn toàn thì dùng chung một câu cho cả ba.

### Dòng 285–303 — `password_login()`: so mật khẩu, ghi nhận, cấp phiên

```python
            # Nếu truyền vào phương thức xác thực thì sử dụng nó, còn không thì mặc định sử dụng Hash
            verifier = self.verifier
            if verifier is None:
                verifier = Hash.verify    # ◄ trường hợp thực tế hiện nay: so bằng scrypt trong `src/services/hash.py`

            # ◄ băm mật khẩu vừa gõ với salt đã lưu rồi so với mã băm đã lưu; trả `True`/`False`, không ném lỗi
            valid = verifier(stored_salt=stored_salt, stored_hashed_password=stored_hash, input_password=password)

            if not valid or not active(row[2]):    # ◄ sai mật khẩu HOẶC tài khoản bị khóa/chưa kích hoạt: cùng một câu trả lời
                raise InvalidCredentials("Email hoặc mật khẩu không đúng, hoặc tài khoản chưa được phép đăng nhập")

            session = AuthSession(email, role(row[4]))    # ◄ phiên TẠM chưa có token: email người dùng gõ và quyền đọc từ CSDL
            # Cập nhật thời điểm đăng nhập gần nhất. Phải truyền AuthVersion vừa xác thực
            try:
                db.record_local_login(stored_user_id, stored_auth_version)    # ◄ ghi `LastLoginAt`; giá trị trả về KHÔNG được xem tới
            except Exception:  # pylint: disable=broad-except    # ◄ ghi nhận thất bại cũng không được làm hỏng lần đăng nhập
                pass

            # Tiếp bước xử lý có ghi nhớ thông tin đăng nhập hay không
            # ◄ cấp token; truyền đúng `AuthVersion` đã đọc cùng lúc với mã băm, để CSDL phát hiện tài khoản vừa thay đổi
            return self._remember(db, session, remember, expected_auth_version=stored_auth_version)
```

**Cách gọi bộ so mật khẩu.** Hàm gọi `verifier` bằng TÊN tham số. Ai truyền `verifier` riêng vào `__init__` (cho bài
test, hay để đổi thuật toán băm) phải nhận đúng ba tên `stored_salt`, `stored_hashed_password`, `input_password` và trả
giá trị đúng/sai. `Hash.verify()` không bao giờ ném lỗi: salt hỏng, mã băm hỏng hay mật khẩu có ký tự lạ đều cho `False`,
tức người dùng thấy "sai mật khẩu".

**Thứ tự ở dòng 292.** Mật khẩu được so trước, cờ hoạt động xét sau, và cả hai dẫn tới cùng một câu. Một tài khoản bị
khóa nhận cùng câu trả lời dù mật khẩu gõ đúng hay sai, nên việc khóa tài khoản không biến thành công cụ dò mật khẩu.

**`record_local_login()` là việc "làm được thì tốt".** Hàm gọi `usp_User_RecordLocalLogin` để ghi `LastLoginAt`.
Procedure này tự kiểm tra lại "còn hoạt động" và "`AuthVersion` chưa đổi". Nhưng khi nó từ chối, `MyDatabase` chỉ trả
một dict `success=False`, mà dòng 298 không đọc giá trị trả về; khối `try/except: pass` còn bỏ qua cả ngoại lệ. Vì vậy
cột `LastLoginAt` có thể không được cập nhật mà không ai hay, và chốt chặn thật sự cho tình huống "tài khoản vừa thay
đổi" nằm ở `create_session_by_email()` bên trong `_remember()`.

### Dòng 305–329 — `oauth_login()`: nhận dữ liệu từ Google/Facebook

```python
    def oauth_login(self, provider, info, remember):
        """
        Luồng chung cho đăng nhập bằng Google/Facebook:

        1. Đã liên kết với tài khoản nội bộ + active: đăng nhập.
        2. Chưa mapping + email nội bộ đã tồn tại: yêu cầu liên kết.
        3. Chưa mapping + email chưa tồn tại: tạo User chưa kích hoạt rồi thông báo chờ duyệt.

        info phải đến từ service xác minh provider đáng tin cậy.
        """

        # ---------- Kiểm tra dữ liệu provider ----------
        if provider not in {"google", "facebook"}:    # ◄ chỉ nhận đúng hai tên viết thường này
            raise InvalidCredentials("Provider không hỗ trợ")

        if not isinstance(info, dict):    # ◄ `info`: dict thông tin tài khoản mà dịch vụ OAuth vừa lấy từ nhà cung cấp
            raise InvalidCredentials("Nhà cung cấp trả dữ liệu không hợp lệ")

        # Google trả về sub, Facebook trả về id
        identifier_key = "sub" if provider == "google" else "id"    # ◄ tên trường chứa mã định danh tài khoản ở mỗi nhà cung cấp

        # Thông tin xác thực từ nhà cung cấp
        identifier = info.get(identifier_key)    # ◄ mã định danh cố định của tài khoản bên nhà cung cấp: "chìa khóa" để nhận ra người dùng
        email = info.get("email")    # ◄ email của tài khoản bên nhà cung cấp
        display_name = info.get("name")    # ◄ tên hiển thị; chỉ dùng khi phải tạo tài khoản mới
```

**`info` đi từ đâu tới.** Người dùng bấm nút Google, `_start_oauth()` trong `src/gui/login_gui.py` chạy
`GoogleAuthService` (`src/auth/google_auth.py`, xem [`15b_tac_vu_va_oauth.md`](15b_tac_vu_va_oauth.md)): mở trình duyệt,
nhận mã truy cập, rồi gọi địa chỉ `userinfo` của Google để lấy một dict JSON có `sub`, `email`, `email_verified`,
`name`... Dict đó về hàng đợi của cửa sổ đăng nhập dưới tên sự kiện "oauth_info"; `_poll()` nhận và gọi `oauth_login()`
trong luồng nền.

**Câu cuối của docstring là một điều kiện an toàn.** Hàm này TIN `info`. Nó không có cách nào tự kiểm chứng `sub` và
`email` có đúng do Google cấp hay không. Sự bảo đảm nằm ở nơi gọi: `info` phải là thứ `GoogleAuthService` vừa tải qua
HTTPS từ chính Google. Đừng bao giờ gọi `oauth_login()` với một dict lấy từ tệp, từ ô nhập hay từ nguồn nào người dùng
sửa được: ai dựng được `info` thì đăng nhập được bằng tài khoản của người khác.

**Vì sao nhận ra người dùng bằng `sub` chứ không bằng email.** Email của một tài khoản Google có thể đổi; `sub` thì cố
định và không cấp lại cho người khác. CSDL lưu cặp (nhà cung cấp, mã định danh) trong bảng `UserExternalLogin` và tìm tài
khoản theo cặp đó.

**Nhánh Facebook.** Mã ở đây đã sẵn cho Facebook (trường `id`), nhưng giao diện chưa đi tới được: `_start_oauth()` báo
"Đăng nhập Facebook hiện tại chưa thể cấu hình đăng nhập", trừ khi nơi tạo cửa sổ truyền `oauth_factories`, và
`src/main.py` không truyền.

### Dòng 331–348 — `oauth_login()`: kiểm tra mã định danh, email và tên

```python
        # ◄ mã định danh phải là chuỗi có nội dung, dài tối đa 255 ký tự; KHÔNG cắt dấu cách vì đây là mã do nhà cung cấp cấp, phải giữ nguyên từng ký tự
        if (not isinstance(identifier, str) or not identifier.strip() or len(identifier) > 255):
            raise InvalidCredentials("Nhà cung cấp chưa trả định danh hợp lệ")

        if (not isinstance(email, str) or not email.strip() or len(email) > 320):    # ◄ bắt buộc có email, dài tối đa 320 ký tự
            raise InvalidCredentials(
                "Không nhận được email từ nhà cung cấp. "
                "Hãy sử dụng phương thức đăng nhập khác "
                "hoặc liên hệ quản trị viên."
            )

        email = email.strip()    # ◄ bỏ dấu cách thừa hai đầu trước khi gửi xuống CSDL
        # ◄ Google phải khẳng định, bằng đúng giá trị `True`, rằng chủ tài khoản thật sự sở hữu email này
        if provider == "google" and info.get("email_verified") is not True:
            raise InvalidCredentials("Google chưa xác nhận email này")

        if not isinstance(display_name, str) or not display_name.strip():    # ◄ không có tên thì dùng một tên tạm
            display_name = "Người dùng mới"

        display_name = display_name.strip()[:200]    # ◄ cắt còn 200 ký tự cho vừa cột tên trong CSDL
```

**Vì sao `email_verified` quan trọng.** Email quyết định hai việc ở bước sau: có báo "email này đã có tài khoản nội bộ"
hay không, và tài khoản mới (nếu phải tạo) mang email gì. Nếu chấp nhận một email mà Google chưa xác nhận, ai đó có thể
lập tài khoản Google khai email của người khác rồi chiếm chỗ email đó trong phần mềm. Dòng 342 chỉ nhận giá trị `True`
thật (JSON `true` của Google thành `True` của Python); thiếu trường, `False` hay chuỗi `"true"` đều bị từ chối. Phép
kiểm tra này chỉ áp dụng cho Google. Với Facebook, mã không có phép kiểm tra tương đương; cần cân nhắc điều đó khi bật
đăng nhập Facebook.

**Ba con số 255, 320, 200** khớp với giới hạn mà `resolve_or_register_external_user()` của `MyDatabase` kiểm tra lại
(mã định danh 255, email 320, tên hiển thị 200). Kiểm tra sớm ở đây để người dùng nhận một câu dễ hiểu thay vì câu chung
của `_db()`.

### Dòng 350–371 — `oauth_login()`: để CSDL quyết định

```python
        # ---------- Database quyết định trạng thái ----------
        # gọi procedure xử lý
        with self._db() as db:
            # ◄ một lời gọi stored procedure `usp_User_LoginExternal`: tìm liên kết, tạo tài khoản mới nếu cần, trả về một mã kết quả
            result = db.resolve_or_register_external_user(
                provider=provider,
                provider_user_id=identifier,
                provider_email=email,
                display_name=display_name
            )

            rows = self._rows(result)    # ◄ lỗi CSDL (kể cả hết thời gian chờ khóa) thành `BackendUnavailable` tại đây
            if len(rows) > 1:    # ◄ chỉ xảy ra khi CSDL còn bản cũ của procedure
                # Tài khoản liên kết nhiều nhà cung cấp (ví dụ cả Google lẫn Facebook): bản cũ của procedure
                # usp_User_LoginExternal trả mỗi liên kết một dòng. Chỉ giữ dòng của đúng liên kết đang đăng nhập.
                rows = [row for row in rows    # ◄ giữ các dòng nói về đúng liên kết đang đăng nhập
                        # ◄ đủ 10 cột; `row[7]` là cột `Provider`, so không phân biệt hoa thường
                        if len(row) == 10 and isinstance(row[7], str) and row[7].casefold() == provider
                        # ◄ `row[8]` là `ProviderUserId`, so từng ký tự; `[:1]` lấy nhiều nhất một dòng
                        and row[8] == identifier][:1]
            if len(rows) != 1:    # ◄ procedure được thiết kế để trả đúng MỘT dòng; lọc xong không còn dòng nào cũng bị từ chối ở đây
                raise BackendUnavailable("Database trả kết quả đăng nhập không đúng cấu trúc")

            # Lấy kết quả trả về
            # ◄ bung dòng kết quả ra đúng 10 biến theo thứ tự cột; biến bắt đầu bằng `_` là cột không dùng tới
            result_code, _user_id, _user_name, internal_email, _internal_full_name, permission, is_active, stored_provider, stored_identifier, stored_auth_version = rows[0]
```

**Mọi quyết định nằm trong một stored procedure.** `usp_User_LoginExternal`
(`docs/database/13_proc_user_login_external.sql`) chạy trong một giao dịch, dưới cùng khóa ứng dụng với các procedure
quản lý tài khoản khác, nên hai lần đăng nhập Google cùng lúc không tạo ra hai tài khoản trùng. Nó trả một trong bốn mã:

| `result_code` | Khi nào | CSDL đã làm gì | Hàm này làm gì |
|---|---|---|---|
| `LOGIN_ALLOWED` | Cặp (nhà cung cấp, mã định danh) đã liên kết với một tài khoản đang hoạt động | Cập nhật email phía nhà cung cấp và `LastLoginAt` | Kiểm tra chéo rồi cấp phiên |
| `ACCOUNT_INACTIVE` | Đã liên kết, nhưng tài khoản đang bị khóa hoặc chưa kích hoạt | Không đổi gì | Ném `AccountInactive` |
| `LINK_REQUIRED` | Chưa liên kết, và email trùng với một tài khoản đã có | Không đổi gì, KHÔNG tự liên kết | Ném `AccountLinkRequired` |
| `CREATED_PENDING` | Chưa liên kết, email chưa có | Tạo tài khoản mới: quyền `User`, chưa kích hoạt, không mật khẩu, kèm hồ sơ và liên kết | Ném `AccountPendingApproval` |

**Vì sao không tự liên kết theo email (`LINK_REQUIRED`).** Nếu cứ trùng email là gộp, ai kiểm soát được một tài khoản
Google mang email đó sẽ chiếm được tài khoản nội bộ cùng email, kể cả tài khoản quyền Admin. Việc liên kết phải do chính
chủ làm sau khi đã đăng nhập bằng mật khẩu (trang quản lý tài khoản `src/gui/home_window.py` gọi
`link_google_account()`).

**Dòng 371 phụ thuộc chặt vào procedure.** Câu `SELECT` cuối của procedure trả `result_code` cộng 9 cột chi tiết:
`UserId, UserName, Email, FullName, Privilege, IsActivate, Provider, ProviderUserId, AuthVersion`. Với `LINK_REQUIRED`
và `ACCOUNT_INACTIVE`, 9 cột chi tiết là `NULL` (`None` trong Python), nhưng vẫn đủ 10 cột nên phép bung không lỗi. Nếu
ai thêm hay bớt một cột trong procedure, dòng 371 ném `ValueError` và người dùng chỉ thấy câu chung "Không thể kết nối
hoặc xử lý xác thực" của `_db()`.

**Một tài khoản liên kết cả Google lẫn Facebook.** Bản cũ của procedure ghép mọi liên kết của tài khoản vào kết quả, nên
trả MỖI liên kết một dòng. Tài khoản có hai liên kết cho 2 dòng, và người đó không đăng nhập được bằng cả Google lẫn
Facebook ("Database trả kết quả đăng nhập không đúng cấu trúc"). Script `13_proc_user_login_external.sql` hiện nay đã lọc
theo `@Provider` và `@ProviderUserId` nên chỉ trả một dòng. Đoạn lọc ở dòng 361–366 dành cho máy chủ chưa chạy lại script
đó: phần mềm bản mới vẫn đăng nhập được mà không phải đợi cập nhật CSDL. Đoạn lọc không nới lỏng an toàn: nó chỉ giữ dòng
khớp đúng nhà cung cấp và mã định danh vừa xác thực, và bước kiểm tra chéo ở dòng 397–403 vẫn chạy.

### Dòng 373–394 — `oauth_login()`: ba mã kết quả không cho vào

```python
            # internal_name hiện chưa dùng để cấp quyền.
            # Có thể dùng hiển thị nếu AuthSession được mở rộng sau này.
            if result_code == "LINK_REQUIRED":    # ◄ email đã thuộc một tài khoản nội bộ chưa liên kết
                raise AccountLinkRequired(
                    "Email này đã có tài khoản nội bộ nhưng chưa liên kết với Google/Facebook. "
                    "Hãy đăng nhập bằng tài khoản nội bộ, sau đó chọn Liên kết tài khoản."
                )

            if result_code == "CREATED_PENDING":    # ◄ lần đầu người này đăng nhập: CSDL vừa tạo tài khoản ở trạng thái chờ duyệt
                # Báo cho các quản trị viên (chuông thông báo) rằng có tài khoản đang chờ họ kích hoạt
                app_notices.notify_new_account(db, _user_name, internal_email or email, _user_id)    # ◄ ghi thông báo cho mọi quản trị viên; hàm không bao giờ ném lỗi nên không che mất `AccountPendingApproval` bên dưới
                raise AccountPendingApproval(
                    "Tài khoản đã được tạo với quyền User. Vui lòng chờ quản trị viên kích hoạt trước khi sử dụng phần mềm."
                )

            if result_code == "ACCOUNT_INACTIVE":    # ◄ đã có liên kết nhưng tài khoản chưa được kích hoạt hoặc đang bị khóa
                raise AccountInactive(
                    "Tài khoản chưa được kích hoạt hoặc đã bị khóa. Vui lòng liên hệ quản trị viên."
                )

            if result_code != "LOGIN_ALLOWED":    # ◄ mã lạ hoặc `None`: từ chối. Chỉ đúng một mã mở được cửa
                raise BackendUnavailable("Database trả trạng thái đăng nhập không được hỗ trợ")
```

Ở nhánh `CREATED_PENDING`, trước khi báo cho người dùng, mã ghi thông báo "Tài khoản mới chờ kích hoạt" cho các quản trị viên (xem [12f_luu_thong_bao.md](12f_luu_thong_bao.md)). Chỉ nhánh này gọi, vì chỉ lần đầu CSDL mới trả mã đó: các lần đăng nhập sau của cùng người nhận `ACCOUNT_INACTIVE` và không sinh thêm thông báo.

Ba lỗi đầu không phải sự cố. Chúng là câu trả lời bình thường của hệ thống: được hiện trong hộp cảnh báo "Đăng nhập",
và người dùng ở lại màn hình đăng nhập. Một người dùng mới sẽ thấy hai câu khác nhau theo thời gian. Lần đầu là "Tài
khoản đã được tạo... chờ quản trị viên kích hoạt" (`CREATED_PENDING`). Các lần sau, chừng nào Admin chưa kích hoạt, là
"Tài khoản chưa được kích hoạt hoặc đã bị khóa" (`ACCOUNT_INACTIVE`), vì lúc đó liên kết đã tồn tại.

Dòng 393 viết theo lối "chỉ cho qua thứ đã biết": mọi mã không phải `LOGIN_ALLOWED` đều bị chặn. Nếu sau này procedure
có thêm mã mới mà quên sửa ở đây, kết quả là từ chối chứ không phải lỡ cho vào.

### Dòng 396–416 — `oauth_login()`: kiểm tra chéo rồi cấp phiên

```python
            # ---------- Kiểm tra chéo trước khi cấp session ----------
            if (
                not isinstance(stored_provider, str)
                or stored_provider.casefold() != provider    # ◄ liên kết mà CSDL trả về phải thuộc đúng nhà cung cấp vừa xác thực
                or not isinstance(stored_identifier, str)
                or stored_identifier != identifier    # ◄ và mang đúng mã định danh đó: so từng ký tự, có phân biệt hoa thường
            ):
                raise InvalidCredentials("Danh tính provider không khớp liên kết nội bộ")

            if (not isinstance(internal_email, str) or not internal_email.strip()):    # ◄ tài khoản nội bộ phải có email: đó là danh tính của phiên
                raise BackendUnavailable("Database chưa trả email nội bộ hợp lệ")

            if not active(is_active):    # ◄ kiểm tra lần hai, dù mã `LOGIN_ALLOWED` đã hàm ý tài khoản đang hoạt động
                raise AccountInactive("Tài khoản chưa được phép đăng nhập")
            if not isinstance(stored_auth_version, int):    # ◄ `AuthVersion` phải là số nguyên, vì nó sắp được dùng để cấp phiên
                raise InvalidCredentials("Phiên bản xác thực không khớp")

            # Tạo Session cho việc ghi nhớ đăng nhập
            # ◄ phiên TẠM: email và quyền của tài khoản NỘI BỘ (không phải email bên Google), kèm tên nhà cung cấp
            session = AuthSession(email=internal_email,permission=role(permission),provider=provider)

            # ◄ cấp token y như đăng nhập bằng mật khẩu, với `AuthVersion` mà procedure vừa đọc trong giao dịch của nó
            return self._remember(db, session, bool(remember), expected_auth_version=stored_auth_version)
```

**"Kiểm tra chéo" chặn điều gì.** Mã `LOGIN_ALLOWED` chưa đủ để tin. Hàm còn đòi dòng dữ liệu đi kèm phải nói về đúng
cặp (nhà cung cấp, mã định danh) mà Google vừa xác nhận. Nếu procedure có lỗi và trả nhầm dòng của một liên kết khác,
phép so ở đây chặn lại thay vì cấp phiên cho nhầm người.

**Phiên mang email nào.** `internal_email` là cột `Email` của bảng `Users`, tức email của tài khoản trong phần mềm. Nó
có thể khác email Google (người dùng đã liên kết một tài khoản Google mang địa chỉ khác). Mọi thứ về sau (thanh trên
cùng, việc cấp phiên theo email, tệp phiên ghi nhớ) đều dùng email nội bộ.

**Khác với đăng nhập bằng mật khẩu.** Ở đây không có bước so mật khẩu và không gọi `record_local_login()`: procedure đã
tự cập nhật `LastLoginAt` khi trả `LOGIN_ALLOWED`. Từ dòng 416, hai đường nhập làm một ở `_remember()`.

### Dòng 418–444 — `_revoke()` và `revoke()`: thu hồi token

```python
    @staticmethod
    def _revoke(db, token):
        """
        Thu hồi token
        """
        # ◄ lấy hàm `revoke_session` của đối tượng CSDL nếu có; không có thì nhận `None` thay vì gặp lỗi
        method = getattr(db, "revoke_session", None)
        if not callable(method):
            return False    # ◄ lớp CSDL không biết thu hồi: báo "chưa thu hồi được"

        # Tiến hành thu hồi trên DB
        try:
            result = method(token)    # ◄ `MyDatabase.revoke_session()` ghi thời điểm thu hồi vào dòng phiên có mã băm trùng với token
            # ◄ nhận hai kiểu trả lời: đúng `True`, hoặc dict chuẩn có `success` là `True`
            return result is True or (isinstance(result, dict) and result.get("success") is True)
        except Exception: # pylint: disable=broad-except    # ◄ thu hồi là việc dọn dẹp: hỏng thì báo `False`, không ném lỗi ra ngoài
            return False

    def revoke(self, token):
        """
        Thu hồi token
        """
        if not token:    # ◄ không có token (phiên chỉ mang cảnh báo) thì coi như đã xong
            return True
        try:
            with self._db() as db:
                return self._revoke(db, token)
        except AuthError:    # ◄ chỉ xảy ra khi chưa cấu hình CSDL (dòng 143)
            return False
```

**`True` nghĩa là gì.** `MyDatabase.revoke_session()` chạy một lệnh `UPDATE` đặt `RevokedAt` cho dòng phiên chưa bị thu
hồi có mã băm trùng với token, và trả dict thành công kể cả khi không dòng nào khớp (token lạ, hoặc đã thu hồi từ
trước). Vậy `True` nghĩa là "lệnh đã chạy xong: từ giờ token này chắc chắn không dùng được", không phải "vừa có một
phiên bị thu hồi". `False` nghĩa là chưa hỏi được CSDL. Token khi đó còn sống tới hết hạn (1 ngày, hoặc tối đa 30 ngày),
hoặc tới khi tài khoản đổi mật khẩu hay bị "thu hồi mọi phiên".

**Cả hai hàm không bao giờ ném lỗi.** Chúng được gọi ở những chỗ dọn dẹp, nơi một ngoại lệ không giúp được gì:

| Nơi gọi | Khi nào | Chạy ở đâu |
|---|---|---|
| `_submit()` trong `src/gui/login_gui.py` | Kết quả đăng nhập về sau khi người dùng đã hủy hoặc đã hết giờ | ngay trong luồng "Authentication" |
| `_revoke_later()` cùng tệp | Kết quả cũ còn nằm trong hàng đợi; token ghi nhớ cũ bị token mới thay; không lưu được tệp phiên | luồng "RevokeUnusedSession" |
| `logout()` trong `src/main.py` | Người dùng đăng xuất | tác vụ nền "LogoutRevoke"; nhận `False` thì giao diện báo chưa xác nhận được việc thu hồi trên máy chủ |
| `_revoke_unremembered_session()` trong `src/main.py` | Thoát phần mềm khi phiên không ghi nhớ | luồng "ExitRevoke", chờ tối đa 3 giây |

`getattr(db, "revoke_session", None)` kèm `callable()` giúp `_revoke()` chạy được cả với một lớp CSDL thay thế không có
hàm thu hồi (ví dụ lớp giả trong bài test): khi đó nó chỉ trả `False`.

**Tóm tắt luồng chạy**

- Khởi động: `LoginWindow` (`src/gui/login_gui.py`) tạo `DatabaseAuthAdapter(database_factory=...)` với đối tượng
  `MyDatabase` dùng chung; `src/main.py` tạo thêm một adapter cho việc thu hồi. Chưa có lượt hỏi CSDL nào.
- Tự đăng nhập: `try_auto_login_from_session()` đọc tệp phiên → luồng nền gọi `restore(record)` → `_db()` →
  `_restore()` → `MyDatabase.get_user_by_session()` → so email → `AuthSession` với `remembered=True`.
- Đăng nhập bằng mật khẩu: `check_login()` → luồng nền gọi `password_login()` →
  `get_password_salt_password_privilege_user()` → `Hash.verify()` → `active()` → `record_local_login()` → `_remember()`
  → `create_session_by_email()` → `_restore()` để xác nhận → `AuthSession` có token.
- Đăng nhập bằng Google: `_start_oauth()` → `GoogleAuthService` lấy `info` → `_poll()` → luồng nền gọi `oauth_login()`
  → kiểm tra `info` → `resolve_or_register_external_user()` → xét `result_code` → kiểm tra chéo → `_remember()`.
- Trả kết quả: luồng nền đặt `AuthSession` hoặc `AuthError` vào hàng đợi. `_poll()` trên luồng giao diện gọi
  `_complete_login()` (lưu `session.record()` nếu là phiên ghi nhớ, hiện `warning` nếu có), rồi `login_success()` trong
  `src/main.py` giữ phiên trong `self.current_auth`.
- Trong lúc dùng: các trang đọc `AppContext.session`; trang Trò chuyện gửi `session.token` cho máy chủ Chatbot.
- Đăng xuất hoặc thoát phần mềm: `revoke(token)`.

**Lưu ý khi sửa tệp này**

- Tệp đọc kết quả CSDL theo VỊ TRÍ cột: `_restore()` dùng `row[1]`, `row[2]`, `row[3]`, `row[5]`; `password_login()`
  dùng `row[0]`, `row[1]`, `row[2]`, `row[4]`, `row[5]`, `row[6]`; `oauth_login()` bung đúng 10 cột. Đổi thứ tự hay số
  cột trong `database_service.py` hoặc trong stored procedure mà không sửa ở đây thì đăng nhập hỏng, và người dùng chỉ
  thấy câu chung của `_db()`.
- Chọn đúng lớp lỗi. Màn hình đăng nhập chỉ xóa tệp phiên khi gặp `InvalidSession`. Điều kiện "phiên đã chết" phải ném
  `InvalidSession`; điều kiện "chưa hỏi được" phải ném `BackendUnavailable`. Chỗ lệch hiện có giữa `_rows()` và mã
  `INVALID_SESSION` đã nêu ở phần `_restore()`.
- Giữ `REMEMBER_DAYS` và `SESSION_DAYS` trong khoảng 1–30 (giới hạn của `create_session_by_email()`), và đổi
  `LEGACY_DB_TIMEZONE` thành `timezone.utc` nếu có đường nào đưa thời điểm không kèm múi giờ tới `expiry_utc()`.
- Mọi câu trong `AuthError` đi thẳng ra hộp thoại và log: đừng ghép vào đó văn bản lỗi gốc, câu SQL, token hay nội dung
  `info`. Khi thêm log để gỡ lỗi, chỉ ghi tên loại lỗi.

---

## `src/services/hash.py`

**Vai trò.** Tệp định nghĩa lớp `Hash`, một "ngăn chứa" toàn hàm tĩnh. Hai hàm đang được phần mềm dùng. `Hash.scrypt()`
băm mật khẩu mới: `_hash_password()` trong `src/services/database_service.py` gọi nó khi tạo tài khoản
(`create_new_user()`) và khi đặt mật khẩu (`update_password_user()`). `Hash.verify()` so mật khẩu lúc đăng nhập:
`password_login()` trong `src/services/auth_adapter.py` và `login_local()` trong `database_service.py` gọi nó. Ba hàm AES
(`generate_aes_key()`, `encrypt_password()`, `decrypt_password()`) không được nơi nào trong `src/` gọi, ngoài khối chạy
thử ở cuối tệp. Tệp dựa vào thư viện chuẩn (`hashlib`, `hmac`, `os`) cho phần scrypt và vào gói `pycryptodome` cho phần
AES.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, `logger` | 1–13 | Nạp thư viện chuẩn và `pycryptodome` |
| Chuỗi ghi chú về `@staticmethod` | 14–25 | Một đoạn chú thích dài viết dưới dạng chuỗi |
| `class Hash` và docstring | 27–40 | Mô tả hai nhóm hàm: băm một chiều và mã hóa hai chiều |
| `Hash.scrypt()` | 42–71 | Băm mật khẩu với salt ngẫu nhiên |
| `Hash.verify()` | 73–101 | So mật khẩu người dùng gõ với mã băm đã lưu |
| `generate_aes_key()`, `encrypt_password()` | 103–129 | Sinh khóa AES-256; mã hóa một chuỗi (chưa nơi nào dùng) |
| `decrypt_password()` | 131–150 | Giải mã chuỗi đã mã hóa (chưa nơi nào dùng) |
| Khối chạy thử | 152–171 | Ví dụ gọi các hàm khi mở thẳng tệp |

### Dòng 1–13 — Docstring, import và logger

```python
"""
Mã hóa mật khẩu bằng hàm băm Scrypt (một chiều) và AES (có thể giải mã).
Scrypt (Băm một chiều - không thể giải mã)
"""
import base64    # ◄ đổi byte thành chuỗi chữ và số để lưu được dạng văn bản; chỉ phần AES dùng
import hashlib    # ◄ thư viện chuẩn, có sẵn hàm `scrypt` (bên dưới là OpenSSL)
import hmac    # ◄ ở tệp này chỉ dùng `hmac.compare_digest()`: so hai chuỗi byte với thời gian không phụ thuộc nội dung
import logging
import os    # ◄ `os.urandom()`: xin byte ngẫu nhiên từ hệ điều hành, loại đủ tốt cho mật mã
from Crypto.Cipher import AES   # pip install pycryptodome    # ◄ thuật toán AES của gói `pycryptodome` (tên khi import là `Crypto`)
from Crypto.Util.Padding import pad, unpad    # ◄ thêm/bỏ phần đệm để dữ liệu dài đúng bội số của 16 byte, điều AES-CBC đòi hỏi

logger = logging.getLogger(__name__)    # ◄ logger mang tên mô-đun; tệp này chỉ dùng nó để ghi TÊN LOẠI lỗi
```

**Hai dòng import `Crypto` ảnh hưởng tới cả phần mềm.** Chúng nằm ở đầu tệp, mà `hash.py` được `database_service.py` và
`auth_adapter.py` import ngay lúc khởi động. Nếu máy thiếu gói `pycryptodome` (`requirements.txt` ghi
`pycryptodome==3.23.0`), hoặc bản đóng gói exe không kèm gói này, phần mềm dừng ngay khi khởi động với lỗi
`ModuleNotFoundError: No module named 'Crypto'`, dù không đoạn mã đang chạy nào dùng AES. Muốn bỏ phụ thuộc này phải xóa
cả hai dòng import lẫn ba hàm AES.

### Dòng 14–25 — Một ghi chú viết dưới dạng chuỗi

```python
# ◄ chuỗi ba nháy dưới đây KHÔNG phải docstring (nó không đứng đầu tệp, đầu lớp hay đầu hàm): Python tạo chuỗi rồi bỏ đi, tác dụng như một chú thích dài
"""
Sự khác nhau phương thức thể hiện và phương thức tĩnh
Class Hash đang được coi là phuong thức tĩnh, bởi
Với @staticmethod, thì tôi có thể gọi phương thức mà không cần tạo 1 đối tượng : hashed_password = Hash.bcrypt(password)
Còn với phương thức thể hiện, bạn thêm tham số self vào các hàm thì bạn cần tạo 1 thể hiện trước khi gọi hàm:
hash_instance = Hash()
hashed_password = hash_instance.bcrypt(password)

Việc sử dụng self hay @staticmethod phụ thuộc vào yêu cầu cụ thể của phương thức. Nếu phương thức không cần truy cập
hoặc thay đổi trạng thái của đối tượng hoặc lớp, việc sử dụng @staticmethod sẽ giúp mã nguồn rõ ràng và dễ hiểu hơn.
Ngược lại, nếu phương thức cần truy cập hoặc thay đổi trạng thái của đối tượng, việc sử dụng self là phù hợp.
"""
```

Ghi chú này giải thích vì sao mọi hàm trong `Hash` mang `@staticmethod`: chúng không cần dữ liệu riêng của đối tượng
nào, nên gọi thẳng qua tên lớp (`Hash.scrypt(...)`) mà không phải tạo `Hash()`. Ví dụ trong ghi chú nhắc tới
`Hash.bcrypt(password)`, nhưng tệp này KHÔNG có hàm `bcrypt`. Đó là dấu vết của một phiên bản cũ; hàm băm thật là
`Hash.scrypt()`.

### Dòng 27–40 — Lớp `Hash` và docstring

```python
class Hash:    # ◄ lớp chỉ làm "ngăn chứa" cho các hàm tĩnh; không nơi nào tạo đối tượng `Hash()`
    """
    Mã hóa mật khẩu bằng hàm băm Scrypt (một chiều) và AES (có thể giải mã).

    Scrypt (Băm một chiều - không thể giải mã)

    Bảo mật cao, dùng để kiểm tra mật khẩu khi người dùng đăng nhập.
    Không thể khôi phục lại mật khẩu ban đầu.

    AES-256 (Mã hóa hai chiều - có thể giải mã)

    Dùng khi cần lưu trữ mật khẩu để có thể lấy lại.
    Mật khẩu có thể giải mã khi cần.
    """
```

**Băm khác mã hóa ở đâu.** *Băm* là đường một chiều: từ mật khẩu tính ra mã băm, nhưng từ mã băm không tính ngược ra mật
khẩu. Kiểm tra mật khẩu nghĩa là băm lại thứ người dùng gõ rồi so hai mã băm. *Mã hóa* là đường hai chiều: ai có khóa
thì đọc lại được nội dung. Với mật khẩu đăng nhập, phần mềm chỉ dùng băm: ngay cả quản trị viên đọc được bảng `Users`
cũng không biết mật khẩu của ai. Quên mật khẩu thì đặt mật khẩu mới qua mã OTP; không có chuyện "lấy lại mật khẩu cũ".

Câu "Dùng khi cần lưu trữ mật khẩu để có thể lấy lại" trong docstring mô tả một khả năng mà phần mềm KHÔNG dùng. Những
bí mật thật sự phải đọc lại được (ví dụ cấu hình kết nối SQL Server lưu trên máy) được bảo vệ bằng DPAPI của Windows qua
`src/utils/secret_box.py` (xem [`03_utils.md`](03_utils.md)), không qua các hàm AES ở đây.

### Dòng 42–71 — `Hash.scrypt()`: băm một mật khẩu mới

```python
    @staticmethod    # ◄ hàm tĩnh: gọi thẳng `Hash.scrypt(...)`, không cần tạo đối tượng
    def scrypt(password):
        """
        Mã hóa mật khẩu sử dụng thuật toán scrypt
        Trả về chuỗi mã hóa cùng với salt của mật khẩu đó
        Mỗi mật khẩu sẽ được băm với một salt ngẫu nhiên và duy nhất
        """
        try:
            # Chuyển đổi mật khẩu sang bytes
            pwd_bytes = password.encode("utf-8")    # ◄ scrypt làm việc trên byte; UTF-8 giữ được mọi ký tự, kể cả tiếng Việt có dấu

            # Tạo salt ngẫu nhiên (16 byte)
            salt = os.urandom(16)    # ◄ "muối": 16 byte ngẫu nhiên, mỗi lần băm một giá trị mới

            # Băm mật khẩu với scrypt
            hashed_password = hashlib.scrypt(    # ◄ phép tính cố ý chậm và tốn bộ nhớ: khoảng 27 mili giây và 16 MiB mỗi lần
                pwd_bytes,
                salt=salt,
                n=16384,  # Số vòng lặp (cost factor)    # ◄ hệ số chi phí (2 mũ 14): tăng `n` thì thời gian và bộ nhớ cùng tăng
                r=8,      # Độ rộng khối    # ◄ cỡ khối; bộ nhớ cần xấp xỉ 128 × n × r byte
                p=1,      # Số luồng    # ◄ hệ số song song của thuật toán; không phải số luồng mà Python tạo ra
                dklen=64  # Độ dài khóa băm    # ◄ kết quả dài 64 byte
            )

            # Trả về salt và hashed_password dưới dạng hex để lưu trữ
            return salt.hex(), hashed_password.hex()    # ◄ bộ đôi (salt 32 ký tự hex, mã băm 128 ký tự hex): SALT đứng trước
        except Exception as e:  # pylint: disable=broad-except    # ◄ bắt mọi lỗi và chỉ ghi TÊN LOẠI lỗi, vì văn bản của lỗi có thể chứa một phần mật khẩu
            # Không ghi nội dung mật khẩu vào log, chỉ ghi loại lỗi
            logger.error("Không băm được mật khẩu: %s", type(e).__name__)
            return None    # ◄ báo thất bại bằng `None`; nơi gọi PHẢI kiểm tra
```

**Vì sao dùng scrypt mà không dùng SHA-256.** Hàm băm thường như SHA-256 được thiết kế để chạy thật nhanh; kẻ lấy trộm
được bảng `Users` có thể thử hàng tỷ mật khẩu mỗi giây bằng card đồ họa. scrypt cố ý chậm và ngốn bộ nhớ: mỗi lần thử
tốn khoảng 27 mili giây và 16 MiB RAM (đo trên máy phát triển ngày 2026-12-25), nên việc thử hàng loạt trở nên rất đắt.
Với người dùng thật, 27 mili giây mỗi lần đăng nhập là không đáng kể.

**Ý nghĩa thật của bốn tham số** (chú thích gốc trong mã hơi lệch ở hai chỗ):

| Tham số | Giá trị | Ý nghĩa |
|---|---|---|
| `n` | 16384 | Hệ số chi phí, phải là lũy thừa của 2. Chú thích gốc gọi là "số vòng lặp"; đúng hơn, nó quyết định cả số bước tính lẫn lượng bộ nhớ |
| `r` | 8 | Cỡ khối. Bộ nhớ cần ≈ 128 × n × r = 16.777.216 byte = 16 MiB |
| `p` | 1 | Hệ số song song của thuật toán. Chú thích gốc ghi "số luồng", nhưng `hashlib.scrypt()` chạy trọn trong luồng gọi nó |
| `dklen` | 64 | Số byte của mã băm; đổi sang hex thành 128 ký tự |

**Salt để làm gì.** Không có salt, hai người đặt cùng mật khẩu sẽ có cùng mã băm, và kẻ tấn công dùng được bảng mã băm
tính sẵn. Mỗi mật khẩu một salt ngẫu nhiên thì cả hai điều đó đều hết. Salt không phải bí mật: nó được lưu ngay cạnh mã
băm (cột `PasswordSalt` và `PasswordHash` của bảng `Users`, kiểu `NVARCHAR(500)`).

**Giá trị trả về và nơi nhận.** Thành công: bộ đôi `(salt, mã băm)`, cả hai ở dạng chuỗi hex, SALT đứng trước.
`_hash_password()` trong `src/services/database_service.py` bung theo đúng thứ tự đó rồi gửi xuống stored procedure. Thất
bại: `None`, không ném lỗi. `_hash_password()` có kiểm tra và ném `DatabaseError('Không băm được mật khẩu')`; khối chạy
thử cuối tệp thì không kiểm tra.

**Khi nào hàm thất bại.** `password` không phải chuỗi (`AttributeError`), chuỗi chứa ký tự không đổi được sang UTF-8
(`UnicodeEncodeError`), hoặc OpenSSL từ chối bộ tham số. Chuỗi rỗng KHÔNG làm hàm thất bại; việc cấm mật khẩu rỗng nằm ở
nơi gọi.

**Hai điều hàm này không làm, cần biết khi vận hành:**
- **Không lưu tham số kèm mã băm.** Bốn con số trên được viết cứng ở cả `scrypt()` lẫn `verify()`; CSDL chỉ giữ salt và
  mã băm. Đổi một con số ở một trong hai hàm là mọi mật khẩu đang có đều thành "sai". Một cái bẫy đi kèm: nâng `n` lên
  32768 trở lên thì `hashlib.scrypt()` ném `ValueError` ("memory limit exceeded") vì vượt giới hạn bộ nhớ mặc định của
  OpenSSL, trừ khi truyền thêm `maxmem` (đã thử: `n=32768` chạy được với `maxmem=64*1024*1024`). Lỗi đó bị `except` ở
  dòng 68 bắt, `scrypt()` trả `None`, và mọi thao tác tạo tài khoản, đổi mật khẩu báo "Không băm được mật khẩu".
- **Không chuẩn hóa Unicode.** Hàm băm đúng dãy ký tự nhận được. Chữ tiếng Việt có dấu có hai cách biểu diễn trông giống
  hệt nhau: dựng sẵn và tổ hợp (bộ gõ đặt bảng mã "Unicode tổ hợp" gõ ra dạng thứ hai). Cùng một mật khẩu có dấu gõ theo
  hai cách cho hai mã băm khác nhau (đã thử: một chuỗi 8 ký tự dựng sẵn thành 12 ký tự tổ hợp, mã băm khác hẳn). Người
  đặt mật khẩu có dấu trên một máy có thể không đăng nhập được trên máy có bộ gõ cấu hình khác.

### Dòng 73–101 — `Hash.verify()`: so mật khẩu lúc đăng nhập

```python
    @staticmethod
    def verify(stored_salt, stored_hashed_password, input_password):
        """
        Kiểm tra chuỗi đưa vào có trùng với mật khẩu đã mã hóa không
        Sử dụng một mã salt đã lưu trữ từ lúc scrypt để kiểm tra.
        """
        try:
            # Chuyển đổi salt và hashed_password từ hex về bytes
            salt = bytes.fromhex(stored_salt)    # ◄ chuỗi hex đọc từ cột `PasswordSalt` trở lại thành 16 byte
            # ◄ chuỗi hex của cột `PasswordHash` trở lại thành 64 byte
            stored_hashed_password = bytes.fromhex(stored_hashed_password)

            # Chuyển đổi mật khẩu đầu vào sang bytes
            input_password_bytes = input_password.encode("utf-8")    # ◄ mật khẩu vừa gõ, đổi sang byte đúng cách đã làm lúc băm

            # Băm mật khẩu đầu vào với cùng salt và tham số scrypt
            input_hashed_password = hashlib.scrypt(    # ◄ tính lại mã băm; bốn tham số bên dưới phải Y HỆT lúc băm (dòng 60–63)
                input_password_bytes,
                salt=salt,
                n=16384,
                r=8,
                p=1,
                dklen=64
            )

            # So sánh theo thời gian hằng định để không lộ thông tin qua thời gian phản hồi
            # ◄ `True` chỉ khi hai mã băm giống nhau từng byte
            return hmac.compare_digest(input_hashed_password, stored_hashed_password)
        except Exception as e:  # pylint: disable=broad-except    # ◄ dữ liệu hỏng hay sai kiểu đều được coi như "mật khẩu sai"
            logger.error("Không kiểm tra được mật khẩu: %s", type(e).__name__)
            return False    # ◄ "đóng khi lỗi": không chắc thì từ chối
```

**Không có bước "giải mã".** Hàm không khôi phục mật khẩu đã lưu. Nó băm lại thứ người dùng vừa gõ, với đúng salt của
tài khoản đó, rồi so hai mã băm. Cùng mật khẩu và cùng salt luôn cho cùng mã băm; khác một ký tự là mã băm khác hoàn
toàn.

**Cả tên lẫn thứ tự tham số đều đang được dùng.** `password_login()` trong `src/services/auth_adapter.py` gọi bằng tên
(`stored_salt=...`, `stored_hashed_password=...`, `input_password=...`). `login_local()` trong
`src/services/database_service.py` gọi theo vị trí (salt, mã băm, mật khẩu). Đổi tên tham số làm hỏng nơi thứ nhất; đổi
thứ tự làm hỏng nơi thứ hai.

**So sánh thời gian hằng định.** `hmac.compare_digest()` luôn so hết chiều dài thay vì dừng ở byte khác nhau đầu tiên,
nên thời gian trả lời không hé lộ hai chuỗi giống nhau tới đâu (giải thích kỹ hơn ở phần OTP của
[`12a_database_service.md`](12a_database_service.md)). Hai chuỗi khác độ dài cho `False`.

**"Đóng khi lỗi" và cách nhận ra dữ liệu hỏng.** Mọi ngoại lệ đều thành `False`: salt hay mã băm không phải hex hợp lệ
(`ValueError`), là `None` (`TypeError`), mật khẩu không phải chuỗi (`AttributeError`). Người dùng chỉ thấy "Email hoặc
mật khẩu không đúng...". Dấu vết duy nhất là một dòng mức ERROR trong log: "Không kiểm tra được mật khẩu: ValueError".
Khi một người quả quyết mình gõ đúng mà vẫn bị từ chối, hãy tìm dòng đó: nó cho biết cột `PasswordHash` hoặc
`PasswordSalt` của tài khoản đã bị ghi sai. Log chỉ có TÊN loại lỗi, không bao giờ có mật khẩu, salt hay mã băm.

**Chi phí.** Mỗi lần gọi tốn bằng một lần băm (khoảng 27 mili giây, 16 MiB). Màn hình đăng nhập luôn gọi
`password_login()` trong luồng nền, nên giao diện không khựng.

### Dòng 103–129 — `generate_aes_key()` và `encrypt_password()`: mã hóa AES (chưa dùng)

```python
    @staticmethod
    def generate_aes_key():
        """
        Tạo một khóa AES ngẫu nhiên (32 bytes - 256 bit).
        Mỗi mật khẩu sẽ có một khóa AES riêng.
        """
        return os.urandom(32)  # 256-bit key    # ◄ 32 byte ngẫu nhiên từ hệ điều hành làm khóa AES-256

    @staticmethod
    def encrypt_password(password):
        """
        Mã hóa mật khẩu bằng AES-256.
        Trả về (mật khẩu đã mã hóa, khóa bí mật AES).
        """
        try:
            key = Hash.generate_aes_key()  # Mỗi mật khẩu có khóa riêng    # ◄ mỗi lần gọi sinh một khóa mới
            # ◄ chế độ CBC; không truyền IV nên thư viện tự sinh 16 byte ngẫu nhiên, đọc lại được qua `cipher.iv`
            cipher = AES.new(key, AES.MODE_CBC)
            # ◄ đổi chuỗi sang byte, đệm cho đủ bội số của 16 byte, rồi mã hóa
            encrypted_bytes = cipher.encrypt(pad(password.encode("utf-8"), AES.block_size))

            # Trả về IV (khởi tạo) + dữ liệu đã mã hóa, cùng với khóa AES
            # ◄ ghép IV vào trước bản mã rồi đổi sang base64: người giải mã cần đúng IV này
            encrypted_data = base64.b64encode(cipher.iv + encrypted_bytes).decode("utf-8")
            # ◄ khóa cũng được đổi sang base64 để lưu được dạng chữ
            aes_key = base64.b64encode(key).decode("utf-8")  # Chuyển khóa AES thành base64 để dễ lưu trữ

            return encrypted_data, aes_key  # Trả về cả dữ liệu đã mã hóa và khóa bí mật    # ◄ bộ đôi (bản mã, khóa)
        except Exception as e:  # pylint: disable=broad-except
            logger.error("Không mã hóa được mật khẩu: %s", type(e).__name__)
            return None, None    # ◄ thất bại: trả hai `None`, để phép bung `a, b = ...` ở nơi gọi không lỗi
```

**Ba hàm AES (tới hết dòng 150) hiện là mã chờ.** Tìm trong `src/` chỉ thấy chúng được gọi ở khối chạy thử cuối tệp.
Nếu định dùng thật, cần biết ba giới hạn:

1. `encrypt_password()` trả khóa NGAY CẠNH bản mã. Lưu cả hai vào cùng một chỗ (cùng một dòng CSDL chẳng hạn) thì không
   bảo vệ được gì: ai đọc được bản mã cũng đọc được khóa. Khóa phải nằm ở nơi khác, khó lấy hơn.
2. CBC ở đây không kèm mã xác thực. Bản mã bị sửa hay khóa sai không được phát hiện chắc chắn (xem `decrypt_password()`
   bên dưới). Mã mới nên dùng chế độ có xác thực như AES-GCM, hoặc trên Windows dùng DPAPI như
   `src/utils/secret_box.py`.
3. Mật khẩu đăng nhập không bao giờ nên lưu ở dạng giải mã được. Phần mềm đang làm đúng khi chỉ dùng scrypt.

### Dòng 131–150 — `decrypt_password()`: giải mã AES (chưa dùng)

```python
    @staticmethod
    def decrypt_password(encrypted_password, aes_key):
        """
        Giải mã mật khẩu AES-256 bằng khóa bí mật.
        """
        try:
            # Chuyển đổi dữ liệu về dạng bytes
            key = base64.b64decode(aes_key)    # ◄ khóa: từ base64 trở lại 32 byte
            encrypted_data = base64.b64decode(encrypted_password)    # ◄ IV + bản mã: từ base64 trở lại byte

            iv = encrypted_data[:AES.block_size]  # Lấy IV từ dữ liệu    # ◄ 16 byte đầu là IV đã ghép vào lúc mã hóa
            encrypted_bytes = encrypted_data[AES.block_size:]    # ◄ phần còn lại là bản mã

            cipher = AES.new(key, AES.MODE_CBC, iv)    # ◄ dựng lại bộ giải mã với đúng khóa và IV
            # ◄ giải mã rồi bỏ phần đệm; phần đệm sai thì `unpad` ném `ValueError`
            decrypted_bytes = unpad(cipher.decrypt(encrypted_bytes), AES.block_size)

            return decrypted_bytes.decode("utf-8")
        except Exception as e:  # pylint: disable=broad-except    # ◄ sai khóa, dữ liệu hỏng, base64 lỗi: tất cả thành `None`
            logger.error("Không giải mã được mật khẩu: %s", type(e).__name__)
            return None
```

Kết quả `None` không phải là phép kiểm tra "đúng khóa" đáng tin. Với khóa sai, phần đệm thường hỏng nên hàm trả `None`.
Nhưng thử 20.000 khóa sai ngẫu nhiên thì khoảng 0,4–0,5% số lần phần đệm tình cờ vẫn hợp lệ; khi đó hàm trả một chuỗi
rác, hoặc `None` vì chuỗi rác không đọc được theo UTF-8. Đó chính là ý nghĩa thực tế của "không kèm mã xác thực".

### Dòng 152–171 — Khối chạy thử khi mở thẳng tệp

```python
if __name__ == "__main__":    # ◄ chỉ đúng khi chạy thẳng tệp (`python src/services/hash.py`); khi phần mềm import tệp thì khối này bị bỏ qua
    # Tạo một mật khẩu
    password = "my_secure_password"    # ◄ chuỗi mẫu để chạy thử, không phải mật khẩu thật

    # 1️⃣ Băm mật khẩu (KHÔNG thể giải mã)
    salt, hashed_password = Hash.scrypt(password)    # ◄ bung thẳng kết quả: nếu `scrypt()` trả `None` thì dòng này ném `TypeError`
    print("Scrypt Hashed Password:", hashed_password)

    # Kiểm tra mật khẩu
    is_valid = Hash.verify(salt, hashed_password, "my_secure_password")    # ◄ gọi theo vị trí: salt, mã băm, mật khẩu cần kiểm tra
    print("Mật khẩu đúng không?", is_valid)  # Kết quả: True

    # 2️⃣ Mã hóa mật khẩu (CÓ THỂ giải mã)
    encrypted_password, aes_key = Hash.encrypt_password(password)    # ◄ nơi duy nhất trong dự án gọi các hàm AES
    print("Mật khẩu đã mã hóa:", encrypted_password)
    print("Khóa bí mật AES:", aes_key)

    # Giải mã lại
    decrypted_password = Hash.decrypt_password(encrypted_password, aes_key)
    print("Mật khẩu sau khi giải mã:", decrypted_password)
```

Tệp này không import gì từ dự án nên chạy thẳng được, không cần chỉnh `sys.path`. Mỗi lần chạy in ra một mã băm khác
(salt mới) nhưng `verify()` vẫn cho `True`. Khối này in mã băm, khóa AES và chuỗi đã giải mã ra màn hình. Với chuỗi mẫu
thì vô hại, nhưng đừng chép cách làm đó cho dữ liệu thật.

**Tóm tắt luồng chạy**

- Tạo tài khoản hoặc đặt mật khẩu: `create_new_user()` hoặc `update_password_user()` trong
  `src/services/database_service.py` → `_hash_password()` → `Hash.scrypt(password)` → bộ đôi (salt, mã băm) → stored
  procedure ghi vào hai cột `PasswordSalt`, `PasswordHash`.
- Đăng nhập: `password_login()` trong `src/services/auth_adapter.py` đọc mã băm và salt từ CSDL → `Hash.verify(...)` →
  `True` hoặc `False`.
- Quên mật khẩu: sau khi mã OTP được chấp nhận, `update_password_user()` lại đi qua `Hash.scrypt()`, với một salt mới.
- Ba hàm AES: chỉ chạy trong khối chạy thử.

**Lưu ý khi sửa tệp này**

- Trên hệ thống đang chạy, đừng đổi `n`, `r`, `p`, `dklen` hay cách đổi sang hex: mọi mật khẩu đã lưu sẽ không còn
  khớp. Muốn nâng độ khó phải sửa cả `scrypt()` lẫn `verify()`, thêm `maxmem` khi `n` từ 32768, và có cách chuyển đổi
  cho mật khẩu cũ (ví dụ lưu thêm phiên bản tham số, băm lại khi người dùng đăng nhập thành công). Nếu chuyển sang định
  dạng mã băm tự chứa salt (để cột `PasswordSalt` là `NULL`), nhớ rằng `password_login()` ở dòng 276 của
  `auth_adapter.py` đang từ chối mọi tài khoản có salt `NULL`.
- Giữ nguyên tên và thứ tự tham số của `verify()`, và kiểu trả về của `scrypt()` (bộ đôi salt trước, mã băm sau; `None`
  khi lỗi): hai tệp khác đang dựa vào đó.
- `verify()` phải luôn trả `False` khi có lỗi, và các hàm chỉ được ghi tên loại lỗi vào log. Đừng thêm dòng log nào in
  mật khẩu, salt, mã băm hay `str(e)`.
- Hai dòng import `Crypto` ở đầu tệp khiến `pycryptodome` thành thứ bắt buộc lúc khởi động và lúc đóng gói exe.

---

## `src/services/session_watcher.py`

**Vai trò.** Lớp `SessionWatcher` là một luồng nền để phần mềm ĐANG MỞ tự hỏi CSDL "phiên đăng nhập của tôi còn dùng được không". Nhờ nó, khi quản trị viên bấm "Đăng xuất thiết bị đã chọn" hoặc "Đăng xuất mọi thiết bị" ở trang chủ, khóa tài khoản, đổi mật khẩu hay đổi quyền của một người, phần mềm đang mở ở máy người đó quay về màn hình đăng nhập sau vài giây. Luồng này cũng ghi "nhịp hoạt động" để trang chủ biết phiên nào đang mở phần mềm. `src/main.py` tạo nó sau khi đăng nhập (`_start_session_watch()`) và dừng nó khi đăng xuất hoặc thoát (xem [05_main.md](05_main.md)). Hai hàm CSDL nó gọi là `MyDatabase.check_session()` và `MyDatabase.touch_session()` (xem [12a_database_service.md](12a_database_service.md)).

**Trước khi có tệp này.** `restore()` của `auth_adapter.py` chỉ kiểm tra phiên một lần, lúc tự đăng nhập khi mở phần mềm. Thu hồi phiên chỉ có tác dụng ở lần mở phần mềm kế tiếp; người đang dùng vẫn làm việc tiếp.

| Câu hỏi | Trả lời |
|---|---|
| Bao lâu thì người bị đăng xuất từ xa bị đưa ra? | Chậm nhất `SESSION_CHECK_SECONDS` giây (5 giây), cộng thời gian một câu truy vấn. Đo trên phần mềm thật với CSDL giả lập: 3,0 giây |
| Mất mạng tới CSDL thì sao? | Không đăng xuất. Thử lại sau 30 giây, rồi 60, 120, 240, tối đa 300 giây mỗi lần |
| CSDL chưa có bảng `AuthSessionActivity`? | Việc kiểm tra phiên vẫn chạy đủ; chỉ không ghi được nhịp hoạt động |
| Máy còn chạy bản phần mềm cũ? | Bản cũ không có luồng này nên không tự thoát; phiên của nó vẫn bị từ chối ở lần mở kế tiếp |

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–26 | Vì sao cần, hai việc của luồng nền, cách dùng |
| Import, hằng số, câu báo | 27–58 | Chu kỳ lấy từ `utils/constants.py`; câu báo cho từng lý do kết thúc phiên |
| `SessionWatcher.__init__()`, `supported()`, `running` | 61–93 | Giữ tham số; cho biết dịch vụ CSDL có hỗ trợ không |
| `start()`, `stop()` | 95–105 | Tạo luồng daemon; bật cờ dừng |
| `_run()` | 107–129 | Vòng lặp: kiểm tra, thưa dần khi lỗi, ghi nhịp |
| `_check()`, `_beat()` | 131–152 | Một lần hỏi CSDL; một lần ghi nhịp |
| `_deliver()` | 154–160 | Báo về cửa sổ chính, trên luồng giao diện, đúng một lần |

### Dòng 1–26 — Docstring: vì sao cần và cách dùng

```python
"""
Theo dõi phiên đăng nhập của CHÍNH phần mềm đang mở.

Vì sao cần
----------
Quản trị viên bấm "Đăng xuất thiết bị" / "Đăng xuất mọi thiết bị" ở trang chủ thì CSDL chỉ đánh dấu phiên
đã bị thu hồi. Phần mềm đang mở ở máy kia không tự biết điều đó, nên trước đây người dùng vẫn làm việc tiếp
cho tới khi tắt mở lại. `SessionWatcher` cho phần mềm tự hỏi CSDL theo chu kỳ ngắn; phiên hết hiệu lực thì
báo về cửa sổ chính (main.py) để đưa người dùng về màn hình đăng nhập ngay.

Một luồng nền làm hai việc
-------------------------
1. Mỗi SESSION_CHECK_SECONDS giây: gọi `database.check_session(token)`.
   - "ACTIVE"            -> tiếp tục.
   - trạng thái khác      -> gọi `on_invalid(trạng thái)` MỘT lần trên luồng giao diện rồi dừng.
   - không hỏi được CSDL -> KHÔNG coi là hết hiệu lực; thử lại, mỗi lần thưa dần (tối đa 5 phút/lần)
     để mất mạng lâu không làm đầy tệp log.
2. Mỗi SESSION_HEARTBEAT_SECONDS giây: gọi `database.touch_session(token)` để ghi "phiên này đang mở phần
   mềm" (bảng dbo.AuthSessionActivity). CSDL chưa có bảng đó thì lớp CSDL tự bỏ qua.

Cách dùng (main.py)
-------------------
    watcher = SessionWatcher(database, token, post=self.ui.post, on_invalid=self._on_session_invalid)
    watcher.start()         # sau khi đăng nhập
    watcher.stop()          # khi đăng xuất hoặc thoát
"""
```

Docstring nêu điều quan trọng nhất của thiết kế: câu trả lời "không hỏi được CSDL" khác hẳn câu trả lời "phiên hết hiệu lực". Chỉ câu thứ hai mới làm người dùng bị đăng xuất.

### Dòng 27–58 — Import, hằng số và câu báo cho người dùng

```python
from __future__ import annotations                              # ◄ cho phép viết chú thích kiểu mới mà không tính khi nạp tệp

import logging                                                  # ◄ ghi nhật ký
import threading                                                # ◄ `Thread` (luồng nền) và `Event` (cờ dừng)
import time                                                     # ◄ `time.monotonic()`: đồng hồ không bị ảnh hưởng khi người dùng chỉnh giờ máy
from typing import Any, Callable, Optional

from utils.constants import SESSION_CHECK_SECONDS, SESSION_HEARTBEAT_SECONDS, SESSION_RETRY_SECONDS  # ◄ ba chu kỳ mặc định: 5 giây, 30 giây, 30 giây

logger = logging.getLogger(__name__)

STATE_ACTIVE = "ACTIVE"                                         # ◄ trạng thái duy nhất cho phép dùng tiếp
# Không hỏi được CSDL nhiều lần liên tiếp: khoảng chờ tăng gấp đôi sau mỗi lần, tối đa chừng này giây
MAX_RETRY_SECONDS = 300                                         # ◄ trần của khoảng chờ khi CSDL không trả lời: 5 phút

# Lời giải thích cho người dùng khi phiên kết thúc, theo trạng thái do check_session() trả về
SESSION_END_MESSAGES = {                                        # ◄ khóa là trạng thái do `check_session()` trả về
    "REVOKED": "Tài khoản của bạn vừa bị đăng xuất khỏi máy này từ xa (quản trị viên thu hồi phiên đăng nhập).\n\n"
               "Hãy đăng nhập lại để tiếp tục.",
    "LOCKED": "Tài khoản của bạn đã bị khóa.\n\nHãy liên hệ quản trị viên.",
    "CHANGED": "Mật khẩu, quyền hoặc liên kết đăng nhập của tài khoản vừa được thay đổi.\n\n"
               "Hãy đăng nhập lại để dùng thông tin mới.",
    "EXPIRED": "Phiên đăng nhập đã hết hạn.\n\nHãy đăng nhập lại.",
    "MISSING": "Phiên đăng nhập không còn tồn tại (tài khoản có thể đã bị xóa).\n\n"
               "Hãy đăng nhập lại hoặc liên hệ quản trị viên.",
}
_DEFAULT_END_MESSAGE = "Phiên đăng nhập không còn hiệu lực.\n\nHãy đăng nhập lại."  # ◄ dùng khi gặp một trạng thái chưa có trong bảng trên


def session_end_message(state: Any) -> str:
    """Câu báo cho người dùng biết vì sao họ bị đưa về màn hình đăng nhập."""
    return SESSION_END_MESSAGES.get(str(state), _DEFAULT_END_MESSAGE)  # ◄ `str(state)`: nhận cả `None` hay kiểu lạ mà không lỗi
```

| Trạng thái | Xảy ra khi | Câu báo |
|---|---|---|
| `REVOKED` | Quản trị viên bấm "Đăng xuất thiết bị đã chọn" hoặc "Đăng xuất mọi thiết bị" | Bị đăng xuất từ xa |
| `LOCKED` | Tài khoản bị khóa | Tài khoản đã bị khóa |
| `CHANGED` | Đổi mật khẩu, đổi quyền, liên kết Google (làm `AuthVersion` tăng) | Thông tin tài khoản vừa thay đổi |
| `EXPIRED` | Phiên quá hạn (1 ngày, hoặc 30 ngày nếu chọn ghi nhớ) | Phiên đã hết hạn |
| `MISSING` | Không còn dòng phiên: tài khoản bị xóa, hoặc tác vụ dọn phiên đã xóa dòng cũ | Phiên không còn tồn tại |

`main.py` lấy câu báo qua `session_end_message()` và hiện trong hộp thoại "Phiên đăng nhập đã kết thúc".

### Dòng 61–93 — `SessionWatcher`: khởi tạo, `supported()`, `running`

```python
class SessionWatcher:
    """Luồng nền kiểm tra và ghi nhịp hoạt động cho một phiên đăng nhập."""

    def __init__(self, database: Any, token: str, *,            # ◄ sau dấu `*` là tham số phải gọi bằng tên
                 post: Callable[..., Any],
                 on_invalid: Callable[[str], None],
                 check_seconds: float = SESSION_CHECK_SECONDS,  # ◄ mặc định lấy ở `constants.py`; kiểm thử truyền số nhỏ để chạy nhanh
                 heartbeat_seconds: float = SESSION_HEARTBEAT_SECONDS,
                 retry_seconds: float = SESSION_RETRY_SECONDS) -> None:
        """
        - database : dịch vụ CSDL có hàm check_session(token) (và touch_session(token) nếu có).
        - token    : token của phiên đang dùng phần mềm này.
        - post     : hàm đưa một lời gọi về luồng giao diện (UiDispatcher.post).
        - on_invalid(state): được gọi trên luồng giao diện khi phiên hết hiệu lực.
        """
        self._database = database
        self._token = token
        self._post = post                                       # ◄ `UiDispatcher.post`: gọi được từ mọi luồng
        self._on_invalid = on_invalid
        self.check_seconds = check_seconds
        self.heartbeat_seconds = heartbeat_seconds
        self.retry_seconds = retry_seconds
        self._stopped = threading.Event()                       # ◄ cờ dừng; vừa dùng để báo dừng vừa dùng để ngủ giữa hai lượt (xem `_run()`)
        self._thread: Optional[threading.Thread] = None         # ◄ None = chưa `start()`

    @staticmethod                                               # ◄ hàm tĩnh: gọi được khi chưa tạo đối tượng
    def supported(database: Any) -> bool:
        """Dịch vụ CSDL có hàm kiểm tra phiên không (dịch vụ giả lập trong kiểm thử có thể không có)."""
        return callable(getattr(database, "check_session", None))  # ◄ `getattr(..., None)`: thiếu hàm thì ra None, không ném lỗi

    @property
    def running(self) -> bool:
        return self._thread is not None and not self._stopped.is_set()  # ◄ đã start và chưa dừng
```

`supported()` tồn tại vì không phải dịch vụ CSDL nào cũng có `check_session()`: các lớp giả lập trong kiểm thử, hoặc một phần mềm dựng từ mẫu chưa cập nhật `database_service.py`. Khi đó `main.py` bỏ qua việc theo dõi thay vì lỗi.

### Dòng 95–105 — `start()` và `stop()`

```python
    def start(self) -> bool:
        """Bắt đầu theo dõi. Trả False nếu không có gì để theo dõi (thiếu token hoặc CSDL không hỗ trợ)."""
        if self._thread is not None or not self._token or not self.supported(self._database):  # ◄ đã chạy rồi, không có token, hoặc CSDL không hỗ trợ
            return False
        self._thread = threading.Thread(target=self._run, name="SessionWatcher", daemon=True)  # ◄ `daemon=True`: luồng không giữ tiến trình lại khi phần mềm thoát
        self._thread.start()
        return True

    def stop(self) -> None:
        """Dừng theo dõi. Không chờ luồng nền: lệnh CSDL đang chạy dở cứ chạy nốt, kết quả bị bỏ qua."""
        self._stopped.set()                                     # ◄ luồng nền thấy cờ này ở lần `wait()` kế tiếp và tự thoát
```

`stop()` không gọi `join()`. Nếu luồng nền đang chờ CSDL trả lời (có thể tới hết thời gian chờ truy vấn), `join()` sẽ làm giao diện đứng theo. Thay vào đó luồng tự kiểm tra cờ ngay sau khi lệnh CSDL trả về và bỏ kết quả.

### Dòng 107–129 — `_run()`: vòng lặp của luồng nền

```python
    # ------------------------------------------------------------------ luồng nền
    def _run(self) -> None:
        delay = 0.0             # Lượt đầu chạy ngay: phiên hiện "đang mở" ở trang chủ ngay sau khi đăng nhập
        failures = 0                                            # ◄ số lần liên tiếp không hỏi được CSDL
        next_beat = 0.0                                         # ◄ thời điểm sớm nhất được ghi nhịp kế tiếp; 0.0 = ghi ngay ở lượt đầu
        # wait() trả True khi stop() được gọi -> thoát vòng lặp; hết `delay` giây mà chưa dừng -> trả False
        while not self._stopped.wait(delay):                    # ◄ ngủ `delay` giây, nhưng thức dậy ngay nếu `stop()` được gọi
            state = self._check()                               # ◄ một câu truy vấn; có thể mất vài giây khi mạng chậm
            if self._stopped.is_set():                          # ◄ trong lúc chờ CSDL, người dùng đã đăng xuất: bỏ kết quả
                return
            if state is None:                                   # ◄ không hỏi được
                failures += 1
                delay = min(self.retry_seconds * 2 ** (failures - 1), MAX_RETRY_SECONDS)  # ◄ 30, 60, 120, 240 rồi dừng ở 300 giây
                continue                                        # ◄ quay lại `wait()`; không ghi nhịp khi CSDL đang không trả lời
            failures = 0                                        # ◄ hỏi được thì xóa bộ đếm lỗi
            if state != STATE_ACTIVE:
                logger.warning("Phiên đăng nhập hết hiệu lực trong lúc đang dùng (trạng thái %s)", state)
                self._post(self._deliver, state)                # ◄ đưa lời báo về luồng giao diện
                return                                          # ◄ kết thúc luồng: phiên đã chết thì không còn gì để theo dõi
            if time.monotonic() >= next_beat:                   # ◄ đã tới giờ ghi nhịp chưa
                self._beat()
                next_beat = time.monotonic() + self.heartbeat_seconds  # ◄ hẹn lần ghi nhịp kế tiếp sau 30 giây
            delay = self.check_seconds                          # ◄ phiên còn tốt: 5 giây nữa hỏi lại
```

Một cờ `threading.Event` làm hai việc. `wait(delay)` ngủ tối đa `delay` giây và trả `False` nếu hết giờ, trả `True` nếu cờ được bật trong lúc ngủ. Vì vậy `while not self._stopped.wait(delay)` vừa là "ngủ giữa hai lượt" vừa là "thoát ngay khi được bảo dừng", không cần `time.sleep()` và không phải chờ hết giấc ngủ mới thoát.

Hai chu kỳ lồng nhau: kiểm tra phiên mỗi 5 giây, ghi nhịp mỗi 30 giây. Ghi nhịp là một lệnh ghi vào CSDL, đắt hơn lệnh đọc, và trang chủ chỉ cần biết "có hoạt động trong 90 giây gần đây không" (`SESSION_ONLINE_SECONDS`), nên không cần ghi dày hơn.

**Vì sao thưa dần khi lỗi.** Mỗi lần `MyDatabase` không kết nối được, nó ghi vài dòng lỗi vào nhật ký. Hỏi lại mỗi 5 giây trong lúc mất mạng cả buổi sẽ làm đầy tệp nhật ký. Khoảng chờ tăng gấp đôi sau mỗi lần lỗi và dừng ở 5 phút; kết nối lại được thì trở về 5 giây.

### Dòng 131–152 — `_check()` và `_beat()`

```python
    def _check(self) -> Optional[str]:
        """Trạng thái của phiên theo CSDL; None nếu không hỏi được (không được coi là hết hiệu lực)."""
        try:
            result = self._database.check_session(self._token)  # ◄ lệnh CSDL, chạy trên luồng nền
        except Exception as exc:  # pylint: disable=broad-except
            # Không ghi str(exc): thông báo của ODBC có thể chứa câu lệnh SQL
            logger.warning("Không kiểm tra được phiên đăng nhập (%s)", type(exc).__name__)  # ◄ chỉ ghi tên loại lỗi
            return None                                         # ◄ None = không hỏi được
        if not isinstance(result, dict) or result.get("success") is not True:  # ◄ kết quả lạ hoặc `success=False` (mất kết nối, máy chủ bận)
            return None
        state = result.get("state")
        return state if isinstance(state, str) and state else None  # ◄ chỉ nhận chuỗi khác rỗng; thiếu khóa `state` cũng coi là không hỏi được

    def _beat(self) -> None:
        """Ghi nhịp hoạt động. Lỗi ở đây không ảnh hưởng tới việc kiểm tra phiên."""
        touch = getattr(self._database, "touch_session", None)  # ◄ dịch vụ CSDL không có hàm ghi nhịp thì bỏ qua
        if not callable(touch):
            return
        try:
            touch(self._token)                                  # ◄ kết quả không cần đọc: thất bại thì lần sau ghi lại
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("Không ghi được nhịp hoạt động của phiên (%s)", type(exc).__name__)
```

`_check()` chỉ trả về một trạng thái khi mọi thứ rõ ràng: lời gọi không ném lỗi, kết quả là dict, `success` đúng bằng `True`, và `state` là chuỗi khác rỗng. Mọi trường hợp còn lại trả `None`. Đây là chốt bảo đảm người dùng không bị đăng xuất vì một lỗi mạng hay một kết quả sai dạng.

`_beat()` tách riêng và tự bắt lỗi để việc ghi nhịp hỏng (ví dụ CSDL chưa có bảng `AuthSessionActivity`) không ảnh hưởng tới việc kiểm tra phiên.

### Dòng 154–160 — `_deliver()`: báo về cửa sổ chính

```python
    # ------------------------------------------------------------------ luồng giao diện
    def _deliver(self, state: str) -> None:
        """Chạy trên luồng giao diện. Đã stop() (người dùng vừa tự đăng xuất) thì không báo nữa."""
        if self._stopped.is_set():                              # ◄ giữa lúc luồng nền gửi lời báo và lúc tới lượt, người dùng đã tự đăng xuất
            return
        self._stopped.set()                                     # ◄ đánh dấu đã dừng TRƯỚC khi gọi, để `running` trả False trong lúc `on_invalid` chạy
        self._on_invalid(state)                                 # ◄ `App._on_session_invalid(generation, state)`
```

Hàm này chạy trên luồng giao diện vì được gửi qua `post`. Phép kiểm tra ở dòng 157 chặn một lời báo thừa: người dùng bấm Đăng xuất đúng lúc CSDL vừa trả lời "phiên đã bị thu hồi" thì chỉ thấy màn hình đăng nhập, không thấy thêm hộp thoại "bị đăng xuất từ xa".

**Tóm tắt luồng chạy**

- Đăng nhập xong: `App._start_session_watch()` tạo `SessionWatcher` và gọi `start()`.
- Luồng nền hỏi CSDL ngay, ghi nhịp ngay, rồi lặp: hỏi mỗi 5 giây, ghi nhịp mỗi 30 giây.
- CSDL không trả lời: giữ nguyên phiên, thử lại thưa dần.
- CSDL trả lời một trạng thái khác `ACTIVE`: gửi `_deliver(state)` về luồng giao diện rồi kết thúc luồng. `_deliver()` gọi `App._on_session_invalid()`.
- Người dùng tự đăng xuất hoặc thoát: `App._stop_session_watch()` gọi `stop()`; luồng nền thoát ở lần `wait()` kế tiếp.

**Lưu ý khi sửa tệp này**

- Không coi `None` của `_check()` là phiên hết hiệu lực. Bộ kiểm thử `tests/test_login_sessions.py` (`test_database_failure_never_logs_the_user_out`) giữ điều này.
- Không gọi `on_invalid` thẳng từ luồng nền: hàm đó hủy các trang giao diện, phải chạy trên luồng giao diện.
- Đổi chu kỳ thì sửa ở `utils/constants.py` (`SESSION_CHECK_SECONDS`, `SESSION_HEARTBEAT_SECONDS`, `SESSION_ONLINE_SECONDS`). Giữ `SESSION_ONLINE_SECONDS` lớn hơn hai lần `SESSION_HEARTBEAT_SECONDS`, nếu không một nhịp đến trễ sẽ làm phiên đang mở bị hiện thành "không mở phần mềm".
- Thêm trạng thái mới trong `check_session()` thì thêm câu báo vào `SESSION_END_MESSAGES`.
