# Dịch vụ thông báo: kho dùng chung và nguồn từ Notification Server

Tệp này đứng sau cái chuông ở thanh trên cùng. Nó giữ danh sách thông báo trong bộ nhớ để mọi trang cùng ghi, cùng đọc,
và lấy thêm thông báo từ dự án "Notification Server" bằng một luồng nền. Hai phần tách rời nhau: chưa cấu hình máy chủ
thì chuông vẫn dùng được cho thông báo nội bộ. Kho chỉ giữ thông báo trong 30 ngày (`NOTIFICATION_KEEP_DAYS`). Việc ghi
thông báo xuống CSDL để lần mở sau còn thấy nằm ở tệp khác: [12f_luu_thong_bao.md](12f_luu_thong_bao.md).

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/notification_service.py`](../../src/services/notification_service.py) | 971 | Kho thông báo `NotificationCenter`; cấu hình, lớp gọi API và luồng nền lấy thông báo từ Notification Server |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Cách cấu hình và sử dụng (không đi vào mã): [`docs/HUONG_DAN_THONG_BAO.md`](../HUONG_DAN_THONG_BAO.md).

---

## `src/services/notification_service.py`

**Vai trò.** `src/main.py` tạo một `NotificationCenter` duy nhất lúc khởi động, đưa cho chuông (`TopBar` →
`src/gui/notification_bell.py`) và cho các trang qua `self.context.notifications` (`src/core/context.py`). Sau mỗi lần
đăng nhập, `_start_notifications()` trong `src/main.py` tạo một `NotificationServerSource` mới; khi đăng xuất hoặc thoát,
`_stop_notifications()` dừng nó. Cũng ở hai chỗ đó, `NotificationStore` (`src/services/notification_store.py`) được bật và
tắt: nó nghe kho qua `subscribe()` và nạp thông báo đã lưu bằng `restore()`. Tệp dựa vào `get_secret()` (`src/services/secret_store.py`) để đọc cấu hình, vào
`requests` để gọi API và vào `websockets` (nếu đã cài) để nhận tức thời. Tệp không đụng tới widget nào.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng số | 1–71 | Tên nguồn, mức độ, sự kiện, trạng thái kết nối |
| `Notification` | 74–90 | Một thông báo, không sửa được sau khi tạo |
| `NotificationCenter` | 93–352 | Kho trong bộ nhớ, an toàn với nhiều luồng, phát sự kiện cho nơi đã đăng ký; tự bỏ thông báo quá hạn giữ |
| — trong đó `restore()` | 201–231 | Nạp lại thông báo đã lưu mà không dội bong bóng |
| `NotificationServerSettings` | 359–401 | Đọc cấu hình `NOTIFICATION_*` |
| `NotificationApiError`, `NotificationAuthError` | 404–413 | Lỗi khi gọi máy chủ |
| `parse_time()`, `notification_from_feed()`, `notification_from_event()` | 416–463 | Đổi dữ liệu máy chủ thành `Notification` |
| `NotificationServerClient` | 466–586 | Gọi REST: đăng nhập, lịch sử, đánh dấu đã đọc, xin vé WebSocket; ước lượng giờ máy chủ |
| `default_ws_connect()`, `_RealtimeRejected` | 589–613 | Hàm mở WebSocket nếu có thư viện (có thể bỏ kiểm tra chứng chỉ); lỗi "bị từ chối hẳn" |
| `NotificationServerSource` | 616–937 | Luồng nền: đồng bộ, nghe WebSocket hoặc hỏi định kỳ, thử lại khi lỗi |
| — trong đó `_listen_guarded()` | 778–802 | Xử lý lỗi riêng của WebSocket khi API vẫn tốt |
| — trong đó `_initial_cursor()` | 893–904 | Con trỏ sự kiện ban đầu theo giờ máy chủ |
| `_main()` | 940–971 | Chạy thử từ dòng lệnh |

### Dòng 1–31 — Docstring đầu tệp

```python
"""    # ◄ chuỗi mô tả tệp; dòng 12–16 liệt kê đúng các địa chỉ API mà mã bên dưới gọi
Thông báo trong phần mềm. Gồm hai phần tách rời nhau:

1. NotificationCenter - KHO thông báo dùng chung, nằm trong bộ nhớ. Chuông ở thanh trên cùng
   (gui/notification_bell.py) chỉ đọc kho này. Trang nào cũng tự báo được cho người dùng:

       self.context.notifications.add("Xuất báo cáo xong", "Tệp nằm ở D:\\BaoCao", severity="success")

   Kho chỉ giữ thông báo trong NOTIFICATION_KEEP_DAYS ngày. Việc LƯU thông báo vào CSDL (bảng
   dbo.UserNotifications) để thoát phần mềm không mất do services/notification_store.py lo: nó nghe kho
   này, ghi lại ở luồng nền và nạp lại lúc đăng nhập. Kho không biết gì về CSDL.

2. NotificationServerSource - NGUỒN lấy thông báo từ dự án "Notification Server" rồi đổ vào kho.
   Nguồn chạy ở một luồng nền riêng, theo đúng giao thức của máy chủ đó:

       POST /auth/login                 -> lấy JWT (hết hạn thì tự đăng nhập lại)
       GET  /notifications/feed         -> lịch sử + số chưa đọc
       POST /notifications/ws-ticket    -> vé dùng một lần để mở WebSocket
       ws://.../ws/events?ticket=...    -> nhận thông báo mới tức thời (cần thư viện `websockets`)
       POST /notifications/{id}/read, /notifications/read-all

   Chưa cài `websockets` hoặc chưa khai báo NOTIFICATION_WS_URL thì nguồn tự chuyển sang HỎI ĐỊNH KỲ
   (mặc định 30 giây một lần) - vẫn chạy được, chỉ chậm hơn.

Cấu hình (xem .env.example và docs/HUONG_DAN_THONG_BAO.md): NOTIFICATION_API_URL, NOTIFICATION_WS_URL,
NOTIFICATION_USERNAME, NOTIFICATION_PASSWORD. Bốn giá trị đều đọc qua services.secret_store.get_secret()
nên có thể cấp bằng .env, kho của máy hoặc nhúng vào exe - người dùng cuối không cần biết.

Muốn nối một nguồn khác (máy chủ riêng, hàng đợi, bảng trong CSDL...): viết một lớp có start()/stop() và
gọi center.add(...) hoặc center.replace_source(...) - không phải sửa giao diện.
"""
```

Docstring nêu sẵn điểm mở rộng: muốn có nguồn khác thì viết lớp có `start()`/`stop()` rồi ghi vào kho, giao diện không
phải đổi vì chuông chỉ biết tới kho.

### Dòng 32–51 — Import và bộ ghi nhật ký

```python
from __future__ import annotations    # ◄ giữ chú thích kiểu ở dạng chuỗi, không tính lúc nạp tệp

import json    # ◄ đọc tin nhắn WebSocket (chuỗi JSON)
import logging    # ◄ ghi nhật ký
import queue    # ◄ hàng đợi an toàn luồng, chuyển thao tác "đã đọc" từ giao diện sang luồng nền
import random    # ◄ thêm độ trễ ngẫu nhiên khi thử lại, để nhiều máy không cùng ập vào máy chủ một lúc
import ssl    # ◄ chỉ dùng khi phải tắt kiểm tra chứng chỉ của kết nối `wss://`
import threading    # ◄ luồng nền, khóa và cờ báo hiệu
import time    # ◄ `time()` cho giờ thật (con trỏ sự kiện, giờ máy chủ), `monotonic()` đo khoảng thời gian
import uuid    # ◄ sinh mã ngẫu nhiên cho thông báo không được đặt mã
# ◄ `dataclass` tự sinh hàm khởi tạo cho lớp dữ liệu; `replace` tạo bản sao có sửa vài trường
from dataclasses import dataclass, replace
from datetime import datetime, timedelta    # ◄ giờ tạo của thông báo; `timedelta` biểu diễn hạn giữ 30 ngày
from email.utils import parsedate_to_datetime    # ◄ đọc giờ trong tiêu đề HTTP `Date`, dạng "Sat, 26 Dec 2026 01:00:00 GMT"
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple    # ◄ các kiểu dùng trong chú thích
from urllib.parse import urlencode    # ◄ ghép tham số vào URL WebSocket, tự mã hóa ký tự đặc biệt

from services.secret_store import get_secret    # ◄ đọc giá trị cấu hình từ .env hoặc các kho khóa bí mật
# ◄ ba giá trị mặc định: hạn giữ (ngày), sức chứa của kho, chu kỳ hỏi máy chủ
from utils.constants import NOTIFICATION_KEEP_DAYS, NOTIFICATION_MAX_ITEMS, NOTIFICATION_POLL_SECONDS

logger = logging.getLogger(__name__)    # ◄ bộ ghi nhật ký mang tên `services.notification_service`
```

`requests` và `websockets` không có ở đây: chúng chỉ được nạp khi thật sự cần (dòng 473 và 596), nên máy không dùng máy
chủ thông báo không phải trả thời gian nạp.

### Dòng 53–71 — Hằng số: nguồn, mức độ, sự kiện, trạng thái

```python
SOURCE_LOCAL = "local"      # Thông báo do chính phần mềm tạo ra    # ◄ nhãn nguồn mặc định khi một trang gọi `add()`
SOURCE_SERVER = "server"    # Thông báo lấy từ Notification Server    # ◄ nhãn nguồn máy chủ; dùng để xóa riêng phần này khi đăng xuất
SEVERITIES = ("info", "success", "warning", "error", "critical")    # ◄ các mức độ hợp lệ; giá trị lạ bị đổi thành "info"

# Sự kiện gửi tới các hàm đã subscribe()
EVENT_ADDED = "added"        # Có thông báo mới (kèm thông báo đó)    # ◄ chuông dựa vào sự kiện này để hiện bong bóng khi cửa sổ đang ẩn
# ◄ nguồn máy chủ nghe sự kiện này để báo lại cho máy chủ
EVENT_READ = "read"          # Người dùng vừa đánh dấu đã đọc một thông báo (kèm thông báo đó)
EVENT_READ_ALL = "read_all"  # Người dùng vừa đánh dấu đã đọc tất cả    # ◄ tương tự, cho nút "đánh dấu đã đọc tất cả"
# ◄ không kèm thông báo nào vì thay đổi quá nhiều
EVENT_RESET = "reset"        # Danh sách thay đổi nhiều (đồng bộ lại, xóa...): hãy vẽ lại toàn bộ
# ◄ nơi nghe đọc lại `center.status` để biết trạng thái mới
EVENT_STATUS = "status"      # Trạng thái kết nối máy chủ thông báo thay đổi

# Trạng thái của nguồn máy chủ (để hiển thị trong bảng thông báo)
STATUS_OFF = "off"                # Chưa cấu hình máy chủ thông báo    # ◄ cũng là trạng thái sau khi đăng xuất
STATUS_CONNECTING = "connecting"    # ◄ đang tạo kết nối lần đầu trong phiên
STATUS_REALTIME = "realtime"      # Đang nối WebSocket: thông báo tới tức thời    # ◄ đang nhận tức thời
STATUS_POLLING = "polling"        # Đang hỏi định kỳ    # ◄ đang chạy chế độ chậm hơn, mỗi 30 giây một lần
STATUS_ERROR = "error"    # ◄ có lỗi, chi tiết nằm ở phần tử thứ hai của `status`

# ◄ kiểu của hàm lắng nghe: nhận (tên sự kiện, thông báo hoặc None), không trả gì
Listener = Callable[[str, Optional["Notification"]], None]
```

Ở dòng 71, `"Notification"` để trong dấu nháy vì lớp này tới dòng 75 mới được định nghĩa.

### Dòng 74–90 — `Notification`: một thông báo

```python
@dataclass(frozen=True)    # ◄ `frozen=True`: tạo xong không sửa được, nên nhiều luồng cùng đọc mà không cần khóa
class Notification:    # ◄ đơn vị dữ liệu duy nhất đi từ nguồn, qua kho, tới chuông
    """Một thông báo. Bất biến: muốn đổi (ví dụ đánh dấu đã đọc) thì kho tạo bản sao mới."""
    notification_id: str    # ◄ mã của máy chủ, mã cố định do nơi tạo đặt, hoặc "local-<32 ký tự hex>" do kho tự đặt
    title: str    # ◄ dòng chữ đậm trong bảng thông báo
    body: str = ""    # ◄ nội dung chi tiết, có thể trống
    severity: str = "info"                  # info | success | warning | error | critical    # ◄ mức độ, một trong `SEVERITIES`
    # ◄ ví dụ "scheduler" cho thông báo từ bộ lập lịch
    kind: str = ""                          # Loại thông báo (notification_type của máy chủ), để lọc nếu cần
    # ◄ không kèm múi giờ; mọi giờ trong kho phải cùng kiểu này mới so sánh được
    created_at: Optional[datetime] = None   # Giờ địa phương của máy này
    read: bool = False    # ◄ False = còn tính vào số trên huy hiệu của chuông
    source: str = SOURCE_LOCAL    # ◄ cho biết thông báo do ai tạo
    # ◄ kho không dùng cờ này; `NotificationStore` đọc nó để quyết định có ghi hay không
    persist: bool = True                    # False = chỉ nằm trong bộ nhớ, không ghi vào bảng dbo.UserNotifications

    @property    # ◄ `@property`: gọi như thuộc tính, `item.key`, không cần dấu ngoặc
    def key(self) -> Tuple[str, str]:    # ◄ trả về cặp (nguồn, mã)
        """Khóa duy nhất trong kho: hai nguồn khác nhau được phép trùng mã thông báo."""
        return self.source, self.notification_id    # ◄ cặp này là khóa của từ điển trong kho
