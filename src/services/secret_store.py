r"""
KHO KHÓA BÍ MẬT dùng chung của phần mềm: mật khẩu hộp thư gửi mail, tài khoản dịch vụ, API key...

Người dùng cuối KHÔNG cần biết các giá trị này. Mã nguồn chỉ gọi một hàm:

    from services.secret_store import get_secret
    password = get_secret("NOTIFICATION_PASSWORD")      # "" nếu chưa cấp ở đâu cả

Hàm tìm theo thứ tự ưu tiên (nguồn đứng trước thắng nguồn đứng sau):

    1. Biến môi trường / tệp .env          máy lập trình, hoặc IT muốn ghi đè trên một máy
    2. Kho của NGƯỜI DÙNG                  %APPDATA%\<app>\data\secrets.json   - DPAPI theo tài khoản Windows
    3. Kho của MÁY                         %PROGRAMDATA%\<app>\secrets.json     - DPAPI theo máy, IT cấp một lần
    4. Kho NHÚNG trong exe                 src/core/_embedded_secrets.py        - làm rối, sinh trước khi đóng gói

Chọn nguồn nào (chi tiết và hình minh họa: docs/HUONG_DAN_KHOA_BI_MAT.md):

    - Muốn người dùng tải exe về là dùng, không ai phải làm gì trên máy họ  -> nguồn 4 (chạy tools/embed_secrets.py)
    - Không muốn bí mật nằm trong exe, IT chạy một lệnh trên mỗi máy        -> nguồn 3 (<exe> --provision-secrets,
                                                                               xem services/secret_cli.py)
    - Thử nghiệm trên máy lập trình                                         -> nguồn 1 (.env)

GIỚI HẠN CỦA NGUỒN 4 - ĐỌC KỸ: khóa giải mã buộc phải nằm trong exe, nên đây là LÀM RỐI chứ không phải
bí mật tuyệt đối. Người dùng thường, công cụ tìm chuỗi và kho git đều không thấy giá trị, nhưng người biết
dịch ngược exe Python vẫn lấy được. Chỉ nhúng những khóa có QUYỀN TỐI THIỂU (tài khoản dịch vụ riêng, hộp
thư chỉ để gửi...), và đổi khóa rồi phát hành bản mới ngay khi nghi bị lộ.

Thêm một khóa mới: KHÔNG phải sửa tệp này. Chỉ cần đặt một tên (chữ in hoa, số, gạch dưới), cấp giá trị
bằng một trong bốn nguồn trên, rồi gọi get_secret("TEN_KHOA") ở nơi cần dùng.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

# Chạy trực tiếp tệp này (hoặc gọi từ thư mục tools) vẫn tìm được các gói trong src
SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# pylint: disable=wrong-import-position
from core.env import env_secret
from core.paths import data_path
from services.db_embedded_config import EmbeddedConfigError, seal, unseal
from services.db_machine_config import (
    MACHINE_PREFIX,
    MachineConfigError,
    _print,
    check_machine_file,
    is_trusted_file,
    prepare_machine_folder,
    protect_machine_text,
    set_admin_owner,
    unprotect_machine_text,
)
from utils.constants import APP_FOLDER_DATA, FILE_PATH
from utils.secret_box import is_protected, protect_text, unprotect_text
from utils.secure_session_store import StoreError, atomic_write

logger = logging.getLogger(__name__)

# Tên khóa giống tên biến môi trường: bắt đầu bằng chữ in hoa, chỉ gồm chữ in hoa, số và gạch dưới
NAME_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")

SOURCE_ENV = "env"
SOURCE_USER = "user"
SOURCE_MACHINE = "machine"
SOURCE_EMBEDDED = "embedded"
SOURCE_LABELS = {
    SOURCE_ENV: "biến môi trường / tệp .env",
    SOURCE_USER: "kho của người dùng (%APPDATA%, DPAPI)",
    SOURCE_MACHINE: "kho của máy (%PROGRAMDATA%, DPAPI)",
    SOURCE_EMBEDDED: "nhúng trong chương trình (làm rối)",
}

# Tệp module được sinh ra trước khi đóng gói (nằm trong .gitignore)
EMBEDDED_FILE = SRC_DIR / "core" / "_embedded_secrets.py"
# "Mục đích" của DPAPI: chuỗi mã hóa cho kho này không giải mã được bằng mục đích khác
_USER_PURPOSE = "AppSecrets"


class SecretStoreError(ValueError):
    """Tên khóa không hợp lệ, hoặc không ghi/đọc được một kho (thông báo hiển thị được cho người dùng)."""


def check_name(name: str) -> str:
    """Kiểm tra tên khóa; trả lại chính tên đó nếu hợp lệ."""
    if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
        raise SecretStoreError(
            f"Tên khóa bí mật không hợp lệ: {name!r}. Chỉ dùng chữ IN HOA, số và gạch dưới, "
            "bắt đầu bằng chữ, dài 2-64 ký tự (ví dụ NOTIFICATION_PASSWORD).")
    return name


# ---------------------------------------------------------------------------
# Nguồn 2: kho của người dùng (%APPDATA%, DPAPI theo tài khoản Windows)
# ---------------------------------------------------------------------------

def user_store_path() -> Path:
    r"""%APPDATA%\<APP_FOLDER_DATA>\data\secrets.json - riêng từng tài khoản Windows."""
    return data_path(FILE_PATH["SECRETS"], for_write=True)


def _read_json_object(path: Path, *, strict: bool = False) -> Dict[str, Any]:
    """
    Đọc một tệp JSON dạng object; không có tệp -> {}.
    Tệp CÓ nhưng hỏng hoặc không đọc được:
      - strict=False (đường ĐỌC khóa): ghi cảnh báo và coi như rỗng, để phần mềm vẫn chạy bằng nguồn khác;
      - strict=True (đường GHI): ném SecretStoreError. Không được lấy "kho rỗng" làm nền rồi ghi đè, vì như
        vậy thêm một khóa sẽ làm mất hết các khóa đang có trong tệp.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as stream:
            raw = json.load(stream)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        if strict:
            raise SecretStoreError(
                f"Kho khóa bí mật {path} đang có nhưng không đọc được ({type(exc).__name__}). Tệp được giữ "
                "nguyên; hãy sửa hoặc xóa tệp đó rồi làm lại (kho của máy: có thể dùng --replace để thay "
                "toàn bộ).") from exc
        logger.warning("Không đọc được kho khóa bí mật %s: %s", path, exc)
        return {}
    if not isinstance(raw, dict):
        if strict:
            raise SecretStoreError(
                f"Kho khóa bí mật {path} không đúng định dạng (phải là một JSON object). Tệp được giữ nguyên; "
                "hãy sửa hoặc xóa tệp đó rồi làm lại (kho của máy: có thể dùng --replace để thay toàn bộ).")
        return {}
    return raw


