"""
UiDispatcher: cầu nối an toàn giữa luồng nền và luồng giao diện (Tk).

Tkinter chỉ cho phép thao tác widget trên luồng đã tạo ra nó. Gọi `widget.after(0, ...)`
từ luồng nền "thường chạy được" nhưng không được bảo đảm: có thể treo khi đóng chương trình,
ném `RuntimeError: main thread is not in main loop`, hoặc lỗi `invalid command name` khi
widget đã bị hủy. Cách an toàn là:

    luồng nền  --post(callable)-->  hàng đợi thread-safe  --luồng giao diện lấy ra và chạy

Mỗi cửa sổ gốc (Tk root) có đúng MỘT dispatcher, lấy bằng `get_dispatcher(widget)`.

Đặc điểm:
- Một vòng kiểm tra hàng đợi duy nhất cho toàn ứng dụng (thay cho nhiều vòng `after` riêng lẻ).
- Tự giãn nhịp kiểm tra khi rảnh, tăng nhịp khi đang có tác vụ nền -> ít tốn CPU mà vẫn mượt.
- Mỗi lượt chỉ xử lý trong một lát thời gian ngắn -> hàng nghìn dòng log không làm đơ giao diện.
- Không lồng nhau: nếu một callback mở hộp thoại (messagebox), các callback sau chờ hộp thoại đóng.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from tkinter import TclError
from typing import Any, Callable

from core.background import TaskRunner
from core.tk_finalizers import (has_deferred_finalizers, install_thread_safe_tk_finalizers,
                                run_deferred_finalizers)

logger = logging.getLogger(__name__)

_ROOT_ATTRIBUTE = "_app_ui_dispatcher"


class UiDispatcher:
    """Hàng đợi lời gọi cần chạy trên luồng giao diện. Phải được tạo trên luồng giao diện."""

    def __init__(self, root, *, idle_interval_ms: int = 80, busy_interval_ms: int = 12,
                 time_slice_ms: float = 10.0, hot_seconds: float = 1.5) -> None:
        self._root = root
        self._queue: "queue.SimpleQueue[tuple]" = queue.SimpleQueue()
        self._ui_thread_id = threading.get_ident()
        self._idle_interval_ms = idle_interval_ms
        self._busy_interval_ms = busy_interval_ms
        self._time_slice = time_slice_ms / 1000.0
        self._hot_seconds = hot_seconds
        self._hot_until = 0.0
        self._after_id = None
        self._stopped = False
        # Đối tượng Tk (biến, ảnh, phông) bị bộ thu gom rác hủy ở luồng nền sẽ được dọn trên luồng
        # giao diện ở mỗi nhịp kiểm tra, thay vì gọi Tcl sai luồng (xem core.tk_finalizers).
        install_thread_safe_tk_finalizers()
        # Bộ chạy tác vụ nền đi kèm: kết quả được trả về qua chính dispatcher này.
        self.tasks = TaskRunner(self)
        self._schedule(self._idle_interval_ms)

    # ------------------------------------------------------------------ API
    @property
    def stopped(self) -> bool:
        """Dispatcher đã dừng (cửa sổ gốc đã bị hủy) hay chưa."""
        return self._stopped

    def is_ui_thread(self) -> bool:
        """Luồng đang gọi có phải luồng giao diện không."""
        return threading.get_ident() == self._ui_thread_id

    def post(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> bool:
        """
        Xếp `func(*args, **kwargs)` vào hàng đợi để chạy trên luồng giao diện.
        Gọi được từ MỌI luồng. Trả False nếu dispatcher đã dừng (lời gọi bị bỏ qua).
        """
        if self._stopped:
            return False
        self._queue.put((func, args, kwargs))
        # Vừa có việc: kiểm tra hàng đợi dày hơn trong một lúc để phản hồi nhanh.
        self._hot_until = time.monotonic() + self._hot_seconds
        return True

    def run(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        """Chạy ngay nếu đang ở luồng giao diện; nếu đang ở luồng nền thì xếp hàng."""
        if self.is_ui_thread():
            func(*args, **kwargs)
        else:
            self.post(func, *args, **kwargs)

    def stop(self) -> None:
        """Dừng vòng kiểm tra và bỏ các lời gọi còn tồn đọng. Gọi trên luồng giao diện."""
        if self._stopped:
            return
        self._stopped = True
        after_id, self._after_id = self._after_id, None
        if after_id is not None:
            try:
                self._root.after_cancel(after_id)
            except (TclError, RuntimeError):
                pass
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    # ------------------------------------------------------------- nội bộ
    def _schedule(self, delay_ms: int) -> None:
        if self._stopped:
            return
        try:
            self._after_id = self._root.after(delay_ms, self._pump)
        except (TclError, RuntimeError):
            # Cửa sổ gốc đã bị hủy.
            self._stopped = True

    def _pump(self) -> None:
        self._after_id = None
        if self._stopped:
            return
        deadline = time.perf_counter() + self._time_slice
        try:
            if has_deferred_finalizers():
                run_deferred_finalizers()
            while True:
                try:
                    func, args, kwargs = self._queue.get_nowait()
                except queue.Empty:
                    break
                try:
                    func(*args, **kwargs)
                except Exception:  # pylint: disable=broad-except
                    logger.exception("Lỗi khi xử lý tác vụ giao diện %s",
                                     getattr(func, "__qualname__", repr(func)))
                if self._stopped:
                    return
                if time.perf_counter() >= deadline:
                    break
        finally:
            if not self._stopped:
                busy = (not self._queue.empty()
                        or self.tasks.active_count > 0
                        or time.monotonic() < self._hot_until)
                self._schedule(self._busy_interval_ms if busy else self._idle_interval_ms)


def get_dispatcher(widget) -> UiDispatcher:
    """
    Lấy dispatcher của cửa sổ gốc chứa `widget` (tạo mới ở lần gọi đầu tiên).
    Phải gọi trên luồng giao diện.
    """
    root = widget._root()  # pylint: disable=protected-access
    dispatcher = getattr(root, _ROOT_ATTRIBUTE, None)
    if dispatcher is None or dispatcher.stopped:
        dispatcher = UiDispatcher(root)
        setattr(root, _ROOT_ATTRIBUTE, dispatcher)

        def _on_destroy(event, _root=root, _dispatcher=dispatcher):
            # <Destroy> gắn trên cửa sổ gốc cũng nhận sự kiện của widget con -> phải lọc.
            if event.widget is _root:
                _dispatcher.stop()

        try:
            root.bind("<Destroy>", _on_destroy, add="+")
        except TclError:
            pass
    return dispatcher
