"""
Quản lý đường dẫn của ứng dụng — KHÔNG phụ thuộc thư mục làm việc hiện tại (CWD).

Trước đây mọi đường dẫn đều tính từ CWD nên chương trình chỉ chạy đúng khi được mở từ
thư mục gốc dự án. Tệp này gom việc xác định thư mục về một chỗ:

- bundle_dir()   : tài nguyên CHỈ ĐỌC đi kèm chương trình (assets, data mặc định).
                     + chạy mã nguồn : thư mục gốc dự án
                     + PyInstaller   : sys._MEIPASS (thư mục giải nén tạm / _internal)
- app_dir()      : thư mục cài đặt (cạnh tệp .exe khi đóng gói, thư mục gốc dự án khi chạy mã nguồn).
- user_data_dir(): %APPDATA%/<APP_FOLDER_DATA> — nơi luôn ghi được, dùng cho trạng thái theo máy.

Quy ước dùng:
- Đọc tài nguyên (ảnh, gif...)        -> find_resource() / utils.resource.resource_path()
- Đọc tệp dữ liệu/cấu hình trong data -> data_path("backup/scheduler.json")
- Ghi tệp dữ liệu/cấu hình            -> data_path("backup/scheduler.json", for_write=True)

NGUYÊN TẮC BẢO MẬT: mọi thứ chương trình GHI ra (thông số kết nối CSDL, cấu hình email, lịch tác vụ,
cấu hình backup...) là dữ liệu riêng của từng máy và có thể chứa thông tin nhạy cảm, nên luôn nằm ở
%APPDATA%/<APP_FOLDER_DATA>/data — KHÔNG nằm trong thư mục dự án hay thư mục cài đặt. Nhờ vậy:
- `git add .` không thể vô tình đưa chúng lên kho mã;
- đóng gói exe (kể cả khi đưa cả thư mục `data` của dự án vào bản đóng gói) không mang cấu hình của máy lập trình
  sang máy người dùng;
- cập nhật/cài lại phần mềm không làm mất cấu hình.
Thư mục `data` của dự án chỉ còn chứa các giá trị MẶC ĐỊNH đi kèm chương trình (chỉ đọc).
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Iterator, Optional, Union

from utils.constants import APP_FOLDER_DATA

PathLike = Union[str, os.PathLike]


def is_frozen() -> bool:
    """True khi đang chạy từ bản đóng gói (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


@lru_cache(maxsize=1)
def source_root() -> Path:
    """Thư mục `src` chứa mã nguồn (khi đóng gói: thư mục chứa các module đã giải nén)."""
    return Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def bundle_dir() -> Path:
    """Thư mục chứa tài nguyên chỉ đọc đi kèm chương trình."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return source_root().parent


@lru_cache(maxsize=1)
def app_dir() -> Path:
    """Thư mục cài đặt: cạnh tệp exe khi đóng gói, thư mục gốc dự án khi chạy mã nguồn."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return source_root().parent


@lru_cache(maxsize=1)
def user_data_dir() -> Path:
    """
    Thư mục dữ liệu theo người dùng Windows: %APPDATA%/<APP_FOLDER_DATA>.
    Luôn ghi được, không nằm trong thư mục cài đặt nên không mất khi cập nhật phần mềm.
    """
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = Path(base) / APP_FOLDER_DATA
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        # Không tạo được ở đây thì nơi ghi tệp sẽ tự báo lỗi và xử lý; không làm sập lúc khởi động.
        pass
    return path


def _normalize(relative: PathLike) -> Path:
    """Chấp nhận cả `assets\\images\\a.png` lẫn `assets/images/a.png`."""
    return Path(str(relative).replace("\\", "/"))


def _search_bases() -> Iterator[Path]:
    """Thứ tự tìm tài nguyên: gói đi kèm -> thư mục cài đặt -> CWD (tương thích cách chạy cũ)."""
    seen = set()
    for base in (bundle_dir(), app_dir(), Path.cwd()):
        key = os.path.normcase(str(base))
        if key not in seen:
            seen.add(key)
            yield base


def find_resource(relative: Optional[PathLike]) -> Optional[Path]:
    """
    Tìm tệp tài nguyên theo đường dẫn tương đối. Trả về Path tuyệt đối nếu tồn tại, ngược lại None.
    Đường dẫn tuyệt đối được giữ nguyên (chỉ kiểm tra tồn tại).
    """
    if relative is None or str(relative) == "":
        return None
    rel = _normalize(relative)
    if rel.is_absolute():
        return rel if rel.exists() else None
    for base in _search_bases():
        candidate = base / rel
        if candidate.exists():
            return candidate
    return None


def app_file(relative: PathLike) -> Path:
    """Đường dẫn tới tệp nằm trong thư mục cài đặt (ví dụ Updater.exe, tệp cấu hình cũ)."""
    return app_dir() / _normalize(relative)


def writable_data_dir() -> Path:
    """
    Thư mục `data` có thể GHI: %APPDATA%/<APP_FOLDER_DATA>/data (riêng từng tài khoản Windows).

    Luôn nằm NGOÀI thư mục dự án/thư mục cài đặt (xem "NGUYÊN TẮC BẢO MẬT" ở đầu tệp). Vị trí này
    cũng khớp với cách mã hóa mật khẩu bằng Windows DPAPI: chỉ đúng tài khoản Windows đó mới
    giải mã được.
    """
    path = user_data_dir() / "data"
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass    # Nơi ghi tệp sẽ tự báo lỗi rõ ràng; không làm sập lúc khởi động
    return path


def shipped_data_path(relative: PathLike) -> Optional[Path]:
    """
    Bản ĐI KÈM chương trình của một tệp trong thư mục `data` (None nếu không có).

    Tìm ở `<thư mục cài đặt>/data` trước (tệp do người cài đặt đặt cạnh exe, hoặc tệp do bản cũ
    của phần mềm từng ghi ở đó), rồi tới gói tài nguyên chỉ đọc. Đây là các giá trị mặc định dùng
    chung cho mọi máy -> KHÔNG được chứa mật khẩu.
    """
    rel = _normalize(relative)
    seen = set()
    for base in (app_dir(), bundle_dir()):
        key = os.path.normcase(str(base))
        if key in seen:
            continue
        seen.add(key)
        candidate = base / "data" / rel
        if candidate.exists():
            return candidate
    return None


def data_path(relative: PathLike, *, for_write: bool = False) -> Path:
    """
    Đường dẫn tới tệp trong thư mục `data`.

    - for_write=True : luôn trả về vị trí ghi được trong %APPDATA% (đã tạo sẵn thư mục cha).
    - for_write=False: trả về bản người dùng đã lưu nếu có; nếu chưa có thì trả bản mặc định
      đi kèm chương trình; nếu cũng không có thì trả vị trí ghi (tệp chưa tồn tại).
    """
    rel = _normalize(relative)
    writable = writable_data_dir() / rel
    if for_write:
        writable.parent.mkdir(parents=True, exist_ok=True)
        return writable
    if writable.exists():
        return writable
    return shipped_data_path(rel) or writable