```

### Dòng 93–113 — `NotificationCenter`: khởi tạo kho

```python
class NotificationCenter:    # ◄ chỉ nằm trong bộ nhớ; ghi xuống CSDL là việc của `NotificationStore`
    """
    Kho thông báo dùng chung. An toàn với nhiều luồng: nguồn máy chủ ghi từ luồng nền, giao diện đọc ở
    luồng giao diện. Hàm đã subscribe() được gọi NGAY TRÊN LUỒNG vừa thay đổi kho, nên phía giao diện phải
    tự chuyển về luồng giao diện (xem NotificationBell).
    """

    # ◄ mặc định giữ tối đa 200 thông báo, mỗi thông báo tối đa 30 ngày
    def __init__(self, max_items: int = NOTIFICATION_MAX_ITEMS, keep_days: float = NOTIFICATION_KEEP_DAYS) -> None:
        self._max_items = max(10, int(max_items))    # ◄ tối thiểu 10, phòng khi truyền số quá nhỏ
        self._keep = timedelta(days=max(1.0, float(keep_days)))    # Thông báo cũ hơn thế này thì bỏ    # ◄ tối thiểu 1 ngày
        self._lock = threading.RLock()    # ◄ khóa vào lại được: cùng một luồng giữ khóa rồi vẫn khóa tiếp được, không tự treo
        self._items: Dict[Tuple[str, str], Notification] = {}    # ◄ các thông báo, tra theo (nguồn, mã)
        # ◄ số thứ tự lúc thêm vào
        self._order: Dict[Tuple[str, str], int] = {}        # Thứ tự thêm vào, dùng khi hai thông báo cùng giờ
        self._sequence = 0    # ◄ bộ đếm tăng dần, chỉ dùng để xếp thứ tự (mã thông báo không còn lấy từ đây)
        self._listeners: List[Listener] = []    # ◄ các hàm cần gọi khi kho thay đổi
        # ◄ để phân biệt lần đồng bộ đầu với các lần sau
        self._synced_sources: set = set()                   # Nguồn đã đồng bộ ít nhất một lần
        # ◄ ví dụ máy chủ báo 120 chưa đọc nhưng chỉ tải về 50
        self._extra_unread: Dict[str, int] = {}             # Số chưa đọc trên máy chủ mà chưa tải về
        # Thông báo người dùng VỪA đánh dấu đã đọc ở đây mà nguồn (máy chủ) có thể chưa kịp ghi nhận:
        # lần đồng bộ sau vẫn giữ là đã đọc, tới khi chính nguồn xác nhận.
        self._locally_read: set = set()    # ◄ tập khóa (nguồn, mã); chỉ có thông báo của máy chủ, không có thông báo nội bộ
        self._status: Tuple[str, str] = (STATUS_OFF, "")    # ◄ (trạng thái, chi tiết), lúc đầu là "chưa nối máy chủ"
```

**An toàn luồng.** Luồng nền ghi, luồng giao diện đọc, nên mọi chỗ chạm vào các trường trên đều nằm trong
`with self._lock`: khóa được lấy khi vào khối và luôn được trả khi ra, kể cả khi có lỗi.

### Dòng 115–135 — `subscribe()` và `_emit()`: đăng ký và phát sự kiện

```python
    # ------------------------------------------------------------ đăng ký lắng nghe
    def subscribe(self, listener: Listener) -> Callable[[], None]:    # ◄ chuông và nguồn máy chủ đều đăng ký qua hàm này
        """Đăng ký hàm nhận (tên sự kiện, thông báo hoặc None). Trả về hàm hủy đăng ký."""
        with self._lock:    # ◄ hai luồng cùng đăng ký không làm hỏng danh sách
            self._listeners.append(listener)    # ◄ thêm hàm vào danh sách được gọi

        def unsubscribe() -> None:    # ◄ hàm con nhớ được `listener` của lần đăng ký này
            with self._lock:    # ◄ hủy cũng phải giữ khóa
                if listener in self._listeners:    # ◄ gọi hủy hai lần không gây lỗi
                    self._listeners.remove(listener)    # ◄ từ giờ hàm này không được gọi nữa
        return unsubscribe    # ◄ nơi đăng ký giữ lại hàm này để hủy khi đóng

    def _emit(self, event: str, notification: Optional[Notification] = None) -> None:    # ◄ báo cho mọi nơi đang nghe
        with self._lock:    # ◄ chỉ giữ khóa trong lúc chép danh sách
            listeners = list(self._listeners)    # ◄ bản sao: có nơi hủy đăng ký giữa chừng cũng không làm hỏng vòng lặp
        for listener in listeners:    # ◄ gọi lần lượt, ngoài khóa
            try:    # ◄ bọc riêng từng hàm
                listener(event, notification)    # ◄ chạy ngay trên luồng vừa thay đổi kho
            except Exception:  # pylint: disable=broad-except    # ◄ bắt mọi lỗi của nơi nghe
                # Một nơi lắng nghe lỗi không được làm hỏng nơi khác hay luồng đang ghi kho
                logger.exception("Lỗi trong hàm lắng nghe thông báo")    # ◄ ghi kèm vết lỗi vào nhật ký rồi đi tiếp
```

Hàm lắng nghe được gọi sau khi đã trả khóa, nên hàm chậm không chặn luồng khác đọc kho. Đổi lại, nơi nghe không được chạm
thẳng vào widget: `NotificationBell._on_center_event()` chỉ xếp việc vào hàng đợi của luồng giao diện.

### Dòng 137–168 — Đọc kho: `items()`, `unread_count`, `status`

```python
    # ------------------------------------------------------------ đọc
    def items(self) -> List[Notification]:    # ◄ bảng thông báo gọi hàm này mỗi lần vẽ lại
        """Mọi thông báo còn trong hạn giữ, mới nhất đứng trước."""
        with self._lock:    # ◄ không để luồng khác sửa từ điển giữa lúc sắp xếp
            cutoff = self._cutoff()    # ◄ mốc hạn giữ tính tại lúc gọi
            # ◄ lọc lúc ĐỌC: phần mềm mở nhiều ngày thì thông báo vừa quá hạn cũng không hiện ra nữa
            return sorted((item for item in self._items.values() if not self._expired(item, cutoff)),
                          key=self._sort_key, reverse=True)    # ◄ `reverse=True`: mới nhất đứng đầu

    def _sort_key(self, item: Notification):    # ◄ tiêu chí sắp xếp dùng chung cho `items()` và `_trim()`
        # ◄ theo giờ tạo trước, trùng giờ thì theo thứ tự thêm; thiếu giờ thì coi là cũ nhất
        return (item.created_at or datetime.min, self._order.get(item.key, 0))

    def _cutoff(self) -> datetime:    # ◄ dùng chung cho đọc, đếm và `_trim()`
        """Mốc thời gian: thông báo tạo trước mốc này đã quá hạn giữ."""
        return datetime.now() - self._keep    # ◄ giờ địa phương, cùng kiểu với `created_at`

    @staticmethod    # ◄ không cần `self`: chỉ so hai giá trị được truyền vào
    def _expired(item: Notification, cutoff: datetime) -> bool:    # ◄ True = đã quá hạn giữ
        return item.created_at is not None and item.created_at < cutoff    # ◄ thiếu giờ tạo thì không coi là quá hạn

    @property    # ◄ đọc như thuộc tính: `center.unread_count`
    def unread_count(self) -> int:    # ◄ con số trên huy hiệu của chuông
        """Số thông báo chưa đọc (gồm cả phần máy chủ báo còn nhưng chưa tải về)."""
        with self._lock:    # ◄ hai phép đếm phải cùng nhìn một trạng thái của kho
            cutoff = self._cutoff()    # ◄ cùng mốc với `items()`, để huy hiệu khớp với danh sách
            # ◄ đếm các thông báo chưa đọc, còn trong hạn giữ, đang có trong kho
            loaded = sum(1 for item in self._items.values() if not item.read and not self._expired(item, cutoff))
            return loaded + sum(self._extra_unread.values())    # ◄ cộng phần máy chủ báo còn nhưng chưa tải

    @property    # ◄ đọc như thuộc tính: `center.status`
    def status(self) -> Tuple[str, str]:    # ◄ bảng thông báo dùng để hiện dòng trạng thái kết nối
        """(trạng thái, chi tiết) của nguồn máy chủ thông báo."""
        with self._lock:    # ◄ lấy khóa để đọc giá trị mới nhất
            return self._status    # ◄ cặp này không sửa được nên trả thẳng ra ngoài
```

### Dòng 170–199 — `add()`: thêm một thông báo

```python
    # ------------------------------------------------------------ ghi
    # ◄ dấu `*`: các tham số sau nó phải ghi rõ tên khi gọi
    def add(self, title: str, body: str = "", *, severity: str = "info", kind: str = "",
            # ◄ thông báo nội bộ thường bỏ trống mã và giờ
            notification_id: Optional[str] = None, created_at: Optional[datetime] = None,
            # ◄ `persist=False`: thông báo không được ghi vào CSDL; trả về thông báo đã lưu
            read: bool = False, source: str = SOURCE_LOCAL, persist: bool = True) -> Notification:
        """
        Thêm một thông báo (gọi được từ mọi luồng). Trùng (source, notification_id) với thông báo đã có
        thì cập nhật nội dung và giữ nguyên trạng thái đã đọc.
        - persist=False: thông báo chỉ nằm trong bộ nhớ (không ghi vào CSDL). Dùng cho tin chỉ có nghĩa
          trong lần chạy này của máy này.
        """
        with self._lock:    # ◄ từ kiểm tra trùng tới lúc lưu phải là một việc liền mạch
            self._sequence += 1    # ◄ mỗi lần thêm tăng một, kể cả khi trùng mã
            # Mã tự sinh phải khác nhau giữa các lần mở phần mềm: thông báo cũ được nạp lại từ CSDL, mã
            # đếm từ 1 sẽ trùng với mã của lần chạy trước và bị coi là "cập nhật thông báo cũ"
            # ◄ `uuid4().hex`: 32 ký tự hex ngẫu nhiên, coi như không bao giờ trùng
            identifier = str(notification_id) if notification_id else f"local-{uuid.uuid4().hex}"
            item = Notification(    # ◄ chuẩn hóa mọi giá trị trước khi lưu
                # ◄ tiêu đề trống được thay bằng câu mặc định
                notification_id=identifier, title=str(title or "(không có tiêu đề)"), body=str(body or ""),
                # ◄ mức độ lạ đổi thành "info" để giao diện luôn có màu tương ứng
                severity=severity if severity in SEVERITIES else "info", kind=str(kind or ""),
                created_at=created_at or datetime.now(), read=bool(read), source=source, persist=bool(persist))
            previous = self._items.get(item.key)    # ◄ thông báo cũ cùng nguồn, cùng mã (nếu có)
            if previous is not None:    # ◄ trùng: máy chủ gửi lại hoặc gửi bản sửa nội dung
                item = replace(item, read=previous.read or item.read)    # ◄ đã đọc rồi thì không quay về chưa đọc
            else:    # ◄ thông báo hoàn toàn mới
                self._order[item.key] = self._sequence    # ◄ chỉ ghi thứ tự ở lần đầu, bản cập nhật giữ chỗ cũ
            self._items[item.key] = item    # ◄ thêm mới hoặc ghi đè
            self._trim()    # ◄ vượt giới hạn thì bỏ cái cũ nhất
            kept = item.key in self._items     # False: thông báo đã quá hạn giữ nên bị bỏ ngay    # ◄ chỉ xảy ra khi nơi gọi truyền `created_at` quá cũ
        if kept or previous is not None:    # ◄ thông báo mới mà bị bỏ ngay thì không báo gì
            # ◄ mới: `EVENT_ADDED` kèm thông báo; cập nhật bản cũ: `EVENT_RESET` để vẽ lại
            self._emit(EVENT_ADDED if previous is None else EVENT_RESET, item if previous is None else None)
        return item    # ◄ nơi gọi có thể giữ mã để đánh dấu đã đọc sau này
```

Ví dụ: `self.context.notifications.add("Xuất báo cáo xong", severity="success")` tạo thông báo có khóa
`("local", "local-3f2a…")`, chuông tăng một đơn vị.

**Vì sao mã tự sinh là chuỗi ngẫu nhiên.** Trước đây mã là `local-1`, `local-2`… đếm lại từ 1 mỗi lần mở phần mềm. Khi
thông báo được lưu vào CSDL và nạp lại, thông báo đầu tiên của lần chạy mới sẽ mang đúng mã của một thông báo cũ và bị
coi là bản cập nhật của nó. Mã ngẫu nhiên tránh được việc đó. Nơi nào muốn một thông báo chỉ xuất hiện một lần (ví dụ
"đã cập nhật lên phiên bản 1.2.0") thì tự truyền `notification_id` cố định; xem `src/services/app_notices.py`.

**`kept`.** Thông báo có `created_at` cũ hơn hạn giữ bị `_trim()` bỏ ngay trong lần gọi này. Khi đó `add()` vẫn trả về
`item`, nhưng kho không chứa nó và không sự kiện nào được phát.

### Dòng 201–231 — `restore()`: nạp lại thông báo đã lưu

```python
    def restore(self, notifications: Iterable[Notification]) -> int:    # ◄ chỉ `NotificationStore` gọi, ở luồng nền của nó
        """
        Nạp lại thông báo đã lưu từ lần trước (services/notification_store.py đọc từ CSDL lúc đăng nhập).
        Khác add(): không báo "có thông báo mới" cho từng dòng (không dội bong bóng), chỉ yêu cầu vẽ lại
        một lần. Thông báo đã có sẵn trong kho thì giữ nội dung đang hiển thị, chỉ gộp trạng thái đã đọc.
        Trả về số thông báo được thêm hoặc đổi trạng thái.
        """
        changed = 0    # ◄ số thông báo thật sự thêm vào hoặc đổi trạng thái
        with self._lock:    # ◄ cả lượt nạp là một việc liền mạch: giao diện không thấy kho nạp dở
            cutoff = self._cutoff()    # ◄ mốc hạn giữ, tính một lần cho cả lượt
            # Cũ trước, mới sau: hai thông báo cùng giờ vẫn giữ đúng thứ tự đã lưu
            for item in sorted(notifications, key=lambda value: value.created_at or datetime.min):
                if self._expired(item, cutoff):    # ◄ dòng quá hạn mà CSDL chưa kịp xóa
                    continue    # ◄ không đưa vào kho
                current = self._items.get(item.key)    # ◄ thông báo cùng (nguồn, mã) đang có trong kho
                if current is None:    # ◄ chưa có: trường hợp thường gặp lúc vừa đăng nhập
                    self._sequence += 1    # ◄ cấp số thứ tự như `add()`
                    self._order[item.key] = self._sequence
                    self._items[item.key] = item    # ◄ lưu nguyên dòng đọc từ CSDL, kể cả trạng thái đã đọc
                elif item.read and not current.read:    # ◄ đã có, và CSDL biết là đã đọc (đọc ở máy khác)
                    self._items[item.key] = replace(current, read=True)    # ◄ giữ tiêu đề, nội dung đang hiển thị; chỉ bật cờ đã đọc
                else:    # ◄ đã có và không có gì mới hơn
                    continue    # ◄ bỏ qua, không tính vào `changed`
                if item.read and item.source != SOURCE_LOCAL:    # ◄ chỉ thông báo của nguồn ngoài mới cần dấu này
                    # Người dùng đã đọc ở lần trước: lượt đồng bộ với nguồn không được bật lại thành chưa đọc
                    self._locally_read.add(item.key)    # ◄ cùng tập mà `mark_read()` dùng
                changed += 1    # ◄ tới đây là có thêm hoặc có đổi
            self._trim()    # ◄ kho vừa nhận thêm nhiều dòng: giữ đúng giới hạn `max_items`
        if changed:    # ◄ không đổi gì thì không bắt chuông vẽ lại
            self._emit(EVENT_RESET)    # ◄ một sự kiện cho cả lượt, phát sau khi trả khóa; KHÔNG có `EVENT_ADDED` nên không có bong bóng
        return changed    # ◄ `NotificationStore` chỉ dùng con số này để ghi nhật ký
