"""
Kiểm tra chương trình có được mở hai lần không, và báo cho phiên đang chạy hiện cửa sổ lên
khi người dùng mở chương trình lần thứ hai (thường do cửa sổ đang ẩn dưới khay hệ thống).
"""
import ctypes
import logging
import multiprocessing
import sys
import threading
from contextlib import contextmanager
from ctypes import wintypes
from typing import Callable, Optional

logger = logging.getLogger(__name__)

ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5
EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0x00000000
ASFW_ANY = 0xFFFFFFFF


class AlreadyRunningError(RuntimeError):
    """Một phiên bản khác của ứng dụng đang chạy."""


def _kernel32():
    """Nạp kernel32 và khai báo kiểu tham số cho các hàm sử dụng (an toàn với Python 64-bit)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    kernel32.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateEventW.restype = wintypes.HANDLE

    kernel32.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.OpenEventW.restype = wintypes.HANDLE

    kernel32.SetEvent.argtypes = (wintypes.HANDLE,)
    kernel32.SetEvent.restype = wintypes.BOOL

    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.WaitForSingleObject.restype = wintypes.DWORD

    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32


@contextmanager
def single_instance(name: str):
    """
    Chỉ cho phép một phiên bản chạy trong phạm vi tên mutex.

    Phải giữ context này suốt thời gian ứng dụng hoạt động.
    Chỉ hỗ trợ Windows.
    """
    if sys.platform != "win32":
        raise RuntimeError("single_instance chỉ hỗ trợ Windows.")

    kernel32 = _kernel32()

    ctypes.set_last_error(0)
    handle = kernel32.CreateMutexW(None, False, name)
    error = ctypes.get_last_error()

    if not handle:
        if error == ERROR_ACCESS_DENIED:
            # Mutex cùng tên ĐÃ CÓ nhưng tiến trình này không đủ quyền mở nó: bản đang chạy được mở bằng
            # "Run as administrator" còn bản này chạy quyền thường. Vẫn là "đã có một bản đang chạy".
            raise AlreadyRunningError("Ứng dụng đã được mở ở một phiên bản khác (đang chạy bằng quyền quản trị).")
        # Không tạo/mở được mutex: báo lỗi, không tự cho app chạy tiếp.
        raise ctypes.WinError(error)

    try:
        if error == ERROR_ALREADY_EXISTS:
            raise AlreadyRunningError("Ứng dụng đã được mở ở một phiên bản khác.")
        yield
    finally:
        kernel32.CloseHandle(handle)


class ActivationSignal:
    """
    Kênh báo hiệu "hãy hiện cửa sổ lên" giữa các lần mở ứng dụng (Windows named event).

    - Phiên đang chạy:  signal = ActivationSignal(name); signal.listen(callback)
    - Lần mở thứ hai:   ActivationSignal.notify(name)

    `callback` được gọi từ LUỒNG NỀN -> phải tự chuyển về luồng giao diện
    (ví dụ `lambda: app.ui.post(app.restore_window)`).
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self._kernel32 = _kernel32()
        # Auto-reset event: mỗi lần SetEvent đánh thức đúng một lần chờ
        self._handle = self._kernel32.CreateEventW(None, False, False, name)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def listen(self, callback: Callable[[], None]) -> None:
        """Bắt đầu lắng nghe trong một luồng nền (gọi nhiều lần vẫn chỉ có một luồng)."""
        if not self._handle or self._thread is not None:
            return

        def loop() -> None:
            while not self._stop.is_set():
                # Chờ tối đa 0,5 giây để còn kiểm tra cờ dừng
                result = self._kernel32.WaitForSingleObject(self._handle, 500)
                if result == WAIT_OBJECT_0 and not self._stop.is_set():
                    try:
                        callback()
                    except Exception:  # pylint: disable=broad-except
                        logger.exception("Lỗi khi xử lý yêu cầu hiện cửa sổ")

        self._thread = threading.Thread(target=loop, name="ActivationSignal", daemon=True)
        self._thread.start()

    def close(self) -> None:
        """Dừng lắng nghe và giải phóng handle."""
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        handle, self._handle = self._handle, None
        if handle:
            self._kernel32.CloseHandle(handle)

    @staticmethod
    def notify(name: str) -> bool:
        """Gửi yêu cầu hiện cửa sổ tới phiên đang chạy. Trả True nếu gửi được."""
        if sys.platform != "win32":
            return False
        try:
            kernel32 = _kernel32()
            handle = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, name)
            if not handle:
                return False
            try:
                # Cho phép phiên đang chạy đưa cửa sổ của nó lên trước (Windows mặc định chặn)
                try:
                    ctypes.WinDLL("user32").AllowSetForegroundWindow(ASFW_ANY)
                except OSError:
                    pass
                return bool(kernel32.SetEvent(handle))
            finally:
                kernel32.CloseHandle(handle)
        except OSError:
            return False


def run_app():
    """
    Đặt phần khởi tạo và vòng lặp chính của ứng dụng tại đây.
    Ví dụ: root.mainloop() hoặc app.exec().
    """
    print("Ứng dụng đang chạy.")
    input("Nhấn Enter để thoát...")


def main() -> int:
    """
    Ví dụ chạy thử
    """
    # Giữ tên này cố định giữa các lần mở ứng dụng.
    mutex_name = r"Local\Quan.SingleInstance.Demo"

    try:
        with single_instance(mutex_name):
            run_app()

    except AlreadyRunningError as exc:
        print(exc)
        return 0

    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
