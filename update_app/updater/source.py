"""
Đọc tệp từ nơi phát hành. `server` trong cấu hình có thể là:
- URL http(s)://...  : bất kỳ máy chủ web tĩnh nào (IIS, nginx, `python -m http.server`...)
- Đường dẫn thư mục  : thư mục chia sẻ trong mạng nội bộ (\\\\fileserver\\releases) hoặc ổ đĩa.

Cấu trúc nơi phát hành (do tools/publish.py tạo):
    <server>/<app_name>/latest.json
    <server>/<app_name>/latest.json.sig
    <server>/<app_name>/packages/<app_name>-<version>.zip
"""
from __future__ import annotations

import os
import shutil
import ssl
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator, Optional

from updater import __version__
from updater.errors import UpdateError

CONNECT_TIMEOUT = 15
MAX_SMALL_FILE = 1024 * 1024   # latest.json / .sig không thể lớn hơn 1 MB


def _is_http(base: str) -> bool:
    """True nếu `base` là URL http(s), False nếu là đường dẫn thư mục."""
    return base.lower().startswith(("http://", "https://"))


def join(base: str, *parts: str) -> str:
    """Ghép đường dẫn tương đối (dạng a/b/c) vào `base` theo đúng kiểu của nó."""
    if _is_http(base):
        tail = "/".join(urllib.parse.quote(part.strip("/"), safe="/") for part in parts)
        return base.rstrip("/") + "/" + tail
    return str(Path(base, *[p.replace("/", os.sep) for p in parts]))


@contextmanager
def open_stream(location: str) -> Iterator[tuple[BinaryIO, Optional[int]]]:
    """Mở luồng đọc nhị phân + kích thước (None nếu máy chủ không báo)."""
    if _is_http(location):
        request = urllib.request.Request(location, headers={
            "User-Agent": f"AppUpdater/{__version__}",
            "Cache-Control": "no-cache",
        })
        try:
            context = ssl.create_default_context()   # Dùng kho chứng chỉ của Windows
            with urllib.request.urlopen(request, timeout=CONNECT_TIMEOUT, context=context) as response:
                length = response.headers.get("Content-Length")
                yield response, int(length) if length and length.isdigit() else None
        except urllib.error.HTTPError as exc:
            raise UpdateError(f"Máy chủ trả lỗi HTTP {exc.code} cho {location}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise UpdateError(f"Không kết nối được {location}: {exc}") from exc
    else:
        try:
            with open(location, "rb") as stream:
                yield stream, os.fstat(stream.fileno()).st_size
        except OSError as exc:
            raise UpdateError(f"Không đọc được {location}: {exc}") from exc


def read_small(location: str) -> bytes:
    """Đọc trọn một tệp nhỏ (bản kê khai, chữ ký)."""
    with open_stream(location) as (stream, _size):
        data = stream.read(MAX_SMALL_FILE + 1)
    if len(data) > MAX_SMALL_FILE:
        raise UpdateError(f"Tệp quá lớn: {location}")
    return data


def copy_to(stream: BinaryIO, target: BinaryIO, on_chunk=None, chunk: int = 256 * 1024) -> None:
    """Chép luồng sang tệp, gọi `on_chunk(block)` cho từng khối (để băm/kiểm kích thước)."""
    if on_chunk is None:
        shutil.copyfileobj(stream, target, chunk)
        return
    while True:
        block = stream.read(chunk)
        if not block:
            break
        on_chunk(block)
        target.write(block)
