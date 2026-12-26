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
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Optional

from utils.constants import SESSION_CHECK_SECONDS, SESSION_HEARTBEAT_SECONDS, SESSION_RETRY_SECONDS

logger = logging.getLogger(__name__)

STATE_ACTIVE = "ACTIVE"
# Không hỏi được CSDL nhiều lần liên tiếp: khoảng chờ tăng gấp đôi sau mỗi lần, tối đa chừng này giây
MAX_RETRY_SECONDS = 300

# Lời giải thích cho người dùng khi phiên kết thúc, theo trạng thái do check_session() trả về
SESSION_END_MESSAGES = {
    "REVOKED": "Tài khoản của bạn vừa bị đăng xuất khỏi máy này từ xa (quản trị viên thu hồi phiên đăng nhập).\n\n"
               "Hãy đăng nhập lại để tiếp tục.",
    "LOCKED": "Tài khoản của bạn đã bị khóa.\n\nHãy liên hệ quản trị viên.",
    "CHANGED": "Mật khẩu, quyền hoặc liên kết đăng nhập của tài khoản vừa được thay đổi.\n\n"
               "Hãy đăng nhập lại để dùng thông tin mới.",
    "EXPIRED": "Phiên đăng nhập đã hết hạn.\n\nHãy đăng nhập lại.",
    "MISSING": "Phiên đăng nhập không còn tồn tại (tài khoản có thể đã bị xóa).\n\n"
               "Hãy đăng nhập lại hoặc liên hệ quản trị viên.",
}
_DEFAULT_END_MESSAGE = "Phiên đăng nhập không còn hiệu lực.\n\nHãy đăng nhập lại."


def session_end_message(state: Any) -> str:
    """Câu báo cho người dùng biết vì sao họ bị đưa về màn hình đăng nhập."""
    return SESSION_END_MESSAGES.get(str(state), _DEFAULT_END_MESSAGE)


class SessionWatcher:
    """Luồng nền kiểm tra và ghi nhịp hoạt động cho một phiên đăng nhập."""

    def __init__(self, database: Any, token: str, *,
                 post: Callable[..., Any],
                 on_invalid: Callable[[str], None],
                 check_seconds: float = SESSION_CHECK_SECONDS,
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
        self._post = post
        self._on_invalid = on_invalid
        self.check_seconds = check_seconds
        self.heartbeat_seconds = heartbeat_seconds
        self.retry_seconds = retry_seconds
        self._stopped = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @staticmethod
    def supported(database: Any) -> bool:
        """Dịch vụ CSDL có hàm kiểm tra phiên không (dịch vụ giả lập trong kiểm thử có thể không có)."""
        return callable(getattr(database, "check_session", None))

    @property
    def running(self) -> bool:
        return self._thread is not None and not self._stopped.is_set()

    def start(self) -> bool:
        """Bắt đầu theo dõi. Trả False nếu không có gì để theo dõi (thiếu token hoặc CSDL không hỗ trợ)."""
        if self._thread is not None or not self._token or not self.supported(self._database):
            return False
        self._thread = threading.Thread(target=self._run, name="SessionWatcher", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        """Dừng theo dõi. Không chờ luồng nền: lệnh CSDL đang chạy dở cứ chạy nốt, kết quả bị bỏ qua."""
        self._stopped.set()

    # ------------------------------------------------------------------ luồng nền
    def _run(self) -> None:
        delay = 0.0             # Lượt đầu chạy ngay: phiên hiện "đang mở" ở trang chủ ngay sau khi đăng nhập
        failures = 0
        next_beat = 0.0
        # wait() trả True khi stop() được gọi -> thoát vòng lặp; hết `delay` giây mà chưa dừng -> trả False
        while not self._stopped.wait(delay):
            state = self._check()
            if self._stopped.is_set():
                return
            if state is None:
                failures += 1
                delay = min(self.retry_seconds * 2 ** (failures - 1), MAX_RETRY_SECONDS)
                continue
            failures = 0
            if state != STATE_ACTIVE:
                logger.warning("Phiên đăng nhập hết hiệu lực trong lúc đang dùng (trạng thái %s)", state)
                self._post(self._deliver, state)
                return
            if time.monotonic() >= next_beat:
                self._beat()
                next_beat = time.monotonic() + self.heartbeat_seconds
            delay = self.check_seconds

    def _check(self) -> Optional[str]:
        """Trạng thái của phiên theo CSDL; None nếu không hỏi được (không được coi là hết hiệu lực)."""
        try:
            result = self._database.check_session(self._token)
        except Exception as exc:  # pylint: disable=broad-except
            # Không ghi str(exc): thông báo của ODBC có thể chứa câu lệnh SQL
            logger.warning("Không kiểm tra được phiên đăng nhập (%s)", type(exc).__name__)
            return None
        if not isinstance(result, dict) or result.get("success") is not True:
            return None
        state = result.get("state")
        return state if isinstance(state, str) and state else None

    def _beat(self) -> None:
        """Ghi nhịp hoạt động. Lỗi ở đây không ảnh hưởng tới việc kiểm tra phiên."""
        touch = getattr(self._database, "touch_session", None)
        if not callable(touch):
            return
        try:
            touch(self._token)
        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("Không ghi được nhịp hoạt động của phiên (%s)", type(exc).__name__)

    # ------------------------------------------------------------------ luồng giao diện
    def _deliver(self, state: str) -> None:
        """Chạy trên luồng giao diện. Đã stop() (người dùng vừa tự đăng xuất) thì không báo nữa."""
        if self._stopped.is_set():
            return
        self._stopped.set()
        self._on_invalid(state)
