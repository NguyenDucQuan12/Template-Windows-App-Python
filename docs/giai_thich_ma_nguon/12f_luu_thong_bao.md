# Lưu thông báo vào CSDL và các thông báo phần mềm tự tạo

Hai tệp ở đây bổ sung cho kho thông báo trong bộ nhớ ([12c_dich_vu_thong_bao.md](12c_dich_vu_thong_bao.md)). Tệp thứ nhất giữ cho thông báo không mất khi thoát phần mềm: nó ghi thông báo của chuông vào bảng `dbo.UserNotifications`, nạp lại lúc đăng nhập, và nhận thông báo do máy khác gửi tới. Tệp thứ hai là danh sách ngắn các thông báo do chính phần mềm tạo ra, ví dụ "đã cập nhật lên phiên bản mới".

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/notification_store.py`](../../src/services/notification_store.py) | 334 | Luồng nền `NotificationStore`: nối kho thông báo trong bộ nhớ với bảng `dbo.UserNotifications` cho tài khoản đang đăng nhập |
| [`src/services/app_notices.py`](../../src/services/app_notices.py) | 346 | Năm thông báo phần mềm tự tạo: dựng nội dung, mã chống lặp; nhật ký phiên bản `UpdateJournal` |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Tài liệu liên quan:

| Nội dung | Tài liệu |
|---|---|
| Cách dùng, cấu hình, xử lý sự cố (không đi vào mã) | [HUONG_DAN_THONG_BAO.md](../HUONG_DAN_THONG_BAO.md), mục 4 và 5 |
| Kho trong bộ nhớ `NotificationCenter`, hàm `restore()` | [12c_dich_vu_thong_bao.md](12c_dich_vu_thong_bao.md) |
| Các hàm CSDL `save_notification()`, `list_notifications()`, `send_notification()`... | [12a_database_service.md](12a_database_service.md), dòng 1499–1782 |
| Bảng `dbo.UserNotifications` (script `08_table_user_notifications.sql`) | [19a_sql_co_so_va_bang.md](19a_sql_co_so_va_bang.md) |
| Nơi bật, tắt và nơi gọi trong `src/main.py` | [05_main.md](05_main.md), dòng 335–455 và 683–712 |

---

## `src/services/notification_store.py`

**Vai trò.** `NotificationCenter` chỉ nằm trong bộ nhớ: thoát phần mềm là mất hết thông báo. `NotificationStore` là một luồng nền đứng giữa kho đó và CSDL. `src/main.py` tạo một đối tượng mới sau mỗi lần đăng nhập (`_start_notifications()`) và dừng nó khi đăng xuất hoặc thoát (`_stop_notifications()`). Trang và tác vụ không gọi lớp này; chúng cứ ghi vào kho bằng `context.notifications.add(...)` như trước.

**Bốn việc của luồng nền**

| Việc | Khi nào | Hàm | Hàm CSDL được gọi |
|---|---|---|---|
| Nạp thông báo đã lưu vào kho | Một lần, ngay sau khi đăng nhập | `_load()` | `list_notifications()` |
| Ghi thay đổi của kho xuống CSDL | Mỗi khi kho đổi (sau 0,2 giây gom việc) | `_flush()` | `save_notification()`, `mark_notifications_read()` |
| Lấy phần do máy khác ghi | Mỗi 30 giây hỏi nhanh; mỗi 10 phút đọc lại toàn bộ | `_poll()` | `list_notifications()` |
| Xóa thông báo quá 30 ngày | Lúc đăng nhập và mỗi 24 giờ | `_purge()` | `purge_notifications()` |

**Ba ý cần nắm trước khi đọc từng dòng**

1. **Bản ghi nhớ `_saved`.** Luồng nền giữ một từ điển "thông báo này đã nằm trong CSDL với nội dung gì, đã đọc chưa". Mỗi lần kho đổi, `_flush()` so kho với từ điển đó và chỉ ghi phần khác. Khi `_poll()` đưa một thông báo từ CSDL vào kho, nó ghi vào từ điển TRƯỚC, nên sự kiện do chính việc đó sinh ra không làm `_flush()` ghi ngược thông báo ấy trở lại CSDL.
2. **Hai loại thất bại.** CSDL chưa có bảng (`_StoreUnavailable`): ngủ 10 phút rồi thử lại, để tính năng tự bật khi quản trị viên chạy script. CSDL bận hoặc mất mạng (`_StoreBusy`): thử lại sau 30 giây, rồi 60, 120, 240, tối đa 300 giây. Trong cả hai trường hợp chuông vẫn chạy với thông báo trong bộ nhớ.
3. **Cổng ghi `_gate`.** Mọi lượt ghi của luồng nền vào kho đi qua `_publish()`, hàm này giữ khóa `_gate` và từ chối ghi khi đã có lệnh dừng. `stop()` cũng giữ khóa đó khi bật cờ dừng. Nhờ vậy, sau khi `stop()` trả về, không còn thông báo nào của tài khoản cũ lọt vào kho của người đăng nhập sau.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–19 | Bốn việc của luồng nền; ai không cần gọi lớp này |
| Import, logger, kiểu `_Content` | 20–34 | Nạp kho thông báo và ba hằng số mặc định |
| `_StoreUnavailable`, `_StoreBusy`, `_local_time()` | 37–52 | Hai loại thất bại; đổi giờ UTC của CSDL sang giờ máy này |
| `notification_from_row()`, `_content()` | 55–72 | Một dòng của CSDL thành `Notification`; phần nội dung dùng để so |
| `NotificationStore`: hằng số | 75–95 | Các chu kỳ và khoảng chờ |
| `__init__()` | 97–122 | Tham số, cờ, khóa, các mốc thời gian |
| `supported()`, `running`, `start()` | 124–146 | Dịch vụ CSDL có hỗ trợ không; tạo luồng nền |
| `stop()`, `_on_center_event()`, `_publish()` | 148–177 | Dừng và ghi nốt; đánh thức luồng nền; cổng ghi vào kho |
| `_run()` | 179–215 | Vòng lặp của luồng nền |
| `_check()`, `_remember_position()` | 217–233 | Đổi kết quả CSDL thành lỗi; nhớ mốc của lần hỏi |
| `_load()` | 235–251 | Nạp lịch sử lúc đăng nhập |
| `_flush()` | 253–280 | Ghi phần thay đổi của kho xuống CSDL |
| `_poll()` | 282–314 | Lấy phần thay đổi do máy khác ghi |
| `_purge()` | 316–334 | Xóa thông báo quá hạn giữ |

### Dòng 1–19 — Docstring đầu tệp

```python
"""
Lưu thông báo của chuông vào CSDL (bảng dbo.UserNotifications) và đồng bộ giữa các máy.

Kho thông báo (services.notification_service.NotificationCenter) chỉ nằm trong bộ nhớ. NotificationStore đứng
giữa kho và CSDL, chạy ở MỘT luồng nền trong lúc có người đăng nhập:

    đăng nhập      nạp thông báo còn trong hạn giữ của tài khoản vào kho (không dội bong bóng)
    kho thay đổi   ghi phần thay đổi xuống CSDL: thông báo mới, nội dung mới, trạng thái đã đọc
    định kỳ        hỏi CSDL phần thay đổi do MÁY KHÁC ghi (thông báo người khác gửi tới bằng
                   db.send_notification, thông báo đã đọc ở máy khác) rồi đưa vào kho; thỉnh thoảng đọc
                   lại toàn bộ để bù những thay đổi mà lượt hỏi nhanh có thể bỏ sót
    mỗi ngày       xóa thông báo đã quá hạn giữ (NOTIFICATION_KEEP_DAYS ngày)

Trang và tác vụ KHÔNG gọi lớp này. Cứ ghi vào kho như trước (context.notifications.add(...)); thông báo có
persist=True (mặc định) được lưu, persist=False thì chỉ nằm trong bộ nhớ.

CSDL chưa có bảng (chưa chạy docs/database/08_table_user_notifications.sql) hoặc đang mất kết nối: chuông vẫn
chạy với thông báo trong bộ nhớ, lớp này tự thử lại sau; không bao giờ làm sập hay làm treo phần mềm.
"""
```

Hai câu cuối của docstring là ràng buộc thiết kế: lớp này không được làm sập hay làm treo phần mềm. Vì vậy mọi truy vấn chạy ở luồng nền, và mọi lỗi đều kết thúc bằng "thử lại sau".

### Dòng 20–34 — Import, logger và kiểu `_Content`

```python
from __future__ import annotations  # ◄ giữ chú thích kiểu ở dạng chuỗi, không tính lúc nạp tệp

import logging  # ◄ ghi nhật ký
import threading  # ◄ `Thread` (luồng nền), `Event` (cờ báo hiệu), `Lock` (khóa cổng ghi)
import time  # ◄ `time.monotonic()`: đồng hồ chỉ tăng, dùng để hẹn các mốc hỏi lại
from datetime import datetime, timedelta  # ◄ giờ tạo của thông báo; `timedelta` cho khoảng lùi mốc
from typing import Any, Callable, Dict, List, Optional, Tuple  # ◄ các kiểu dùng trong chú thích

from services.notification_service import SEVERITIES, Notification, NotificationCenter  # ◄ kho thông báo và kiểu `Notification`; tệp này không nhập gì từ giao diện
# ◄ ba giá trị mặc định: chu kỳ hỏi CSDL (30 giây), hạn giữ (30 ngày), số thông báo nạp tối đa (200)
from utils.constants import NOTIFICATION_DB_POLL_SECONDS, NOTIFICATION_KEEP_DAYS, NOTIFICATION_MAX_ITEMS

logger = logging.getLogger(__name__)  # ◄ bộ ghi nhật ký mang tên `services.notification_store`

# Nội dung đã ghi xuống CSDL của một thông báo: (tiêu đề, nội dung, mức độ, nhãn)
_Content = Tuple[str, str, str, str]  # ◄ bốn phần quyết định một thông báo có cần ghi lại hay không
```

Tệp không nhập `MyDatabase`. Dịch vụ CSDL được truyền vào qua tham số `database`, nên kiểm thử thay nó bằng một lớp giả lập có bốn hàm cùng tên (xem `FakeNotificationDatabase` trong `tests/test_notification_store.py`).

### Dòng 37–52 — Hai loại thất bại và `_local_time()`

```python
class _StoreUnavailable(Exception):  # ◄ ném khi dịch vụ CSDL trả mã `NOTIFICATIONS_UNAVAILABLE`
    """CSDL chưa có (hoặc chưa cấp quyền) bảng dbo.UserNotifications."""


class _StoreBusy(Exception):  # ◄ ném với mọi lỗi khác của CSDL
    """Không hỏi được CSDL lúc này (mất mạng, máy chủ bận): thử lại sau."""


def _local_time(value: Any) -> Optional[datetime]:  # ◄ CSDL lưu giờ UTC; kho thông báo dùng giờ địa phương không kèm múi giờ
    """Giờ UTC đọc từ CSDL -> giờ của máy này, không kèm múi giờ (dạng mà kho thông báo dùng)."""
    if not isinstance(value, datetime):  # ◄ NULL hoặc kiểu lạ
        return None  # ◄ nơi gọi tự chọn giá trị thay thế
    try:
        return value.astimezone().replace(tzinfo=None)  # ◄ `astimezone()` không tham số: đổi sang múi giờ của máy này; rồi bỏ thông tin múi giờ
    except (OSError, OverflowError, ValueError):  # ◄ năm quá nhỏ hoặc quá lớn làm Windows từ chối đổi giờ
        return value.replace(tzinfo=None)  # ◄ giữ nguyên con số, còn hơn là mất thông báo
