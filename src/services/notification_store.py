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
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from services.notification_service import SEVERITIES, Notification, NotificationCenter
from utils.constants import NOTIFICATION_DB_POLL_SECONDS, NOTIFICATION_KEEP_DAYS, NOTIFICATION_MAX_ITEMS

logger = logging.getLogger(__name__)

# Nội dung đã ghi xuống CSDL của một thông báo: (tiêu đề, nội dung, mức độ, nhãn)
_Content = Tuple[str, str, str, str]


class _StoreUnavailable(Exception):
    """CSDL chưa có (hoặc chưa cấp quyền) bảng dbo.UserNotifications."""


class _StoreBusy(Exception):
    """Không hỏi được CSDL lúc này (mất mạng, máy chủ bận): thử lại sau."""


def _local_time(value: Any) -> Optional[datetime]:
    """Giờ UTC đọc từ CSDL -> giờ của máy này, không kèm múi giờ (dạng mà kho thông báo dùng)."""
    if not isinstance(value, datetime):
        return None
    try:
        return value.astimezone().replace(tzinfo=None)
    except (OSError, OverflowError, ValueError):
        return value.replace(tzinfo=None)


def notification_from_row(row: Dict[str, Any]) -> Optional[Notification]:
    """Một dòng của db.list_notifications() -> Notification (None nếu dòng không hợp lệ)."""
    if not isinstance(row, dict) or not row.get("Source") or not row.get("SourceId"):
        return None
    severity = str(row.get("Severity") or "info")
    return Notification(
        notification_id=str(row["SourceId"]),
        title=str(row.get("Title") or "(không có tiêu đề)"),
        body=str(row.get("Body") or ""),
        severity=severity if severity in SEVERITIES else "info",
        kind=str(row.get("Kind") or ""),
        created_at=_local_time(row.get("CreatedAt")) or datetime.now(),
        read=row.get("ReadAt") is not None,
        source=str(row["Source"]))


def _content(item: Notification) -> _Content:
    return item.title, item.body, item.severity, item.kind