```

**Khác `add()` ở ba điểm.**

| | `add()` | `restore()` |
|---|---|---|
| Sự kiện | Một `EVENT_ADDED` cho mỗi thông báo mới, nên có bong bóng khi cửa sổ đang ẩn | Một `EVENT_RESET` cho cả lượt, không có bong bóng |
| Thông báo đã có trong kho | Ghi đè nội dung | Giữ nội dung đang hiển thị, chỉ gộp trạng thái đã đọc |
| Trạng thái đã đọc | Luôn là chưa đọc nếu nơi gọi không nói khác | Lấy theo dòng đã lưu |

**Vì sao sắp xếp trước khi nạp.** Hai thông báo cùng giờ tạo được phân thứ tự bằng `_order`, tức thứ tự đưa vào kho. Nạp
từ cũ tới mới thì thứ tự đó trùng với thứ tự lúc lưu.

**Vì sao ghi vào `_locally_read`.** Thông báo của Notification Server được lưu kèm trạng thái đã đọc. Lượt đồng bộ đầu
tiên sau khi đăng nhập có thể vẫn trả "chưa đọc" (máy chủ chưa nhận được thao tác của lần trước). Dấu này giữ thông báo
ở trạng thái đã đọc cho tới khi máy chủ xác nhận, giống trường hợp người dùng vừa bấm "đã đọc".

### Dòng 233–282 — `replace_source()`: thay toàn bộ thông báo của một nguồn

```python
    def replace_source(self, source: str, notifications: Iterable[Notification],    # ◄ nhận danh sách đầy đủ, không phải phần thêm
                       # ◄ `unread_total` là tổng chưa đọc theo máy chủ; `keep_missing` phải ghi rõ tên khi gọi
                       unread_total: Optional[int] = None, *, keep_missing: bool = False) -> List[Notification]:
        """
        Thay toàn bộ thông báo của MỘT nguồn bằng danh sách mới (sau khi tải lại từ máy chủ); thông báo
        của nguồn khác giữ nguyên. Trả về các thông báo CHƯA ĐỌC vừa xuất hiện so với lần đồng bộ trước
        (lần đồng bộ đầu tiên không tính, để mở phần mềm không bị dội một loạt bong bóng).
        - keep_missing=True: thông báo đang có mà danh sách mới không còn nhắc tới (đã ra khỏi lượt tải,
          đã hết hạn trên máy chủ) vẫn được GIỮ làm lịch sử cho tới khi quá hạn giữ của kho.
        """
        fresh: List[Notification] = []    # ◄ các thông báo đáng báo "mới"
        with self._lock:    # ◄ xóa cũ và thêm mới trong một lần giữ khóa: giao diện không bao giờ thấy kho trống giữa chừng
            first_sync = source not in self._synced_sources    # ◄ nguồn này chưa đồng bộ lần nào trong phiên
            self._synced_sources.add(source)    # ◄ từ lần sau không còn là lần đầu
            # ◄ giữ lại cả thông báo cũ (không chỉ khóa) để có thể đưa trở lại khi `keep_missing=True`
            previous_items = {key: item for key, item in self._items.items() if key[0] == source}
            old_keys = set(previous_items)    # ◄ khóa của các thông báo cũ thuộc nguồn này
            for key in old_keys:    # ◄ chỉ bỏ phần của nguồn này
                del self._items[key]    # ◄ thông báo nội bộ không bị đụng tới
            # ◄ đếm theo lời máy chủ, không theo trạng thái đã chỉnh tại chỗ
            source_unread = 0       # Số chưa đọc THEO NGUỒN trong phần vừa tải (để tính phần chưa tải về)
            for item in notifications:    # ◄ đưa danh sách mới vào
                if item.source != source:    # ◄ phòng khi nơi gọi ghi sai nguồn
                    item = replace(item, source=source)    # ◄ sửa lại nhãn nguồn trên bản sao
                if item.read:    # ◄ máy chủ nói đã đọc
                    # ◄ hai bên đã khớp; `discard` không báo lỗi khi khóa không có trong tập
                    self._locally_read.discard(item.key)        # Nguồn đã ghi nhận: không cần nhớ nữa
                else:    # ◄ máy chủ nói chưa đọc
                    source_unread += 1    # ◄ tính vào con số để so với `unread_total` bên dưới
                    if item.key in self._locally_read:    # ◄ nhưng người dùng vừa bấm "đã đọc" ở máy này
                        # Người dùng đã đọc nhưng kết quả này được lấy trước khi nguồn kịp ghi nhận
                        item = replace(item, read=True)    # ◄ giữ là đã đọc; khóa vẫn nằm trong tập, chờ máy chủ xác nhận
                if item.key not in self._order:    # ◄ chưa từng thấy thông báo này
                    self._sequence += 1    # ◄ cấp số thứ tự mới
                    self._order[item.key] = self._sequence    # ◄ thông báo đã thấy giữ số cũ, thứ tự không nhảy
                self._items[item.key] = item    # ◄ lưu vào kho với trạng thái đã đọc sau khi chỉnh ở trên
                # ◄ ba điều kiện: không phải lần đầu, trước đó chưa có, còn chưa đọc
                if not first_sync and item.key not in old_keys and not item.read:
                    fresh.append(item)    # ◄ ghi lại để báo sau
            if keep_missing:    # ◄ nguồn chỉ trả về một phần lịch sử (ví dụ 50 thông báo gần nhất)
                for key in old_keys - self._items.keys():    # ◄ thông báo cũ mà danh sách mới không nhắc tới
                    self._items[key] = previous_items[key]    # ◄ đưa trở lại nguyên vẹn, kể cả trạng thái đã đọc
                    if not previous_items[key].read:    # ◄ thông báo giữ lại còn chưa đọc
                        # Coi như máy chủ vẫn đang tính thông báo này là chưa đọc, để không đếm hai lần
                        source_unread += 1    # ◄ để phép trừ ở dưới không tính nó thêm một lần vào phần "chưa tải về"
            # Thông báo đã rời khỏi lịch sử của nguồn: bỏ luôn thứ tự và dấu "đã đọc tại chỗ" của nó
            # ◄ tạo danh sách khóa cần bỏ trước, rồi mới xóa khỏi từ điển
            for key in [key for key in self._order if key[0] == source and key not in self._items]:
                del self._order[key]    # ◄ không dọn thì `_order` lớn dần theo từng thông báo cũ suốt thời gian phần mềm mở
            # ◄ giữ khóa của nguồn khác, và khóa của nguồn này nếu thông báo còn trong lịch sử
            self._locally_read = {key for key in self._locally_read if key[0] != source or key in self._items}
            # ◄ phần chưa tải về = tổng của máy chủ trừ số chưa đọc trong phần vừa tải; `max(0, ...)` tránh số âm
            self._extra_unread[source] = max(0, int(unread_total) - source_unread) if unread_total is not None else 0
            self._trim()    # ◄ giữ đúng giới hạn
        self._emit(EVENT_RESET)    # ◄ yêu cầu vẽ lại toàn bộ, gọi sau khi đã trả khóa
        # ◄ mất mạng lâu rồi nối lại cũng chỉ hiện tối đa 3 bong bóng
        for item in fresh[:3]:      # Tối đa 3 lần báo "có thông báo mới" cho một lượt đồng bộ
            self._emit(EVENT_ADDED, item)    # ◄ mỗi thông báo mới một sự kiện
        return fresh    # ◄ trả đủ danh sách, không cắt còn 3
```

**`keep_missing`.** Mặc định (`False`) hàm làm đúng tên gọi: danh sách mới thay hẳn danh sách cũ. Notification Server chỉ
trả về một số thông báo gần nhất và tự xóa thông báo hết hạn, nên thay hẳn thì người dùng mất lịch sử. `_sync()` vì vậy
gọi với `keep_missing=True`: thông báo đã thấy được giữ lại cho tới khi quá hạn giữ của kho (`_trim()` ở cuối hàm bỏ
chúng). Nguồn tự viết mà muốn "bảng trong CSDL có gì thì chuông có đúng thế" thì cứ để mặc định.

**Vì sao cần `_locally_read`.** Người dùng bấm "đã đọc" đúng lúc luồng nền đang tải lịch sử. Kết quả tải về được máy chủ
lập trước khi biết việc đó nên còn ghi "chưa đọc"; lấy nguyên theo máy chủ thì thông báo bật lại thành chưa đọc ngay trước
mắt người dùng. Kho vì thế nhớ các thông báo vừa đọc tại chỗ và giữ chúng là đã đọc cho tới khi máy chủ trả về "đã đọc".

**Vì sao đếm `source_unread` riêng.** `unread_total` là con số của máy chủ, nên phải trừ đi số chưa đọc cũng theo máy chủ.
Ví dụ máy chủ báo 3 chưa đọc và cả 3 đều nằm trong phần vừa tải, người dùng vừa đọc 1 tại chỗ. Trừ theo trạng thái đã
chỉnh thì ra 3 − 2 = 1 thông báo "chưa tải" không có thật, và huy hiệu vẫn hiện 3. Trừ theo máy chủ thì ra 0, huy hiệu
hiện đúng 2.

### Dòng 284–313 — `mark_read()` và `mark_all_read()`

```python
    def mark_read(self, notification_id: str, source: Optional[str] = None) -> bool:    # ◄ `source=None`: tìm ở mọi nguồn
        """Đánh dấu đã đọc một thông báo. Trả True nếu có thay đổi."""
        with self._lock:    # ◄ tìm và sửa trong cùng một lần giữ khóa
            item = next((value for value in self._items.values()    # ◄ `next(..., None)` lấy kết quả đầu tiên, không có thì None
                         if value.notification_id == str(notification_id)    # ◄ so bằng chuỗi vì mã trong kho luôn là chuỗi
                         # ◄ chuông luôn truyền nguồn, vì hai nguồn có thể trùng mã
                         and (source is None or value.source == source)), None)
            if item is None or item.read:    # ◄ không thấy, hoặc đã đọc từ trước
                return False    # ◄ không đổi gì thì không phát sự kiện
            item = replace(item, read=True)    # ◄ bản sao mới với cờ đã đọc
            self._items[item.key] = item    # ◄ thay bản cũ
            if item.source != SOURCE_LOCAL:    # ◄ thông báo nội bộ không có máy chủ nào ghi đè lại nên không cần nhớ
                self._locally_read.add(item.key)    # ◄ để lần đồng bộ sau không bật thông báo này lại thành chưa đọc
        self._emit(EVENT_READ, item)    # ◄ nguồn máy chủ nghe sự kiện này để báo ngược lên máy chủ
        return True    # ◄ có thay đổi

    def mark_all_read(self) -> int:    # ◄ nút "đánh dấu đã đọc tất cả" trên bảng gọi hàm này
        """Đánh dấu đã đọc tất cả. Trả về số thông báo vừa đổi trạng thái."""
        with self._lock:    # ◄ giữ khóa suốt vòng lặp
            changed = 0    # ◄ số thông báo vừa đổi
            # ◄ `list(...)` chép ra trước để vòng lặp không phụ thuộc vào từ điển đang bị ghi
            for key, item in list(self._items.items()):
                if not item.read:    # ◄ bỏ qua cái đã đọc
                    self._items[key] = replace(item, read=True)    # ◄ thay bằng bản đã đọc
                    changed += 1    # ◄ đếm để trả về
                    if item.source != SOURCE_LOCAL:    # ◄ như ở `mark_read()`
                        self._locally_read.add(key)    # ◄ nhớ từng thông báo của máy chủ vừa đổi trạng thái
            had_extra = any(self._extra_unread.values())    # ◄ trên máy chủ còn thông báo chưa đọc mà máy này chưa tải
            self._extra_unread.clear()    # ◄ coi như chúng cũng đã đọc, huy hiệu về 0 ngay
        if changed or had_extra:    # ◄ không có gì đổi thì im lặng
            self._emit(EVENT_READ_ALL)    # ◄ một sự kiện chung thay vì từng cái một
        return changed    # ◄ không tính phần chưa tải về
```

### Dòng 315–352 — `clear()`, `set_status()`, `_trim()`

```python
    # ◄ `src/main.py` gọi không tham số khi đăng xuất; `stop()` gọi với nguồn máy chủ
    def clear(self, source: Optional[str] = None) -> None:
        """Xóa thông báo của một nguồn (None = tất cả), ví dụ khi đăng xuất."""
        with self._lock:    # ◄ xóa trọn vẹn trong một lần giữ khóa
            # ◄ danh sách bên trong được tạo trước nên xóa trong vòng lặp vẫn an toàn
            for key in [key for key in self._items if source is None or key[0] == source]:
                del self._items[key]    # ◄ bỏ thông báo
            # ◄ duyệt riêng `_order`, không dựa vào `_items`
            for key in [key for key in self._order if source is None or key[0] == source]:
                del self._order[key]    # ◄ bỏ số thứ tự của nguồn đó
            # ◄ `source=None` thì tập thành rỗng; ngược lại chỉ giữ dấu của các nguồn khác
            self._locally_read = {key for key in self._locally_read if source is not None and key[0] != source}
            if source is None:    # ◄ xóa mọi nguồn
                self._extra_unread.clear()    # ◄ quên số chưa đọc trên máy chủ
                self._synced_sources.clear()    # ◄ lần đồng bộ tới lại được tính là lần đầu
            else:    # ◄ chỉ xóa một nguồn
                self._extra_unread.pop(source, None)    # ◄ quên số chưa tải của nguồn đó
                self._synced_sources.discard(source)    # ◄ người đăng nhập sau không bị dội bong bóng của lịch sử
        self._emit(EVENT_RESET)    # ◄ chuông vẽ lại, luôn phát kể cả khi kho vốn đã trống

    def set_status(self, state: str, detail: str = "") -> None:    # ◄ chỉ nguồn máy chủ gọi hàm này
        """Nguồn máy chủ báo trạng thái kết nối (để bảng thông báo hiển thị)."""
        with self._lock:    # ◄ so sánh và ghi phải liền nhau
            if self._status == (state, detail):    # ◄ trạng thái không đổi
                return    # ◄ thoát sớm, tránh vẽ lại vô ích sau mỗi lần hỏi định kỳ
            self._status = (state, detail)    # ◄ lưu trạng thái mới
        self._emit(EVENT_STATUS)    # ◄ báo chuông cập nhật dòng trạng thái

    def _trim(self) -> None:    # ◄ chỉ gọi khi nơi gọi đang giữ khóa
        """Bỏ thông báo quá hạn giữ, rồi giữ tối đa max_items thông báo: bỏ cái cũ nhất trước (đang giữ khóa)."""
        cutoff = self._cutoff()    # ◄ bước 1: bỏ theo hạn giữ
        # ◄ tạo danh sách trước rồi mới xóa, vì không được xóa khỏi từ điển đang duyệt
        for item in [value for value in self._items.values() if self._expired(value, cutoff)]:
            del self._items[item.key]    # ◄ bỏ khỏi kho
            self._order.pop(item.key, None)    # ◄ bỏ số thứ tự
            self._locally_read.discard(item.key)    # ◄ và dấu "đã đọc tại chỗ"
        overflow = len(self._items) - self._max_items    # ◄ số thông báo dư
        if overflow <= 0:    # ◄ chưa vượt giới hạn
            return    # ◄ trường hợp thường gặp nhất, không phải sắp xếp
        for item in sorted(self._items.values(), key=self._sort_key)[:overflow]:    # ◄ sắp từ cũ tới mới rồi lấy đúng phần dư
            del self._items[item.key]    # ◄ bỏ khỏi kho
            self._order.pop(item.key, None)    # ◄ bỏ số thứ tự tương ứng
            self._locally_read.discard(item.key)    # ◄ thông báo không còn trong kho thì không cần nhớ dấu "đã đọc tại chỗ"
