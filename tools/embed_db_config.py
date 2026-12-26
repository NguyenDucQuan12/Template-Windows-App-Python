"""
Nhúng CẤU HÌNH KẾT NỐI CƠ SỞ DỮ LIỆU (máy chủ SQL Server, tên CSDL, tài khoản và mật khẩu) vào exe để người
dùng cuối không phải nhập gì: SỬA KHỐI THÔNG SỐ bên dưới rồi CHẠY tệp này (nhấp đúp, hoặc nút Run của trình
soạn thảo) TRƯỚC khi đóng gói exe. Không phải gõ tham số dòng lệnh.

Với ACTION = "create", tệp này hỏi mật khẩu của tài khoản SQL (không hiện khi gõ), kiểm tra thông số giống
hệt lúc phần mềm khởi động, mã hóa rồi ghi src/core/_embedded_db.py (đã nằm trong .gitignore). Lần đóng gói
exe kế tiếp, PyInstaller tự đưa tệp đó vào exe: người dùng tải exe về là phần mềm tự kết nối.
Mật khẩu KHÔNG bao giờ được ghi vào tệp này, nên tệp này đưa lên git được.

GIỚI HẠN — ĐỌC KỸ: khóa giải mã buộc phải nằm trong exe, nên đây là LÀM RỐI chứ không phải bí mật tuyệt đối:
người biết dịch ngược exe Python vẫn lấy được. Vì vậy tài khoản SQL nhúng vào exe phải có QUYỀN TỐI THIỂU
(chỉ EXECUTE các thủ tục cần dùng; không bao giờ là sa hay db_owner). Máy thuộc domain thì nên đặt
AUTH_MODE = "windows": không có mật khẩu nào trong exe.

Tệp này là lớp vỏ "sửa thông số rồi chạy" của services/db_embedded_config.py.
Hướng dẫn đầy đủ: docs/HUONG_DAN_KHOA_BI_MAT.md.
"""
from __future__ import annotations

import getpass
import json
import os
from typing import Any, Callable, Dict, Mapping, Optional

from _runner import run

# ╔════════════════════════════════════════════════════════════════════════════════════════════════════╗
# ║  THÔNG SỐ — sửa ở đây rồi chạy tệp                                                                  ║
# ╚════════════════════════════════════════════════════════════════════════════════════════════════════╝

# Việc cần làm:
#   "create"  kiểm tra thông số, hỏi mật khẩu, mã hóa rồi ghi tệp nhúng (ghi đè tệp cũ)
#   "show"    xem cấu hình đang nhúng (mật khẩu được che)
#   "remove"  xóa tệp nhúng: bản exe đóng gói sau đó sẽ hỏi người dùng cấu hình kết nối ở lần chạy đầu
ACTION = "create"

# Máy chủ SQL Server: "TENMAY", "TENMAY\\TEN_INSTANCE", "192.168.1.10" hoặc "192.168.1.10,1433".
# Trong Python, mỗi dấu "\" phải viết thành "\\".
SERVER = ""

# Tên cơ sở dữ liệu.
DATABASE = "DucQuanApp"

# Cách đăng nhập:
#   "sql"      tài khoản SQL Server (USERNAME + mật khẩu được hỏi khi chạy)
#   "windows"  dùng tài khoản Windows của người đang mở phần mềm: không có mật khẩu nào trong exe
AUTH_MODE = "sql"

# Tài khoản SQL dành riêng cho phần mềm, chỉ có quyền tối thiểu. Bỏ qua khi AUTH_MODE = "windows".
USERNAME = ""

# True  = KHÓA: phần mềm bỏ qua cấu hình người dùng tự nhập (%APPDATA%) và biến DB_* trong .env, đồng thời ẩn
#         liên kết "⚙ Cấu hình kết nối CSDL" ở màn hình đăng nhập.
# False = người dùng vẫn tự nhập được một cấu hình khác để ghi đè.
LOCKED = True

# ────────────────────────────────────── Ít khi phải sửa ──────────────────────────────────────
# Để None thì phần mềm dùng giá trị mặc định của nó (xem services/db_config.py).
DRIVER = None                       # ví dụ "ODBC Driver 18 for SQL Server"
TRUST_SERVER_CERTIFICATE = None     # True = chấp nhận chứng chỉ tự ký của SQL Server
CONNECT_TIMEOUT = None              # giây chờ khi mở kết nối
QUERY_TIMEOUT = None                # giây chờ một câu truy vấn
MAX_CONCURRENT_CONNECTIONS = None   # số kết nối đồng thời tối đa của một phần mềm
ACQUIRE_TIMEOUT = None              # giây chờ tới lượt khi các kết nối đều đang bận
APPLICATION_NAME = None             # tên hiện trong sys.dm_exec_sessions của SQL Server

# ══════════════════════════════════ Hết phần thông số ══════════════════════════════════

ACTIONS = ("create", "show", "remove")
# Biến môi trường chứa mật khẩu khi chạy tự động, không có người gõ (giống services/db_embedded_config.py)
PASSWORD_VARIABLE = "DB_PROVISION_PASSWORD"