def _user_values() -> Dict[str, str]:
    """Các khóa trong kho của người dùng, đã giải mã (khóa không giải mã được thì bỏ qua)."""
    values: Dict[str, str] = {}
    for name, stored in _read_json_object(user_store_path()).items():
        if not isinstance(stored, str) or not stored:
            continue
        plain = unprotect_text(stored, _USER_PURPOSE) if is_protected(stored) else stored
        if plain:
            values[name] = plain
    return values


def set_user_secret(name: str, value: str) -> Path:
    """
    Lưu một khóa vào kho của người dùng hiện tại (mã hóa DPAPI). Dùng khi phần mềm có màn hình
    cho quản trị viên nhập khóa một lần trên máy đó. Trả về đường dẫn tệp đã ghi.
    """
    check_name(name)
    if not isinstance(value, str) or not value:
        raise SecretStoreError("Giá trị của khóa bí mật không được để trống.")
    path = user_store_path()
    stored = {key: item for key, item in _read_json_object(path, strict=True).items() if isinstance(item, str)}
    protected = protect_text(value, _USER_PURPOSE)
    if not is_protected(protected):
        # protect_text() trả lại chuỗi gốc khi Windows không mã hóa được: không lưu khóa ở dạng thường
        raise SecretStoreError("Windows không mã hóa được khóa bí mật (DPAPI lỗi) nên khóa chưa được lưu.")
    stored[name] = protected
    atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
    return path