```

`_trim()` làm hai bước: bỏ mọi thông báo quá hạn giữ, rồi nếu còn vượt `max_items` thì bỏ tiếp cái cũ nhất. Cả hai bước
đều xét theo tuổi, không xét đã đọc hay chưa: thông báo chưa đọc nhưng quá cũ vẫn bị bỏ. Hàm chỉ chạy khi kho có thay
đổi; giữa hai lần thay đổi, `items()` và `unread_count` tự lọc theo hạn giữ nên kết quả vẫn đúng.

### Dòng 355–369 — `NotificationServerSettings`: các thông số kết nối

```python
# ---------------------------------------------------------------------------
# Notification Server: cấu hình, gọi API, nguồn chạy nền
# ---------------------------------------------------------------------------

@dataclass(frozen=True)    # ◄ cấu hình đọc một lần cho mỗi phiên, không sửa giữa chừng
class NotificationServerSettings:    # ◄ mọi trường có mặc định nên kiểm thử tạo được từng phần
    """Thông số kết nối tới dự án Notification Server."""
    # ◄ gốc địa chỉ API; trống nghĩa là chưa cấu hình
    api_url: str = ""           # Ví dụ http://192.168.1.50:8000  (máy chủ API: đăng nhập, lịch sử)
    # ◄ gốc địa chỉ WebSocket; trống thì chỉ hỏi định kỳ
    ws_url: str = ""            # Ví dụ ws://192.168.1.50:1234/noti (máy chủ đẩy thông báo tức thời)
    username: str = ""    # ◄ tài khoản trên máy chủ thông báo, không phải tài khoản đăng nhập phần mềm
    password: str = ""    # ◄ mật khẩu của tài khoản đó
    poll_seconds: float = NOTIFICATION_POLL_SECONDS    # ◄ giây giữa hai lần hỏi
    feed_limit: int = 50    # ◄ số thông báo tải mỗi lần; máy chủ cho tối đa 100
    timeout: float = 10.0    # ◄ giây chờ tối đa cho mỗi lời gọi HTTP
    verify_tls: bool = True    # ◄ có kiểm tra chứng chỉ HTTPS hay không
```

### Dòng 371–401 — `load()`, `problem()`, `enabled`: đọc và kiểm tra cấu hình

```python
    @classmethod    # ◄ `@classmethod`: gọi trên lớp, `NotificationServerSettings.load()`, để tạo đối tượng
    def load(cls) -> "NotificationServerSettings":    # ◄ `src/main.py` gọi mỗi lần đăng nhập
        """Đọc từ .env / kho khóa bí mật (xem services/secret_store.py). Thiếu gì thì để trống."""
        def number(name: str, default: float, minimum: float) -> float:    # ◄ hàm con đọc một giá trị số
            try:    # ◄ giá trị do người gõ nên có thể sai
                # ◄ trống thì lấy mặc định; nhỏ hơn `minimum` thì nâng lên `minimum`
                return max(minimum, float(get_secret(name) or default))
            except ValueError:    # ◄ ví dụ gõ "30 giây"
                # ◄ báo tên khóa, không in giá trị ra nhật ký
                logger.warning("Giá trị của %s không phải số; dùng mặc định %s", name, default)
                return default    # ◄ gõ sai thì vẫn chạy với số mặc định

        return cls(    # ◄ tạo đối tượng từ các giá trị đã làm sạch
            # ◄ bỏ khoảng trắng và dấu / cuối để ghép đường dẫn không bị "//"
            api_url=get_secret("NOTIFICATION_API_URL").strip().rstrip("/"),
            ws_url=get_secret("NOTIFICATION_WS_URL").strip().rstrip("/"),    # ◄ làm sạch như trên
            username=get_secret("NOTIFICATION_USERNAME").strip(),    # ◄ bỏ khoảng trắng thừa
            password=get_secret("NOTIFICATION_PASSWORD"),    # ◄ không `strip()`: khoảng trắng có thể là một phần của mật khẩu
            poll_seconds=number("NOTIFICATION_POLL_SECONDS", NOTIFICATION_POLL_SECONDS, 5.0),    # ◄ không cho hỏi dày hơn 5 giây một lần
            timeout=number("NOTIFICATION_TIMEOUT", 10.0, 2.0),    # ◄ tối thiểu 2 giây, mặc định 10
            # ◄ mặc định bật; chỉ tắt khi ghi rõ 0/false/no/off
            verify_tls=get_secret("NOTIFICATION_VERIFY_TLS", "1").strip().lower() not in ("0", "false", "no", "off"),
        )

    def problem(self) -> str:    # ◄ trả câu tiếng Việt để hiện thẳng cho người dùng
        """Lý do chưa dùng được máy chủ thông báo ("" nếu đã đủ cấu hình)."""
        missing = [name for name, value in (("NOTIFICATION_API_URL", self.api_url),    # ◄ gom tên các khóa bắt buộc còn trống
                                            ("NOTIFICATION_USERNAME", self.username),    # ◄ tài khoản là bắt buộc
                                            # ◄ NOTIFICATION_WS_URL không có trong danh sách vì không bắt buộc
                                            ("NOTIFICATION_PASSWORD", self.password)) if not value]
        return "Chưa khai báo " + ", ".join(missing) if missing else ""    # ◄ nối tên các khóa thiếu thành một câu, đủ thì trả chuỗi rỗng

    @property    # ◄ đọc như thuộc tính: `settings.enabled`
    def enabled(self) -> bool:    # ◄ dùng trong `_main()`
        """Đã đủ thông số để kết nối chưa."""
        return not self.problem()    # ◄ không có vấn đề gì nghĩa là dùng được
```

Với lời gọi HTTP, `verify_tls` được dùng trực tiếp (dòng 510 và 542). Với WebSocket, nó đi qua
`default_ws_connect()` (dòng 602). Vì vậy `NOTIFICATION_VERIFY_TLS=0` có tác dụng cho cả API lẫn kết nối `wss://`.

### Dòng 404–413 — Hai lớp lỗi

```python
class NotificationApiError(Exception):    # ◄ lỗi chung khi làm việc với máy chủ thông báo
    """Máy chủ thông báo trả lỗi hoặc không kết nối được (thông báo tiếng Việt, hiển thị được)."""

    def __init__(self, message: str, status: Optional[int] = None) -> None:    # ◄ `status` là mã HTTP, None nếu không có phản hồi
        super().__init__(message)    # ◄ để `str(exc)` ra đúng câu thông báo
        self.status = status    # ◄ giữ mã HTTP cho nơi bắt lỗi xem


class NotificationAuthError(NotificationApiError):    # ◄ lớp con: chỗ nào bắt `NotificationApiError` cũng bắt được lỗi này
    # ◄ tách riêng để luồng nền chờ 300 giây thay vì thử lại dồn dập
    """Sai tài khoản/mật khẩu của máy chủ thông báo: thử lại ngay cũng vô ích."""
```

### Dòng 416–432 — `parse_time()`: đổi giờ của máy chủ sang giờ máy này

```python
def parse_time(value: Any) -> datetime:    # ◄ nhận chuỗi ISO, hoặc `datetime` có sẵn
    """Đổi thời gian dạng ISO của máy chủ sang giờ địa phương (không kèm múi giờ). Lỗi -> giờ hiện tại."""
    if isinstance(value, datetime):    # ◄ đã là thời điểm
        moment = value    # ◄ dùng luôn
    else:    # ◄ còn lại coi như chuỗi
        try:    # ◄ chuỗi có thể sai định dạng
            # ◄ đổi đuôi "Z" (giờ UTC) thành "+00:00", dạng mọi phiên bản Python 3.7 trở lên đọc được
            moment = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:    # ◄ không đọc được
            return datetime.now()    # ◄ thà hiện giờ gần đúng còn hơn bỏ mất thông báo
    if moment.tzinfo is not None:    # ◄ có kèm múi giờ
        try:    # ◄ việc đổi múi giờ do hệ điều hành làm và có thể thất bại
            moment = moment.astimezone().replace(tzinfo=None)    # ◄ đổi sang múi giờ của Windows rồi bỏ nhãn múi giờ
        # ◄ Windows báo `OSError` với ngày trước 1970; hai loại kia là ngày ngoài phạm vi
        except (OSError, OverflowError, ValueError):
            # Windows không đổi được múi giờ cho ngày trước 1970 / quá xa. Một dòng có ngày lạ không được
            # làm hỏng cả lượt tải lịch sử: giữ nguyên giờ gốc, bỏ múi giờ.
            moment = moment.replace(tzinfo=None)    # ◄ giờ hiện ra lệch theo múi giờ, nhưng thông báo vẫn hiện
    return moment    # ◄ không kèm múi giờ thì giữ nguyên, coi là giờ địa phương
```

Ví dụ trên máy ở Việt Nam: `"2026-12-25T01:00:00Z"` thành 08:00 ngày 25/12/2026. Phải bỏ nhãn múi giờ vì Python không cho
so sánh giờ có nhãn với giờ không nhãn, mà thông báo nội bộ dùng `datetime.now()` không nhãn.

**Vì sao bắt lỗi của `astimezone()`.** Trên Windows hàm này ném `OSError` với ngày trước 1970, ví dụ khi máy chủ ghi
`"0001-01-01T00:00:00Z"` cho một ô trống. Không bắt thì một dòng như vậy làm hỏng cả lượt tải lịch sử.

### Dòng 435–463 — Đổi dữ liệu máy chủ thành `Notification`

```python
def notification_from_feed(row: Dict[str, Any]) -> Optional[Notification]:    # ◄ dùng cho từng dòng lịch sử
    """Một dòng của GET /notifications/feed -> Notification (None nếu dòng không hợp lệ)."""
    if not isinstance(row, dict) or not row.get("notification_id"):    # ◄ dữ liệu lạ hoặc thiếu mã thì không lưu được
        return None    # ◄ nơi gọi lọc bỏ None
    return Notification(    # ◄ đọc từng trường, thiếu thì có giá trị thay thế
        notification_id=str(row["notification_id"]),    # ◄ mã luôn ở dạng chuỗi
        title=str(row.get("title") or "(không có tiêu đề)"),    # ◄ tiêu đề trống thì dùng câu mặc định
        body=str(row.get("body") or row.get("short_body") or ""),    # ◄ không có nội dung đầy đủ thì lấy bản rút gọn
        # ◄ mức độ lạ đổi thành "info"
        severity=str(row.get("severity") or "info") if row.get("severity") in SEVERITIES else "info",
        kind=str(row.get("notification_type") or ""),    # ◄ loại thông báo theo máy chủ
        created_at=parse_time(row.get("created_at")),    # ◄ đổi về giờ máy này
        read=str(row.get("state") or "unread") != "unread",    # ◄ máy chủ có ba trạng thái unread/seen/read; "seen" cũng tính là đã đọc
        source=SOURCE_SERVER)    # ◄ gắn nhãn nguồn máy chủ


# ◄ dùng cho sự kiện tới qua WebSocket, cấu trúc khác với lịch sử
def notification_from_event(event: Dict[str, Any]) -> Optional[Notification]:
    """Một sự kiện WebSocket -> Notification (None nếu không phải thông báo)."""
    if not isinstance(event, dict) or not event.get("notification_id"):    # ◄ sự kiện không gắn với thông báo nào
        return None    # ◄ bỏ qua
    # ◄ phần chữ nằm trong `content`; sai kiểu thì coi như trống
    content = event.get("content") if isinstance(event.get("content"), dict) else {}
    return Notification(    # ◄ tạo thông báo từ sự kiện
        notification_id=str(event["notification_id"]),    # ◄ cùng mã với dòng lịch sử, nhờ đó kho nhận ra là một
        title=str(content.get("title") or event.get("title") or "(không có tiêu đề)"),    # ◄ ưu tiên tiêu đề trong `content`
        body=str(content.get("body") or event.get("message") or ""),    # ◄ tương tự cho nội dung
        severity=str(event.get("severity")) if event.get("severity") in SEVERITIES else "info",    # ◄ mức độ lạ đổi thành "info"
        kind=str(event.get("notification_type") or event.get("event_type") or ""),    # ◄ thiếu loại thông báo thì dùng loại sự kiện
        # ◄ sự kiện không ghi giờ thì coi như vừa xảy ra
        created_at=parse_time(event.get("created_at")) if event.get("created_at") else datetime.now(),
        read=False,    # ◄ vừa tới nên chưa đọc; `add()` vẫn giữ trạng thái cũ nếu đã có
        source=SOURCE_SERVER)    # ◄ gắn nhãn nguồn máy chủ
```

### Dòng 466–500 — `NotificationServerClient`: khởi tạo, giờ máy chủ, đóng