```

Ví dụ trên máy ở múi giờ +7: CSDL trả `2026-12-26 02:00:00+00:00`, hàm trả `2026-12-26 09:00:00` (không kèm múi giờ). Đây là chiều ngược của phép đổi trong `save_notification()`.

### Dòng 55–72 — `notification_from_row()` và `_content()`

```python
def notification_from_row(row: Dict[str, Any]) -> Optional[Notification]:  # ◄ hàm công khai, được kiểm thử trực tiếp
    """Một dòng của db.list_notifications() -> Notification (None nếu dòng không hợp lệ)."""
    # ◄ thiếu nguồn hoặc mã thì không tạo được khóa của thông báo
    if not isinstance(row, dict) or not row.get("Source") or not row.get("SourceId"):
        return None  # ◄ nơi gọi bỏ qua dòng này
    severity = str(row.get("Severity") or "info")  # ◄ NULL thành "info"
    return Notification(  # ◄ cùng kiểu dữ liệu mà mọi nguồn khác đưa vào kho
        notification_id=str(row["SourceId"]),  # ◄ cột `SourceId` chính là `notification_id` của kho
        title=str(row.get("Title") or "(không có tiêu đề)"),
        body=str(row.get("Body") or ""),
        severity=severity if severity in SEVERITIES else "info",  # ◄ mức độ lạ (do bản phần mềm mới hơn ghi) thành "info"
        kind=str(row.get("Kind") or ""),
        created_at=_local_time(row.get("CreatedAt")) or datetime.now(),  # ◄ thiếu giờ tạo thì lấy bây giờ
        read=row.get("ReadAt") is not None,  # ◄ có `ReadAt` nghĩa là đã đọc
        source=str(row["Source"]))  # ◄ cột `Source`: "local", "server"...


def _content(item: Notification) -> _Content:  # ◄ phần nội dung dùng để so "đã ghi chưa"
    return item.title, item.body, item.severity, item.kind  # ◄ không gồm giờ tạo và trạng thái đã đọc; trạng thái đã đọc được so riêng
```

Cặp cột `(Source, SourceId)` của bảng tương ứng một-một với khóa `(source, notification_id)` của kho. Vì vậy thông báo nạp lại từ CSDL trùng khóa với chính nó trong kho, và thông báo của Notification Server (nguồn `"server"`) nạp lại từ CSDL trùng khóa với bản mà máy chủ gửi về.

### Dòng 75–95 — `NotificationStore`: mô tả và các hằng số thời gian

```python
class NotificationStore:  # ◄ một đối tượng cho một lần đăng nhập
    """
    Luồng nền nối kho thông báo với bảng dbo.UserNotifications cho MỘT tài khoản.

    Vòng đời: start() sau khi đăng nhập, stop() khi đăng xuất hoặc thoát. Mỗi đối tượng chỉ chạy một lượt
    (main.py tạo đối tượng mới ở mỗi lần đăng nhập), nên luồng của lượt cũ không bao giờ ghi nhầm vào kho
    của người đăng nhập sau.
    """

    SETTLE_SECONDS = 0.2            # Kho vừa đổi: chờ một nhịp để gom các thay đổi liên tiếp vào một lượt ghi
    MIN_WAIT_SECONDS = 0.5          # Khoảng nghỉ ngắn nhất giữa hai vòng của luồng nền
    RESYNC_SECONDS = 600.0          # Chu kỳ đọc lại TOÀN BỘ thông báo của tài khoản (bù phần hỏi nhanh bỏ sót)
    # Lượt hỏi nhanh lấy dòng "đã đọc từ mốc lần trước". Lùi mốc lại một chút: máy khác lấy giờ rồi mới ghi
    # xong, nên một dòng có thể mang giờ sớm hơn mốc mà lần hỏi trước chưa nhìn thấy.
    READ_OVERLAP = timedelta(seconds=5)  # ◄ `timedelta`: trừ thẳng được vào một `datetime`
    RETRY_SECONDS = 30.0            # Không hỏi được CSDL: thử lại sau chừng này giây, rồi thưa dần...
    MAX_RETRY_SECONDS = 300.0       # ... tối đa chừng này giây
    UNAVAILABLE_RETRY_SECONDS = 600.0   # CSDL chưa có bảng: lâu lâu thử lại để tự bật khi quản trị viên chạy script
    PURGE_SECONDS = 24 * 3600.0     # Chu kỳ xóa thông báo quá hạn giữ  # ◄ 24 giờ
    PURGE_RETRY_SECONDS = 3600.0    # Lượt xóa thất bại: thử lại sau chừng này giây
    PURGE_BATCHES = 5               # Mỗi lượt xóa tối đa chừng này lô (mỗi lô 1000 dòng)
```

| Hằng số | Giá trị | Tăng lên thì | Giảm xuống thì |
|---|---|---|---|
| `SETTLE_SECONDS` | 0,2 giây | Gom được nhiều thay đổi hơn vào một lượt ghi; thông báo xuống CSDL chậm hơn | Ghi sớm hơn, nhiều lượt ghi nhỏ hơn |
| `RESYNC_SECONDS` | 10 phút | Ít truy vấn lớn hơn; thay đổi mà lượt hỏi nhanh bỏ sót tới chậm hơn | Ngược lại |
| `READ_OVERLAP` | 5 giây | Chịu được đồng hồ và giao dịch chậm hơn; mỗi lượt hỏi trả lại nhiều dòng đã biết hơn | Dễ bỏ sót dòng vừa được đọc ở máy khác |
| `RETRY_SECONDS`, `MAX_RETRY_SECONDS` | 30 và 300 giây | Ít làm phiền máy chủ đang quá tải; hồi phục chậm hơn | Hồi phục nhanh hơn |
| `UNAVAILABLE_RETRY_SECONDS` | 10 phút | Sau khi chạy script, tính năng tự bật chậm hơn | Thử nhiều hơn một cách vô ích |
| `PURGE_SECONDS` | 24 giờ | Dòng quá hạn nằm lại lâu hơn (không ảnh hưởng hiển thị) | Xóa thường xuyên hơn |

Chu kỳ hỏi nhanh không nằm ở đây mà ở `NOTIFICATION_DB_POLL_SECONDS` trong `src/utils/constants.py`. Các hằng số là thuộc tính của lớp, nên kiểm thử tạo lớp con `FastStore` ghi đè chúng để chạy trong vài phần mười giây.

### Dòng 97–122 — `__init__()`

```python
    # ◄ dấu `*`: ba tham số sau phải ghi rõ tên; kiểm thử dùng chúng để rút ngắn chu kỳ
    def __init__(self, center: NotificationCenter, database: Any, email: str, *,
                 keep_days: int = NOTIFICATION_KEEP_DAYS, poll_seconds: float = NOTIFICATION_DB_POLL_SECONDS,
                 limit: int = NOTIFICATION_MAX_ITEMS) -> None:
        self._center = center  # ◄ kho trong bộ nhớ mà chuông đang đọc
        self._database = database  # ◄ `MyDatabase`, hoặc dịch vụ giả lập trong kiểm thử
        self._email = email  # ◄ tài khoản đang đăng nhập: mọi câu lệnh đều lọc theo email này
        self._keep_days = max(1, int(keep_days))  # ◄ tối thiểu 1 ngày
        self._poll_seconds = max(0.05, float(poll_seconds))  # ◄ tối thiểu 0,05 giây, để kiểm thử chạy nhanh được
        self._limit = max(1, min(1000, int(limit)))  # ◄ trong khoảng 1–1000, cùng trần với `list_notifications()`
        self._stop = threading.Event()  # ◄ cờ "đã được yêu cầu dừng"; bật rồi không bao giờ tắt
        self._wake = threading.Event()  # ◄ cờ "có việc": kho vừa đổi, hoặc cần dừng
        # Khóa "cổng ghi": luồng nền chỉ ghi vào kho khi đang giữ khóa này và chưa bị yêu cầu dừng, nên sau
        # stop() chắc chắn không còn dữ liệu của tài khoản cũ lọt vào kho.
        self._gate = threading.Lock()  # ◄ luồng nền giữ khóa này trong từng lượt ghi vào kho
        self._thread: Optional[threading.Thread] = None  # ◄ luồng nền; None = chưa `start()`
        self._unsubscribe: Optional[Callable[[], None]] = None  # ◄ hàm hủy đăng ký do `center.subscribe()` trả về
        self._final: Optional[List[Notification]] = None    # Ảnh chụp kho lúc stop(), để ghi nốt phần chưa lưu
        # Các biến dưới chỉ do luồng nền đọc/ghi
        self._loaded = False  # ◄ đã nạp lịch sử lúc đăng nhập chưa
        self._saved: Dict[Tuple[str, str], Tuple[_Content, bool]] = {}     # khóa -> (nội dung đã ghi, đã đọc)
        self._last_id = 0                           # NotificationId lớn nhất đã thấy
        self._read_since: Optional[datetime] = None  # Giờ máy chủ CSDL của lần hỏi gần nhất
        self._next_poll = 0.0  # ◄ ba mốc `time.monotonic()`: lần hỏi nhanh, lần đọc lại toàn bộ, lần xóa kế tiếp
        self._next_resync = 0.0
        self._next_purge = 0.0
        self._warned_keys: set = set()  # ◄ khóa của các thông báo đã ghi cảnh báo "không lưu được", để không ghi lặp
```

`_next_purge = 0.0` nghĩa là "tới hạn ngay": vòng đầu tiên sau khi nạp xong sẽ xóa thông báo quá hạn. Đó là lượt xóa "lúc đăng nhập".

Các biến từ `_loaded` trở xuống chỉ do luồng nền đọc và ghi, nên không cần khóa. Ba biến dùng chung giữa các luồng là `_stop`, `_wake` (kiểu `Event`, tự an toàn) và `_final` (chỉ được gán một lần, dưới khóa `_gate`, trước khi `_stop` bật).

### Dòng 124–146 — `supported()`, `running`, `start()`

```python
    # ------------------------------------------------------------ vòng đời
    @staticmethod  # ◄ gọi được mà chưa cần tạo đối tượng: `NotificationStore.supported(db)`
    def supported(database: Any) -> bool:
        """Dịch vụ CSDL có các hàm lưu thông báo không (dịch vụ giả lập trong kiểm thử có thể không có)."""
        # ◄ `callable(getattr(..., None))`: có thuộc tính tên đó VÀ gọi được; `database` là None cũng trả False
        return all(callable(getattr(database, name, None)) for name in (
            "list_notifications", "save_notification", "mark_notifications_read", "purge_notifications"))

    @property  # ◄ đọc như thuộc tính: `store.running`
    def running(self) -> bool:
        """Luồng nền còn đang chạy hay không."""
        thread = self._thread  # ◄ chép ra biến cục bộ, để hai phép kiểm tra dưới cùng nhìn một đối tượng
        return thread is not None and thread.is_alive()

    def start(self) -> bool:
        """Bắt đầu luồng nền. Trả False (và không làm gì) nếu thiếu thông tin hoặc đối tượng đã stop()."""
        if self.running:  # ◄ gọi hai lần không tạo hai luồng
            return True
        # ◄ đã `stop()` thì không chạy lại; thiếu email hoặc dịch vụ CSDL không hỗ trợ thì không chạy
        if self._stop.is_set() or not self._email or not self.supported(self._database):
            return False
        self._unsubscribe = self._center.subscribe(self._on_center_event)  # ◄ nghe mọi thay đổi của kho
        self._thread = threading.Thread(target=self._run, name="NotificationStore", daemon=True)  # ◄ `daemon=True`: luồng không giữ tiến trình sống khi phần mềm thoát
        self._thread.start()
        return True  # ◄ luồng đã chạy; việc nạp lịch sử diễn ra trong luồng đó
