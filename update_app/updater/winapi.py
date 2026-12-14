"""Các hàm Windows dùng qua ctypes: khóa liên tiến trình, chờ tiến trình thoát, chạy ẩn."""
from __future__ import annotations

import ctypes
import os
import subprocess
import time
from contextlib import contextmanager
from typing import Iterator, Sequence

from updater.errors import BusyError

ERROR_ALREADY_EXISTS = 183
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x102

# Cờ tạo tiến trình: không cửa sổ console, tách khỏi tiến trình cha
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def _kernel32():
    """Nạp kernel32.dll và khai báo kiểu tham số/kết quả cho các hàm dùng tới."""
    from ctypes import wintypes  # pylint: disable=import-outside-toplevel
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k32.WaitForSingleObject.restype = wintypes.DWORD
    k32.ReleaseMutex.argtypes = (wintypes.HANDLE,)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return k32


@contextmanager
def updater_lock(app_name: str, wait_seconds: float = 0) -> Iterator[None]:
    """
    Chỉ cho một trình cập nhật chạy mỗi lúc (trong phiên đăng nhập Windows hiện tại).
    Hết `wait_seconds` mà chưa có khóa thì ném BusyError.
    """
    if os.name != "nt":
        yield
        return
    k32 = _kernel32()
    handle = k32.CreateMutexW(None, False, f"Local\\{app_name}.Updater")
    if not handle:
        raise OSError(ctypes.get_last_error(), "CreateMutexW thất bại")
    try:
        result = k32.WaitForSingleObject(handle, int(max(wait_seconds, 0) * 1000))
        # WAIT_ABANDONED (0x80): trình cập nhật trước bị tắt ngang -> vẫn nhận được khóa
        if result not in (WAIT_OBJECT_0, 0x80):
            raise BusyError("Một trình cập nhật khác đang chạy")
        try:
            yield
        finally:
            k32.ReleaseMutex(handle)
    finally:
        k32.CloseHandle(handle)


def wait_for_exit(pid: int, timeout: float) -> bool:
    """Chờ tiến trình `pid` thoát. True nếu đã thoát (hoặc không còn tồn tại)."""
    if pid <= 0:
        return True
    if os.name != "nt":
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
            time.sleep(0.2)
        return False
    k32 = _kernel32()
    handle = k32.OpenProcess(SYNCHRONIZE, False, pid)
    if not handle:
        return True     # Không mở được: tiến trình đã thoát (hoặc không phải của mình)
    try:
        return k32.WaitForSingleObject(handle, int(timeout * 1000)) == WAIT_OBJECT_0
    finally:
        k32.CloseHandle(handle)


def spawn_detached(command: Sequence[str], cwd: str | None = None) -> subprocess.Popen:
    """Mở chương trình tách rời khỏi trình cập nhật (trình cập nhật thoát thì nó vẫn chạy)."""
    kwargs = {"cwd": cwd, "close_fds": True,
              "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name != "nt":
        return subprocess.Popen(list(command), start_new_session=True, **kwargs)  # pylint: disable=consider-using-with
    base = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        return subprocess.Popen(list(command), creationflags=base | CREATE_BREAKAWAY_FROM_JOB,  # pylint: disable=consider-using-with
                                **kwargs)
    except OSError:
        # Job object không cho tách ra -> chạy không tách (vẫn hoạt động bình thường)
        return subprocess.Popen(list(command), creationflags=base, **kwargs)  # pylint: disable=consider-using-with