```python
class NotificationServerClient:    # ◄ luồng nền tạo đối tượng này và chỉ dùng trong luồng đó
    """Gọi API của Notification Server bằng `requests`. Mỗi đối tượng chỉ dùng trong MỘT luồng."""

    # ◄ `session` để kiểm thử đưa phiên HTTP giả vào
    def __init__(self, settings: NotificationServerSettings, session: Any = None) -> None:
        self.settings = settings    # ◄ giữ cấu hình để dùng ở mọi lời gọi
        if session is None:    # ◄ chạy thật, không có phiên giả
            # Chỉ nạp thư viện requests khi thật sự gọi máy chủ thông báo (khởi động phần mềm nhanh hơn)
            import requests  # pylint: disable=import-outside-toplevel    # ◄ nạp trễ tới lúc này
            session = requests.Session()    # ◄ `Session` giữ kết nối TCP để dùng lại cho nhiều lời gọi
        self._http = session    # ◄ phiên HTTP dùng chung
        self._token = ""    # ◄ chưa có token: lời gọi đầu tiên sẽ tự đăng nhập
        # ◄ cập nhật sau mỗi phản hồi của `_request()`
        self._clock_offset: Optional[float] = None     # (giờ máy chủ - giờ máy này), giây; None = chưa biết

    def server_now(self) -> Optional[float]:    # ◄ `_initial_cursor()` gọi trước lần nối WebSocket đầu tiên
        """
        Thời điểm hiện tại theo đồng hồ MÁY CHỦ (giây kể từ 1970), suy ra từ tiêu đề HTTP `Date` của phản hồi
        gần nhất. None nếu máy chủ chưa trả tiêu đề đó. Dùng để đặt con trỏ WebSocket ban đầu: đồng hồ máy
        người dùng chạy sai cũng không làm lỡ thông báo.
        """
        # ◄ giờ máy này cộng độ lệch đã đo; luôn tính lại nên không bị cũ
        return None if self._clock_offset is None else time.time() + self._clock_offset

    def _remember_server_time(self, response: Any) -> None:    # ◄ `_request()` gọi sau mỗi lần nhận phản hồi
        try:    # ◄ phiên HTTP giả của kiểm thử có thể không có `headers`
            value = response.headers.get("Date")    # ◄ gần như máy chủ HTTP nào cũng gửi tiêu đề này
            if value:    # ◄ có tiêu đề
                # ◄ đổi thành số giây kể từ 1970 rồi trừ giờ máy này; dương nghĩa là máy chủ nhanh hơn
                self._clock_offset = parsedate_to_datetime(value).timestamp() - time.time()
        # ◄ thiếu `headers`, chuỗi sai dạng hoặc ngày ngoài phạm vi
        except (AttributeError, TypeError, ValueError, OverflowError, OSError):
            pass        # Không có hoặc không đọc được tiêu đề Date: giữ giá trị cũ

    def close(self) -> None:    # ◄ gọi khi luồng nền kết thúc
        """Đóng kết nối HTTP đang giữ."""
        try:    # ◄ đóng lỗi cũng không sao
            self._http.close()    # ◄ trả các kết nối về hệ điều hành
        except Exception:  # pylint: disable=broad-except    # ◄ không để việc dọn dẹp làm hỏng luồng
            logger.debug("Không đóng được phiên HTTP của máy chủ thông báo", exc_info=True)    # ◄ ghi ở mức debug vì không cần ai xử lý
```

### Dòng 502–531 — `login()`: đăng nhập lấy JWT

```python
    def login(self) -> None:    # ◄ JWT là chuỗi chứng nhận đã đăng nhập, gửi kèm mọi lời gọi sau
        """Đăng nhập lấy JWT. Sai tài khoản -> NotificationAuthError."""
        settings = self.settings    # ◄ tên ngắn cho gọn
        try:    # ◄ lời gọi mạng có thể hỏng theo nhiều cách
            # API nhận dữ liệu dạng FORM (không phải JSON)
            response = self._http.post(    # ◄ gửi yêu cầu đăng nhập
                f"{settings.api_url}/auth/login",    # ◄ địa chỉ đăng nhập
                # ◄ `data=` gửi dạng form; `json=` sẽ bị máy chủ từ chối
                data={"username": settings.username, "password": settings.password},
                timeout=settings.timeout, verify=settings.verify_tls)    # ◄ có hạn chờ, nếu không luồng nền có thể treo mãi
        except Exception as exc:  # pylint: disable=broad-except    # ◄ mất mạng, sai địa chỉ, hết giờ chờ, lỗi chứng chỉ...
            raise NotificationApiError(    # ◄ gói lại thành một loại lỗi duy nhất
                # ◄ chỉ nêu tên loại lỗi, không đưa chi tiết kỹ thuật ra màn hình
                f"Không kết nối được máy chủ thông báo ({type(exc).__name__})") from exc
        if response.status_code == 404:    # ◄ máy chủ có trả lời nhưng không có API này
            raise NotificationAuthError(    # ◄ thường do khai báo sai địa chỉ
                # ◄ thuộc nhóm "thử lại ngay cũng vô ích"
                "Không thấy API đăng nhập trên máy chủ thông báo (kiểm tra NOTIFICATION_API_URL)", 404)
        if response.status_code in (400, 401, 403, 422):    # ◄ sai tài khoản, bị cấm, hoặc dữ liệu không hợp lệ
            # ◄ luồng nền sẽ chờ 300 giây
            raise NotificationAuthError("Máy chủ thông báo từ chối tài khoản đã cấu hình", response.status_code)
        if response.status_code != 200:    # ◄ các mã khác, ví dụ 500 hoặc 429
            # ◄ lỗi tạm thời, luồng nền thử lại sớm hơn
            raise NotificationApiError(f"Đăng nhập máy chủ thông báo thất bại (HTTP {response.status_code})",
                                       response.status_code)    # ◄ kèm mã HTTP
        try:    # ◄ phản hồi có thể không phải JSON
            data = response.json()    # ◄ đọc phần thân
        except ValueError as exc:    # ◄ ví dụ một proxy trả về trang HTML
            # ◄ báo dữ liệu hỏng
            raise NotificationApiError("Máy chủ thông báo trả dữ liệu không hợp lệ khi đăng nhập") from exc
        token = (data.get("data") or {}).get("token") if isinstance(data, dict) else None    # ◄ dạng thứ nhất: {"data": {"token": ...}}
        # ◄ `token` có thể là từ điển chứa `access_token`, hoặc chính là chuỗi
        access_token = token.get("access_token") if isinstance(token, dict) else token
        # ◄ dạng thứ hai: `access_token` nằm ngay ngoài cùng
        access_token = access_token or (data.get("access_token") if isinstance(data, dict) else None)
        if not access_token:    # ◄ không tìm thấy ở cả hai chỗ
            # ◄ không có token thì không gọi tiếp được
            raise NotificationApiError("Phản hồi đăng nhập của máy chủ thông báo không có access_token")
        self._token = str(access_token)    # ◄ giữ trong bộ nhớ, không ghi ra đĩa hay nhật ký
```

### Dòng 533–558 — `_request()`: gọi API kèm token

```python
    def _request(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:    # ◄ mọi lời gọi sau đăng nhập đều đi qua đây
        """Gọi API có kèm token; token hết hạn (401) thì đăng nhập lại và thử thêm đúng một lần."""
        settings = self.settings    # ◄ tên ngắn cho gọn
        for attempt in range(2):    # ◄ tối đa hai lượt: lượt thường và lượt sau khi đăng nhập lại
            if not self._token:    # ◄ chưa đăng nhập, hoặc token vừa bị bỏ
                self.login()    # ◄ lỗi đăng nhập đi thẳng ra nơi gọi
            try:    # ◄ bắt lỗi mạng
                response = self._http.request(    # ◄ gọi qua phiên dùng chung
                    # ◄ token đi trong tiêu đề Authorization
                    method, f"{settings.api_url}{path}", headers={"Authorization": f"Bearer {self._token}"},
                    timeout=settings.timeout, verify=settings.verify_tls, **kwargs)    # ◄ `kwargs` mang theo tham số riêng như `params`
            except Exception as exc:  # pylint: disable=broad-except    # ◄ mọi lỗi kết nối
                raise NotificationApiError(    # ◄ gói lại như ở `login()`
                    f"Không kết nối được máy chủ thông báo ({type(exc).__name__})") from exc    # ◄ `from exc` giữ lỗi gốc cho nhật ký
            self._remember_server_time(response)    # ◄ ghi độ lệch giờ, kể cả khi phản hồi là lỗi HTTP
            if response.status_code == 401 and attempt == 0:    # ◄ token hết hạn, và đây mới là lượt đầu
                self._token = ""    # ◄ bỏ token cũ để lượt sau đăng nhập lại
                continue    # ◄ sang lượt hai
            if response.status_code >= 400:    # ◄ mọi lỗi HTTP khác, gồm cả 401 lần thứ hai
                raise NotificationApiError(f"Máy chủ thông báo trả lỗi HTTP {response.status_code}",    # ◄ ném lỗi kèm mã
                                           response.status_code)    # ◄ nơi gọi xem được qua `exc.status`
            try:    # ◄ đọc kết quả
                data = response.json()    # ◄ phần thân dạng JSON
            except ValueError as exc:    # ◄ không phải JSON
                raise NotificationApiError("Máy chủ thông báo trả dữ liệu không hợp lệ") from exc    # ◄ báo dữ liệu hỏng
            return data if isinstance(data, dict) else {}    # ◄ luôn trả từ điển để nơi gọi dùng `.get()` an toàn
        # ◄ chốt chặn cuối hàm; hai nhánh trên đã xử lý hết nên thực tế không tới đây
        raise NotificationAuthError("Phiên đăng nhập máy chủ thông báo hết hạn", 401)
```

Đúng một lần đăng nhập lại là đủ cho token hết hạn. Nếu token mới vẫn bị 401 thì lỗi nằm ở chỗ khác, lặp nữa chỉ
làm phiền máy chủ. Lỗi khi đó là `NotificationApiError` (dòng 551), không phải `NotificationAuthError`.

### Dòng 560–586 — Các lời gọi cụ thể

```python
    def feed(self) -> Tuple[List[Notification], int]:    # ◄ trả (danh sách, tổng chưa đọc)
        """Lịch sử thông báo (mới nhất trước) và tổng số chưa đọc trên máy chủ."""
        # ◄ mỗi lần tải tối đa 50 thông báo
        data = self._request("GET", "/notifications/feed", params={"limit": self.settings.feed_limit}).get("data")
        data = data if isinstance(data, dict) else {}    # ◄ máy chủ trả sai kiểu thì coi như trống
        # ◄ đổi từng dòng, bỏ các dòng không hợp lệ
        items = [item for item in map(notification_from_feed, data.get("items") or []) if item is not None]
        try:    # ◄ con số có thể sai kiểu
            unread = int(data.get("unread_count") or 0)    # ◄ tổng trên máy chủ, có thể lớn hơn số dòng tải về
        except (TypeError, ValueError):    # ◄ không đổi được sang số
            unread = sum(1 for item in items if not item.read)    # ◄ tự đếm trong phần đã tải
        return items, unread    # ◄ `_sync()` đưa cả hai vào `replace_source()`

    def mark_read(self, notification_id: str) -> None:    # ◄ không cần kết quả, chỉ cần không lỗi
        """Báo máy chủ: người dùng đã đọc thông báo này."""
        self._request("POST", f"/notifications/{notification_id}/read")    # ◄ mã thông báo nằm trong đường dẫn

    def mark_all_read(self) -> None:    # ◄ áp dụng cho mọi thông báo của tài khoản, kể cả phần chưa tải về
        """Báo máy chủ: người dùng đã đọc tất cả."""
        self._request("POST", "/notifications/read-all")    # ◄ một lời gọi duy nhất

    def ws_ticket(self, channel: str = "user") -> str:    # ◄ "user" là kênh thông báo riêng của tài khoản
        """Xin vé mở WebSocket (sống 60 giây, dùng một lần)."""
        # ◄ vé thay cho JWT, vì token dài hạn không nên nằm trong URL
        data = self._request("POST", "/notifications/ws-ticket", params={"channel": channel})
        # ◄ dạng thường gặp: {"data": {"ticket": ...}}
        ticket = (data.get("data") or {}).get("ticket") if isinstance(data.get("data"), dict) else None
        ticket = ticket or data.get("ticket")    # ◄ dạng dự phòng: vé nằm ngoài cùng
        if not ticket:    # ◄ không có vé
            raise NotificationApiError("Máy chủ thông báo không cấp vé WebSocket")    # ◄ không thể mở WebSocket
        return str(ticket)    # ◄ chỉ dùng được một lần, nên mỗi lần nối phải xin vé mới
```

### Dòng 589–613 — `default_ws_connect()` và `_RealtimeRejected`

```python
def default_ws_connect(verify_tls: bool = True) -> Optional[Callable[[str], Any]]:    # ◄ trả về một hàm, chưa mở kết nối nào
    """
    Hàm mở WebSocket của thư viện `websockets` (bản đồng bộ), hoặc None nếu chưa cài thư viện.
    verify_tls=False (NOTIFICATION_VERIFY_TLS=0): với địa chỉ wss:// thì chấp nhận chứng chỉ tự ký, giống
    như phần gọi API - chỉ nên dùng trong mạng nội bộ.
    """
    try:    # ◄ thư viện là tùy chọn
        # ◄ bản đồng bộ, dùng được trong luồng thường, không cần asyncio
        from websockets.sync.client import connect  # pylint: disable=import-outside-toplevel
    except ImportError:    # ◄ máy chưa cài `websockets`
        return None    # ◄ None nghĩa là dùng cách hỏi định kỳ

    def open_connection(url: str) -> Any:    # ◄ hàm con nhớ `connect` và `verify_tls` của lần gọi này
        options: Dict[str, Any] = {"open_timeout": 15, "close_timeout": 3}    # ◄ chờ tối đa 15 giây khi mở và 3 giây khi đóng
        # ◄ chỉ khi cấu hình tắt kiểm tra; `ws://` không mã hóa nên không có chứng chỉ
        if not verify_tls and url.lower().startswith("wss://"):
            context = ssl.create_default_context()    # ◄ `context` là bộ quy tắc TLS dùng cho một kết nối
            # ◄ không so tên máy chủ với chứng chỉ; phải tắt trước dòng dưới, nếu không Python ném `ValueError`
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE    # ◄ chấp nhận cả chứng chỉ tự ký
            options["ssl"] = context    # ◄ các trường hợp khác không truyền `ssl`, thư viện tự kiểm tra như thường lệ
        return connect(url, **options)    # ◄ mở kết nối thật; lỗi đi thẳng ra nơi gọi

    return open_connection    # ◄ `_listen()` gọi hàm này với địa chỉ đã kèm vé


class _RealtimeRejected(Exception):    # ◄ dấu gạch dưới đầu tên: chỉ dùng trong tệp này
    # ◄ lỗi riêng để `_run()` phân biệt với mất mạng thông thường
    """Máy chủ từ chối hẳn kết nối WebSocket (mã 4400/4403): chuyển sang hỏi định kỳ, không nối lại."""