class NotificationStore:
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
    READ_OVERLAP = timedelta(seconds=5)
    RETRY_SECONDS = 30.0            # Không hỏi được CSDL: thử lại sau chừng này giây, rồi thưa dần...
    MAX_RETRY_SECONDS = 300.0       # ... tối đa chừng này giây
    UNAVAILABLE_RETRY_SECONDS = 600.0   # CSDL chưa có bảng: lâu lâu thử lại để tự bật khi quản trị viên chạy script
    PURGE_SECONDS = 24 * 3600.0     # Chu kỳ xóa thông báo quá hạn giữ
    PURGE_RETRY_SECONDS = 3600.0    # Lượt xóa thất bại: thử lại sau chừng này giây
    PURGE_BATCHES = 5               # Mỗi lượt xóa tối đa chừng này lô (mỗi lô 1000 dòng)

    def __init__(self, center: NotificationCenter, database: Any, email: str, *,
                 keep_days: int = NOTIFICATION_KEEP_DAYS, poll_seconds: float = NOTIFICATION_DB_POLL_SECONDS,
                 limit: int = NOTIFICATION_MAX_ITEMS) -> None:
        self._center = center
        self._database = database
        self._email = email
        self._keep_days = max(1, int(keep_days))
        self._poll_seconds = max(0.05, float(poll_seconds))
        self._limit = max(1, min(1000, int(limit)))
        self._stop = threading.Event()
        self._wake = threading.Event()
        # Khóa "cổng ghi": luồng nền chỉ ghi vào kho khi đang giữ khóa này và chưa bị yêu cầu dừng, nên sau
        # stop() chắc chắn không còn dữ liệu của tài khoản cũ lọt vào kho.
        self._gate = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._unsubscribe: Optional[Callable[[], None]] = None
        self._final: Optional[List[Notification]] = None    # Ảnh chụp kho lúc stop(), để ghi nốt phần chưa lưu
        # Các biến dưới chỉ do luồng nền đọc/ghi
        self._loaded = False
        self._saved: Dict[Tuple[str, str], Tuple[_Content, bool]] = {}     # khóa -> (nội dung đã ghi, đã đọc)
        self._last_id = 0                           # NotificationId lớn nhất đã thấy
        self._read_since: Optional[datetime] = None  # Giờ máy chủ CSDL của lần hỏi gần nhất
        self._next_poll = 0.0
        self._next_resync = 0.0
        self._next_purge = 0.0
        self._warned_keys: set = set()

    # ------------------------------------------------------------ vòng đời
    @staticmethod
    def supported(database: Any) -> bool:
        """Dịch vụ CSDL có các hàm lưu thông báo không (dịch vụ giả lập trong kiểm thử có thể không có)."""
        return all(callable(getattr(database, name, None)) for name in (
            "list_notifications", "save_notification", "mark_notifications_read", "purge_notifications"))

    @property
    def running(self) -> bool:
        """Luồng nền còn đang chạy hay không."""
        thread = self._thread
        return thread is not None and thread.is_alive()

    def start(self) -> bool:
        """Bắt đầu luồng nền. Trả False (và không làm gì) nếu thiếu thông tin hoặc đối tượng đã stop()."""
        if self.running:
            return True
        if self._stop.is_set() or not self._email or not self.supported(self._database):
            return False
        self._unsubscribe = self._center.subscribe(self._on_center_event)
        self._thread = threading.Thread(target=self._run, name="NotificationStore", daemon=True)
        self._thread.start()
        return True

    def stop(self, timeout: float = 0.0) -> None:
        """
        Dừng luồng nền. Những thay đổi chưa kịp ghi (ví dụ vừa bấm "đã đọc" rồi đăng xuất ngay) được ghi nốt ở
        luồng nền từ ảnh chụp kho tại thời điểm này, nên nơi gọi được phép xóa kho ngay sau đó.
        - timeout: số giây chờ luồng nền ghi xong (0 = không chờ; lúc thoát phần mềm nên chờ một chút, vì
          luồng nền bị hủy cùng tiến trình).
        """
        with self._gate:
            if self._stop.is_set():
                return
            self._final = self._center.items()
            self._stop.set()
        unsubscribe, self._unsubscribe = self._unsubscribe, None
        if unsubscribe is not None:
            unsubscribe()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread() and timeout > 0:
            thread.join(timeout)

    def _on_center_event(self, _event: str, _notification: Optional[Notification]) -> None:
        """Kho vừa đổi (gọi từ luồng bất kỳ): chỉ đánh thức luồng nền, không truy vấn CSDL ở đây."""
        self._wake.set()

    def _publish(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Ghi vào kho thông báo, trừ khi đã được yêu cầu dừng."""
        with self._gate:
            if self._stop.is_set():
                return None
            return func(*args, **kwargs)

    # ------------------------------------------------------------ luồng nền
    def _run(self) -> None:
        failures = 0
        while True:
            stopping = self._stop.is_set()
            try:
                if not self._loaded and not stopping:
                    self._load()
                if self._loaded:
                    # Xóa dòng quá hạn TRƯỚC khi ghi: thông báo có mã cố định được báo lại sau hạn giữ sẽ
                    # thành dòng mới, không ghi đè lên dòng cũ đã hết hạn
                    if not stopping and time.monotonic() >= self._next_purge:
                        self._purge()
                    self._flush(self._final if stopping else self._center.items())
                    if not stopping and time.monotonic() >= self._next_poll:
                        self._poll(full=time.monotonic() >= self._next_resync)
                        self._next_poll = time.monotonic() + self._poll_seconds
                failures = 0
                delay = max(self.MIN_WAIT_SECONDS, self._next_poll - time.monotonic())
            except _StoreUnavailable:
                # Lý do đã được dịch vụ CSDL ghi vào log một lần (kèm tên script cần chạy)
                delay = self.UNAVAILABLE_RETRY_SECONDS
            except _StoreBusy as exc:
                failures += 1
                delay = min(self.MAX_RETRY_SECONDS, self.RETRY_SECONDS * (2 ** min(failures - 1, 4)))
                logger.info("Chưa lưu/đọc được thông báo trong CSDL (%s); thử lại sau %.0f giây", exc, delay)
            except Exception:  # pylint: disable=broad-except
                # Luồng nền không được chết vì một lần lỗi: ghi log rồi thử lại sau
                failures += 1
                delay = min(self.MAX_RETRY_SECONDS, self.RETRY_SECONDS * (2 ** min(failures - 1, 4)))
                logger.exception("Lỗi khi đồng bộ thông báo với CSDL")
            if stopping:
                return
            self._wake.wait(delay)
            if not self._stop.is_set():
                self._stop.wait(self.SETTLE_SECONDS)
            self._wake.clear()

    @staticmethod
    def _check(result: Any) -> Dict[str, Any]:
        """Kết quả của dịch vụ CSDL: thành công thì trả lại, thất bại thì ném lỗi tương ứng."""
        if isinstance(result, dict) and result.get("success"):
            return result
        code = result.get("code") if isinstance(result, dict) else None
        if code == "NOTIFICATIONS_UNAVAILABLE":
            raise _StoreUnavailable()
        raise _StoreBusy(str(code or "kết quả không hợp lệ"))

    def _remember_position(self, row: Dict[str, Any]) -> None:
        """Nhớ mốc để lần hỏi sau chỉ lấy phần thay đổi."""
        identifier = row.get("NotificationId")
        if isinstance(identifier, int) and identifier > self._last_id:
            self._last_id = identifier
        if isinstance(row.get("NowUtc"), datetime):
            self._read_since = row["NowUtc"]

    def _load(self) -> None:
        """Nạp thông báo đã lưu của tài khoản vào kho (một lần, ngay sau khi đăng nhập)."""
        result = self._check(self._database.list_notifications(
            self._email, days=self._keep_days, limit=self._limit))
        items: List[Notification] = []
        for row in result.get("records") or []:
            item = notification_from_row(row)
            if item is None:
                continue
            self._remember_position(row)
            self._saved[item.key] = (_content(item), item.read)
            items.append(item)
        self._publish(self._center.restore, items)
        self._loaded = True
        self._next_poll = time.monotonic() + self._poll_seconds
        self._next_resync = time.monotonic() + self.RESYNC_SECONDS
        logger.info("Thông báo: đã nạp %d thông báo đã lưu của tài khoản", len(items))

    def _flush(self, items: Optional[List[Notification]]) -> None:
        """Ghi xuống CSDL những gì trong kho khác với bản đã ghi: thông báo mới, nội dung mới, đã đọc."""
        newly_read: List[Tuple[str, str]] = []
        for item in items or []:
            if not item.persist:
                continue
            saved = self._saved.get(item.key)
            content = _content(item)
            if saved is None or saved[0] != content:
                try:
                    result = self._database.save_notification(
                        self._email, item.source, item.notification_id, item.title, item.body,
                        severity=item.severity, kind=item.kind, created_at=item.created_at, read=item.read)
                except ValueError as exc:
                    # Mã thông báo rỗng hoặc dài quá cột SourceId: không lưu được, và thử lại cũng vô ích
                    if item.key not in self._warned_keys:
                        self._warned_keys.add(item.key)
                        logger.warning("Không lưu được một thông báo của nguồn '%s' vào CSDL: %s", item.source, exc)
                    self._saved[item.key] = (content, item.read)
                    continue
                self._check(result)
                self._saved[item.key] = (content, item.read or bool(saved and saved[1]))
            elif item.read and not saved[1]:
                newly_read.append(item.key)
        if newly_read:
            self._check(self._database.mark_notifications_read(self._email, newly_read))
            for key in newly_read:
                self._saved[key] = (self._saved[key][0], True)

    def _poll(self, full: bool = False) -> None:
        """
        Lấy phần thay đổi do máy khác ghi (thông báo mới, đã đọc ở máy khác) và đưa vào kho.
        - full=False: hỏi nhanh, chỉ lấy dòng mới hơn mốc đã nhớ và dòng vừa được đánh dấu đã đọc.
        - full=True : đọc lại toàn bộ thông báo còn hạn của tài khoản rồi so với kho.
        """
        if full:
            result = self._check(self._database.list_notifications(
                self._email, days=self._keep_days, limit=self._limit))
            self._next_resync = time.monotonic() + self.RESYNC_SECONDS
        else:
            since = self._read_since - self.READ_OVERLAP if self._read_since is not None else None
            result = self._check(self._database.list_notifications(
                self._email, days=self._keep_days, limit=self._limit,
                after_id=self._last_id, read_since=since))
        rows = result.get("records") or []
        # Lượt đọc toàn bộ trả dòng mới nhất trước: đảo lại để đưa vào kho theo thứ tự cũ -> mới
        for row in (reversed(rows) if full else rows):
            self._remember_position(row)
            item = notification_from_row(row)
            if item is None:
                continue
            saved = self._saved.get(item.key)
            content = _content(item)
            if saved is None or saved[0] != content:
                # Ghi nhớ TRƯỚC khi đưa vào kho: sự kiện do chính việc này sinh ra không làm ghi ngược lại CSDL
                self._saved[item.key] = (content, item.read or bool(saved and saved[1]))
                self._publish(self._center.add, item.title, item.body, severity=item.severity, kind=item.kind,
                              notification_id=item.notification_id, created_at=item.created_at,
                              read=item.read, source=item.source)
            elif item.read and not saved[1]:
                self._saved[item.key] = (content, True)
                self._publish(self._center.mark_read, item.notification_id, item.source)

    def _purge(self) -> None:
        """
        Xóa thông báo đã quá hạn giữ (của mọi tài khoản), mỗi lần một lô. Xóa không được (CSDL bận) thì chỉ
        hẹn thử lại, không ném lỗi: việc lưu và đọc thông báo không phải chờ việc dọn dẹp.
        """
        self._next_purge = time.monotonic() + self.PURGE_SECONDS
        removed = 0
        try:
            for _batch in range(self.PURGE_BATCHES):
                result = self._check(self._database.purge_notifications(days=self._keep_days))
                count = len(result.get("data") or [])
                removed += count
                if count < 1000:
                    break
        except _StoreBusy as exc:
            self._next_purge = time.monotonic() + self.PURGE_RETRY_SECONDS
            logger.info("Chưa xóa được thông báo quá hạn (%s); thử lại sau", exc)
        if removed:
            logger.info("Thông báo: đã xóa %d thông báo quá %d ngày", removed, self._keep_days)