def delete_user_secret(name: str) -> bool:
    """Xóa một khóa khỏi kho của người dùng. Trả True nếu trước đó có khóa này."""
    path = user_store_path()
    stored = _read_json_object(path, strict=True)
    if name not in stored:
        return False
    del stored[name]
    atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
    return True


# ---------------------------------------------------------------------------
# Nguồn 3: kho của máy (%PROGRAMDATA%, DPAPI phạm vi máy, quản trị viên cấp một lần)
# ---------------------------------------------------------------------------

def machine_store_path() -> Path:
    r"""%PROGRAMDATA%\<APP_FOLDER_DATA>\secrets.json - dùng chung cho mọi tài khoản Windows trên máy."""
    base = os.environ.get("PROGRAMDATA") or r"C:\ProgramData"
    return Path(base) / APP_FOLDER_DATA / FILE_PATH["SECRETS"]


def _machine_values() -> Dict[str, str]:
    """
    Các khóa trong kho của máy, đã giải mã (khóa không giải mã được thì bỏ qua và ghi cảnh báo).
    Kho không do quản trị viên tạo ra thì bỏ qua cả tệp: trong C:\\ProgramData người dùng thường tự tạo được
    tệp, nên một tệp do họ đặt sẵn không được phép cấp khóa (ví dụ địa chỉ máy chủ) cho mọi người trên máy.
    """
    path = machine_store_path()
    stored_values = _read_json_object(path)
    if not stored_values or not check_machine_file(path, enforce=True, command="--provision-secrets"):
        return {}
    values: Dict[str, str] = {}
    for name, stored in stored_values.items():
        if not isinstance(stored, str) or not stored:
            continue
        if not stored.startswith(MACHINE_PREFIX):
            values[name] = stored       # Quản trị viên sửa tay, ghi dạng thường: vẫn dùng được
            continue
        try:
            values[name] = unprotect_machine_text(stored)
        except MachineConfigError:
            logger.warning("Không giải mã được khóa %s trong kho của máy (tệp chép từ máy khác?)", name)
    return values


def write_machine_secrets(values: Mapping[str, str], *, replace: bool = False,
                          path: Optional[Path] = None, restrict_access: bool = True) -> Path:
    """
    Ghi các khóa vào kho của MÁY (cần chạy bằng quyền Administrator). Giá trị được mã hóa DPAPI phạm vi
    máy: mọi tài khoản Windows trên máy này dùng được, chép tệp sang máy khác thì không giải mã được.
    replace=False: giữ các khóa đang có, chỉ thêm/ghi đè các khóa trong `values`. Kho đang có mà không do
    quản trị viên tạo ra thì KHÔNG được giữ lại (xem _machine_values).
    restrict_access=False chỉ dùng trong kiểm thử: không đổi quyền, không đổi chủ sở hữu của thư mục tạm.
    """
    path = Path(path) if path else machine_store_path()
    stored: Dict[str, Any] = {}
    if not replace and os.path.lexists(path):
        if is_trusted_file(path):
            stored = {key: item for key, item in _read_json_object(path, strict=True).items()
                      if isinstance(item, str)}
        else:
            # Tệp đang có do người dùng thường đặt sẵn: không gộp các khóa của họ vào kho do quản trị viên ghi
            _print(f"CẢNH BÁO: {path} đang có nhưng không do quản trị viên tạo ra. "
                   "Các khóa trong tệp đó bị bỏ, kho được ghi mới hoàn toàn.")
    for name, value in values.items():
        check_name(name)
        if not isinstance(value, str) or not value:
            raise SecretStoreError(f"Giá trị của khóa {name} không được để trống.")
        try:
            stored[name] = protect_machine_text(value)
        except (StoreError, OSError) as exc:
            raise SecretStoreError(f"Windows không mã hóa được khóa {name} (DPAPI phạm vi máy): {exc}") from exc
    try:
        if restrict_access:
            # Khóa thư mục TRƯỚC khi ghi: người dùng thường chỉ đọc được, không sửa/thay được tệp
            prepare_machine_folder(path.parent)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
        if restrict_access:
            set_admin_owner(path)       # dấu hiệu "do quản trị viên tạo ra" mà _machine_values() kiểm tra
    except (OSError, MachineConfigError) as exc:
        raise SecretStoreError(
            f"Không ghi được kho khóa của máy {path}: {exc}. Hãy chạy bằng quyền Administrator.") from exc
    return path


