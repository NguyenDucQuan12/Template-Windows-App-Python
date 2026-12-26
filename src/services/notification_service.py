"""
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
from __future__ import annotations

import json
import logging
import queue
import random
import ssl
import threading
import time
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlencode

from services.secret_store import get_secret
from utils.constants import NOTIFICATION_KEEP_DAYS, NOTIFICATION_MAX_ITEMS, NOTIFICATION_POLL_SECONDS

logger = logging.getLogger(__name__)

SOURCE_LOCAL = "local"      # Thông báo do chính phần mềm tạo ra
SOURCE_SERVER = "server"    # Thông báo lấy từ Notification Server
SEVERITIES = ("info", "success", "warning", "error", "critical")

# Sự kiện gửi tới các hàm đã subscribe()
EVENT_ADDED = "added"        # Có thông báo mới (kèm thông báo đó)
EVENT_READ = "read"          # Người dùng vừa đánh dấu đã đọc một thông báo (kèm thông báo đó)
EVENT_READ_ALL = "read_all"  # Người dùng vừa đánh dấu đã đọc tất cả
EVENT_RESET = "reset"        # Danh sách thay đổi nhiều (đồng bộ lại, xóa...): hãy vẽ lại toàn bộ
EVENT_STATUS = "status"      # Trạng thái kết nối máy chủ thông báo thay đổi

# Trạng thái của nguồn máy chủ (để hiển thị trong bảng thông báo)
STATUS_OFF = "off"                # Chưa cấu hình máy chủ thông báo
STATUS_CONNECTING = "connecting"
STATUS_REALTIME = "realtime"      # Đang nối WebSocket: thông báo tới tức thời
STATUS_POLLING = "polling"        # Đang hỏi định kỳ
STATUS_ERROR = "error"

Listener = Callable[[str, Optional["Notification"]], None]


@dataclass(frozen=True)
class Notification:
    """Một thông báo. Bất biến: muốn đổi (ví dụ đánh dấu đã đọc) thì kho tạo bản sao mới."""
    notification_id: str
    title: str
    body: str = ""
    severity: str = "info"                  # info | success | warning | error | critical
    kind: str = ""                          # Loại thông báo (notification_type của máy chủ), để lọc nếu cần
    created_at: Optional[datetime] = None   # Giờ địa phương của máy này
    read: bool = False
    source: str = SOURCE_LOCAL
    persist: bool = True                    # False = chỉ nằm trong bộ nhớ, không ghi vào bảng dbo.UserNotifications

    @property
    def key(self) -> Tuple[str, str]:
        """Khóa duy nhất trong kho: hai nguồn khác nhau được phép trùng mã thông báo."""
        return self.source, self.notification_id


class NotificationCenter:
    """
    Kho thông báo dùng chung. An toàn với nhiều luồng: nguồn máy chủ ghi từ luồng nền, giao diện đọc ở
    luồng giao diện. Hàm đã subscribe() được gọi NGAY TRÊN LUỒNG vừa thay đổi kho, nên phía giao diện phải
    tự chuyển về luồng giao diện (xem NotificationBell).
    """

    def __init__(self, max_items: int = NOTIFICATION_MAX_ITEMS, keep_days: float = NOTIFICATION_KEEP_DAYS) -> None:
        self._max_items = max(10, int(max_items))
        self._keep = timedelta(days=max(1.0, float(keep_days)))    # Thông báo cũ hơn thế này thì bỏ
        self._lock = threading.RLock()
        self._items: Dict[Tuple[str, str], Notification] = {}
        self._order: Dict[Tuple[str, str], int] = {}        # Thứ tự thêm vào, dùng khi hai thông báo cùng giờ
        self._sequence = 0
        self._listeners: List[Listener] = []
        self._synced_sources: set = set()                   # Nguồn đã đồng bộ ít nhất một lần
        self._extra_unread: Dict[str, int] = {}             # Số chưa đọc trên máy chủ mà chưa tải về
        # Thông báo người dùng VỪA đánh dấu đã đọc ở đây mà nguồn (máy chủ) có thể chưa kịp ghi nhận:
        # lần đồng bộ sau vẫn giữ là đã đọc, tới khi chính nguồn xác nhận.
        self._locally_read: set = set()
        self._status: Tuple[str, str] = (STATUS_OFF, "")

    # ------------------------------------------------------------ đăng ký lắng nghe
    def subscribe(self, listener: Listener) -> Callable[[], None]:
        """Đăng ký hàm nhận (tên sự kiện, thông báo hoặc None). Trả về hàm hủy đăng ký."""
        with self._lock:
            self._listeners.append(listener)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)
        return unsubscribe

    def _emit(self, event: str, notification: Optional[Notification] = None) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(event, notification)
            except Exception:  # pylint: disable=broad-except
                # Một nơi lắng nghe lỗi không được làm hỏng nơi khác hay luồng đang ghi kho
                logger.exception("Lỗi trong hàm lắng nghe thông báo")

    # ------------------------------------------------------------ đọc
    def items(self) -> List[Notification]:
        """Mọi thông báo còn trong hạn giữ, mới nhất đứng trước."""
        with self._lock:
            cutoff = self._cutoff()
            return sorted((item for item in self._items.values() if not self._expired(item, cutoff)),
                          key=self._sort_key, reverse=True)

    def _sort_key(self, item: Notification):
        return (item.created_at or datetime.min, self._order.get(item.key, 0))

    def _cutoff(self) -> datetime:
        """Mốc thời gian: thông báo tạo trước mốc này đã quá hạn giữ."""
        return datetime.now() - self._keep

    @staticmethod
    def _expired(item: Notification, cutoff: datetime) -> bool:
        return item.created_at is not None and item.created_at < cutoff

    @property
    def unread_count(self) -> int:
        """Số thông báo chưa đọc (gồm cả phần máy chủ báo còn nhưng chưa tải về)."""
        with self._lock:
            cutoff = self._cutoff()
            loaded = sum(1 for item in self._items.values() if not item.read and not self._expired(item, cutoff))
            return loaded + sum(self._extra_unread.values())

    @property
    def status(self) -> Tuple[str, str]:
        """(trạng thái, chi tiết) của nguồn máy chủ thông báo."""
        with self._lock:
            return self._status

    # ------------------------------------------------------------ ghi
    def add(self, title: str, body: str = "", *, severity: str = "info", kind: str = "",
            notification_id: Optional[str] = None, created_at: Optional[datetime] = None,
            read: bool = False, source: str = SOURCE_LOCAL, persist: bool = True) -> Notification:
        """
        Thêm một thông báo (gọi được từ mọi luồng). Trùng (source, notification_id) với thông báo đã có
        thì cập nhật nội dung và giữ nguyên trạng thái đã đọc.
        - persist=False: thông báo chỉ nằm trong bộ nhớ (không ghi vào CSDL). Dùng cho tin chỉ có nghĩa
          trong lần chạy này của máy này.
        """
        with self._lock:
            self._sequence += 1
            # Mã tự sinh phải khác nhau giữa các lần mở phần mềm: thông báo cũ được nạp lại từ CSDL, mã
            # đếm từ 1 sẽ trùng với mã của lần chạy trước và bị coi là "cập nhật thông báo cũ"
            identifier = str(notification_id) if notification_id else f"local-{uuid.uuid4().hex}"
            item = Notification(
                notification_id=identifier, title=str(title or "(không có tiêu đề)"), body=str(body or ""),
                severity=severity if severity in SEVERITIES else "info", kind=str(kind or ""),
                created_at=created_at or datetime.now(), read=bool(read), source=source, persist=bool(persist))
            previous = self._items.get(item.key)
            if previous is not None:
                item = replace(item, read=previous.read or item.read)
            else:
                self._order[item.key] = self._sequence
            self._items[item.key] = item
            self._trim()
            kept = item.key in self._items     # False: thông báo đã quá hạn giữ nên bị bỏ ngay
        if kept or previous is not None:
            self._emit(EVENT_ADDED if previous is None else EVENT_RESET, item if previous is None else None)
        return item

    def restore(self, notifications: Iterable[Notification]) -> int:
        """
        Nạp lại thông báo đã lưu từ lần trước (services/notification_store.py đọc từ CSDL lúc đăng nhập).
        Khác add(): không báo "có thông báo mới" cho từng dòng (không dội bong bóng), chỉ yêu cầu vẽ lại
        một lần. Thông báo đã có sẵn trong kho thì giữ nội dung đang hiển thị, chỉ gộp trạng thái đã đọc.
        Trả về số thông báo được thêm hoặc đổi trạng thái.
        """
        changed = 0
        with self._lock:
            cutoff = self._cutoff()
            # Cũ trước, mới sau: hai thông báo cùng giờ vẫn giữ đúng thứ tự đã lưu
            for item in sorted(notifications, key=lambda value: value.created_at or datetime.min):
                if self._expired(item, cutoff):
                    continue
                current = self._items.get(item.key)
                if current is None:
                    self._sequence += 1
                    self._order[item.key] = self._sequence
                    self._items[item.key] = item
                elif item.read and not current.read:
                    self._items[item.key] = replace(current, read=True)
                else:
                    continue
                if item.read and item.source != SOURCE_LOCAL:
                    # Người dùng đã đọc ở lần trước: lượt đồng bộ với nguồn không được bật lại thành chưa đọc
                    self._locally_read.add(item.key)
                changed += 1
            self._trim()
        if changed:
            self._emit(EVENT_RESET)
        return changed

    def replace_source(self, source: str, notifications: Iterable[Notification],
                       unread_total: Optional[int] = None, *, keep_missing: bool = False) -> List[Notification]:
        """
        Thay toàn bộ thông báo của MỘT nguồn bằng danh sách mới (sau khi tải lại từ máy chủ); thông báo
        của nguồn khác giữ nguyên. Trả về các thông báo CHƯA ĐỌC vừa xuất hiện so với lần đồng bộ trước
        (lần đồng bộ đầu tiên không tính, để mở phần mềm không bị dội một loạt bong bóng).
        - keep_missing=True: thông báo đang có mà danh sách mới không còn nhắc tới (đã ra khỏi lượt tải,
          đã hết hạn trên máy chủ) vẫn được GIỮ làm lịch sử cho tới khi quá hạn giữ của kho.
        """
        fresh: List[Notification] = []
        with self._lock:
            first_sync = source not in self._synced_sources
            self._synced_sources.add(source)
            previous_items = {key: item for key, item in self._items.items() if key[0] == source}
            old_keys = set(previous_items)
            for key in old_keys:
                del self._items[key]
            source_unread = 0       # Số chưa đọc THEO NGUỒN trong phần vừa tải (để tính phần chưa tải về)
            for item in notifications:
                if item.source != source:
                    item = replace(item, source=source)
                if item.read:
                    self._locally_read.discard(item.key)        # Nguồn đã ghi nhận: không cần nhớ nữa
                else:
                    source_unread += 1
                    if item.key in self._locally_read:
                        # Người dùng đã đọc nhưng kết quả này được lấy trước khi nguồn kịp ghi nhận
                        item = replace(item, read=True)
                if item.key not in self._order:
                    self._sequence += 1
                    self._order[item.key] = self._sequence
                self._items[item.key] = item
                if not first_sync and item.key not in old_keys and not item.read:
                    fresh.append(item)
            if keep_missing:
                for key in old_keys - self._items.keys():
                    self._items[key] = previous_items[key]
                    if not previous_items[key].read:
                        # Coi như máy chủ vẫn đang tính thông báo này là chưa đọc, để không đếm hai lần
                        source_unread += 1
            # Thông báo đã rời khỏi lịch sử của nguồn: bỏ luôn thứ tự và dấu "đã đọc tại chỗ" của nó
            for key in [key for key in self._order if key[0] == source and key not in self._items]:
                del self._order[key]
            self._locally_read = {key for key in self._locally_read if key[0] != source or key in self._items}
            self._extra_unread[source] = max(0, int(unread_total) - source_unread) if unread_total is not None else 0
            self._trim()
        self._emit(EVENT_RESET)
        for item in fresh[:3]:      # Tối đa 3 lần báo "có thông báo mới" cho một lượt đồng bộ
            self._emit(EVENT_ADDED, item)
        return fresh

    def mark_read(self, notification_id: str, source: Optional[str] = None) -> bool:
        """Đánh dấu đã đọc một thông báo. Trả True nếu có thay đổi."""
        with self._lock:
            item = next((value for value in self._items.values()
                         if value.notification_id == str(notification_id)
                         and (source is None or value.source == source)), None)
            if item is None or item.read:
                return False
            item = replace(item, read=True)
            self._items[item.key] = item
            if item.source != SOURCE_LOCAL:
                self._locally_read.add(item.key)
        self._emit(EVENT_READ, item)
        return True

    def mark_all_read(self) -> int:
        """Đánh dấu đã đọc tất cả. Trả về số thông báo vừa đổi trạng thái."""
        with self._lock:
            changed = 0
            for key, item in list(self._items.items()):
                if not item.read:
                    self._items[key] = replace(item, read=True)
                    changed += 1
                    if item.source != SOURCE_LOCAL:
                        self._locally_read.add(key)
            had_extra = any(self._extra_unread.values())
            self._extra_unread.clear()
        if changed or had_extra:
            self._emit(EVENT_READ_ALL)
        return changed

    def clear(self, source: Optional[str] = None) -> None:
        """Xóa thông báo của một nguồn (None = tất cả), ví dụ khi đăng xuất."""
        with self._lock:
            for key in [key for key in self._items if source is None or key[0] == source]:
                del self._items[key]
            for key in [key for key in self._order if source is None or key[0] == source]:
                del self._order[key]
            self._locally_read = {key for key in self._locally_read if source is not None and key[0] != source}
            if source is None:
                self._extra_unread.clear()
                self._synced_sources.clear()
            else:
                self._extra_unread.pop(source, None)
                self._synced_sources.discard(source)
        self._emit(EVENT_RESET)

    def set_status(self, state: str, detail: str = "") -> None:
        """Nguồn máy chủ báo trạng thái kết nối (để bảng thông báo hiển thị)."""
        with self._lock:
            if self._status == (state, detail):
                return
            self._status = (state, detail)
        self._emit(EVENT_STATUS)

    def _trim(self) -> None:
        """Bỏ thông báo quá hạn giữ, rồi giữ tối đa max_items thông báo: bỏ cái cũ nhất trước (đang giữ khóa)."""
        cutoff = self._cutoff()
        for item in [value for value in self._items.values() if self._expired(value, cutoff)]:
            del self._items[item.key]
            self._order.pop(item.key, None)
            self._locally_read.discard(item.key)
        overflow = len(self._items) - self._max_items
        if overflow <= 0:
            return
        for item in sorted(self._items.values(), key=self._sort_key)[:overflow]:
            del self._items[item.key]
            self._order.pop(item.key, None)
            self._locally_read.discard(item.key)


# ---------------------------------------------------------------------------
# Notification Server: cấu hình, gọi API, nguồn chạy nền
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NotificationServerSettings:
    """Thông số kết nối tới dự án Notification Server."""
    api_url: str = ""           # Ví dụ http://192.168.1.50:8000  (máy chủ API: đăng nhập, lịch sử)
    ws_url: str = ""            # Ví dụ ws://192.168.1.50:1234/noti (máy chủ đẩy thông báo tức thời)
    username: str = ""
    password: str = ""
    poll_seconds: float = NOTIFICATION_POLL_SECONDS
    feed_limit: int = 50
    timeout: float = 10.0
    verify_tls: bool = True

    @classmethod
    def load(cls) -> "NotificationServerSettings":
        """Đọc từ .env / kho khóa bí mật (xem services/secret_store.py). Thiếu gì thì để trống."""
        def number(name: str, default: float, minimum: float) -> float:
            try:
                return max(minimum, float(get_secret(name) or default))
            except ValueError:
                logger.warning("Giá trị của %s không phải số; dùng mặc định %s", name, default)
                return default

        return cls(
            api_url=get_secret("NOTIFICATION_API_URL").strip().rstrip("/"),
            ws_url=get_secret("NOTIFICATION_WS_URL").strip().rstrip("/"),
            username=get_secret("NOTIFICATION_USERNAME").strip(),
            password=get_secret("NOTIFICATION_PASSWORD"),
            poll_seconds=number("NOTIFICATION_POLL_SECONDS", NOTIFICATION_POLL_SECONDS, 5.0),
            timeout=number("NOTIFICATION_TIMEOUT", 10.0, 2.0),
            verify_tls=get_secret("NOTIFICATION_VERIFY_TLS", "1").strip().lower() not in ("0", "false", "no", "off"),
        )

    def problem(self) -> str:
        """Lý do chưa dùng được máy chủ thông báo ("" nếu đã đủ cấu hình)."""
        missing = [name for name, value in (("NOTIFICATION_API_URL", self.api_url),
                                            ("NOTIFICATION_USERNAME", self.username),
                                            ("NOTIFICATION_PASSWORD", self.password)) if not value]
        return "Chưa khai báo " + ", ".join(missing) if missing else ""

    @property
    def enabled(self) -> bool:
        """Đã đủ thông số để kết nối chưa."""
        return not self.problem()


class NotificationApiError(Exception):
    """Máy chủ thông báo trả lỗi hoặc không kết nối được (thông báo tiếng Việt, hiển thị được)."""

    def __init__(self, message: str, status: Optional[int] = None) -> None:
        super().__init__(message)
        self.status = status


class NotificationAuthError(NotificationApiError):
    """Sai tài khoản/mật khẩu của máy chủ thông báo: thử lại ngay cũng vô ích."""


def parse_time(value: Any) -> datetime:
    """Đổi thời gian dạng ISO của máy chủ sang giờ địa phương (không kèm múi giờ). Lỗi -> giờ hiện tại."""
    if isinstance(value, datetime):
        moment = value
    else:
        try:
            moment = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except ValueError:
            return datetime.now()
    if moment.tzinfo is not None:
        try:
            moment = moment.astimezone().replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):
            # Windows không đổi được múi giờ cho ngày trước 1970 / quá xa. Một dòng có ngày lạ không được
            # làm hỏng cả lượt tải lịch sử: giữ nguyên giờ gốc, bỏ múi giờ.
            moment = moment.replace(tzinfo=None)
    return moment


def notification_from_feed(row: Dict[str, Any]) -> Optional[Notification]:
    """Một dòng của GET /notifications/feed -> Notification (None nếu dòng không hợp lệ)."""
    if not isinstance(row, dict) or not row.get("notification_id"):
        return None
    return Notification(
        notification_id=str(row["notification_id"]),
        title=str(row.get("title") or "(không có tiêu đề)"),
        body=str(row.get("body") or row.get("short_body") or ""),
        severity=str(row.get("severity") or "info") if row.get("severity") in SEVERITIES else "info",
        kind=str(row.get("notification_type") or ""),
        created_at=parse_time(row.get("created_at")),
        read=str(row.get("state") or "unread") != "unread",
        source=SOURCE_SERVER)


def notification_from_event(event: Dict[str, Any]) -> Optional[Notification]:
    """Một sự kiện WebSocket -> Notification (None nếu không phải thông báo)."""
    if not isinstance(event, dict) or not event.get("notification_id"):
        return None
    content = event.get("content") if isinstance(event.get("content"), dict) else {}
    return Notification(
        notification_id=str(event["notification_id"]),
        title=str(content.get("title") or event.get("title") or "(không có tiêu đề)"),
        body=str(content.get("body") or event.get("message") or ""),
        severity=str(event.get("severity")) if event.get("severity") in SEVERITIES else "info",
        kind=str(event.get("notification_type") or event.get("event_type") or ""),
        created_at=parse_time(event.get("created_at")) if event.get("created_at") else datetime.now(),
        read=False,
        source=SOURCE_SERVER)


class NotificationServerClient:
    """Gọi API của Notification Server bằng `requests`. Mỗi đối tượng chỉ dùng trong MỘT luồng."""

    def __init__(self, settings: NotificationServerSettings, session: Any = None) -> None:
        self.settings = settings
        if session is None:
            # Chỉ nạp thư viện requests khi thật sự gọi máy chủ thông báo (khởi động phần mềm nhanh hơn)
            import requests  # pylint: disable=import-outside-toplevel
            session = requests.Session()
        self._http = session
        self._token = ""
        self._clock_offset: Optional[float] = None     # (giờ máy chủ - giờ máy này), giây; None = chưa biết

    def server_now(self) -> Optional[float]:
        """
        Thời điểm hiện tại theo đồng hồ MÁY CHỦ (giây kể từ 1970), suy ra từ tiêu đề HTTP `Date` của phản hồi
        gần nhất. None nếu máy chủ chưa trả tiêu đề đó. Dùng để đặt con trỏ WebSocket ban đầu: đồng hồ máy
        người dùng chạy sai cũng không làm lỡ thông báo.
        """
        return None if self._clock_offset is None else time.time() + self._clock_offset

    def _remember_server_time(self, response: Any) -> None:
        try:
            value = response.headers.get("Date")
            if value:
                self._clock_offset = parsedate_to_datetime(value).timestamp() - time.time()
        except (AttributeError, TypeError, ValueError, OverflowError, OSError):
            pass        # Không có hoặc không đọc được tiêu đề Date: giữ giá trị cũ

    def close(self) -> None:
        """Đóng kết nối HTTP đang giữ."""
        try:
            self._http.close()
        except Exception:  # pylint: disable=broad-except
            logger.debug("Không đóng được phiên HTTP của máy chủ thông báo", exc_info=True)

    def login(self) -> None:
        """Đăng nhập lấy JWT. Sai tài khoản -> NotificationAuthError."""
        settings = self.settings
        try:
            # API nhận dữ liệu dạng FORM (không phải JSON)
            response = self._http.post(
                f"{settings.api_url}/auth/login",
                data={"username": settings.username, "password": settings.password},
                timeout=settings.timeout, verify=settings.verify_tls)
        except Exception as exc:  # pylint: disable=broad-except
            raise NotificationApiError(
                f"Không kết nối được máy chủ thông báo ({type(exc).__name__})") from exc
        if response.status_code == 404:
            raise NotificationAuthError(
                "Không thấy API đăng nhập trên máy chủ thông báo (kiểm tra NOTIFICATION_API_URL)", 404)
        if response.status_code in (400, 401, 403, 422):
            raise NotificationAuthError("Máy chủ thông báo từ chối tài khoản đã cấu hình", response.status_code)
        if response.status_code != 200:
            raise NotificationApiError(f"Đăng nhập máy chủ thông báo thất bại (HTTP {response.status_code})",
                                       response.status_code)
        try:
            data = response.json()
        except ValueError as exc:
            raise NotificationApiError("Máy chủ thông báo trả dữ liệu không hợp lệ khi đăng nhập") from exc
        token = (data.get("data") or {}).get("token") if isinstance(data, dict) else None
        access_token = token.get("access_token") if isinstance(token, dict) else token
        access_token = access_token or (data.get("access_token") if isinstance(data, dict) else None)
        if not access_token:
            raise NotificationApiError("Phản hồi đăng nhập của máy chủ thông báo không có access_token")
        self._token = str(access_token)

    def _request(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        """Gọi API có kèm token; token hết hạn (401) thì đăng nhập lại và thử thêm đúng một lần."""
        settings = self.settings
        for attempt in range(2):
            if not self._token:
                self.login()
            try:
                response = self._http.request(
                    method, f"{settings.api_url}{path}", headers={"Authorization": f"Bearer {self._token}"},
                    timeout=settings.timeout, verify=settings.verify_tls, **kwargs)
            except Exception as exc:  # pylint: disable=broad-except
                raise NotificationApiError(
                    f"Không kết nối được máy chủ thông báo ({type(exc).__name__})") from exc
            self._remember_server_time(response)
            if response.status_code == 401 and attempt == 0:
                self._token = ""
                continue
            if response.status_code >= 400:
                raise NotificationApiError(f"Máy chủ thông báo trả lỗi HTTP {response.status_code}",
                                           response.status_code)
            try:
                data = response.json()
            except ValueError as exc:
                raise NotificationApiError("Máy chủ thông báo trả dữ liệu không hợp lệ") from exc
            return data if isinstance(data, dict) else {}
        raise NotificationAuthError("Phiên đăng nhập máy chủ thông báo hết hạn", 401)

    def feed(self) -> Tuple[List[Notification], int]:
        """Lịch sử thông báo (mới nhất trước) và tổng số chưa đọc trên máy chủ."""
        data = self._request("GET", "/notifications/feed", params={"limit": self.settings.feed_limit}).get("data")
        data = data if isinstance(data, dict) else {}
        items = [item for item in map(notification_from_feed, data.get("items") or []) if item is not None]
        try:
            unread = int(data.get("unread_count") or 0)
        except (TypeError, ValueError):
            unread = sum(1 for item in items if not item.read)
        return items, unread

    def mark_read(self, notification_id: str) -> None:
        """Báo máy chủ: người dùng đã đọc thông báo này."""
        self._request("POST", f"/notifications/{notification_id}/read")

    def mark_all_read(self) -> None:
        """Báo máy chủ: người dùng đã đọc tất cả."""
        self._request("POST", "/notifications/read-all")

    def ws_ticket(self, channel: str = "user") -> str:
        """Xin vé mở WebSocket (sống 60 giây, dùng một lần)."""
        data = self._request("POST", "/notifications/ws-ticket", params={"channel": channel})
        ticket = (data.get("data") or {}).get("ticket") if isinstance(data.get("data"), dict) else None
        ticket = ticket or data.get("ticket")
        if not ticket:
            raise NotificationApiError("Máy chủ thông báo không cấp vé WebSocket")
        return str(ticket)


def default_ws_connect(verify_tls: bool = True) -> Optional[Callable[[str], Any]]:
    """
    Hàm mở WebSocket của thư viện `websockets` (bản đồng bộ), hoặc None nếu chưa cài thư viện.
    verify_tls=False (NOTIFICATION_VERIFY_TLS=0): với địa chỉ wss:// thì chấp nhận chứng chỉ tự ký, giống
    như phần gọi API - chỉ nên dùng trong mạng nội bộ.
    """
    try:
        from websockets.sync.client import connect  # pylint: disable=import-outside-toplevel
    except ImportError:
        return None

    def open_connection(url: str) -> Any:
        options: Dict[str, Any] = {"open_timeout": 15, "close_timeout": 3}
        if not verify_tls and url.lower().startswith("wss://"):
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            options["ssl"] = context
        return connect(url, **options)

    return open_connection


class _RealtimeRejected(Exception):
    """Máy chủ từ chối hẳn kết nối WebSocket (mã 4400/4403): chuyển sang hỏi định kỳ, không nối lại."""


class NotificationServerSource:
    """
    Luồng nền lấy thông báo từ Notification Server và đổ vào NotificationCenter.

    Vòng đời: start() sau khi người dùng đăng nhập phần mềm, stop() khi đăng xuất hoặc thoát.
    Mỗi đối tượng chỉ chạy MỘT lượt: sau stop() muốn chạy lại thì tạo đối tượng mới (main.py làm vậy ở
    mỗi lần đăng nhập), nhờ đó luồng của lượt cũ không bao giờ ghi nhầm vào phiên mới.
    Mọi lỗi mạng đều được nuốt và thử lại với thời gian chờ tăng dần; luồng không bao giờ làm sập phần mềm.
    """

    RESYNC_SECONDS = 300.0          # Đang nối WebSocket vẫn tải lại lịch sử định kỳ để tự sửa nếu lỡ sự kiện
    SILENCE_SECONDS = 60.0          # Máy chủ gửi nhịp tim 15 giây/lần; im lặng lâu hơn thế là đã mất kết nối
    AUTH_RETRY_SECONDS = 300.0      # Sai tài khoản: chờ lâu rồi mới thử lại, tránh bị máy chủ khóa
    WS_FAILURES_BEFORE_POLLING = 3  # WebSocket hỏng liên tiếp chừng này lần (API vẫn tốt) thì tạm hỏi định kỳ
    WS_RETRY_SECONDS = 300.0        # ... và sau chừng này giây mới thử nối WebSocket lại
    CURSOR_MARGIN_SECONDS = 5.0     # Con trỏ ban đầu lùi lại vài giây; sự kiện trùng thì kho tự gộp theo mã
    ACTION_ATTEMPTS = 3             # Số lần thử báo "đã đọc" cho máy chủ khi gặp lỗi tạm thời

    def __init__(self, center: NotificationCenter, settings: NotificationServerSettings, *,
                 client_factory: Optional[Callable[[NotificationServerSettings], Any]] = None,
                 ws_connect: Optional[Callable[[str], Any]] = None) -> None:
        self._center = center
        self._settings = settings
        self._client_factory = client_factory or NotificationServerClient
        self._ws_connect = ws_connect
        self._stop = threading.Event()
        self._wake = threading.Event()
        # Khóa "cổng ghi": luồng nền chỉ ghi vào kho khi đang giữ khóa này và chưa bị yêu cầu dừng,
        # nên sau stop() chắc chắn không còn dữ liệu của phiên cũ lọt vào kho.
        self._gate = threading.Lock()
        self._actions: "queue.SimpleQueue[Tuple[str, str, int]]" = queue.SimpleQueue()     # (việc, mã, lần thử)
        self._thread: Optional[threading.Thread] = None
        self._unsubscribe: Optional[Callable[[], None]] = None
        self._realtime_allowed = True
        self._ws_failures = 0               # Số lần WebSocket hỏng liên tiếp (chưa nhận được tin nào)
        self._ws_pause_until = 0.0          # time.monotonic(): trước mốc này chỉ hỏi định kỳ
        # Con trỏ của Redis Stream (mã sự kiện cuối đã nhận). None = chưa nối lần nào: _listen() sẽ đặt là
        # "bây giờ" theo đồng hồ máy chủ, vì lịch sử đã lấy qua /feed.
        self._last_event_id: Optional[str] = None

    # ------------------------------------------------------------ vòng đời
    @property
    def running(self) -> bool:
        """Luồng nền còn đang chạy hay không."""
        thread = self._thread
        return thread is not None and thread.is_alive()

    def start(self) -> bool:
        """Bắt đầu luồng nền. Trả False (và không làm gì) nếu chưa đủ cấu hình hoặc đối tượng đã stop()."""
        if self.running:
            return True
        if self._stop.is_set():
            logger.warning("NotificationServerSource đã dừng; hãy tạo đối tượng mới để chạy lại")
            return False
        problem = self._settings.problem()
        if problem:
            self._center.set_status(STATUS_OFF, problem)
            return False
        self._unsubscribe = self._center.subscribe(self._on_center_event)
        self._thread = threading.Thread(target=self._run, name="NotificationSource", daemon=True)
        self._thread.start()
        return True

    def stop(self, timeout: float = 3.0) -> None:
        """
        Dừng luồng nền và xóa thông báo của máy chủ khỏi kho. Chờ luồng tối đa `timeout` giây
        (timeout=0: không chờ - luồng tự kết thúc sau khi lời gọi mạng đang dở trả về, và từ lúc này nó
        không ghi được gì vào kho nữa).
        """
        self._stop.set()
        self._wake.set()
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        with self._gate:
            pass        # Chờ lượt ghi đang dở (nếu có) xong; các lượt sau sẽ thấy cờ dừng và bỏ qua
        thread = self._thread
        if thread is not None and thread is not threading.current_thread() and timeout > 0:
            thread.join(timeout)
        self._center.clear(SOURCE_SERVER)
        self._center.set_status(STATUS_OFF, "")

    def _publish(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Ghi vào kho thông báo, trừ khi nguồn đã được yêu cầu dừng."""
        with self._gate:
            if self._stop.is_set():
                return None
            return func(*args, **kwargs)

    def _on_center_event(self, event: str, notification: Optional[Notification]) -> None:
        """Người dùng đánh dấu đã đọc trên giao diện -> xếp việc báo lại cho máy chủ."""
        if event == EVENT_READ and notification is not None and notification.source == SOURCE_SERVER:
            self._actions.put(("read", notification.notification_id, 1))
            self._wake.set()
        elif event == EVENT_READ_ALL:
            self._actions.put(("read_all", "", 1))
            self._wake.set()

    # ------------------------------------------------------------ luồng nền
    def _run(self) -> None:
        failures = 0
        client = None
        while not self._stop.is_set():
            delay: Optional[float] = None
            wake_on_action = True       # Thao tác "đã đọc" của người dùng có được cắt ngang lượt chờ không
            try:
                if client is None:
                    self._publish(self._center.set_status, STATUS_CONNECTING, "")
                    client = self._client_factory(self._settings)
                self._drain_actions(client)
                self._sync(client)
                failures = 0
                connect = self._realtime_connect()
                if connect is not None:
                    delay = self._listen_guarded(client, connect)
                else:
                    self._publish(self._center.set_status, STATUS_POLLING, "")
                    delay = self._settings.poll_seconds
            except _RealtimeRejected as exc:
                self._realtime_allowed = False
                logger.warning("Máy chủ thông báo từ chối WebSocket (%s); chuyển sang hỏi định kỳ", exc)
                delay = 1.0
            except NotificationAuthError as exc:
                self._publish(self._center.set_status, STATUS_ERROR, str(exc))
                logger.warning("Máy chủ thông báo: %s", exc)
                delay = self.AUTH_RETRY_SECONDS
                # Sai tài khoản: chờ đủ lâu, không đăng nhập lại mỗi lần người dùng bấm "đã đọc"
                wake_on_action = False
            except Exception as exc:  # pylint: disable=broad-except
                # Lỗi mạng, máy chủ khởi động lại...: không để luồng chết, thử lại sau
                failures += 1
                delay = self._retry_delay(exc, failures)
                self._publish(self._center.set_status, STATUS_ERROR, str(exc)[:150] or type(exc).__name__)
                logger.info("Máy chủ thông báo chưa sẵn sàng (%s); thử lại sau %.0f giây",
                            type(exc).__name__, delay)
            if delay and not self._stop.is_set():
                (self._wake if wake_on_action else self._stop).wait(delay)
            # Xóa cờ đánh thức SAU khi chờ: thao tác "đã đọc" tới trong lúc đang gọi mạng không bị bỏ lỡ
            self._wake.clear()
        if client is not None:
            client.close()

    @staticmethod
    def _retry_delay(exc: BaseException, failures: int) -> float:
        """Thời gian chờ trước khi thử lại, theo mã đóng WebSocket của máy chủ (nếu có)."""
        code = getattr(getattr(exc, "rcvd", None), "code", None)
        if code == 4401:                    # Vé hết hạn/đã dùng: xin vé mới ngay
            return 0.5
        if code == 1012:                    # Máy chủ đang khởi động lại
            return 1.0 + random.uniform(0, 4)
        if code in (1013, 4429):            # Máy chủ quá tải / quá nhiều kết nối
            return 15.0 + random.uniform(0, 15)
        return min(60.0, 2.0 ** min(failures, 6)) + random.uniform(0, 1.5)

    def _realtime_connect(self) -> Optional[Callable[[str], Any]]:
        """Hàm mở WebSocket nếu dùng được chế độ tức thời, ngược lại None (hỏi định kỳ)."""
        if not self._realtime_allowed or not self._settings.ws_url:
            return None
        if time.monotonic() < self._ws_pause_until:
            return None         # WebSocket vừa hỏng nhiều lần liên tiếp: đang tạm hỏi định kỳ
        return self._ws_connect or default_ws_connect(self._settings.verify_tls)

    def _listen_guarded(self, client: Any, connect: Callable[[str], Any]) -> float:
        """
        Chạy _listen() và trả về số giây nên chờ trước vòng kế tiếp. Lỗi của RIÊNG WebSocket (sai địa chỉ, bị
        tường lửa chặn, chứng chỉ...) trong khi API vẫn tốt thì không báo lỗi lên giao diện: thử lại với
        thời gian chờ tăng dần, hỏng liên tiếp WS_FAILURES_BEFORE_POLLING lần thì tạm chuyển sang hỏi định kỳ.
        Lỗi của API (NotificationApiError) và việc máy chủ từ chối hẳn được ném tiếp cho _run() xử lý.
        """
        try:
            self._listen(client, connect)       # Trở về khi được yêu cầu dừng; mất kết nối thì ném lỗi
            return 1.0
        except (_RealtimeRejected, NotificationApiError):
            raise
        except Exception as exc:  # pylint: disable=broad-except
            self._ws_failures += 1
            self._publish(self._center.set_status, STATUS_POLLING, "")
            if self._ws_failures >= self.WS_FAILURES_BEFORE_POLLING:
                self._ws_pause_until = time.monotonic() + self.WS_RETRY_SECONDS
                logger.warning("WebSocket của máy chủ thông báo lỗi %d lần liên tiếp (%s); tạm hỏi định kỳ, "
                               "thử nối lại sau %.0f giây", self._ws_failures, type(exc).__name__,
                               self.WS_RETRY_SECONDS)
                return self._settings.poll_seconds
            delay = self._retry_delay(exc, self._ws_failures)
            logger.info("Mất kết nối WebSocket của máy chủ thông báo (%s); nối lại sau %.0f giây",
                        type(exc).__name__, delay)
            return delay

    def _sync(self, client: Any) -> None:
        """
        Tải lại lịch sử từ máy chủ và gộp vào phần thông báo của máy chủ trong kho. Thông báo máy chủ không
        còn trả về (đã hết hạn ở đó, hoặc nằm ngoài lượt tải) vẫn được giữ làm lịch sử, tối đa
        NOTIFICATION_KEEP_DAYS ngày.
        """
        items, unread = client.feed()
        for _round in range(2):
            if self._actions.empty():
                break
            # Người dùng vừa bấm "đã đọc" trong lúc đang tải: kết quả trên đã cũ. Báo cho máy chủ rồi tải lại.
            self._drain_actions(client)
            items, unread = client.feed()
        self._publish(self._center.replace_source, SOURCE_SERVER, items, unread, keep_missing=True)

    def _drain_actions(self, client: Any) -> None:
        """
        Gửi lên máy chủ các thao tác "đã đọc" đang chờ. Lỗi tạm thời (mất mạng, máy chủ lỗi 5xx) thì xếp lại
        để lượt sau gửi tiếp, tối đa ACTION_ATTEMPTS lần; lỗi khác (ví dụ thông báo đã bị xóa) thì bỏ qua.
        Máy chủ từ chối tài khoản thì mọi thao tác chưa gửi được giữ lại, chờ tới khi đăng nhập lại được.
        """
        retry: List[Tuple[str, str, int]] = []
        try:
            while True:
                try:
                    entry = self._actions.get_nowait()
                except queue.Empty:
                    break
                action, notification_id, attempt = entry
                try:
                    if action == "read":
                        client.mark_read(notification_id)
                    else:
                        client.mark_all_read()
                except NotificationAuthError:
                    retry.append(entry)         # Chưa gửi được: giữ nguyên, không tính là một lần thử
                    raise
                except NotificationApiError as exc:
                    temporary = exc.status is None or exc.status >= 500
                    if temporary and attempt < self.ACTION_ATTEMPTS:
                        retry.append((action, notification_id, attempt + 1))
                    logger.info("Chưa báo được trạng thái đã đọc cho máy chủ thông báo: %s", exc)
        finally:
            # Kể cả khi dừng giữa chừng vì lỗi: việc đang chờ gửi lại không được rơi mất
            for entry in retry:
                self._actions.put(entry)

    def _listen(self, client: Any, connect: Callable[[str], Any]) -> None:
        """Giữ kết nối WebSocket và nhận sự kiện cho tới khi mất kết nối hoặc được yêu cầu dừng."""
        ticket = client.ws_ticket("user")
        if self._last_event_id is None:
            self._last_event_id = self._initial_cursor(client)
        url = f"{self._settings.ws_url}/ws/events?" + urlencode(
            {"ticket": ticket, "last_event_id": self._last_event_id})
        try:
            connection = connect(url)
        except Exception as exc:  # pylint: disable=broad-except
            self._raise_if_rejected(exc)
            raise
        last_message = last_sync = time.monotonic()
        try:
            self._publish(self._center.set_status, STATUS_REALTIME, "")
            while not self._stop.is_set():
                try:
                    raw = connection.recv(timeout=1.0)
                except TimeoutError:
                    now = time.monotonic()
                    self._drain_actions(client)
                    if now - last_message > self.SILENCE_SECONDS:
                        raise ConnectionError("Máy chủ thông báo im lặng quá lâu") from None
                    if now - last_sync > self.RESYNC_SECONDS:
                        self._sync(client)
                        last_sync = now
                    continue
                except Exception as exc:  # pylint: disable=broad-except
                    self._raise_if_rejected(exc)
                    raise
                last_message = time.monotonic()
                self._ws_failures = 0       # Đã nhận được tin: kết nối WebSocket này dùng được
                if self._handle_message(raw):
                    self._sync(client)
                    last_sync = time.monotonic()
                self._drain_actions(client)
        finally:
            try:
                connection.close()
            except Exception:  # pylint: disable=broad-except
                logger.debug("Không đóng được WebSocket thông báo", exc_info=True)

    def _initial_cursor(self, client: Any) -> str:
        """
        Con trỏ cho lần nối WebSocket đầu tiên: "bây giờ" theo đồng hồ MÁY CHỦ (lấy từ phản hồi HTTP gần nhất),
        lùi lại CURSOR_MARGIN_SECONDS. Mã sự kiện của Redis Stream là thời gian của máy chủ tính bằng mili giây,
        nên nếu dùng đồng hồ của máy người dùng mà đồng hồ đó chạy nhanh thì các sự kiện trong khoảng chênh
        lệch sẽ bị máy chủ coi là "đã nhận rồi". Không biết giờ máy chủ thì đành dùng giờ máy này.
        """
        server_now = getattr(client, "server_now", None)
        now = server_now() if callable(server_now) else None
        if now is None:
            now = time.time()
        return f"{int((now - self.CURSOR_MARGIN_SECONDS) * 1000)}-0"

    @staticmethod
    def _raise_if_rejected(exc: BaseException) -> None:
        """Mã đóng 4400/4403: máy chủ không cho kết nối này, nối lại cũng vô ích."""
        code = getattr(getattr(exc, "rcvd", None), "code", None)
        if code in (4400, 4403):
            raise _RealtimeRejected(f"mã {code}") from exc

    def _handle_message(self, raw: Any) -> bool:
        """
        Xử lý một tin nhắn WebSocket. Trả True nếu cần tải lại lịch sử (vừa nối xong, hoặc máy chủ báo
        không phát lại đủ sự kiện đã lỡ).
        """
        try:
            event = json.loads(raw)
        except (TypeError, ValueError):
            return False
        if not isinstance(event, dict):
            return False
        message_type = event.get("type")
        if message_type in ("connected", "replay_incomplete"):
            return True
        if message_type in ("heartbeat", "pong"):
            return False
        stream_id = event.get("stream_id") or event.get("event_id")
        if stream_id:
            self._last_event_id = str(stream_id)
        item = notification_from_event(event)
        if item is not None:
            self._publish(self._center.add, item.title, item.body, severity=item.severity, kind=item.kind,
                          notification_id=item.notification_id, created_at=item.created_at,
                          source=SOURCE_SERVER)
        return False


def _main() -> int:
    """Chạy thử: `cd src && python -m services.notification_service` - kiểm tra cấu hình và tải lịch sử."""
    import sys  # pylint: disable=import-outside-toplevel

    from services.secret_store import describe  # pylint: disable=import-outside-toplevel

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    names = ("NOTIFICATION_API_URL", "NOTIFICATION_WS_URL", "NOTIFICATION_USERNAME", "NOTIFICATION_PASSWORD")
    for name, source in describe(names):
        print(f"  {name:24} {source}")
    settings = NotificationServerSettings.load()
    if not settings.enabled:
        print(f"CHƯA DÙNG ĐƯỢC: {settings.problem()}")
        return 1
    client = NotificationServerClient(settings)
    try:
        items, unread = client.feed()
    except NotificationApiError as exc:
        print(f"LỖI: {exc}")
        return 1
    finally:
        client.close()
    print(f"Kết nối được {settings.api_url}: {len(items)} thông báo, {unread} chưa đọc.")
    print("Nhận tức thời (WebSocket): " + (
        "có" if settings.ws_url and default_ws_connect() else
        "không - sẽ hỏi định kỳ (cần NOTIFICATION_WS_URL và `pip install websockets`)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
