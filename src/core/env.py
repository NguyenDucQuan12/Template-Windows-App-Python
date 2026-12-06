"""
Nạp biến môi trường từ tệp .env và đọc các giá trị bí mật (mật khẩu, khóa).

Vì sao cần mô-đun này
---------------------
Việc nạp biến môi trường từ tệp .env được gom về một hàm gọi được nhiều lần (chỉ nạp thật sự ở lần đầu), và mọi nơi cần đọc biến đều đi qua
`env_text()` / `env_secret()`.

Thứ tự ưu tiên (nguồn trên thắng nguồn dưới):
  1. Biến môi trường thật của Windows / của tiến trình.
  2. Tệp `.env` cạnh chương trình (thư mục gốc dự án khi lập trình, cạnh tệp .exe khi đóng gói).
  3. Tệp `%APPDATA%/<APP_FOLDER_DATA>/.env` (riêng từng tài khoản Windows trên máy người dùng).

Tệp .env KHÔNG được đưa lên git (đã có trong .gitignore) và KHÔNG được đóng gói vào exe.
Xem mẫu các biến ở tệp `.env.example` trong thư mục gốc dự án.

Giá trị bí mật có thể viết ở dạng đã mã hóa bằng Windows DPAPI ("dpapi:....") để không nằm dạng
thường trên đĩa. Tạo chuỗi mã hóa:

    cd src
    python -m utils.secret_box          (nhập mật khẩu, nhận về chuỗi dpapi:... để dán vào .env)

Chuỗi mã hóa chỉ dùng được với đúng tài khoản Windows trên đúng máy đã tạo ra nó.
"""
from __future__ import annotations

import logging
import os
import threading
from typing import List, Optional

from core.paths import app_dir, user_data_dir
from utils.secret_box import ENV_SECRET_PURPOSE, is_protected, unprotect_text

logger = logging.getLogger(__name__)

ENV_FILE_NAME = ".env"

_lock = threading.Lock()
_loaded = False
_loaded_files: List[str] = []


def env_file_candidates() -> List[str]:
    """Các vị trí tệp .env được hỗ trợ, theo thứ tự ưu tiên."""
    candidates = []
    seen = set()
    for folder in (app_dir(), user_data_dir()):
        path = os.path.join(str(folder), ENV_FILE_NAME)
        key = os.path.normcase(path)
        if key not in seen:
            seen.add(key)
            candidates.append(path)
    return candidates

def load_env_files(force: bool = False) -> List[str]:
    """
    Nạp các tệp .env vào os.environ (không ghi đè biến đã có). Gọi được nhiều lần, từ mọi luồng;
    chỉ đọc tệp ở lần đầu (hoặc khi force=True). Trả về danh sách tệp đã nạp.
    """
    global _loaded  # pylint: disable=global-statement
    with _lock:
        if _loaded and not force:
            return list(_loaded_files)
        _loaded = True
        _loaded_files.clear()
        try:
            from dotenv import load_dotenv  # pylint: disable=import-outside-toplevel
        except ImportError:
            logger.warning("Chưa cài python-dotenv: bỏ qua tệp .env (chỉ dùng biến môi trường)")
            return []
        for path in env_file_candidates():
            if not os.path.isfile(path):
                continue
            try:
                # utf-8-sig: Notepad hay lưu tệp kèm BOM, nếu không bỏ BOM thì biến đầu tiên bị sai tên
                load_dotenv(path, override=False, encoding="utf-8-sig")
                _loaded_files.append(path)
            except (OSError, UnicodeDecodeError) as exc:
                logger.error("Không đọc được tệp %s: %s", path, exc)
        return list(_loaded_files)

def env_text(name: str, default: Optional[str] = None) -> Optional[str]:
    """
    Giá trị chuỗi của biến môi trường không được set thì gán default. Trả về None nếu biến không tồn tại và default=None.
    Tự động nạp các tệp .env (nếu chưa nạp).
    """
    load_env_files()
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()

def decode_secret(value: Optional[str], name: str = "") -> Optional[str]:
    """
    Giải mã một giá trị bí mật nếu nó ở dạng "dpapi:..."; giá trị thường được trả lại nguyên vẹn.
    Không giải mã được (tệp .env chép từ máy/tài khoản Windows khác) -> None và ghi cảnh báo.
    """
    if value is None or not is_protected(value):
        return value
    plain = unprotect_text(value, ENV_SECRET_PURPOSE)
    if not plain:
        logger.warning("Không giải mã được giá trị bí mật %s (được mã hóa trên máy hoặc tài khoản "
                       "Windows khác). Hãy tạo lại bằng: python -m utils.secret_box", name)
        return None
    return plain

def env_secret(name: str, default: Optional[str] = None) -> Optional[str]:
    """
    Như env_text() nhưng chấp nhận giá trị đã mã hóa bằng DPAPI ("dpapi:...").
    Không giải mã được (tệp .env chép từ máy/tài khoản Windows khác) -> None và ghi cảnh báo.
    """
    value = decode_secret(env_text(name), name)
    return default if value is None else value

def env_flag(name: str, default: bool = False) -> bool:
    """Biến môi trường dạng bật/tắt: 1/true/yes/on là bật, 0/false/no/off là tắt."""
    value = env_text(name)
    if value is None:
        return default
    text = value.lower()
    if text in ("1", "true", "yes", "y", "on"):
        return True
    if text in ("0", "false", "no", "n", "off"):
        return False
    logger.warning("Giá trị của %s không hợp lệ (%r); dùng mặc định %s", name, value, default)
    return default
