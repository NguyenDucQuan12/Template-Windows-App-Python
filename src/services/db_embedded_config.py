r"""
Cấu hình kết nối CSDL NHÚNG SẴN VÀO EXE - máy client không phải làm gì.

Hai cách cấp thông số kết nối cho máy người dùng (chọn lúc đóng gói, không cần chạy gì trên client):

  Tùy chọn 1 - HỎI NGƯỜI DÙNG (mặc định, khi KHÔNG có cấu hình nhúng):
      Lần chạy đầu tiên phần mềm mở hộp thoại "Cấu hình kết nối cơ sở dữ liệu"; thông số được
      lưu vào %APPDATA%\DucQuan\data\database.json, mật khẩu mã hóa DPAPI theo tài khoản Windows.

  Tùy chọn 2 - NHÚNG SẴN (tệp này): trên MÁY LẬP TRÌNH, trước khi đóng gói exe, chạy:

      cd src
      python -m services.db_embedded_config --create ..\data\db_provision.json --lock
  hoặc (không khóa, người dùng vẫn tự cấu hình đè được):
      python -m services.db_embedded_config --create ..\data\db_provision.json

  Lệnh sinh ra tệp src/core/_embedded_db.py (ĐÃ nằm trong .gitignore) chứa thông số kết nối
  ĐÃ MÃ HÓA cùng khóa giải mã. PyInstaller tự đóng gói tệp này vào exe -> người dùng chỉ tải exe
  về là chạy, phần mềm tự kết nối, không hỏi gì.
      --lock : bỏ qua cấu hình người dùng tự nhập (%APPDATA%) và biến DB_*, ẩn liên kết
               "⚙ Cấu hình kết nối CSDL" ở màn hình đăng nhập.
      Không có --lock: người dùng vẫn có thể tự nhập cấu hình khác để ghi đè.
  Các lệnh khác:  --show (xem, che mật khẩu)   --remove (xóa -> quay về tùy chọn 1)
  Đổi mật khẩu SQL: chạy lại --create rồi đóng gói và phát hành exe mới (qua chức năng cập nhật).

Tệp nguồn data/db_provision.json (đã nằm trong .gitignore):
    { "server": "MAYCHU\\SQL2022", "database": "DucQuanApp", "auth_mode": "sql",
      "username": "app_runtime" }
KHÔNG ghi trường "password" vào tệp này: mật khẩu sẽ nằm dạng thường trong thư mục dự án, và trong cả
exe nếu thư mục data được đưa vào bản đóng gói. Thiếu "password" thì lệnh hỏi mật khẩu (không hiện khi gõ) hoặc
lấy từ biến môi trường DB_PROVISION_PASSWORD.

GIỚI HẠN - ĐỌC KỸ
-----------------
Khóa giải mã buộc phải nằm trong exe (vì client không làm gì cả), nên đây là LÀM RỐI chứ không
phải bí mật tuyệt đối: người dùng bình thường, công cụ tìm chuỗi trong exe, kho git đều KHÔNG thấy
mật khẩu; nhưng người có kỹ năng dịch ngược exe Python vẫn lấy được. Do đó BẮT BUỘC:
  1. Tài khoản SQL nhúng vào exe phải có QUYỀN TỐI THIỂU (chỉ EXECUTE các thủ tục cần dùng),
     không bao giờ là sa/db_owner; có thể giới hạn IP được phép kết nối bằng tường lửa.
  2. Máy thuộc domain: dùng "auth_mode": "windows" - không có mật khẩu nào trong exe.
  3. Cần bí mật tuyệt đối: phải có máy chủ API đứng giữa (exe không bao giờ cầm chuỗi kết nối).

Thuật toán (chỉ dùng thư viện chuẩn): khóa ngẫu nhiên 32 byte -> tách 2 khóa con bằng HMAC;
mã hóa bằng dòng khóa HMAC-SHA256(khóa, nonce || bộ đếm) XOR dữ liệu; chống sửa đổi bằng
HMAC-SHA256 (encrypt-then-MAC).
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

# Chạy trực tiếp bằng "python services/db_embedded_config.py" cũng tìm được các gói trong src
SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Tệp module được sinh ra (nằm trong .gitignore)
EMBEDDED_FILE = SRC_DIR / "core" / "_embedded_db.py"
LOCK_FIELD = "locked"
PROVISION_PASSWORD_VARIABLE = "DB_PROVISION_PASSWORD"
_FORMAT_VERSION = b"v1"
_NONCE_SIZE = 16
_MAC_SIZE = 32

ALLOWED_FIELDS = (
    "server", "database", "auth_mode", "username", "password", "driver",
    "trust_server_certificate", "connect_timeout", "query_timeout",
    "max_concurrent_connections", "acquire_timeout", "application_name",
)


class EmbeddedConfigError(ValueError):
    """Cấu hình nhúng bị hỏng/bị sửa hoặc tệp nguồn không hợp lệ."""


# ---------------------------------------------------------------------------
# Mã hóa / giải mã
# ---------------------------------------------------------------------------

def _subkeys(key: bytes):
    """Tách khóa gốc thành khóa mã hóa và khóa xác thực (không dùng chung một khóa cho hai việc)."""
    encryption = hmac.new(key, b"DucQuan.EmbeddedDb.encrypt", hashlib.sha256).digest()
    authentication = hmac.new(key, b"DucQuan.EmbeddedDb.mac", hashlib.sha256).digest()
    return encryption, authentication


def _keystream_xor(key: bytes, nonce: bytes, data: bytes) -> bytes:
    """XOR dữ liệu với dòng khóa HMAC-SHA256(key, nonce || bộ đếm); gọi lại lần nữa là giải mã."""
    output = bytearray()
    for counter, start in enumerate(range(0, len(data), 32)):
        block = hmac.new(key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        chunk = data[start:start + 32]
        output.extend(byte ^ pad for byte, pad in zip(chunk, block))
    return bytes(output)


def seal(values: Dict[str, Any], key: bytes) -> str:
    """Mã hóa dict thông số thành chuỗi base64 (nonce || bản mã || mã xác thực)."""
    encryption, authentication = _subkeys(key)
    nonce = secrets.token_bytes(_NONCE_SIZE)
    ciphertext = _keystream_xor(encryption, nonce, json.dumps(values).encode("utf-8"))
    tag = hmac.new(authentication, _FORMAT_VERSION + nonce + ciphertext, hashlib.sha256).digest()
    return base64.b64encode(nonce + ciphertext + tag).decode("ascii")


def unseal(blob: str, key: bytes) -> Dict[str, Any]:
    """Giải mã chuỗi do seal() tạo. Bị sửa đổi hoặc sai khóa -> EmbeddedConfigError."""
    try:
        raw = base64.b64decode(blob.encode("ascii"), validate=True)
    except (ValueError, AttributeError) as exc:
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng") from exc
    if len(raw) < _NONCE_SIZE + _MAC_SIZE:
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng")
    nonce, ciphertext, tag = raw[:_NONCE_SIZE], raw[_NONCE_SIZE:-_MAC_SIZE], raw[-_MAC_SIZE:]
    encryption, authentication = _subkeys(key)
    expected = hmac.new(authentication, _FORMAT_VERSION + nonce + ciphertext, hashlib.sha256).digest()
    # So sánh thời gian hằng để không lộ thông tin qua thời gian phản hồi
    if not hmac.compare_digest(tag, expected):
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị sửa đổi hoặc hỏng")
    try:
        values = json.loads(_keystream_xor(encryption, nonce, ciphertext).decode("utf-8"))
    except ValueError as exc:
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng") from exc
    if not isinstance(values, dict):
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng")
    return values


# ---------------------------------------------------------------------------
# Đọc cấu hình nhúng lúc phần mềm chạy
# ---------------------------------------------------------------------------

def _embedded_module():
    """
    Module core/_embedded_db.py nếu có (tùy chọn 2), ngược lại None (tùy chọn 1).
    Phải viết lệnh import trực tiếp như dưới đây (không dùng importlib với chuỗi) để PyInstaller
    nhìn thấy và đóng gói module này vào exe.
    """
    try:
        from core import _embedded_db  # pylint: disable=import-outside-toplevel,no-name-in-module
    except ImportError:
        return None
    return _embedded_db


def load_embedded_config() -> Dict[str, Any]:
    """
    Thông số kết nối nhúng trong chương trình (mật khẩu ở dạng thường, chỉ giữ trong bộ nhớ),
    kèm khóa "locked". Không có cấu hình nhúng (tùy chọn 1) -> {}.
    """
    module = _embedded_module()
    if module is None:
        return {}
    try:
        values = unseal(module.BLOB, bytes.fromhex(module.KEY))
    except (AttributeError, ValueError) as exc:
        if isinstance(exc, EmbeddedConfigError):
            raise
        raise EmbeddedConfigError("Cấu hình nhúng trong chương trình bị hỏng") from exc
    values[LOCK_FIELD] = bool(getattr(module, "LOCKED", False))
    return values


def is_embedded_config_locked() -> bool:
    """Cấu hình nhúng có bật --lock không (không cần giải mã)."""
    module = _embedded_module()
    return bool(getattr(module, "LOCKED", False)) if module is not None else False


# ---------------------------------------------------------------------------
# Tạo / xóa tệp nhúng (chạy trên máy lập trình trước khi đóng gói)
# ---------------------------------------------------------------------------

_TEMPLATE = '''"""
TỆP SINH TỰ ĐỘNG bởi: python -m services.db_embedded_config --create ...   ({created})
Chứa thông số kết nối CSDL đã mã hóa để nhúng vào exe (tùy chọn 2). KHÔNG sửa tay.
KHÔNG đưa lên git (đã có trong .gitignore). Xóa: python -m services.db_embedded_config --remove
"""
KEY = "{key}"
BLOB = "{blob}"
LOCKED = {locked}
'''


def create_embedded_config(values: Dict[str, Any], *, locked: bool = False,
                           target: Optional[Path] = None) -> Path:
    """Mã hóa thông số ĐÃ KIỂM TRA bằng một khóa ngẫu nhiên mới rồi ghi module nhúng."""
    target = Path(target) if target else EMBEDDED_FILE
    payload = {name: values[name] for name in ALLOWED_FIELDS if values.get(name) is not None}
    if payload.get("auth_mode") == "windows":
        payload.pop("username", None)
        payload.pop("password", None)
    key = secrets.token_bytes(32)
    text = _TEMPLATE.format(created=datetime.now().strftime("%Y-%m-%d %H:%M"),
                            key=key.hex(), blob=seal(payload, key), locked=bool(locked))
    target.write_text(text, encoding="utf-8", newline="\r\n")
    return target


def read_source_file(source: Path, environ: Optional[Dict[str, str]] = None,
                     ask_password: bool = True) -> Dict[str, Any]:
    """Đọc + kiểm tra tệp nguồn; mật khẩu thiếu thì lấy từ DB_PROVISION_PASSWORD hoặc hỏi."""
    from services.db_config import DatabaseConfigError, settings_from_mapping  # pylint: disable=import-outside-toplevel

    environ = os.environ if environ is None else environ
    try:
        with open(source, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except (OSError, ValueError) as exc:
        raise EmbeddedConfigError(f"Không đọc được tệp nguồn {source}: {exc}") from exc
    if not isinstance(raw, dict):
        raise EmbeddedConfigError(f"Tệp nguồn {source} phải chứa một JSON object")
    values = {name: raw[name] for name in ALLOWED_FIELDS if raw.get(name) is not None}
    if str(values.get("auth_mode", "sql")).lower() == "sql" and not values.get("password"):
        values["password"] = environ.get(PROVISION_PASSWORD_VARIABLE) or (
            getpass.getpass("Mật khẩu tài khoản SQL (không hiện khi gõ): ") if ask_password else "")
    try:
        settings = settings_from_mapping(values)
    except DatabaseConfigError as exc:
        raise EmbeddedConfigError(f"Tệp nguồn chưa hợp lệ: {exc}") from exc
    return {name: getattr(settings, name) for name in ALLOWED_FIELDS}


def _main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m services.db_embedded_config",
        description="Nhúng cấu hình kết nối CSDL đã mã hóa vào exe (chạy trước khi đóng gói)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--create", metavar="TEP_NGUON", help="tệp JSON chứa thông số kết nối")
    group.add_argument("--show", action="store_true", help="xem cấu hình đang nhúng (che mật khẩu)")
    group.add_argument("--remove", action="store_true", help="xóa cấu hình nhúng (quay về tùy chọn 1)")
    parser.add_argument("--lock", action="store_true",
                        help="không cho người dùng tự cấu hình đè, ẩn liên kết cấu hình ở màn hình đăng nhập")
    args = parser.parse_args(list(argv))

    if args.remove:
        if EMBEDDED_FILE.exists():
            EMBEDDED_FILE.unlink()
            print(f"Đã xóa {EMBEDDED_FILE}. Bản exe đóng gói sau này sẽ hỏi người dùng (tùy chọn 1).")
        else:
            print("Chưa có cấu hình nhúng.")
        return 0

    if args.show:
        try:
            values = load_embedded_config()
        except EmbeddedConfigError as exc:
            print(f"LỖI: {exc}")
            return 1
        if not values:
            print("Chưa có cấu hình nhúng (phần mềm sẽ hỏi người dùng - tùy chọn 1).")
            return 0
        if values.get("password"):
            values["password"] = "********"
        print(json.dumps(values, ensure_ascii=False, indent=2))
        return 0

    try:
        values = read_source_file(Path(args.create))
    except EmbeddedConfigError as exc:
        print(f"LỖI: {exc}")
        return 1
    path = create_embedded_config(values, locked=args.lock)
    print(f"Đã tạo {path} (đã mã hóa, nằm trong .gitignore).")
    print("Bước tiếp theo: đóng gói exe như bình thường; người dùng chỉ cần tải exe về là dùng.")
    # Tệp nguồn còn ghi mật khẩu dạng thường (nằm trong thư mục dự án, dễ bị chép hoặc đóng gói theo) -> nhắc xóa
    try:
        source_has_password = bool(json.loads(Path(args.create).read_text(encoding="utf-8-sig")).get("password"))
    except (OSError, ValueError, AttributeError):
        source_has_password = False
    if source_has_password:
        print(f"CẢNH BÁO: {args.create} đang ghi mật khẩu dạng thường. Hãy XÓA trường \"password\" trước khi "
              "đóng gói (tệp trong thư mục data có thể bị đóng gói theo exe); lần sau lệnh sẽ hỏi mật khẩu.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    raise SystemExit(_main(sys.argv[1:]))