```

### Dòng 616–632 — `NotificationServerSource`: mô tả và hằng số

```python
class NotificationServerSource:    # ◄ mỗi lần đăng nhập tạo một đối tượng mới
    """
    Luồng nền lấy thông báo từ Notification Server và đổ vào NotificationCenter.

    Vòng đời: start() sau khi người dùng đăng nhập phần mềm, stop() khi đăng xuất hoặc thoát.
    Mỗi đối tượng chỉ chạy MỘT lượt: sau stop() muốn chạy lại thì tạo đối tượng mới (main.py làm vậy ở
    mỗi lần đăng nhập), nhờ đó luồng của lượt cũ không bao giờ ghi nhầm vào phiên mới.
    Mọi lỗi mạng đều được nuốt và thử lại với thời gian chờ tăng dần; luồng không bao giờ làm sập phần mềm.
    """

    # ◄ 5 phút
    RESYNC_SECONDS = 300.0          # Đang nối WebSocket vẫn tải lại lịch sử định kỳ để tự sửa nếu lỡ sự kiện
    # ◄ bằng bốn nhịp tim liên tiếp bị lỡ
    SILENCE_SECONDS = 60.0          # Máy chủ gửi nhịp tim 15 giây/lần; im lặng lâu hơn thế là đã mất kết nối
    AUTH_RETRY_SECONDS = 300.0      # Sai tài khoản: chờ lâu rồi mới thử lại, tránh bị máy chủ khóa    # ◄ 5 phút
    # ◄ ba lần để không bỏ WebSocket chỉ vì mạng chớp một cái
    WS_FAILURES_BEFORE_POLLING = 3  # WebSocket hỏng liên tiếp chừng này lần (API vẫn tốt) thì tạm hỏi định kỳ
    WS_RETRY_SECONDS = 300.0        # ... và sau chừng này giây mới thử nối WebSocket lại    # ◄ 5 phút
    # ◄ bù cho sai số: tiêu đề `Date` chỉ chính xác tới giây và phản hồi mất thời gian đi đường
    CURSOR_MARGIN_SECONDS = 5.0     # Con trỏ ban đầu lùi lại vài giây; sự kiện trùng thì kho tự gộp theo mã
    # ◄ sau ba lần thì bỏ, tránh gửi mãi một thao tác
    ACTION_ATTEMPTS = 3             # Số lần thử báo "đã đọc" cho máy chủ khi gặp lỗi tạm thời
```

### Dòng 634–654 — `NotificationServerSource.__init__()`

```python
    def __init__(self, center: NotificationCenter, settings: NotificationServerSettings, *,    # ◄ nhận kho để ghi và cấu hình để kết nối
                 # ◄ kiểm thử truyền máy khách giả qua đây
                 client_factory: Optional[Callable[[NotificationServerSettings], Any]] = None,
                 ws_connect: Optional[Callable[[str], Any]] = None) -> None:    # ◄ tương tự, hàm mở WebSocket giả
        self._center = center    # ◄ kho dùng chung của phần mềm
        self._settings = settings    # ◄ cấu hình cố định trong cả phiên
        self._client_factory = client_factory or NotificationServerClient    # ◄ chạy thật thì dùng `NotificationServerClient`
        self._ws_connect = ws_connect    # ◄ None: để `_realtime_connect()` tự tìm thư viện
        self._stop = threading.Event()    # ◄ `Event` là cờ báo giữa các luồng; cờ này bật rồi thì không tắt lại
        self._wake = threading.Event()    # ◄ cờ đánh thức luồng nền đang ngủ
        # Khóa "cổng ghi": luồng nền chỉ ghi vào kho khi đang giữ khóa này và chưa bị yêu cầu dừng,
        # nên sau stop() chắc chắn không còn dữ liệu của phiên cũ lọt vào kho.
        self._gate = threading.Lock()    # ◄ khóa riêng, khác với khóa bên trong kho
        # ◄ giao diện bỏ việc vào, luồng nền lấy ra; không cần thêm khóa
        self._actions: "queue.SimpleQueue[Tuple[str, str, int]]" = queue.SimpleQueue()     # (việc, mã, lần thử)
        self._thread: Optional[threading.Thread] = None    # ◄ chưa có luồng nào cho tới khi `start()`
        self._unsubscribe: Optional[Callable[[], None]] = None    # ◄ hàm hủy đăng ký, nhận từ `subscribe()`
        self._realtime_allowed = True    # ◄ thành False khi máy chủ từ chối hẳn WebSocket
        # ◄ về 0 ngay khi nhận được một tin
        self._ws_failures = 0               # Số lần WebSocket hỏng liên tiếp (chưa nhận được tin nào)
        self._ws_pause_until = 0.0          # time.monotonic(): trước mốc này chỉ hỏi định kỳ    # ◄ 0.0 nghĩa là không tạm dừng
        # Con trỏ của Redis Stream (mã sự kiện cuối đã nhận). None = chưa nối lần nào: _listen() sẽ đặt là
        # "bây giờ" theo đồng hồ máy chủ, vì lịch sử đã lấy qua /feed.
        self._last_event_id: Optional[str] = None    # ◄ về sau có dạng "<mili giây>-<số thứ tự>" mà Redis dùng làm mã sự kiện
```

**Con trỏ sự kiện.** Khi nối WebSocket, phần mềm gửi `last_event_id` và máy chủ phát lại các sự kiện có mã lớn hơn. Lúc
khởi tạo chưa có liên lạc nào với máy chủ nên chưa biết giờ của nó; con trỏ để `None` và `_listen()` đặt giá trị ở lần nối
đầu tiên bằng `_initial_cursor()`.

### Dòng 656–677 — `running` và `start()`

```python
    # ------------------------------------------------------------ vòng đời
    @property    # ◄ đọc như thuộc tính
    def running(self) -> bool:    # ◄ dùng trong `start()` và trong kiểm thử
        """Luồng nền còn đang chạy hay không."""
        thread = self._thread    # ◄ chép ra biến riêng để hai phép kiểm tra cùng nhìn một luồng
        return thread is not None and thread.is_alive()    # ◄ đã tạo và chưa kết thúc

    def start(self) -> bool:    # ◄ gọi từ luồng giao diện, trả về ngay
        """Bắt đầu luồng nền. Trả False (và không làm gì) nếu chưa đủ cấu hình hoặc đối tượng đã stop()."""
        if self.running:    # ◄ gọi hai lần liên tiếp
            return True    # ◄ không tạo luồng thứ hai
        if self._stop.is_set():    # ◄ đã từng `stop()`
            # ◄ báo lỗi dùng sai cho lập trình viên
            logger.warning("NotificationServerSource đã dừng; hãy tạo đối tượng mới để chạy lại")
            return False    # ◄ muốn chạy lại phải tạo đối tượng mới
        problem = self._settings.problem()    # ◄ kiểm tra cấu hình trước khi tạo luồng
        if problem:    # ◄ thiếu thông số
            self._center.set_status(STATUS_OFF, problem)    # ◄ bảng thông báo hiện rõ còn thiếu khóa nào
            return False    # ◄ `src/main.py` ghi nhật ký rồi đi tiếp
        self._unsubscribe = self._center.subscribe(self._on_center_event)    # ◄ nghe các thao tác "đã đọc" của người dùng
        # ◄ `daemon=True`: luồng này không giữ phần mềm lại khi thoát
        self._thread = threading.Thread(target=self._run, name="NotificationSource", daemon=True)
        self._thread.start()    # ◄ bắt đầu chạy `_run()`
        return True    # ◄ đã chạy
