"""
Cấu hình kết nối CSDL DÙNG CHUNG CHO CẢ MÁY - người dùng không phải nhập mật khẩu CSDL.

Bài toán
--------
Nhiều người dùng, không thể (hoặc không muốn) đưa mật khẩu tài khoản SQL cho từng người, nhưng phần
mềm vẫn phải tự kết nối được CSDL.

Cách làm
--------
Quản trị viên "cấp cấu hình" (provision) cho từng MÁY một lần, bằng quyền Administrator:

    DucQuanApp.exe --provision-db \\\\may-chu\\trien-khai\\db_provision.json --lock
    (chạy mã nguồn:  python src\\main.py --provision-db D:\\db_provision.json --lock)

Lệnh trên đọc tệp nguồn (dạng thường, chỉ quản trị viên giữ) rồi ghi ra
    %PROGRAMDATA%\\<APP_FOLDER_DATA>\\database.json      (ví dụ C:\\ProgramData\\DucQuan\\database.json)
trong đó:
  - mật khẩu được mã hóa bằng Windows DPAPI phạm vi MÁY (cờ CRYPTPROTECT_LOCAL_MACHINE): mọi tài
    khoản Windows trên máy này giải mã được -> ai đăng nhập Windows rồi mở phần mềm cũng tự kết nối
    được, không cần biết mật khẩu. Chép tệp sang máy KHÁC thì không giải mã được.
  - thư mục và tệp được đặt quyền: chỉ Administrators/SYSTEM được ghi, Users chỉ được đọc
    -> người dùng thường không sửa/xóa/thay được cấu hình.
  - "locked": true (tùy chọn --lock): phần mềm bỏ qua cấu hình riêng của từng người dùng
    (%APPDATA%) và ẩn liên kết "⚙ Cấu hình kết nối CSDL" trên màn hình đăng nhập.

Tệp nguồn (db_provision.json) giống hệt định dạng database.json:
    { "server": "MAYCHU\\\\SQL2022", "database": "DucQuanApp", "auth_mode": "sql",
      "username": "app_runtime", "password": "..." }
Không muốn ghi mật khẩu vào tệp nguồn thì bỏ trường "password" và đặt biến môi trường
DB_PROVISION_PASSWORD cho tiến trình chạy lệnh (ví dụ trong script triển khai).

Các lệnh khác (đều cần quyền Administrator trừ --show-machine-db):
    --show-machine-db      in cấu hình chung hiện tại (mật khẩu được che)
    --remove-machine-db    xóa cấu hình chung của máy

GIỚI HẠN CẦN BIẾT (đọc kỹ)
--------------------------
Đây là "giấu" chứ không phải "bí mật tuyệt đối". Phần mềm chạy trên máy người dùng và tự kết nối
được thì bất kỳ chương trình nào chạy trên máy đó cũng có thể làm y như vậy (DPAPI phạm vi máy
giải mã được cho mọi tài khoản của máy). Nó chống được: nhìn thấy mật khẩu trên màn hình, đọc
trộm tệp cấu hình, chép cấu hình sang máy khác, đẩy nhầm lên git. Nó KHÔNG chống được một người
dùng cố tình viết chương trình giải mã trên chính máy đó. Vì vậy:
  1. Tài khoản SQL cấp cho phần mềm phải có QUYỀN TỐI THIỂU (chỉ EXECUTE các thủ tục / đọc-ghi
     đúng các bảng cần thiết, không db_owner, không sysadmin) - xem README mục 6.
  2. Máy thuộc domain: tốt nhất dùng "auth_mode": "windows" (không có mật khẩu nào để lộ).
  3. Cần giấu tuyệt đối (người dùng ngoài công ty, qua Internet): đặt một máy chủ API ở giữa,
     phần mềm gọi API bằng tài khoản của từng người, chỉ máy chủ API giữ chuỗi kết nối CSDL.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Union

from utils.constants import APP_FOLDER_DATA, FILE_PATH
from utils.secure_session_store import DPAPIProtector, StoreError, atomic_write

logger = logging.getLogger(__name__)

# Tiền tố của mật khẩu đã mã hóa bằng DPAPI phạm vi MÁY (khác "dpapi:" là phạm vi TÀI KHOẢN)
MACHINE_PREFIX = "dpapi-machine:"
# Trường đánh dấu "khóa": bỏ qua cấu hình riêng của từng người dùng
LOCK_FIELD = "locked"
# Biến môi trường chứa mật khẩu khi tệp nguồn không ghi mật khẩu
PROVISION_PASSWORD_VARIABLE = "DB_PROVISION_PASSWORD"

# Các trường được phép ghi vào cấu hình chung (giống các trường của DatabaseSettings)
ALLOWED_FIELDS = (
    "server", "database", "auth_mode", "username", "password", "driver",
    "trust_server_certificate", "connect_timeout", "query_timeout",
    "max_concurrent_connections", "acquire_timeout", "application_name",
)

# SID cố định của các nhóm Windows (dùng SID thay cho tên vì tên nhóm đổi theo ngôn ngữ Windows)
_SID_SYSTEM = "*S-1-5-18"
_SID_ADMINISTRATORS = "*S-1-5-32-544"
_SID_USERS = "*S-1-5-32-545"
_CREATE_NO_WINDOW = 0x08000000


class MachineConfigError(ValueError):
    """Lỗi khi đọc/ghi cấu hình chung của máy (thông báo hiển thị được cho người dùng)."""


class MachineSecretError(MachineConfigError):
    """Mật khẩu trong cấu hình chung không giải mã được (tệp được tạo trên máy khác)."""


class _MachineProtector(DPAPIProtector):
    """DPAPI phạm vi máy: 0x1 = không hiện hộp thoại, 0x4 = LOCAL_MACHINE (mọi tài khoản trên máy)."""
    FLAGS = 0x1 | 0x4
    # Entropy tách biệt mục đích sử dụng (không phải khóa bí mật)
    ENTROPY = b"Quan.DatabaseConfig.Machine.v1"


# ---------------------------------------------------------------------------
# Vị trí tệp và mã hóa mật khẩu
# ---------------------------------------------------------------------------

def machine_config_path() -> Path:
    """%PROGRAMDATA%\\<APP_FOLDER_DATA>\\database.json - dùng chung cho mọi tài khoản trên máy."""
    base = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"
    return Path(base) / APP_FOLDER_DATA / FILE_PATH["DATABASE_CONFIG"]


def protect_machine_text(value: str) -> str:
    """Mã hóa chuỗi bằng DPAPI phạm vi máy -> "dpapi-machine:<base64>"."""
    blob = _MachineProtector().protect(value.encode("utf-8"))
    return MACHINE_PREFIX + base64.b64encode(blob).decode("ascii")


def unprotect_machine_text(value: str) -> str:
    """Giải mã chuỗi do protect_machine_text() tạo. Không giải mã được -> MachineSecretError."""
    try:
        blob = base64.b64decode(value[len(MACHINE_PREFIX):].encode("ascii"), validate=True)
        return _MachineProtector().unprotect(blob).decode("utf-8")
    except (StoreError, OSError, ValueError) as exc:
        raise MachineSecretError(
            "Không giải mã được mật khẩu trong cấu hình chung của máy (tệp được chép từ máy khác?). "
            "Hãy nhờ quản trị viên chạy lại lệnh --provision-db trên máy này.") from exc


# ---------------------------------------------------------------------------
# Đọc / ghi / xóa
# ---------------------------------------------------------------------------

def read_machine_config(path: Union[str, os.PathLike, None] = None) -> Dict[str, Any]:
    """
    Đọc cấu hình chung của máy. Trả về dict với mật khẩu Ở DẠNG THƯỜNG (chỉ giữ trong bộ nhớ).
    - Không có tệp -> {}.
    - Tệp hỏng -> MachineConfigError; mật khẩu không giải mã được -> MachineSecretError.
    """
    path = Path(path) if path else machine_config_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise MachineConfigError(f"Không đọc được cấu hình chung của máy {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise MachineConfigError(f"Tệp {path} phải chứa một JSON object")

    values = {name: raw[name] for name in ALLOWED_FIELDS if name in raw}
    values[LOCK_FIELD] = bool(raw.get(LOCK_FIELD, False))
    password = values.get("password")
    if isinstance(password, str) and password.startswith(MACHINE_PREFIX):
        values["password"] = unprotect_machine_text(password)
    elif password:
        # Ai đó (có quyền Admin) sửa tay và ghi mật khẩu dạng thường: vẫn dùng, nhưng nhắc chạy lại lệnh
        logger.warning("Mật khẩu trong %s đang ở dạng thường. Hãy chạy lại --provision-db để mã hóa.", path)
    return values


def is_machine_config_locked(path: Union[str, os.PathLike, None] = None) -> bool:
    """Cấu hình chung có bật "locked" không (không cần giải mã mật khẩu)."""
    path = Path(path) if path else machine_config_path()
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except (OSError, ValueError):
        return False
    return isinstance(raw, dict) and bool(raw.get(LOCK_FIELD, False))


def write_machine_config(values: Dict[str, Any], path: Union[str, os.PathLike, None] = None, *,
                         locked: bool = False, restrict_access: bool = True) -> Path:
    """
    Ghi cấu hình chung (mật khẩu được mã hóa phạm vi máy) rồi đặt quyền truy cập cho thư mục/tệp.
    `values` phải là thông số ĐÃ KIỂM TRA (xem provision_from_file). Cần quyền Administrator.
    """
    path = Path(path) if path else machine_config_path()
    payload: Dict[str, Any] = {name: values[name] for name in ALLOWED_FIELDS
                               if values.get(name) is not None}
    if payload.get("auth_mode") == "windows":
        # Đăng nhập bằng tài khoản Windows: không có gì bí mật để lưu
        payload.pop("username", None)
        payload.pop("password", None)
    if payload.get("password"):
        payload["password"] = protect_machine_text(payload["password"])
    payload[LOCK_FIELD] = bool(locked)

    path.parent.mkdir(parents=True, exist_ok=True)
    if restrict_access:
        # Khóa thư mục TRƯỚC khi ghi để tệp tạm và tệp chính sinh ra đã kế thừa quyền đúng
        _restrict_access(path.parent)
    atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    return path


def remove_machine_config(path: Union[str, os.PathLike, None] = None) -> bool:
    """Xóa cấu hình chung của máy. Trả về True nếu có tệp để xóa."""
    path = Path(path) if path else machine_config_path()
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False


def _restrict_access(folder: Path) -> None:
    """
    Đặt quyền NTFS cho thư mục cấu hình chung (áp dụng cho cả các tệp bên trong):
      - chủ sở hữu: nhóm Administrators (người dùng thường không thể tự cấp lại quyền cho mình);
      - SYSTEM, Administrators: toàn quyền; Users: chỉ đọc;
      - bỏ quyền kế thừa từ C:\\ProgramData (mặc định cho Users quyền TẠO tệp trong đó).
    """
    if os.name != "nt":
        return
    commands = [
        ["icacls", str(folder), "/setowner", _SID_ADMINISTRATORS, "/T", "/C", "/Q"],
        ["icacls", str(folder), "/inheritance:r",
         "/grant:r", f"{_SID_SYSTEM}:(OI)(CI)F",
         "/grant:r", f"{_SID_ADMINISTRATORS}:(OI)(CI)F",
         "/grant:r", f"{_SID_USERS}:(OI)(CI)RX",
         "/T", "/C", "/Q"],
    ]
    for command in commands:
        result = subprocess.run(command, capture_output=True, text=True, check=False,
                                creationflags=_CREATE_NO_WINDOW)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise MachineConfigError(f"Không đặt được quyền truy cập cho {folder}: {detail}")


def masked(values: Dict[str, Any]) -> Dict[str, Any]:
    """Bản sao để hiển thị/ghi log: mật khẩu bị che."""
    shown = dict(values)
    if shown.get("password"):
        shown["password"] = "********"
    return shown


# ---------------------------------------------------------------------------
# Cấp cấu hình từ tệp nguồn (dùng bởi dòng lệnh --provision-db)
# ---------------------------------------------------------------------------

def provision_from_file(source: Union[str, os.PathLike], *, locked: bool = False,
                        environ: Optional[Dict[str, str]] = None,
                        target: Union[str, os.PathLike, None] = None,
                        restrict_access: bool = True) -> Path:
    """
    Đọc tệp nguồn, kiểm tra thông số (giống hệt khi phần mềm khởi động) rồi ghi cấu hình chung.
    Ném MachineConfigError nếu tệp nguồn sai/thiếu thông số.
    """
    # Nhập muộn để tránh vòng lặp import (db_config cũng nhập module này)
    from services.db_config import DatabaseConfigError, settings_from_mapping  # pylint: disable=import-outside-toplevel

    environ = os.environ if environ is None else environ
    try:
        with open(source, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except (OSError, ValueError) as exc:
        raise MachineConfigError(f"Không đọc được tệp nguồn {source}: {exc}") from exc
    if not isinstance(raw, dict):
        raise MachineConfigError(f"Tệp nguồn {source} phải chứa một JSON object")

    values = {name: raw[name] for name in ALLOWED_FIELDS if raw.get(name) is not None}
    if not values.get("password") and environ.get(PROVISION_PASSWORD_VARIABLE):
        values["password"] = environ[PROVISION_PASSWORD_VARIABLE]

    try:
        # Kiểm tra đủ & đúng kiểu (server, database, auth_mode, username/password khi auth_mode=sql...)
        settings = settings_from_mapping(values)
    except DatabaseConfigError as exc:
        raise MachineConfigError(f"Tệp nguồn chưa hợp lệ: {exc}") from exc
    checked = {name: getattr(settings, name) for name in ALLOWED_FIELDS}
    return write_machine_config(checked, target, locked=locked, restrict_access=restrict_access)


# ---------------------------------------------------------------------------
# Dòng lệnh
# ---------------------------------------------------------------------------

CLI_FLAGS = ("--provision-db", "--remove-machine-db", "--show-machine-db")


def wants_cli(argv: Sequence[str]) -> bool:
    """main.py gọi hàm này để biết có phải đang chạy lệnh quản trị cấu hình (không mở giao diện)."""
    return any(argument.split("=", 1)[0] in CLI_FLAGS for argument in argv)


def _is_admin() -> bool:
    if os.name != "nt":
        return os.geteuid() == 0 if hasattr(os, "geteuid") else False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _attach_console() -> None:
    """
    Bản exe đóng gói dạng "windowed" không có cửa sổ dòng lệnh -> print() không hiện gì.
    Gắn vào cửa sổ cmd/PowerShell đã chạy lệnh để quản trị viên đọc được kết quả.
    """
    if sys.stdout is not None:
        # Cửa sổ dòng lệnh dùng bảng mã cũ thì thay ký tự không in được thay vì báo lỗi
        try:
            sys.stdout.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
        return
    if os.name != "nt":
        return
    try:
        if ctypes.windll.kernel32.AttachConsole(-1):        # -1 = ATTACH_PARENT_PROCESS
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")  # pylint: disable=consider-using-with
            sys.stderr = sys.stdout
    except (AttributeError, OSError):
        pass


def _print(text: str = "") -> None:
    logger.info("%s", text)
    if sys.stdout is not None:
        print(text, flush=True)


def run_cli(argv: Sequence[str]) -> int:
    """Xử lý các lệnh --provision-db / --show-machine-db / --remove-machine-db. Trả về mã thoát."""
    _attach_console()
    parser = argparse.ArgumentParser(
        prog="DucQuanApp", description="Cấu hình kết nối CSDL dùng chung cho mọi người dùng trên máy")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--provision-db", metavar="TEP_NGUON",
                       help="tệp JSON chứa thông số kết nối (server, database, auth_mode, username, password)")
    group.add_argument("--show-machine-db", action="store_true", help="xem cấu hình chung (che mật khẩu)")
    group.add_argument("--remove-machine-db", action="store_true", help="xóa cấu hình chung của máy")
    parser.add_argument("--lock", action="store_true",
                        help="bỏ qua cấu hình riêng của từng người dùng, ẩn liên kết cấu hình ở màn hình đăng nhập")
    parser.add_argument("--delete-source", action="store_true",
                        help="xóa tệp nguồn sau khi cấp cấu hình thành công")
    try:
        args = parser.parse_args(list(argv))
    except SystemExit as exc:
        return int(exc.code or 0)

    target = machine_config_path()
    if args.show_machine_db:
        try:
            values = read_machine_config(target)
        except MachineConfigError as exc:
            _print(f"LỖI: {exc}")
            return 1
        if not values:
            _print(f"Máy này chưa có cấu hình chung ({target}).")
            return 0
        _print(f"Cấu hình chung: {target}")
        _print(json.dumps(masked(values), ensure_ascii=False, indent=2))
        return 0

    if not _is_admin():
        _print("LỖI: lệnh này cần quyền Administrator. Hãy mở cmd/PowerShell bằng 'Run as administrator'.")
        return 5

    if args.remove_machine_db:
        removed = remove_machine_config(target)
        _print(f"Đã xóa {target}." if removed else f"Không có cấu hình chung để xóa ({target}).")
        return 0

    try:
        path = provision_from_file(args.provision_db, locked=args.lock)
    except (MachineConfigError, StoreError) as exc:
        _print(f"LỖI: {exc}")
        return 1
    _print(f"Đã ghi cấu hình chung cho mọi người dùng trên máy: {path}")
    _print("Mật khẩu đã được mã hóa (DPAPI phạm vi máy); người dùng thường chỉ có quyền đọc tệp.")
    if args.lock:
        _print("Đã KHÓA: phần mềm bỏ qua cấu hình riêng của từng người dùng.")
    if args.delete_source:
        try:
            Path(args.provision_db).unlink()
            _print(f"Đã xóa tệp nguồn {args.provision_db}.")
        except OSError as exc:
            _print(f"CẢNH BÁO: không xóa được tệp nguồn ({exc}). Hãy tự xóa vì nó chứa mật khẩu dạng thường.")
    else:
        _print("Nhớ xóa hoặc cất kỹ tệp nguồn: nó chứa mật khẩu dạng thường.")
    return 0