def remove_machine_secrets(names: Optional[Iterable[str]] = None, *, path: Optional[Path] = None,
                           restrict_access: bool = True) -> int:
    """Xóa các khóa `names` khỏi kho của máy (None = xóa cả tệp). Trả về số khóa đã xóa."""
    path = Path(path) if path else machine_store_path()
    if names is None:
        stored = _read_json_object(path)        # tệp hỏng vẫn xóa được: chỉ đọc để đếm số khóa
        try:
            path.unlink()
        except FileNotFoundError:
            return 0
        except OSError as exc:
            raise SecretStoreError(f"Không xóa được {path}: {exc}. Hãy chạy bằng quyền Administrator.") from exc
        return len(stored)
    if os.path.lexists(path) and not is_trusted_file(path):
        # Xóa vài khóa nghĩa là GHI LẠI tệp bằng quyền quản trị viên: các khóa còn lại do người khác đặt sẵn
        # sẽ thành "do quản trị viên tạo ra". Vì vậy không sửa tệp này, chỉ cho xóa cả tệp
        raise SecretStoreError(
            f"Kho khóa của máy {path} không do quản trị viên tạo ra nên không sửa từng khóa được. "
            "Hãy xóa cả kho (--remove-machine-secrets, không nêu tên khóa) rồi cấp lại bằng --provision-secrets.")
    stored = _read_json_object(path, strict=True)   # tệp hỏng: báo lỗi, không ghi đè bằng kho rỗng
    removed = [name for name in names if name in stored]
    if removed:
        for name in removed:
            del stored[name]
        try:
            atomic_write(path, json.dumps(stored, ensure_ascii=False, indent=2).encode("utf-8"))
            if restrict_access:
                set_admin_owner(path)   # tệp vừa ghi lại là tệp mới: đặt lại chủ sở hữu như lúc cấp
        except (OSError, MachineConfigError) as exc:
            raise SecretStoreError(f"Không ghi được {path}: {exc}. Hãy chạy bằng quyền Administrator.") from exc
    return len(removed)


# ---------------------------------------------------------------------------
# Nguồn 4: kho nhúng trong exe (làm rối)
# ---------------------------------------------------------------------------

def _embedded_module():
    """
    Module core/_embedded_secrets.py nếu có, ngược lại None.
    Phải viết lệnh import trực tiếp (không dùng importlib với chuỗi) để PyInstaller nhìn thấy và
    đóng gói module này vào exe.
    """
    try:
        from core import _embedded_secrets  # pylint: disable=import-outside-toplevel,no-name-in-module
    except ImportError:
        return None
    return _embedded_secrets


def _embedded_values() -> Dict[str, str]:
    """Các khóa nhúng trong chương trình (giải mã trong bộ nhớ). Không có hoặc hỏng -> {}."""
    module = _embedded_module()
    if module is None:
        return {}
    try:
        values = unseal(module.BLOB, bytes.fromhex(module.KEY))
    except (AttributeError, ValueError) as exc:     # EmbeddedConfigError là một ValueError
        logger.error("Kho khóa nhúng trong chương trình bị hỏng: %s", exc)
        return {}
    return {name: value for name, value in values.items() if isinstance(value, str) and value}


def embedded_names() -> List[str]:
    """Tên các khóa đang nhúng (không giải mã, không lộ giá trị)."""
    module = _embedded_module()
    return sorted(str(name) for name in getattr(module, "NAMES", ())) if module is not None else []


_TEMPLATE = '''"""
TỆP SINH TỰ ĐỘNG bởi tools/embed_secrets.py   ({created})
Chứa các khóa bí mật đã mã hóa để nhúng vào exe. KHÔNG sửa tay.
KHÔNG đưa lên git (đã có trong .gitignore). Xóa: đặt ACTION = "remove" trong tools/embed_secrets.py rồi chạy tệp đó
"""
KEY = "{key}"
BLOB = "{blob}"
NAMES = {names}
'''