```

### Dòng 679–712 — `stop()`, `_publish()`, `_on_center_event()`

```python
    def stop(self, timeout: float = 3.0) -> None:    # ◄ `src/main.py` gọi với `timeout=0` để giao diện không khựng
        """
        Dừng luồng nền và xóa thông báo của máy chủ khỏi kho. Chờ luồng tối đa `timeout` giây
        (timeout=0: không chờ - luồng tự kết thúc sau khi lời gọi mạng đang dở trả về, và từ lúc này nó
        không ghi được gì vào kho nữa).
        """
        self._stop.set()    # ◄ bật cờ dừng trước tiên
        self._wake.set()    # ◄ luồng nền đang ngủ thì dậy ngay để thấy cờ dừng
        if self._unsubscribe is not None:    # ◄ đã đăng ký nghe kho
            self._unsubscribe()    # ◄ thôi nhận sự kiện của kho
            self._unsubscribe = None    # ◄ gọi `stop()` lần nữa cũng không sao
        with self._gate:    # ◄ lấy được cổng nghĩa là không còn lượt ghi nào đang dở
            pass        # Chờ lượt ghi đang dở (nếu có) xong; các lượt sau sẽ thấy cờ dừng và bỏ qua
        thread = self._thread    # ◄ chép ra biến riêng
        # ◄ chỉ chờ khi có luồng, không phải chính nó, và được phép chờ
        if thread is not None and thread is not threading.current_thread() and timeout > 0:
            thread.join(timeout)    # ◄ chờ luồng kết thúc, tối đa `timeout` giây
        self._center.clear(SOURCE_SERVER)    # ◄ xóa thông báo của người vừa đăng xuất
        self._center.set_status(STATUS_OFF, "")    # ◄ đưa trạng thái về "chưa nối"

    # ◄ mọi lần luồng nền ghi vào kho đều đi qua hàm này
    def _publish(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Ghi vào kho thông báo, trừ khi nguồn đã được yêu cầu dừng."""
        with self._gate:    # ◄ kiểm tra cờ và ghi phải là một việc liền mạch
            if self._stop.is_set():    # ◄ đã đăng xuất
                return None    # ◄ bỏ kết quả của phiên cũ
            return func(*args, **kwargs)    # ◄ gọi hàm của kho và trả lại kết quả của nó

    # ◄ kho gọi hàm này, thường trên luồng giao diện
    def _on_center_event(self, event: str, notification: Optional[Notification]) -> None:
        """Người dùng đánh dấu đã đọc trên giao diện -> xếp việc báo lại cho máy chủ."""
        # ◄ chỉ quan tâm thông báo của máy chủ
        if event == EVENT_READ and notification is not None and notification.source == SOURCE_SERVER:
            # ◄ xếp việc với lần thử thứ 1; không gọi mạng ở đây để giao diện không bị treo
            self._actions.put(("read", notification.notification_id, 1))
            self._wake.set()    # ◄ đánh thức luồng nền nếu đang ngủ
        elif event == EVENT_READ_ALL:    # ◄ đọc tất cả
            self._actions.put(("read_all", "", 1))    # ◄ mã trống vì áp dụng cho mọi thông báo
            self._wake.set()    # ◄ đánh thức như trên
```

**Vì sao cần `_gate`.** Nếu chỉ kiểm tra cờ rồi mới ghi, `stop()` có thể chen vào giữa hai bước và dữ liệu của người cũ
lọt vào kho đã xóa. Có khóa thì chỉ còn hai khả năng: ghi xong trước, rồi bị dòng 695 xóa; hoặc tới sau và bị bỏ ở dòng
632.

Luồng nền giữ `_gate` cả trong lúc gọi các hàm lắng nghe của kho. Hàm lắng nghe vì thế không được chờ luồng giao diện:
nếu chờ, `stop()` gọi từ luồng giao diện sẽ khóa chết với nó.

### Dòng 714–756 — `_run()`: vòng lặp của luồng nền

```python
    # ------------------------------------------------------------ luồng nền
    def _run(self) -> None:    # ◄ chạy trọn đời trong luồng "NotificationSource"
        failures = 0    # ◄ số lần lỗi liên tiếp, quyết định thời gian chờ
        client = None    # ◄ tạo trong vòng lặp để lỗi lúc tạo cũng được bắt
        while not self._stop.is_set():    # ◄ mỗi vòng là một lần kết nối hoặc một lần hỏi
            delay: Optional[float] = None    # ◄ thời gian ngủ cuối vòng
            # ◄ mặc định là có: việc "đã đọc" được gửi ngay, không đợi hết giờ ngủ
            wake_on_action = True       # Thao tác "đã đọc" của người dùng có được cắt ngang lượt chờ không
            try:    # ◄ gom mọi lỗi của một vòng về một chỗ
                if client is None:    # ◄ vòng đầu, hoặc lần trước tạo không được
                    self._publish(self._center.set_status, STATUS_CONNECTING, "")    # ◄ hiện "đang kết nối"
                    client = self._client_factory(self._settings)    # ◄ ở đây mới nạp `requests`
                self._drain_actions(client)    # ◄ báo "đã đọc" trước, để lịch sử tải về ngay sau đó đã khớp
                self._sync(client)    # ◄ tải lịch sử, tự đăng nhập nếu chưa có token
                failures = 0    # ◄ tải được lịch sử nghĩa là máy chủ đã hoạt động lại
                connect = self._realtime_connect()    # ◄ xem có dùng được WebSocket không
                if connect is not None:    # ◄ dùng được chế độ tức thời
                    # ◄ ở lại đây suốt thời gian còn kết nối; lỗi riêng của WebSocket được xử lý bên trong
                    delay = self._listen_guarded(client, connect)
                else:    # ◄ không có WebSocket
                    self._publish(self._center.set_status, STATUS_POLLING, "")    # ◄ hiện "đang hỏi định kỳ"
                    delay = self._settings.poll_seconds    # ◄ ngủ một chu kỳ rồi hỏi lại
            except _RealtimeRejected as exc:    # ◄ máy chủ từ chối hẳn (mã 4400/4403)
                self._realtime_allowed = False    # ◄ cả phiên này không thử WebSocket nữa
                # ◄ ghi lý do vào nhật ký
                logger.warning("Máy chủ thông báo từ chối WebSocket (%s); chuyển sang hỏi định kỳ", exc)
                delay = 1.0    # ◄ vòng sau chuyển sang hỏi định kỳ
            except NotificationAuthError as exc:    # ◄ sai tài khoản hoặc sai địa chỉ; phải đứng trước `except Exception`
                self._publish(self._center.set_status, STATUS_ERROR, str(exc))    # ◄ hiện lý do trong bảng thông báo
                logger.warning("Máy chủ thông báo: %s", exc)    # ◄ ghi nhật ký để người quản trị thấy
                delay = self.AUTH_RETRY_SECONDS    # ◄ chờ lâu rồi mới thử lại
                # Sai tài khoản: chờ đủ lâu, không đăng nhập lại mỗi lần người dùng bấm "đã đọc"
                wake_on_action = False    # ◄ thao tác bấm trong lúc này nằm chờ trong hàng đợi
            except Exception as exc:  # pylint: disable=broad-except    # ◄ mọi lỗi còn lại
                # Lỗi mạng, máy chủ khởi động lại...: không để luồng chết, thử lại sau
                failures += 1    # ◄ thêm một lần lỗi
                delay = self._retry_delay(exc, failures)    # ◄ chờ theo loại lỗi và số lần lỗi
                # ◄ cắt còn 150 ký tự cho vừa bảng; lỗi không có chữ thì hiện tên loại lỗi
                self._publish(self._center.set_status, STATUS_ERROR, str(exc)[:150] or type(exc).__name__)
                # ◄ mức info vì đây là chuyện thường khi mạng chập chờn
                logger.info("Máy chủ thông báo chưa sẵn sàng (%s); thử lại sau %.0f giây",
                            type(exc).__name__, delay)    # ◄ tên lỗi và số giây chờ
            if delay and not self._stop.is_set():    # ◄ đã được yêu cầu dừng thì khỏi ngủ
                # ◄ chờ trên `_wake` thì dậy khi có việc hoặc khi dừng; chờ trên `_stop` thì chỉ dậy khi dừng
                (self._wake if wake_on_action else self._stop).wait(delay)
            # Xóa cờ đánh thức SAU khi chờ: thao tác "đã đọc" tới trong lúc đang gọi mạng không bị bỏ lỡ
            self._wake.clear()    # ◄ hạ cờ cho lần ngủ sau; việc đang chờ đã nằm trong hàng đợi, vòng sau sẽ gửi
        if client is not None:    # ◄ ra khỏi vòng lặp, từng kết nối
            client.close()    # ◄ đóng phiên HTTP
```

`failures` được đặt về 0 ngay sau khi tải lịch sử thành công, nên nó chỉ đếm lỗi của API. Lỗi riêng của WebSocket có bộ
đếm khác, do `_listen_guarded()` giữ.

**Vì sao có `wake_on_action`.** Sai tài khoản thì phải chờ 300 giây. Nếu lúc đó mỗi lần người dùng bấm "đã đọc" lại đánh
thức luồng nền, phần mềm sẽ đăng nhập sai thêm một lần, và bấm nhiều lần có thể khiến máy chủ khóa tài khoản. Vì vậy trong
trường hợp này luồng chờ trên `_stop`: chỉ việc đăng xuất hoặc thoát mới cắt ngang được.

### Dòng 758–776 — `_retry_delay()` và `_realtime_connect()`

```python
    @staticmethod    # ◄ `@staticmethod`: không dùng `self`, kiểm thử gọi thẳng được
    def _retry_delay(exc: BaseException, failures: int) -> float:    # ◄ trả số giây chờ
        """Thời gian chờ trước khi thử lại, theo mã đóng WebSocket của máy chủ (nếu có)."""
        # ◄ lỗi đóng kết nối của `websockets` giữ mã ở `exc.rcvd.code`; lỗi khác thì ra None
        code = getattr(getattr(exc, "rcvd", None), "code", None)
        if code == 4401:                    # Vé hết hạn/đã dùng: xin vé mới ngay    # ◄ vé không còn hợp lệ
            return 0.5    # ◄ chờ rất ngắn vì vòng sau tự xin vé mới
        if code == 1012:                    # Máy chủ đang khởi động lại    # ◄ đóng để khởi động lại
            return 1.0 + random.uniform(0, 4)    # ◄ 1–5 giây, rải đều để các máy không nối lại cùng lúc
        if code in (1013, 4429):            # Máy chủ quá tải / quá nhiều kết nối    # ◄ máy chủ yêu cầu giảm tải
            return 15.0 + random.uniform(0, 15)    # ◄ 15–30 giây
        # ◄ 2, 4, 8, 16, 32 rồi tối đa 60 giây, cộng thêm tới 1,5 giây ngẫu nhiên
        return min(60.0, 2.0 ** min(failures, 6)) + random.uniform(0, 1.5)

    def _realtime_connect(self) -> Optional[Callable[[str], Any]]:    # ◄ quyết định chế độ ở mỗi vòng
        """Hàm mở WebSocket nếu dùng được chế độ tức thời, ngược lại None (hỏi định kỳ)."""
        if not self._realtime_allowed or not self._settings.ws_url:    # ◄ đã bị từ chối, hoặc chưa khai báo địa chỉ
            return None    # ◄ hỏi định kỳ
        if time.monotonic() < self._ws_pause_until:    # ◄ chưa hết 5 phút tạm dừng do WebSocket hỏng liên tiếp
            return None         # WebSocket vừa hỏng nhiều lần liên tiếp: đang tạm hỏi định kỳ    # ◄ vòng này hỏi định kỳ
        # ◄ ưu tiên hàm của kiểm thử; chưa cài thư viện thì cũng ra None
        return self._ws_connect or default_ws_connect(self._settings.verify_tls)
```

### Dòng 778–802 — `_listen_guarded()`: lỗi riêng của WebSocket

```python
    def _listen_guarded(self, client: Any, connect: Callable[[str], Any]) -> float:    # ◄ `_run()` gọi thay vì gọi thẳng `_listen()`
        """
        Chạy _listen() và trả về số giây nên chờ trước vòng kế tiếp. Lỗi của RIÊNG WebSocket (sai địa chỉ, bị
        tường lửa chặn, chứng chỉ...) trong khi API vẫn tốt thì không báo lỗi lên giao diện: thử lại với
        thời gian chờ tăng dần, hỏng liên tiếp WS_FAILURES_BEFORE_POLLING lần thì tạm chuyển sang hỏi định kỳ.
        Lỗi của API (NotificationApiError) và việc máy chủ từ chối hẳn được ném tiếp cho _run() xử lý.
        """
        try:    # ◄ bọc trọn thời gian giữ kết nối
            self._listen(client, connect)       # Trở về khi được yêu cầu dừng; mất kết nối thì ném lỗi
            return 1.0    # ◄ chỉ tới đây khi được yêu cầu dừng
        except (_RealtimeRejected, NotificationApiError):    # ◄ máy chủ từ chối hẳn, hoặc API hỏng (gồm cả sai tài khoản)
            raise    # ◄ `_run()` đã có nhánh riêng cho các lỗi này
        # ◄ phần còn lại là lỗi của riêng WebSocket: không mở được, bị ngắt, im lặng quá lâu
        except Exception as exc:  # pylint: disable=broad-except
            self._ws_failures += 1    # ◄ thêm một lần hỏng liên tiếp
            self._publish(self._center.set_status, STATUS_POLLING, "")    # ◄ API vẫn tốt nên hiện "đang hỏi định kỳ", không hiện lỗi
            if self._ws_failures >= self.WS_FAILURES_BEFORE_POLLING:    # ◄ hỏng đủ ba lần
                self._ws_pause_until = time.monotonic() + self.WS_RETRY_SECONDS    # ◄ trong 5 phút tới `_realtime_connect()` trả None
                # ◄ mức warning vì đây thường là lỗi cấu hình cần người xem
                logger.warning("WebSocket của máy chủ thông báo lỗi %d lần liên tiếp (%s); tạm hỏi định kỳ, "
                               "thử nối lại sau %.0f giây", self._ws_failures, type(exc).__name__,
                               self.WS_RETRY_SECONDS)
                return self._settings.poll_seconds    # ◄ chờ một chu kỳ hỏi như chế độ hỏi định kỳ
            delay = self._retry_delay(exc, self._ws_failures)    # ◄ chưa đủ ba lần: chờ ngắn, tăng dần theo số lần hỏng
            # ◄ mức info vì mất kết nối lẻ tẻ là chuyện thường
            logger.info("Mất kết nối WebSocket của máy chủ thông báo (%s); nối lại sau %.0f giây",
                        type(exc).__name__, delay)
            return delay    # ◄ `_run()` ngủ chừng này giây rồi tải lịch sử và nối lại
```

**Vì sao tách khỏi `_run()`.** Tình huống thật: API chạy tốt nhưng cổng WebSocket bị tường lửa chặn, hoặc chứng chỉ của
`wss://` không hợp lệ. Lịch sử vẫn tải được nên `failures` trong `_run()` về 0 ở mỗi vòng; nếu để `_run()` xử lý, phần mềm
sẽ báo lỗi đỏ và nối lại sau vài giây, mãi mãi. Bộ đếm riêng `_ws_failures` cho phép lùi dần: hai lần đầu chờ khoảng 2 rồi
4 giây, từ lần thứ ba thì hỏi định kỳ trong 5 phút trước khi thử lại. Sau 5 phút đó, thêm một lần hỏng là nghỉ tiếp 5 phút,
vì bộ đếm chỉ về 0 khi nhận được tin (dòng 882).

### Dòng 804–817 — `_sync()`: tải lại lịch sử

```python
    def _sync(self, client: Any) -> None:    # ◄ dùng ở đầu vòng, sau khi nối xong và mỗi 5 phút
        """
        Tải lại lịch sử từ máy chủ và gộp vào phần thông báo của máy chủ trong kho. Thông báo máy chủ không
        còn trả về (đã hết hạn ở đó, hoặc nằm ngoài lượt tải) vẫn được giữ làm lịch sử, tối đa
        NOTIFICATION_KEEP_DAYS ngày.
        """
        items, unread = client.feed()    # ◄ lời gọi mạng, nằm ngoài khóa `_gate`
        for _round in range(2):    # ◄ tối đa hai vòng: người dùng bấm liên tục cũng không giữ luồng ở đây mãi
            if self._actions.empty():    # ◄ không có thao tác nào chen vào, kết quả còn mới
                break    # ◄ ra khỏi vòng để ghi vào kho
            # Người dùng vừa bấm "đã đọc" trong lúc đang tải: kết quả trên đã cũ. Báo cho máy chủ rồi tải lại.
            self._drain_actions(client)    # ◄ báo máy chủ trước
            items, unread = client.feed()    # ◄ rồi tải lại, lần này máy chủ đã biết là đã đọc
        # ◄ ghi vào kho nếu phiên còn hiệu lực; `keep_missing=True`: thông báo máy chủ không còn trả về vẫn ở lại làm lịch sử
        self._publish(self._center.replace_source, SOURCE_SERVER, items, unread, keep_missing=True)
```

### Dòng 819–849 — `_drain_actions()`: gửi các thao tác "đã đọc"

```python
    def _drain_actions(self, client: Any) -> None:    # ◄ chạy trên luồng nền
        """
        Gửi lên máy chủ các thao tác "đã đọc" đang chờ. Lỗi tạm thời (mất mạng, máy chủ lỗi 5xx) thì xếp lại
        để lượt sau gửi tiếp, tối đa ACTION_ATTEMPTS lần; lỗi khác (ví dụ thông báo đã bị xóa) thì bỏ qua.
        Máy chủ từ chối tài khoản thì mọi thao tác chưa gửi được giữ lại, chờ tới khi đăng nhập lại được.
        """
        retry: List[Tuple[str, str, int]] = []    # ◄ các thao tác cần gửi lại ở lượt sau
        try:    # ◄ bọc cả vòng lặp: ra bằng đường nào thì khối `finally` ở cuối cũng chạy
            while True:    # ◄ gửi cho tới khi hết việc
                try:    # ◄ hàng đợi có thể trống
                    entry = self._actions.get_nowait()    # ◄ lấy ngay, không chờ
                except queue.Empty:    # ◄ đã hết việc
                    break    # ◄ ra khỏi vòng để xếp lại các việc chưa gửi được
                action, notification_id, attempt = entry    # ◄ `attempt` là số thứ tự lần thử này
                try:    # ◄ mỗi thao tác bọc riêng
                    if action == "read":    # ◄ đọc một thông báo
                        client.mark_read(notification_id)    # ◄ báo mã đó cho máy chủ
                    else:    # ◄ "read_all"
                        client.mark_all_read()    # ◄ báo đã đọc tất cả
                except NotificationAuthError:    # ◄ sai tài khoản; phải đứng trước nhánh dưới vì đây là lớp con
                    retry.append(entry)         # Chưa gửi được: giữ nguyên, không tính là một lần thử
                    raise    # ◄ để `_run()` chờ 300 giây rồi mới đăng nhập lại
                except NotificationApiError as exc:    # ◄ mất mạng hoặc máy chủ trả mã lỗi
                    # ◄ không có mã HTTP nghĩa là chưa tới được máy chủ; 5xx là lỗi phía máy chủ
                    temporary = exc.status is None or exc.status >= 500
                    if temporary and attempt < self.ACTION_ATTEMPTS:    # ◄ còn lượt thử
                        retry.append((action, notification_id, attempt + 1))    # ◄ giữ lại, tăng số lần thử
                    # ◄ ghi nhật ký cho cả hai trường hợp: sẽ thử lại hoặc bỏ hẳn
                    logger.info("Chưa báo được trạng thái đã đọc cho máy chủ thông báo: %s", exc)
        finally:    # ◄ chạy cả khi vòng lặp kết thúc bình thường lẫn khi bị lỗi sai tài khoản cắt ngang
            # Kể cả khi dừng giữa chừng vì lỗi: việc đang chờ gửi lại không được rơi mất
            for entry in retry:    # ◄ chỉ xếp lại sau khi đã thôi lấy việc khỏi hàng đợi
                self._actions.put(entry)    # ◄ nếu xếp ngay trong vòng `while` trên, cả ba lần thử sẽ bị dùng hết trong một lượt
```

**Khi nào gửi lại.** Mạng chập chờn đúng lúc bấm "đã đọc" thì thao tác được giữ lại và gửi ở lượt sau, tối đa 3 lần. Lỗi
4xx như 404 (thông báo đã bị xóa trên máy chủ) thì bỏ luôn vì gửi lại cũng vô ích. Dù thao tác bị bỏ, `_locally_read` của
kho vẫn giữ thông báo là đã đọc trong phiên này; chỉ máy chủ chưa biết, nên lần đăng nhập sau thông báo có thể hiện lại là
chưa đọc.

**Vì sao có `try ... finally`.** Lỗi sai tài khoản (`NotificationAuthError`) làm hàm dừng ngay giữa vòng lặp. Lúc đó có hai
nhóm thao tác đã ra khỏi hàng đợi mà máy chủ chưa nhận: thao tác vừa bị từ chối, và các thao tác gặp lỗi tạm thời trước đó
đang nằm trong `retry`. Thao tác bị từ chối được thêm vào `retry` với số lần thử giữ nguyên (máy chủ chưa hề xử lý nó), rồi
khối `finally` đưa cả hai nhóm trở lại hàng đợi. Khi quản trị viên sửa xong tài khoản và `_run()` đăng nhập lại được, các
thao tác này được gửi đi như bình thường.

### Dòng 851–891 — `_listen()`: giữ kết nối WebSocket

```python
    def _listen(self, client: Any, connect: Callable[[str], Any]) -> None:    # ◄ chạy trên luồng nền cho tới khi mất kết nối hoặc bị dừng
        """Giữ kết nối WebSocket và nhận sự kiện cho tới khi mất kết nối hoặc được yêu cầu dừng."""
        ticket = client.ws_ticket("user")    # ◄ vé mới cho mỗi lần nối
        if self._last_event_id is None:    # ◄ lần nối đầu tiên của phiên; các lần sau tiếp tục từ mã sự kiện cuối đã nhận
            # ◄ đặt sau `ws_ticket()`, nên chắc chắn vừa có phản hồi HTTP để biết giờ máy chủ
            self._last_event_id = self._initial_cursor(client)
        url = f"{self._settings.ws_url}/ws/events?" + urlencode(    # ◄ ghép địa chỉ, ví dụ ws://may-chu/noti/ws/events?ticket=...
            {"ticket": ticket, "last_event_id": self._last_event_id})    # ◄ mã sự kiện cuối cùng đã nhận, để máy chủ phát lại phần bị lỡ
        try:    # ◄ mở kết nối có thể lỗi
            connection = connect(url)    # ◄ chờ tối đa 15 giây
        except Exception as exc:  # pylint: disable=broad-except    # ◄ mọi lỗi khi mở
            self._raise_if_rejected(exc)    # ◄ bị từ chối hẳn thì đổi thành `_RealtimeRejected`
            raise    # ◄ còn lại ném tiếp cho `_listen_guarded()` xử lý
        last_message = last_sync = time.monotonic()    # ◄ đồng hồ `monotonic` không nhảy khi người dùng chỉnh giờ Windows
        try:    # ◄ từ đây có kết nối phải đóng
            self._publish(self._center.set_status, STATUS_REALTIME, "")    # ◄ hiện "nhận tức thời"
            while not self._stop.is_set():    # ◄ mỗi vòng nhận một tin hoặc hết 1 giây
                try:    # ◄ chờ tin nhắn
                    raw = connection.recv(timeout=1.0)    # ◄ chỉ chờ 1 giây để còn kiểm tra cờ dừng và gửi thao tác "đã đọc"
                except TimeoutError:    # ◄ không có tin trong 1 giây, đây là chuyện bình thường
                    now = time.monotonic()    # ◄ thời điểm hiện tại
                    self._drain_actions(client)    # ◄ người dùng bấm "đã đọc" thì tối đa khoảng 1 giây sau được gửi đi
                    if now - last_message > self.SILENCE_SECONDS:    # ◄ quá 60 giây không có cả nhịp tim
                        # ◄ tự coi là mất kết nối; `from None` giấu lỗi hết giờ chờ khỏi vết lỗi
                        raise ConnectionError("Máy chủ thông báo im lặng quá lâu") from None
                    if now - last_sync > self.RESYNC_SECONDS:    # ◄ quá 5 phút chưa tải lại lịch sử
                        self._sync(client)    # ◄ tải lại để bù sự kiện có thể đã lỡ
                        last_sync = now    # ◄ tính lại từ đầu
                    continue    # ◄ quay lại chờ tin
                except Exception as exc:  # pylint: disable=broad-except    # ◄ kết nối đã đóng hoặc hỏng
                    self._raise_if_rejected(exc)    # ◄ xét mã đóng
                    raise    # ◄ `_listen_guarded()` quyết định chờ bao lâu rồi nối lại
                last_message = time.monotonic()    # ◄ có tin, kể cả nhịp tim, nghĩa là kết nối còn sống
                # ◄ đếm lại từ đầu; chỉ hỏng LIÊN TIẾP mới chuyển sang hỏi định kỳ
                self._ws_failures = 0       # Đã nhận được tin: kết nối WebSocket này dùng được
                if self._handle_message(raw):    # ◄ True khi cần tải lại lịch sử
                    self._sync(client)    # ◄ lấy lại toàn bộ
                    last_sync = time.monotonic()    # ◄ tính lại mốc 5 phút
                self._drain_actions(client)    # ◄ tin tới dồn dập thì vẫn gửi được thao tác "đã đọc"
        finally:    # ◄ chạy trong mọi trường hợp: dừng, lỗi, bị từ chối
            try:    # ◄ đóng cũng có thể lỗi
                connection.close()    # ◄ trả kết nối
            except Exception:  # pylint: disable=broad-except    # ◄ kết nối hỏng sẵn thì bỏ qua
                logger.debug("Không đóng được WebSocket thông báo", exc_info=True)    # ◄ chỉ ghi ở mức debug
```

Lỗi `TimeoutError` phải được bắt trước `except Exception`; đảo thứ tự hai nhánh thì cứ 1 giây không có tin là kết nối bị
bỏ. `src/main.py` không chờ luồng này khi đăng xuất, nên nó tự thoát sau tối đa khoảng 1 giây nếu đang chờ tin.

### Dòng 893–904 — `_initial_cursor()`: con trỏ cho lần nối đầu tiên

```python
    def _initial_cursor(self, client: Any) -> str:    # ◄ chỉ gọi một lần trong mỗi phiên
        """
        Con trỏ cho lần nối WebSocket đầu tiên: "bây giờ" theo đồng hồ MÁY CHỦ (lấy từ phản hồi HTTP gần nhất),
        lùi lại CURSOR_MARGIN_SECONDS. Mã sự kiện của Redis Stream là thời gian của máy chủ tính bằng mili giây,
        nên nếu dùng đồng hồ của máy người dùng mà đồng hồ đó chạy nhanh thì các sự kiện trong khoảng chênh
        lệch sẽ bị máy chủ coi là "đã nhận rồi". Không biết giờ máy chủ thì đành dùng giờ máy này.
        """
        server_now = getattr(client, "server_now", None)    # ◄ máy khách giả của kiểm thử có thể không có hàm này
        now = server_now() if callable(server_now) else None    # ◄ giờ máy chủ, hoặc None nếu chưa biết
        if now is None:    # ◄ máy chủ không gửi tiêu đề `Date`
            now = time.time()    # ◄ đành dùng giờ máy này
        # ◄ lùi 5 giây, đổi sang mili giây; "-0" là số thứ tự nhỏ nhất trong mili giây đó
        return f"{int((now - self.CURSOR_MARGIN_SECONDS) * 1000)}-0"
```

**Vì sao dùng giờ máy chủ.** Máy chủ chỉ phát lại các sự kiện có mã lớn hơn con trỏ. Nếu đồng hồ máy người dùng chạy
nhanh 3 phút mà con trỏ lấy theo đồng hồ đó, mọi sự kiện trong 3 phút tới đều bị coi là "đã nhận rồi". Lùi thêm 5 giây có
thể làm vài sự kiện được phát lại, nhưng không sao: `add()` gộp thông báo trùng mã và giữ trạng thái đã đọc.

### Dòng 906–937 — `_raise_if_rejected()` và `_handle_message()`

```python
    @staticmethod    # ◄ không dùng `self`
    def _raise_if_rejected(exc: BaseException) -> None:    # ◄ không ném gì nếu lỗi thuộc loại nối lại được
        """Mã đóng 4400/4403: máy chủ không cho kết nối này, nối lại cũng vô ích."""
        code = getattr(getattr(exc, "rcvd", None), "code", None)    # ◄ lấy mã đóng, cách làm như ở dòng 691
        if code in (4400, 4403):    # ◄ 4400 = yêu cầu sai, 4403 = không đủ quyền
            raise _RealtimeRejected(f"mã {code}") from exc    # ◄ `_run()` bắt lỗi này ở dòng 664

    def _handle_message(self, raw: Any) -> bool:    # ◄ `raw` là chuỗi vừa nhận
        """
        Xử lý một tin nhắn WebSocket. Trả True nếu cần tải lại lịch sử (vừa nối xong, hoặc máy chủ báo
        không phát lại đủ sự kiện đã lỡ).
        """
        try:    # ◄ tin nhắn có thể hỏng
            event = json.loads(raw)    # ◄ đọc JSON
        except (TypeError, ValueError):    # ◄ không phải JSON
            return False    # ◄ bỏ qua, không ngắt kết nối vì một tin hỏng
        if not isinstance(event, dict):    # ◄ JSON nhưng không phải từ điển
            return False    # ◄ bỏ qua
        message_type = event.get("type")    # ◄ tin của hệ thống có trường `type`
        if message_type in ("connected", "replay_incomplete"):    # ◄ vừa nối xong, hoặc máy chủ không phát lại đủ
            return True    # ◄ `_listen()` sẽ tải lại lịch sử
        if message_type in ("heartbeat", "pong"):    # ◄ nhịp tim hoặc trả lời ping
            return False    # ◄ không cần làm gì, dòng 807 đã ghi nhận kết nối còn sống
        stream_id = event.get("stream_id") or event.get("event_id")    # ◄ mã của sự kiện trong dòng sự kiện
        if stream_id:    # ◄ sự kiện có mã
            self._last_event_id = str(stream_id)    # ◄ lần nối sau tiếp tục từ đây
        item = notification_from_event(event)    # ◄ đổi thành thông báo
        if item is not None:    # ◄ sự kiện có gắn với thông báo
            # ◄ ghi vào kho nếu chưa bị dừng; kho phát "added" và chuông hiện ngay
            self._publish(self._center.add, item.title, item.body, severity=item.severity, kind=item.kind,
                          # ◄ cùng mã với lịch sử nên lần đồng bộ sau không tạo bản thứ hai
                          notification_id=item.notification_id, created_at=item.created_at,
                          source=SOURCE_SERVER)    # ◄ gắn nhãn nguồn máy chủ
        return False    # ◄ đã xử lý xong, không cần tải lại
```

Máy chủ chấp nhận kết nối trước rồi mới kiểm tra vé, nên mã 4400/4401/4403 thường tới ở lần `recv()` đầu tiên (dòng 868)
chứ không phải lúc mở kết nối (dòng 859). Vì vậy cả hai chỗ đều phải kiểm tra.

### Dòng 940–971 — `_main()`: chạy thử từ dòng lệnh

```python
def _main() -> int:    # ◄ trả mã thoát: 0 = tốt, 1 = có vấn đề
    """Chạy thử: `cd src && python -m services.notification_service` - kiểm tra cấu hình và tải lịch sử."""
    import sys  # pylint: disable=import-outside-toplevel    # ◄ chỉ cần khi chạy thử

    # ◄ cho biết mỗi khóa lấy từ nguồn nào, không lộ giá trị
    from services.secret_store import describe  # pylint: disable=import-outside-toplevel

    if hasattr(sys.stdout, "reconfigure"):    # ◄ đầu ra có thể đã bị thay bằng đối tượng không có hàm này
        # ◄ cửa sổ lệnh của Windows thường không dùng UTF-8, không đổi thì chữ có dấu gây lỗi
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    # ◄ bốn khóa chính
    names = ("NOTIFICATION_API_URL", "NOTIFICATION_WS_URL", "NOTIFICATION_USERNAME", "NOTIFICATION_PASSWORD")
    for name, source in describe(names):    # ◄ hỏi nguồn của từng khóa
        print(f"  {name:24} {source}")    # ◄ `:24` căn cột tên rộng 24 ký tự
    settings = NotificationServerSettings.load()    # ◄ đọc cấu hình như lúc chạy thật
    if not settings.enabled:    # ◄ thiếu thông số
        print(f"CHƯA DÙNG ĐƯỢC: {settings.problem()}")    # ◄ nêu tên khóa còn thiếu
        return 1    # ◄ báo thất bại cho nơi gọi lệnh
    client = NotificationServerClient(settings)    # ◄ dùng thẳng lớp gọi API, không tạo luồng nền
    try:    # ◄ thử một lời gọi thật
        items, unread = client.feed()    # ◄ gồm cả đăng nhập và tải lịch sử
    except NotificationApiError as exc:    # ◄ gồm cả lỗi sai tài khoản, vì đó là lớp con
        print(f"LỖI: {exc}")    # ◄ câu tiếng Việt dễ hiểu
        return 1    # ◄ báo thất bại
    finally:    # ◄ chạy cả khi đã `return` ở trên
        client.close()    # ◄ đóng phiên HTTP
    print(f"Kết nối được {settings.api_url}: {len(items)} thông báo, {unread} chưa đọc.")    # ◄ tóm tắt kết quả
    print("Nhận tức thời (WebSocket): " + (    # ◄ cho biết sẽ chạy chế độ nào
        "có" if settings.ws_url and default_ws_connect() else    # ◄ có địa chỉ và có thư viện; ở đây chưa thử nối WebSocket thật
        "không - sẽ hỏi định kỳ (cần NOTIFICATION_WS_URL và `pip install websockets`)"))    # ◄ hướng dẫn cách bật
    return 0    # ◄ thành công


if __name__ == "__main__":    # ◄ chỉ chạy khi gọi trực tiếp, không chạy khi được import
    raise SystemExit(_main())    # ◄ thoát với mã do `_main()` trả về
```

Lệnh chạy thử (cần cấu hình thật, có gọi mạng):

```powershell
cd src
python -m services.notification_service
```

**Tóm tắt luồng chạy**

- Phần mềm khởi động: `src/main.py` tạo `NotificationCenter`; chuông đăng ký nghe qua `subscribe()`.
- Đăng nhập xong: `_start_notifications()` gọi `NotificationServerSettings.load()`, tạo `NotificationServerSource`, gọi
  `start()`. Thiếu cấu hình thì dừng ở đây, chuông chỉ nhận thông báo nội bộ.
- Luồng nền `_run()`: gửi thao tác "đã đọc" đang chờ, tải lịch sử bằng `feed()` rồi đưa vào `replace_source()`.
- Có WebSocket: `_listen_guarded()` gọi `_listen()` để xin vé, nối, nhận sự kiện và gọi `add()`. Không có: ngủ
  `poll_seconds` rồi lặp lại.
- WebSocket hỏng mà API vẫn tốt: nối lại với thời gian chờ tăng dần; hỏng 3 lần liên tiếp thì hỏi định kỳ 5 phút rồi thử
  lại. Bảng thông báo không hiện lỗi trong lúc đó.
- Kho thay đổi: `_emit()` gọi chuông; chuông xếp việc về luồng giao diện, cập nhật huy hiệu và bảng.
- Người dùng bấm "đã đọc": kho phát `read`/`read_all`, `_on_center_event()` xếp vào `_actions`, luồng nền gửi lên máy chủ,
  gặp lỗi tạm thời thì gửi lại tối đa 3 lần.
- Đăng xuất hoặc thoát: `stop(timeout=0)` bật cờ dừng, xóa thông báo của máy chủ; khi đăng xuất, `src/main.py` xóa luôn
  phần còn lại của kho.

**Lưu ý khi sửa tệp này**

- Luồng nền ghi vào kho phải qua `_publish()`. Gọi thẳng `self._center.add(...)` trong luồng nền có thể đưa thông báo của
  người cũ vào phiên của người mới.
- Hàm đưa vào `subscribe()` chạy trên luồng bất kỳ: không chạm widget, không chờ luồng giao diện.
- Thêm trường giờ mới thì cho qua `parse_time()`. Lẫn giờ có múi giờ với giờ không múi giờ làm `items()` ném `TypeError`.
- Hai lớp lỗi có ý nghĩa khác nhau trong luồng nền: ném `NotificationApiError` từ `_listen()` thì `_run()` báo lỗi lên giao
  diện; ném loại khác thì `_listen_guarded()` coi là lỗi riêng của WebSocket và chỉ chuyển sang hỏi định kỳ.
- Tăng `feed_limit` quá 100 thì máy chủ từ chối yêu cầu; tăng quá `NOTIFICATION_MAX_ITEMS` thì kho lại cắt bớt.
