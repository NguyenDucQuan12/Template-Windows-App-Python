"""
Cấu hình kết nối CSDL DÙNG CHUNG CHO CẢ MÁY - người dùng không phải nhập mật khẩu CSDL.

Bài toán
--------
Nhiều người dùng, không thể (hoặc không muốn) đưa mật khẩu tài khoản SQL cho từng người, nhưng phần
mềm vẫn phải tự kết nối được CSDL.

Cách làm
--------
Quản trị viên "cấp cấu hình" (provision) cho từng MÁY một lần, bằng quyền Administrator:

    DucQuan.exe --provision-db \\\\may-chu\\trien-khai\\db_provision.json --lock
    (chạy mã nguồn:  python src\\main.py --provision-db D:\\db_provision.json --lock)

Lệnh trên đọc tệp nguồn (dạng thường, chỉ quản trị viên giữ) rồi ghi ra
    %PROGRAMDATA%\\<APP_FOLDER_DATA>\\database.json      (ví dụ C:\\ProgramData\\DucQuan\\database.json)
trong đó:
  - mật khẩu được mã hóa bằng Windows DPAPI phạm vi MÁY (cờ CRYPTPROTECT_LOCAL_MACHINE): mọi tài
    khoản Windows trên máy này giải mã được -> ai đăng nhập Windows rồi mở phần mềm cũng tự kết nối
    được, không cần biết mật khẩu. Chép tệp sang máy KHÁC thì không giải mã được.
  - thư mục và tệp được đặt quyền: chỉ Administrators/SYSTEM được ghi, Users chỉ được đọc
    -> người dùng thường không sửa/xóa/thay được cấu hình.
  - thư mục và tệp mang chủ sở hữu là nhóm Administrators. Phần mềm dựa vào đó để biết tệp do quản trị
    viên tạo ra chứ không phải do một người dùng thường đặt sẵn (xem is_trusted, check_machine_file).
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
from typing import Any, Dict, List, Optional, Sequence, Set, Union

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

# Chủ sở hữu của một tệp/thư mục "do quản trị viên tạo ra": SYSTEM, nhóm Administrators, TrustedInstaller.
# Người dùng thường không thể tự đặt các chủ sở hữu này cho tệp của mình (xem is_trusted).
_TRUSTED_OWNERS = frozenset({
    _SID_SYSTEM.lstrip("*"),
    _SID_ADMINISTRATORS.lstrip("*"),
    "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464",
})
# Đuôi gắn vào thư mục bị gạt sang một bên vì không do quản trị viên tạo ra (xem prepare_machine_folder)
UNTRUSTED_SUFFIX = ".khong-tin-cay"
# Gặp database.json KHÔNG do quản trị viên tạo ra thì làm gì:
#   False = vẫn dùng, chỉ ghi cảnh báo vào log (giữ nguyên cách chạy của các máy đã cấp bằng bản cũ);
#   True  = bỏ qua như thể không có tệp (an toàn hơn).
# Chỉ bật True sau khi đã chạy lại --provision-db bằng bản này trên mọi máy: lệnh cấp của bản này luôn đặt
# chủ sở hữu là Administrators, còn tệp do bản cũ ghi thì chưa chắc (tùy cách Windows trên máy đó gán chủ
# sở hữu cho tệp do quản trị viên tạo), bật sớm có thể làm máy đó mất cấu hình.
IGNORE_UNTRUSTED_MACHINE_CONFIG = False
# Các tệp đã ghi cảnh báo, để mỗi tệp chỉ cảnh báo một lần trong một lần chạy phần mềm
_warned_untrusted: Set[str] = set()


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
# Tệp có do quản trị viên tạo ra không
# ---------------------------------------------------------------------------

def owner_sid(path: Union[str, os.PathLike]) -> Optional[str]:
    """SID dạng chuỗi (ví dụ "S-1-5-32-544") của chủ sở hữu tệp/thư mục. None nếu không đọc được."""
    if os.name != "nt":
        return None
    from ctypes import wintypes  # pylint: disable=import-outside-toplevel

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
    advapi32.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]

    owner, descriptor, text = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    # 1 = SE_FILE_OBJECT (đối tượng là tệp/thư mục), 0x1 = OWNER_SECURITY_INFORMATION (chỉ hỏi chủ sở hữu)
    if advapi32.GetNamedSecurityInfoW(str(path), 1, 0x1, ctypes.byref(owner), None, None, None,
                                      ctypes.byref(descriptor)) != 0:
        return None
    try:
        if not advapi32.ConvertSidToStringSidW(owner, ctypes.byref(text)):
            return None
        try:
            return ctypes.wstring_at(text.value)
        finally:
            kernel32.LocalFree(text)
    finally:
        kernel32.LocalFree(descriptor)      # `owner` trỏ vào trong vùng nhớ này, không giải phóng riêng


def is_trusted(path: Union[str, os.PathLike]) -> bool:
    """
    Tệp/thư mục có do quản trị viên tạo ra không: chủ sở hữu là Administrators, SYSTEM hoặc TrustedInstaller,
    và nó không phải một liên kết trỏ đi nơi khác.

    Vì sao cần: mặc định Windows cho MỌI người dùng tạo tệp và thư mục mới trong C:\\ProgramData. Trước khi
    quản trị viên cấp cấu hình lần đầu, một người dùng thường có thể tự tạo sẵn tệp ở đúng vị trí này để
    cài giá trị của họ (ví dụ địa chỉ máy chủ) cho mọi người khác trên máy. Tệp do họ tạo luôn ghi tên họ ở
    mục chủ sở hữu, và người dùng thường không tự đổi được chủ sở hữu thành Administrators.
    """
    if os.name != "nt":
        return True
    path = Path(path)
    if path.is_symlink() or os.path.isjunction(path):
        return False
    return owner_sid(path) in _TRUSTED_OWNERS


def is_trusted_file(path: Union[str, os.PathLike]) -> bool:
    """Tệp dùng chung của máy có đáng tin không: cả tệp LẪN thư mục chứa nó đều phải do quản trị viên tạo ra."""
    path = Path(path)
    return is_trusted(path.parent) and is_trusted(path)


def check_machine_file(path: Union[str, os.PathLike], *, enforce: bool, command: str) -> bool:
    """
    Tệp dùng chung của máy (database.json, secrets.json) có được dùng không.
    Tệp không do quản trị viên tạo ra: ghi cảnh báo vào log (một lần cho mỗi tệp), rồi trả False nếu
    `enforce` bật (bỏ qua tệp), True nếu không (vẫn dùng). `command` là lệnh cấp lại, để nhắc trong cảnh báo.
    """
    if is_trusted_file(path):
        return True
    if str(path) not in _warned_untrusted:
        _warned_untrusted.add(str(path))
        logger.warning(
            "%s không do quản trị viên tạo ra (chủ sở hữu của tệp hoặc của thư mục chứa nó không phải "
            "Administrators/SYSTEM)%s. Hãy chạy lại %s bằng quyền Administrator trên máy này.",
            path, ": BỎ QUA tệp này" if enforce else "", command)
    return not enforce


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
    if not check_machine_file(path, enforce=IGNORE_UNTRUSTED_MACHINE_CONFIG, command="--provision-db"):
        return {}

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
    if not isinstance(raw, dict) or not raw.get(LOCK_FIELD, False):
        return False
    return check_machine_file(path, enforce=IGNORE_UNTRUSTED_MACHINE_CONFIG, command="--provision-db")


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

    if restrict_access:
        # Khóa thư mục TRƯỚC khi ghi để tệp tạm và tệp chính sinh ra đã kế thừa quyền đúng
        prepare_machine_folder(path.parent)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    if restrict_access:
        # Tệp vừa ghi mang chủ sở hữu mặc định của tiến trình đang chạy; đặt hẳn thành nhóm Administrators
        # để không phụ thuộc vào cách Windows trên máy này chọn mặc định (is_trusted dựa vào chủ sở hữu)
        set_admin_owner(path)
    return path


def remove_machine_config(path: Union[str, os.PathLike, None] = None) -> bool:
    """Xóa cấu hình chung của máy. Trả về True nếu có tệp để xóa."""
    path = Path(path) if path else machine_config_path()
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False


def _icacls(target: Path, *options: str) -> None:
    """
    Chạy `icacls <target> <options> /L /Q`; lỗi thì ném MachineConfigError kèm lời báo của icacls.
      /L  `target` là liên kết tượng trưng thì làm trên chính liên kết, không phải trên nơi nó trỏ tới.
    KHÔNG thêm /C ("gặp lỗi vẫn làm tiếp"): có /C thì icacls trả mã thoát 0 cả khi không đổi được quyền, lệnh
    cấp sẽ báo thành công trong khi thư mục chưa hề được khóa.
    """
    result = subprocess.run(["icacls", str(target), *options, "/L", "/Q"], capture_output=True, text=True,
                            check=False, creationflags=_CREATE_NO_WINDOW)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise MachineConfigError(f"Không đặt được quyền truy cập cho {target}: {detail}")


def set_admin_owner(path: Path) -> None:
    """Đặt chủ sở hữu của MỘT tệp/thư mục là nhóm Administrators: dấu hiệu "do quản trị viên tạo ra" (xem is_trusted)."""
    if os.name == "nt":
        _icacls(path, "/setowner", _SID_ADMINISTRATORS)


def _restrict_access(folder: Path) -> None:
    """
    Đặt quyền NTFS cho thư mục cấu hình chung:
      - chủ sở hữu: nhóm Administrators (người dùng thường không thể tự cấp lại quyền cho mình);
      - SYSTEM, Administrators: toàn quyền; Users: chỉ đọc. (OI)(CI) = tệp và thư mục con tạo ra SAU ĐÓ
        tự mang đúng các quyền này;
      - bỏ quyền kế thừa từ C:\\ProgramData (mặc định cho Users quyền TẠO tệp trong đó);
      - gỡ mọi quyền từng được cấp RIÊNG trên thư mục (/reset). /grant:r chỉ thay quyền của ba nhóm nêu tên:
        không có /reset thì quyền của một tài khoản khác (ví dụ người đã tạo sẵn thư mục trước lần cấp đầu
        tiên bằng bản cũ) vẫn còn nguyên, kể cả trên các tệp ghi vào sau này.

    Chỉ đổi quyền của CHÍNH thư mục, không dùng /T (áp dụng cho mọi thứ bên trong):
      - icacls /T đi xuyên qua liên kết thư mục (junction). Một liên kết đặt sẵn bên trong sẽ khiến lệnh chạy
        bằng quyền Administrator đổi quyền của cả một cây thư mục ở nơi khác;
      - đổi chủ sở hữu hàng loạt sẽ biến tệp do người dùng thường đặt sẵn thành "của Administrators", làm
        is_trusted() không còn nhận ra.
    Tệp do lệnh cấp ghi ra được đặt chủ sở hữu riêng sau khi ghi (set_admin_owner).
    """
    if os.name != "nt":
        return
    set_admin_owner(folder)
    # Sau /reset và trước lệnh kế tiếp, thư mục tạm mang quyền kế thừa của C:\ProgramData (Users tạo được tệp
    # mới). Tệp tạo chen vào lúc đó thuộc về người tạo ra nó nên is_trusted() không nhận; tệp đang có thì họ
    # không sửa, không xóa được.
    _icacls(folder, "/reset")
    _icacls(folder, "/inheritance:r",
            "/grant:r", f"{_SID_SYSTEM}:(OI)(CI)F",
            "/grant:r", f"{_SID_ADMINISTRATORS}:(OI)(CI)F",
            "/grant:r", f"{_SID_USERS}:(OI)(CI)RX")


def prepare_machine_folder(folder: Union[str, os.PathLike]) -> Optional[Path]:
    """
    Chuẩn bị thư mục cấu hình chung trước khi ghi: tạo nếu chưa có rồi đặt quyền (xem _restrict_access).

    Thư mục ĐÃ CÓ mà không do quản trị viên tạo ra (người dùng thường tạo sẵn, hoặc là một liên kết trỏ đi
    nơi khác) thì bị đổi tên sang một bên và thay bằng thư mục mới. Không dùng lại được thư mục đó: người tạo
    ra nó có thể đang giữ sẵn quyền trên nó (một chương trình đã mở thư mục từ trước vẫn giữ quyền cũ sau khi
    quyền bị đổi); còn nếu nó là liên kết thì tệp ghi "vào thư mục" thật ra nằm ở nơi liên kết trỏ tới, nơi
    người tạo liên kết có toàn quyền. Trả về đường dẫn mới của thư mục bị gạt đi, hoặc None.
    """
    folder = Path(folder)
    if os.name != "nt":
        folder.mkdir(parents=True, exist_ok=True)
        return None
    set_aside = None
    folder.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(3):
        if os.path.lexists(folder):
            if is_trusted(folder):
                break
            set_aside = _set_aside(folder)
        try:
            # KHÔNG dùng exist_ok: nếu ai đó vừa tạo chen một thư mục (hoặc liên kết) cùng tên thì phải kiểm
            # tra lại từ đầu, không được đặt quyền lên thứ họ vừa tạo
            os.mkdir(folder)
            break
        except FileExistsError:
            continue
    else:
        raise MachineConfigError(
            f"Không chuẩn bị được thư mục {folder}: liên tục có chương trình khác tạo lại nó. "
            "Hãy kiểm tra máy này rồi chạy lại.")
    _restrict_access(folder)
    if not is_trusted(folder):
        # Giữa lúc kiểm tra ở trên và lúc đặt quyền, thư mục đã bị thay bằng thứ khác (chỉ làm được khi một tài
        # khoản thường còn quyền riêng trên thư mục cũ). Không ghi gì vào đó.
        raise MachineConfigError(
            f"{folder} đã bị thay đổi trong lúc đặt quyền (nay là một liên kết, hoặc không đọc được chủ sở hữu). "
            "Hãy kiểm tra máy này rồi chạy lại.")
    return set_aside


def _set_aside(path: Path) -> Path:
    """Đổi tên `path` thành `path` + UNTRUSTED_SUFFIX (thêm số nếu tên đó đã có). Trả về đường dẫn mới."""
    for index in range(100):
        target = path.with_name(f"{path.name}{UNTRUSTED_SUFFIX}{index or ''}")
        if os.path.lexists(target):
            continue
        try:
            path.rename(target)
        except OSError as exc:
            raise MachineConfigError(
                f"{path} không do quản trị viên tạo ra và không đổi tên được ({exc}). "
                "Hãy xóa thủ công rồi chạy lại.") from exc
        _print(f"CẢNH BÁO: {path} không do quản trị viên tạo ra (có thể do một người dùng thường tạo sẵn). "
               f"Đã đổi tên thành {target.name} và tạo thư mục mới; hãy kiểm tra rồi xóa thư mục cũ.")
        # database.json và secrets.json nằm chung một thư mục: cấp một loại sẽ mang cả tệp của loại kia đi theo
        left_behind = _config_files_in(target)
        if left_behind:
            _print(f"  Thư mục cũ đang có {', '.join(left_behind)}: phần mềm KHÔNG còn dùng các tệp đó. Tệp nào máy "
                   "này vẫn cần thì cấp lại bằng lệnh tương ứng (--provision-db, --provision-secrets).")
        return target
    raise MachineConfigError(f"Không đổi tên được {path}: đã có quá nhiều bản {UNTRUSTED_SUFFIX}. Hãy xóa bớt.")


def _config_files_in(folder: Path) -> List[str]:
    """Tên các tệp cấu hình chung đang nằm trong `folder`; chỉ dùng để báo cho quản trị viên biết.

    Thư mục do người khác tạo có thể chặn cả quản trị viên đọc bên trong, hoặc là một liên kết. Khi đó trả về danh
    sách rỗng: việc báo tin này không được làm lệnh cấp cấu hình dừng giữa chừng, lúc thư mục cũ đã bị đổi tên.
    """
    try:
        if folder.is_symlink() or os.path.isjunction(folder):
            return []
        return sorted(name for name in (FILE_PATH["DATABASE_CONFIG"], FILE_PATH["SECRETS"])
                      if (folder / name).is_file())
    except OSError:
        return []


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
        prog="DucQuan", description="Cấu hình kết nối CSDL dùng chung cho mọi người dùng trên máy")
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
        # Cảnh báo in TRƯỚC khi đọc: tệp hỏng hoặc không giải mã được vẫn phải cho biết nó do ai tạo ra
        if os.path.lexists(target) and not is_trusted_file(target):
            _print(f"CẢNH BÁO: {target} không do quản trị viên tạo ra (chủ sở hữu của tệp hoặc của thư mục "
                   "chứa nó không phải Administrators/SYSTEM). Hãy chạy lại --provision-db bằng quyền Administrator.")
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
        try:
            removed = remove_machine_config(target)
        except OSError as exc:      # tệp đang bị chương trình khác giữ, ổ đĩa lỗi...
            _print(f"LỖI: không xóa được {target}: {exc}")
            return 1
        _print(f"Đã xóa {target}." if removed else f"Không có cấu hình chung để xóa ({target}).")
        return 0

    try:
        path = provision_from_file(args.provision_db, locked=args.lock)
    except (MachineConfigError, StoreError, OSError) as exc:
        # OSError: không tạo/ghi được tệp (ổ đĩa đầy, tệp bị khóa...) - báo gọn thay vì in cả traceback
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