def settings_values() -> Dict[str, Any]:
    """Khối THÔNG SỐ dưới dạng dict theo tên trường của cấu hình CSDL (bỏ các mục để None/trống)."""
    values = {
        "server": SERVER, "database": DATABASE, "auth_mode": AUTH_MODE, "username": USERNAME,
        "driver": DRIVER, "trust_server_certificate": TRUST_SERVER_CERTIFICATE,
        "connect_timeout": CONNECT_TIMEOUT, "query_timeout": QUERY_TIMEOUT,
        "max_concurrent_connections": MAX_CONCURRENT_CONNECTIONS, "acquire_timeout": ACQUIRE_TIMEOUT,
        "application_name": APPLICATION_NAME,
    }
    return {name: value.strip() if isinstance(value, str) else value
            for name, value in values.items() if value is not None and value != ""}


def checked_values(values: Mapping[str, Any], *, environ: Optional[Mapping[str, str]] = None,
                   ask_password: Callable[[str], str] = getpass.getpass) -> Dict[str, Any]:
    """
    Thêm mật khẩu (biến môi trường DB_PROVISION_PASSWORD, không có thì hỏi) rồi kiểm tra bằng đúng bộ kiểm tra
    của phần mềm. Trả về dict đủ các trường được phép nhúng. Sai/thiếu -> dừng kèm lời giải thích.
    """
    from services.db_config import DatabaseConfigError, settings_from_mapping  # pylint: disable=import-outside-toplevel
    from services.db_embedded_config import ALLOWED_FIELDS  # pylint: disable=import-outside-toplevel

    environ = os.environ if environ is None else environ
    values = dict(values)
    for name, label in (("server", "SERVER"), ("database", "DATABASE")):
        if not values.get(name):
            raise SystemExit(f"Chưa điền {label} ở đầu tệp embed_db_config.py.")
    mode = str(values.get("auth_mode", "sql")).lower()
    if mode not in ("sql", "windows"):
        raise SystemExit(f"AUTH_MODE = {values.get('auth_mode')!r} không hợp lệ: chọn \"sql\" hoặc \"windows\".")
    if mode == "sql":
        if not values.get("username"):
            raise SystemExit("AUTH_MODE = \"sql\" thì phải điền USERNAME (tài khoản SQL dành riêng cho phần mềm).")
        values["password"] = environ.get(PASSWORD_VARIABLE) or ask_password(
            f"Mật khẩu của tài khoản SQL '{values['username']}' (không hiện khi gõ): ")
        if not values["password"]:
            raise SystemExit("Chưa nhập mật khẩu của tài khoản SQL.")
    try:
        settings = settings_from_mapping(values)
    except DatabaseConfigError as exc:
        raise SystemExit(f"Thông số chưa hợp lệ: {exc}") from exc
    return {name: getattr(settings, name) for name in ALLOWED_FIELDS}


def create() -> int:
    """Kiểm tra thông số, hỏi mật khẩu, ghi tệp nhúng."""
    from services import db_embedded_config  # pylint: disable=import-outside-toplevel

    values = checked_values(settings_values())
    path = db_embedded_config.create_embedded_config(values, locked=bool(LOCKED))
    shown = dict(values, password="********") if values.get("password") else dict(values)
    print(f"Đã tạo {path} (đã mã hóa, nằm trong .gitignore).")
    print(json.dumps({name: value for name, value in shown.items() if value is not None},
                     ensure_ascii=False, indent=2))
    print("ĐÃ KHÓA: người dùng không tự cấu hình đè được." if LOCKED
          else "Không khóa: người dùng vẫn tự nhập được cấu hình khác.")
    print("Bước tiếp theo: đóng gói exe như bình thường rồi phát hành. Khi phát hành, công cụ sẽ in một CẢNH BÁO "
          "nhắc rằng exe đang mang mật khẩu SQL đã làm rối: đó là điều mong đợi.")
    return 0


def show() -> int:
    """In cấu hình đang nhúng, che mật khẩu."""
    from services import db_embedded_config  # pylint: disable=import-outside-toplevel

    try:
        values = db_embedded_config.load_embedded_config()
    except db_embedded_config.EmbeddedConfigError as exc:
        raise SystemExit(f"LỖI: {exc}") from exc
    if not values:
        print("Chưa có cấu hình nhúng: bản exe đóng gói lúc này sẽ hỏi người dùng ở lần chạy đầu.")
        return 0
    if values.get("password"):
        values["password"] = "********"
    print(f"Tệp nhúng: {db_embedded_config.EMBEDDED_FILE}")
    print(json.dumps(values, ensure_ascii=False, indent=2))
    return 0


def remove() -> int:
    """Xóa tệp nhúng."""
    from services import db_embedded_config  # pylint: disable=import-outside-toplevel

    if db_embedded_config.EMBEDDED_FILE.exists():
        db_embedded_config.EMBEDDED_FILE.unlink()
        print(f"Đã xóa {db_embedded_config.EMBEDDED_FILE}. Bản exe đóng gói sau này sẽ hỏi người dùng cấu hình.")
    else:
        print("Chưa có cấu hình nhúng nào để xóa.")
    return 0


def main() -> int:
    """Làm theo ACTION ở đầu tệp."""
    if ACTION not in ACTIONS:
        raise SystemExit(f"ACTION = {ACTION!r} không hợp lệ. Chọn một trong: {', '.join(ACTIONS)}.")
    if ACTION == "show":
        return show()
    if ACTION == "remove":
        return remove()
    return create()


if __name__ == "__main__":
    run(main, __file__)