```

`start()` không truy vấn CSDL, nên không làm chậm việc đăng nhập. CSDL chưa có bảng thì `start()` vẫn trả `True`: luồng nền chạy, gặp `NOTIFICATIONS_UNAVAILABLE` và ngủ 10 phút một lần.

### Dòng 148–177 — `stop()`, `_on_center_event()`, `_publish()`

```python
    def stop(self, timeout: float = 0.0) -> None:
        """
        Dừng luồng nền. Những thay đổi chưa kịp ghi (ví dụ vừa bấm "đã đọc" rồi đăng xuất ngay) được ghi nốt ở
        luồng nền từ ảnh chụp kho tại thời điểm này, nên nơi gọi được phép xóa kho ngay sau đó.
        - timeout: số giây chờ luồng nền ghi xong (0 = không chờ; lúc thoát phần mềm nên chờ một chút, vì
          luồng nền bị hủy cùng tiến trình).
        """
        with self._gate:  # ◄ cùng khóa với `_publish()`: không có lượt ghi vào kho nào đang dở khi chụp
            if self._stop.is_set():
                return  # ◄ gọi lần hai không làm gì
            self._final = self._center.items()  # ◄ ảnh chụp kho: danh sách các `Notification` (bất biến) tại thời điểm này
            self._stop.set()  # ◄ từ đây `_publish()` từ chối mọi lượt ghi
        unsubscribe, self._unsubscribe = self._unsubscribe, None  # ◄ lấy hàm hủy ra và đặt None trong cùng một câu lệnh
        if unsubscribe is not None:
            unsubscribe()  # ◄ thôi nghe kho: lệnh `clear()` sắp tới không đánh thức luồng nền nữa
        self._wake.set()  # ◄ đánh thức luồng nền để nó ghi nốt rồi kết thúc
        thread = self._thread
        # ◄ không tự chờ chính mình (phòng khi `stop()` được gọi từ luồng nền); `timeout` bằng 0 thì không chờ
        if thread is not None and thread is not threading.current_thread() and timeout > 0:
            thread.join(timeout)  # ◄ chờ tối đa `timeout` giây; quá hạn thì đi tiếp, luồng nền vẫn chạy nốt

    def _on_center_event(self, _event: str, _notification: Optional[Notification]) -> None:  # ◄ hai tham số có gạch dưới ở đầu tên: hàm không dùng tới nội dung sự kiện
        """Kho vừa đổi (gọi từ luồng bất kỳ): chỉ đánh thức luồng nền, không truy vấn CSDL ở đây."""
        self._wake.set()  # ◄ `Event.set()` an toàn với mọi luồng và trả về ngay

    def _publish(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:  # ◄ mọi lượt ghi của luồng nền vào kho đều đi qua hàm này
        """Ghi vào kho thông báo, trừ khi đã được yêu cầu dừng."""
        with self._gate:  # ◄ giữ khóa suốt lượt ghi
            if self._stop.is_set():  # ◄ `stop()` đã chạy
                return None  # ◄ bỏ lượt ghi: kho giờ có thể đã thuộc về người đăng nhập sau
            return func(*args, **kwargs)  # ◄ ví dụ `center.restore(items)`
```

**Trình tự khi đăng xuất.** `logout()` trong `src/main.py` gọi `_stop_notifications()` rồi `notifications.clear()`:

| Bước | Luồng giao diện | Luồng nền của `NotificationStore` |
|---|---|---|
| 1 | `stop()`: chụp kho vào `_final`, bật `_stop`, bật `_wake` | Đang ngủ |
| 2 | `notifications.clear()`: kho trống, sẵn sàng cho người đăng nhập sau | Thức dậy, thấy `_stop` |
| 3 | Hiện màn hình đăng nhập | `_flush(_final)`: ghi nốt thông báo chưa lưu và các dấu "đã đọc" |
| 4 | | Kết thúc |

Giao diện không chờ bước 3. Nếu bước 3 thất bại (mất mạng đúng lúc đó), phần chưa ghi bị mất: thông báo vừa tới chưa kịp lưu sẽ không có ở lần đăng nhập sau, thông báo vừa đọc sẽ hiện lại là chưa đọc. Đây là giới hạn được chấp nhận để việc đăng xuất không bao giờ bị treo.

**Vì sao `_on_center_event()` không làm gì ngoài bật cờ.** Kho gọi hàm lắng nghe ngay trên luồng vừa thay đổi kho, thường là luồng giao diện. Truy vấn CSDL ở đó sẽ làm giao diện khựng. Hàm chỉ đánh thức luồng nền; luồng nền tự đọc kho và tìm ra phần thay đổi.

### Dòng 179–215 — `_run()`: vòng lặp của luồng nền

```python
    # ------------------------------------------------------------ luồng nền
    def _run(self) -> None:  # ◄ thân của luồng nền
        failures = 0  # ◄ số lần lỗi liên tiếp, để thưa dần các lần thử
        while True:
            stopping = self._stop.is_set()  # ◄ đọc cờ MỘT lần ở đầu vòng: cả vòng dùng chung một quyết định
            try:
                if not self._loaded and not stopping:  # ◄ chưa nạp được lịch sử và chưa có lệnh dừng
                    self._load()  # ◄ ném `_StoreUnavailable` hoặc `_StoreBusy` nếu không đọc được
                if self._loaded:  # ◄ chỉ ghi khi đã nạp: chưa biết CSDL đang có gì thì không so được
                    # Xóa dòng quá hạn TRƯỚC khi ghi: thông báo có mã cố định được báo lại sau hạn giữ sẽ
                    # thành dòng mới, không ghi đè lên dòng cũ đã hết hạn
                    if not stopping and time.monotonic() >= self._next_purge:
                        self._purge()  # ◄ hàm này tự xử lý trường hợp CSDL bận, không ném `_StoreBusy`
                    # ◄ đang dừng: ghi từ ảnh chụp lúc `stop()` (kho thật có thể đã bị xóa); bình thường: ghi từ kho
                    self._flush(self._final if stopping else self._center.items())
                    if not stopping and time.monotonic() >= self._next_poll:
                        self._poll(full=time.monotonic() >= self._next_resync)  # ◄ tới hạn 10 phút thì đọc lại toàn bộ, không thì hỏi nhanh
                        self._next_poll = time.monotonic() + self._poll_seconds  # ◄ hẹn lần hỏi kế tiếp
                failures = 0  # ◄ một vòng trọn vẹn: xóa bộ đếm lỗi
                delay = max(self.MIN_WAIT_SECONDS, self._next_poll - time.monotonic())  # ◄ ngủ tới lần hỏi kế tiếp, ít nhất 0,5 giây
            except _StoreUnavailable:
                # Lý do đã được dịch vụ CSDL ghi vào log một lần (kèm tên script cần chạy)
                delay = self.UNAVAILABLE_RETRY_SECONDS  # ◄ 10 phút
            except _StoreBusy as exc:
                failures += 1
                # ◄ 30, 60, 120, 240, rồi 300 giây
                delay = min(self.MAX_RETRY_SECONDS, self.RETRY_SECONDS * (2 ** min(failures - 1, 4)))
                logger.info("Chưa lưu/đọc được thông báo trong CSDL (%s); thử lại sau %.0f giây", exc, delay)  # ◄ mức INFO: mất mạng một lúc không phải là lỗi của phần mềm
            except Exception:  # pylint: disable=broad-except
                # Luồng nền không được chết vì một lần lỗi: ghi log rồi thử lại sau
                failures += 1
                delay = min(self.MAX_RETRY_SECONDS, self.RETRY_SECONDS * (2 ** min(failures - 1, 4)))
                logger.exception("Lỗi khi đồng bộ thông báo với CSDL")  # ◄ kèm vết lỗi: đây là lỗi lập trình, cần được nhìn thấy trong nhật ký
            if stopping:  # ◄ vòng vừa rồi là vòng ghi nốt
                return  # ◄ kết thúc luồng, dù ghi được hay không
            self._wake.wait(delay)  # ◄ ngủ; `_wake` được bật thì dậy ngay
            if not self._stop.is_set():  # ◄ chưa có lệnh dừng
                self._stop.wait(self.SETTLE_SECONDS)  # ◄ chờ thêm 0,2 giây để gom các thay đổi liên tiếp; lệnh dừng cắt ngang được
            self._wake.clear()  # ◄ hạ cờ TRƯỚC khi làm việc: thay đổi tới trong lúc đang ghi sẽ bật cờ lại, vòng sau xử lý
```

**Một vòng bình thường.** Nạp lịch sử (chỉ vòng đầu), xóa dòng quá hạn (nếu tới hạn), ghi phần kho khác với CSDL, hỏi phần do máy khác ghi (nếu tới hạn), rồi ngủ tới lần hỏi kế tiếp. Kho thay đổi trong lúc ngủ thì luồng dậy sớm, và vòng đó thường chỉ làm việc "ghi".

**Vì sao xóa trước khi ghi.** Thông báo có mã cố định (ví dụ "đăng nhập trên thiết bị mới" của một máy) có thể được báo lại sau hơn 30 ngày. Nếu dòng cũ còn trong bảng, `save_notification()` sẽ cập nhật dòng đó và giữ trạng thái "đã đọc" của nó, nên thông báo mới hiện ra như đã đọc. Xóa trước thì thông báo mới thành một dòng mới, chưa đọc.

**Thời gian chờ theo tình huống**

| Tình huống | Luồng nền chờ |
|---|---|
| Bình thường | Tới lần hỏi kế tiếp (30 giây), dậy sớm khi kho đổi |
| CSDL chưa có bảng `dbo.UserNotifications` | 10 phút |
| Mất mạng, CSDL bận, lỗi không lường trước | 30 giây, rồi 60, 120, 240, 300 giây; về 30 giây sau một vòng thành công |

**Khi đang có lỗi mà kho vẫn đổi.** `_wake.wait(delay)` dậy sớm khi kho đổi, nên luồng thử lại ngay, sớm hơn thời gian chờ ở bảng trên. Với trường hợp "chưa có bảng", lần thử đó không tới được CSDL: `MyDatabase` tự trả `NOTIFICATIONS_UNAVAILABLE` trong 10 phút tạm nghỉ của nó (xem `_notifications_unavailable()` trong [12a_database_service.md](12a_database_service.md)).

### Dòng 217–233 — `_check()` và `_remember_position()`

```python
    @staticmethod  # ◄ không dùng `self`: chỉ xét giá trị được truyền vào
    def _check(result: Any) -> Dict[str, Any]:
        """Kết quả của dịch vụ CSDL: thành công thì trả lại, thất bại thì ném lỗi tương ứng."""
        if isinstance(result, dict) and result.get("success"):  # ◄ dict chuẩn của `MyDatabase` với `success=True`
            return result
        code = result.get("code") if isinstance(result, dict) else None  # ◄ kết quả không phải dict thì coi như không có mã lỗi
        if code == "NOTIFICATIONS_UNAVAILABLE":  # ◄ CSDL chưa có bảng, hoặc chưa cấp quyền
            raise _StoreUnavailable()  # ◄ `_run()` sẽ ngủ 10 phút
        raise _StoreBusy(str(code or "kết quả không hợp lệ"))  # ◄ mọi lỗi khác: `_run()` thử lại sau 30 giây, rồi thưa dần

    def _remember_position(self, row: Dict[str, Any]) -> None:
        """Nhớ mốc để lần hỏi sau chỉ lấy phần thay đổi."""
        identifier = row.get("NotificationId")
        if isinstance(identifier, int) and identifier > self._last_id:  # ◄ mốc thứ nhất: mã lớn nhất đã thấy
            self._last_id = identifier
        if isinstance(row.get("NowUtc"), datetime):  # ◄ mốc thứ hai: giờ của máy chủ CSDL lúc trả lời
            self._read_since = row["NowUtc"]
```

`MyDatabase` không ném lỗi CSDL mà trả dict có `success=False`. `_check()` đổi dict đó thành ngoại lệ, để `_load()`, `_flush()`, `_poll()` viết thẳng một mạch và mọi quyết định "chờ bao lâu" nằm ở một chỗ là `_run()`.

Hai mốc của `_remember_position()` là hai tham số `after_id` và `read_since` của lần hỏi nhanh kế tiếp. Lượt hỏi không trả dòng nào thì hai mốc giữ nguyên.

### Dòng 235–251 — `_load()`: nạp lịch sử lúc đăng nhập

```python
    def _load(self) -> None:
        """Nạp thông báo đã lưu của tài khoản vào kho (một lần, ngay sau khi đăng nhập)."""
        # ◄ không truyền `after_id`: chế độ nạp lịch sử, tối đa `limit` thông báo mới nhất trong hạn giữ
        result = self._check(self._database.list_notifications(
            self._email, days=self._keep_days, limit=self._limit))
        items: List[Notification] = []
        for row in result.get("records") or []:  # ◄ `or []`: thiếu khóa `records` cũng không lỗi
            item = notification_from_row(row)
            if item is None:
                continue  # ◄ dòng thiếu nguồn hoặc mã
            self._remember_position(row)
            self._saved[item.key] = (_content(item), item.read)  # ◄ ghi nhớ: dòng này đã có trong CSDL với nội dung và trạng thái như thế
            items.append(item)
        self._publish(self._center.restore, items)  # ◄ nạp vào kho một lượt, không dội bong bóng; bị bỏ qua nếu đã có lệnh dừng
        self._loaded = True  # ◄ từ đây `_flush()` và `_poll()` được phép chạy
        self._next_poll = time.monotonic() + self._poll_seconds  # ◄ lần hỏi nhanh đầu tiên: sau 30 giây
        self._next_resync = time.monotonic() + self.RESYNC_SECONDS  # ◄ lần đọc lại toàn bộ đầu tiên: sau 10 phút
        logger.info("Thông báo: đã nạp %d thông báo đã lưu của tài khoản", len(items))  # ◄ chỉ ghi số lượng; nội dung thông báo không vào nhật ký
```

`restore()` (không phải `add()`) được dùng ở đây vì đăng nhập mà dội lại bong bóng của mọi thông báo cũ thì rất phiền. Thông báo đã có sẵn trong kho trước khi nạp (ví dụ "đã cập nhật lên phiên bản mới" vừa được thêm bởi `_add_login_notices()`) không bị ảnh hưởng: nó chưa có trong `_saved`, nên vòng `_flush()` ngay sau đó ghi nó xuống CSDL.

### Dòng 253–280 — `_flush()`: ghi phần thay đổi của kho xuống CSDL

```python
    def _flush(self, items: Optional[List[Notification]]) -> None:
        """Ghi xuống CSDL những gì trong kho khác với bản đã ghi: thông báo mới, nội dung mới, đã đọc."""
        newly_read: List[Tuple[str, str]] = []  # ◄ khóa của các thông báo vừa được đọc ở máy này
        for item in items or []:
            if not item.persist:  # ◄ thông báo `persist=False`
                continue  # ◄ không bao giờ được ghi
            saved = self._saved.get(item.key)  # ◄ bản đã ghi của thông báo này; None nếu chưa ghi lần nào
            content = _content(item)
            if saved is None or saved[0] != content:  # ◄ chưa có trong CSDL, hoặc nội dung đã đổi
                try:
                    result = self._database.save_notification(  # ◄ một câu MERGE: thêm mới hoặc cập nhật
                        self._email, item.source, item.notification_id, item.title, item.body,
                        severity=item.severity, kind=item.kind, created_at=item.created_at, read=item.read)  # ◄ trạng thái đã đọc đi kèm luôn, khỏi cần lượt đánh dấu riêng
                except ValueError as exc:
                    # Mã thông báo rỗng hoặc dài quá cột SourceId: không lưu được, và thử lại cũng vô ích
                    if item.key not in self._warned_keys:
                        self._warned_keys.add(item.key)
                        logger.warning("Không lưu được một thông báo của nguồn '%s' vào CSDL: %s", item.source, exc)  # ◄ ghi tên nguồn và lý do, không ghi nội dung thông báo
                    self._saved[item.key] = (content, item.read)  # ◄ coi như đã xử lý, để các vòng sau không thử lại
                    continue
                self._check(result)  # ◄ CSDL báo lỗi thì ném ra; các thông báo còn lại chờ vòng sau
                # ◄ đã đọc nếu thông báo đang là đã đọc, hoặc bản ghi trước đó đã là đã đọc
                self._saved[item.key] = (content, item.read or bool(saved and saved[1]))
            elif item.read and not saved[1]:  # ◄ nội dung không đổi, chỉ mới được đọc
                newly_read.append(item.key)
        if newly_read:
            self._check(self._database.mark_notifications_read(self._email, newly_read))  # ◄ một lời gọi cho cả danh sách; dịch vụ CSDL tự chia lô 40
            for key in newly_read:
                self._saved[key] = (self._saved[key][0], True)  # ◄ giữ nội dung, bật cờ đã đọc
```

| Trạng thái của một thông báo trong kho | So với `_saved` | Việc làm |
|---|---|---|
| Mới thêm | Chưa có | `save_notification()` |
| Trùng mã, nội dung mới (ví dụ tác vụ lỗi lần thứ hai trong ngày) | Nội dung khác | `save_notification()` (cập nhật dòng cũ) |
| Vừa bấm "đã đọc" | Cùng nội dung, chưa đọc | Gom lại, một lần `mark_notifications_read()` |
| Không đổi | Giống hệt | Không làm gì |
| `persist=False` | Không xét | Không làm gì |

**Lỗi giữa chừng.** `_check()` ném lỗi ở thông báo thứ ba thì hai thông báo đầu đã ghi và đã có trong `_saved`; vòng sau chỉ ghi tiếp từ thông báo thứ ba. Không có gì bị ghi hai lần, và nếu có thì `MERGE` cũng chỉ cập nhật chính dòng đó.

**`ValueError`.** `save_notification()` ném `ValueError` khi mã thông báo rỗng hoặc dài quá 128 ký tự. Thử lại không giải quyết được, nên luồng ghi một cảnh báo (một lần cho mỗi thông báo) và đánh dấu thông báo đó là đã xử lý. Thông báo vẫn hiện trên chuông trong lần chạy này, chỉ không được lưu.

**Thông báo bị xóa khỏi kho** (quá hạn giữ, vượt `NOTIFICATION_MAX_ITEMS`, hoặc `clear()` khi đăng xuất) không làm xóa dòng trong CSDL. Kho và bảng có giới hạn riêng; dòng trong bảng chỉ mất khi quá 30 ngày.

### Dòng 282–314 — `_poll()`: lấy phần thay đổi do máy khác ghi

```python
    def _poll(self, full: bool = False) -> None:
        """
        Lấy phần thay đổi do máy khác ghi (thông báo mới, đã đọc ở máy khác) và đưa vào kho.
        - full=False: hỏi nhanh, chỉ lấy dòng mới hơn mốc đã nhớ và dòng vừa được đánh dấu đã đọc.
        - full=True : đọc lại toàn bộ thông báo còn hạn của tài khoản rồi so với kho.
        """
        if full:
            # ◄ như `_load()`: không có `after_id`
            result = self._check(self._database.list_notifications(
                self._email, days=self._keep_days, limit=self._limit))
            self._next_resync = time.monotonic() + self.RESYNC_SECONDS  # ◄ hẹn lần đọc lại toàn bộ kế tiếp
        else:
            # ◄ lùi mốc 5 giây (`READ_OVERLAP`); chưa có mốc thì không hỏi vế "vừa được đọc"
            since = self._read_since - self.READ_OVERLAP if self._read_since is not None else None
            result = self._check(self._database.list_notifications(
                self._email, days=self._keep_days, limit=self._limit,
                after_id=self._last_id, read_since=since))  # ◄ chỉ lấy dòng có mã lớn hơn mốc, và dòng được đọc từ mốc thời gian trở đi
        rows = result.get("records") or []
        # Lượt đọc toàn bộ trả dòng mới nhất trước: đảo lại để đưa vào kho theo thứ tự cũ -> mới
        for row in (reversed(rows) if full else rows):
            self._remember_position(row)  # ◄ cập nhật hai mốc cho lần hỏi sau
            item = notification_from_row(row)
            if item is None:
                continue  # ◄ dòng thiếu nguồn hoặc mã
            saved = self._saved.get(item.key)
            content = _content(item)
            if saved is None or saved[0] != content:  # ◄ chưa từng thấy, hoặc nội dung khác bản đã biết: do máy khác ghi
                # Ghi nhớ TRƯỚC khi đưa vào kho: sự kiện do chính việc này sinh ra không làm ghi ngược lại CSDL
                self._saved[item.key] = (content, item.read or bool(saved and saved[1]))
                # ◄ `add()` chứ không phải `restore()`: thông báo do máy khác gửi tới cần được báo như thông báo mới
                self._publish(self._center.add, item.title, item.body, severity=item.severity, kind=item.kind,
                              notification_id=item.notification_id, created_at=item.created_at,
                              read=item.read, source=item.source)  # ◄ kho phát `EVENT_ADDED` nếu là thông báo mới: chuông tăng số, có bong bóng nếu chưa đọc
            elif item.read and not saved[1]:  # ◄ nội dung như cũ nhưng CSDL ghi là đã đọc: người dùng đã đọc ở máy khác
                self._saved[item.key] = (content, True)
                self._publish(self._center.mark_read, item.notification_id, item.source)  # ◄ kho phát `EVENT_READ`; vòng sau `_flush()` thấy `_saved` đã là đã đọc nên không ghi lại
```

**Ví dụ: quản trị viên nhận thông báo "tài khoản mới chờ kích hoạt".**

| Thời điểm | Việc xảy ra |
|---|---|
| 09:00:00 | Một người đăng ký tài khoản ở máy A. Máy A gọi `send_notification(permission="Admin")`: bảng có thêm một dòng cho mỗi quản trị viên |
| 09:00:00–09:00:30 | Phần mềm của quản trị viên ở máy B tới lượt hỏi nhanh. Dòng mới có `NotificationId` lớn hơn mốc nên được trả về; `_poll()` gọi `add()`, chuông tăng một |
| 09:05 | Một quản trị viên khác kích hoạt tài khoản đó. `resolve_notifications()` đặt `ReadAt` cho mọi dòng cùng mã |
| Sau đó tối đa 30 giây | Lượt hỏi nhanh ở máy B nhận lại dòng đó nhờ vế `ReadAt >= read_since`; `_poll()` gọi `mark_read()`, số trên chuông giảm một |

**Lượt hỏi nhanh bỏ sót những gì.** Nó chỉ thấy dòng MỚI và dòng VỪA ĐƯỢC ĐỌC. Hai trường hợp nằm ngoài:

- Máy khác cập nhật NỘI DUNG của một dòng đã có (`save_notification()` với mã trùng). Mã dòng không đổi, `ReadAt` không đổi, nên không vế nào bắt được.
- Một dòng được cấp mã trước nhưng giao dịch của nó xong sau một dòng có mã lớn hơn. Khi mốc đã vượt qua mã đó, lượt hỏi nhanh không bao giờ quay lại.

Lượt đọc lại toàn bộ mỗi 10 phút bù cả hai. Nó so từng dòng với `_saved`, nên dòng không đổi không sinh sự kiện nào.

**Lượt đọc toàn bộ đảo thứ tự.** `list_notifications()` ở chế độ này trả dòng mới nhất trước. Đưa vào kho theo thứ tự đó thì hai thông báo cùng giờ tạo sẽ bị đảo chỗ, vì kho xếp theo thứ tự thêm vào khi trùng giờ.

### Dòng 316–334 — `_purge()`: xóa thông báo quá hạn giữ

```python
    def _purge(self) -> None:
        """
        Xóa thông báo đã quá hạn giữ (của mọi tài khoản), mỗi lần một lô. Xóa không được (CSDL bận) thì chỉ
        hẹn thử lại, không ném lỗi: việc lưu và đọc thông báo không phải chờ việc dọn dẹp.
        """
        self._next_purge = time.monotonic() + self.PURGE_SECONDS  # ◄ hẹn trước lượt kế tiếp sau 24 giờ; bên dưới sửa lại nếu thất bại
        removed = 0
        try:
            for _batch in range(self.PURGE_BATCHES):  # ◄ tối đa 5 lô
                result = self._check(self._database.purge_notifications(days=self._keep_days))  # ◄ mỗi lô tối đa 1000 dòng (mặc định của `purge_notifications()`)
                count = len(result.get("data") or [])  # ◄ số dòng vừa xóa
                removed += count
                if count < 1000:  # ◄ lô chưa đầy: đã hết dòng quá hạn
                    break
        except _StoreBusy as exc:  # ◄ CSDL bận hoặc mất mạng
            self._next_purge = time.monotonic() + self.PURGE_RETRY_SECONDS  # ◄ thử lại sau 1 giờ thay vì 24 giờ
            logger.info("Chưa xóa được thông báo quá hạn (%s); thử lại sau", exc)
        if removed:
            logger.info("Thông báo: đã xóa %d thông báo quá %d ngày", removed, self._keep_days)  # ◄ chỉ ghi nhật ký khi có xóa
```

Hàm xóa thông báo quá hạn của MỌI tài khoản, không riêng tài khoản đang đăng nhập. Một máy bất kỳ mở phần mềm mỗi ngày là đủ để bảng không phình ra. Mỗi lượt xóa tối đa 5 × 1000 dòng; còn dư thì lượt sau xóa tiếp.

`_StoreBusy` được bắt ngay tại đây để việc dọn dẹp thất bại không cản việc ghi và đọc trong cùng vòng. `_StoreUnavailable` thì không bắt: CSDL chưa có bảng thì cả vòng không làm được gì, cứ để `_run()` xử lý.

**Giới hạn.** Không có tác vụ lập lịch nào cho việc xóa. Nếu không ai mở phần mềm thì không ai xóa; dòng quá hạn nằm lại trong bảng nhưng không bao giờ hiện ra, vì `list_notifications()` lọc theo số ngày. Quản trị viên muốn xóa ngay thì chạy trong SSMS: `DELETE FROM dbo.UserNotifications WHERE CreatedAt < DATEADD(DAY, -30, SYSUTCDATETIME());`

---

## `src/services/app_notices.py`

**Vai trò.** Tệp này trả lời câu hỏi "phần mềm tự báo cho người dùng những việc gì". Danh sách cố ý ngắn: một thông báo chỉ được thêm vào nếu người nhận biết thêm điều họ cần biết, hoặc làm được một việc sau khi đọc. Mỗi thông báo có mã cố định để một sự việc không bị báo lặp.

| Thông báo | Ai nhận | Người nhận làm gì | Chống lặp |
|---|---|---|---|
| Phần mềm đã cập nhật lên phiên bản X | Người đăng nhập trên máy vừa cập nhật, trong 7 ngày | Biết mình đang dùng bản nào và bản đó có gì mới | Một lần cho mỗi tài khoản, mỗi máy, mỗi bản |
| Có bản cập nhật đang chờ cài | Người đang đăng nhập, khi bản đã tải chờ quá 24 giờ | Thoát hẳn phần mềm rồi mở lại | Một dòng cho mỗi bản; không lưu vào CSDL |
| Tài khoản mới chờ kích hoạt | Mọi quản trị viên | Mở Trang chủ, kích hoạt tài khoản | Một lần cho mỗi tài khoản đăng ký; tự chuyển thành đã đọc khi có người kích hoạt |
| Đăng nhập trên thiết bị mới | Chủ tài khoản | Nếu không phải mình: đổi mật khẩu, báo quản trị viên | Một lần cho mỗi thiết bị |
| Tác vụ tự động lỗi hoặc lỡ giờ chạy | Người quản lý lịch đang đăng nhập | Mở trang Lập lịch xem và xử lý | Một lần cho mỗi tác vụ mỗi ngày |

Các việc KHÔNG được báo, và lý do: đăng nhập thành công, tác vụ chạy thành công, sao lưu xong (người dùng không làm gì khác đi sau khi đọc); đổi mật khẩu thành công (màn hình vừa báo rồi); mất kết nối CSDL (chuông không lưu được, và trang đang mở đã báo lỗi).

**Cách tệp được tổ chức.** Các hàm `*_notice()` chỉ DỰNG nội dung: nhận dữ liệu, trả về một `Notice` hoặc `None`. Chúng không đụng tới giao diện, kho thông báo hay CSDL, nên kiểm thử gọi thẳng được. Việc đưa thông báo đi do nơi gọi quyết định: `Notice.add_to(kho)` cho người đang đăng nhập, `Notice.send(database, ...)` cho tài khoản khác.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring | 1–24 | Danh sách thông báo, nơi gọi, câu hỏi phải tự đặt trước khi thêm thông báo mới |
| Import, hằng số | 25–44 | Thư viện; độ dài tối đa của mã và của ghi chú phát hành |
| `Notice`, `_identifier()` | 47–73 | Nội dung một thông báo sắp gửi; ghép mã thông báo |
| `AppliedUpdate`, `_parse_version()`, `_account_mark()` | 76–98 | Kết quả "máy vừa cập nhật"; đọc số phiên bản; dấu nhận biết tài khoản |
| `UpdateJournal` | 101–201 | Nhật ký phiên bản trên máy: nhận ra phần mềm vừa được cập nhật, nhớ tài khoản nào đã được báo |
| `updated_notice()`, `pending_update_notice()` | 204–224 | Hai thông báo về cập nhật |
| `pending_account_id()`, `new_account_notice()` | 227–244 | Thông báo "tài khoản mới chờ kích hoạt" |
| `notify_new_account()`, `resolve_new_account()` | 247–274 | Gửi thông báo đó cho quản trị viên; đánh dấu đã xử lý |
| `new_device_notice()` | 277–323 | Thông báo "đăng nhập trên thiết bị mới" |
| `scheduler_notice()` | 326–346 | Thông báo tác vụ tự động lỗi hoặc lỡ giờ |

### Dòng 1–24 — Docstring đầu tệp

```python
"""
Các thông báo do CHÍNH PHẦN MỀM tạo ra và hiện ở chuông (ngoài thông báo mà các trang tự báo và thông báo lấy
từ Notification Server).

Danh sách cố ý ngắn. Mỗi thông báo phải cho người nhận biết một việc họ cần biết hoặc cần làm, và có mã cố
định để một sự việc không bị báo lặp:

    Thông báo                              Ai nhận                               Báo lặp tối đa
    -------------------------------------  ------------------------------------  -------------------------------
    Đã cập nhật lên phiên bản mới          người đăng nhập trên máy vừa cập nhật  1 lần / tài khoản / máy / bản
    Có bản cập nhật đang chờ cài           người đang đăng nhập                   1 lần / bản (không lưu vào CSDL)
    Tài khoản mới chờ kích hoạt            mọi quản trị viên                      1 lần / tài khoản đăng ký
    Đăng nhập trên thiết bị mới            chủ tài khoản                          1 lần / thiết bị
    Tác vụ tự động lỗi hoặc lỡ giờ chạy    người quản lý lịch đang đăng nhập      1 lần / tác vụ / ngày

Các hàm `*_notice()` chỉ DỰNG nội dung (trả về Notice hoặc None), không đụng tới giao diện, kho thông báo hay
CSDL, nên kiểm thử được mà không phải mở phần mềm. Nơi gọi:
- main.py: sau khi đăng nhập, khi có bản cập nhật đã tải, khi bộ lập lịch báo lỗi -> Notice.add_to(kho).
- gui/login_gui.py, services/auth_adapter.py: có người vừa đăng ký -> notify_new_account().
- gui/home_window.py: kích hoạt tài khoản xong -> resolve_new_account().

Thêm một thông báo của riêng ứng dụng: viết thêm một hàm `ten_viec_notice()` ở đây rồi gọi ở nơi sự việc xảy
ra. Trước khi thêm, tự hỏi: người nhận có làm gì khác đi sau khi đọc nó không? Nếu không thì đừng thêm.
"""
```

Đoạn cuối docstring là quy tắc khi mở rộng: trước khi thêm một thông báo, hỏi "người nhận có làm gì khác đi sau khi đọc nó không". Chuông có nhiều thông báo vô ích thì người dùng thôi đọc cả những thông báo quan trọng.

### Dòng 25–44 — Import và hằng số

```python
from __future__ import annotations  # ◄ giữ chú thích kiểu ở dạng chuỗi

import hashlib  # ◄ băm email trước khi ghi vào tệp nhật ký
import json  # ◄ đọc và ghi tệp nhật ký phiên bản
import logging  # ◄ ghi nhật ký
from dataclasses import dataclass  # ◄ `@dataclass` tự sinh hàm khởi tạo cho lớp dữ liệu
from datetime import date, datetime, timedelta  # ◄ `date` cho mã thông báo theo ngày; `timedelta` cho hạn báo
from pathlib import Path  # ◄ đường dẫn tệp nhật ký
from typing import Any, Callable, Dict, Iterable, Optional  # ◄ các kiểu dùng trong chú thích

from packaging.version import InvalidVersion, Version  # ◄ so sánh số phiên bản đúng nghĩa: 1.0.10 lớn hơn 1.0.9

# ◄ tên hai trang nhắc tới trong nội dung thông báo, bảng tên quyền, hạn báo "đã cập nhật" (7 ngày)
from utils.constants import HOME_NAV, PERMISSION, SCHEDULE_NAV, UPDATE_NOTICE_DAYS
from utils.device_info import LOCAL_MACHINE_ADDRESS, parse_device_info  # ◄ tách chuỗi `DeviceInfo` thành tên máy, người dùng Windows, địa chỉ
from utils.secure_session_store import atomic_write  # ◄ ghi ra tệp tạm rồi đổi tên: mất điện giữa chừng không để lại tệp dở

logger = logging.getLogger(__name__)  # ◄ bộ ghi nhật ký mang tên `services.app_notices`

_MAX_ID = 128               # Độ dài cột SourceId của dbo.UserNotifications
_MAX_NOTES = 1000           # Ghi chú phát hành dài hơn thế này thì cắt bớt khi hiển thị
```

Tệp không nhập `NotificationCenter` hay `MyDatabase`. Kho và dịch vụ CSDL được truyền vào qua tham số, nên tệp này không kéo theo `pyodbc` hay giao diện khi được nhập trong kiểm thử.

### Dòng 47–73 — `Notice` và `_identifier()`

```python
@dataclass(frozen=True)  # ◄ `frozen=True`: tạo xong không sửa được
class Notice:  # ◄ kết quả của mọi hàm `*_notice()`
    """Nội dung một thông báo sắp gửi. notification_id cố định = một sự việc chỉ sinh một thông báo."""
    title: str  # ◄ dòng chữ đậm trên chuông
    body: str = ""
    severity: str = "info"  # ◄ một trong năm mức độ của `notification_service.py`
    kind: str = ""  # ◄ nhãn loại: "update", "account", "security", "scheduler"
    notification_id: Optional[str] = None  # ◄ None thì kho tự sinh mã ngẫu nhiên, tức không chống lặp
    persist: bool = True            # False = chỉ hiện trong lần chạy này, không ghi vào CSDL

    def add_to(self, center: Any) -> Any:  # ◄ `center: Any`: không nhập `NotificationCenter`, tệp này không phụ thuộc kho
        """Ghi vào kho thông báo của người đang đăng nhập (NotificationCenter). Gọi được từ mọi luồng."""
        # ◄ truyền nguyên các trường; kho lo việc chống trùng theo mã
        return center.add(self.title, self.body, severity=self.severity, kind=self.kind,
                          notification_id=self.notification_id, persist=self.persist)

    def send(self, database: Any, **recipients: Any) -> Any:  # ◄ `**recipients`: chuyển nguyên tham số chọn người nhận xuống dịch vụ CSDL
        """
        Gửi cho tài khoản khác qua CSDL: recipients là email=..., permission=... hoặc everyone=True
        (xem MyDatabase.send_notification).
        """
        # ◄ không truyền `source`: dịch vụ CSDL dùng mặc định "local", người nhận thấy nó như một thông báo nội bộ
        return database.send_notification(self.title, self.body, severity=self.severity, kind=self.kind,
                                          source_id=self.notification_id, **recipients)


def _identifier(*parts: Any) -> str:
    """Ghép mã thông báo, cắt cho vừa cột SourceId."""
    return ".".join(str(part) for part in parts)[:_MAX_ID]  # ◄ nối bằng dấu chấm, cắt còn 128 ký tự
```

| | `add_to(center)` | `send(database, ...)` |
|---|---|---|
| Người nhận | Người đang đăng nhập trên máy này | Tài khoản khác: `email=...`, `permission=...` hoặc `everyone=True` |
| Đường đi | Vào kho trong bộ nhớ, hiện ngay; `NotificationStore` ghi xuống CSDL sau | Ghi thẳng vào CSDL; người nhận thấy sau tối đa 30 giây, hoặc ở lần đăng nhập sau |
| Trùng mã | Cập nhật nội dung, giữ trạng thái đã đọc | Không gửi lại |
| `persist=False` | Không ghi vào CSDL | Không áp dụng (gửi qua CSDL thì luôn được lưu) |

**Mã thông báo.** Mã có dạng `<nhóm>.<việc>.<chi tiết>`, ví dụ `app.updated.1.0.5.PC-KETOAN`. `_identifier()` cắt ở 128 ký tự vì cột `SourceId` dài chừng đó, và `save_notification()` từ chối mã dài hơn. Phần bị cắt là phần đứng cuối (tên máy, mã tác vụ), nên hai chi tiết rất dài có cùng 128 ký tự đầu sẽ dùng chung một thông báo.

### Dòng 76–98 — `AppliedUpdate`, `_parse_version()`, `_account_mark()`

```python
# ---------------------------------------------------------------------------
# Cập nhật phần mềm
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AppliedUpdate:  # ◄ kết quả của `UpdateJournal.applied_update()`
    """Máy này vừa được cập nhật từ `previous` lên `version`."""
    version: str  # ◄ bản đang chạy
    previous: str  # ◄ bản của lần chạy trước
    notes: str = ""  # ◄ ghi chú phát hành, có thể trống
    updated_at: Optional[datetime] = None  # ◄ lúc phần mềm nhận ra mình đã lên bản mới, tức lần mở đầu tiên sau khi cài


def _parse_version(text: Any) -> Optional[Version]:
    try:
        return Version(str(text))  # ◄ `Version("1.0.10")` so được với `Version("1.0.9")` theo từng số, không theo chữ
    except InvalidVersion:  # ◄ chuỗi không phải số phiên bản hợp lệ
        return None  # ◄ nơi gọi coi như "không so được"


def _account_mark(email: str) -> str:
    """Dấu nhận biết một tài khoản trong tệp nhật ký (không ghi nguyên email ra đĩa)."""
    # ◄ chuẩn hóa (bỏ khoảng trắng, đổi chữ thường), băm SHA-256, lấy 16 ký tự hex đầu
    return hashlib.sha256(str(email or "").strip().lower().encode("utf-8")).hexdigest()[:16]
```

**Vì sao băm email.** Tệp nhật ký nằm trong thư mục dữ liệu của người dùng Windows và cần nhớ "tài khoản nào đã được báo". Ghi nguyên email thì tệp thành danh sách các tài khoản từng đăng nhập trên máy. Mã băm đủ để so "có phải tài khoản này không" mà không lộ địa chỉ. Đây không phải biện pháp bảo mật mạnh (ai có danh sách email cần kiểm tra thì băm thử được), chỉ là không để dữ liệu thừa trên đĩa.

### Dòng 101–121 — `UpdateJournal`: mô tả và khởi tạo

```python
class UpdateJournal:
    """
    Nhớ phiên bản phần mềm đã chạy trên máy này, để biết phần mềm VỪA ĐƯỢC CẬP NHẬT và báo cho người dùng.

    Updater thay tệp xong là xóa gói chờ cài, không để lại dấu vết nào cho phần mềm đọc. Vì vậy mỗi lần khởi
    động phần mềm tự so phiên bản đang chạy với phiên bản ở lần chạy trước, ghi trong một tệp JSON nhỏ thuộc
    thư mục dữ liệu của người dùng Windows:

        {"version": "1.0.5", "previous": "1.0.4", "updated_at": "2026-12-26T08:00:00",
         "notes": "Sửa lỗi ...", "told": ["<dấu của tài khoản đã được báo>"],
         "pending_notes": {"1.0.6": "ghi chú của bản đang chờ cài"}}

    Tệp hỏng hoặc không ghi được thì coi như chưa có nhật ký: không báo gì, phần mềm vẫn chạy.
    """

    # ◄ `now` thay được: kiểm thử truyền đồng hồ giả để thử mốc 7 ngày mà không phải chờ
    def __init__(self, path: Any, current_version: str, *, now: Callable[[], datetime] = datetime.now) -> None:
        self._path = Path(path)  # ◄ `Path(...)`: nhận cả chuỗi lẫn đối tượng đường dẫn
        self._version = str(current_version or "").strip()  # ◄ chuỗi rỗng khi phần mềm không biết phiên bản của mình
        self._now = now  # ◄ hàm trả giờ hiện tại
        self._state: Dict[str, Any] = self._read()  # ◄ đọc tệp; hỏng hoặc chưa có thì là dict rỗng
        self._advance()  # ◄ so phiên bản ngay lúc tạo đối tượng, tức ngay lúc mở phần mềm
```

**Vấn đề cần giải.** Updater thay tệp của phần mềm rồi xóa gói chờ cài. Lần mở sau, phần mềm chạy bản mới nhưng không có dấu vết nào cho biết "lần trước là bản cũ". `UpdateJournal` tự để lại dấu vết đó: mỗi lần mở, nó so phiên bản đang chạy với phiên bản đã ghi ở lần mở trước.

| Lần mở | Tệp trước khi mở | Bản đang chạy | Tệp sau khi mở | Có gì để báo |
|---|---|---|---|---|
| Lần đầu trên máy | Chưa có | 1.0.4 | `{"version": "1.0.4"}` | Không |
| Mở lại bình thường | `version` 1.0.4 | 1.0.4 | Không đổi | Không |
| Bản 1.0.5 tải xong, đang chờ cài | `version` 1.0.4 | 1.0.4 | Thêm `pending_notes: {"1.0.5": "..."}` | Không |
| Lần mở đầu sau khi cài | `version` 1.0.4, có `pending_notes` | 1.0.5 | `version` 1.0.5, `previous` 1.0.4, `updated_at`, `notes`, `told: []` | Có: mỗi tài khoản một lần, trong 7 ngày |
| Mở lại sau đó | `version` 1.0.5, `previous` 1.0.4 | 1.0.5 | Không đổi (trừ `told`) | Có, cho tài khoản chưa được báo |
| Quay về bản cũ | `version` 1.0.5 | 1.0.4 | `{"version": "1.0.4"}` | Không |

Tệp nằm ở `%APPDATA%\<APP_FOLDER_DATA>\data\update_journal.json`, tức riêng cho từng người dùng Windows. Hai người dùng Windows trên cùng máy có hai nhật ký; mỗi người được báo theo nhật ký của mình.

### Dòng 123–140 — `_read()` và `_write()`

```python
    def _read(self) -> Dict[str, Any]:
        try:
            with open(self._path, encoding="utf-8-sig") as stream:  # ◄ `utf-8-sig`: đọc được cả tệp có BOM
                state = json.load(stream)
        except FileNotFoundError:  # ◄ lần chạy đầu tiên trên máy
            return {}  # ◄ không ghi nhật ký: đây là trường hợp bình thường
        except (OSError, ValueError):  # ◄ không đọc được tệp, hoặc nội dung không phải JSON (`JSONDecodeError` là lớp con của `ValueError`)
            logger.warning("Không đọc được nhật ký phiên bản %s; coi như chưa có", self._path.name)  # ◄ chỉ ghi tên tệp, không ghi cả đường dẫn
            return {}
        return state if isinstance(state, dict) else {}  # ◄ JSON hợp lệ nhưng không phải đối tượng (ví dụ một danh sách) cũng coi như chưa có

    def _write(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)  # ◄ tạo thư mục nếu chưa có
            # ◄ `ensure_ascii=False`: giữ nguyên chữ tiếng Việt trong ghi chú; `atomic_write` ghi trọn vẹn hoặc không ghi gì
            atomic_write(self._path, json.dumps(self._state, ensure_ascii=False, indent=2).encode("utf-8"))
        except Exception:  # pylint: disable=broad-except
            # Nhật ký chỉ phục vụ một thông báo: không ghi được thì bỏ qua, không làm hỏng việc khởi động
            logger.warning("Không ghi được nhật ký phiên bản %s", self._path.name, exc_info=True)  # ◄ `exc_info=True`: kèm vết lỗi vào nhật ký
```

Cả hai hàm không bao giờ ném lỗi ra ngoài. Nhật ký chỉ phục vụ một thông báo; nó không được làm hỏng việc khởi động. Tệp hỏng thì hậu quả là bỏ lỡ một lần báo "đã cập nhật", và lần mở kế tiếp tệp được ghi lại đúng.

### Dòng 142–158 — `_advance()`: so phiên bản với lần chạy trước

```python
    def _advance(self) -> None:
        """So phiên bản đang chạy với lần chạy trước; khác thì ghi lại (và nhớ là vừa cập nhật nếu bản mới hơn)."""
        if not self._version:
            return                  # Không biết phiên bản đang chạy (thiếu tệp cấu hình cập nhật)
        last = str(self._state.get("version") or "")  # ◄ phiên bản của lần chạy trước; rỗng nếu chưa có nhật ký
        if last == self._version:  # ◄ cùng phiên bản: lần mở bình thường
            return  # ◄ giữ nguyên tệp, kể cả phần "vừa cập nhật" đang chờ báo
        current, before = _parse_version(self._version), _parse_version(last)  # ◄ None nếu chuỗi không phải số phiên bản
        pending = self._state.get("pending_notes")  # ◄ ghi chú của bản đang chờ cài, do lần chạy trước ghi
        state: Dict[str, Any] = {"version": self._version}  # ◄ trạng thái mới: mặc định chỉ có phiên bản
        if current is not None and before is not None and current > before:  # ◄ so được, và bản đang chạy MỚI HƠN
            notes = pending.get(self._version, "") if isinstance(pending, dict) else ""  # ◄ lấy ghi chú của đúng phiên bản này, nếu có
            # ◄ thêm bốn trường: bản cũ, thời điểm, ghi chú, danh sách tài khoản đã được báo (bắt đầu rỗng)
            state.update(previous=last, updated_at=self._now().isoformat(timespec="seconds"),
                         notes=str(notes or ""), told=[])
        # Lần chạy đầu tiên trên máy, hoặc quay về bản cũ hơn: chỉ ghi phiên bản, không có gì để báo
        self._state = state  # ◄ trạng thái cũ bị thay hẳn: `pending_notes` cũng mất, vì bản đó đã cài xong
        self._write()  # ◄ ghi tệp; không ghi được thì chỉ có cảnh báo trong nhật ký
```

Điều kiện `current > before` loại ba trường hợp không nên báo: lần chạy đầu tiên (`before` là None), quay về bản cũ hơn, và số phiên bản không đọc được. Trong cả ba, tệp chỉ ghi lại phiên bản đang chạy để lần sau có cái mà so.

`updated_at` là lúc phần mềm NHẬN RA mình đã lên bản mới, không phải lúc Updater cài. Với máy cài lúc thoát rồi vài ngày sau mới mở, hạn 7 ngày tính từ lần mở đó, nên người dùng vẫn được báo.

### Dòng 160–169 — `remember_notes()`: giữ ghi chú của bản đang chờ cài

```python
    def remember_notes(self, version: str, notes: str) -> None:
        """
        Ghi lại ghi chú phát hành của bản ĐANG CHỜ CÀI (đọc từ gói đã tải), để sau khi cài xong còn có nội
        dung mà báo cho người dùng. Chỉ giữ ghi chú của một bản mới nhất.
        """
        version, notes = str(version or "").strip(), str(notes or "").strip()[:_MAX_NOTES]  # ◄ bỏ khoảng trắng thừa; ghi chú cắt còn 1000 ký tự
        if not version or self._state.get("pending_notes") == {version: notes}:  # ◄ không có phiên bản, hoặc đúng ghi chú này đã được ghi rồi
            return  # ◄ không ghi tệp: `main.py` gọi hàm này lại sau mỗi lượt kiểm tra cập nhật
        self._state["pending_notes"] = {version: notes}  # ◄ thay hẳn: chỉ giữ ghi chú của một bản
        self._write()  # ◄ ghi tệp ngay, vì phần mềm có thể thoát bất cứ lúc nào
```

Ghi chú phát hành nằm trong gói đã tải, và gói bị xóa sau khi cài. Hàm này chép ghi chú sang nhật ký trong lúc gói còn đó. `_advance()` ở lần mở sau lấy lại đúng ghi chú của phiên bản vừa cài; nếu phiên bản không khớp (ví dụ một bản mới hơn nữa đã thay thế) thì thông báo không có phần "Nội dung thay đổi".

### Dòng 171–201 — `applied_update()` và `mark_told()`

```python
    def applied_update(self, email: str, *, within_days: float = UPDATE_NOTICE_DAYS) -> Optional[AppliedUpdate]:
        """
        Bản cập nhật mà tài khoản `email` CHƯA được báo, hoặc None: máy không vừa cập nhật, đã cập nhật quá
        `within_days` ngày, hoặc tài khoản này đã được báo rồi.
        """
        previous = self._state.get("previous")  # ◄ chỉ có khi `_advance()` từng thấy bản mới hơn
        if not previous or not email:
            return None  # ◄ máy không vừa cập nhật, hoặc không biết tài khoản nào
        try:
            updated_at = datetime.fromisoformat(str(self._state.get("updated_at")))  # ◄ chuỗi ISO do `_advance()` ghi
        except ValueError:  # ◄ tệp bị sửa tay, giá trị không đọc được
            return None
        if self._now() - updated_at > timedelta(days=within_days):  # ◄ đã quá hạn báo (mặc định 7 ngày)
            return None
        told = self._state.get("told")
        if isinstance(told, list) and _account_mark(email) in told:  # ◄ tài khoản này đã được báo
            return None
        return AppliedUpdate(version=self._version, previous=str(previous),
                             notes=str(self._state.get("notes") or ""), updated_at=updated_at)

    def mark_told(self, email: str) -> None:
        """Ghi nhớ: tài khoản này đã được báo về bản cập nhật hiện tại."""
        if not self._state.get("previous") or not email:
            return
        told = self._state.get("told")
        told = list(told) if isinstance(told, list) else []  # ◄ chép ra danh sách mới; giá trị lạ thì bắt đầu lại từ rỗng
        mark = _account_mark(email)
        if mark not in told:  # ◄ chưa có thì mới thêm và ghi tệp
            told.append(mark)
            self._state["told"] = told
            self._write()
```

Hai hàm tách riêng để nơi gọi quyết định thứ tự: `_add_login_notices()` trong `src/main.py` gọi `applied_update()`, thêm thông báo vào kho, rồi mới `mark_told()`. Thêm thông báo thất bại thì tài khoản chưa bị đánh dấu, lần đăng nhập sau được báo lại.

**Vì sao có hạn 7 ngày.** Thông báo "đã cập nhật" có ích ngay sau khi cập nhật. Một tài khoản hiếm khi dùng máy này, ba tháng sau mới đăng nhập, không cần biết máy đã lên bản nào từ ba tháng trước.

**Vì sao nhớ theo tài khoản.** Một máy có thể có nhiều người đăng nhập. Người thứ nhất đã được báo thì người thứ hai vẫn chưa biết. Nếu chỉ nhớ "đã báo rồi" cho cả máy thì chỉ người đăng nhập đầu tiên sau khi cập nhật được biết.

### Dòng 204–224 — Hai thông báo về cập nhật

```python
def updated_notice(update: AppliedUpdate, machine: str = "") -> Notice:
    """Phần mềm trên máy này vừa được cập nhật: cho người dùng biết đang dùng bản nào và bản đó có gì mới."""
    where = f"Máy {machine}" if machine else "Phần mềm trên máy này"  # ◄ có tên máy thì nêu tên, để phân biệt khi một tài khoản dùng nhiều máy
    body = f"{where} đã được cập nhật từ phiên bản {update.previous} lên {update.version}."
    if update.notes:
        body += f"\n\nNội dung thay đổi:\n{update.notes}"  # ◄ ghi chú phát hành nằm sau một dòng trống
    # ◄ mức `success`, loại `update`; mã gồm phiên bản và tên máy
    return Notice(f"Phần mềm đã cập nhật lên phiên bản {update.version}", body, "success", "update",
                  _identifier("app.updated", update.version, machine or "local"))  # ◄ không có tên máy thì dùng chữ "local"


def pending_update_notice(version: str) -> Notice:
    """
    Bản mới đã tải từ lâu mà chưa được cài vì phần mềm chưa thoát (nằm dưới khay hệ thống nhiều ngày). Chỉ
    có nghĩa với lần chạy này của máy này nên không lưu vào CSDL.
    """
    return Notice(
        "Có bản cập nhật đang chờ cài",
        f"Phiên bản {version} đã tải xong nhưng chưa được cài vì phần mềm chưa thoát. Hãy lưu công việc, thoát "
        "hẳn phần mềm (bấm chuột phải vào biểu tượng ở khay hệ thống, chọn \"Đóng chương trình\") rồi mở lại "
        "để dùng bản mới.",
        "info", "update", _identifier("app.update.pending", version), persist=False)  # ◄ `persist=False`: chỉ nằm trong bộ nhớ
```

Ví dụ nội dung của thông báo thứ nhất:

```text
Phần mềm đã cập nhật lên phiên bản 1.0.5
Máy PC-KETOAN đã được cập nhật từ phiên bản 1.0.4 lên 1.0.5.

Nội dung thay đổi:
Sửa lỗi xuất báo cáo tháng.
```

**Vì sao mã có tên máy.** Thông báo này được lưu vào CSDL theo tài khoản. Một tài khoản dùng hai máy, cả hai đều vừa cập nhật: không có tên máy trong mã thì thông báo của máy thứ hai trùng mã với máy thứ nhất và chỉ cập nhật dòng cũ (có thể đã đọc), người dùng không biết máy thứ hai cũng đã lên bản mới.

**Vì sao thông báo thứ hai không lưu.** "Hãy thoát phần mềm để cài bản mới" chỉ đúng với lần chạy này của máy này. Lưu vào CSDL thì người dùng thấy nó ở máy khác, nơi bản mới có thể đã được cài. `main.py` gọi hàm này khi bản đã tải chờ quá `UPDATE_PENDING_NOTICE_HOURS` (24 giờ).

### Dòng 227–244 — Thông báo "tài khoản mới chờ kích hoạt"

```python
# ---------------------------------------------------------------------------
# Tài khoản
# ---------------------------------------------------------------------------

def pending_account_id(user_id: Any) -> str:
    """Mã của thông báo "tài khoản mới chờ kích hoạt" ứng với một tài khoản."""
    return _identifier("account.pending", user_id)  # ◄ dạng `account.pending.<mã tài khoản>`


def new_account_notice(user_name: str, email: str, user_id: Any = None) -> Notice:
    """Có người vừa tự đăng ký: tài khoản chưa dùng được cho tới khi một quản trị viên kích hoạt."""
    name, address = str(user_name or "").strip(), str(email or "").strip()  # ◄ bỏ khoảng trắng thừa; None thành chuỗi rỗng
    # ◄ có cả tên và email thì ghi "Tên (email)"; thiếu một thì ghi cái còn lại; thiếu cả hai thì ghi "Một người dùng"
    who = f"{name} ({address})" if name and address else (name or address or "Một người dùng")
    return Notice(
        "Tài khoản mới chờ kích hoạt",
        f"{who} vừa đăng ký tài khoản và chưa đăng nhập được. Mở trang \"{HOME_NAV}\", chọn tài khoản này "  # ◄ nêu luôn việc cần làm và làm ở trang nào
        "rồi bấm \"Kích hoạt tài khoản\".",
        # ◄ không có `user_id` thì lấy email (chữ thường) hoặc tên làm phần chi tiết của mã
        "info", "account", pending_account_id(user_id or address.lower() or name))
```

Tài khoản tự đăng ký không dùng được cho tới khi quản trị viên kích hoạt. Trước khi có thông báo này, quản trị viên chỉ biết khi người đăng ký gọi điện hỏi, hoặc khi tự mở Trang chủ ra xem.

`pending_account_id()` là hàm riêng vì mã được dùng ở hai nơi: lúc gửi (`new_account_notice()`) và lúc dọn (`resolve_new_account()`). Hai nơi phải ra đúng một chuỗi.

### Dòng 247–274 — `notify_new_account()` và `resolve_new_account()`

```python
def notify_new_account(database: Any, user_name: str, email: str, user_id: Any = None) -> bool:
    """
    Báo cho mọi quản trị viên rằng có tài khoản mới chờ kích hoạt. Gọi ngay sau khi đăng ký thành công (ở luồng
    nền). Không bao giờ ném lỗi: việc đăng ký đã xong, báo không được thì chỉ ghi log.
    """
    if not callable(getattr(database, "send_notification", None)):  # ◄ dịch vụ CSDL không có hàm này (bản giả lập trong kiểm thử)
        return False  # ◄ không gửi được, nhưng cũng không phải lỗi
    try:
        # ◄ người nhận: mọi tài khoản đang kích hoạt có quyền Admin
        result = new_account_notice(user_name, email, user_id).send(database, permission=PERMISSION["ADMIN"])
        return bool(isinstance(result, dict) and result.get("success"))  # ◄ True khi câu lệnh chạy được, kể cả khi không có quản trị viên nào để nhận
    except Exception:  # pylint: disable=broad-except
        logger.warning("Không báo được cho quản trị viên về tài khoản mới chờ kích hoạt", exc_info=True)  # ◄ kèm vết lỗi; việc đăng ký vẫn thành công
        return False


def resolve_new_account(database: Any, user_id: Any) -> bool:
    """
    Tài khoản đã được kích hoạt: đánh dấu đã đọc thông báo "chờ kích hoạt" của tài khoản đó cho MỌI quản trị
    viên, để người khác không phải mở ra xem một việc đã xong. Không bao giờ ném lỗi.
    """
    # ◄ không có mã tài khoản thì không dựng được mã thông báo
    if not user_id or not callable(getattr(database, "resolve_notifications", None)):
        return False
    try:
        result = database.resolve_notifications(pending_account_id(user_id))  # ◄ cùng mã với lúc gửi; nguồn mặc định "local"
        return bool(isinstance(result, dict) and result.get("success"))
    except Exception:  # pylint: disable=broad-except
        logger.warning("Không đánh dấu được thông báo tài khoản chờ kích hoạt là đã xử lý", exc_info=True)  # ◄ kèm vết lỗi; việc kích hoạt vẫn thành công
        return False
```

| Hàm | Nơi gọi | Lúc nào |
|---|---|---|
| `notify_new_account()` | `create_new_account_login_in_thread()` trong `src/gui/login_gui.py` | Đăng ký bằng email và mật khẩu xong, tài khoản chưa kích hoạt |
| `notify_new_account()` | Nhánh `CREATED_PENDING` trong `src/services/auth_adapter.py` | Đăng nhập Google/Facebook lần đầu, tài khoản vừa được tạo |
| `resolve_new_account()` | `activate_account_user()` trong `src/gui/home_window.py` | Quản trị viên kích hoạt tài khoản thành công |

**Hai hàm không bao giờ ném lỗi.** Chúng chạy sau khi việc chính (đăng ký, kích hoạt) đã xong. CSDL chưa có bảng thông báo, mất mạng, hay lỗi bất kỳ chỉ làm mất một thông báo, không được làm hỏng việc chính. `except Exception` ở đây có chú thích `pylint: disable=broad-except` và ghi nhật ký, đúng quy ước của dự án.

**Trường hợp không dọn được.** `resolve_new_account()` dựng mã từ `user_id`. Nếu lúc đăng ký không lấy được `UserId` (mã được dựng từ email), hai mã không khớp và thông báo không tự chuyển thành đã đọc; quản trị viên tự bấm "đã đọc". Hai nơi gọi hiện tại đều truyền `UserId` khi CSDL trả về.

**Người đăng ký đang chờ không nhận thông báo nào.** Họ chưa đăng nhập được nên không có chuông. Màn hình đăng nhập đã báo họ chờ quản trị viên kích hoạt.

### Dòng 277–301 — `new_device_notice()`: có nên báo không

```python
# ---------------------------------------------------------------------------
# Bảo mật: đăng nhập trên thiết bị mới
# ---------------------------------------------------------------------------

def new_device_notice(rows: Iterable[Dict[str, Any]]) -> Optional[Notice]:
    """
    Tài khoản vừa đăng nhập trên một máy chưa từng dùng trong lịch sử đăng nhập còn giữ: báo cho chủ tài
    khoản, vì nếu không phải họ thì mật khẩu đã lộ.
    - rows: kết quả của MyDatabase.list_own_login_devices() (cột DeviceInfo, CreatedAt, IsCurrent).

    Trả None khi không có gì để báo: máy này đã từng dùng; đây là lần đăng nhập đầu tiên của tài khoản; hoặc
    lịch sử chỉ gồm phiên kiểu cũ không ghi tên máy (không đủ căn cứ để nói là "mới").
    """
    rows = list(rows or [])  # ◄ chép thành danh sách, để duyệt được nhiều lần
    current = next((row for row in rows if row.get("IsCurrent")), None)  # ◄ dòng của chính phiên vừa đăng nhập
    if current is None:
        return None  # ◄ không thấy phiên hiện tại: không có căn cứ
    device = parse_device_info(current.get("DeviceInfo"))  # ◄ tách tên máy, người dùng Windows, địa chỉ
    if not device.machine:  # ◄ phiên kiểu cũ không ghi tên máy
        return None
    # ◄ tên máy của mọi lần đăng nhập TRƯỚC, so không phân biệt hoa thường (`casefold`)
    known = {parse_device_info(row.get("DeviceInfo")).machine.casefold()
             for row in rows if not row.get("IsCurrent")}
    known.discard("")  # ◄ bỏ các phiên không ghi tên máy
    # ◄ `not known`: chưa có lần đăng nhập nào trước đó để so; vế sau: máy này đã từng dùng
    if not known or device.machine.casefold() in known:
        return None
```

| Lịch sử đăng nhập của tài khoản | Kết quả |
|---|---|
| Chỉ có phiên vừa tạo (lần đăng nhập đầu tiên) | Không báo: chưa có gì để so |
| Có phiên trước trên chính máy này | Không báo |
| Có phiên trước, đều trên máy khác | Báo |
| Các phiên trước đều là kiểu cũ, không ghi tên máy | Không báo: không đủ căn cứ để nói là "mới" |
| Phiên vừa tạo không ghi tên máy | Không báo |

Hàm thiên về KHÔNG báo khi thiếu căn cứ. Một cảnh báo bảo mật sai làm người dùng lo lắng vô ích và về sau bỏ qua cả cảnh báo đúng.

So sánh theo TÊN MÁY chứ không theo địa chỉ IP: máy xách tay đổi mạng thì đổi địa chỉ, nhưng vẫn là máy đó.

### Dòng 303–323 — `new_device_notice()`: dựng nội dung

```python
    details = []  # ◄ các chi tiết phụ, có gì ghi nấy
    if device.windows_user:
        details.append(f"người dùng Windows {device.windows_user}")
    if device.address == LOCAL_MACHINE_ADDRESS:  # ◄ phần mềm chạy ngay trên máy đặt SQL Server
        details.append("chạy ngay trên máy chủ CSDL")
    elif device.address:
        details.append(f"địa chỉ {device.address}")
    moment = current.get("CreatedAt")
    when = ""
    if isinstance(moment, datetime):
        try:
            moment = moment.astimezone() if moment.tzinfo is not None else moment  # ◄ giờ có múi giờ thì đổi sang giờ của máy này
        except (OSError, OverflowError, ValueError):
            pass  # ◄ không đổi được thì dùng nguyên giá trị
        when = f" lúc {moment:%H:%M ngày %d/%m/%Y}"  # ◄ định dạng "14:05 ngày 26/12/2026"
    body = (f"Tài khoản của bạn vừa đăng nhập trên máy {device.machine}"
            + (f" ({', '.join(details)})" if details else "") + f"{when}.\n\n"
            "Nếu không phải bạn: đổi mật khẩu ngay (\"Quên mật khẩu?\" ở màn hình đăng nhập) và báo quản trị "  # ◄ nêu việc cần làm nếu đó không phải chủ tài khoản
            "viên để đăng xuất thiết bị đó.")
    # ◄ mức `warning`, loại `security`; mã theo tên máy: mỗi thiết bị một thông báo
    return Notice("Đăng nhập trên thiết bị mới", body, "warning", "security",
                  _identifier("auth.new_device", device.machine))
```

Ví dụ nội dung:

```text
Đăng nhập trên thiết bị mới
Tài khoản của bạn vừa đăng nhập trên máy PC-KHO02 (người dùng Windows kho2, địa chỉ 192.168.1.57) lúc 14:05 ngày 26/12/2026.

Nếu không phải bạn: đổi mật khẩu ngay ("Quên mật khẩu?" ở màn hình đăng nhập) và báo quản trị viên để đăng xuất thiết bị đó.
```

**Ai thấy thông báo này.** Thông báo được thêm vào kho của phiên vừa đăng nhập, rồi `NotificationStore` ghi vào CSDL theo tài khoản. Chủ tài khoản đang mở phần mềm ở máy cũ thấy nó sau tối đa 30 giây; nếu không thì thấy ở lần đăng nhập sau. Người vừa đăng nhập ở máy mới cũng thấy, điều đó không tránh được và không gây hại.

**Giới hạn.** Tên máy do máy khách tự khai trong `DeviceInfo`. Kẻ đã có mật khẩu và cố tình khai tên trùng một máy cũ sẽ không làm phát thông báo. Thông báo này giúp phát hiện trường hợp thường gặp (mật khẩu bị dùng ở máy khác), không thay cho việc quản trị viên xem bảng phiên đăng nhập ở Trang chủ.

### Dòng 326–346 — `scheduler_notice()`: tác vụ tự động lỗi hoặc lỡ giờ

```python
# ---------------------------------------------------------------------------
# Tác vụ tự động
# ---------------------------------------------------------------------------

def scheduler_notice(event: Any, today: Optional[date] = None) -> Optional[Notice]:
    """
    Bộ lập lịch báo một công việc lỗi hoặc bị lỡ giờ chạy. Chạy thành công thì không báo (trả None).
    Mã thông báo gồm tên công việc và NGÀY: một tác vụ chạy mỗi giờ mà lỗi suốt cũng chỉ sinh một thông báo
    mỗi ngày (các lần sau cập nhật nội dung của chính thông báo đó).
    """
    day = (today or date.today()).strftime("%Y%m%d")  # ◄ ví dụ "20261226"; tham số `today` để kiểm thử truyền ngày cố định
    kind = getattr(event, "kind", "")  # ◄ `getattr(..., "")`: sự kiện thiếu thuộc tính cũng không lỗi
    name, job_id = getattr(event, "name", ""), getattr(event, "job_id", "")
    if kind == "error":  # ◄ công việc ném ngoại lệ
        # ◄ nội dung lỗi cắt còn 300 ký tự
        return Notice(f"Tác vụ tự động lỗi: {name}", str(getattr(event, "error", "") or "")[:300],
                      "error", "scheduler", _identifier("scheduler.error", day, job_id))  # ◄ mã: `scheduler.error.<ngày>.<mã công việc>`
    if kind == "missed":  # ◄ lỡ giờ và không được chạy bù
        return Notice(f"Tác vụ tự động bị lỡ giờ chạy: {name}",
                      f"Phần mềm không chạy vào giờ đã hẹn. Xem trang {SCHEDULE_NAV}.",  # ◄ chỉ đường tới trang Lập lịch
                      "warning", "scheduler", _identifier("scheduler.missed", day, job_id))
    return None  # ◄ `executed`, `skipped`: không báo
```

| Sự kiện của bộ lập lịch | Thông báo | Mức độ |
|---|---|---|
| `error` | "Tác vụ tự động lỗi: <tên>", kèm nội dung lỗi | `error` |
| `missed` | "Tác vụ tự động bị lỡ giờ chạy: <tên>" | `warning` |
| `executed`, `skipped` | Không có | |

**Vì sao mã có ngày.** Một tác vụ chạy mỗi giờ mà lỗi suốt sẽ phát 24 sự kiện mỗi ngày. Mã `scheduler.error.<ngày>.<mã công việc>` làm 24 sự kiện đó trùng mã: kho chỉ giữ một dòng, cập nhật nội dung theo lần lỗi gần nhất, và giữ trạng thái đã đọc nếu người dùng đã xem. Sang ngày hôm sau mã đổi, nên lỗi kéo dài vẫn được nhắc lại mỗi ngày một lần.

**Ai nhận.** Hàm này không quyết định. `_on_scheduler_event()` trong `src/main.py` chỉ gọi nó khi người đang đăng nhập mở được trang Lập lịch (xem [05_main.md](05_main.md)).

**Thêm một thông báo mới.** Viết một hàm `ten_viec_notice(...)` trả về `Notice` với mã cố định dựng bằng `_identifier()`, thêm kiểm thử vào `tests/test_app_notices.py`, rồi gọi ở nơi sự việc xảy ra: `notice.add_to(self.context.notifications)` cho người đang đăng nhập, hoặc `notice.send(self.db, permission=...)` cho người khác. Hướng dẫn đầy đủ: [HUONG_DAN_THONG_BAO.md](../HUONG_DAN_THONG_BAO.md), mục 5.
