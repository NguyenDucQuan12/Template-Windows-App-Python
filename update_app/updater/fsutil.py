"""Thao tác tệp an toàn: ghi nguyên tử, đọc JSON, xóa có thử lại, đường dẫn tương đối an toàn."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path, PurePosixPath
from typing import Any, Callable, TypeVar

from updater.config import WORK_DIR_NAME
from updater.errors import VerificationError

T = TypeVar("T")


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Ghi ra tệp tạm rồi đổi tên: người đọc chỉ thấy bản cũ hoặc bản mới hoàn chỉnh."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def write_json_atomic(path: Path, value: Any) -> None:
    """Ghi JSON (UTF-8, thụt lề) theo cách nguyên tử - xem write_bytes_atomic."""
    write_bytes_atomic(path, json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8"))


def read_json(path: Path, default: Any = None) -> Any:
    """Đọc JSON; tệp không có hoặc hỏng thì trả `default`."""
    try:
        with open(path, encoding="utf-8-sig") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return default


def retry(action: Callable[[], T], *, attempts: int = 10, delay: float = 0.5) -> T:
    """
    Thử lại khi gặp PermissionError/OSError: sau khi phần mềm thoát, Windows/phần mềm diệt virus
    có thể còn giữ tệp thêm một lúc.
    """
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except OSError:
            if attempt == attempts:
                raise
            time.sleep(delay)
    raise AssertionError("unreachable")


def remove_tree(path: Path) -> None:
    """Xóa thư mục, bỏ qua tệp không xóa được (ví dụ Updater.exe cũ còn đang chạy)."""
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


def safe_relative(name: str) -> PurePosixPath:
    """
    Kiểm tra tên tệp trong gói zip: chặn đường dẫn tuyệt đối, ổ đĩa, `..` (zip-slip)
    và việc ghi đè thư mục làm việc của trình cập nhật.
    """
    rel = PurePosixPath(name.replace("\\", "/"))
    if not name or not rel.parts or rel.is_absolute() or ":" in name or ".." in rel.parts:
        raise VerificationError(f"Đường dẫn không hợp lệ trong gói: {name!r}")
    if rel.parts[0].lower() == WORK_DIR_NAME:
        raise VerificationError(f"Gói không được ghi vào {WORK_DIR_NAME}: {name!r}")
    return rel


def set_hidden(path: Path) -> None:
    """Ẩn thư mục làm việc trong Explorer (chỉ để gọn mắt, lỗi thì bỏ qua)."""
    if os.name != "nt":
        return
    try:
        import ctypes  # pylint: disable=import-outside-toplevel
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x2)
    except (AttributeError, OSError):
        pass


def ensure_work_dir(path: Path) -> Path:
    """Tạo thư mục làm việc nếu chưa có (và ẩn nó đi lần đầu tạo). Trả lại chính `path`."""
    created = not path.exists()
    path.mkdir(parents=True, exist_ok=True)
    if created:
        set_hidden(path)
    return path


def file_sha256(path: Path, chunk: int = 1024 * 1024) -> str:
    """Mã băm SHA-256 (hex) của tệp, đọc từng khối 1 MB để không tốn bộ nhớ."""
    import hashlib  # pylint: disable=import-outside-toplevel
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while True:
            block = stream.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()
