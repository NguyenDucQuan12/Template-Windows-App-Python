# Lớp truy cập CSDL (MyDatabase)

Tệp này là cửa ngõ duy nhất giữa phần mềm và cơ sở dữ liệu SQL Server của chính ứng dụng: tài khoản, hồ sơ,
liên kết Google/Facebook, phiên đăng nhập, mã OTP và thông báo của chuông. Mọi màn hình (đăng nhập, quản lý tài khoản, trò chuyện) và
các tác vụ lập lịch đều đi qua lớp `MyDatabase` ở đây, không tự viết SQL. Vì nó quyết định ai được đăng nhập và
dữ liệu có bị ghi dở hay không, đây là tệp trọng yếu về bảo mật và toàn vẹn dữ liệu.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/database_service.py`](../../src/services/database_service.py) | 1938 | Lớp `MyDatabase`: gọi stored procedure trong danh sách cho phép, quản lý phiên đăng nhập, OTP, đổi quyền; trả kết quả theo một dict chuẩn |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/services/database_service.py`

**Vai trò.** Tệp định nghĩa lớp `MyDatabase` (kế thừa `DatabaseConcurrencyMixin` ở `src/utils/db_concurrency.py`)
cùng các hàm kiểm tra dữ liệu đầu vào. `src/main.py` tạo MỘT đối tượng dùng chung bằng
`MyDatabase.from_settings(...)` (và tạo lại khi người dùng lưu cấu hình kết nối mới) rồi truyền cho mọi trang
(`src/gui/login_gui.py`, `src/gui/home_window.py`, `src/gui/chat_window.py`), cho bộ xác thực
`src/services/auth_adapter.py` và cho các tác vụ lập lịch `src/schedule_work/builtin_tasks.py`;
`src/gui/db_setup_dialog.py` tạo một đối tượng tạm để thử kết nối. Tệp dựa vào `pyodbc`, vào bộ stored procedure
trong `docs/database/10…25_*.sql`, vào `src/services/hash.py` (băm mật khẩu) và `src/core/env.py` (đọc `DB_USER`,
`DB_PASSWORD`) và `src/services/secret_store.py` (lấy `OTP_HMAC_KEY`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import | 1–24 | Nạp thư viện chuẩn, `pyodbc` và các mô-đun của dự án |
| `pyodbc.pooling`, `logger`, `UNSET`, `DatabaseError` | 27–38 | Bật hồ kết nối ODBC, logger, giá trị "không truyền", ngoại lệ riêng |
| `PROCEDURES` | 40–62 | Danh sách cho phép: tên stored procedure và tên tham số |
| `ERRORS` | 64–99 | Đổi số lỗi SQL Server sang mã ngắn + câu tiếng Việt |
| `_text()`, `_optional()`, `_email()`, `_user_id()` | 101–148 | Kiểm tra chuỗi, email, mã người dùng trước khi gửi xuống CSDL |
| `_who()`, `_positive()`, `_dob()`, `_utc()` | 151–203 | Chọn UserId hay email, kiểm tra số nguyên dương, ngày sinh, đổi giờ về UTC |
| `_token_hash()`, `_odbc_value()` | 206–224 | Băm token, bọc giá trị chuỗi kết nối |
| `_DEVICE_INFO_WITH_ADDRESS`, `_ACTIVITY_UNAVAILABLE_CODES`, `_ACTIVITY_RETRY_SECONDS` | 226–236 | Biểu thức SQL nối địa chỉ IP vào mô tả thiết bị; hai hằng số của bảng ghi nhịp hoạt động |
| `_NOTIFICATION_UNAVAILABLE_CODES` … `_NOTIFICATION_READ_BATCH` | 237–249 | Hằng số của bảng lưu thông báo `dbo.UserNotifications` |
| `_error()`, `_notification_fields()`, `_otp_hmac_key()` | 252–296 | Dict lỗi chuẩn, chuẩn hóa nội dung thông báo, khóa HMAC của OTP |
| `MyDatabase.__init__()` | 299–358 | Dựng chuỗi kết nối ODBC, chọn cách đăng nhập SQL Server |
| `from_settings()`, `check_connection()`, `test_connection()` | 360–399 | Tạo từ cấu hình; thử kết nối (hai mức chi tiết) |
| `_connect()`, `_close()` | 401–426 | Mở một kết nối có hạn thời gian; đóng tài nguyên an toàn |
| `_cursor()` bản cũ (đã chú thích hết) | 428–460 | Bản lưu để tham khảo; bản đang chạy nằm ở lớp cha |
| `_transaction()`, `_read_sets()` | 462–489 | Mở giao dịch do Python quản lý; đọc hết mọi tập kết quả |
| `_success()`, `_failure()` | 491–532 | Dựng dict kết quả thành công / thất bại |
| `_execute_query()` | 534–567 | Chạy một câu SQL có tham số, không bao giờ ném lỗi CSDL ra ngoài |
| `_call()`, `_check_connection()` | 569–586 | Gọi stored procedure theo tên ngắn; `SELECT 1` |
| `_require_changed()`, `_check_user_exists()` | 588–608 | Hai hàm phụ (hiện chưa nơi nào gọi) |
| `get_user()`, `list_users_page()`, `list_users()` | 610–688 | Đọc một tài khoản; đọc danh sách theo trang / theo offset |
| `get_information_all_user()`, `get_username()` | 690–728 | Đọc toàn bộ tài khoản; lấy tên hiển thị theo email |
| `_hash_password()`, `create_new_user()` | 730–762 | Băm mật khẩu; đăng ký tài khoản nội bộ |
| `update_user_profile()` | 764–785 | Sửa hồ sơ, phân biệt "không đổi" với "xóa giá trị" |
| `activate_user()`, `set_user_status()`, `change_email_user()`, `delete_account()` | 787–821 | Khóa/mở, ghi chú trạng thái, đổi email, xóa tài khoản |
| `get_local_credentials()`, `get_password_salt_password_privilege_user()` | 823–857 | Lấy hash/salt để kiểm tra mật khẩu ở phía Python |
| `record_local_login()`, `update_last_login_at()`, `login_local()` | 859–911 | Ghi nhận đăng nhập; đăng nhập trọn gói bằng email + mật khẩu |
| `update_password_user()` | 913–937 | Đặt mật khẩu mới có kiểm tra `AuthVersion` |
| `_provider()`, `resolve_or_register_external_user()` | 939–985 | Đăng nhập/đăng ký bằng Google, Facebook |
| `link_external_account()`, `link_google_account()`, `unlink_external_account()` | 987–1021 | Thêm/bỏ liên kết tài khoản ngoài |
| `_lock_user()` | 1023–1057 | Xin khóa ứng dụng rồi khóa dòng `Users` trong giao dịch |
| `change_role_user()` | 1059–1103 | Đổi quyền và vô hiệu hóa mọi phiên cũ |
| `create_session_by_email()` | 1105–1166 | Cấp token phiên đăng nhập (CSDL chỉ lưu mã băm) |
| `get_user_by_session()` | 1168–1208 | Tra người dùng từ token; chỉ nhận phiên còn hiệu lực |
| `revoke_session()`, `revoke_all_sessions_by_email()`, `revoke_session_by_id()` | 1210–1267 | Thu hồi một phiên / mọi phiên |
| `list_sessions_by_email()` | 1269–1297 | Liệt kê phiên đang sống của một tài khoản |
| `_activity_usable()`, `_note_activity_result()` | 1299–1318 | Bỏ qua bảng ghi nhịp hoạt động trong 10 phút khi CSDL chưa có bảng đó |
| `check_session()` | 1320–1356 | Phiên còn dùng được không, kèm lý do; phần mềm đang mở gọi định kỳ |
| `touch_session()` | 1358–1393 | Ghi nhịp "phiên này đang mở phần mềm" |
| `list_login_sessions()` | 1395–1477 | Phiên đăng nhập của mọi tài khoản hoặc một tài khoản, kèm thiết bị, trạng thái, lần hoạt động cuối |
| `cleanup_expired_sessions()` | 1479–1497 | Dọn phiên cũ |
| `_notifications_unavailable()`, `_note_notification_result()` | 1499–1524 | Bỏ qua bảng lưu thông báo trong 10 phút khi CSDL chưa có bảng đó |
| `save_notification()` | 1526–1571 | Ghi một thông báo của tài khoản đang đăng nhập; trùng mã thì cập nhật |
| `list_notifications()` | 1573–1630 | Đọc lịch sử thông báo, hoặc chỉ các thay đổi từ lần hỏi trước |
| `mark_notifications_read()` | 1632–1663 | Đánh dấu đã đọc một số thông báo hoặc tất cả |
| `send_notification()` | 1665–1717 | Gửi thông báo cho tài khoản khác, cho một nhóm quyền hoặc cho mọi tài khoản |
| `resolve_notifications()`, `purge_notifications()` | 1719–1753 | Đánh dấu đã đọc cho mọi người nhận; xóa thông báo quá hạn giữ |
| `list_own_login_devices()` | 1755–1782 | Lịch sử đăng nhập của chính tài khoản đang giữ phiên |
| `_otp_digest()`, `update_otp_and_time_expired()`, `get_otp_and_expired_time()`, `verify_and_consume_otp()` | 1784–1930 | Lưu OTP dạng HMAC, kiểm tra và "tiêu" OTP |
| Khối `if __name__ == '__main__'` | 1932–1938 | Chạy thử nhanh khi mở thẳng tệp |

**Bảy ý cần nắm trước khi đọc từng dòng**

1. **Mỗi thao tác là một kết nối ngắn.** Lớp không giữ kết nối mở. Mỗi lần gọi hàm, nó xin một "lượt" (semaphore,
   mặc định tối đa 4 lượt cùng lúc), mở kết nối, chạy SQL, đóng kết nối rồi trả lượt. Phần xin lượt/mở/đóng nằm
   trong `_cursor()` của lớp cha (`src/utils/db_concurrency.py`); hồ kết nối của ODBC làm việc mở lại rất rẻ.
2. **Dict kết quả chuẩn.** Mọi hàm công khai trả về dict có đủ 7 khóa: `success` (True/False), `code` (`'OK'` hoặc
   mã lỗi ngắn như `'NOT_FOUND'`, `'BUSY'`), `message` (câu tiếng Việt hiển thị được), `data` (list các tuple của
   tập kết quả đầu tiên), `columns` (tên cột), `records` (cùng dữ liệu, mỗi dòng là một dict), `result_sets` (mọi
   tập kết quả). Lỗi CSDL không bị ném ra ngoài mà thành `success=False`. Hàm chỉ ném ngoại lệ khi NGƯỜI GỌI
   truyền sai (`ValueError`, `TypeError`) và ở vài chỗ ghi rõ (`DatabaseError`).
3. **Không bao giờ nối giá trị vào chuỗi SQL.** Tên procedure và tên tham số lấy từ dict cố định `PROCEDURES`;
   mọi giá trị đi qua dấu `?` (tham số ODBC). Trình điều khiển gửi câu lệnh và giá trị tách rời nhau nên thứ
   người dùng gõ vào không bao giờ được SQL Server hiểu là lệnh. Đó là cách chặn SQL injection tận gốc.
4. **Hai kiểu giao dịch (transaction).** (a) Stored procedure tự mở/đóng giao dịch bên trong và từ chối chạy nếu
   kết nối đang có giao dịch (`THROW 51102`), nên `_call()` gọi chúng ở chế độ autocommit. (b) Các câu SQL viết
   thẳng trong tệp này (phiên đăng nhập, OTP, đổi quyền) chạy trong giao dịch do Python quản lý qua
   `self._transaction()`: không lỗi thì COMMIT, có lỗi thì ROLLBACK toàn bộ, không bao giờ ghi dở.
5. **Hai lớp khóa.** Mọi thao tác GHI vào tài khoản (trong procedure lẫn trong `_lock_user()`) trước hết xin khóa
   ứng dụng tên `UserManagement.Write` bằng `sp_getapplock`, nên trên toàn hệ thống chỉ một thao tác ghi tài
   khoản chạy tại một thời điểm. Sau đó `_lock_user()` đọc dòng `Users` kèm `WITH(UPDLOCK,HOLDLOCK)` để không ai
   sửa được dòng đó cho tới khi giao dịch kết thúc.
6. **`AuthVersion` – số phiên bản xác thực.** Cột `Users.AuthVersion` tăng 1 mỗi khi thông tin bảo mật đổi (đặt
   mật khẩu, khóa/mở tài khoản, đổi email, đổi quyền, thêm/bỏ liên kết). Phiên đăng nhập và OTP ghi lại số này
   lúc tạo; số không còn khớp thì chúng tự mất hiệu lực. Các hàm nhận `expected_auth_version` dùng nó như "vé
   kiểm tra": dữ liệu đổi giữa lúc kiểm tra mật khẩu và lúc ghi thì bị từ chối (`AUTH_CHANGED`).
7. **Ba kiểu băm cho ba loại bí mật.** Mật khẩu: scrypt + salt (`src/services/hash.py`), cố ý chậm. Token phiên:
   SHA-256 (token đã ngẫu nhiên 256 bit nên băm nhanh là đủ). OTP: HMAC-SHA256 với khóa bí mật nằm ngoài CSDL.
   CSDL không bao giờ chứa mật khẩu, token hay OTP ở dạng gốc.

### Dòng 1–24 — Docstring đầu tệp và import

```python
"""
Lớp truy cập SQL Server cho Users / UserProfiles / UserExternalLogin.
"""
from __future__ import annotations    # ◄ hoãn việc tính chú thích kiểu (type hint) tới khi cần; ở tệp này gần như vô hại
from datetime import date, datetime, timezone    # ◄ kiểu ngày/giờ: kiểm tra ngày sinh, đưa giờ của CSDL về UTC, tính thời lượng còn lại của OTP
import hashlib    # ◄ SHA-256: băm token phiên, và là hàm băm bên trong HMAC của OTP
import hmac    # ◄ HMAC (băm có khóa bí mật) và phép so sánh "thời gian hằng định"
import logging    # ◄ ghi nhật ký lỗi
import re    # ◄ biểu thức chính quy: kiểm tra dạng email, tách số lỗi khỏi thông báo ODBC
import secrets    # ◄ bộ sinh ngẫu nhiên an toàn mật mã (tạo token phiên)
import time    # ◄ `time.monotonic()`: hẹn lúc thử lại bảng ghi nhịp hoạt động của phiên
import uuid    # ◄ sinh mã ngẫu nhiên: mã lỗi để tra log, mã từng lần phát OTP
import pyodbc    # ◄ thư viện nối Python với SQL Server qua trình điều khiển ODBC

# Mở comment 3 dòng bên dưới mỗi khi test (Chạy trực tiếp hàm if __main__)
# import os,sys
# PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# sys.path.append(PROJECT_DIR)
from core.env import env_secret, env_text    # ◄ đọc biến môi trường/tệp .env; env_secret còn giải mã giá trị dạng "dpapi:..."
from services.hash import Hash    # ◄ băm và kiểm tra mật khẩu bằng scrypt (src/services/hash.py)
from services.secret_store import get_secret    # ◄ kho khóa bí mật: tìm một khóa trong .env, kho của người dùng, kho của máy, kho nhúng trong exe
from utils.constants import LIST_PERMISSION    # ◄ danh sách quyền hợp lệ ("Admin", "User", "Guest") khai báo ở utils/constants.py
from utils.utils import get_odbc_drivers_for_sql_server    # ◄ tên các "ODBC Driver nn for SQL Server" đang cài, xếp theo số bản
# ◄ lớp cha giới hạn số kết nối đồng thời, kèm hai ngoại lệ "hết lượt chờ" và "mở kết nối lồng nhau"
from utils.db_concurrency import DatabaseConcurrencyMixin, DatabaseCapacityTimeout, DatabaseReentrantCall
```

**Vì sao viết như vậy.** Các dòng `from core...`, `from services...`, `from utils...` giả định thư mục `src` nằm
trong `sys.path` (đúng khi chạy `src/main.py`). Nếu mở thẳng tệp này để thử, Python chỉ biết thư mục
`src/services`, nên tác giả để sẵn ba dòng 16–18: bỏ dấu `#` là thư mục `src` được thêm vào đường tìm mô-đun.

### Dòng 27–38 — Hồ kết nối ODBC, logger, `UNSET`, `DatabaseError`

```python
# Bật cơ chế tái sử dụng kết nối của ODBC.
# Theo tài liệu Microsoft, việc bật pooling sẽ giúp cải thiện hiệu suất khi làm việc với ODBC.
# Và phải thiết lập pyodbc.pooling phải được thực hiện trước kết nối đầu tiên của tiến trình
pyodbc.pooling = True    # ◄ "hồ kết nối": đóng kết nối thực ra là trả nó về hồ, lần mở sau lấy lại gần như tức thì

# Thiết lập logger cho database_service
logger = logging.getLogger(__name__)    # ◄ logger tên "services.database_service"; ghi ra đâu do phần cấu hình log quyết định
UNSET = object()  # Phân biệt: bỏ qua trường với chủ ý gán NULL.    # ◄ "lính canh": một đối tượng duy nhất, chỉ so bằng `is`


class DatabaseError(RuntimeError):    # ◄ ngoại lệ riêng của tầng CSDL, thông báo đã làm sạch
    """Lỗi cấu hình/dữ liệu; không chứa SQL hay thông tin kết nối."""
```

**Vì sao viết như vậy.**
- `pyodbc.pooling` chỉ có tác dụng nếu đặt TRƯỚC kết nối đầu tiên của tiến trình, nên nó nằm ở mức mô-đun (chạy
  ngay khi tệp được import). Giá trị mặc định của pyodbc vốn đã là `True`; dòng này ghi rõ ý định để không ai vô
  tình tắt. Vì lớp này mở/đóng kết nối cho từng thao tác, tắt pooling sẽ làm mỗi thao tác phải bắt tay lại với
  máy chủ (chậm hơn nhiều lần).
- `UNSET` giải bài toán "ba trạng thái" ở `update_user_profile()`: không truyền (`UNSET`) = giữ nguyên, truyền
  `None` = xóa giá trị, truyền chuỗi = ghi giá trị mới. Chỉ dùng `None` thì không phân biệt được hai ý đầu.

### Dòng 40–62 — `PROCEDURES`: danh sách stored procedure được phép gọi

```python
# Danh sách stored procedures và tham số được whitelist, chỉ gọi các procedure này để tránh SQL injection.
PROCEDURES = {    # ◄ khóa = tên ngắn dùng trong Python; giá trị = (tên procedure, các tên tham số theo thứ tự truyền)
    'get'       : ('usp_User_Get', ('UserId', 'Email')),    # ◄ đọc một tài khoản kèm các liên kết Google/Facebook
    'list'      : ('usp_User_List', ('UserId', 'Email', 'PageNumber', 'PageSize')),    # ◄ đếm tổng và lấy một trang tài khoản
    # ◄ đăng ký tài khoản nội bộ: tạo dòng Users (chưa kích hoạt, quyền User) và dòng UserProfiles
    'register'  : ('usp_User_RegisterLocal', ('Email', 'UserName', 'PasswordHash', 'PasswordSalt',
                'FullName', 'PhoneNumber', 'DateOfBirth', 'Address', 'AvatarUrl')),
    # @AccountEmail của procedure đã ngừng dùng (bị bỏ qua) nên không truyền.
    # ◄ đăng nhập bằng Google/Facebook; người hoàn toàn mới thì được tạo tài khoản chờ duyệt
    'external'  : ('usp_User_LoginExternal', ('Provider', 'ProviderUserId',
                'ProviderEmail', 'UserName', 'FullName', 'PhoneNumber', 'DateOfBirth', 'Address', 'AvatarUrl')),
    # ◄ sửa hồ sơ: mỗi trường X đi kèm cờ SetX (1 = ghi, 0 = giữ nguyên)
    'profile'   : ('usp_User_UpdateProfile', ('UserId', 'Email', 'UserName', 'FullName',
                'SetFullName', 'PhoneNumber', 'SetPhoneNumber', 'DateOfBirth', 'SetDateOfBirth',
                'Address', 'SetAddress', 'AvatarUrl', 'SetAvatarUrl')),
    'delete'    : ('usp_User_Delete', ('UserId', 'Email')),    # ◄ xóa hẳn tài khoản (khóa ngoại CASCADE xóa theo hồ sơ, phiên, OTP)
    # ◄ gắn một định danh Google/Facebook vào tài khoản đang có
    'link'      : ('usp_User_LinkExternal', ('UserId', 'Provider', 'ProviderUserId', 'ProviderEmail')),
    'unlink'    : ('usp_User_UnlinkExternal', ('UserId', 'Provider', 'ProviderUserId')),    # ◄ gỡ một liên kết ngoài
    'activate'  : ('usp_User_Activate', ('UserId', 'Email')),    # ◄ kích hoạt: IsActivate = 1
    'deactivate': ('usp_User_Deactivate', ('UserId', 'Email')),    # ◄ khóa: IsActivate = 0
    'status'    : ('usp_User_SetStatus', ('Status', 'UserId', 'Email')),    # ◄ ghi chú trạng thái (không liên quan khóa/mở)
    'email'     : ('usp_User_ChangeEmail', ('NewEmail', 'UserId', 'Email')),    # ◄ đổi email đăng nhập
    'credentials': ('usp_User_GetLocalCredentials', ('Email',)),    # ◄ lấy hash/salt để Python tự so mật khẩu
    'login'     : ('usp_User_RecordLocalLogin', ('UserId', 'ExpectedAuthVersion')),    # ◄ ghi nhận đăng nhập bằng mật khẩu thành công
    # ◄ đặt mật khẩu mới (hash + salt do Python băm sẵn)
    'password'  : ('usp_User_SetPassword', ('UserId', 'PasswordHash', 'ExpectedAuthVersion', 'PasswordSalt')),
}
```

Vì sao cần một "danh sách cho phép": hàm `_call()` (dòng 569) chỉ nhận tên ngắn ở cột trái rồi tự ghép câu
`EXEC dbo.<tên> @ThamSo=?`. Tên procedure và tên tham số vì thế luôn là hằng do lập trình viên viết; không có đường
nào để chuỗi do người dùng nhập trở thành một phần của câu lệnh. `('Email',)` có dấu phẩy cuối vì bộ (tuple) một
phần tử trong Python bắt buộc viết như vậy.

Bảng dưới tóm tắt từng procedure (đọc từ `docs/database/10…24_*.sql`). "Dòng hồ sơ" là một dòng 19 cột: `UserId,
UserName, Email, FullName, PhoneNumber, DateOfBirth, Address, AvatarUrl, IsActivate, ActivatedAt, Privilege, Status,
CreatedAt, UpdatedAt, LastLoginAt, ProfileCreatedAt, ProfileUpdatedAt, AuthVersion, HasLocalPassword` — không bao
giờ có hash hay salt mật khẩu.

| Khóa | Tệp SQL | Kết quả trả về | Số lỗi có thể THROW |
|---|---|---|---|
| `get` | `10_proc_user_get.sql` | Tập 1: một dòng hồ sơ. Tập 2: các liên kết ngoài (`Provider, ProviderUserId, ProviderEmail, CreatedAt, UpdatedAt`) | 51100, 51117 |
| `list` | `11_proc_user_list.sql` | Tập 1: một dòng `TotalRows`. Tập 2: một trang dòng hồ sơ, tài khoản mới tạo xếp trước | 51101, 51117 |
| `register` | `12_proc_user_register_local.sql` | Dòng hồ sơ vừa tạo | 51102, 51103, 51105, 51106, 51107, 51108 |
| `external` | `13_proc_user_login_external.sql` | Một dòng: `result_code` + `UserId, UserName, Email, FullName, Privilege, IsActivate, Provider, ProviderUserId, AuthVersion` | 51100, 51102, 51103, 51105, 51108, 51109 |
| `profile` | `14_proc_user_update_profile.sql` | Dòng hồ sơ sau khi sửa | 51100, 51102, 51103, 51108, 51110, 51117 |
| `delete` | `15_proc_user_delete.sql` | `UserId, Email, UserName, Deleted` | 51100, 51102, 51103, 51117 |
| `link` | `16_proc_user_link_external.sql` | Một dòng: `result_code, UserId, Provider, ProviderUserId, ProviderEmail, AuthVersion` | 51102, 51103, 51109 |
| `unlink` | `17_proc_user_unlink_external.sql` | `result_code` + dòng hồ sơ (khi gỡ được) | 51102, 51103, 51109, 51118 |
| `activate` / `deactivate` | `18_…activate.sql` / `24_…deactivate.sql` | Dòng hồ sơ; `AuthVersion` tăng 1 nếu trạng thái thật sự đổi | 51100, 51102, 51103, 51117 |
| `status` | `19_proc_user_set_status.sql` | Dòng hồ sơ; không đổi `AuthVersion` | 51100, 51102, 51103, 51117 |
| `email` | `20_proc_user_change_email.sql` | Dòng hồ sơ; `AuthVersion` tăng 1 | 51100, 51102, 51103, 51104, 51105, 51106, 51117 |
| `credentials` | `21_proc_user_get_local_credentials.sql` | 0 hoặc 1 dòng: `UserId, Email, PasswordHash, PasswordSalt, IsActivate, AuthVersion` | 51117 |
| `login` | `22_proc_user_record_local_login.sql` | Dòng hồ sơ; cập nhật `LastLoginAt` | 51100, 51102, 51103, 51104, 51115 |
| `password` | `23_proc_user_set_password.sql` | Dòng hồ sơ; `AuthVersion` tăng 1 | 51100, 51102, 51103, 51104, 51115, 51116 |

### Dòng 64–99 — `ERRORS`: đổi số lỗi SQL Server sang thông báo tiếng Việt

```python
# Chỉ đưa thông báo đã định nghĩa ra ngoài, không trả nguyên lỗi ODBC.
ERRORS = {    # ◄ khóa = số lỗi của SQL Server; giá trị = (mã ngắn cho chương trình, câu hiển thị cho người dùng)
    51100: ('NOT_FOUND', 'Không tìm thấy tài khoản.'),    # ◄ không có tài khoản khớp UserId/Email (hầu hết procedure)
    51101: ('INVALID_PAGE', 'Thông tin phân trang không hợp lệ.'),    # ◄ usp_User_List: trang < 1 hoặc số dòng ngoài 1..200
    51102: ('TRANSACTION_MODE', 'Cấu hình transaction chưa phù hợp.'),    # ◄ procedure ghi bị gọi khi kết nối đang có giao dịch mở
    51103: ('BUSY', 'Hệ thống đang bận; vui lòng thử lại.'),    # ◄ chờ khóa 'UserManagement.Write' quá 10 giây
    51104: ('ACCOUNT_INACTIVE', 'Tài khoản chưa kích hoạt hoặc đã bị vô hiệu hóa.'),    # ◄ IsActivate = 0
    51105: ('INVALID_EMAIL', 'Email không hợp lệ.'),    # ◄ email rỗng hoặc không có dạng a@b.c
    51106: ('EMAIL_EXISTS', 'Email đã có tài khoản.'),    # ◄ đăng ký hoặc đổi sang email của người khác
    51107: ('MISSING_DATA', 'Thiếu thông tin đăng ký bắt buộc.'),    # ◄ thiếu tên hiển thị, họ tên hoặc hash mật khẩu
    51108: ('INVALID_DOB', 'Ngày sinh không được ở tương lai.'),    # ◄ so với ngày hiện tại (UTC) của máy chủ SQL
    51109: ('INVALID_PROVIDER', 'Thông tin tài khoản bên ngoài không hợp lệ.'),    # ◄ không phải google/facebook, hoặc thiếu định danh
    51110: ('INVALID_NAME', 'Tên hiển thị không được rỗng.'),    # ◄ usp_User_UpdateProfile nhận tên toàn khoảng trắng
    51111: ('EXTERNAL_IN_USE', 'Tài khoản bên ngoài đã thuộc người khác.'),    # ◄ dự phòng: bộ SQL hiện tại trả result_code, không THROW số này
    51112: ('LINK_NOT_FOUND', 'Không tìm thấy liên kết.'),    # ◄ dự phòng, như trên
    51113: ('LAST_LOGIN_METHOD', 'Không thể xóa phương thức đăng nhập cuối cùng.'),    # ◄ dự phòng, như trên
    51115: ('AUTH_CHANGED', 'Thông tin xác thực đã thay đổi; hãy xác thực lại.'),    # ◄ AuthVersion khác giá trị người gọi kỳ vọng
    51116: ('INVALID_HASH', 'Hash mật khẩu không hợp lệ.'),    # ◄ usp_User_SetPassword nhận hash rỗng
    51117: ('AMBIGUOUS_EMAIL', 'Email khớp nhiều tài khoản; cần kiểm tra dữ liệu.'),    # ◄ một email trùng hơn một dòng Users
    # usp_User_UnlinkExternal: số dòng bị xóa/cập nhật khác dự kiến -> procedure tự hủy giao dịch
    # ◄ thường là liên kết hoặc tài khoản vừa bị sửa/xóa ở nơi khác
    51118: ('UNEXPECTED_ROWS', 'Dữ liệu vừa bị thay đổi ở nơi khác; hãy tải lại rồi thử lại.'),
    2601: ('DUPLICATE', 'Dữ liệu đã tồn tại.'),    # ◄ lỗi hệ thống: trùng chỉ mục duy nhất
    2627: ('DUPLICATE', 'Dữ liệu đã tồn tại.'),    # ◄ lỗi hệ thống: trùng khóa chính / ràng buộc UNIQUE
    547: ('RELATED_DATA', 'Dữ liệu liên quan không cho phép thao tác này.'),    # ◄ lỗi hệ thống: vi phạm khóa ngoại hoặc CHECK
    208: ('MISSING_SCHEMA', 'Thiếu bảng; kiểm tra script cài đặt.'),    # ◄ lỗi hệ thống: "Invalid object name"
    229: ('PERMISSION_DENIED', 'Tài khoản kết nối CSDL chưa được cấp quyền cho thao tác này.'),    # ◄ lỗi hệ thống: "permission was denied on the object"
    2812: ('MISSING_PROCEDURE', 'Chưa cài đủ procedure cần thiết.'),    # ◄ lỗi hệ thống: "Could not find stored procedure"
    51300: ('INVALID_OTP_EXPIRY', 'Hạn OTP phải ở tương lai và không quá 15 phút.'),    # ◄ THROW trong SQL của hàm lưu OTP (dòng 1516)
    1205: ('BUSY', 'Giao dịch bị xung đột; vui lòng thử lại.'),    # ◄ lỗi hệ thống: giao dịch bị chọn làm "nạn nhân" deadlock
    # Module Chatbot (docs/database/41_proc_chatbot_resolve_session.sql).
    # Procedure do server chatbot gọi, app không gọi trực tiếp; khai báo để thông báo lỗi đồng nhất.
    52000: ('SESSION_INVALID', 'Phiên đăng nhập không hợp lệ hoặc đã hết hạn.'),    # ◄ token sai/hết hạn/đã thu hồi
    52001: ('TOKEN_HASH_REQUIRED', 'Thiếu mã phiên đăng nhập.'),    # ◄ không truyền mã băm token
    59001: ('MIGRATION_ORDER', 'CSDL chưa cài đủ script; liên hệ quản trị viên.'),    # ◄ dành cho script cài thêm bảng chạy sai thứ tự
    59002: ('MIGRATION_CONFLICT', 'CSDL có đối tượng trùng tên; liên hệ quản trị viên.'),    # ◄ dành cho script cài gặp đối tượng trùng tên
}
```

Bảng này được dùng ở đúng một nơi: `_failure()` (dòng 504). Hàm đó tìm số lỗi trong thông báo ODBC, tra bảng, rồi
chỉ trả ra `code` và `message` ở đây. Số lỗi nào KHÔNG có trong bảng đều thành `DATABASE_ERROR` – "Không thể xử lý
cơ sở dữ liệu." (ví dụ lỗi đăng nhập 18456, hết thời gian truy vấn). Khi thêm
một `THROW` mới trong SQL, phải thêm một dòng ở đây thì người dùng mới thấy câu báo lỗi cụ thể.

### Dòng 101–122 — `_text()` và `_optional()`: kiểm tra chuỗi trước khi gửi xuống CSDL

```python
def _text(value, name, maximum, *, strip=True):    # ◄ kiểm tra một chuỗi BẮT BUỘC; dấu * buộc viết rõ strip=... khi gọi
    """
    Check chuỗi text không rỗng, không chứa null, và không vượt quá giới hạn UTF-16 code units.
    """
    if not isinstance(value, str):    # ◄ số, None, bytes... đều bị từ chối, không tự ép kiểu
        raise ValueError(f'{name} phải là chuỗi')    # ◄ `name` là tên trường bằng tiếng Việt để câu báo lỗi dễ hiểu

    value = value.strip() if strip else value    # ◄ mặc định cắt khoảng trắng hai đầu; mật khẩu/token/OTP gọi strip=False để giữ nguyên

    # NVARCHAR(n) tính theo UTF-16 code units; emoji có thể chiếm hai đơn vị.
    # ◄ ba lý do loại: chuỗi rỗng; có ký tự NUL; dài hơn số "đơn vị UTF-16" mà cột NVARCHAR(maximum) chứa được
    if not value or '\x00' in value or len(value.encode('utf-16-le')) // 2 > maximum:
        raise ValueError(f'{name} rỗng hoặc vượt giới hạn {maximum}')
    return value    # ◄ trả chuỗi đã chuẩn hóa để nơi gọi dùng tiếp


def _optional(value, name, maximum):    # ◄ như _text() nhưng cho trường KHÔNG bắt buộc
    """
    Check chuỗi text có thể rỗng hoặc None, nhưng nếu có giá trị thì phải hợp lệ.
    """
    if value is None or (isinstance(value, str) and not value.strip()):    # ◄ None, "" hay toàn khoảng trắng đều là "không có"
        return None    # ◄ None được pyodbc gửi xuống thành NULL
    return _text(value, name, maximum)    # ◄ có giá trị thì phải qua đủ các kiểm tra của _text()
```

**Vì sao viết như vậy.**
- Đo bằng UTF-16: cột `NVARCHAR(200)` chứa 200 "đơn vị" 2 byte, không phải 200 ký tự. `len('a😀')` trong Python là
  2 nhưng `len('a😀'.encode('utf-16-le')) // 2` là 3, vì biểu tượng cảm xúc chiếm hai đơn vị. Đo đúng ở đây thì
  người dùng nhận câu báo "vượt giới hạn" rõ ràng thay vì lỗi cắt chuỗi khó hiểu từ SQL Server.
- Ký tự NUL (`'\x00'`): tầng C của ODBC coi NUL là hết chuỗi, nên chuỗi có NUL có thể bị cắt ngầm. Hàm
  `_otp_digest()` (dòng 1793) còn dùng NUL làm dấu ngăn các trường, nên đầu vào tuyệt đối không được chứa nó.
- Các hàm kiểm tra ở mức mô-đun đều NÉM `ValueError` chứ không trả dict lỗi: truyền sai kiểu là lỗi của mã gọi,
  cần lộ ra sớm lúc viết chương trình.

### Dòng 125–148 — `_email()` và `_user_id()`

```python
def _email(value, *, optional=False):    # ◄ chuẩn hóa email: cắt khoảng trắng, đổi chữ thường, kiểm tra dạng a@b.c
    """
    Check email cơ bản, không thay thế xác minh quyền sở hữu email ở backend.
    """
    if optional and (value is None or value == ''):    # ◄ chế độ không bắt buộc: không truyền thì trả None chứ không báo lỗi
        return None

    value = _text(value, 'Email', 320).lower()    # ◄ 320 = độ dài cột Users.Email; chữ thường để mọi nơi so sánh giống nhau
    # Kiểm tra cơ bản; không thay thế xác minh quyền sở hữu email ở backend.
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):    # ◄ CẢ chuỗi phải có dạng tên@miền.đuôi, không khoảng trắng, đúng một dấu @
        raise ValueError('Email không hợp lệ')
    return value

def _user_id(value):    # ◄ chuẩn hóa mã người dùng (cột Users.UserId VARCHAR(16): 16 ký tự HEX do SQL Server sinh)
    """
    Kiểm tra UserId là chuỗi ASCII tối đa 16 ký tự, có thể rỗng hoặc None.
    """
    if value is None or value == '':    # ◄ không truyền mã -> None, để _who() chuyển sang tìm theo email
        return None

    value = _text(value, 'UserId', 16)    # ◄ phải là chuỗi không rỗng, tối đa 16 ký tự
    if not value.isascii():    # ◄ cột kiểu VARCHAR (1 byte mỗi ký tự): chữ có dấu sẽ bị đổi sai khi gửi xuống
        raise ValueError('UserId phải là chuỗi ASCII tối đa 16 ký tự')
    return value
```

Ví dụ: `_email('  An.Nguyen@Example.COM ')` trả `'an.nguyen@example.com'`; `_email('an@localhost')` ném `ValueError`
vì sau `@` không có dấu chấm. Mỗi stored procedure cũng tự làm lại đúng phép chuẩn hóa này
(`LOWER(LTRIM(RTRIM(@Email)))`), nên Python và SQL luôn hiểu một email theo cùng một cách. Biểu thức chính quy chỉ
kiểm tra HÌNH DẠNG; nó không chứng minh hộp thư có thật hay thuộc về người đang gõ.

### Dòng 151–175 — `_who()` và `_positive()`

```python
def _who(user_id=None, email=None, *, allow_empty=False):    # ◄ "ai?": trả cặp (UserId, email) để chỉ định một tài khoản
    """
    Trả về (user_id, email) đã chuẩn hóa.
    - Nếu user_id hợp lệ thì ưu tiên dùng user_id, bỏ qua email.
    - Nếu user_id không hợp lệ thì dùng email.
    - Nếu cả hai đều không hợp lệ và allow_empty=False thì raise ValueError.

    Hai giá trị này dùng để gọi procedure, không dùng trực tiếp trong SQL.
    """
    uid = _user_id(user_id)    # ◄ None nếu không truyền; ném ValueError nếu có truyền mà sai dạng
    # ID ưu tiên: bỏ qua email kể cả email không hợp lệ, đúng hợp đồng SQL.
    address = None if uid else _email(email, optional=True)    # ◄ đã có UserId thì KHÔNG đụng tới email, kể cả không kiểm tra nó
    if not uid and not address and not allow_empty:    # ◄ thiếu cả hai chỉ được phép khi nơi gọi nói rõ allow_empty=True (liệt kê tất cả)
        raise ValueError('Phải truyền UserId hoặc email')

    return uid, address    # ◄ nhiều nhất một phần tử khác None; thứ tự khớp cặp tham số @UserId, @Email của procedure


def _positive(value, name, maximum=None):    # ◄ kiểm tra số nguyên >= 1 (và <= maximum nếu có)
    """
    Kiểm tra số nguyên dương, có thể giới hạn tối đa.
    """
    # ◄ `type(value) is not int` chặt hơn isinstance: loại cả True/False (bool là lớp con của int) lẫn số thực 5.0
    if type(value) is not int or value < 1 or (maximum is not None and value > maximum):
        raise ValueError(f'{name} phải là số nguyên dương trong giới hạn cho phép')
    return value
```

**Vì sao UserId được ưu tiên tuyệt đối.** Các procedure có cùng quy tắc ("ID không tồn tại không được chuyển sang
tìm một email khác"). Nếu mã cho phép "ID sai thì thử email", một lời gọi nhầm có thể khóa hay xóa NHẦM tài khoản
khác. Ví dụ: `_who('0123456789ABCDEF', 'bất kỳ')` trả `('0123456789ABCDEF', None)`; `_who(None, ' A@B.vn ')` trả
`(None, 'a@b.vn')`; `_who()` ném `ValueError`. Trong docstring, "user_id không hợp lệ" nên hiểu là "không truyền":
truyền một mã sai dạng (dài quá 16 ký tự, có dấu) thì hàm ném lỗi chứ không lặng lẽ chuyển sang email.

### Dòng 178–203 — `_dob()` và `_utc()`: ngày sinh và mốc thời gian

```python
def _dob(value):    # ◄ kiểm tra ngày sinh trước khi gửi vào cột UserProfiles.DateOfBirth (kiểu DATE)
    """
    Check ngày sinh là date, không ở tương lai.
    """
    if value is None:    # ◄ không có ngày sinh là hợp lệ (cột cho phép NULL)
        return None

    if isinstance(value, str):    # ◄ cho phép truyền chuỗi 'YYYY-MM-DD'
        value = date.fromisoformat(value)    # ◄ chuỗi sai dạng -> ValueError của Python (câu báo tiếng Anh)

    if isinstance(value, datetime) or not isinstance(value, date):    # ◄ datetime là lớp con của date nên phải loại riêng: ngày sinh không kèm giờ
        raise ValueError('Ngày sinh phải là date hoặc YYYY-MM-DD')

    if value > datetime.now(timezone.utc).date():    # ◄ so với "hôm nay" theo giờ UTC, cùng mốc procedure dùng (SYSUTCDATETIME)
        raise ValueError('Ngày sinh không được ở tương lai')
    return value


def _utc(value):    # ◄ đưa một mốc thời gian đọc từ CSDL về datetime "có múi giờ" UTC
    """
    Check datetime là UTC, nếu không có timezone thì gán UTC, nếu có timezone thì convert sang UTC.
    """
    if not isinstance(value, datetime):    # ◄ CSDL trả kiểu lạ (None, chuỗi...) là dấu hiệu bảng sai cấu trúc
        logger.error('Thời gian database trả về không hợp lệ (kiểu %s): %s', type(value), value)
        raise DatabaseError('Thời gian database trả về không hợp lệ')
    # ◄ pyodbc trả DATETIME2 thành datetime KHÔNG có múi giờ; nhánh đầu chỉ gắn nhãn UTC, không cộng trừ giờ nào
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
```

**Lưu ý múi giờ.** Mọi cột thời gian của bộ bảng này đều ghi bằng `SYSUTCDATETIME()` tức giờ UTC, không phải giờ
Việt Nam. `_utc()` vì thế chỉ việc "dán nhãn UTC" lên giá trị đọc được. Muốn hiển thị giờ địa phương thì đổi ở giao
diện (`gia_tri.astimezone()`), đừng cộng 7 giờ ở đây. Vì `_dob()` so với ngày UTC, từ 0 giờ đến 7 giờ sáng giờ Việt
Nam "hôm nay theo UTC" vẫn là hôm qua; ngày sinh thật luôn ở quá khứ nên không ảnh hưởng.

### Dòng 206–224 — `_token_hash()` và `_odbc_value()`

```python
def _token_hash(token):    # ◄ đổi token phiên (chuỗi) thành 32 byte SHA-256 để lưu/tra ở cột AuthSessions.TokenHash BINARY(32)
    """
    Hash SHA-256 cho token ngẫu nhiên, không dùng cho mật khẩu/OTP.
    """
    # SHA-256 chỉ dùng cho TOKEN NGẪU NHIÊN entropy cao, không dùng cho password/OTP.
    # ◄ _text(): token phải là chuỗi không rỗng, giữ nguyên từng ký tự; .encode() ra byte UTF-8; .digest() ra 32 byte thô
    return hashlib.sha256(_text(token, 'Token', 8192, strip=False).encode()).digest()


def _odbc_value(value):    # ◄ bọc một giá trị để đặt an toàn vào chuỗi kết nối ODBC
    """
    Bao giá trị trong {} và escape dấu } để mật khẩu chứa ; không phá connection string.
    """
    # Bao giá trị trong {} và escape dấu } để mật khẩu chứa ; không phá connection string.
    value = str(value)    # ◄ nhận cả số bằng cách đổi sang chuỗi
    if '\x00' in value:    # ◄ NUL kết thúc chuỗi ở tầng C của ODBC -> giá trị sẽ bị cắt ngầm, nên từ chối luôn
        # KHÔNG ghi giá trị vào log: đây có thể là mật khẩu
        logger.error('Giá trị kết nối không hợp lệ (chứa ký tự NUL)')
        raise ValueError('Giá trị kết nối không hợp lệ')
    return '{' + value.replace('}', '}}') + '}'    # ◄ quy tắc ODBC: phần trong {...} được lấy nguyên văn, dấu } bên trong viết đôi thành }}
```

**Vì sao token dùng SHA-256 còn mật khẩu thì không.** Token do máy sinh từ 32 byte ngẫu nhiên (dòng 1126), không
ai "đoán theo từ điển" được, nên một hàm băm nhanh là đủ; lại cần nhanh vì mỗi yêu cầu của trang Trò chuyện đều
phải tra token. Token cũng không cần salt: muốn tìm đúng dòng bằng `WHERE TokenHash=?` thì cùng một token phải luôn
cho cùng một mã băm. Lợi ích: lộ bảng `AuthSessions` thì kẻ xấu chỉ có mã băm, không dựng lại được token để mạo
danh. Mật khẩu do người đặt, dễ đoán, nên phải dùng scrypt chậm có salt (`src/services/hash.py`).

**Vì sao phải bọc `{...}`.** Chuỗi kết nối ODBC có dạng `KHÓA=giá trị;KHÓA=giá trị;`. Mật khẩu `p;wd}1` nếu ghép
trần sẽ thành `PWD=p;wd}1;` và ODBC hiểu `wd}1` là một khóa khác; tệ hơn, giá trị do người dùng cấu hình có thể
chèn thêm `;SERVER=...`. Sau khi bọc, nó thành `PWD={p;wd}}1};` và được đọc đúng là một giá trị duy nhất.

### Dòng 226–236 — Hằng số của phiên đăng nhập: địa chỉ IP và bảng ghi nhịp hoạt động

```python
# Giá trị cột DeviceInfo lúc tạo phiên: mô tả thiết bị do phần mềm gửi lên, nối thêm địa chỉ IP của kết nối do
# chính máy chủ CSDL ghi nhận (đáng tin hơn địa chỉ do máy người dùng tự khai). Xem utils/device_info.py.
# CAST(? AS NVARCHAR(256)): cho trình điều khiển ODBC biết kiểu của tham số (CONCAT nhận mọi kiểu nên không tự suy ra được).
_DEVICE_INFO_WITH_ADDRESS = ("LEFT(CONCAT(CAST(? AS NVARCHAR(256)), N' | ', "  # ◄ một dấu `?` duy nhất: mô tả thiết bị do phần mềm gửi
                             "CONVERT(NVARCHAR(48), CONNECTIONPROPERTY('client_net_address'))), 256)")  # ◄ địa chỉ của máy ở đầu kia kết nối, do SQL Server ghi nhận; `LEFT(..., 256)` giữ vừa cột
# Mã lỗi cho biết CSDL chưa có (hoặc chưa cấp quyền) bảng dbo.AuthSessionActivity - bảng tùy chọn tạo bằng
# docs/database/07_table_auth_session_activity.sql. Gặp mã này thì bỏ qua phần "lần hoạt động cuối".
_ACTIVITY_UNAVAILABLE_CODES = ('MISSING_SCHEMA', 'PERMISSION_DENIED')  # ◄ hai mã ngắn trong `ERRORS`: lỗi 208 (không có bảng) và 229 (không có quyền)
# Sau khi biết bảng trên chưa dùng được: bấy nhiêu giây sau mới thử lại (để không ghi lỗi vào log liên tục,
# mà quản trị viên chạy script xong thì tính năng tự bật, không phải mở lại phần mềm)
_ACTIVITY_RETRY_SECONDS = 600                                   # ◄ 10 phút
```

**Vì sao để máy chủ CSDL nối địa chỉ IP.** Máy người dùng có thể có nhiều card mạng, VPN, hoặc tự khai sai. `CONNECTIONPROPERTY('client_net_address')` là địa chỉ mà SQL Server thấy ở đầu kia của chính kết nối đang chạy câu lệnh, nên là địa chỉ đáng tin nhất mà không cần thêm thư viện. Phần mềm chạy ngay trên máy chủ CSDL thì giá trị là `<local machine>`; trang chủ hiện "Máy chủ CSDL".

**Vì sao có `CAST(? AS NVARCHAR(256))`.** Trước khi chạy, trình điều khiển ODBC hỏi SQL Server kiểu của từng tham số. `CONCAT()` nhận mọi kiểu nên máy chủ không suy ra được kiểu của dấu `?` đứng trần trong đó. Bọc `CAST` cho máy chủ biết đây là chuỗi; các tham số còn lại của câu `INSERT` nhờ vậy vẫn được suy ra đúng kiểu cột như trước (`varchar(16)`, `int`, `binary(32)`...).

Hai hằng số sau phục vụ bảng tùy chọn `dbo.AuthSessionActivity` (tạo bằng `docs/database/07_table_auth_session_activity.sql`). Phần mềm phải chạy được cả khi CSDL chưa có bảng này; xem `_note_activity_result()` ở dòng 1307.

### Dòng 237–249 — Hằng số của bảng lưu thông báo

```python
# Bảng dbo.UserNotifications (lưu thông báo của chuông) cũng là bảng tùy chọn, tạo bằng
# docs/database/08_table_user_notifications.sql: gặp các mã lỗi dưới thì thông báo chỉ nằm trong bộ nhớ như
# trước, và sau _NOTIFICATION_RETRY_SECONDS giây mới thử lại.
_NOTIFICATION_UNAVAILABLE_CODES = ('MISSING_SCHEMA', 'PERMISSION_DENIED')    # ◄ cùng hai mã như bảng ghi nhịp: lỗi 208 (không có bảng) và 229 (không có quyền)
_NOTIFICATION_RETRY_SECONDS = 600    # ◄ 10 phút
_NOTIFICATION_SEVERITIES = ('info', 'success', 'warning', 'error', 'critical')    # ◄ trùng với ràng buộc `CK_UserNotifications_Severity` của bảng và với `SEVERITIES` trong `notification_service.py`
# Nội dung một thông báo dưới dạng bảng một dòng. Kiểu cột khai báo rõ bằng CAST vì trình điều khiển ODBC
# không tự suy ra được kiểu của tham số nằm trong danh sách SELECT.
# ◄ sáu dấu `?` theo đúng thứ tự mà `_notification_fields()` trả về; độ dài trong `CAST` bằng độ dài cột của bảng
_NOTIFICATION_ROW = ("SELECT CAST(? AS NVARCHAR(32)) AS Source, CAST(? AS NVARCHAR(128)) AS SourceId, "
                     "CAST(? AS NVARCHAR(200)) AS Title, CAST(? AS NVARCHAR(2000)) AS Body, "
                     "CAST(? AS NVARCHAR(16)) AS Severity, CAST(? AS NVARCHAR(64)) AS Kind")
# Số thông báo đánh dấu "đã đọc" trong một câu lệnh (mỗi thông báo dùng hai tham số)
_NOTIFICATION_READ_BATCH = 40    # ◄ 40 thông báo = 80 tham số, cộng 1 cho email: còn rất xa giới hạn 2100 tham số của SQL Server
```

Bảng `dbo.UserNotifications` (tạo bằng `docs/database/08_table_user_notifications.sql`) lưu thông báo của chuông để lần mở phần mềm sau còn thấy. Giống bảng ghi nhịp hoạt động, đây là bảng TÙY CHỌN: CSDL chưa có nó thì phần mềm vẫn chạy, thông báo chỉ nằm trong bộ nhớ như trước. Các hàm dùng bảng này nằm ở dòng 1499–1753.

**Vì sao viết nội dung thông báo thành "bảng một dòng".** Hai câu lệnh ghi (`MERGE` trong `save_notification()` và `INSERT ... SELECT` trong `send_notification()`) đều cần ghép nội dung thông báo với các dòng của bảng `Users`. `_NOTIFICATION_ROW` là một câu `SELECT` không có `FROM`, trả đúng một dòng sáu cột; đặt nó sau `CROSS JOIN` thì mỗi người nhận có một bản của nội dung đó. `CAST(? AS NVARCHAR(n))` có cùng lý do như ở `_DEVICE_INFO_WITH_ADDRESS`: dấu `?` đứng trần trong danh sách `SELECT` không có kiểu để trình điều khiển ODBC suy ra.

### Dòng 252–296 — `_error()`, `_notification_fields()` và `_otp_hmac_key()`

```python
def _error(code, message):    # ◄ dựng dict "thất bại" đủ 7 khóa chuẩn, mọi phần dữ liệu đều rỗng
    """
    Trả về dict lỗi chuẩn, không log chi tiết.
    """
    return {'success': False, 'code': code, 'message': message, 'data': [],    # ◄ luôn đủ khóa: nơi gọi đọc result['data'] không bao giờ gặp KeyError
            'columns': [], 'records': [], 'result_sets': []}


def _notification_fields(source, source_id, title, body, severity, kind):    # ◄ dùng chung cho `save_notification()` và `send_notification()`
    """
    Chuẩn hóa nội dung một thông báo cho vừa các cột của dbo.UserNotifications.
    Nguồn và mã thông báo là khóa chống trùng nên không được cắt bớt: rỗng hoặc quá dài thì raise ValueError.
    Tiêu đề, nội dung, nhãn quá dài thì cắt cho vừa cột; mức độ lạ được coi là 'info'.
    """
    source = _text(source, 'Nguồn thông báo', 32)    # ◄ `_text()` ném `ValueError` khi rỗng hoặc dài quá 32 ký tự
    source_id = _text(source_id, 'Mã thông báo', 128)    # ◄ tương tự, tối đa 128 ký tự (bằng độ dài cột `SourceId`)
    title = str(title or '').replace('\x00', '').strip()[:200] or '(không có tiêu đề)'    # ◄ bỏ ký tự NUL, cắt còn 200 ký tự; trống thì dùng câu mặc định
    body = str(body or '').replace('\x00', '').strip()[:2000]    # ◄ cắt còn 2000 ký tự
    kind = str(kind or '').replace('\x00', '').strip()[:64]    # ◄ cắt còn 64 ký tự
    # ◄ sáu giá trị theo đúng thứ tự cột của `_NOTIFICATION_ROW`; mức độ lạ thành 'info' để không vi phạm ràng buộc CHECK của bảng
    return source, source_id, title, body, severity if severity in _NOTIFICATION_SEVERITIES else 'info', kind


# Khóa mặc định cũ của mẫu: ai đọc mã nguồn cũng biết, chỉ còn giữ để bản cài đặt cũ không hỏng OTP đang chờ
_DEFAULT_OTP_HMAC_KEY = '123456'    # ◄ khóa dự phòng; KHÔNG bí mật vì nằm ngay trong mã nguồn
_default_otp_key_warned = False    # ◄ cờ "đã cảnh báo rồi": để chỉ ghi cảnh báo một lần cho mỗi lần chạy phần mềm


def _otp_hmac_key():    # ◄ lấy khóa bí mật dùng khi băm OTP; đọc lại ở mỗi lần gọi
    """
    Khóa HMAC dùng để băm mã OTP trước khi lưu vào CSDL. Phải GIỐNG NHAU trên mọi máy dùng chung CSDL.
    Lấy qua kho khóa bí mật (services/secret_store.py) với tên OTP_HMAC_KEY: biến môi trường / tệp .env
    (viết được dạng đã mã hóa "dpapi:..."), kho của máy, hoặc khóa nhúng sẵn trong exe (tools/embed_secrets.py).
    Chưa cấp ở đâu thì dùng khóa mặc định cũ để tương thích, và ghi MỘT cảnh báo vào log.
    Đổi khóa chỉ làm các mã OTP đang chờ (tối đa 15 phút) hết hiệu lực.
    """
    global _default_otp_key_warned  # pylint: disable=global-statement    # ◄ hàm sắp GÁN lại biến cấp mô-đun nên phải khai báo global
    key = get_secret('OTP_HMAC_KEY')    # ◄ tìm lần lượt: .env -> kho người dùng -> kho của máy -> kho nhúng trong exe; không có thì ""
    if key:    # ◄ đã được cấp ở một nguồn nào đó
        return key.encode('utf-8')    # ◄ HMAC cần khóa dạng bytes
    if not _default_otp_key_warned:    # ◄ lần đầu rơi về khóa mặc định trong lần chạy này
        _default_otp_key_warned = True    # ◄ đánh dấu để các lần sau không ghi lại cảnh báo
        logger.warning("Chưa cấp OTP_HMAC_KEY: mã OTP đang được băm bằng khóa mặc định mà ai cũng biết. "
                       "Đặt OTP_HMAC_KEY trong .env hoặc nhúng bằng tools/embed_secrets.py "
                       "(xem docs/HUONG_DAN_KHOA_BI_MAT.md).")
    return _DEFAULT_OTP_HMAC_KEY.encode('utf-8')    # ◄ chưa cấp ở đâu: dùng khóa dự phòng để phần mềm vẫn chạy
```

**`_notification_fields()`.** Hai cột `Source` và `SourceId` là khóa chống trùng của bảng thông báo. Cắt bớt một mã quá dài sẽ làm hai thông báo khác nhau trùng mã, nên hàm ném lỗi thay vì cắt. Tiêu đề, nội dung và nhãn loại thì chỉ để hiển thị, nên cắt cho vừa cột là đủ. Hàm cắt theo số ký tự Python. Chữ tiếng Việt nằm gọn trong một đơn vị UTF-16 nên con số này khớp với độ dài cột `NVARCHAR`; ký tự chiếm hai đơn vị (biểu tượng cảm xúc) có thể làm chuỗi dài hơn cột, và phần dư đó được `CAST(? AS NVARCHAR(n))` trong `_NOTIFICATION_ROW` cắt nốt.

**Lưu ý bảo mật.** Khóa mặc định nằm ngay trong mã nguồn nên không còn là bí mật: khi chưa cấp `OTP_HMAC_KEY`, lớp
bảo vệ "phải có khóa mới tính được mã băm OTP" coi như không có, và log có một dòng cảnh báo nhắc việc này. Khi
triển khai thật, hãy đặt một chuỗi dài ngẫu nhiên cho `OTP_HMAC_KEY` và dùng GIỐNG NHAU trên mọi máy dùng chung
CSDL (khác nhau thì OTP phát ở máy này không kiểm tra được ở máy kia). Bản exe phát cho người dùng thường không
có tệp `.env`, nên cách gọn nhất là nhúng khóa vào exe bằng `tools/embed_secrets.py`: mọi máy cài cùng một bản exe
sẽ có cùng khóa mà người dùng không cần biết (xem [HUONG_DAN_KHOA_BI_MAT.md](../HUONG_DAN_KHOA_BI_MAT.md)).
`get_secret()` (`src/services/secret_store.py`) bỏ qua nguồn nào không đọc được (ví dụ giá trị `dpapi:...` mã hóa
trên máy khác) và thử nguồn kế tiếp.

### Dòng 299–322 — Lớp `MyDatabase` và phần đầu `__init__()`

```python
class MyDatabase(DatabaseConcurrencyMixin):    # ◄ kế thừa lớp "trộn" (mixin): nhận sẵn _cursor(), semaphore và phần đo thời gian
    """
    Lớp quản lý kết nối đến cơ sở dữ liệu SQL Server.
    Kế thừa DatabaseConcurrencyMixin để quản lý đồng thời nhiều thread, tránh quá tải kết nối.
    """
    # ◄ 4 tham số đầu truyền theo vị trí được; các tham số sau dấu * (dòng kế) bắt buộc truyền theo tên
    def __init__(self, server_name='localhost', database_name="DucQuanApp", user_name=None, password=None,
                 # ◄ mặc định: chờ kết nối 5 giây, mỗi truy vấn 15 giây, tối đa 4 kết nối cùng lúc, chờ tới lượt 10 giây
                 *, connect_timeout=5, query_timeout=15, trust_server_certificate=True, max_concurrent_connections=4, acquire_timeout=10,
                 driver=None, application_name='DucQuanApp.Benchmark'):
        """
        Khởi tạo kết nối đến cơ sở dữ liệu SQL Server.

        Trong ứng dụng, nên tạo từ cấu hình tập trung (xem services/db_config.py):
            database = MyDatabase.from_settings(DatabaseSettings.load())

        KHÔNG có tài khoản/mật khẩu mặc định trong mã nguồn:
        - user_name=None, password=None: lấy từ biến môi trường DB_USER / DB_PASSWORD (tệp .env);
          nếu cũng không có thì đăng nhập bằng tài khoản Windows.
        - user_name="" (chuỗi rỗng): chủ động đăng nhập bằng tài khoản Windows (Trusted Connection).
        - driver: tên ODBC Driver cụ thể; None = dùng bản mới nhất đang cài trên máy.
        - application_name: tên hiển thị ở cột program_name trên SQL Server (dễ theo dõi kết nối).
        """
        # Khởi tạo concurrency để giới hạn số kết nối đồng thời, tránh quá tải SQL Server.
        # Nếu không có slot trong acquire_timeout giây, raise DatabaseCapacityTimeout.
        self._init_concurrency(max_concurrent_connections, acquire_timeout)    # ◄ hàm lớp cha: tạo semaphore và vùng nhớ riêng cho từng luồng
```

Hàm khởi tạo KHÔNG mở kết nối nào, nó chỉ kiểm tra tham số và dựng chuỗi kết nối. Vì vậy tạo `MyDatabase` trên
luồng giao diện không gây treo, và sai tên máy chủ hay mật khẩu chỉ lộ ra ở truy vấn đầu tiên. Con số 4 kết nối
đồng thời đến từ bài đo trong `src/services/README.md`: trên máy thử, 4 luồng cho thông lượng cao hơn 6 hay 8.
"Semaphore" là bộ đếm lượt: ai muốn dùng CSDL phải lấy một lượt, hết lượt thì chờ. Giới hạn này tính theo TỪNG đối
tượng `MyDatabase`, nên cả phần mềm phải dùng chung một đối tượng thì con số 4 mới có nghĩa.

### Dòng 324–358 — `__init__()`: chọn trình điều khiển, cách đăng nhập, dựng chuỗi kết nối

```python
        # Lưu thông tin kết nối và timeout.
        self.database_name = database_name    # ◄ giữ tên CSDL để nơi khác hiển thị
        self._connect_timeout = _positive(connect_timeout, 'Connect timeout')    # ◄ số giây chờ bắt tay với máy chủ; phải là số nguyên >= 1
        self._query_timeout = _positive(query_timeout, 'Query timeout')    # ◄ số giây tối đa cho MỖI câu lệnh SQL
        if not driver:    # ◄ không chỉ định trình điều khiển -> tự chọn
            drivers = get_odbc_drivers_for_sql_server()    # ◄ ví dụ ['ODBC Driver 17 for SQL Server', 'ODBC Driver 18 for SQL Server']
            if not drivers:    # ◄ máy chưa cài "ODBC Driver nn for SQL Server" nào
                raise DatabaseError('Chưa cài ODBC Driver for SQL Server')
            driver = drivers[-1]    # ◄ danh sách xếp tăng theo số phiên bản -> phần tử cuối là bản mới nhất
        if user_name == '':    # ◄ chuỗi rỗng = "dùng tài khoản Windows" (src/services/db_config.py gửi '' khi auth_mode là windows)
            # Chuỗi rỗng = chủ động chọn đăng nhập bằng tài khoản Windows: bỏ qua mật khẩu
            user_name, password = None, None
        else:
            user_name = user_name if user_name is not None else env_text('DB_USER')    # ◄ không truyền thì đọc biến môi trường DB_USER
            password = password if password is not None else env_secret('DB_PASSWORD')    # ◄ DB_PASSWORD có thể ở dạng mã hóa "dpapi:..."

        # Kiểm tra thông tin đăng nhập
        if user_name:    # ◄ có tên đăng nhập -> đăng nhập kiểu SQL Server (UID/PWD)
            if password is None:
                raise DatabaseError('Thiếu mật khẩu SQL Server')
            auth = f'UID={_odbc_value(user_name)};PWD={_odbc_value(password)};'    # ◄ cả hai được bọc {...} nên ký tự ; = } trong mật khẩu không phá chuỗi
        else:    # ◄ không có tên đăng nhập -> dùng tài khoản Windows đang chạy phần mềm
            if password is not None:    # ◄ cấu hình nửa vời (có mật khẩu, thiếu tên): báo lỗi chứ không đoán
                raise DatabaseError('Có mật khẩu nhưng thiếu tên đăng nhập SQL Server')
            auth = 'Trusted_Connection=yes;'

        # Tạo chuỗi kết nối ODBC cho SQL Server
        self._connection_string = (    # ◄ các chuỗi f'...' đứng liền nhau được Python tự nối thành MỘT chuỗi
            f'DRIVER={_odbc_value(driver)};'
            f'SERVER={_odbc_value(server_name)};'
            f'DATABASE={_odbc_value(database_name)};'
            f'{auth}Encrypt=yes;'    # ◄ luôn mã hóa đường truyền (TLS) giữa máy trạm và SQL Server
            # ◄ APP: tên chương trình, hiện ở cột program_name của sys.dm_exec_sessions để biết kết nối nào của phần mềm
            f'APP={_odbc_value(application_name)};' # Tên ứng dụng để SQL Server log trace hoặc khi benchmark, mặc định 'DucQuanApp.Benchmark'
            f'TrustServerCertificate={"yes" if trust_server_certificate else "no"};'    # ◄ "yes": chấp nhận chứng chỉ tự ký của máy chủ
        )
```

Ví dụ chuỗi tạo ra khi đăng nhập bằng tài khoản Windows:
`DRIVER={ODBC Driver 18 for SQL Server};SERVER={localhost};DATABASE={DucQuanApp};Trusted_Connection=yes;Encrypt=yes;APP={DucQuanApp};TrustServerCertificate=yes;`

**Lưu ý bảo mật.** `self._connection_string` chứa mật khẩu SQL ở dạng rõ trong bộ nhớ, nên không bao giờ được in
hay ghi nó ra log. `TrustServerCertificate=yes` (mặc định) vẫn mã hóa đường truyền nhưng KHÔNG kiểm tra máy chủ có
đúng là máy chủ thật; khi SQL Server đã có chứng chỉ do đơn vị tin cậy cấp, nên đặt `trust_server_certificate=False`.

### Dòng 360–376 — `from_settings()` và `check_connection()`

```python
    @classmethod    # ◄ decorator: hàm bên dưới nhận chính LỚP (cls) làm tham số đầu, không cần có sẵn đối tượng nào
    def from_settings(cls, settings):    # ◄ cách tạo chuẩn trong ứng dụng: MyDatabase.from_settings(DatabaseSettings.load())
        """
        Tạo MyDatabase từ services.db_config.DatabaseSettings (cấu hình kết nối tập trung).
        """
        return cls(**settings.to_database_kwargs())    # ◄ ** rải dict thành các tham số theo tên: cls(server_name=..., database_name=..., ...)

    def check_connection(self):    # ◄ câu hỏi "còn nối được CSDL không?" với câu trả lời True/False
        """
        Kiểm tra nhanh kết nối tới cơ sở dữ liệu (SELECT 1). Trả True/False, không ném ngoại lệ.
        Hàm CHẶN (gọi mạng) -> chỉ gọi trong luồng nền.
        """
        try:
            return bool(self._check_connection())    # ◄ chạy SELECT 1 (dòng 555); mất kết nối thì nhận False chứ không phải ngoại lệ
        except Exception as exc: # pylint: disable=broad-except    # ◄ lưới an toàn cho mọi lỗi bất ngờ khác
            logger.error('Không kiểm tra được kết nối cơ sở dữ liệu: %s', type(exc).__name__)    # ◄ chỉ ghi TÊN loại lỗi, không ghi nội dung
            return False
```

"Decorator" là dòng bắt đầu bằng `@` đặt ngay trên một hàm để đổi cách hàm đó hoạt động. `to_database_kwargs()`
(trong `src/services/db_config.py`) trả đúng 11 khóa trùng tên tham số của `__init__()`; khi chế độ đăng nhập là
Windows, nó gửi `user_name=""` để rơi vào nhánh dòng 333. `check_connection()` được tác vụ lập lịch
`check_database_health()` gọi (`src/schedule_work/builtin_tasks.py`). "Hàm chặn" nghĩa là luồng gọi phải đứng chờ:
trường hợp xấu nhất là 10 giây chờ lượt cộng 5 giây chờ kết nối, nên gọi trên luồng giao diện sẽ làm cửa sổ đơ.

### Dòng 378–399 — `test_connection()`: thử kết nối cho hộp thoại cấu hình

```python
    def test_connection(self):    # ◄ bản "nói rõ lý do": lỗi của trình điều khiển được ném thẳng ra cho người quản trị đọc
        """
        Thử kết nối và trả về thông tin máy chủ: {'server': ..., 'database': ..., 'login': ..., 'version': ...}.
        Khác check_connection(): hàm này NÉM pyodbc.Error với thông báo gốc của trình điều khiển khi
        thất bại - dùng cho hộp thoại cấu hình kết nối, nơi người quản trị cần biết lý do cụ thể
        (sai mật khẩu, không thấy máy chủ, chưa cấp quyền vào CSDL...). Thông báo của ODBC không chứa
        mật khẩu. Hàm CHẶN (gọi mạng) -> chỉ gọi trong luồng nền.
        """
        # ◄ mở kết nối TRỰC TIẾP (không qua _cursor(), không xin lượt semaphore); autocommit vì chỉ đọc
        conn = pyodbc.connect(self._connection_string, timeout=self._connect_timeout, autocommit=True)
        try:
            conn.timeout = self._query_timeout    # ◄ hạn thời gian cho câu SELECT bên dưới
            cursor = conn.cursor()
            try:
                cursor.execute(    # ◄ một câu SELECT cố định, không có tham số nào từ người dùng
                    "SELECT CAST(SERVERPROPERTY('ServerName') AS nvarchar(256)), DB_NAME(), "
                    "SUSER_SNAME(), CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(64))")
                row = cursor.fetchone()    # ◄ đúng một dòng 4 cột: tên máy chủ, tên CSDL, tên đăng nhập, phiên bản
            finally:
                cursor.close()    # ◄ finally: đóng cursor kể cả khi câu SELECT ném lỗi
        finally:
            conn.close()    # ◄ luôn trả kết nối, dù thành công hay thất bại
        return {'server': row[0], 'database': row[1], 'login': row[2], 'version': row[3]}
```

**Vì sao viết như vậy.** `SERVERPROPERTY(...)` trả kiểu `sql_variant`, một kiểu mà các bản pyodbc cũ không đọc được;
`CAST` sang `nvarchar` giúp kết quả luôn là chuỗi thường dù máy cài phiên bản nào. `SUSER_SNAME()` cho biết SQL
Server đang coi ta là ai (hữu ích khi dùng tài khoản Windows), `DB_NAME()` xác nhận đã vào đúng CSDL. Hàm được `test_database_settings()` trong `src/gui/db_setup_dialog.py` gọi trên một đối
tượng `MyDatabase` tạm, tạo từ thông số người dùng vừa gõ trong hộp thoại.

### Dòng 401–426 — `_connect()` và `_close()`

```python
    def _connect(self, *, autocommit=True):    # ◄ mở MỘT kết nối mới; được _cursor() của lớp cha gọi sau khi đã có lượt
        """
        Kết nối đến cơ sở dữ liệu SQL Server với các tham số đã thiết lập.
        """
        # Kết nối đến cơ sở dữ liệu SQL Server với timeout và autocommit đã thiết lập. Nếu kết nối thất bại, log lỗi và raise exception.
        conn = pyodbc.connect(self._connection_string, timeout=self._connect_timeout,    # ◄ timeout ở đây = số giây chờ ĐĂNG NHẬP vào máy chủ
                               autocommit=autocommit)    # ◄ True: mỗi câu lệnh tự chốt; False: mở giao dịch, chờ commit()/rollback()
        try:
            # Thiết lập timeout cho truy vấn SQL. Nếu truy vấn vượt quá thời gian này, sẽ ném exception.
            conn.timeout = self._query_timeout    # ◄ hạn cho MỖI câu lệnh chạy trên kết nối này (mặc định 15 giây)
            return conn
        except Exception as e: # pylint: disable=broad-except    # ◄ chỉ bắt lỗi của phép gán timeout ở trên
            logger.error('Lỗi khi kết nối đến cơ sở dữ liệu: %s', str(e))
            conn.close()    # ◄ không trả được kết nối cho nơi gọi thì phải đóng nó, tránh rò rỉ
            raise    # ◄ ném lại nguyên lỗi cho _cursor() xử lý

    @staticmethod    # ◄ hàm tĩnh: không dùng tới self, chỉ đặt trong lớp cho gọn
    def _close(resource):    # ◄ đóng cursor/kết nối mà không để lỗi lúc đóng che mất lỗi chính
        """
        Đóng tài nguyên (cursor hoặc connection) nếu không phải None.
        """
        if resource is not None:    # ◄ None = tài nguyên chưa kịp tạo -> không có gì để đóng
            try:
                resource.close()
            except Exception as e: # pylint: disable=broad-except
                logger.error('Lỗi khi đóng tài nguyên (cursor): %s', str(e))    # ◄ chỉ ghi log rồi bỏ qua
```

Hai điều dễ hiểu nhầm:
- Lời gọi `pyodbc.connect(...)` nằm NGOÀI khối `try`, nên khi không nối được máy chủ (sai mật khẩu, máy chủ tắt)
  dòng log 371 không chạy; lỗi đi thẳng lên `_cursor()` rồi tới `_execute_query()` và được ghi ở dòng 554.
- Hai hạn thời gian khác nhau: `timeout=` của `pyodbc.connect` chỉ áp cho bước đăng nhập; `conn.timeout` áp cho từng
  câu lệnh. Nhờ `pyodbc.pooling = True`, phần lớn lần gọi `_connect()` chỉ lấy lại một kết nối có sẵn trong hồ.

`_close()` hiện không còn nơi nào gọi (chỉ còn trong đoạn mã cũ đã chú thích bên dưới); lớp cha tự đóng tài nguyên.

### Dòng 428–460 — Bản `_cursor()` cũ (đã chú thích toàn bộ, không chạy)

```python
    # ◄ Cả khối này là chú thích, Python bỏ qua hoàn toàn. Bản _cursor() đang chạy nằm ở
    # ◄ src/utils/db_concurrency.py (lớp DatabaseConcurrencyMixin) và được MyDatabase thừa hưởng từ lớp cha.
    # @contextmanager
    # def _cursor(self, *, transactional=False):
    #     """
    #     Cung cấp một cursor để thực hiện các truy vấn SQL. Nếu transactional=True, sẽ bắt đầu một transaction và commit/rollback khi kết thúc.
    #     Nếu sử dụng _cursor của semaphore thì tạm ẩn hàm này.
    #     """
    #     conn = cursor = None
    #     try:
    #         # Tạo kết nối đến cơ sở dữ liệu với autocommit=False nếu transactional=True, ngược lại autocommit=True.
    #         conn = self._connect(autocommit=not transactional)
    #         cursor = conn.cursor()

    #         # Nếu là transactional, bật XACT_ABORT và NOCOUNT để đảm bảo transaction được rollback khi có lỗi.
    #         # Sau đó bắt đầu transaction nếu chưa có transaction nào đang mở ở connection này.
    #         if transactional:
    #             cursor.execute('SET XACT_ABORT ON; SET NOCOUNT ON; IF @@TRANCOUNT=0 BEGIN TRANSACTION;')
    #         yield cursor

    #         # Nếu là transactional, commit transaction khi không có lỗi.
    #         if transactional:
    #             conn.commit()
    #     except Exception as e: # pylint: disable=broad-except
    #         logger.error('Lỗi khi thực hiện transaction: %s', str(e))
    #         if conn is not None and transactional:
    #             try:
    #                 conn.rollback()
    #             except Exception as exc: # pylint: disable=broad-except
    #                 logger.error('Lỗi khi rollback transaction: %s', str(exc))
    #         raise

    #     finally:
    #         self._close(cursor)
    #         self._close(conn)
```

Đoạn này được giữ lại để tham khảo: đó là bản đơn giản trước khi có giới hạn số kết nối. Nếu ai đó bỏ dấu `#`, hàm
này sẽ ĐÈ lên bản của lớp cha và phần mềm mất semaphore. Bản đang chạy làm đúng các bước trên và thêm bốn việc:
(1) xin một lượt trong semaphore trước khi kết nối, chờ quá `acquire_timeout` thì ném `DatabaseCapacityTimeout`;
(2) cấm một luồng mở `_cursor()` thứ hai khi chưa đóng cái thứ nhất (`DatabaseReentrantCall`), vì làm vậy tốn hai
lượt và có thể tự khóa lẫn nhau; (3) bắt `BaseException` nên cả khi chương trình bị ngắt giữa chừng vẫn ROLLBACK;
(4) đo thời gian từng giai đoạn nếu nơi gọi bật phép đo.

### Dòng 462–489 — `_transaction()` và `_read_sets()`

```python
    def _transaction(self):    # ◄ dùng: `with self._transaction() as cursor:` -> mọi câu SQL trong khối thuộc MỘT giao dịch
        """
        Tạo một transaction mới cho phép thực hiện nhiều truy vấn SQL trong cùng một transaction.
        Không gọi hàm này cho các stored procedure đã tự quản lý transaction, vì có thể gây lỗi TRANSACTION_MODE.
        """
        return self._cursor(transactional=True)    # ◄ trả về một "context manager" (đối tượng dùng với `with`) của lớp cha

    @staticmethod
    def _read_sets(cursor):    # ◄ gom MỌI tập kết quả mà một lần execute sinh ra
        """Đọc HẾT result set, kể cả set rỗng có metadata.

        Đọc nextset đến cuối còn giúp nhận lỗi muộn từ SQL Server trước khi
        báo thành công. Mỗi set giữ tên cột và tuple để caller tự chọn cách đọc.
        """
        sets = []
        while True:
            # Nếu cursor.description là None, tức là không có result set (ví dụ UPDATE/INSERT), thì bỏ qua và tiếp tục nextset.
            if cursor.description is not None:    # ◄ description = thông tin cột; None nghĩa là câu lệnh vừa rồi không trả bảng nào
                # Lấy tên cột và dữ liệu từ result set hiện tại.
                columns = [item[0] for item in cursor.description]    # ◄ phần tử đầu của mỗi mục mô tả là tên cột
                rows = [tuple(row) for row in cursor.fetchall()]    # ◄ đọc hết các dòng; đổi pyodbc.Row thành tuple thường
                sets.append({'columns': columns, 'data': rows,
                             'records': [dict(zip(columns, row)) for row in rows]})    # ◄ thêm dạng dict {tên cột: giá trị} cho dễ đọc

            # Nếu không còn result set nào nữa, thoát vòng lặp. Nếu còn result set, tiếp tục đọc.
            if not cursor.nextset():    # ◄ nextset() chuyển sang tập kế tiếp; hết thì trả giá trị "sai" -> dừng vòng lặp
                break
        return sets
```

**Giao dịch do Python quản lý chạy thế nào.** "Context manager" là đối tượng dùng với `with`: Python bảo đảm phần
dọn dẹp của nó chạy khi rời khối lệnh, dù rời bằng cách chạy hết, bằng `return` hay bằng ngoại lệ. Với
`transactional=True`, `_cursor()` của lớp cha làm lần lượt:

1. Xin lượt, mở kết nối với `autocommit=False`. Ở chế độ này trình điều khiển ODBC tự mở sẵn một giao dịch (đo trên
   máy phát triển ngày 2026-12-25 với ODBC Driver 18 và pyodbc 5.2.0: `@@TRANCOUNT` bằng 1 ngay sau khi kết nối).
2. Chạy `SET XACT_ABORT ON; SET NOCOUNT ON; IF @@TRANCOUNT=0 BEGIN TRANSACTION;`. `XACT_ABORT ON` buộc SQL Server hủy
   TOÀN BỘ giao dịch khi gặp lỗi lúc chạy, không để lại nửa chừng. `NOCOUNT ON` tắt các thông báo "n dòng bị ảnh
   hưởng". Điều kiện `@@TRANCOUNT=0` tránh mở giao dịch lồng hai tầng (tầng ngoài đã có ở bước 1).
3. Trao `cursor` cho khối `with`. Khối kết thúc không lỗi thì `conn.commit()`; có ngoại lệ thì `conn.rollback()` rồi
   ném lại ngoại lệ đó.
4. Luôn đóng cursor, đóng kết nối và trả lượt.

**Vì sao `_read_sets()` phải đọc đến hết.** SQL Server gửi kết quả theo thứ tự câu lệnh chạy. Nếu một procedure trả
một bảng rồi sau đó mới `THROW`, pyodbc chỉ báo lỗi khi ta gọi `nextset()` tới chỗ đó. Dừng đọc sau bảng đầu tiên sẽ
báo "thành công" cho một thao tác thật ra đã thất bại và đã bị ROLLBACK.

### Dòng 491–501 — `_success()`: dựng dict kết quả thành công

```python
    @staticmethod
    def _success(sets=None, message='Thành công.'):    # ◄ `sets` là danh sách do _read_sets() trả về
        """
        Xây dựng dict kết quả thành công chuẩn, có thể có nhiều result set. Nếu sets là None, trả về dict mặc định với dữ liệu rỗng.
        """
        sets = [] if sets is None else sets
        # Nếu có ít nhất một result set, lấy result set đầu tiên để trả về dữ liệu chính. Nếu không có result set nào, trả về dict mặc định với dữ liệu rỗng.
        first = sets[0] if sets else {'columns': [], 'data': [], 'records': []}    # ◄ tập ĐẦU TIÊN được coi là kết quả chính
        return {'success': True, 'code': 'OK', 'message': message,    # ◄ cùng 7 khóa với _error() nên nơi gọi xử lý hai trường hợp như nhau
                'data': first['data'], 'columns': first['columns'],
                'records': first['records'], 'result_sets': sets}    # ◄ result_sets giữ đủ mọi tập, kể cả tập đầu
```

Ví dụ với `usp_User_Get` (trả 2 tập): `result['records'][0]` là dòng hồ sơ, còn danh sách liên kết Google/Facebook
nằm ở `result['result_sets'][1]['records']`. Câu `UPDATE` không có mệnh đề `OUTPUT` thì không sinh tập nào:
`success=True` nhưng `data == []`.

### Dòng 503–532 — `_failure()`: đổi ngoại lệ thành dict lỗi

```python
    @staticmethod
    def _failure(exc=None):    # ◄ nhận ngoại lệ vừa bắt được, trả dict lỗi an toàn để hiển thị
        """
        Xây dựng dict kết quả thất bại chuẩn, không log chi tiết.
        Nếu exc là pyodbc.Error, lấy mã lỗi native để phân loại.
        Nếu exc là Exception khác, trả về lỗi DATABASE_ERROR.
        """
        # Không log str(exc): ODBC có thể chứa SQL, PII hoặc tham số nhạy cảm.
        if isinstance(exc, DatabaseCapacityTimeout):    # ◄ chờ lượt quá acquire_timeout: chưa có gì được gửi tới SQL Server
            return _error('CAPACITY_TIMEOUT', 'Hết thời gian chờ lượt truy cập database.')
        if isinstance(exc, DatabaseReentrantCall):    # ◄ lỗi lập trình: gọi một hàm CSDL khi đang ở trong `with self._cursor()`
            return _error('REENTRANT_CALL', 'Không được mở connection lồng nhau.')

        # Không log str(exc): ODBC có thể chứa SQL, PII hoặc tham số nhạy cảm.
        error_id = uuid.uuid4().hex[:12]    # ◄ 12 ký tự hex ngẫu nhiên: mã để dò đúng dòng log của lần lỗi này
        native = None    # ◄ số lỗi SQL Server nhận ra được (nếu có)

        # Nếu exc là pyodbc.Error, lấy mã lỗi native trong dấu ngoặc của diagnostic ODBC. Nếu không, native sẽ là None.
        if isinstance(exc, pyodbc.Error):
            # Chỉ nhận mã lỗi native trong dấu ngoặc của diagnostic ODBC.
            codes = [int(n) for n in re.findall(r'\((\d{3,5})\)', str(exc))]    # ◄ mọi số 3–5 chữ số nằm trong ngoặc đơn của thông báo
            native = next((n for n in codes if n in ERRORS), None)    # ◄ số ĐẦU TIÊN có trong bảng ERRORS; không có thì None

        # Lấy code và message từ ERRORS nếu native có trong danh sách, nếu không thì trả về DATABASE_ERROR.
        code, message = ERRORS.get(native, ('DATABASE_ERROR', 'Không thể xử lý cơ sở dữ liệu.'))    # ◄ mọi lỗi lạ gộp về một câu chung
        logger.error('Database error id=%s category=%s', error_id, code)    # ◄ log chỉ có mã dò + loại lỗi
        logger.error('Database error id=%s message=%s', error_id, message)    # ◄ ...và câu tiếng Việt đã định nghĩa sẵn
        result = _error(code, message)
        result['error_id'] = error_id    # ◄ khóa thứ 8, chỉ có ở dict lỗi loại này
        return result
```

**Ví dụ.** Khi procedure chạy `THROW 51100, N'...', 1`, chuỗi `str(exc)` của pyodbc có dạng
`('42000', '[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]<thông báo> (51100) (SQLExecDirectW)')`.
Biểu thức chính quy bắt được `51100` (còn `(SQLExecDirectW)` không phải số nên bị bỏ qua), tra `ERRORS` ra
`('NOT_FOUND', 'Không tìm thấy tài khoản.')`.

**Vì sao viết như vậy.** Thông báo gốc của ODBC có thể chứa tên bảng, tên cột, cả giá trị người dùng nhập; đưa
thẳng lên màn hình vừa khó hiểu vừa lộ cấu trúc hệ thống. Vì vậy người dùng chỉ thấy câu trong `ERRORS`, và
`error_id` nối câu đó với nhật ký. Lưu ý phép dò số lỗi dựa trên VĂN BẢN: nếu phần lời của thông báo tình cờ có
một số 3–5 chữ số trong ngoặc đứng trước số lỗi thật và số đó có trong `ERRORS`, lỗi sẽ bị phân loại nhầm.

### Dòng 534–567 — `_execute_query()`: chạy một câu SQL và luôn trả dict

```python
    def _execute_query(self, query, params=None, *, transactional=True, metric=False):    # ◄ mọi câu SQL của lớp đều đi qua đây hoặc _transaction()
        """
        Thực thi một truy vấn SQL với các tham số đã cho. Trả về dict kết quả chuẩn.
        Nếu transactional=True, sẽ thực hiện trong transaction và rollback khi có lỗi.
        Nếu metric=True, đo và in thời gian semaphore, kết nối, thực thi và dọn dẹp.
        """
        if type(metric) is not bool:    # ◄ chặn kiểu gọi nhầm như metric='no' (chuỗi khác rỗng vẫn bị coi là "đúng")
            raise TypeError('metric phải là bool')

        if metric:
            self.begin_db_measurement()    # ◄ hàm lớp cha: bắt đầu gom số đo cho luồng hiện tại

        try:
            with self._cursor(transactional=transactional) as cursor:    # ◄ xin lượt + mở kết nối (+ mở giao dịch nếu transactional)
                cursor.execute(query, tuple(params or ()))    # ◄ câu lệnh và giá trị đi RIÊNG: mỗi dấu ? nhận một phần tử của params
                sets = self._read_sets(cursor)    # ◄ đọc hết kết quả NGAY trong khối with, khi kết nối còn mở

            return self._success(sets)    # ◄ tới đây thì đã COMMIT (nếu có giao dịch), đã đóng kết nối và trả lượt

        except Exception as exc: # pylint: disable=broad-except    # ◄ mọi lỗi (SQL, mạng, hết lượt...) đều thành dict lỗi
            logger.error('Lỗi khi thực thi truy vấn SQL: %s', str(exc))    # ◄ ghi nguyên văn lỗi vào log (xem lưu ý bên dưới)
            return self._failure(exc)
        finally:
            if metric:
                # Kết thúc gom metric trong mọi trường hợp, kể cả query lỗi.
                spans = self.end_db_measurement()    # ◄ danh sách số đo, mỗi lần mở _cursor() là một phần tử
                # Một operation có thể mở nhiều cursor lồng nhau nên có thể có nhiều span.
                # có thể ghi log hoặc in ra console để benchmark, ví dụ:
                for span in spans:
                    print(query)    # ◄ in ra màn hình console: chỉ có ý nghĩa khi chạy thử/đo tải
                    print("Chờ semaphore:", span["wait_ms"], "ms")
                    print("Kết nối:", span["connect_ms"], "ms")
                    print("Thực thi:", span["work_ms"], "ms")
                    print("Dọn dẹp:", span["cleanup_ms"], "ms")
```

**Điểm cần nhớ.**
- Hàm này KHÔNG ném lỗi CSDL ra ngoài: nơi gọi luôn nhận dict và phải kiểm tra `result['success']`. Quên kiểm tra
  thì lỗi trôi qua im lặng.
- Mặc định `transactional=True` (câu SQL viết tay chạy trong giao dịch); riêng `_call()` truyền `False`.
- `return` nằm SAU khối `with`: nếu bước COMMIT hay bước đóng kết nối thất bại thì ngoại lệ vẫn rơi vào `except` và
  kết quả là thất bại, không có chuyện báo thành công khi chưa chốt được dữ liệu.
- Dòng 554 ghi `str(exc)` vào log, trái với chủ trương ghi ở dòng 510 và 516 ("Không log str(exc)"). Thông báo ODBC
  có thể mang dữ liệu riêng tư, ví dụ lỗi trùng khóa (2627) in kèm giá trị bị trùng, tức một địa chỉ email. Tệp log
  vì thế cần được giữ kín như dữ liệu người dùng.
- `metric=True` hiện không nơi nào trong ứng dụng dùng; `src/services/test_database_load.py` (công cụ đo tải) gọi
  thẳng `_execute_query()` và tự đo.

### Dòng 569–586 — `_call()`: gọi stored procedure theo tên ngắn; `_check_connection()`

```python
    def _call(self, action, *values):    # ◄ ví dụ: self._call('get', None, 'a@b.vn')
        """
        Gọi một stored procedure đã được whitelist trong PROCEDURES với các giá trị đã cho.
        """
        name, parameters = PROCEDURES[action]  # Whitelist cố định ở đầu file.    # ◄ tên ngắn lạ -> KeyError ngay (lỗi lập trình)
        if len(values) != len(parameters):    # ◄ truyền thừa/thiếu giá trị thì dừng trước khi chạm vào CSDL
            raise ValueError('Số tham số gọi procedure không trùng khớp với số tham số định nghĩa')

        # Tạo chuỗi assignments cho các tham số, ví dụ: @param1=?, @param2=?, ...
        assignments = ', '.join(f'@{parameter}=?' for parameter in parameters)    # ◄ chỉ ghép TÊN tham số (hằng trong PROCEDURES) với dấu ?
        # Khi gọi procedure thì thiết lập transactional=False để không bắt transaction trong procedure, vì procedure có thể tự quản lý transaction.
        return self._execute_query(f'EXEC dbo.{name} {assignments}', values, transactional=False)    # ◄ giá trị đi qua tham số, không nằm trong chuỗi

    def _check_connection(self):    # ◄ phần lõi của check_connection() (dòng 340)
        """
        Kiểm tra kết nối đến cơ sở dữ liệu bằng cách thực hiện một truy vấn đơn giản.
        """
        return self._execute_query('SELECT 1', transactional=False)['success']    # ◄ nối được và chạy được SELECT 1 thì True
```

**Vì sao không nối chuỗi SQL.** Với ví dụ trên, câu gửi đi là `EXEC dbo.usp_User_Get @UserId=?, @Email=?` kèm bộ giá
trị `(None, 'a@b.vn')`. Chuỗi lệnh chỉ gồm hằng số do lập trình viên viết; còn giá trị được trình điều khiển gửi
riêng theo đúng kiểu dữ liệu. Giả sử người dùng gõ email là `x'; DROP TABLE dbo.Users; --`: hàm `_email()` đã từ chối
vì sai dạng, và kể cả nếu lọt qua thì SQL Server cũng chỉ coi đó là MỘT chuỗi ký tự để so sánh với cột `Email`,
không bao giờ là lệnh. Nếu viết `f"... WHERE Email='{email}'"` thì chuỗi đó sẽ thành lệnh thật: đó chính là lỗ hổng
SQL injection.

**Vì sao `transactional=False`.** Mỗi procedure ghi dữ liệu mở đầu bằng `IF @@TRANCOUNT <> 0 THROW 51102`: nó muốn
tự mở và tự đóng giao dịch của mình để nắm chắc việc COMMIT/ROLLBACK. Nếu gọi nó trên kết nối `autocommit=False`
(vốn luôn có sẵn một giao dịch), nó sẽ từ chối với mã `TRANSACTION_MODE`. Gọi theo tên tham số (`@UserId=?`) thay
vì theo vị trí còn giúp bỏ qua được tham số không dùng nữa của procedure, như `@AccountEmail` của
`usp_User_LoginExternal`.

### Dòng 588–608 — `_require_changed()` và `_check_user_exists()`

```python
    @staticmethod
    def _require_changed(result):    # ◄ biến "thành công nhưng không có dòng nào" thành lỗi NOT_FOUND
        """
        Kiểm tra kết quả trả về từ procedure có thay đổi dữ liệu hay không.
        Dùng cho các procedure UPDATE/DELETE.
        Nếu không có thay đổi, trả về lỗi NOT_FOUND. Nếu có thay đổi, trả về kết quả gốc.
        """
        if result['success'] and not result['data']:    # ◄ SQL chạy xong nhưng không trả dòng nào = không tài khoản nào bị tác động
            return _error('NOT_FOUND', 'Không tìm thấy tài khoản phù hợp.')
        return result    # ◄ các trường hợp khác (có dòng, hoặc đã là lỗi) giữ nguyên

    def _check_user_exists(self, email):    # ◄ trả True/False; mọi lỗi khác thì ném DatabaseError
        """
        Kiểm tra xem người dùng có tồn tại không.
        """
        result = self.get_user(email=email)
        if result['success']:
            return True
        if result['code'] == 'NOT_FOUND':    # ◄ procedure THROW 51100 -> chắc chắn không có tài khoản
            return False
        raise DatabaseError('Không kiểm tra được tài khoản')    # ◄ mất kết nối, hệ thống bận...: không được đoán "có" hay "không"
```

Hai hàm này hiện không được gọi ở đâu trong dự án (đã tìm trong `src` và `tests`). Chúng vẫn nêu một nguyên tắc
đúng: "không tìm thấy" và "không kiểm tra được" là hai kết quả khác nhau, không được gộp làm một.

### Dòng 610–645 — `get_user()` và `list_users_page()`: đọc một tài khoản, đọc một trang

```python
    def get_user(self, email=None, *, user_id=None):    # ◄ gọi get_user('a@b.vn') hoặc get_user(user_id='0123456789ABCDEF')
        """
        Lấy thông tin người dùng theo email hoặc ID.
        Trả thêm user=dict và external_logins=list[dict].
        """
        # Gọi stored procedure 'usp_User_Get' với user_id và email đã chuẩn hóa.
        result = self._call('get', *_who(user_id, email))    # ◄ dấu * rải cặp (UserId, email) của _who() thành hai giá trị @UserId, @Email

        # Nếu có kết quả, lấy user từ result_sets đầu tiên
        result['user'] = result['records'][0] if result['success'] and result['records'] else None    # ◄ dòng hồ sơ dạng dict, hoặc None
        # external_logins từ result_sets thứ hai (nếu có).
        # ◄ tập kết quả thứ hai của procedure: các liên kết Google/Facebook; khi lỗi thì result_sets rỗng -> []
        result['external_logins'] = result['result_sets'][1]['records'] if len(result['result_sets']) > 1 else []

        # Nếu không có kết quả, trả về user=None và external_logins=[].
        return result    # ◄ vẫn là dict chuẩn, thêm hai khóa tiện dùng 'user' và 'external_logins'

    def list_users_page(self, page_number=1, page_size=20, *, user_id=None, email=None):    # ◄ một trang tài khoản; có thể lọc theo một người
        """
        Lấy danh sách người dùng theo trang, với phân trang bằng page_number và page_size.
        Trả về total_rows, users=list[dict].
        """
        # Kiểm tra page_number và page_size là số nguyên dương, nếu không hợp lệ thì trả về lỗi INVALID_INPUT.
        page_number = _positive(page_number, 'Trang', 2147483647)    # ◄ 2147483647 = giá trị lớn nhất của kiểu INT trong SQL Server
        page_size = _positive(page_size, 'Số dòng', 200)    # ◄ tối đa 200 dòng/trang, trùng giới hạn trong procedure
        if page_number is None or page_size is None:    # ◄ không bao giờ đúng: _positive() hoặc trả số, hoặc ném ValueError
            return _error('INVALID_INPUT', 'Tham số trang và số dòng không hợp lệ.')

        # Gọi stored procedure 'usp_User_List' với user_id, email, page_number và page_size đã chuẩn hóa.
        result = self._call('list', *_who(user_id, email, allow_empty=True), page_number, page_size)    # ◄ allow_empty: không lọc = lấy tất cả

        # Nếu có kết quả, lấy tổng số dòng từ result_sets đầu tiên và danh sách người dùng từ result_sets thứ hai (nếu có).
        # ◄ tập 1 của procedure là một dòng TotalRows: tổng số tài khoản TRƯỚC khi cắt trang
        result['total_rows'] = result['records'][0]['TotalRows'] if result['success'] and result['records'] else 0
        # ◄ tập 2 là các dòng hồ sơ của trang, tài khoản mới tạo xếp trước
        result['users'] = result['result_sets'][1]['records'] if len(result['result_sets']) > 1 else []

        # Nếu không có kết quả, trả về total_rows=0 và users=[].
        return result
```

Không tìm thấy tài khoản thì `usp_User_Get` chạy `THROW 51100`, nên `get_user()` trả `success=False`,
`code='NOT_FOUND'`, `user=None`. Dòng hồ sơ không bao giờ chứa hash hay salt mật khẩu, nên đưa `result['user']` lên
giao diện là an toàn.

Chú thích gốc ở dòng 631 nói hàm "trả về lỗi INVALID_INPUT", nhưng thực tế `_positive()` NÉM `ValueError` khi giá
trị sai; hai dòng 634–635 là mã chết. `usp_User_List` sắp theo `CreatedAt DESC, UserId` nên thứ tự các trang ổn định
giữa các lần gọi.

### Dòng 647–668 — `list_users()`: đổi "offset/limit" thành "trang"

```python
    def list_users(self, offset=0, limit=100):    # ◄ kiểu gọi quen thuộc "bỏ qua offset dòng, lấy limit dòng"
        """
        Lấy danh sách người dùng với phân trang bằng offset và limit.
        - offset: số dòng bỏ qua, phải là số nguyên >=0.
        - limit: số dòng tối đa trả về, phải là số nguyên dương <=200.

        Vì khi offset lớn, việc gọi list_users_page nhiều lần có thể gây tốn tài nguyên, nên hàm này chỉ nên dùng cho các trường hợp cần lấy một số lượng nhỏ người dùng.
        """
        # Kiểm tra offset là số nguyên >=0, nếu không hợp lệ thì raise ValueError.
        if type(offset) is not int or offset < 0:    # ◄ cùng cách kiểm tra chặt như _positive(), chỉ khác là cho phép số 0
            raise ValueError('offset phải là số nguyên >=0')

        # Kiểm tra limit là số nguyên dương <=200, nếu không hợp lệ thì raise ValueError.
        limit = _positive(limit, 'limit', 200)
        # Tính toán page và skip dựa trên offset và limit. (page là số trang, skip là số dòng bỏ qua trong trang đó)
        page, skip = divmod(offset, limit) # divmod trả về (offset // limit, offset % limit)    # ◄ ví dụ offset=25, limit=10 -> page=2, skip=5

        # Gọi list_users_page để lấy trang đầu tiên
        result = self.list_users_page(page + 1, limit)    # ◄ procedure đánh số trang từ 1 nên phải cộng 1

        if not result['success']:
            return result    # ◄ lỗi CSDL: trả nguyên dict lỗi cho nơi gọi
```

### Dòng 670–688 — `list_users()`: ghép phần còn thiếu từ trang kế tiếp

```python
        # Lấy các dòng từ skip đến hết trang.
        # Ví dụ: nếu offset=5, limit=10, thì page=0, skip=5, sẽ lấy từ dòng 5 đến dòng 9 (tổng cộng 5 dòng) từ trang đầu tiên.
        rows = result['users'][skip:]    # ◄ bỏ `skip` dòng đầu của trang vì chúng nằm trước offset

        # Nếu số dòng lấy được ít hơn limit và vẫn còn dòng tiếp theo, thì gọi list_users_page để lấy trang tiếp theo và nối vào rows.
        # ví dụ: nếu offset=5, limit=10, và trang đầu tiên chỉ có 5 dòng, thì sẽ lấy thêm 5 dòng từ trang tiếp theo để đủ 10 dòng.
        if skip and len(rows) < limit and offset + len(rows) < result['total_rows']:    # ◄ còn thiếu dòng VÀ phía sau vẫn còn dữ liệu
            following = self.list_users_page(page + 2, limit)    # ◄ trang liền sau (lời gọi CSDL thứ hai, trên kết nối khác)
            if not following['success']:
                return following
            rows += following['users'][:limit-len(rows)]    # ◄ chỉ lấy đúng số dòng còn thiếu

        # Chỉ định các cột cố định để trả về, và chuẩn hóa dữ liệu thành dạng tuple cho data.
        columns = ['UserName', 'Email', 'IsActivate', 'ActivatedAt', 'Privilege']
        data = [tuple(row[c] for c in columns) for row in rows]    # ◄ mỗi dòng thành tuple 5 phần tử theo đúng thứ tự `columns`

        # Cập nhật lại kết quả các trường users, records, columns và data để trả về kết quả đầy đủ.
        result.update(users=rows, records=rows, columns=columns, data=data)    # ◄ ghi đè 4 khóa; total_rows và result_sets giữ của trang đầu
        return result
```

Ví dụ `list_users(offset=5, limit=10)`: `divmod(5, 10)` cho `page=0, skip=5`. Trang 1 chứa các dòng thứ 0–9, bỏ 5
dòng đầu còn dòng 5–9; vì còn thiếu 5 dòng nên lấy thêm 5 dòng đầu của trang 2 (dòng 10–14). Kết quả là dòng 5–14,
đúng 10 dòng. Hàm này hiện không được nơi nào trong ứng dụng gọi.

### Dòng 690–728 — `get_information_all_user()` và `get_username()`

```python
    def get_information_all_user(self):    # ◄ gom TẤT CẢ tài khoản bằng cách đọc lần lượt từng trang 200 dòng
        """
        Lấy thông tin tất cả người dùng, không phân trang.
        """
        # Khai báo danh sách all_rows để lưu trữ tất cả người dùng và biến page để phân trang.
        all_rows, page = [], 1

        # Chạy vòng lặp để gọi list_users_page cho đến khi không còn người dùng nào nữa. Mỗi lần gọi, thêm kết quả vào all_rows.
        while True:
            # Lấy danh sách người dùng theo trang với page_size=200. Nếu có lỗi, trả về kết quả lỗi.
            result = self.list_users_page(page, 200)    # ◄ mỗi trang là một lần gọi procedure trên một kết nối riêng

            if not result['success']:
                return result    # ◄ hỏng giữa chừng thì bỏ cả phần đã đọc, trả dict lỗi

            # Nếu có người dùng, thêm vào all_rows. Nếu không còn người dùng nào, thoát khỏi vòng lặp.
            all_rows.extend(result['users'])
            if len(result['users']) < 200:    # ◄ trang chưa đầy = đây là trang cuối
                break

            # Tăng page lên 1 để lấy trang tiếp theo.
            page += 1

        # Chỉ định các cột cố định để trả về, và chuẩn hóa dữ liệu thành dạng tuple cho data.
        cols = ['UserId','UserName', 'Email', 'IsActivate', 'ActivatedAt', 'Privilege', 'AuthVersion']    # ◄ 7 cột theo thứ tự mà giao diện đọc
        data = [tuple(r[c] for c in cols) for r in all_rows]
        return self._success([{'columns': cols, 'data': data, 'records': all_rows}])    # ◄ đóng gói thành dict chuẩn với một tập kết quả

    def get_username(self, email):    # ◄ lấy tên hiển thị của một email; cũng dùng để hỏi "email này đã đăng ký chưa?"
        """
        Lấy tên người dùng từ email.
        """
        result = self.get_user(email)
        if result['success']:
            if not result.get('user'):
                # Procedure báo thành công nhưng không có dòng nào: coi như không tìm thấy
                return _error('NOT_FOUND', 'Không tìm thấy tài khoản.')
            result.update(columns=['UserName'], data=[(result['user']['UserName'],)])    # ◄ data thu lại còn một ô: [(tên,)]
        return result    # ◄ khi lỗi (kể cả NOT_FOUND do procedure báo) thì trả nguyên dict lỗi
```

`get_information_all_user()` được gọi từ trang quản lý tài khoản (`src/gui/home_window.py`), trang trò chuyện
(`src/gui/chat_window.py`) và tác vụ gửi email thống kê tài khoản (`src/schedule_work/builtin_tasks.py`). Các trang
dữ liệu được đọc trên những kết nối riêng, không chung một "ảnh chụp": khi có hơn 200 tài khoản mà đúng lúc đó có
người đăng ký hoặc bị xóa, một dòng có thể xuất hiện hai lần hoặc bị sót ở chỗ giáp hai trang. Với danh sách hiển
thị thì chấp nhận được; đừng dùng kết quả này để đối soát.

`get_username()` được màn hình đăng nhập (`src/gui/login_gui.py`) dùng ở ba hàm chạy nền:
`get_otp_for_reset_password_in_thread()` trước khi gửi OTP, `update_password_for_user_in_thread()` trước khi đặt lại
mật khẩu và `create_new_account_login_in_thread()` trước khi đăng ký. Chỉ hai khóa `columns`, `data` được thu gọn;
`records` và `user` vẫn là cả dòng hồ sơ.

### Dòng 730–762 — `_hash_password()` và `create_new_user()`: đăng ký tài khoản nội bộ

```python
    def _hash_password(self, password):    # ◄ biến mật khẩu gốc thành cặp (salt, mã băm) để lưu
        """
        Mã hóa mật khẩu bằng thuật toán scrypt, trả về (salt, hashed).
        """
        # Kiểm tra mật khẩu không rỗng, không chứa null, và không vượt quá giới hạn UTF-16 code units.
        password = _text(password, 'Mật khẩu', 1024, strip=False)    # ◄ strip=False: khoảng trắng đầu/cuối là một phần của mật khẩu
        # Hash mật khẩu bằng hàm hash. Trả về (salt, hashed); Hash.scrypt trả None nếu băm thất bại.
        hashed_result = Hash.scrypt(password)    # ◄ src/services/hash.py: sinh salt ngẫu nhiên rồi băm bằng scrypt
        if not hashed_result:
            raise DatabaseError('Không băm được mật khẩu')    # ◄ thà dừng còn hơn lưu một tài khoản không có mật khẩu hợp lệ
        salt, hashed = hashed_result
        # Kiểm tra salt và hashed không rỗng, không chứa null, và không vượt quá giới hạn UTF-16 code units.
        hashed = _text(hashed, 'PasswordHash', 500, strip=False)    # ◄ 500 = độ rộng cột Users.PasswordHash NVARCHAR(500)
        salt = None if salt is None else _text(salt, 'PasswordSalt', 500, strip=False)
        return salt, hashed

    def create_new_user(self, username, email, password, privilege='User', *,    # ◄ đăng ký bằng email + mật khẩu
                        full_name=None, phone_number=None, date_of_birth=None,
                        address=None, avatar_url=None):
        """
        Tạo tài khoản mới với quyền User mặc định. Nếu privilege khác 'User', raise ValueError.
        """
        if privilege != 'User':    # ◄ chặn leo quyền ngay từ cửa: không ai tự đăng ký thành Admin được
            raise ValueError('Đăng ký mới chỉ cấp User. Các quyền khác phải do admin cấp sau.')

        username = _text(username, 'Tên hiển thị', 200)
        salt, hashed = self._hash_password(password)    # ◄ mật khẩu gốc dừng lại ở đây; từ dòng sau chỉ còn mã băm

        # Gọi stored procedure 'usp_User_RegisterLocal' với các tham số đã chuẩn hóa. Nếu full_name là None, sẽ dùng username làm full_name.
        return self._call('register', _email(email), username, hashed, salt,    # ◄ 9 giá trị theo đúng thứ tự khai báo ở PROCEDURES['register']
                          _text(full_name if full_name is not None else username, 'Họ tên', 200),
                          _optional(phone_number, 'SĐT', 30), _dob(date_of_birth),
                          _optional(address, 'Địa chỉ', 500), _optional(avatar_url, 'Ảnh', 2048))
```

**Điều xảy ra trong CSDL.** `usp_User_RegisterLocal` (`docs/database/12_proc_user_register_local.sql`) mở giao dịch,
xin khóa ứng dụng, kiểm tra email trùng (`51106`), sinh `UserId` từ 8 byte ngẫu nhiên, rồi chèn MỘT dòng `Users`
(`IsActivate = 0`, `Privilege = 'User'`) và MỘT dòng `UserProfiles`. Hai lệnh chèn nằm chung giao dịch nên không bao
giờ có tài khoản thiếu hồ sơ. Tài khoản mới chưa kích hoạt: người dùng chỉ đăng nhập được sau khi Admin duyệt.

**Lưu ý.** Mật khẩu sai dạng (rỗng, dài quá 1024) làm hàm NÉM `ValueError`, băm lỗi thì ném `DatabaseError`; nơi gọi
phải bắt các ngoại lệ này. Quyền luôn do procedure ghi cứng là `'User'`, tham số `privilege` chỉ tồn tại để từ chối
giá trị khác.

### Dòng 764–785 — `update_user_profile()`: sửa hồ sơ với ba trạng thái cho mỗi trường

```python
    def update_user_profile(self, email=None, *, user_id=None, username=None,    # ◄ username=None nghĩa là giữ nguyên tên hiển thị
                            full_name=UNSET, phone_number=UNSET, date_of_birth=UNSET,    # ◄ mặc định UNSET = "tôi không nhắc tới trường này"
                            address=UNSET, avatar_url=UNSET):
        """
        Cập nhật hồ sơ người dùng.
        Nếu một trường là UNSET thì không thay đổi, nếu là None thì xóa giá trị, nếu có giá trị thì cập nhật.
        """
        # Chuẩn hóa user_id và email, raise ValueError nếu cả hai đều không hợp lệ.
        args = list(_who(user_id, email))    # ◄ hai giá trị đầu: @UserId, @Email
        args.append(None if username is None else _text(username, 'Tên hiển thị', 200))    # ◄ giá trị thứ ba: @UserName

        # Kiểm tra và chuẩn hóa các trường full_name, phone_number, date_of_birth, address, avatar_url.
        # Nếu giá trị là UNSET thì không thay đổi, nếu là None thì xóa giá trị, nếu có giá trị thì cập nhật.
        # ◄ mỗi bộ ba gồm (giá trị, tên trường để báo lỗi, độ dài tối đa); size=None đánh dấu trường ngày sinh
        for value, name, size in ((full_name, 'Họ tên', 200), (phone_number, 'SĐT', 30), (date_of_birth, 'Ngày sinh', None), (address, 'Địa chỉ', 500), (avatar_url, 'Ảnh', 2048)):
            # Thêm vào args theo thứ tự của stored procedure.
            if value is UNSET:    # ◄ so bằng `is`: chỉ đúng với chính đối tượng UNSET
                args.extend((None, False))    # ◄ cặp (@X=NULL, @SetX=0): procedure bỏ qua trường này
            else:
                args.extend((_dob(value) if size is None else _optional(value, name, size), True))    # ◄ cặp (@X=giá trị hoặc NULL, @SetX=1)

        # Gọi stored procedure 'usp_User_UpdateProfile' với các tham số đã chuẩn hóa. Nếu có lỗi, trả về kết quả lỗi.
        return self._call('profile', *args)    # ◄ tổng cộng 2 + 1 + 5×2 = 13 giá trị, khớp 13 tên ở PROCEDURES['profile']
```

Ví dụ: `update_user_profile('a@b.vn', phone_number=None)` xóa số điện thoại và không đụng tới họ tên, địa chỉ;
`update_user_profile('a@b.vn', address='Hà Nội')` chỉ đổi địa chỉ. Nếu dùng `None` cho cả "không đổi" lẫn "xóa" thì
không thể diễn đạt được ý thứ nhất, nên mới cần cờ `@SetX` đi kèm từng trường. Hàm này hiện chưa có nơi gọi trong
ứng dụng.

### Dòng 787–821 — Khóa/mở tài khoản, ghi chú trạng thái, đổi email, xóa tài khoản

```python
    def activate_user(self, email=None, activate=True, *, user_id=None):    # ◄ Admin duyệt (kích hoạt) hoặc khóa một tài khoản
        """
        Kích hoạt hoặc vô hiệu hóa tài khoản người dùng.
        - Nếu activate=True, sẽ kích hoạt tài khoản.
        - Nếu activate=False, sẽ vô hiệu hóa tài khoản.
        """
        if type(activate) is not bool:    # ◄ chặn kiểu gọi nhầm activate='False' (chuỗi khác rỗng luôn "đúng") -> kích hoạt nhầm
            raise ValueError('activate phải là bool')
        return self._call('activate' if activate else 'deactivate', *_who(user_id, email))    # ◄ chọn một trong hai procedure

    def set_user_status(self, status, email=None, *, user_id=None):    # ◄ ghi chú trạng thái tự do, không ảnh hưởng quyền đăng nhập
        """
        Thiết lập trạng thái cho người dùng.
        - status: chuỗi tối đa 50 ký tự, có thể rỗng hoặc None để xóa trạng thái.
        """
        return self._call('status', _optional(status, 'Status', 50), *_who(user_id, email))

    def change_email_user(self, new_email, email=None, *, user_id=None):    # ◄ đổi email đăng nhập
        """
        Thay đổi email của người dùng.
        - new_email: email mới.
        - email: email hiện tại (nếu có).
        - user_id: ID của người dùng (nếu có).
        """
        # Chỉ gọi sau xác thực lại + xác minh email mới ở tầng nghiệp vụ.
        return self._call('email', _email(new_email), *_who(user_id, email))    # ◄ thứ tự giá trị theo PROCEDURES['email']: NewEmail trước

    def delete_account(self, email=None, *, user_id=None):    # ◄ xóa hẳn tài khoản, không khôi phục được
        """
        Xóa tài khoản người dùng.
        - email: email của người dùng (nếu có).
        - user_id: ID của người dùng (nếu có).
        """
        # FK CASCADE xóa hồ sơ/liên kết và bảng V2. FK bảng khác có thể chặn.
        return self._call('delete', *_who(user_id, email))
```

**Liên hệ với `AuthVersion`.** `usp_User_Activate` và `usp_User_Deactivate` tăng `AuthVersion` thêm 1 khi trạng thái
thật sự đổi; `usp_User_ChangeEmail` luôn tăng. Hệ quả: khóa một tài khoản làm MỌI phiên đăng nhập của người đó mất
hiệu lực ngay ở lần kiểm tra kế tiếp (xem `get_user_by_session()`, dòng 1168), không cần xóa từng phiên.
`usp_User_SetStatus` không tăng, vì ghi chú trạng thái không liên quan bảo mật.

**Khi xóa.** Các bảng `UserProfiles`, `UserExternalLogin`, `AuthSessions`, `UserOTP` có khóa ngoại `ON DELETE
CASCADE` nên bị xóa theo. Nếu về sau có bảng nghiệp vụ tham chiếu `Users` mà không CASCADE, SQL Server báo lỗi 547
và người dùng thấy `RELATED_DATA` – "Dữ liệu liên quan không cho phép thao tác này."

Trong ứng dụng, `activate_user()` và `delete_account()` được gọi từ trang quản lý tài khoản
(`src/gui/home_window.py`); `set_user_status()` và `change_email_user()` chưa có nơi gọi. Lớp này KHÔNG kiểm tra
người đang thao tác có phải Admin hay không: việc đó thuộc về giao diện gọi nó.

### Dòng 823–857 — Lấy hash/salt để kiểm tra mật khẩu ở phía Python

```python
    def get_local_credentials(self, email):    # ◄ hàm DUY NHẤT trả hash và salt mật khẩu ra khỏi CSDL
        """
        Lấy thông tin xác thực cục bộ của người dùng.
        - email: email của người dùng.
        """
        # Chỉ backend được nhận hash/salt; không trả result này ra HTTP/UI.
        return self._call('credentials', _email(email))    # ◄ 0 hoặc 1 dòng: UserId, Email, PasswordHash, PasswordSalt, IsActivate, AuthVersion

    def get_password_salt_password_privilege_user(self, email):    # ◄ gom đủ thông tin cho một lần đăng nhập bằng mật khẩu
        """
        Lấy thông tin mật khẩu, salt, và quyền của người dùng.
        - email: email của người dùng.
        - return: thông tin mật khẩu, salt, và quyền của người dùng.
        - return type: dict
        """
        # Lấy thông tin xác thực cục bộ của người dùng. Nếu không thành công hoặc không có bản ghi, trả về kết quả lỗi.
        result = self.get_local_credentials(email)
        if not result['success'] or not result['records']:    # ◄ lỗi CSDL, HOẶC email chưa đăng ký (thành công nhưng 0 dòng)
            return result

        # Lấy thông tin hồ sơ người dùng từ user_id trong bản ghi xác thực. Nếu không thành công, trả về kết quả lỗi.
        credential = result['records'][0]    # ◄ dict của dòng duy nhất vừa đọc
        # Lấy thông tin hồ sơ người dùng từ user_id trong bản ghi xác thực. Nếu không thành công, trả về kết quả lỗi.
        profile = self.get_user(user_id=credential['UserId'])    # ◄ lời gọi CSDL thứ hai: cần thêm ActivatedAt và Privilege
        if not profile['success']:
            return profile

        # Chuẩn hóa dữ liệu trả về: chỉ giữ các cột cần thiết và thêm thông tin ActivatedAt và Privilege từ hồ sơ người dùng.
        cols = ['PasswordHash', 'PasswordSalt', 'IsActivate', 'ActivatedAt', 'Privilege', 'UserId', 'AuthVersion']    # ◄ thứ tự mà auth_adapter.py đọc
        row = {**credential, 'ActivatedAt': profile['user']['ActivatedAt'],    # ◄ {**a, ...}: chép dict `credential` rồi thêm hai khóa
               'Privilege': profile['user']['Privilege']}

        # Cập nhật lại kết quả với các cột cần thiết và dữ liệu đã chuẩn hóa.
        result.update(columns=cols, data=[tuple(row[c] for c in cols)], records=[row])    # ◄ một dòng 7 cột theo thứ tự `cols`
        return result
```

**Vì sao so mật khẩu ở Python chứ không ở SQL.** scrypt là hàm băm cố ý chậm và tốn bộ nhớ; SQL Server không có
sẵn hàm này. Vì vậy quy trình là: đọc hash + salt về, `Hash.verify()` so trong Python, rồi mới báo CSDL ghi nhận
đăng nhập. Khi email chưa đăng ký, hàm trả `success=True` với `data == []`: nơi gọi phải kiểm tra `data` rỗng chứ
không chỉ nhìn `success`. `src/services/auth_adapter.py` (hàm `password_login`) là nơi gọi duy nhất trong ứng dụng.

**Giới hạn cần biết.** Đây là phần mềm hai tầng: máy trạm nối thẳng vào SQL Server, nên tài khoản SQL của phần mềm
buộc phải có quyền chạy `usp_User_GetLocalCredentials`. Ai lấy được chuỗi kết nối trên máy trạm thì đọc được mã
băm mật khẩu của người khác; scrypt chỉ làm việc dò ngược tốn kém, không ngăn được việc đọc. Hai lời gọi CSDL ở đây
cũng không cùng một giao dịch: nếu tài khoản bị sửa giữa hai lần đọc, `AuthVersion` (lấy ở lần đầu) sẽ lệch và bị
phát hiện ở bước ghi nhận đăng nhập hoặc tạo phiên (`AUTH_CHANGED`).

### Dòng 859–879 — `record_local_login()` và `update_last_login_at()`

```python
    def record_local_login(self, user_id, expected_auth_version):    # ◄ gọi SAU khi mật khẩu đã được so khớp ở Python
        """
        Ghi nhận lần đăng nhập cục bộ của người dùng.
        - user_id: ID của người dùng.
        - expected_auth_version: phiên bản xác thực mong đợi, dùng để kiểm tra race condition. Nếu không khớp, procedure sẽ trả về lỗi.
        """
        return self._call('login', _text(_user_id(user_id), 'UserId', 16),    # ◄ _user_id() trả None nếu rỗng -> _text() ném lỗi: UserId là bắt buộc
                          _positive(expected_auth_version, 'AuthVersion', 2147483647))    # ◄ AuthVersion đọc được lúc lấy hash mật khẩu

    def update_last_login_at(self, email, *, expected_auth_version=None):    # ◄ bản cũ nhận email thay vì UserId
        """
        Cập nhật thời gian đăng nhập cuối cùng của người dùng.
        - email: email của người dùng.
        - expected_auth_version: phiên bản xác thực mong đợi, dùng để kiểm tra race condition. Nếu không khớp, procedure sẽ trả về lỗi.
        Adapter cũ phải truyền version từ bước verify mật khẩu.
        OAuth đã cập nhật LastLoginAt trong procedure external, không gọi hàm này.
        """
        if expected_auth_version is None:    # ◄ không cho bỏ qua bước đối chiếu phiên bản
            raise ValueError('Phải truyền AuthVersion từ bước xác thực mật khẩu')
        result = self.get_user(email)    # ◄ đổi email thành UserId
        # ◄ tìm thấy thì ghi nhận đăng nhập; không thì trả nguyên dict lỗi của get_user()
        return self.record_local_login(result['user']['UserId'], expected_auth_version) if result['success'] else result
```

**`AuthVersion` làm "vé kiểm tra" như thế nào.** Đăng nhập bằng mật khẩu gồm hai bước tách rời: (1) đọc hash/salt
kèm `AuthVersion` rồi so mật khẩu ở Python, (2) báo CSDL ghi nhận. Giữa hai bước, tài khoản có thể bị khóa hoặc
bị đổi mật khẩu. Ở bước 2, `usp_User_RecordLocalLogin` (`docs/database/22_proc_user_record_local_login.sql`) kiểm tra
lại ngay trong giao dịch của nó: tài khoản không còn hoạt động thì `THROW 51104`; `AuthVersion` khác số đã đọc ở
bước 1 (hoặc tài khoản không còn mật khẩu) thì `THROW 51115` – `AUTH_CHANGED`. Chỉ khi qua cả hai kiểm tra nó mới
cập nhật `LastLoginAt`. Nhờ vậy một mật khẩu vừa bị đổi không thể còn dùng được "thêm một lần chót".
`update_last_login_at()` hiện không có nơi gọi.

### Dòng 881–911 — `login_local()`: đăng nhập trọn gói bằng email và mật khẩu

```python
    def login_local(self, email, password):    # ◄ đủ 3 bước: đọc hash -> so mật khẩu -> ghi nhận; KHÔNG tạo phiên đăng nhập
        """
        Đăng nhập cục bộ bằng email và mật khẩu.
        - email: email của người dùng.
        - password: mật khẩu của người dùng.
        """
        # Kiểm tra email và password không rỗng, không chứa null, và không vượt quá giới hạn UTF-16 code units.
        email = _email(email)
        password = _text(password, 'Mật khẩu', 1024, strip=False)    # ◄ giới hạn 1024 cũng chặn việc bắt máy băm một chuỗi khổng lồ

        # Truy vấn thông tin xác thực cục bộ của người dùng. Nếu không thành công hoặc không có bản ghi, trả về kết quả lỗi.
        result = self.get_local_credentials(email)

        if not result['success']:
            return result
        if not result['records']:    # ◄ email chưa đăng ký
            return _error('INVALID_CREDENTIALS', 'Email hoặc mật khẩu không đúng.')    # ◄ cùng câu với "sai mật khẩu": không lộ email nào có thật

        # Lấy thông tin người dùng từ bản ghi xác thực. Nếu không có PasswordHash hoặc PasswordSalt, trả về lỗi.
        user = result['records'][0]
        try:
            # ◄ tài khoản chỉ đăng nhập bằng Google/Facebook có PasswordHash = NULL -> coi là sai; `is True`: chỉ nhận đúng giá trị True
            valid = user['PasswordHash'] is not None and Hash.verify(user['PasswordSalt'], user['PasswordHash'], password) is True
        except Exception as e: # pylint: disable=broad-except    # ◄ dữ liệu hash/salt hỏng (không phải chuỗi hex...) -> lỗi riêng, không ném ra ngoài
            logger.error('Lỗi khi kiểm tra mật khẩu: %s', str(e))
            return _error('HASH_VERIFY_ERROR', 'Không kiểm tra được dữ liệu mật khẩu.')

        if not valid:
            return _error('INVALID_CREDENTIALS', 'Email hoặc mật khẩu không đúng.')

        # SP kiểm tra IsActivate và ExpectedAuthVersion.
        return self.record_local_login(user['UserId'], user['AuthVersion'])    # ◄ thành công: trả dòng hồ sơ (không có hash/salt)
```

Tài khoản bị khóa chỉ lộ ra ở bước cuối (`ACCOUNT_INACTIVE`), tức là sau khi mật khẩu đã đúng; người lạ không dò
được trạng thái tài khoản. Trong ứng dụng, hàm này chỉ được khối chạy thử cuối tệp gọi; đăng nhập thật đi qua
`password_login()` của `src/services/auth_adapter.py`, nơi làm lại đúng các bước trên rồi tạo thêm phiên đăng nhập.

### Dòng 913–937 — `update_password_user()`: đặt mật khẩu mới

```python
    # ◄ hai tham số sau dấu * phải truyền theo tên; expected_auth_version tuy mặc định None nhưng thực tế BẮT BUỘC (xem dòng 899)
    def update_password_user(self, email, password=None, *, user_id=None, expected_auth_version=None):
        """
        Cập nhật mật khẩu cho người dùng.
        - email: email của người dùng.
        - password: mật khẩu mới.
        - user_id: ID của người dùng.
        - expected_auth_version: phiên bản xác thực mong đợi, dùng để kiểm tra race condition. Nếu không khớp, procedure sẽ trả về lỗi.
        """
        # Kiểm tra email và password không rỗng, không chứa null, và không vượt quá giới hạn UTF-16 code units.
        email = _email(email)
        password = _text(password, 'Mật khẩu', 1024, strip=False)    # ◄ password=None rơi vào đây và bị ném ValueError

        # Kiểm tra expected_auth_version là số nguyên dương, nếu không hợp lệ thì raise ValueError.
        version = _positive(expected_auth_version, 'AuthVersion đã xác thực', 2147483647)    # ◄ None -> ValueError: không có "vé" thì không đổi

        # Nếu user_id không được cung cấp, lấy user_id từ email. Nếu không tìm thấy người dùng, trả về kết quả lỗi.
        if user_id is None:
            result = self.get_user(email)
            if not result['success']:
                return result
            user_id = result['user']['UserId']

        # Hash mật khẩu mới bằng thuật toán scrypt, trả về salt và hashed. Sau đó gọi stored procedure 'usp_User_UpdatePassword' với user_id, hashed, version và salt.
        salt, hashed = self._hash_password(password)    # ◄ salt MỚI cho mỗi lần đặt mật khẩu
        return self._call('password', _text(_user_id(user_id), 'UserId', 16), hashed, version, salt)    # ◄ thứ tự theo PROCEDURES['password']
```

**Vì sao bắt buộc có `expected_auth_version`.** Đây là phép "so rồi mới ghi" (compare-and-swap).
`usp_User_SetPassword` chỉ ghi khi `AuthVersion` hiện tại đúng bằng số người gọi đưa vào, rồi tăng nó thêm 1. Hai
hệ quả: (1) một yêu cầu cũ (ví dụ kết quả kiểm tra OTP từ trước một lần đổi mật khẩu khác) bị từ chối với
`AUTH_CHANGED`; (2) sau khi đổi thành công, mọi phiên đăng nhập và OTP cũ của tài khoản tự mất hiệu lực vì chúng
mang số phiên bản cũ. Procedure cũng từ chối tài khoản chưa kích hoạt (`51104`).

Chú thích gốc ở dòng 935 ghi tên procedure là `usp_User_UpdatePassword`; tên thật trong `PROCEDURES` là
`usp_User_SetPassword`. Hai nơi gọi hàm này: màn hình quên mật khẩu (`src/gui/login_gui.py`, truyền `user_id` và
`auth_version` nhận từ `verify_and_consume_otp()`) và chức năng Admin đổi mật khẩu (`src/gui/home_window.py`).

### Dòng 939–956 — `_provider()`: kiểm tra nhà cung cấp đăng nhập ngoài

```python
    @staticmethod
    def _provider(provider, provider_id):    # ◄ chuẩn hóa cặp (nhà cung cấp, mã người dùng do nhà cung cấp cấp)
        """
        Chuẩn hóa provider và provider_id.
        - provider: tên nhà cung cấp (ví dụ: 'google', 'facebook'), sẽ được chuyển thành chữ thường.
        - provider_id: ID của người dùng từ nhà cung cấp, sẽ được giữ nguyên (không strip/lower) vì có thể là chuỗi opaque.
        """
        provider = _text(provider, 'Provider', 50).lower()
        if provider not in {'google', 'facebook'}:    # ◄ danh sách cho phép; procedure cũng kiểm tra lại y hệt (lỗi 51109)
            raise ValueError('Provider không hỗ trợ')

        # ID opaque: không strip/lower nội dung do provider cấp.
        provider_id = _text(provider_id, 'ProviderUserId', 255, strip=False)    # ◄ giữ nguyên từng ký tự: 'Ab1' và 'ab1' là hai người khác nhau
        if not provider_id.strip():    # ◄ nhưng một chuỗi toàn khoảng trắng thì không phải là mã
            raise ValueError('ProviderUserId không được rỗng')

        # Trả về provider và provider_id đã chuẩn hóa.
        return provider, provider_id
```

"Opaque" nghĩa là ta không được suy diễn gì về nội dung mã: Google trả trường `sub`, Facebook trả `id`, và chỉ
được so sánh nguyên văn. Phía SQL cũng so cột `ProviderUserId` bằng collation nhị phân
(`Latin1_General_100_BIN2`), tức phân biệt hoa thường và từng byte.

### Dòng 958–985 — `resolve_or_register_external_user()`: đăng nhập bằng Google/Facebook

```python
    def resolve_or_register_external_user(self, provider, provider_user_id,    # ◄ "tìm tài khoản ứng với danh tính ngoài này, chưa có thì tạo"
                                          provider_email=None, display_name=None, *,
                                          full_name=None,
                                          phone_number=None, date_of_birth=None,
                                          address=None, avatar_url=None):
        """
        Giải quyết hoặc đăng ký người dùng bên ngoài.
        - provider: tên nhà cung cấp (ví dụ: 'google', 'facebook').
        - provider_user_id: ID của người dùng từ nhà cung cấp.
        - provider_email: email từ nhà cung cấp (đã xác thực); là email của tài khoản khi tạo mới.
        - display_name: tên hiển thị.
        - full_name: họ tên đầy đủ.
        - phone_number: số điện thoại.
        - date_of_birth: ngày sinh.
        - address: địa chỉ.
        - avatar_url: URL ảnh đại diện.
        """
        # Chuẩn hóa provider và provider_user_id, nếu không hợp lệ thì raise ValueError.
        provider, provider_user_id = self._provider(provider, provider_user_id)

        # Gọi stored procedure 'usp_User_ExternalLogin' với các tham số đã chuẩn hóa. Nếu có lỗi, trả về kết quả lỗi.
        result = self._call('external', provider, provider_user_id,    # ◄ 9 giá trị theo thứ tự ở PROCEDURES['external']
            _optional(provider_email, 'ProviderEmail', 320),
            _optional(display_name, 'Tên hiển thị', 200), _optional(full_name, 'Họ tên', 200),
            _optional(phone_number, 'SĐT', 30), _dob(date_of_birth),
            _optional(address, 'Địa chỉ', 500), _optional(avatar_url, 'Ảnh', 2048))

        return result    # ◄ success=True chưa có nghĩa là được đăng nhập: phải đọc cột result_code
```

`usp_User_LoginExternal` (`docs/database/13_proc_user_login_external.sql`; chú thích gốc dòng 978 ghi nhầm tên) luôn
trả ít nhất một dòng, cột đầu tiên là `result_code`:

| `result_code` | Ý nghĩa | CSDL đã làm gì |
|---|---|---|
| `LOGIN_ALLOWED` | Danh tính ngoài đã liên kết, tài khoản đang hoạt động | Cập nhật `LastLoginAt`, `ProviderEmail`; trả hồ sơ |
| `ACCOUNT_INACTIVE` | Đã liên kết nhưng tài khoản bị khóa/chưa duyệt | Không ghi gì |
| `CREATED_PENDING` | Người hoàn toàn mới | Tạo `Users` (chưa kích hoạt, quyền `User`, không mật khẩu), `UserProfiles`, `UserExternalLogin`; trả hồ sơ |
| `LINK_REQUIRED` | Chưa liên kết, nhưng email đã thuộc một tài khoản có sẵn | Không ghi gì, không trả hồ sơ |

**Vì sao `LINK_REQUIRED` không tự liên kết.** Nếu chỉ cần "email trùng" là được gắn vào tài khoản có sẵn, ai tạo
được một tài khoản bên ngoài mang email của người khác sẽ chiếm được tài khoản đó. Vì vậy người dùng phải đăng nhập
bằng cách cũ trước rồi mới liên kết. Một giả định quan trọng: procedure TIN rằng `provider_user_id` và
`provider_email` đã được nơi gọi xác thực với Google/Facebook; hàm này không tự kiểm tra token nào cả.

### Dòng 987–1021 — Liên kết và hủy liên kết tài khoản ngoài

```python
    def link_external_account(self, user_id, provider, provider_user_id, provider_email=None):    # ◄ gắn thêm một cách đăng nhập cho tài khoản đã có
        """
        Liên kết tài khoản bên ngoài với người dùng hiện tại.
        - user_id: ID của người dùng hiện tại.
        - provider: tên nhà cung cấp (ví dụ: 'google', 'facebook').
        - provider_user_id: ID của người dùng từ nhà cung cấp.
        - provider_email: email từ nhà cung cấp (tùy chọn).
        """
        # Chuẩn hóa provider và provider_user_id, nếu không hợp lệ thì raise ValueError.
        provider, provider_user_id = self._provider(provider, provider_user_id)
        # gọi stored procedure 'usp_User_LinkExternal' với các tham số đã chuẩn hóa. Nếu có lỗi, trả về kết quả lỗi.
        return self._call('link', _text(_user_id(user_id), 'UserId', 16), provider,
                          provider_user_id, _optional(provider_email, 'ProviderEmail', 320))

    def link_google_account(self, user_email, google_id, google_email=None):    # ◄ lối tắt: biết email tài khoản, muốn gắn Google
        """
        Liên kết tài khoản Google với người dùng hiện tại.
        - user_email: email của người dùng hiện tại.
        - google_id: ID của người dùng Google.
        - google_email: email của người dùng Google (tùy chọn).
        """
        # Lấy thông tin người dùng từ email. Nếu không thành công, trả về kết quả lỗi.
        result = self.get_user(user_email)    # ◄ đổi email thành UserId (lời gọi CSDL thứ nhất)
        # ◄ tìm thấy thì liên kết (lời gọi thứ hai); không thì trả nguyên dict lỗi
        return self.link_external_account(result['user']['UserId'], 'google', google_id, google_email) if result['success'] else result

    def unlink_external_account(self, user_id, provider, provider_user_id):    # ◄ gỡ một cách đăng nhập ngoài
        """
        Hủy liên kết tài khoản bên ngoài khỏi người dùng hiện tại.
        - user_id: ID của người dùng hiện tại.
        - provider: tên nhà cung cấp (ví dụ: 'google', 'facebook').
        - provider_user_id: ID của người dùng từ nhà cung cấp.
        """
        # Chuẩn hóa provider và provider_user_id, nếu không hợp lệ thì raise ValueError.
        provider, provider_user_id = self._provider(provider, provider_user_id)
        # ◄ gọi usp_User_UnlinkExternal; kết quả cũng nằm ở cột result_code
        return self._call('unlink', _text(_user_id(user_id), 'UserId', 16), provider, provider_user_id)
```

Cũng như đăng nhập ngoài, hai procedure này báo kết quả nghiệp vụ qua cột `result_code` của dòng đầu tiên, còn
`success=True` chỉ nói rằng SQL chạy xong:

- `usp_User_LinkExternal`: `LINKED` (đã liên kết, `AuthVersion` tăng 1), `ALREADY_LINKED`, `EXTERNAL_ACCOUNT_IN_USE`
  (danh tính ngoài này đang thuộc tài khoản khác), `PROVIDER_ALREADY_LINKED` (tài khoản đã gắn một danh tính khác
  cùng nhà cung cấp), `USER_NOT_FOUND`, `USER_INACTIVE`.
- `usp_User_UnlinkExternal`: `UNLINKED` (`AuthVersion` tăng 1), `NOT_LINKED`, `LAST_LOGIN_METHOD` (không cho gỡ cách
  đăng nhập cuối cùng khi tài khoản không có mật khẩu), `USER_NOT_FOUND`, `USER_INACTIVE`.

Nơi gọi phải đọc `result['data'][0][0]`; trang quản lý tài khoản (`src/gui/home_window.py`) làm đúng như vậy khi gọi
`link_google_account()`. `unlink_external_account()` chưa có nơi gọi; procedure của nó `THROW 51118` khi số
dòng bị xóa hoặc cập nhật khác dự kiến (dữ liệu vừa bị sửa ở nơi khác), và `ERRORS` đổi số này thành `UNEXPECTED_ROWS`
với câu mời tải lại rồi thử lại.

### Dòng 1023–1057 — `_lock_user()`: xin khóa ứng dụng rồi khóa dòng tài khoản

```python
    # SQL phụ dùng cùng tên application lock với bộ SP để tránh thứ tự khóa ngược.
    def _lock_user(self, cursor, email=None, user_id=None):    # ◄ chỉ gọi BÊN TRONG `with self._transaction() as cursor:`
        """
        Khóa người dùng để tránh race condition khi cập nhật thông tin.
        - cursor: con trỏ cơ sở dữ liệu đang mở.
        - email: email của người dùng (tùy chọn).
        - user_id: ID của người dùng (tùy chọn).
        """
        # Chuẩn hóa email và user_id, nếu cả hai đều không hợp lệ thì raise ValueError.
        uid, address = _who(user_id, email)

        # Sử dụng sp_getapplock để khóa tài nguyên 'UserManagement.Write' với chế độ Exclusive và LockOwner là Transaction.
        # Nếu không lấy được khóa trong 10 giây, sẽ ném lỗi 51103 với thông báo 'Busy'.
        # ◄ lớp khóa 1: khóa ứng dụng. Chuỗi SQL dưới đây là hằng, không có giá trị nào của người dùng
        cursor.execute("""DECLARE @rc INT;
            EXEC @rc=sys.sp_getapplock @Resource=N'UserManagement.Write',    -- ◄ khóa "theo tên", cùng tên với mọi procedure ghi tài khoản
                @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;    -- ◄ độc quyền; tự nhả khi giao dịch kết thúc; chờ tối đa 10.000 ms
            IF @rc<0 THROW 51103,N'Busy',1;""")    # ◄ mã trả về âm = hết giờ chờ/bị hủy/deadlock -> báo 51103 (BUSY)

        # Sau khi lấy được khóa, truy vấn thông tin người dùng với UPDLOCK và HOLDLOCK để tránh race condition
        self._read_sets(cursor)    # ◄ đọc hết phản hồi của lô lệnh trên: nếu có THROW thì ngoại lệ bật ra tại đây, không bị sót
        query = 'SELECT UserId,Email,IsActivate,AuthVersion FROM dbo.Users WITH(UPDLOCK,HOLDLOCK) '    # ◄ lớp khóa 2: khóa dòng

        # Nếu user_id được cung cấp, truy vấn theo UserId. Nếu không, truy vấn theo email (sau khi chuẩn hóa và loại bỏ khoảng trắng).
        if uid:
            cursor.execute(query + 'WHERE UserId=?', (uid,))    # ◄ ghép hai chuỗi HẰNG; giá trị vẫn đi qua dấu ?
        else:
            # ◄ so email theo đúng cách các procedure so: bỏ khoảng trắng, không phân biệt hoa thường
            cursor.execute(query + 'WHERE LOWER(LTRIM(RTRIM(Email)))=? COLLATE Latin1_General_100_CI_AS', (address,))

        # Đọc kết quả từ con trỏ và kiểm tra xem có đúng một bản ghi hay không. Nếu không, ném lỗi DatabaseError.
        sets = self._read_sets(cursor)
        rows = sets[0]['records'] if sets else []
        if len(rows) != 1:    # ◄ 0 dòng (không có tài khoản) hoặc nhiều hơn 1 (dữ liệu trùng email)
            raise DatabaseError('Không tìm được một tài khoản duy nhất')

        return rows[0]    # ◄ dict {'UserId','Email','IsActivate','AuthVersion'} của dòng ĐANG BỊ KHÓA
```

**Hai lớp khóa, theo đúng một thứ tự.**
1. *Khóa ứng dụng* (`sp_getapplock`) không khóa dữ liệu nào; nó giống một "thẻ phát biểu" mang tên
   `UserManagement.Write`. Mọi stored procedure ghi tài khoản và hàm này đều xin cùng một thẻ ở chế độ độc quyền,
   nên trên toàn hệ thống (mọi máy trạm) chỉ một thao tác ghi tài khoản chạy tại một thời điểm.
   `@LockOwner=N'Transaction'` gắn thẻ vào giao dịch: COMMIT hay ROLLBACK là thẻ tự được trả, kể cả khi phần mềm
   bị tắt đột ngột (kết nối đứt thì SQL Server tự ROLLBACK).
2. *Khóa dòng*: `UPDLOCK` đặt khóa cập nhật lên dòng `Users` vừa đọc, giao dịch khác không sửa được nó; `HOLDLOCK`
   giữ khóa tới hết giao dịch (bình thường khóa đọc được nhả ngay sau câu `SELECT`) và chặn cả việc chèn dòng mới
   trùng điều kiện. Nhờ đó các giá trị `IsActivate`, `AuthVersion` mà hàm trả về chắc chắn còn đúng cho tới khi giao
   dịch kết thúc: kiểm tra xong rồi mới ghi, không ai chen vào giữa.

Vì mọi nơi đều xin khóa ứng dụng TRƯỚC rồi mới khóa dòng, không thể xảy ra cảnh hai giao dịch giữ chéo khóa của
nhau (deadlock). Đó là ý của chú thích ở dòng 1023.

**Lưu ý.**
- Khi không tìm thấy tài khoản, hàm ném `DatabaseError`; các hàm gọi nó vì thế trả mã chung `DATABASE_ERROR` chứ
  không phải `NOT_FOUND`.
- Thời gian chờ khóa là 10 giây, còn hạn mỗi câu lệnh (`query_timeout`) mặc định 15 giây. Nếu cấu hình
  `query_timeout` từ 10 giây trở xuống, câu lệnh bị trình điều khiển cắt trước khi kịp `THROW 51103`, và người dùng
  thấy `DATABASE_ERROR` thay vì `BUSY`.
- Tìm theo email dùng điều kiện bọc cột trong hàm (`LOWER(LTRIM(RTRIM(Email)))`) nên SQL Server phải quét cả bảng
  `Users`; truyền `user_id` thì tìm thẳng theo khóa chính.

### Dòng 1059–1093 — `change_role_user()`: đổi quyền trong một giao dịch do Python quản lý

```python
    def change_role_user(self, privilege, email=None, *, user_id=None):    # ◄ Admin đổi quyền (ví dụ 'User' -> 'Admin') cho một tài khoản
        """
        Thay đổi quyền của người dùng.
        - privilege: quyền mới.
        - email: email của người dùng (tùy chọn).
        - user_id: ID của người dùng (tùy chọn).
        """
        # Chuẩn hóa privilege, nếu không hợp lệ thì raise ValueError.
        privilege = _text(privilege, 'Quyền', 50)    # ◄ là chuỗi 1–50 ký tự, đã bỏ khoảng trắng hai đầu
        # Chỉ nhận quyền có trong LIST_PERMISSION (utils/constants.py). Cột Privilege không có ràng buộc CHECK,
        # nên một quyền gõ sai (ví dụ "admin") sẽ làm tài khoản đó không mở được trang nào.
        if privilege not in LIST_PERMISSION:    # ◄ so đúng từng chữ, phân biệt hoa/thường: "admin" khác "Admin"
            raise ValueError(f"Quyền không hợp lệ, chỉ nhận: {', '.join(LIST_PERMISSION)}")    # ◄ ném ValueError như mọi lỗi dữ liệu đầu vào khác của tệp này
        try:
            # Sử dụng transaction để đảm bảo tính nhất quán khi thay đổi quyền của người dùng.
            with self._transaction() as cursor:    # ◄ mở giao dịch; rời khối là COMMIT, có ngoại lệ thì ROLLBACK
                # Khóa người dùng để tránh race condition. Vì nó có thể gặp trường hợp race condition như:
                # 1. Hai admin cùng thay đổi quyền của một user
                # 2. Một admin thay đổi quyền của user trong khi user đang đăng nhập và tạo session mới.
                user = self._lock_user(cursor, email, user_id)    # ◄ khóa ứng dụng + khóa dòng Users: từ đây không ai sửa được tài khoản này

                # Cập nhật quyền của người dùng trong bảng Users, đồng thời tăng AuthVersion lên 1 để invalid các session cũ.
                cursor.execute("""
                    UPDATE dbo.Users
                    SET
                        Privilege=?,    -- ◄ quyền mới đi qua tham số, không ghép vào chuỗi
                        UpdatedAt=SYSUTCDATETIME(),
                        AuthVersion=AuthVersion+1    -- ◄ đổi "số phiên bản": mọi phiên đăng nhập và OTP đang có lập tức hết hiệu lực
                    OUTPUT    -- ◄ OUTPUT trả về chính dòng vừa sửa, khỏi phải SELECT lại
                        inserted.UserId,
                        inserted.Email,
                        inserted.Privilege,
                        inserted.AuthVersion
                    WHERE UserId=?
                    """, (privilege, user['UserId']))    # ◄ luôn sửa theo UserId của dòng ĐÃ KHÓA, dù nơi gọi truyền email
```

### Dòng 1095–1103 — `change_role_user()`: chốt giao dịch và báo kết quả

```python
                # Đọc kết quả từ con trỏ và trả về kết quả thành công với các bản ghi đã cập nhật.
                sets = self._read_sets(cursor)    # ◄ lấy dòng OUTPUT (UserId, Email, Privilege, AuthVersion mới) khi kết nối còn mở

            # Khi ra khỏi hàm with thì khóa sẽ được release, và transaction sẽ commit nếu không có lỗi.
            return self._success(sets)    # ◄ dòng này nằm NGOÀI khối with: COMMIT xong rồi mới báo thành công

        except Exception as exc: # pylint: disable=broad-except    # ◄ lỗi SQL, BUSY, hết lượt, không thấy tài khoản... (đã ROLLBACK)
            logger.error('Lỗi khi thay đổi quyền người dùng: %s', str(exc))
            return self._failure(exc)
```

**Vì sao đổi quyền phải tăng `AuthVersion`.** Phần mềm đang chạy giữ quyền của người dùng trong bộ nhớ từ lúc đăng
nhập. Nếu hạ một Admin xuống User mà phiên cũ vẫn dùng được, người đó giữ quyền Admin cho tới khi tự đăng xuất.
Tăng `AuthVersion` làm mọi phiên cũ trượt điều kiện `s.AuthVersion=u.AuthVersion` ở lần kiểm tra kế tiếp, buộc đăng
nhập lại và nhận quyền mới. Lệnh đọc (khóa) và lệnh ghi nằm trong CÙNG một giao dịch, nên hai Admin bấm cùng lúc sẽ
lần lượt được xử lý, mỗi người tăng phiên bản một lần, không ai ghi đè mất của ai.

**Lưu ý.** Bảng `Users` không có ràng buộc CHECK cho cột `Privilege`, và hàm này cũng không kiểm tra danh sách quyền
hay việc "còn ít nhất một Admin"; giao diện gọi nó (`src/gui/home_window.py`) phải bảo đảm chỉ truyền giá trị hợp
lệ. Khi không tìm thấy tài khoản, kết quả là `DATABASE_ERROR` (do `_lock_user()` ném `DatabaseError`).

### Dòng 1105–1137 — `create_session_by_email()`: sinh token, kiểm tra lại dưới khóa

```python
    # ◄ cấp một phiên đăng nhập (cho tính năng "ghi nhớ đăng nhập"); chỉ gọi SAU khi người dùng đã xác thực xong
    def create_session_by_email(self, email, days=30, device_info=None, *, expected_auth_version=None, user_id=None):
        """
        Tạo phiên đăng nhập mới cho người dùng đã xác thực.
        - email: email của người dùng.
        - days: số ngày phiên đăng nhập có hiệu lực (mặc định 30).
        - device_info: thông tin thiết bị (tùy chọn).
        - expected_auth_version: phiên bản xác thực mong muốn.
        - user_id: ID của người dùng (tùy chọn).
        """
        # Xác thực các tham số: email không được rỗng, expected_auth_version là số nguyên dương, days là số nguyên dương, device_info là chuỗi tùy chọn.
        if not email:
            return self._failure(ValueError('Email là bắt buộc.'))    # ◄ trả dict DATABASE_ERROR; nhánh này KHÔNG có khóa 'token'
        version = _positive(expected_auth_version, 'AuthVersion đã xác thực', 2147483647)    # ◄ bắt buộc: AuthVersion đọc được lúc xác thực
        days = _positive(days, 'Thời gian ghi nhớ', 30)    # ◄ phiên sống tối đa 30 ngày
        device_info = _optional(device_info, 'Thiết bị', 256)    # ◄ ghi chú tên thiết bị, vừa cột DeviceInfo NVARCHAR(256)

        # Có mô tả thiết bị thì để máy chủ CSDL nối thêm địa chỉ IP của kết nối; không có thì cột là NULL.
        # Chỉ ghép một trong hai đoạn SQL cố định; giá trị vẫn truyền qua tham số "?".
        device_sql = _DEVICE_INFO_WITH_ADDRESS if device_info else '?'    # ◄ hằng số ở dòng 229, hoặc một dấu `?` trần

        # Tạo token ngẫu nhiên để sử dụng làm khóa phiên đăng nhập. Token này sẽ được hash trước khi lưu vào cơ sở dữ liệu.
        token = secrets.token_urlsafe(32)    # ◄ 32 byte ngẫu nhiên an toàn mật mã (256 bit), viết thành chuỗi 43 ký tự
        try:
            # Sử dụng transaction để đảm bảo tính nhất quán khi tạo phiên đăng nhập mới.
            with self._transaction() as cursor:
                # Khóa người dùng để tránh race condition.
                user = self._lock_user(cursor, email, user_id)    # ◄ đọc IsActivate, AuthVersion HIỆN TẠI và giữ khóa tới hết giao dịch

                # Kiểm tra xem người dùng có được kích hoạt và phiên bản xác thực có khớp với expected_auth_version hay không. Nếu không, trả về lỗi AUTH_CHANGED.
                if not user['IsActivate'] or user['AuthVersion'] != version:    # ◄ tài khoản vừa bị khóa, hoặc vừa đổi mật khẩu/quyền sau lúc xác thực
                    result = _error('AUTH_CHANGED', 'Tài khoản/phiên bản xác thực đã thay đổi.')
                    result['token'] = None    # ◄ luôn có khóa 'token' để nơi gọi đọc không lỗi
                    return result    # ◄ `return` giữa khối with: giao dịch (chưa ghi gì) vẫn được đóng và kết nối vẫn được trả
```

### Dòng 1139–1166 — `create_session_by_email()`: lưu mã băm của token, trả token gốc đúng một lần

```python
                # Chèn một bản ghi mới vào bảng AuthSessions với thông tin người dùng, token hash, thời gian hết hạn và thông tin thiết bị.
                cursor.execute(f"""    -- ◄ chuỗi f chỉ để chèn `device_sql` (một trong hai đoạn SQL cố định), không chèn giá trị nào
                    INSERT dbo.AuthSessions
                        (UserId, UserEmail, AuthVersion,TokenHash,ExpiresAt,DeviceInfo)
                    OUTPUT    -- ◄ trả về mã phiên (cột IDENTITY tự tăng) và hạn dùng vừa tính
                        inserted.SessionId,
                        inserted.ExpiresAt
                    VALUES
                        (?,?,?,?,DATEADD(DAY,?,SYSUTCDATETIME()),{device_sql})    -- ◄ hạn = giờ UTC của MÁY CHỦ SQL + số ngày; không dùng đồng hồ máy trạm
                    """, (user['UserId'], email, version, _token_hash(token), days, device_info))    # ◄ xuống CSDL chỉ có MÃ BĂM của token

                # Đọc kết quả từ con trỏ và lấy bản ghi vừa chèn vào. Nếu không có bản ghi nào, ném lỗi DatabaseError.
                sets = self._read_sets(cursor)
                row = sets[0]['records'][0]    # ◄ dict {'SessionId': ..., 'ExpiresAt': ...} của phiên vừa tạo

                if not row:
                    raise DatabaseError('Không tạo được phiên đăng nhập mới.')

            # Với transaction đã commit, trả về kết quả thành công với token, session_id và thời gian hết hạn của phiên đăng nhập mới.
            result = self._success(sets, 'Đã tạo phiên.')
            # ◄ token GỐC chỉ xuất hiện ở đây, đúng một lần; expires_at là chuỗi ISO có múi giờ, ví dụ '2027-01-24T10:00:00.123456+00:00'
            result.update(token=token, session_id=row['SessionId'], expires_at=_utc(row['ExpiresAt']).isoformat())
            return result

        except Exception as exc: # pylint: disable=broad-except
            logger.error('Lỗi khi tạo phiên đăng nhập: %s', str(exc))
            result = self._failure(exc)
            result['token'] = None    # ◄ thất bại thì không có token
            return result
```

**Vòng đời của token.** Token sinh ra ở Python, được trả cho nơi gọi đúng một lần (`result['token']`) để cất vào kho
phiên trên máy người dùng; CSDL chỉ giữ SHA-256 của nó trong cột `TokenHash` (có ràng buộc duy nhất). Người đọc
được bảng `AuthSessions` không dựng lại được token; muốn "đăng nhập lại" thì phải có token gốc. Dòng phiên còn ghi
`AuthVersion` tại thời điểm xác thực: đó là con số mà `get_user_by_session()` so lại mỗi lần dùng.

**Vì sao kiểm tra lại dưới khóa.** Giữa lúc so mật khẩu và lúc cấp phiên có một khoảng hở. Nếu trong khoảng đó Admin
khóa tài khoản hoặc người dùng đổi mật khẩu ở máy khác, `AuthVersion` đã tăng; phép so ở dòng 1134 (thực hiện khi
đang giữ khóa nên không ai chen vào được) từ chối cấp phiên bằng mã `AUTH_CHANGED`.

**Chi tiết nên biết.**
- `expected_auth_version`, `days` sai kiểu làm hàm NÉM `ValueError` (hai dòng 1117–1118 nằm ngoài `try`).
- Nhánh thiếu email (dòng 1116) trả dict lỗi không có khóa `token`; nơi gọi nên dùng `result.get('token')`.
- Cột `UserEmail` nhận đúng chuỗi `email` nơi gọi truyền vào, không phải email đã chuẩn hóa trong bảng `Users`.
- Hai dòng 1154–1155 thực tế không chạy tới: nếu lệnh chèn không trả dòng nào thì dòng 1152 đã ném `IndexError`
  (và cũng rơi vào `except`).
- Không giới hạn số phiên của một người; phiên cũ được dọn bởi `cleanup_expired_sessions()`.

### Dòng 1168–1194 — `get_user_by_session()`: năm điều kiện để một phiên còn hợp lệ

```python
    def get_user_by_session(self, session_token):    # ◄ "token này có còn là một phiên hợp lệ không, và là của ai?"
        """
        Lấy thông tin người dùng từ token phiên đăng nhập.
        - session_token: token phiên đăng nhập.
        """
        # Lấy thông tin người dùng từ token phiên đăng nhập bằng cách truy vấn bảng AuthSessions và Users. Nếu không tìm thấy bản ghi nào, trả về lỗi INVALID_SESSION.
        result = self._execute_query("""
            SELECT
                u.UserName,
                u.Email,
                u.IsActivate,
                u.Privilege,    -- ◄ quyền đọc TRỰC TIẾP từ bảng Users tại lúc kiểm tra, không phải bản sao lưu trong phiên
                u.Status,
                s.ExpiresAt,
                u.UserId,
                u.AuthVersion,
                s.SessionId
            FROM dbo.AuthSessions s
            JOIN dbo.Users u
            ON u.UserId=s.UserId
            WHERE
                s.TokenHash=?    -- ◄ (1) đúng mã băm của token; cột có chỉ mục duy nhất nên tìm rất nhanh
                AND s.RevokedAt IS NULL    -- ◄ (2) chưa bị thu hồi (chưa đăng xuất)
                AND s.ExpiresAt>SYSUTCDATETIME()    -- ◄ (3) chưa hết hạn, theo đồng hồ máy chủ SQL
                AND u.IsActivate=1    -- ◄ (4) tài khoản còn hoạt động
                AND s.AuthVersion=u.AuthVersion    -- ◄ (5) từ lúc cấp phiên, thông tin bảo mật của tài khoản chưa hề đổi
            """, (_token_hash(session_token),), transactional=False)    # ◄ băm token ở Python rồi mới gửi; chỉ đọc nên không cần giao dịch
```

### Dòng 1196–1208 — `get_user_by_session()`: chuẩn hóa kết quả

```python
        if result['success']:
            if not result['records']:    # ◄ không dòng nào qua đủ năm điều kiện
                return _error('INVALID_SESSION', 'Phiên không hợp lệ hoặc đã hết hạn.')    # ◄ một câu chung, không nói rõ lý do

            # Đồng bộ timezone trong records/data/result_sets, không tạo Status giả bằng 1.
            for row in result['records']:
                row['ExpiresAt'] = _utc(row['ExpiresAt'])    # ◄ gắn nhãn UTC cho hạn dùng (CSDL trả datetime không múi giờ)

            # Chuẩn hóa dữ liệu trả về: chỉ giữ các cột cần thiết và thêm thông tin người dùng từ bản ghi.
            result['data'] = [tuple(r[c] for c in result['columns']) for r in result['records']]    # ◄ dựng lại dạng tuple từ records đã sửa giờ
            result['result_sets'][0]['data'] = result['data']    # ◄ giữ cho result_sets khớp với data
            result['user'] = result['records'][0]    # ◄ khóa tiện dùng: dict của người dùng ứng với phiên
        return result    # ◄ lỗi CSDL thì trả nguyên dict lỗi, mã khác với INVALID_SESSION
```

**Đây là chốt kiểm tra `AuthVersion` quan trọng nhất của hệ thống.** Một phiên bị coi là chết khi BẤT KỲ điều nào
xảy ra: người dùng đăng xuất (điều kiện 2), quá hạn (3), Admin khóa tài khoản (4), hoặc tài khoản đổi mật khẩu, đổi
quyền, đổi email, thêm/bỏ liên kết, bị "thu hồi mọi phiên" (5). Không cần tìm và xóa từng phiên khi có thay đổi: chỉ
một phép `AuthVersion+1` trên dòng `Users` là đủ vô hiệu hóa tất cả, kể cả phiên trên máy đang tắt.

**Nơi gọi cần phân biệt hai loại thất bại.** `code == 'INVALID_SESSION'` nghĩa là "chắc chắn phiên không dùng được,
hãy xóa token đã lưu"; các mã khác (`DATABASE_ERROR`, `CAPACITY_TIMEOUT`...) nghĩa là "chưa kiểm tra được, đừng xóa
vội". Cả hai đều có `success=False`. Ngoài ra `_token_hash()` NÉM `ValueError` nếu token rỗng hoặc không phải chuỗi.
Bộ năm điều kiện này được viết lại nguyên văn trong `docs/database/41_proc_chatbot_resolve_session.sql` (máy chủ
chatbot dùng) nên khi sửa phải sửa cả hai nơi.

### Dòng 1210–1240 — `revoke_session()` và `revoke_all_sessions_by_email()`

```python
    def revoke_session(self, session_token):    # ◄ đăng xuất: vô hiệu hóa đúng MỘT phiên
        """
        Thu hồi phiên đăng nhập hiện tại bằng token.
        - session_token: token phiên đăng nhập.
        """
        if not session_token:    # ◄ không có token (đăng nhập không "ghi nhớ") thì không có gì để thu hồi
            return self._success(message='Không có phiên cần thu hồi.')
        return self._execute_query("""UPDATE dbo.AuthSessions SET RevokedAt=SYSUTCDATETIME()
            WHERE TokenHash=? AND RevokedAt IS NULL""", (_token_hash(session_token),))    # ◄ chỉ ghi thời điểm thu hồi, không xóa dòng

    def revoke_all_sessions_by_email(self, email):    # ◄ "đăng xuất khỏi mọi thiết bị" cho một tài khoản
        """
        Thu hồi tất cả phiên đăng nhập của người dùng bằng email.
        - email: email của người dùng.
        """
        try:
            with self._transaction() as cursor:
                user = self._lock_user(cursor, email)
                # Cùng lock với create_session: phiên tạo trước bị thu hồi, phiên tạo sau chỉ hợp lệ khi dùng AuthVersion mới từ lần xác thực mới.
                # Cập nhật AuthVersion của người dùng để tất cả phiên đăng nhập cũ bị vô hiệu hóa.
                # ◄ bước 1: tăng AuthVersion -> mọi phiên cũ trượt điều kiện (5) của get_user_by_session()
                cursor.execute('UPDATE dbo.Users SET AuthVersion=AuthVersion+1,UpdatedAt=SYSUTCDATETIME() WHERE UserId=?', (user['UserId'],))
                self._read_sets(cursor)

                # Thu hồi tất cả phiên đăng nhập chưa bị thu hồi của người dùng.
                # ◄ bước 2: ghi RevokedAt cho từng phiên còn sống, để dữ liệu phản ánh đúng và việc dọn dẹp sau này tính được ngày
                cursor.execute('UPDATE dbo.AuthSessions SET RevokedAt=SYSUTCDATETIME() WHERE UserId=? AND RevokedAt IS NULL', (user['UserId'],))
                sets = self._read_sets(cursor)
            return self._success(sets)    # ◄ hai lệnh UPDATE không có OUTPUT nên data rỗng; thành công = cả hai đã COMMIT

        except Exception as exc: # pylint: disable=broad-except
            logger.error('Lỗi khi thu hồi tất cả phiên đăng nhập: %s', str(exc))
            return self._failure(exc)
```

`revoke_session()` không xin khóa ứng dụng vì nó chỉ đụng một dòng `AuthSessions` bằng một câu lệnh đơn (tự nó đã
trọn vẹn). Gọi lại nhiều lần cũng không sao; kết quả không cho biết có dòng nào thật sự bị thu hồi hay không.
`src/services/auth_adapter.py` gọi hàm này khi người dùng đăng xuất.

`revoke_all_sessions_by_email()` làm hai việc trong MỘT giao dịch, hoặc cả hai cùng thành công hoặc không việc nào
xảy ra. Vì nó dùng chung khóa với `create_session_by_email()`, một phiên đang được cấp cùng lúc chỉ có hai khả
năng: được chèn trước (thì bị thu hồi ở bước 2), hoặc chèn sau (thì bị từ chối vì mang `AuthVersion` cũ). Tác dụng
phụ của việc tăng `AuthVersion`: mã OTP đang chờ của người đó cũng hết hiệu lực. Trang quản lý tài khoản
(`src/gui/home_window.py`) gọi hàm này cho chức năng thu hồi mọi phiên đăng nhập.

### Dòng 1242–1267 — `revoke_session_by_id()`: thu hồi một phiên theo mã phiên

```python
    def revoke_session_by_id(self, session_id, email):    # ◄ thu hồi một phiên chọn từ danh sách "thiết bị đang đăng nhập"
        """
        Thu hồi một phiên đăng nhập cụ thể bằng session_id và email của người dùng.
        - session_id: ID của phiên đăng nhập.
        - email: email của người dùng.
        """
        # Chuyển session_id sang số nguyên dương, nếu không hợp lệ thì raise ValueError.
        session_id = _positive(session_id, 'SessionId')    # ◄ chỉ KIỂM TRA, không chuyển đổi: truyền chuỗi '5' sẽ bị ném ValueError
        try:
            with self._transaction() as cursor:
                user = self._lock_user(cursor, email)
                cursor.execute("""
                    UPDATE dbo.AuthSessions
                    SET RevokedAt=SYSUTCDATETIME()
                    WHERE
                    SessionId=?
                    AND UserId=?    -- ◄ điều kiện kép: chỉ thu hồi được phiên của CHÍNH tài khoản này, đoán mã phiên của người khác là vô ích
                    AND RevokedAt IS NULL
                """, (session_id, user['UserId']))
                sets = self._read_sets(cursor)

            return self._success(sets)

        except Exception as exc: # pylint: disable=broad-except
            logger.error('Lỗi khi thu hồi phiên đăng nhập: %s', str(exc))
            return self._failure(exc)
```

Mã phiên (`SessionId`) là số tự tăng nên dễ đoán; điều kiện `UserId=?` bảo đảm biết mã phiên của người khác cũng
không thu hồi được phiên đó. Nơi gọi là nút "Đăng xuất thiết bị đã chọn" ở trang chủ (`src/gui/home_sessions.py`).
Hàm chỉ đặt `RevokedAt`, không tăng `AuthVersion`, nên các phiên khác của cùng tài khoản không bị ảnh hưởng.

### Dòng 1269–1297 — `list_sessions_by_email()`: liệt kê các phiên còn sống

```python
    def list_sessions_by_email(self, email, limit=100):    # ◄ danh sách các phiên đang dùng được của một tài khoản
        """
        Liệt kê các phiên đăng nhập của người dùng theo email.
        - email: email của người dùng.
        - limit: số lượng phiên đăng nhập cần lấy.
        """
        limit = _positive(limit, 'limit', 500)
        profile = self.get_user(email)    # ◄ đổi email thành UserId (lời gọi CSDL thứ nhất)
        if not profile['success']:
            return profile

        # Chạy truy vấn để lấy các phiên đăng nhập chưa bị thu hồi và chưa hết hạn của người dùng, sắp xếp theo SessionId giảm dần và giới hạn số lượng bản ghi trả về.
        return self._execute_query("""
            SELECT TOP (?)    -- ◄ số dòng tối đa cũng là tham số; khi dùng tham số, cú pháp bắt buộc có ngoặc: TOP (?)
                s.SessionId,
                s.DeviceInfo,
                s.CreatedAt,
                s.ExpiresAt    -- ◄ danh sách cột KHÔNG có TokenHash
            FROM dbo.AuthSessions s
            JOIN dbo.Users u
            ON u.UserId=s.UserId
            WHERE
                s.UserId=?
                AND s.RevokedAt IS NULL
                AND s.ExpiresAt>SYSUTCDATETIME()
                AND u.IsActivate=1
                AND s.AuthVersion=u.AuthVersion    -- ◄ cùng bộ điều kiện "phiên còn sống" với get_user_by_session()
                ORDER BY s.SessionId DESC    -- ◄ phiên mới nhất lên đầu
                """,(limit, profile['user']['UserId']), transactional=False)
```

Hai cột thời gian trong kết quả là giờ UTC nhưng KHÔNG mang nhãn múi giờ (hàm này không gọi `_utc()`); nơi hiển thị
phải tự đổi. Hàm chưa có nơi gọi trong ứng dụng; trang chủ dùng `list_login_sessions()` (dòng 1395), là hàm trả thêm
thiết bị, trạng thái và phiên đã kết thúc.

### Dòng 1299–1318 — Bảng ghi nhịp hoạt động có thể chưa tồn tại: `_activity_usable()`, `_note_activity_result()`

```python
    # Thời điểm (time.monotonic) sớm nhất được thử lại bảng dbo.AuthSessionActivity sau một lần thất bại.
    # 0.0 = chưa thất bại lần nào. Xem _ACTIVITY_RETRY_SECONDS.
    _activity_retry_at = 0.0                                    # ◄ thuộc tính của LỚP: đối tượng nào chưa gán riêng thì đọc giá trị 0.0 này

    def _activity_usable(self):
        """Có nên dùng bảng dbo.AuthSessionActivity ở lần gọi này không (xem _activity_retry_at)."""
        return time.monotonic() >= self._activity_retry_at      # ◄ `time.monotonic()`: đồng hồ chỉ tăng, không đổi khi người dùng chỉnh giờ máy

    def _note_activity_result(self, result):
        """
        Ghi nhớ kết quả của một câu lệnh có dùng bảng dbo.AuthSessionActivity.
        Trả True nếu câu lệnh thất bại VÌ bảng chưa dùng được (chưa tạo hoặc chưa cấp quyền).
        """
        if result['success'] or result['code'] not in _ACTIVITY_UNAVAILABLE_CODES:  # ◄ thành công, hoặc thất bại vì lý do khác (mất mạng, quá giờ): không phải chuyện của bảng này
            return False
        if self._activity_retry_at == 0.0:                      # ◄ chỉ ghi cảnh báo ở lần đầu phát hiện
            logger.warning('CSDL chưa dùng được bảng dbo.AuthSessionActivity (chạy '
                           'docs/database/07_table_auth_session_activity.sql): tạm bỏ qua lần hoạt động cuối của phiên')
        self._activity_retry_at = time.monotonic() + _ACTIVITY_RETRY_SECONDS  # ◄ gán vào ĐỐI TƯỢNG: từ giờ tới mốc này, mọi hàm bỏ qua bảng ghi nhịp
        return True
```

Bảng `AuthSessionActivity` là phần thêm sau, và quy tắc của dự án là không sửa bảng có sẵn. Một CSDL đã cài từ trước sẽ chưa có bảng này cho tới khi quản trị viên chạy script 07. Nếu cứ 30 giây mỗi máy lại thử ghi vào một bảng không tồn tại, mỗi lần thất bại ghi ba dòng lỗi vào nhật ký. Hai hàm này làm một "cầu chì": lần đầu gặp lỗi 208 hoặc 229 thì ghi một dòng cảnh báo và nghỉ 10 phút; sau 10 phút thử lại một lần. Quản trị viên chạy script xong thì tính năng tự bật ở lần thử kế tiếp, không cần mở lại phần mềm.

`_activity_retry_at` khai báo ở thân lớp chứ không trong `__init__()`. Nhờ vậy đối tượng tạo bằng `MyDatabase.__new__()` trong kiểm thử (không chạy `__init__()`) vẫn đọc được giá trị mặc định.

### Dòng 1320–1356 — `check_session()`: phiên này còn dùng được không

```python
    def check_session(self, session_token):                     # ◄ `SessionWatcher` gọi hàm này 5 giây một lần trên luồng nền
        """
        Hỏi CSDL: phiên đăng nhập này còn dùng được không. Phần mềm đang mở gọi hàm này định kỳ
        (services/session_watcher.py) để tự đăng xuất ngay khi phiên bị thu hồi từ máy khác.
        - session_token: token phiên đăng nhập.

        Kết quả thành công có thêm khóa 'state':
          ACTIVE  - còn hiệu lực
          LOCKED  - tài khoản đã bị khóa
          REVOKED - phiên đã bị thu hồi (đăng xuất từ xa)
          CHANGED - mật khẩu / quyền / liên kết đăng nhập đã đổi (AuthVersion của phiên không còn khớp tài khoản)
          EXPIRED - phiên hết hạn
          MISSING - không còn dòng phiên (tài khoản bị xóa, hoặc phiên cũ đã bị dọn)
        success=False nghĩa là KHÔNG HỎI ĐƯỢC (mất mạng, máy chủ bận): nơi gọi không được coi đó là
        "phiên hết hiệu lực".
        """
        result = self._execute_query("""                        # ◄ câu lệnh chỉ đọc
            SELECT
                s.SessionId,
                CASE
                    WHEN u.IsActivate <> 1 THEN 'LOCKED'        # ◄ xét trước tiên: người dùng cần biết tài khoản bị khóa hơn là biết phiên bị thu hồi
                    WHEN s.RevokedAt IS NOT NULL THEN 'REVOKED'  # ◄ quản trị viên đã thu hồi phiên này
                    WHEN s.AuthVersion <> u.AuthVersion THEN 'CHANGED'  # ◄ đổi mật khẩu, đổi quyền, liên kết Google, "đăng xuất mọi thiết bị" đều tăng `AuthVersion` của tài khoản
                    WHEN s.ExpiresAt <= SYSUTCDATETIME() THEN 'EXPIRED'  # ◄ so với đồng hồ của máy chủ SQL
                    ELSE 'ACTIVE'
                END AS State
            FROM dbo.AuthSessions s
            JOIN dbo.Users u
            ON u.UserId = s.UserId
            WHERE s.TokenHash = ?                               # ◄ tra theo mã băm; cột `TokenHash` có chỉ mục duy nhất nên câu lệnh rất nhẹ
            """, (_token_hash(session_token),), transactional=False)  # ◄ `transactional=False`: không mở giao dịch cho một câu đọc

        if result['success']:                                   # ◄ chỉ khi HỎI ĐƯỢC mới có khóa `state`
            record = result['records'][0] if result['records'] else None
            result['state'] = record['State'] if record else 'MISSING'  # ◄ không có dòng nào: tài khoản đã bị xóa (phiên bị xóa theo) hoặc phiên cũ đã bị dọn
            result['session_id'] = record['SessionId'] if record else None
        return result
```

Hàm này khác `get_user_by_session()` (dòng 1168) ở chỗ nó nói rõ LÝ DO. `get_user_by_session()` chỉ trả dòng khi phiên còn tốt; không có dòng thì nơi gọi không biết vì sao. `check_session()` luôn tìm dòng phiên rồi phân loại, để phần mềm báo đúng cho người dùng: bị đăng xuất từ xa, tài khoản bị khóa, mật khẩu hoặc quyền vừa đổi, hay phiên hết hạn.

| `success` | `state` | Ý nghĩa với nơi gọi |
|---|---|---|
| `True` | `ACTIVE` | Dùng tiếp |
| `True` | `LOCKED`, `REVOKED`, `CHANGED`, `EXPIRED`, `MISSING` | Phiên hết hiệu lực: đưa người dùng về màn hình đăng nhập |
| `False` | (không có khóa này) | Không hỏi được CSDL. KHÔNG được coi là hết hiệu lực |

Dòng thứ ba là lý do kết quả thất bại không mang khóa `state`: nơi gọi viết nhầm `result.get('state') != 'ACTIVE'` mà quên xét `success` thì vẫn không thể đọc ra một trạng thái sai. `SessionWatcher._check()` xét cả hai.

### Dòng 1358–1393 — `touch_session()`: ghi nhịp "phiên này đang mở phần mềm"

```python
    def touch_session(self, session_token):
        """
        Ghi "phiên này vừa hoạt động" vào dbo.AuthSessionActivity (thêm dòng nếu chưa có, không thì cập nhật
        LastSeenAt). Chỉ ghi cho phiên còn hiệu lực. Phần mềm đang mở gọi hàm này định kỳ.
        - session_token: token phiên đăng nhập.

        CSDL chưa có bảng (chưa chạy docs/database/07_table_auth_session_activity.sql) hoặc chưa cấp quyền:
        trả lỗi mã ACTIVITY_UNAVAILABLE và tạm thôi thử trong _ACTIVITY_RETRY_SECONDS giây.
        """
        token_hash = _token_hash(session_token)
        unavailable = _error('ACTIVITY_UNAVAILABLE', 'CSDL chưa có bảng ghi lần hoạt động của phiên.')  # ◄ dict lỗi dựng sẵn, dùng cho cả hai lối ra bên dưới
        if not self._activity_usable():
            return unavailable                                  # ◄ đang trong 10 phút nghỉ: không chạm tới CSDL

        # HOLDLOCK: hai phần mềm dùng chung một phiên (cùng token đã ghi nhớ) không cùng lúc thêm hai dòng
        result = self._execute_query("""
            MERGE dbo.AuthSessionActivity WITH (HOLDLOCK) AS a  # ◄ bảng đích; `HOLDLOCK` giữ khóa phạm vi tới hết câu lệnh
            USING (
                SELECT s.SessionId                              # ◄ nguồn: mã phiên ứng với token, CHỈ KHI phiên còn hiệu lực
                FROM dbo.AuthSessions s
                JOIN dbo.Users u
                ON u.UserId = s.UserId
                WHERE
                    s.TokenHash = ?
                    AND s.RevokedAt IS NULL
                    AND s.ExpiresAt > SYSUTCDATETIME()
                    AND u.IsActivate = 1
                    AND s.AuthVersion = u.AuthVersion
            ) AS v
            ON a.SessionId = v.SessionId                        # ◄ ghép theo mã phiên
            WHEN MATCHED THEN
                UPDATE SET LastSeenAt = SYSUTCDATETIME()        # ◄ đã có dòng: cập nhật mốc thời gian theo đồng hồ máy chủ SQL
            WHEN NOT MATCHED THEN
                INSERT (SessionId) VALUES (v.SessionId);        # ◄ chưa có dòng: thêm; `LastSeenAt` nhận giá trị mặc định `SYSUTCDATETIME()`
            """, (token_hash,))                                 # ◄ mặc định có giao dịch: câu `MERGE` được COMMIT
        return unavailable if self._note_activity_result(result) else result  # ◄ bảng chưa dùng được thì trả mã ACTIVITY_UNAVAILABLE thay cho lỗi thô của CSDL
```

`MERGE` làm "có thì cập nhật, chưa có thì thêm" trong một câu lệnh. Phần `USING` trả về không dòng nào khi token sai hoặc phiên đã chết, và khi đó `MERGE` không làm gì: một phiên đã bị thu hồi không thể tự ghi mình là "đang hoạt động".

**Vì sao cần `HOLDLOCK`.** Hai phần mềm cùng dùng một token đã ghi nhớ (hiếm, nhưng có: chép thư mục dữ liệu sang máy khác) có thể cùng lúc thấy "chưa có dòng" rồi cùng thêm, và lần thêm thứ hai vi phạm khóa chính. `HOLDLOCK` bắt câu lệnh thứ hai chờ câu thứ nhất xong.

Nhịp hoạt động nằm ở bảng riêng chứ không phải một cột mới của `AuthSessions`, vì quy tắc của dự án không cho sửa bảng có sẵn. Bảng nối với `AuthSessions` bằng khóa ngoại `ON DELETE CASCADE`, nên tác vụ dọn phiên cũ xóa luôn dòng nhịp tương ứng.

### Dòng 1395–1427 — `list_login_sessions()`: tham số và điều kiện lọc

```python
    def list_login_sessions(self, user_id=None, *, include_ended=True, limit=300, current_token=None):  # ◄ nơi gọi: bảng "Phiên đăng nhập" ở trang chủ
        """
        Liệt kê phiên đăng nhập, mới nhất trước: quản trị viên xem tài khoản nào đang đăng nhập ở máy nào
        và lịch sử đăng nhập (trang chủ, gui/home_sessions.py).
        - user_id: chỉ lấy phiên của tài khoản này; None = mọi tài khoản.
        - include_ended: True = cả phiên đã kết thúc (lịch sử); False = chỉ phiên còn hiệu lực.
        - limit: số dòng tối đa.
        - current_token: token của phiên đang dùng phần mềm này, để đánh dấu cột IsCurrent.

        Mỗi dòng: SessionId, UserId, UserName, UserEmail (email hiện tại của tài khoản), DeviceInfo,
        CreatedAt, ExpiresAt, RevokedAt, LastSeenAt, State (ACTIVE / REVOKED / EXPIRED / LOCKED / CHANGED),
        IsCurrent, NowUtc.
        NowUtc là giờ của máy chủ CSDL: dùng nó (không dùng đồng hồ máy người dùng) để tính "vừa hoạt động".
        Kết quả có thêm khóa 'activity_available': False khi CSDL chưa có bảng dbo.AuthSessionActivity
        (khi đó LastSeenAt luôn là None).

        Lịch sử chỉ dài bằng thời gian giữ phiên: tác vụ dọn phiên xóa phiên đã hết hạn / bị thu hồi quá
        30 ngày (cleanup_expired_sessions).
        """
        limit = _positive(limit, 'limit', 1000)                 # ◄ trần 1000 dòng; sai kiểu thì ném `ValueError`
        user_id = _user_id(user_id)                             # ◄ None giữ nguyên None; chuỗi lạ bị từ chối trước khi tới CSDL
        # Không có token: so với 32 byte 0, không trùng mã băm SHA-256 của token nào
        current_hash = _token_hash(current_token) if current_token else bytes(32)  # ◄ `bytes(32)`: 32 byte 0

        conditions, filters = [], []                            # ◄ `conditions`: các mảnh SQL cố định; `filters`: giá trị đi kèm, theo đúng thứ tự dấu `?`
        if user_id:
            conditions.append('s.UserId = ?')
            filters.append(user_id)
        if not include_ended:                                   # ◄ chế độ "Đang đăng nhập": cùng bộ điều kiện "phiên còn sống" với `get_user_by_session()`
            conditions.append('s.RevokedAt IS NULL AND s.ExpiresAt > SYSUTCDATETIME() '
                              'AND u.IsActivate = 1 AND s.AuthVersion = u.AuthVersion')
        # Chỉ ghép các đoạn SQL cố định ở trên; giá trị luôn đi qua tham số "?"
        where = ('WHERE ' + ' AND '.join(conditions)) if conditions else ''  # ◄ không có điều kiện nào thì không có mệnh đề WHERE
```

Mệnh đề `WHERE` được ghép bằng Python, nhưng chỉ từ hai mảnh chữ viết sẵn trong mã nguồn. `user_id` và token không bao giờ nằm trong chuỗi SQL: chúng đi qua `filters` và được gửi dưới dạng tham số. Cách viết khác là `WHERE (? IS NULL OR s.UserId = ?)`; cách đó buộc SQL Server dùng một kế hoạch chạy chung cho cả hai trường hợp và thường quét cả bảng.

`current_hash` cho phép đánh dấu phiên của chính người đang xem (cột `IsCurrent`). Khi không có token, hàm so với 32 byte 0. SHA-256 của một token thật không bao giờ là 32 byte 0, nên không dòng nào bị đánh dấu nhầm, và câu lệnh không cần hai phiên bản.

### Dòng 1429–1477 — `list_login_sessions()`: câu lệnh, lùi về khi thiếu bảng, đổi giờ về UTC

```python
        def query(with_activity):                               # ◄ hàm con: dựng và chạy câu lệnh, có hoặc không có bảng ghi nhịp
            last_seen = 'a.LastSeenAt' if with_activity else 'CAST(NULL AS DATETIME2(7))'  # ◄ không có bảng thì cột vẫn tồn tại nhưng luôn NULL, để nơi gọi không phải xét hai dạng kết quả
            join = ('LEFT JOIN dbo.AuthSessionActivity a ON a.SessionId = s.SessionId'
                    if with_activity else '')
            return self._execute_query(f"""
                SELECT TOP (?)                                  # ◄ tham số 1: số dòng tối đa
                    s.SessionId,
                    s.UserId,
                    u.UserName,
                    u.Email AS UserEmail,                       # ◄ email HIỆN TẠI của tài khoản (không phải email lưu lúc tạo phiên): dùng được cho `revoke_session_by_id()`
                    s.DeviceInfo,
                    s.CreatedAt,
                    s.ExpiresAt,
                    s.RevokedAt,
                    {last_seen} AS LastSeenAt,
                    CASE
                        WHEN s.RevokedAt IS NOT NULL THEN 'REVOKED'  # ◄ thứ tự ở đây ưu tiên lý do gắn với CHÍNH PHIÊN: đã đăng xuất, đã hết hạn
                        WHEN s.ExpiresAt <= SYSUTCDATETIME() THEN 'EXPIRED'
                        WHEN u.IsActivate <> 1 THEN 'LOCKED'    # ◄ sau đó mới tới lý do gắn với tài khoản
                        WHEN s.AuthVersion <> u.AuthVersion THEN 'CHANGED'
                        ELSE 'ACTIVE'
                    END AS State,
                    CASE WHEN s.TokenHash = ? THEN 1 ELSE 0 END AS IsCurrent,  # ◄ tham số 2: mã băm của token đang dùng
                    SYSUTCDATETIME() AS NowUtc                  # ◄ giờ của máy chủ SQL lúc chạy câu lệnh
                FROM dbo.AuthSessions s
                JOIN dbo.Users u
                ON u.UserId = s.UserId
                {join}
                {where}
                ORDER BY s.SessionId DESC                       # ◄ `SessionId` tự tăng nên đây là thứ tự "đăng nhập gần nhất trước"
                """, (limit, current_hash, *filters), transactional=False)  # ◄ `*filters`: tham số 3 (nếu lọc theo tài khoản)

        with_activity = self._activity_usable()                 # ◄ đang trong 10 phút nghỉ thì không thử câu lệnh có bảng ghi nhịp
        result = query(with_activity)
        if with_activity and self._note_activity_result(result):  # ◄ câu lệnh vừa hỏng VÌ thiếu bảng
            # CSDL chưa có bảng ghi lần hoạt động: vẫn trả danh sách phiên, chỉ thiếu cột LastSeenAt
            with_activity = False
            result = query(False)                               # ◄ chạy lại ngay bằng câu lệnh không có bảng đó

        if result['success']:
            result['activity_available'] = with_activity        # ◄ nơi gọi dựa vào khóa này để giải thích vì sao không có "đang mở phần mềm"
            for row in result['records']:
                for column in ('CreatedAt', 'ExpiresAt', 'RevokedAt', 'LastSeenAt', 'NowUtc'):
                    if row[column] is not None:
                        row[column] = _utc(row[column])         # ◄ gắn nhãn UTC cho giờ đọc từ CSDL (CSDL lưu giờ UTC không kèm múi giờ)
            # Đồng bộ múi giờ trong cả records/data/result_sets
            result['data'] = [tuple(r[c] for c in result['columns']) for r in result['records']]  # ◄ dựng lại `data` từ `records` đã đổi giờ
            result['result_sets'][0]['data'] = result['data']
        return result
```

**`NowUtc` dùng để làm gì.** Trang chủ cần biết lần ghi nhịp gần nhất cách đây bao lâu. Nếu lấy đồng hồ máy quản trị viên trừ đi `LastSeenAt` (đồng hồ máy chủ SQL), hai đồng hồ lệch nhau 2 phút là mọi phiên hiện sai. Câu lệnh trả luôn giờ của máy chủ trong cùng lần đọc, và trang chủ trừ hai giá trị cùng một đồng hồ.

**Hai câu `CASE` có thứ tự khác nhau.** `check_session()` nói với NGƯỜI ĐANG DÙNG lý do họ bị đưa ra, nên "tài khoản bị khóa" đứng đầu. Hàm này dựng LỊCH SỬ cho quản trị viên, nên một phiên đã đăng xuất từ tuần trước vẫn hiện là "đã đăng xuất" dù hôm nay tài khoản mới bị khóa.

**Độ dài của lịch sử.** Hàm đọc thẳng bảng `AuthSessions`, không có bảng lịch sử riêng. Tác vụ dọn phiên (`cleanup_expired_sessions()`, ngay bên dưới) xóa các phiên đã hết hạn hoặc bị thu hồi quá 30 ngày, nên lịch sử đăng nhập dài khoảng 30 ngày tính từ lúc phiên kết thúc.

### Dòng 1479–1497 — `cleanup_expired_sessions()`: xóa hẳn các phiên đã chết từ lâu

```python
    def cleanup_expired_sessions(self, batch_size=1000, retention_days=30):    # ◄ dọn bảng AuthSessions; tác vụ lập lịch gọi hàm này
        """
        Xóa các phiên đăng nhập đã hết hạn hoặc bị thu hồi quá lâu.
        - batch_size: số lượng phiên đăng nhập cần xóa trong một lần thực hiện.
        - retention_days: số ngày giữ lại phiên đăng nhập trước khi xóa.
        """
        # Kiểm tra batch_size và retention_days là số nguyên dương, nếu không hợp lệ thì raise ValueError.
        batch_size = _positive(batch_size, 'batch_size', 10000)    # ◄ mỗi lần gọi xóa nhiều nhất bấy nhiêu dòng (trần 10.000)
        retention_days = _positive(retention_days, 'retention_days', 365)    # ◄ phiên phải "chết" quá số ngày này mới bị xóa (trần 365)

        # ◄ một câu DELETE duy nhất; _execute_query() mặc định bọc nó trong một giao dịch rồi COMMIT
        return self._execute_query("""
            DELETE TOP (?)    -- ◄ giới hạn số dòng bị xóa trong một lần: giao dịch ngắn, không giữ khóa trên bảng lâu
            FROM dbo.AuthSessions
            OUTPUT deleted.SessionId    -- ◄ trả về mã của từng phiên vừa xóa; nơi gọi đếm số dòng để biết đã xóa bao nhiêu
            WHERE
                ExpiresAt<DATEADD(DAY,-?,SYSUTCDATETIME())    -- ◄ đã HẾT HẠN trước mốc "bây giờ lùi N ngày" (-? là số âm của tham số)
                OR
                RevokedAt<DATEADD(DAY,-?,SYSUTCDATETIME())    -- ◄ hoặc đã bị THU HỒI trước mốc đó; RevokedAt còn NULL thì không bao giờ khớp
            """, (batch_size, retention_days, retention_days))    # ◄ ba dấu ? theo thứ tự xuất hiện: TOP, N của điều kiện 1, N của điều kiện 2
```

Phiên đã hết hạn hoặc đã bị thu hồi thì không còn đăng nhập được nữa (điều kiện 2 và 3 của `get_user_by_session()`), nên
xóa nó không làm ai bị đăng xuất. `retention_days` chỉ quyết định dòng "đã chết" được giữ lại bao lâu để tra cứu. Ví dụ
với mặc định 30 ngày, gọi vào ngày 25/12: phiên hết hạn ngày 20/11 bị xóa, phiên hết hạn ngày 10/12 được giữ, phiên còn
hạn tới tháng 1 không bị đụng tới.

**Điều cần biết khi vận hành.**
- Nơi gọi duy nhất là tác vụ lập lịch "Dọn phiên đăng nhập hết hạn" (hàm `cleanup_expired_sessions()` trong
  `src/schedule_work/builtin_tasks.py`). Nó gọi với giá trị mặc định và lấy `len(result['data'])` làm số phiên đã xóa.
  Tác vụ này mặc định TẮT (`SCHEDULE["SESSION_CLEANUP_ENABLED"]` trong `src/utils/constants.py`). Chừng nào Admin chưa
  bật nó ở trang "Lập lịch" thì không ai dọn, trong khi MỖI lần đăng nhập đều thêm một dòng vào `AuthSessions` (kể cả
  khi không chọn "ghi nhớ", xem `_remember()` trong [`12b_xac_thuc.md`](12b_xac_thuc.md)).
- Mỗi lần gọi chỉ xóa MỘT lô. Có hơn `batch_size` dòng đủ điều kiện thì phần còn lại chờ lần gọi sau. `DELETE TOP`
  không có thứ tự, nên dòng nào bị xóa trước là tùy SQL Server.
- Tài khoản SQL của phần mềm phải có quyền `DELETE` trên `dbo.AuthSessions`. Thiếu quyền thì kết quả là
  `DATABASE_ERROR` (lỗi 229 của SQL Server không có trong `ERRORS`) và tác vụ lập lịch báo thất bại.
- Phiên mất hiệu lực vì lệch `AuthVersion` (ví dụ sau khi đổi mật khẩu) không có `RevokedAt`. Nó chỉ bị xóa khi đã quá
  hạn dùng cộng thêm `retention_days` ngày.
- Truyền sai kiểu hay sai khoảng (`batch_size='1000'`, `retention_days=0`) làm hàm NÉM `ValueError` trước khi chạm
  vào CSDL.

### Dòng 1499–1524 — Bảng lưu thông báo có thể chưa tồn tại: `_notifications_unavailable()`, `_note_notification_result()`

```python
    # ------------------------------------------------------------------
    # Thông báo của chuông (bảng dbo.UserNotifications)
    # ------------------------------------------------------------------
    # Thời điểm (time.monotonic) sớm nhất được thử lại bảng dbo.UserNotifications sau một lần thất bại.
    # 0.0 = chưa thất bại lần nào. Xem _NOTIFICATION_RETRY_SECONDS.
    _notification_retry_at = 0.0    # ◄ khai báo ở LỚP làm giá trị ban đầu; lần gán `self._notification_retry_at = ...` đầu tiên tạo thuộc tính riêng của đối tượng

    def _notifications_unavailable(self):    # ◄ mọi hàm về thông báo gọi hàm này trước khi chạm vào CSDL
        """Lỗi "chưa có bảng lưu thông báo" nếu đang trong thời gian tạm nghỉ sau một lần thất bại, không thì None."""
        if time.monotonic() < self._notification_retry_at:    # ◄ `monotonic()`: đồng hồ chỉ tăng, không nhảy khi người dùng chỉnh giờ máy
            return _error('NOTIFICATIONS_UNAVAILABLE', 'CSDL chưa có bảng lưu thông báo.')    # ◄ trả dict lỗi ngay, không mở kết nối nào
        return None    # ◄ None = không có gì cản, cứ chạy câu lệnh

    def _note_notification_result(self, result):    # ◄ bọc quanh kết quả của mọi câu lệnh có dùng bảng này
        """
        Ghi nhớ kết quả của một câu lệnh có dùng bảng dbo.UserNotifications. Câu lệnh thất bại VÌ bảng chưa
        dùng được (chưa tạo hoặc chưa cấp quyền) thì đổi kết quả thành lỗi mã NOTIFICATIONS_UNAVAILABLE và
        tạm thôi thử trong _NOTIFICATION_RETRY_SECONDS giây.
        """
        # ◄ thành công, hoặc thất bại vì lý do KHÁC (mất mạng, hết thời gian chờ, bị khóa...)
        if result['success'] or result['code'] not in _NOTIFICATION_UNAVAILABLE_CODES:
            return result    # ◄ trả nguyên kết quả, không đụng tới mốc thử lại
        if self._notification_retry_at == 0.0:    # ◄ lần thất bại đầu tiên kể từ khi mở phần mềm
            # ◄ chỉ ghi nhật ký một lần cho mỗi lần chạy phần mềm; các lần thất bại sau im lặng
            logger.warning('CSDL chưa dùng được bảng dbo.UserNotifications (chạy '
                           'docs/database/08_table_user_notifications.sql): thông báo chỉ nằm trong bộ nhớ')
        self._notification_retry_at = time.monotonic() + _NOTIFICATION_RETRY_SECONDS    # ◄ 10 phút nữa mới thử lại
        return _error('NOTIFICATIONS_UNAVAILABLE', 'CSDL chưa có bảng lưu thông báo.')    # ◄ một mã lỗi chung: nơi gọi không phải phân biệt "chưa có bảng" với "chưa có quyền"
```

Hai hàm này làm cùng việc với `_activity_usable()` và `_note_activity_result()` (dòng 1299–1318), cho bảng `dbo.UserNotifications`. Mọi hàm bên dưới đi theo một khuôn:

1. Gọi `_notifications_unavailable()`. Đang tạm nghỉ thì trả lỗi ngay, không mở kết nối.
2. Chạy câu lệnh.
3. Đưa kết quả qua `_note_notification_result()`. Lỗi 208 hoặc 229 thì bắt đầu tạm nghỉ 10 phút.

| Tình huống | Kết quả trả về | Nhật ký |
|---|---|---|
| CSDL có bảng, câu lệnh chạy được | Dict thành công | Không |
| CSDL chưa có bảng, lần gọi đầu | `NOTIFICATIONS_UNAVAILABLE` | Một dòng cảnh báo, nêu tên script cần chạy |
| 10 phút kế tiếp | `NOTIFICATIONS_UNAVAILABLE`, không gửi gì tới CSDL | Không |
| Sau 10 phút, vẫn chưa có bảng | Thử lại một lần, rồi tạm nghỉ tiếp | Không |
| Quản trị viên đã chạy script | Lần thử kế tiếp thành công, tính năng tự bật | Không |
| Mất mạng, hết thời gian chờ | Dict lỗi gốc (`CONNECTION_ERROR`, `TIMEOUT`...) | Theo `_failure()` |

Dòng cuối là lý do hàm chỉ đổi mã lỗi khi gặp đúng hai mã `MISSING_SCHEMA` và `PERMISSION_DENIED`: lỗi tạm thời không được làm tính năng tắt 10 phút. `NotificationStore` (xem [12f_luu_thong_bao.md](12f_luu_thong_bao.md)) dựa vào mã `NOTIFICATIONS_UNAVAILABLE` để phân biệt "CSDL chưa hỗ trợ" với "thử lại sau vài chục giây".

### Dòng 1526–1571 — `save_notification()`: ghi một thông báo, không tạo dòng trùng

```python
    # ◄ dấu `*`: `severity`, `kind`, `created_at`, `read` phải ghi rõ tên khi gọi
    def save_notification(self, email, source, source_id, title, body='', *, severity='info', kind='',
                          created_at=None, read=False):
        """
        Ghi một thông báo của tài khoản `email` vào dbo.UserNotifications (services/notification_store.py gọi
        hàm này ở luồng nền mỗi khi chuông có thông báo mới hoặc thông báo đổi nội dung).
        - source, source_id: nguồn ('local', 'server'...) và mã của thông báo trong nguồn đó. Đã có dòng cùng
          (tài khoản, source, source_id) thì CẬP NHẬT nội dung và thời điểm của dòng đó, không thêm dòng mới.
        - created_at: datetime; không kèm múi giờ thì hiểu là giờ của máy này. None = bây giờ (giờ máy chủ CSDL).
        - read: True = ghi luôn là đã đọc. Thông báo đã đọc không bao giờ bị ghi ngược về chưa đọc.

        Email không khớp tài khoản nào thì không ghi gì và vẫn trả success=True.
        """
        unavailable = self._notifications_unavailable()    # ◄ đang trong 10 phút tạm nghỉ?
        if unavailable:
            return unavailable    # ◄ trả lỗi `NOTIFICATIONS_UNAVAILABLE`, không mở kết nối
        fields = _notification_fields(source, source_id, title, body, severity, kind)    # ◄ sáu giá trị đã chuẩn hóa; nguồn hoặc mã sai thì `ValueError` ngay tại đây
        if created_at is not None:    # ◄ nơi gọi có truyền giờ tạo
            if not isinstance(created_at, datetime):
                raise ValueError('created_at phải là datetime')    # ◄ lỗi của người gọi nên ném ra, không trả dict
            # Cột CreatedAt lưu giờ UTC, không kèm múi giờ
            # ◄ giá trị không kèm múi giờ được `astimezone()` coi là giờ của máy này rồi đổi sang UTC; bỏ `tzinfo` vì cột là DATETIME2
            created_at = created_at.astimezone(timezone.utc).replace(tzinfo=None)

        # HOLDLOCK: hai máy cùng ghi một thông báo (cùng mã) không tạo ra hai dòng
        result = self._execute_query(f"""    # ◄ f-string chỉ để chèn hằng `_NOTIFICATION_ROW`; không giá trị nào của người dùng nằm trong chuỗi
            MERGE dbo.UserNotifications WITH (HOLDLOCK) AS t    -- ◄ MERGE: "có thì sửa, chưa có thì thêm" trong một câu lệnh
            USING (
                SELECT
                    u.UserId, v.Source, v.SourceId, v.Title, v.Body, v.Severity, v.Kind,
                    COALESCE(CAST(? AS DATETIME2(7)), SYSUTCDATETIME()) AS CreatedAt,    -- ◄ tham số 1: giờ tạo; NULL thì lấy giờ của máy chủ CSDL
                    CAST(? AS BIT) AS IsRead    -- ◄ tham số 2: 1 = đã đọc
                FROM dbo.Users u    -- ◄ bảng Users đổi email thành UserId
                CROSS JOIN ({_NOTIFICATION_ROW}) AS v    -- ◄ ghép với "bảng một dòng" chứa nội dung thông báo (tham số 3–8)
                WHERE u.Email = ?    -- ◄ tham số 9; email không khớp ai thì nguồn rỗng và MERGE không làm gì
            ) AS s
            ON t.UserId = s.UserId AND t.Source = s.Source AND t.SourceId = s.SourceId    -- ◄ đúng ba cột của ràng buộc `UQ_UserNotifications_Source`
            WHEN MATCHED THEN    -- ◄ đã có dòng này
                UPDATE SET
                    Title = s.Title, Body = s.Body, Severity = s.Severity, Kind = s.Kind,    -- ◄ nội dung mới thay nội dung cũ
                    CreatedAt = s.CreatedAt,    -- ◄ thời điểm cũng theo bản mới: thông báo được nhắc lại sẽ nổi lên đầu danh sách
                    ReadAt = CASE WHEN s.IsRead = 1 THEN COALESCE(t.ReadAt, SYSUTCDATETIME()) ELSE t.ReadAt END    -- ◄ chỉ đi một chiều, từ chưa đọc sang đã đọc; đã có `ReadAt` thì giữ nguyên
            WHEN NOT MATCHED THEN    -- ◄ chưa có: thêm dòng mới
                INSERT (UserId, Source, SourceId, Title, Body, Severity, Kind, CreatedAt, ReadAt)
                VALUES (s.UserId, s.Source, s.SourceId, s.Title, s.Body, s.Severity, s.Kind, s.CreatedAt,
                        CASE WHEN s.IsRead = 1 THEN SYSUTCDATETIME() END);    -- ◄ `CASE` không có `ELSE` trả NULL, tức chưa đọc
            """, (created_at, 1 if read else 0, *fields, _email(email)))    # ◄ thứ tự khớp với các dấu `?`: 2 giá trị đầu, 6 giá trị nội dung, email
        return self._note_notification_result(result)    # ◄ thiếu bảng thì đổi thành `NOTIFICATIONS_UNAVAILABLE` và bắt đầu tạm nghỉ
```

**Ai gọi.** `NotificationStore._flush()` ở luồng nền, mỗi khi kho thông báo trong bộ nhớ có thông báo mới hoặc thông báo đổi nội dung. Hàm ghi cho CHÍNH tài khoản đang đăng nhập; gửi cho người khác là việc của `send_notification()`.

**Vì sao dùng `MERGE ... WITH (HOLDLOCK)`.** Một tài khoản có thể đăng nhập trên hai máy, và cả hai máy cùng nhận một thông báo từ Notification Server (cùng `source`, cùng `source_id`). Viết "kiểm tra rồi mới thêm" thành hai câu lệnh thì hai máy có thể cùng thấy "chưa có" rồi cùng thêm. `MERGE` gộp việc kiểm tra và việc ghi vào một câu lệnh, còn `HOLDLOCK` giữ khóa trên khoảng khóa `(UserId, Source, SourceId)` cho tới khi giao dịch kết thúc: máy thứ hai phải chờ, rồi đi vào nhánh `WHEN MATCHED`. Ràng buộc `UQ_UserNotifications_Source` của bảng là lớp chặn cuối cùng.

**Trạng thái đã đọc chỉ đi một chiều.** Ở cả hai nhánh, `ReadAt` chỉ được ĐẶT, không bao giờ bị xóa về NULL. Ví dụ: người dùng đọc thông báo ở máy A (dòng có `ReadAt`), rồi máy B (chưa biết việc đó) ghi lại cùng thông báo với `read=False`. Nhánh `WHEN MATCHED` giữ nguyên `t.ReadAt`, nên thông báo vẫn là đã đọc.

**Email không khớp tài khoản nào.** Truy vấn con `s` rỗng, `MERGE` không ghi gì và hàm trả `success=True`. Hàm không coi đây là lỗi vì tài khoản có thể vừa bị xóa trong lúc phần mềm còn mở.

**Giờ tạo.** Cột `CreatedAt` lưu giờ UTC. `datetime` không kèm múi giờ (kiểu mà kho thông báo dùng) được hiểu là giờ của máy đang chạy. Ví dụ máy ở múi giờ +7 truyền `datetime(2026, 12, 26, 9, 0)`: cột nhận `2026-12-26 02:00:00`.

### Dòng 1573–1604 — `list_notifications()`: hai chế độ đọc

```python
    # ◄ sau dấu `*` là các tham số phải ghi rõ tên
    def list_notifications(self, email, *, days=30, limit=200, after_id=None, read_since=None):
        """
        Thông báo đã lưu của tài khoản `email`, chỉ lấy thông báo tạo trong `days` ngày gần đây.
        - after_id = None: nạp lịch sử (lúc đăng nhập) - `limit` thông báo mới nhất, mới nhất trước.
        - after_id là số: chỉ lấy THAY ĐỔI kể từ lần hỏi trước - dòng có NotificationId lớn hơn `after_id`
          (thông báo mới, kể cả do máy khác ghi) và dòng được đánh dấu đã đọc từ thời điểm `read_since`
          trở đi (đọc ở máy khác). Sắp theo NotificationId tăng dần.

        Mỗi dòng: NotificationId, Source, SourceId, Title, Body, Severity, Kind, CreatedAt, ReadAt, NowUtc.
        NowUtc là giờ của máy chủ CSDL lúc trả lời: truyền lại làm `read_since` ở lần hỏi sau.
        """
        limit = _positive(limit, 'limit', 1000)    # ◄ số nguyên dương, trần 1000
        days = _positive(days, 'days', 365)    # ◄ trần 365 ngày
        # ◄ `type(...) is not int` (không dùng `isinstance`) để loại cả True/False, vì `bool` là lớp con của `int`
        if after_id is not None and (type(after_id) is not int or after_id < 0):
            raise ValueError('after_id phải là số nguyên không âm')    # ◄ lỗi của người gọi
        if read_since is not None and not isinstance(read_since, datetime):
            raise ValueError('read_since phải là datetime')    # ◄ cũng vậy
        unavailable = self._notifications_unavailable()    # ◄ kiểm tra tham số xong mới xét bảng có dùng được không
        if unavailable:
            return unavailable

        params = [limit, _email(email), days]    # ◄ ba tham số luôn có, theo thứ tự dấu `?`: TOP, email, số ngày
        if after_id is None:    # ◄ chế độ nạp lịch sử
            changes, order = '', 'n.CreatedAt DESC, n.NotificationId DESC'    # ◄ không thêm điều kiện; mới nhất đứng trước
        else:    # ◄ chế độ "chỉ lấy thay đổi"
            # Chỉ ghép hai đoạn SQL cố định; giá trị luôn đi qua tham số "?"
            changes, order = 'AND (n.NotificationId > ?', 'n.NotificationId'    # ◄ mở ngoặc cho nhóm điều kiện; sắp theo mã tăng dần
            params.append(after_id)    # ◄ tham số thứ tư
            if read_since is not None:    # ◄ có mốc thời gian của lần hỏi trước
                changes += ' OR n.ReadAt >= ?'    # ◄ thêm vế "vừa được đánh dấu đã đọc"
                params.append(read_since.astimezone(timezone.utc).replace(tzinfo=None))    # ◄ đổi về UTC không kèm múi giờ, như cột `ReadAt`
            changes += ')'    # ◄ đóng ngoặc
```

| | Nạp lịch sử (`after_id=None`) | Chỉ lấy thay đổi (`after_id` là số) |
|---|---|---|
| Khi nào | Lúc đăng nhập, và mỗi 10 phút một lần | Mỗi 30 giây khi phần mềm đang mở |
| Điều kiện thêm | Không | `NotificationId > after_id`, hoặc `ReadAt >= read_since` |
| Thứ tự | Mới nhất trước | Mã tăng dần |
| Dùng để | Dựng lại danh sách của chuông | Thấy thông báo do máy khác ghi, và thông báo vừa được đọc ở máy khác |

**Vì sao cần cả hai vế trong chế độ thay đổi.** `NotificationId` là số tự tăng, nên "mã lớn hơn mã đã thấy" bắt được mọi dòng MỚI. Nhưng đánh dấu đã đọc không tạo dòng mới, chỉ sửa cột `ReadAt` của dòng cũ. Vế `ReadAt >= read_since` bắt các dòng đó. `read_since` phải là giờ của máy chủ CSDL (cột `NowUtc` của lần hỏi trước), không phải giờ của máy người dùng: hai đồng hồ lệch nhau vài giây là đủ để bỏ sót.

**Về việc ghép chuỗi SQL.** `changes` và `order` chỉ nhận các đoạn chữ cố định viết ngay trong hàm. Mọi giá trị (`after_id`, `read_since`) vẫn đi qua dấu `?`. Vì vậy cách viết này không trái với nguyên tắc 3 ở đầu tài liệu.

### Dòng 1606–1630 — `list_notifications()`: câu lệnh và đổi giờ về UTC

```python
        result = self._note_notification_result(self._execute_query(f"""    # ◄ f-string chèn hai đoạn SQL cố định vừa dựng ở trên
            SELECT TOP (?)    -- ◄ tham số 1: `limit`
                n.NotificationId, n.Source, n.SourceId, n.Title, n.Body, n.Severity, n.Kind,
                n.CreatedAt, n.ReadAt,
                SYSUTCDATETIME() AS NowUtc    -- ◄ giờ của máy chủ CSDL lúc trả lời, lặp lại ở mọi dòng
            FROM dbo.UserNotifications n
            JOIN dbo.Users u    -- ◄ ghép với Users để lọc theo email
            ON u.UserId = n.UserId
            WHERE
                u.Email = ?    -- ◄ tham số 2
                AND n.CreatedAt >= DATEADD(DAY, -?, SYSUTCDATETIME())    -- ◄ tham số 3: chỉ lấy thông báo còn trong hạn giữ
                {changes}    -- ◄ rỗng, hoặc `AND (n.NotificationId > ? [OR n.ReadAt >= ?])`
            ORDER BY {order}    -- ◄ một trong hai cách sắp xếp ở trên
            """, params, transactional=False))    # ◄ `transactional=False`: câu chỉ đọc, không cần mở giao dịch

        if result['success']:    # ◄ chỉ sửa dữ liệu khi đọc được
            for row in result['records']:
                for column in ('CreatedAt', 'ReadAt', 'NowUtc'):    # ◄ ba cột thời gian
                    if row[column] is not None:    # ◄ `ReadAt` là NULL khi chưa đọc
                        row[column] = _utc(row[column])    # ◄ pyodbc trả `datetime` không kèm múi giờ; `_utc()` gắn múi giờ UTC vào
            # Đồng bộ múi giờ trong cả records/data/result_sets
            result['data'] = [tuple(r[c] for c in result['columns']) for r in result['records']]    # ◄ dựng lại `data` từ `records` đã sửa
            if result['result_sets']:
                result['result_sets'][0]['data'] = result['data']    # ◄ tập kết quả đầu tiên cũng trỏ vào dữ liệu đã sửa
        return result    # ◄ thất bại thì trả nguyên dict lỗi
```

Phần sau câu lệnh giống hệt `list_login_sessions()`: pyodbc trả cột DATETIME2 thành `datetime` không kèm múi giờ, hàm gắn múi giờ UTC vào để nơi gọi không phải đoán. Vì `data` và `result_sets` giữ bản chép của cùng dữ liệu, hàm dựng lại hai phần đó sau khi sửa `records`.

**`NowUtc` lặp lại ở mọi dòng.** Lần hỏi không có dòng nào trả về thì cũng không có `NowUtc`; `NotificationStore` khi đó giữ nguyên mốc cũ. Không mất gì: không có dòng nghĩa là từ mốc cũ tới giờ không có thay đổi.

### Dòng 1632–1663 — `mark_notifications_read()`: đánh dấu đã đọc

```python
    def mark_notifications_read(self, email, keys=None):
        """
        Đánh dấu đã đọc thông báo của tài khoản `email`.
        - keys: danh sách (source, source_id) cần đánh dấu; None = mọi thông báo chưa đọc của tài khoản.
        """
        email = _email(email)    # ◄ kiểm tra email trước tiên; sai thì `ValueError`
        unavailable = self._notifications_unavailable()
        if unavailable:
            return unavailable
        update = """    # ◄ phần chung của hai trường hợp bên dưới
            UPDATE n
            SET ReadAt = SYSUTCDATETIME()    -- ◄ giờ của máy chủ CSDL
            FROM dbo.UserNotifications n
            JOIN dbo.Users u
            ON u.UserId = n.UserId
            WHERE u.Email = ? AND n.ReadAt IS NULL    -- ◄ `ReadAt IS NULL`: không ghi đè thời điểm đã đọc cũ
            """
        if keys is None:    # ◄ đánh dấu tất cả
            return self._note_notification_result(self._execute_query(update, (email,)))    # ◄ một câu lệnh cho mọi thông báo chưa đọc của tài khoản

        # ◄ kiểm tra mọi cặp (nguồn, mã) trước khi chạy câu lệnh nào
        pairs = [(_text(source, 'Nguồn thông báo', 32), _text(source_id, 'Mã thông báo', 128))
                 for source, source_id in keys]
        result = self._success()    # ◄ `keys` rỗng thì trả thành công mà không chạm vào CSDL
        for start in range(0, len(pairs), _NOTIFICATION_READ_BATCH):    # ◄ mỗi lượt tối đa 40 cặp
            batch = pairs[start:start + _NOTIFICATION_READ_BATCH]    # ◄ các cặp của lượt này
            # Chỉ lặp lại một đoạn SQL cố định; giá trị luôn đi qua tham số "?"
            conditions = ' OR '.join(['(n.Source = ? AND n.SourceId = ?)'] * len(batch))    # ◄ với 2 cặp: `(n.Source = ? AND n.SourceId = ?) OR (n.Source = ? AND n.SourceId = ?)`
            result = self._note_notification_result(self._execute_query(
                f'{update} AND ({conditions})', (email, *(value for pair in batch for value in pair))))    # ◄ tham số: email, rồi từng cặp trải phẳng ra
            if not result['success']:    # ◄ lượt này lỗi
                break    # ◄ dừng và trả lỗi đó; các lượt trước đã ghi xong, không hoàn lại
        return result    # ◄ kết quả của lượt cuối cùng đã chạy
```

**Vì sao chia lô.** Mỗi cặp (nguồn, mã) thêm hai dấu `?` vào câu lệnh. Người dùng bấm "đánh dấu đã đọc tất cả" khi chuông có 200 thông báo của máy chủ thì thành 400 tham số trong một câu lệnh dài. Chia 40 cặp một lượt giữ câu lệnh ngắn và đều.

**Mỗi lượt là một giao dịch riêng.** Lượt thứ ba lỗi thì hai lượt đầu đã ghi xong. Nơi gọi (`NotificationStore`) giữ lại toàn bộ danh sách và gửi lại ở lượt sau; đánh dấu lại một thông báo đã đọc không đổi gì vì có điều kiện `ReadAt IS NULL`.

### Dòng 1665–1717 — `send_notification()`: gửi cho tài khoản khác

```python
    # ◄ sau dấu `*` phải ghi rõ tên: không thể truyền nhầm vị trí giữa `email` và `permission`
    def send_notification(self, title, body='', *, email=None, permission=None, everyone=False,
                          severity='info', kind='', source='local', source_id=None):
        """
        Gửi một thông báo cho tài khoản KHÁC (hoặc nhiều tài khoản): ghi thẳng vào dbo.UserNotifications. Phần
        mềm đang mở của người nhận thấy thông báo ở chuông sau tối đa NOTIFICATION_DB_POLL_SECONDS giây; người
        chưa mở phần mềm thấy ở lần đăng nhập sau (trong hạn giữ thông báo).
        Chỉ định ĐÚNG MỘT nhóm người nhận:
        - email: một tài khoản.
        - permission: mọi tài khoản có quyền này ('Admin', 'User', 'Guest').
        - everyone=True: mọi tài khoản.
        Chỉ tài khoản đang được kích hoạt mới nhận.
        - source_id: mã thông báo. Người nhận đã có thông báo cùng (source, source_id) thì KHÔNG gửi lại -
          truyền một mã cố định cho mỗi sự việc để nhiều máy cùng báo một việc không sinh thông báo trùng.
          Bỏ trống = tự sinh mã mới.

        Kết quả: 'data' chứa NotificationId của các thông báo vừa ghi (mỗi người nhận một dòng).
        Báo cho chính người đang đăng nhập thì dùng kho thông báo: context.notifications.add(...).
        """
        chosen = [value for value in (email, permission, everyone) if value]    # ◄ các nhóm người nhận được chỉ định; None, chuỗi rỗng, False bị loại
        if len(chosen) != 1:    # ◄ không chỉ định ai, hoặc chỉ định hai nhóm
            raise ValueError('Chỉ định đúng một nhóm người nhận: email, permission hoặc everyone=True')    # ◄ lỗi của người gọi
        if email:
            condition, recipients = 'u.Email = ?', (_email(email),)    # ◄ một tài khoản
        elif permission:
            if permission not in LIST_PERMISSION:    # ◄ `LIST_PERMISSION` trong `src/utils/constants.py`
                raise ValueError('Quyền không hợp lệ')
            condition, recipients = 'u.Privilege = ?', (permission,)    # ◄ so với cột `Privilege` của bảng Users
        else:
            if everyone is not True:    # ◄ chỉ nhận đúng `True`, không nhận giá trị "có vẻ đúng" như 1 hay "yes"
                raise ValueError('everyone phải là True')
            condition, recipients = '1 = 1', ()    # ◄ điều kiện luôn đúng, không cần tham số
        # ◄ không truyền mã thì sinh `sent-<32 ký tự hex>`: mỗi lần gọi là một thông báo riêng
        fields = _notification_fields(source, source_id or f'sent-{uuid.uuid4().hex}', title, body, severity, kind)
        unavailable = self._notifications_unavailable()    # ◄ kiểm tra tham số xong mới xét bảng có dùng được không
        if unavailable:
            return unavailable

        # Chỉ ghép các đoạn SQL cố định ở trên; giá trị luôn đi qua tham số "?"
        # UPDLOCK + HOLDLOCK: hai máy cùng gửi một thông báo (cùng mã) thì chỉ một máy ghi được
        return self._note_notification_result(self._execute_query(f"""    # ◄ `condition` chỉ là một trong ba chuỗi cố định ở trên
            INSERT INTO dbo.UserNotifications (UserId, Source, SourceId, Title, Body, Severity, Kind)    -- ◄ không ghi `CreatedAt`, `ReadAt`: lấy mặc định (bây giờ, chưa đọc)
            OUTPUT inserted.NotificationId    -- ◄ trả về mã của từng dòng vừa thêm
            SELECT u.UserId, v.Source, v.SourceId, v.Title, v.Body, v.Severity, v.Kind    -- ◄ mỗi người nhận một dòng, cùng nội dung
            FROM dbo.Users u
            CROSS JOIN ({_NOTIFICATION_ROW}) AS v    -- ◄ nội dung thông báo dưới dạng bảng một dòng (6 tham số đầu)
            WHERE
                u.IsActivate = 1    -- ◄ tài khoản đang bị khóa hoặc chưa kích hoạt thì không nhận
                AND {condition}    -- ◄ điều kiện chọn người nhận
                AND NOT EXISTS (    -- ◄ người đã có thông báo cùng (nguồn, mã) thì bỏ qua
                    SELECT 1
                    FROM dbo.UserNotifications n WITH (UPDLOCK, HOLDLOCK)    -- ◄ khóa phạm vi: máy thứ hai chạy cùng câu lệnh phải chờ, rồi thấy dòng đã có
                    WHERE n.UserId = u.UserId AND n.Source = v.Source AND n.SourceId = v.SourceId
                )
            """, (*fields, *recipients)))    # ◄ 6 giá trị nội dung, rồi 0 hoặc 1 giá trị của điều kiện
```

**Khác `save_notification()` ở đâu.**

| | `save_notification()` | `send_notification()` |
|---|---|---|
| Người nhận | Chính tài khoản đang đăng nhập | Một tài khoản, một nhóm quyền, hoặc mọi tài khoản |
| Đã có dòng cùng mã | Cập nhật nội dung | Bỏ qua, không gửi lại |
| Ai gọi | `NotificationStore` (tự động) | Mã nghiệp vụ, qua `Notice.send()` trong `src/services/app_notices.py` hoặc gọi thẳng |

**Mã cố định để không báo trùng.** Ví dụ một người tự đăng ký tài khoản: máy của họ gọi `send_notification(..., permission="Admin", source_id="account.pending.<mã tài khoản>")`. Nếu vì lý do nào đó lời gọi lặp lại (bấm hai lần, hai máy cùng xử lý), điều kiện `NOT EXISTS` làm lần sau không thêm dòng nào. `UPDLOCK, HOLDLOCK` trong truy vấn con giữ cho việc "kiểm tra rồi thêm" không bị máy khác chen vào giữa.

**Người nhận thấy thông báo khi nào.** Phần mềm đang mở hỏi bảng mỗi `NOTIFICATION_DB_POLL_SECONDS` (30 giây), nên thông báo hiện ở chuông sau tối đa chừng đó. Người chưa mở phần mềm thấy ở lần đăng nhập sau, miễn là còn trong hạn giữ 30 ngày.

**Quyền gọi.** Hàm không kiểm tra người gọi là ai: ai mở được phần mềm (tức có kết nối CSDL) đều ghi được vào bảng. Phần mềm chỉ gọi hàm này ở các chỗ đã chọn trong `app_notices.py`. Nếu thêm nơi gọi mới, đừng lấy tiêu đề hay nội dung nguyên văn từ thứ người dùng gõ mà không giới hạn, vì nó hiện trên chuông của người khác.

### Dòng 1719–1753 — `resolve_notifications()` và `purge_notifications()`

```python
    def resolve_notifications(self, source_id, source='local'):
        """
        Đánh dấu đã đọc một thông báo cho MỌI người nhận, khi sự việc đã được giải quyết (ví dụ tài khoản chờ
        kích hoạt đã được một quản trị viên kích hoạt: các quản trị viên khác không cần xem nữa).
        - source_id, source: mã và nguồn đã dùng lúc send_notification().
        """
        source = _text(source, 'Nguồn thông báo', 32)    # ◄ kiểm tra như lúc gửi
        source_id = _text(source_id, 'Mã thông báo', 128)    # ◄ mã phải đúng từng ký tự với mã đã dùng ở `send_notification()`
        unavailable = self._notifications_unavailable()
        if unavailable:
            return unavailable
        # Không có chỉ mục riêng cho (Source, SourceId): bảng nhỏ (chỉ giữ thông báo trong hạn giữ) nên quét cả bảng
        return self._note_notification_result(self._execute_query("""    # ◄ câu lệnh cố định, hai tham số
            UPDATE dbo.UserNotifications
            SET ReadAt = SYSUTCDATETIME()
            WHERE Source = ? AND SourceId = ? AND ReadAt IS NULL    -- ◄ của MỌI tài khoản; dòng đã đọc thì không đụng tới
            """, (source, source_id)))

    def purge_notifications(self, days=30, batch_size=1000):
        """
        Xóa thông báo (của mọi tài khoản) đã tạo quá `days` ngày, tối đa `batch_size` dòng mỗi lần gọi.
        services/notification_store.py gọi hàm này lúc đăng nhập và mỗi ngày một lần.
        Kết quả: 'data' chứa NotificationId của các dòng vừa xóa.
        """
        batch_size = _positive(batch_size, 'batch_size', 10000)    # ◄ trần 10.000 dòng mỗi lần gọi
        days = _positive(days, 'days', 365)    # ◄ trần 365 ngày
        unavailable = self._notifications_unavailable()
        if unavailable:
            return unavailable
        return self._note_notification_result(self._execute_query("""
            DELETE TOP (?)    -- ◄ xóa theo lô: giao dịch ngắn, không giữ khóa trên bảng lâu
            FROM dbo.UserNotifications
            OUTPUT deleted.NotificationId    -- ◄ trả mã các dòng vừa xóa; nơi gọi đếm để biết còn phải xóa tiếp hay không
            WHERE CreatedAt < DATEADD(DAY, -?, SYSUTCDATETIME())    -- ◄ tìm theo chỉ mục `IX_UserNotifications_CreatedAt`
            """, (batch_size, days)))    # ◄ hai dấu `?`: TOP và số ngày
```

**`resolve_notifications()`.** Một thông báo gửi cho nhiều người (ví dụ "tài khoản mới chờ kích hoạt" gửi cho mọi quản trị viên) chỉ cần một người xử lý. Khi việc đã xong, hàm đánh dấu đã đọc cho tất cả, để những người còn lại không phải mở một thông báo đã hết ý nghĩa. Thông báo vẫn nằm trong lịch sử của chuông, chỉ không còn tính vào số chưa đọc.

Bảng không có chỉ mục riêng cho `(Source, SourceId)`: chỉ mục của ràng buộc duy nhất bắt đầu bằng `UserId` nên không dùng được cho điều kiện này. Câu lệnh quét cả bảng. Điều đó chấp nhận được vì bảng chỉ giữ thông báo trong 30 ngày và hàm chỉ chạy khi một quản trị viên kích hoạt tài khoản.

**`purge_notifications()`.** Đây là nơi thực hiện yêu cầu "thông báo chỉ lưu tối đa 30 ngày" ở phía CSDL. Hàm xóa của MỌI tài khoản, không riêng tài khoản đang đăng nhập, nên một máy bất kỳ mở phần mềm là đủ để dọn cho cả hệ thống. `NotificationStore` gọi lúc đăng nhập và mỗi ngày một lần, mỗi lần tối đa 5 lô.

Không có tác vụ lập lịch nào cho việc này. Nếu suốt một thời gian không ai mở phần mềm thì không ai xóa, nhưng cũng không ai đọc: `list_notifications()` tự lọc theo `days`, nên dòng quá hạn chưa bị xóa không bao giờ hiện ra.

### Dòng 1755–1782 — `list_own_login_devices()`: lịch sử đăng nhập của chính mình

```python
    def list_own_login_devices(self, session_token, limit=300):
        """
        Các lần đăng nhập gần đây của CHÍNH tài khoản đang giữ phiên này (kể cả phiên đã kết thúc), mới nhất
        trước. Dùng để báo "đăng nhập trên thiết bị mới" (services/app_notices.py). Người dùng chỉ đọc được
        lịch sử của mình vì phải có token của một phiên thuộc tài khoản đó.
        Mỗi dòng: DeviceInfo, CreatedAt, IsCurrent (1 = chính phiên này).
        """
        limit = _positive(limit, 'limit', 1000)    # ◄ trần 1000 dòng
        token_hash = _token_hash(session_token)    # ◄ CSDL chỉ lưu mã băm SHA-256 của token, nên phải băm trước khi so
        result = self._execute_query("""
            SELECT TOP (?)
                o.DeviceInfo,
                o.CreatedAt,
                CASE WHEN o.TokenHash = ? THEN 1 ELSE 0 END AS IsCurrent    -- ◄ đánh dấu dòng của chính phiên đang dùng
            FROM dbo.AuthSessions s    -- ◄ `s`: phiên đang giữ token này
            JOIN dbo.AuthSessions o    -- ◄ `o`: mọi phiên của cùng tài khoản (bảng tự ghép với chính nó)
            ON o.UserId = s.UserId
            WHERE s.TokenHash = ?    -- ◄ token sai thì không có dòng `s` nào, kết quả rỗng
            ORDER BY o.SessionId DESC    -- ◄ `SessionId` tăng theo thời gian tạo: mới nhất đứng trước
            """, (limit, token_hash, token_hash), transactional=False)    # ◄ mã băm được truyền hai lần, theo thứ tự hai dấu `?` sau TOP
        if result['success']:
            for row in result['records']:
                if row['CreatedAt'] is not None:    # ◄ phòng dòng thiếu giờ tạo
                    row['CreatedAt'] = _utc(row['CreatedAt'])    # ◄ gắn múi giờ UTC, như `list_notifications()`
            result['data'] = [tuple(r[c] for c in result['columns']) for r in result['records']]    # ◄ dựng lại `data` từ `records` đã sửa
            if result['result_sets']:
                result['result_sets'][0]['data'] = result['data']
        return result
```

**Dùng để làm gì.** Sau khi đăng nhập bằng mật khẩu, `src/main.py` gọi hàm này ở luồng nền rồi đưa kết quả cho `new_device_notice()` (`src/services/app_notices.py`). Nếu tên máy của phiên hiện tại chưa từng xuất hiện trong các lần đăng nhập trước, người dùng nhận thông báo "Đăng nhập trên thiết bị mới".

**Vì sao không dùng `list_login_sessions()`.** Hàm đó dành cho quản trị viên và nhận email làm tham số: ai gọi cũng đọc được lịch sử của tài khoản bất kỳ. Hàm này chỉ nhận token của phiên. Muốn đọc lịch sử của một tài khoản thì phải đang giữ token của một phiên thuộc chính tài khoản đó, nên người dùng thường chỉ đọc được lịch sử của mình.

**Độ dài của lịch sử.** Hàm đọc bảng `AuthSessions`, gồm cả phiên đã hết hạn và đã bị thu hồi. Tác vụ dọn phiên (`cleanup_expired_sessions()`) xóa phiên đã chết quá 30 ngày. Vì vậy một máy không đăng nhập hơn một tháng có thể bị coi là "thiết bị mới" ở lần đăng nhập kế tiếp. Thông báo khi đó thừa nhưng không sai: nó chỉ nhắc người dùng xem lại.

### Dòng 1784–1794 — `_otp_digest()`: "dấu vân tay" có khóa của một mã OTP

```python
    def _otp_digest(self, user_id, purpose, challenge_id, otp):    # ◄ đổi một mã OTP thành 32 byte để lưu và để so; mã gốc không bao giờ được lưu
        """
        Tạo HMAC-SHA256 từ user_id, purpose, challenge_id và otp.
        - user_id: ID của người dùng.
        - purpose: Mục đích của OTP.
        - challenge_id: ID của lần phát hành OTP.
        - otp: Mã OTP.
        """
        # UserId/purpose/challenge ngăn dùng mã của người/mục đích/lần phát hành khác.
        payload = '\x00'.join((user_id, purpose, challenge_id, otp)).encode()    # ◄ nối 4 chuỗi, ngăn nhau bằng ký tự NUL, rồi đổi ra byte UTF-8
        return hmac.new(_otp_hmac_key(), payload, hashlib.sha256).digest()    # ◄ HMAC-SHA256 với khóa bí mật -> đúng 32 byte, vừa cột CodeHash BINARY(32)
```

**HMAC là gì và vì sao dùng ở đây.** HMAC là phép băm có thêm một khóa bí mật: cùng dữ liệu nhưng khác khóa thì ra kết
quả khác, và không có khóa thì không tính lại được. Mã OTP ngắn, số khả năng ít hơn rất nhiều so với token phiên. Nếu
chỉ băm SHA-256 trần, người đọc được bảng `UserOTP` có thể băm thử lần lượt từng mã cho tới khi trùng. Với HMAC, họ còn
phải có `OTP_HMAC_KEY`, thứ nằm ở kho khóa bí mật phía máy trạm (`.env`, kho của máy, hoặc nhúng trong exe) chứ không nằm trong CSDL. Lớp bảo vệ này
chỉ có thật khi `OTP_HMAC_KEY` đã được đặt; xem lưu ý về khóa mặc định ở phần `_otp_hmac_key()` (dòng 279–296).

**Vì sao trộn thêm ba trường.** Cùng một mã OTP nhưng khác người dùng, khác mục đích hoặc khác lần phát hành sẽ cho ba
giá trị băm khác hẳn nhau. Chép dòng `UserOTP` của người này sang người khác, hay đem mã "quên mật khẩu" dùng cho một
mục đích khác, đều không qua được bước so. Ký tự NUL làm dấu ngăn vì `_text()` cấm NUL trong `purpose` và `otp`, còn
`user_id` đọc từ cột `Users.UserId` và `challenge_id` là chuỗi hex: không trường nào chứa được dấu ngăn, nên hai bộ giá
trị khác nhau (như `('ab', 'c')` và `('a', 'bc')`) không thể ghép ra cùng một chuỗi.

Khóa được đọc lại ở MỖI lần gọi. Đổi `OTP_HMAC_KEY` giữa lúc phát mã và lúc kiểm tra thì mã đang chờ không còn khớp
(người dùng phải xin mã mới).

### Dòng 1796–1817 — `update_otp_and_time_expired()`: kiểm tra đầu vào, đổi hạn dùng thành thời lượng

```python
    # ◄ lưu một mã OTP mới cho tài khoản (chỉ lưu dạng HMAC); sinh mã và gửi email là việc của nơi gọi
    def update_otp_and_time_expired(self, email, otp, time_expired, purpose='reset_password'):
        """
        Lưu mã OTP và thời gian hết hạn vào cơ sở dữ liệu.
        - email: email của người dùng.
        - otp: mã OTP.
        - time_expired: thời gian hết hạn của OTP (datetime có timezone), tính theo đồng hồ của máy này.
        - purpose: mục đích của OTP (mặc định là 'reset_password').
        - return: kết quả thành công hoặc thất bại.
        """
        # Kiểm tra và chuẩn hóa các tham số đầu vào: email, purpose, otp và time_expired. Nếu time_expired không phải là datetime có timezone, ném ValueError.
        email, purpose = _email(email), _text(purpose, 'Purpose', 100)  # ◄ email về chữ thường; purpose là chuỗi 1–100 ký tự (cột Purpose NVARCHAR(100))
        otp = _text(otp, 'OTP', 50, strip=False)            # ◄ mã dài 1–50 ký tự, giữ nguyên từng ký tự (strip=False: không cắt khoảng trắng)
        # ◄ hạn dùng phải là datetime "có múi giờ": có tzinfo VÀ tzinfo đó cho biết độ lệch so với UTC
        if not isinstance(time_expired, datetime) or time_expired.tzinfo is None or time_expired.utcoffset() is None:
            raise ValueError('Hạn OTP phải là datetime có timezone')
        # Chỉ gửi THỜI LƯỢNG còn lại (giây); mốc hết hạn do máy chủ SQL tự tính bằng đồng hồ của nó, vì bước kiểm
        # tra mã cũng so với đồng hồ đó. Gửi thẳng mốc giờ của máy này thì máy có đồng hồ lệch vài phút sẽ không xin
        # được mã (lỗi 51300) hoặc nhận mã gần như hết hạn. Chặn hai đầu để giá trị luôn vừa kiểu INT của SQL.
        ttl_seconds = int((time_expired - datetime.now(timezone.utc)).total_seconds())  # ◄ hạn trừ "bây giờ", cùng đồng hồ máy này: phần đồng hồ chạy sai tự triệt tiêu
        ttl_seconds = max(-1, min(ttl_seconds, 86400))      # ◄ chặn trong -1..86400; giá trị ngoài 1..900 sẽ bị SQL từ chối ở bước sau

        # Tạo challenge_id ngẫu nhiên để phân biệt các lần phát hành OTP khác nhau.
        challenge_id = uuid.uuid4().hex                     # ◄ 32 ký tự hex ngẫu nhiên, vừa cột ChallengeId VARCHAR(32); mỗi lần phát mã có một giá trị mới
```

Các phép kiểm tra ở đây nằm NGOÀI khối `try` (bắt đầu ở dòng 1818), nên email sai dạng, mã rỗng hay hạn dùng thiếu múi
giờ làm hàm NÉM `ValueError` thẳng ra nơi gọi.

**Vì sao đòi datetime có múi giờ.** Một `datetime` không múi giờ không nói được nó là giờ Việt Nam hay giờ UTC, và Python
cũng không cho trừ nó với `datetime.now(timezone.utc)` (ném `TypeError`). Có múi giờ thì phép trừ luôn đúng, dù nơi gọi
dùng giờ địa phương hay giờ UTC.

**Vì sao gửi thời lượng, không gửi mốc giờ.** `get_otp_for_reset_password()` trong `src/gui/login_gui.py` tính hạn là
"bây giờ + 10 phút" theo đồng hồ máy người dùng. Hàm này lấy hạn đó trừ đi "bây giờ" của cùng đồng hồ, nên máy chạy
nhanh hay chậm bao nhiêu thì kết quả vẫn khoảng 600 giây (599 là thường gặp, vì `int()` bỏ phần lẻ của giây). Bản trước
gửi thẳng mốc giờ: máy nhanh hơn máy chủ trên 5 phút, hoặc chậm từ 10 phút, thì không xin được mã quên mật khẩu (lỗi
51300).

**Vì sao chặn hai đầu.** Hạn cách xa nhiều năm đổi ra giây có thể vượt kiểu `INT` của SQL Server và thành lỗi tràn số khó
hiểu. Sau khi chặn, hạn đã qua thành `-1`, hạn quá xa thành `86400`; cả hai đều nhận đúng lỗi 51300.

### Dòng 1818–1850 — `update_otp_and_time_expired()`: thay mã cũ bằng mã mới trong một giao dịch

```python
        try:
            with self._transaction() as cursor:             # ◄ một giao dịch: kiểm tra hạn, xóa mã cũ, chèn mã mới cùng thành công hoặc cùng bị hủy
                user = self._lock_user(cursor, email)       # ◄ khóa ứng dụng + khóa dòng Users; trả UserId và AuthVersion hiện tại của tài khoản
                # Tạo digest từ user_id, purpose, challenge_id và otp để lưu vào cơ sở dữ liệu.
                digest = self._otp_digest(user['UserId'], purpose, challenge_id, otp)  # ◄ 32 byte HMAC; mã gốc KHÔNG đi xuống CSDL
                # Thực hiện truy vấn SQL để kiểm tra thời gian hết hạn, xóa các bản ghi OTP cũ và chèn bản ghi OTP mới vào bảng UserOTP.
                # Nếu thời lượng không hợp lệ (đã qua, hoặc quá 15 phút), ném lỗi 51300 với thông báo 'OTP expiration invalid'.
                cursor.execute("""
                    DECLARE @Ttl INT=?;                     -- ◄ số giây mã còn sống, do Python gửi xuống
                    IF @Ttl<=0 OR @Ttl>900                  -- ◄ chỉ nhận 1..900 giây (tối đa 15 phút)
                        THROW 51300,N'OTP expiration invalid',1;  -- ◄ sai thì hủy cả giao dịch; ERRORS đổi 51300 thành INVALID_OTP_EXPIRY
                    -- ◄ mốc hết hạn tính bằng đồng hồ MÁY CHỦ SQL: cùng đồng hồ với bước kiểm tra mã sau này
                    DECLARE @Expires DATETIME2(7)=DATEADD(SECOND,@Ttl,SYSUTCDATETIME());
                    DELETE dbo.UserOTP                      -- ◄ bỏ mã cũ cùng mục đích của người này (nếu có): xin mã mới thì mã trước hết hiệu lực
                    WHERE
                        UserId=?
                        AND Purpose=?;
                    INSERT dbo.UserOTP
                        (UserId,Purpose,ChallengeId,CodeHash,ExpiresAt,AuthVersion)  -- ◄ không nêu Attempts, ConsumedAt: chúng tự nhận 0 và NULL
                    OUTPUT                                  -- ◄ trả về dòng vừa chèn (mã lần phát hành và hạn dùng); không trả CodeHash
                        inserted.ChallengeId,
                        inserted.ExpiresAt
                    VALUES
                        (?,?,?,?,@Expires,?);
                    -- ◄ 8 giá trị cho 8 dấu ?, đúng thứ tự xuất hiện: 1 cho DECLARE, 2 cho DELETE, 5 cho INSERT
                    """, (ttl_seconds, user['UserId'], purpose, user['UserId'], purpose, challenge_id, digest, user['AuthVersion']))

                # Đọc kết quả từ con trỏ và trả về kết quả thành công với các bản ghi đã chèn vào.
                sets = self._read_sets(cursor)              # ◄ một tập kết quả: dòng OUTPUT (ChallengeId, ExpiresAt); đọc hết để lỗi muộn (nếu có) bật ra
            return self._success(sets, 'Đã lưu mã xác minh; gửi mã qua tầng nghiệp vụ.')  # ◄ nằm ngoài khối with: đã COMMIT rồi mới báo thành công
        except DatabaseError:                               # ◄ lỗi dữ liệu (ví dụ _lock_user() không tìm ra đúng một tài khoản) được NÉM tiếp ra ngoài, không đổi thành dict
            raise
        except Exception as exc: # pylint: disable=broad-except  # ◄ lỗi SQL (51300, BUSY...), hết lượt, mất kết nối -> dict lỗi; giao dịch đã ROLLBACK
            logger.error('Lỗi khi lưu mã OTP: %s', str(exc))
            return self._failure(exc)
```

**Ba việc, một giao dịch.** Lô lệnh SQL kiểm tra thời lượng, xóa mã cũ rồi chèn mã mới. Cả ba chạy dưới khóa của
`_lock_user()` và trong một giao dịch, nên hai yêu cầu "lấy mã" cùng lúc của một tài khoản được xử lý lần lượt, và nếu
đứt giữa chừng thì mã cũ còn nguyên. Khóa chính của `UserOTP` là `(UserId, Purpose)`: mỗi người chỉ có MỘT mã đang chờ
cho mỗi mục đích. Dòng mới bắt đầu lại với `Attempts = 0`, và ghi kèm `AuthVersion` của tài khoản tại lúc phát mã (số
này được so lại ở `verify_and_consume_otp()`).

**Hạn dùng chỉ phụ thuộc đồng hồ của máy chủ SQL.** Máy chủ nhận số giây, tự cộng vào `SYSUTCDATETIME()` để ra
`ExpiresAt`. `verify_and_consume_otp()` cũng so `ExpiresAt` với `SYSUTCDATETIME()`, nên lúc ghi và lúc kiểm tra dùng chung
một đồng hồ. Mã 10 phút sống đúng khoảng 10 phút, dù đồng hồ máy người dùng sai bao nhiêu. Đã kiểm tra đoạn điều kiện
trên SQL Server:

| `@Ttl` (giây) | Kết quả |
|---|---|
| 1, 600, 900 | Được nhận |
| 0, -1, 901, 86400 | `THROW 51300` → `INVALID_OTP_EXPIRY` ("Hạn OTP phải ở tương lai và không quá 15 phút.") |

Với phần mềm hiện tại (luôn xin 10 phút), lỗi 51300 không còn là dấu hiệu đồng hồ lệch. Gặp nó thì xem nơi gọi đang truyền
`time_expired` bằng bao nhiêu.

**Kết quả và lỗi.**
- Thành công: `result['records'][0]` là `{'ChallengeId': ..., 'ExpiresAt': ...}`; `ExpiresAt` là giờ UTC không mang
  nhãn múi giờ (hàm này không gọi `_utc()`). Nơi gọi hiện chỉ xem `success`.
- Hàm KHÔNG gửi email. Sau khi nhận `success`, `get_otp_for_reset_password_in_thread()` (`src/gui/login_gui.py`) mới
  gửi mã gốc cho người dùng. Gửi thư thất bại thì dòng `UserOTP` vẫn nằm lại cho tới khi hết hạn; không ai biết mã đó
  nên nó vô hại.
- Email không ứng với đúng một tài khoản: `_lock_user()` ném `DatabaseError`, và nhánh `except DatabaseError: raise`
  đưa ngoại lệ đó ra ngoài. Đây là chỗ hàm này khác `change_role_user()` hay `create_session_by_email()` (hai hàm đó
  đổi mọi lỗi thành dict). Màn hình quên mật khẩu tránh trường hợp này bằng cách gọi `get_username()` trước.

### Dòng 1852–1857 — `get_otp_and_expired_time()`: tên hàm cũ, cố ý luôn báo lỗi

```python
    def get_otp_and_expired_time(self, email, purpose='reset_password'):    # ◄ giữ lại tên của cách làm cũ CHỈ để báo lỗi cho rõ
        """
        API cũ trả plaintext OTP đã bỏ. Dùng verify_and_consume_otp để so mã.
        Không trả một cấu trúc khác dưới cùng tên vì caller cũ có thể xác thực sai.
        """
        # ◄ luôn ném lỗi: CSDL không còn giữ OTP ở dạng đọc được (plaintext) nên không có gì để trả
        raise DatabaseError('Không đọc OTP plaintext; chuyển sang verify_and_consume_otp(email, otp, purpose)')
```

Cách làm cũ là đọc mã OTP từ CSDL về rồi so ở giao diện; muốn vậy CSDL phải lưu mã ở dạng đọc được. Nay CSDL chỉ có
HMAC nên việc so phải diễn ra trong `verify_and_consume_otp()`. Hàm không bị xóa hẳn có lý do: nếu còn đoạn mã cũ nào
gọi tên này, nó sẽ dừng ngay với một câu chỉ đường, thay vì nhận về một cấu trúc dữ liệu khác rồi so sánh sai mà không
ai hay. Hiện không nơi nào trong `src/` gọi hàm này.

### Dòng 1859–1886 — `verify_and_consume_otp()`: khóa tài khoản, tìm mã còn dùng được

```python
    def verify_and_consume_otp(self, email, otp, purpose='reset_password'):    # ◄ "mã người dùng gõ có đúng không?"; đúng thì đánh dấu đã dùng luôn
        """
        So mã constant-time, tối đa 5 lần thử, hết hạn hoặc dùng rồi thì từ chối.
        Kết quả chứa UserId/AuthVersion để tầng nghiệp vụ thực hiện đúng hành động.
        Đầu vào purpose phải do endpoint quyết định, không tin client tự chọn.
        Khi hành động sau thất bại, yêu cầu mã mới; OTP đã dùng không được phục hồi.
        """
        # Kiểm tra và chuẩn hóa các tham số đầu vào:
        email, purpose = _email(email), _text(purpose, 'Purpose', 100)    # ◄ chuẩn hóa y như lúc lưu mã, để HMAC tính lại ra cùng giá trị
        otp = _text(otp, 'OTP', 50, strip=False)    # ◄ mã người dùng gõ: chuỗi 1–50 ký tự, không tự cắt khoảng trắng
        try:
            with self._transaction() as cursor:    # ◄ đọc mã, so, ghi số lần thử: tất cả trong MỘT giao dịch
                user = self._lock_user(cursor, email)    # ◄ giữ khóa: các lần thử cùng lúc phải xếp hàng, không chạy song song được
                # Truy vấn cơ sở dữ liệu để lấy ChallengeId, CodeHash và AuthVersion từ bảng UserOTP với các điều kiện: UserId, Purpose, ConsumedAt là NULL, ExpiresAt lớn hơn thời gian hiện tại và Attempts nhỏ hơn 5.
                cursor.execute("""
                    SELECT
                        ChallengeId,    -- ◄ mã của lần phát hành, cần để tính lại HMAC
                        CodeHash,    -- ◄ HMAC 32 byte đã lưu lúc phát mã
                        AuthVersion    -- ◄ số phiên bản xác thực của tài khoản tại lúc phát mã
                    FROM dbo.UserOTP
                    WITH(UPDLOCK,HOLDLOCK)    -- ◄ khóa dòng OTP tới hết giao dịch: giữa lúc so và lúc ghi không ai sửa hay thay được nó
                    WHERE
                        UserId=?
                        AND Purpose=?
                        AND ConsumedAt IS NULL    -- ◄ (1) chưa được dùng
                        AND ExpiresAt>SYSUTCDATETIME()    -- ◄ (2) chưa hết hạn, theo đồng hồ máy chủ SQL
                        AND Attempts<5    -- ◄ (3) chưa bị thử đủ 5 lần
                    """, (user['UserId'], purpose))    # ◄ tìm theo UserId của dòng tài khoản ĐANG BỊ KHÓA, không theo chuỗi email người dùng gõ
```

Trong ứng dụng, `purpose` luôn là giá trị mặc định `'reset_password'`, ở cả lúc lưu lẫn lúc kiểm tra. Câu thứ ba của
docstring là lời dặn cho người mở rộng: khi có thêm mục đích khác (xác minh email, xác nhận thao tác...), mã gọi phải TỰ
quyết định `purpose` theo chức năng đang chạy, không lấy nó từ dữ liệu người dùng gửi lên. Nếu không, mã cấp cho việc
này có thể bị đem dùng cho việc khác.

### Dòng 1888–1916 — `verify_and_consume_otp()`: so mã, đếm lần thử, đánh dấu đã dùng

```python
                # Đọc kết quả từ con trỏ và kiểm tra xem có bản ghi nào hay không. Nếu không có bản ghi hoặc AuthVersion không khớp, trả về lỗi INVALID_OTP.
                sets = self._read_sets(cursor)
                rows = sets[0]['records'] if sets else []    # ◄ nhiều nhất một dòng, vì khóa chính của bảng là (UserId, Purpose)

                # ◄ không có mã nào dùng được, HOẶC tài khoản đã đổi thông tin bảo mật (AuthVersion tăng) sau lúc phát mã
                if not rows or rows[0]['AuthVersion'] != user['AuthVersion']:
                    # ◄ return giữa khối with: chưa ghi gì, giao dịch vẫn được chốt và kết nối vẫn được đóng
                    return _error('INVALID_OTP', 'Mã xác minh không hợp lệ hoặc hết hạn.')

                # Lấy bản ghi đầu tiên và tạo digest từ user_id, purpose, challenge_id và otp để so sánh với CodeHash trong cơ sở dữ liệu.
                row = rows[0]
                # ◄ tính HMAC của mã NGƯỜI DÙNG GÕ, với cùng UserId, cùng purpose và ChallengeId đọc từ dòng đã lưu
                expected = self._otp_digest(user['UserId'], purpose, row['ChallengeId'], otp)
                # So sánh constant-time giữa expected và CodeHash trong cơ sở dữ liệu để tránh timing attack.
                valid = hmac.compare_digest(expected, bytes(row['CodeHash']))    # ◄ so hai chuỗi 32 byte theo "thời gian hằng định"; True = mã đúng
                # Lần thử nào cũng tăng Attempts (đúng hay sai). Mã ĐÚNG thì ghi thêm ConsumedAt = đã dùng, để mã
                # không dùng lại được; mã SAI thì giữ nguyên ConsumedAt (NULL) và chỉ mất một lượt thử.
                cursor.execute("""
                    UPDATE dbo.UserOTP
                    SET
                        Attempts=Attempts+1,    -- ◄ lần thử nào cũng bị đếm, dù mã đúng hay sai
                        -- Mã đúng (?=1): đánh dấu đã dùng; mã sai: giữ nguyên
                        ConsumedAt= CASE    -- ◄ giá trị mới của cột tùy theo mã đúng hay sai
                                    WHEN ?=1    -- ◄ tham số là int(valid): bằng 1 khi mã ĐÚNG
                                    THEN SYSUTCDATETIME()    -- ◄ mã đúng -> ghi thời điểm sử dụng: từ nay mã này không dùng lại được
                                    ELSE ConsumedAt    -- ◄ mã sai -> giữ nguyên (vẫn NULL): người dùng còn được thử tiếp
                                    END
                    WHERE
                        UserId=?
                        AND Purpose=?
                    """, (int(valid), user['UserId'], purpose))    # ◄ int(True) là 1, int(False) là 0
                self._read_sets(cursor)    # ◄ đọc hết phản hồi để lỗi (nếu có) bật ra TRƯỚC khi giao dịch được chốt
```

### Dòng 1918–1930 — `verify_and_consume_otp()`: báo kết quả sau khi giao dịch đã chốt

```python
            # Mã sai: giao dịch ở trên đã ghi nhận một lượt thử; trả lỗi chung (không nói rõ sai hay hết hạn).
            if not valid:    # ◄ dòng này nằm NGOÀI khối with: giao dịch đã COMMIT, lần thử sai ĐÃ được ghi lại
                return _error('INVALID_OTP', 'Mã xác minh không hợp lệ hoặc hết hạn.')    # ◄ cùng một câu cho mọi lý do thất bại

            result = self._success(message='Đã xác minh và sử dụng mã.')    # ◄ dict thành công, phần data rỗng
            # ◄ ba khóa thêm cho bước nghiệp vụ kế tiếp: làm trên đúng tài khoản, đúng phiên bản xác thực, đúng mục đích
            result.update(user_id=user['UserId'], auth_version=user['AuthVersion'], purpose=purpose)
            return result

        except DatabaseError:    # ◄ như ở hàm lưu mã: không tìm ra đúng một tài khoản -> NÉM DatabaseError ra ngoài
            raise
        except Exception as exc: # pylint: disable=broad-except    # ◄ lỗi SQL, BUSY, hết lượt, mất kết nối -> dict lỗi; giao dịch đã ROLLBACK
            logger.error('Lỗi khi xác minh mã OTP: %s', str(exc))
            return self._failure(exc)
```

**Đúng và sai khác nhau ở cột `ConsumedAt`.** Biểu thức `CASE WHEN ?=1` nhận tham số `int(valid)`:

| Mã người dùng gõ | `Attempts` | `ConsumedAt` | Hàm trả về |
|---|---|---|---|
| Đúng | tăng 1 | ghi giờ hiện tại (mã coi như đã dùng) | `success=True` kèm `user_id`, `auth_version`, `purpose` |
| Sai | tăng 1 | giữ nguyên `NULL` | `INVALID_OTP` |

Ghi `ConsumedAt` cho mã đúng để không ai dùng lại được mã đó. Mã sai mà cũng ghi thì người dùng gõ nhầm một lần là mất mã.
Hai dòng chú thích 1389–1390 trong mã nói đúng điều này.

**Các chốt bảo vệ gộp lại.** Một mã OTP chỉ được chấp nhận khi qua đủ các chốt sau:
1. CSDL chỉ giữ HMAC của mã; so khớp bằng cách tính lại HMAC từ thứ người dùng gõ.
2. Mã thuộc đúng người, đúng mục đích, đúng lần phát hành (ba trường trộn trong `_otp_digest()`).
3. Còn hạn theo đồng hồ máy chủ SQL (hạn không bao giờ dài quá 15 phút).
4. Mỗi mã được thử tối đa 5 lần. Sau lần thứ 5, điều kiện `Attempts<5` loại dòng đó: gõ đúng cũng bị từ chối, phải xin
   mã mới.
5. Dùng một lần: mã đúng lập tức có `ConsumedAt`, lần gọi sau không tìm thấy dòng nào nữa.
6. Tài khoản chưa đổi gì về bảo mật từ lúc phát mã (`AuthVersion` của dòng OTP bằng `AuthVersion` hiện tại). Đổi mật
   khẩu, khóa tài khoản, đổi quyền, đổi email hay "thu hồi mọi phiên" đều làm mã đang chờ mất hiệu lực.

**Vì sao câu trả lời "mã sai" nằm ngoài khối `with`.** Lần thử sai phải được GHI LẠI thì giới hạn 5 lần mới có nghĩa.
Dòng 1919–1920 chỉ chạy sau khi khối `with` kết thúc bình thường, tức phép `Attempts+1` đã được COMMIT. Nếu thay bằng
`raise` bên trong khối `with`, giao dịch sẽ ROLLBACK, số lần thử quay về như cũ, và ai cũng đoán được vô hạn lần. Toàn
bộ việc đọc, so, ghi diễn ra dưới khóa của `_lock_user()` và khóa dòng `UPDLOCK, HOLDLOCK`, nên gửi nhiều lần đoán song
song cũng không lách được phép đếm, và hai yêu cầu cùng gõ đúng một mã thì chỉ một yêu cầu thành công.

**So sánh "thời gian hằng định" (constant-time).** Phép `==` trên hai chuỗi byte dừng ngay ở byte khác nhau đầu tiên,
nên thời gian trả lời hé lộ hai chuỗi giống nhau được bao nhiêu byte đầu; đo đủ nhiều lần, kẻ tấn công dò dần ra giá
trị đúng (tấn công đo thời gian). `hmac.compare_digest()` luôn so hết chiều dài nên thời gian không phụ thuộc nội dung.
`bytes(...)` đổi giá trị cột `CodeHash` về đúng kiểu `bytes`; với pyodbc 5.2.0 cột `BINARY(32)` vốn đã là `bytes` (đo
trên máy phát triển ngày 2026-12-25), lệnh đổi chỉ để chắc chắn khi trình điều khiển trả kiểu khác như `bytearray`.

**Sau khi hàm trả thành công.** Màn hình quên mật khẩu (`update_password_for_user_in_thread()` trong
`src/gui/login_gui.py`) chuyển `user_id` và `auth_version` cho `update_password_user()`. Kiểm tra OTP không làm đổi
`AuthVersion`, nên con số này vẫn khớp, trừ khi tài khoản vừa bị sửa ở nơi khác (khi đó kết quả là `AUTH_CHANGED`).
Câu cuối của docstring cần được hiểu đúng: mã đã dùng là mất. Nếu bước đặt mật khẩu thất bại sau đó (CSDL lỗi, hay mật
khẩu mới bị `_text()` từ chối vì dài quá 1024 đơn vị UTF-16), người dùng phải xin mã mới. Vì vậy mọi kiểm tra đối với
mật khẩu mới phải làm TRƯỚC khi gọi hàm này; `reset_password()` trong `src/gui/login_gui.py` đã kiểm tra độ dài mật khẩu
trước khi gửi yêu cầu.

**Lưu ý.**
- Mọi lý do thất bại (sai mã, hết hạn, đã dùng, quá 5 lần, tài khoản đã đổi) dùng chung một câu "Mã xác minh không hợp
  lệ hoặc hết hạn.", để người thử không biết mình sai ở đâu.
- Riêng email không ứng với đúng một tài khoản thì hàm NÉM `DatabaseError` (từ `_lock_user()`) chứ không trả
  `INVALID_OTP`. Nơi gọi phải kiểm tra tài khoản tồn tại trước, như màn hình quên mật khẩu đang làm bằng
  `get_username()`.
- Email sai dạng, mã rỗng hoặc dài quá 50 ký tự làm hàm NÉM `ValueError` (ba phép kiểm tra đầu nằm ngoài `try`).
- Khi không có dòng OTP nào dùng được, hàm không ghi gì cả: không có gì để đếm lần thử.

### Dòng 1932–1938 — Khối chạy thử khi mở thẳng tệp

```python
if __name__ == '__main__':    # ◄ chỉ đúng khi chạy thẳng tệp này; khi tệp được import (cách phần mềm vẫn dùng) thì khối này bị bỏ qua
    # Chạy một số kiểm tra cơ bản để xác minh chức năng của DatabaseService.
    # Thông số kết nối lấy từ cấu hình của máy (.env hoặc hộp thoại cấu hình), không viết trong mã nguồn.
    from services.db_config import DatabaseSettings  # pylint: disable=import-outside-toplevel    # ◄ nạp tại chỗ: chỉ cần khi chạy thử
    service = MyDatabase.from_settings(DatabaseSettings.load())    # ◄ dựng đối tượng từ cấu hình kết nối đã lưu trên máy
    # Thử đăng nhập cục bộ với email và mật khẩu giả định.
    login_result = service.login_local('test@example.com', 'password123')    # ◄ gọi thử một lần đăng nhập với tài khoản mẫu; kết quả không được in ra
```

Muốn chạy thẳng tệp (`python src/services/database_service.py`) thì phải bỏ dấu chú thích ở ba dòng 16–18 để Python tìm
thấy các gói `core`, `services`, `utils`. `DatabaseSettings.load()` ném lỗi nếu máy chưa có cấu hình kết nối hợp lệ. Khối
này gọi vào CSDL thật đang được cấu hình, và vì không có lệnh `print` nào nên chạy xong không thấy gì; cần xem kết quả
thì thêm `print(login_result)`. Email và mật khẩu ở dòng 1938 là giá trị mẫu, không phải tài khoản thật.

**Tóm tắt luồng chạy**

- Khởi động: `src/main.py` gọi `MyDatabase.from_settings(...)` một lần (và gọi lại khi người dùng lưu cấu hình kết nối
  mới). `__init__()` chỉ dựng chuỗi kết nối và bộ đếm lượt, chưa nối tới SQL Server. Đối tượng này được trao cho các
  trang, cho `DatabaseAuthAdapter` (`src/services/auth_adapter.py`) và cho các tác vụ lập lịch.
- Mỗi lời gọi hàm công khai đi cùng một đường: kiểm tra đầu vào bằng `_text()`, `_email()`, `_who()`, `_positive()` (sai
  thì ném `ValueError`) → `_call()` cho stored procedure, hoặc `_execute_query()` / `with self._transaction()` cho SQL
  viết tay → `_cursor()` của lớp cha xin lượt, mở kết nối, chạy, COMMIT hoặc ROLLBACK, đóng kết nối → `_read_sets()` →
  `_success()` hoặc `_failure()` trả dict.
- Đăng nhập bằng mật khẩu (do `auth_adapter.py` điều phối): `get_password_salt_password_privilege_user()` → so mật khẩu
  ở Python → `record_local_login()` → `create_session_by_email()` → `get_user_by_session()` để xác nhận phiên vừa cấp.
- Đăng nhập bằng Google: `resolve_or_register_external_user()` → `create_session_by_email()` → `get_user_by_session()`.
- Mở lại phần mềm với phiên đã ghi nhớ: `get_user_by_session(token)`. Đăng xuất, hoặc thoát phần mềm khi phiên không
  được ghi nhớ: `revoke_session(token)`.
- Quên mật khẩu (`src/gui/login_gui.py`): `get_username()` → `update_otp_and_time_expired()` → phần mềm gửi mã qua
  email → `verify_and_consume_otp()` → `update_password_user(..., expected_auth_version=...)`. `usp_User_SetPassword`
  tăng `AuthVersion`, nên mọi phiên và mọi OTP cũ của tài khoản mất hiệu lực.
- Quản trị tài khoản (`src/gui/home_window.py`): `get_information_all_user()`, `create_new_user()`, `activate_user()`,
  `change_role_user()`, `delete_account()`, `revoke_all_sessions_by_email()`, `update_password_user()`,
  `link_google_account()`.
- Theo lịch, khi Admin đã bật tác vụ: `cleanup_expired_sessions()` xóa các phiên chết quá 30 ngày.

**Lưu ý khi sửa tệp này**

- Thêm hoặc sửa stored procedure: khai báo nó trong `PROCEDURES` với đúng tên tham số, truyền giá trị cho `_call()`
  đúng thứ tự đó, và thêm mọi số lỗi `THROW` mới vào `ERRORS` (thiếu thì người dùng chỉ thấy `DATABASE_ERROR`). Đừng
  gọi procedure ghi dữ liệu bên trong `with self._transaction()` (lỗi 51102), và đừng gọi một hàm CSDL khác của lớp
  khi đang ở trong khối đó (lỗi `REENTRANT_CALL`); hãy dùng tiếp `cursor` đang có.
- Bộ điều kiện "phiên còn sống" được viết ở ba nơi: `get_user_by_session()`, `list_sessions_by_email()` và
  `docs/database/41_proc_chatbot_resolve_session.sql`. Sửa một nơi thì sửa cả ba. Câu SQL viết tay nào đổi thông tin
  bảo mật của tài khoản cũng phải đi qua `_lock_user()` và tăng `AuthVersion`, nếu không phiên cũ và OTP cũ vẫn sống.
- Đừng đổi cách tính `_token_hash()` và `_otp_digest()` (hàm băm, thứ tự các trường, dấu ngăn) trên hệ thống đang chạy:
  mọi token đã cấp sẽ không còn tìm thấy (tất cả bị đăng xuất) và OTP đang chờ không còn khớp. Trong
  `verify_and_consume_otp()`, giữ câu trả lời "mã sai" ở NGOÀI khối `with` để lần thử sai được COMMIT.
- Giữ nguyên bộ 7 khóa của dict kết quả và THỨ TỰ CỘT của các hàm mà nơi khác đọc theo vị trí:
  `get_password_salt_password_privilege_user()` và `get_user_by_session()` (`src/services/auth_adapter.py` đọc `row[0]`,
  `row[1]`...) và `get_information_all_user()` (`src/gui/home_window.py` đọc `values[0]` tới `values[6]`): thêm cột thì
  thêm vào CUỐI. Riêng `usp_User_LoginExternal` phải trả ĐÚNG 10 cột theo đúng thứ tự, vì `auth_adapter.py` bung dòng
  kết quả ra 10 biến; thừa hay thiếu một cột là đăng nhập Google hỏng.
