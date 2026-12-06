"""
Chạy tác vụ nền (truy vấn CSDL, gọi mạng, đọc/ghi tệp...) và trả kết quả về luồng giao diện.

Nguyên tắc:
- Hàm `func` chạy trong luồng nền: KHÔNG được chạm vào widget Tk.
- Các callback `on_success` / `on_error` / `on_done` luôn chạy trên luồng giao diện.
- Mọi ngoại lệ trong luồng nền đều được ghi log; luồng không bao giờ "chết lặng".
- Luồng nền là daemon: đóng ứng dụng không phải chờ tác vụ đang treo (mất mạng, truy vấn dài).
"""
from __future__ import annotations

import itertools
import logging
import threading
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


class TaskHandle:
    """Đại diện cho một tác vụ nền đã gửi đi."""

    __slots__ = ("name", "result", "error", "_cancelled", "_done")

    def __init__(self, name: str) -> None:
        self.name = name
        self.result: Any = None
        self.error: Optional[BaseException] = None
        self._cancelled = threading.Event()
        self._done = threading.Event()

    def cancel(self) -> None:
        """
        Bỏ qua kết quả của tác vụ: các callback sẽ KHÔNG được gọi nữa.
        Không dừng được đoạn mã đang chạy trong luồng nền (Python không hỗ trợ hủy luồng).
        """
        self._cancelled.set()

    @property
    def cancelled(self) -> bool:
        """Tác vụ đã bị yêu cầu bỏ qua kết quả hay chưa."""
        return self._cancelled.is_set()

    @property
    def done(self) -> bool:
        """Đoạn mã trong luồng nền đã chạy xong hay chưa."""
        return self._done.is_set()

    def wait(self, timeout: Optional[float] = None) -> bool:
        """Chờ luồng nền chạy xong (KHÔNG gọi trên luồng giao diện với timeout dài)."""
        return self._done.wait(timeout)


class TaskRunner:
    """Gửi tác vụ sang luồng nền và chuyển kết quả về luồng giao diện qua UiDispatcher."""

    def __init__(self, dispatcher) -> None:
        self._dispatcher = dispatcher
        self._lock = threading.Lock()
        self._active = 0
        self._sequence = itertools.count(1)

    @property
    def active_count(self) -> int:
        """Số tác vụ nền đang chạy (dùng để bộ điều phối giao diện kiểm tra hàng đợi nhanh hơn)."""
        return self._active

    def submit(
        self,
        func: Callable[..., Any],
        *args: Any,
        on_success: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[BaseException], None]] = None,
        on_done: Optional[Callable[[], None]] = None,
        guard: Optional[Callable[[], bool]] = None,
        name: Optional[str] = None,
        log_errors: bool = True,
    ) -> TaskHandle:
        """
        Chạy `func(*args)` trong luồng nền.

        - on_success(result): gọi trên luồng giao diện khi `func` trả về bình thường.
        - on_error(exc)     : gọi trên luồng giao diện khi `func` ném ngoại lệ.
        - on_done()         : gọi sau cùng (dùng để ẩn loading, mở lại nút bấm).
        - guard()           : trả False thì bỏ qua mọi callback (ví dụ trang đã bị hủy). Guard được
                              kiểm tra lại trước on_done, phòng khi callback trước đó vừa hủy trang.
        """
        task_name = name or getattr(func, "__name__", "task")
        handle = TaskHandle(task_name)

        def deliver() -> None:
            # Chạy trên luồng giao diện.
            if handle.cancelled or (guard is not None and not guard()):
                return
            try:
                if handle.error is not None:
                    if on_error is not None:
                        on_error(handle.error)
                elif on_success is not None:
                    on_success(handle.result)
            finally:
                # Kiểm tra lại guard: on_success/on_error có thể vừa hủy chính trang/hộp thoại đó
                # (ví dụ lưu xong thì đóng hộp thoại) - khi ấy on_done không được chạm vào widget nữa.
                if on_done is not None and not handle.cancelled and (guard is None or guard()):
                    on_done()

        def worker() -> None:
            try:
                handle.result = func(*args)
            except BaseException as exc:  # pylint: disable=broad-except
                handle.error = exc
                if log_errors:
                    logger.error("Tác vụ nền '%s' gặp lỗi: %s", task_name, exc, exc_info=True)
            finally:
                with self._lock:
                    self._active -= 1
                handle._done.set()  # pylint: disable=protected-access
            self._dispatcher.post(deliver)

        with self._lock:
            self._active += 1
        thread = threading.Thread(
            target=worker,
            name=f"bg-{task_name}-{next(self._sequence)}",
            daemon=True,
        )
        try:
            thread.start()
        except BaseException:
            # Không tạo được luồng (hết tài nguyên): trả lại bộ đếm rồi báo lỗi cho nơi gọi.
            with self._lock:
                self._active -= 1
            raise
        return handle