def create_embedded_secrets(values: Mapping[str, str], *, target: Optional[Path] = None) -> Path:
    """
    Mã hóa các khóa bằng một khóa ngẫu nhiên mới rồi ghi module nhúng (chạy trên máy lập trình,
    TRƯỚC khi đóng gói exe). Ghi đè tệp cũ: `values` phải là TOÀN BỘ các khóa muốn nhúng.
    """
    target = Path(target) if target else EMBEDDED_FILE
    payload: Dict[str, str] = {}
    for name, value in values.items():
        check_name(name)
        if not isinstance(value, str) or not value:
            raise SecretStoreError(f"Giá trị của khóa {name} không được để trống.")
        payload[name] = value
    if not payload:
        raise SecretStoreError("Chưa có khóa nào để nhúng.")
    key = secrets.token_bytes(32)
    blob = seal(payload, key)
    if unseal(blob, key) != payload:        # Tự kiểm: giải mã lại phải ra đúng những gì vừa mã hóa
        raise SecretStoreError("Mã hóa kho khóa nhúng không khớp khi kiểm tra lại; chưa ghi tệp nào.")
    text = _TEMPLATE.format(created=datetime.now().strftime("%Y-%m-%d %H:%M"), key=key.hex(),
                            blob=blob, names=repr(tuple(sorted(payload))))
    target.write_text(text, encoding="utf-8", newline="\r\n")
    return target


def remove_embedded_secrets(target: Optional[Path] = None) -> bool:
    """Xóa module nhúng. Trả True nếu có tệp để xóa."""
    target = Path(target) if target else EMBEDDED_FILE
    try:
        target.unlink()
        return True
    except FileNotFoundError:
        return False


# ---------------------------------------------------------------------------
# Đọc khóa (dùng trong phần mềm)
# ---------------------------------------------------------------------------

def _lookup(name: str, include_env: bool = True) -> Tuple[str, str]:
    """(giá trị, nguồn) của khóa `name`; không nguồn nào có -> ("", ""). include_env=False: bỏ qua nguồn 1."""
    check_name(name)
    value = env_secret(name) if include_env else ""
    if value:
        return value, SOURCE_ENV
    for source, loader in ((SOURCE_USER, _user_values), (SOURCE_MACHINE, _machine_values),
                           (SOURCE_EMBEDDED, _embedded_values)):
        try:
            value = loader().get(name, "")
        except (OSError, ValueError, EmbeddedConfigError) as exc:
            logger.warning("Bỏ qua nguồn khóa bí mật '%s': %s", source, exc)
            continue
        if value:
            return value, source
    return "", ""


def get_secret(name: str, default: str = "", *, include_env: bool = True) -> str:
    """
    Giá trị của khóa bí mật `name` theo thứ tự ưu tiên: .env -> kho người dùng -> kho của máy -> kho nhúng.
    Không nguồn nào có thì trả `default`. Giá trị chỉ nằm trong bộ nhớ: đừng ghi nó vào log hay tệp.
    include_env=False: chỉ tìm trong ba kho (dùng khi nơi gọi đã tự đọc biến môi trường, ví dụ email_service).
    """
    value, _source = _lookup(name, include_env)
    return value or default


def has_secret(name: str) -> bool:
    """Khóa `name` đã được cấp ở một nguồn nào đó chưa."""
    return bool(_lookup(name)[0])


def secret_source(name: str) -> str:
    """Nguồn đang cung cấp khóa `name`: "env", "user", "machine", "embedded" hoặc "" (chưa cấp)."""
    return _lookup(name)[1]


def describe(names: Iterable[str]) -> List[Tuple[str, str]]:
    """[(tên khóa, mô tả nguồn)] để in ra khi kiểm tra cấu hình. KHÔNG bao giờ trả giá trị của khóa."""
    result = []
    for name in names:
        source = secret_source(name)
        result.append((name, SOURCE_LABELS.get(source, "CHƯA ĐƯỢC CẤP")))
    return result
