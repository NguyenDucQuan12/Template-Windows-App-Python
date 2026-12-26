"""
Cấu trúc kết nối cơ sở dữ liệu của ứng dụng.

Toàn bộ thông số kết nối được gom vào MỘT đối tượng `DatabaseSettings`. Trong mã nguồn KHÔNG có
tài khoản hay mật khẩu nào: chúng chỉ tồn tại trên từng máy, ở các nguồn sau (nguồn trên ghi đè
nguồn dưới):

  1. Biến môi trường / tệp .env đặt cạnh chương trình (xem core/env.py và tệp .env.example):
     DB_PASSWORD có thể viết dạng đã mã hóa "dpapi:..." (tạo bằng: python -m utils.secret_box).

  2. Tệp của TỪNG MÁY:  %APPDATA%/<APP_FOLDER_DATA>/data/database.json
     Do hộp thoại "Cấu hình kết nối cơ sở dữ liệu" của chương trình ghi ra (tự mở ở lần chạy đầu
     tiên, hoặc từ liên kết trên màn hình đăng nhập). Mật khẩu trong tệp được mã hóa bằng Windows
     DPAPI; nếu ai đó sửa tay và viết mật khẩu dạng thường thì lần chạy kế tiếp nó tự được mã hóa.

  2a. Cấu hình NHÚNG SẴN TRONG EXE (tùy chọn 2 - client chỉ tải exe về là dùng, không hỏi gì):
     tạo trên máy lập trình trước khi đóng gói bằng
        tools/embed_db_config.py   (sửa khối THÔNG SỐ ở đầu tệp rồi chạy; xem docs/HUONG_DAN_KHOA_BI_MAT.md)
    Không có cấu hình nhúng -> tùy chọn 1: hộp thoại hỏi người dùng ở lần chạy đầu rồi lưu vào
     tệp của từng máy (mục 2).

  2b. Tệp DÙNG CHUNG CHO CẢ MÁY:  %PROGRAMDATA%/<APP_FOLDER_DATA>/database.json  (tùy chọn)
     Do quản trị viên tạo bằng lệnh  DucQuan.exe --provision-db <tệp nguồn> [--lock]
     (xem services/db_machine_config.py). Mật khẩu mã hóa DPAPI phạm vi MÁY nên mọi tài khoản
     Windows trên máy tự kết nối được mà KHÔNG cần biết mật khẩu. Có "locked": true thì tệp của
     từng người dùng (mục 2) bị bỏ qua.
  3. Tệp MẶC ĐỊNH đi kèm chương trình:  <thư mục cài đặt hoặc dự án>/data/database.json  (tùy chọn)
     Chỉ dùng cho thông tin KHÔNG bí mật để đỡ phải nhập trên từng máy, ví dụ:
        { "server": "MAYCHU\\\\SQLEXPRESS", "database": "DucQuanApp", "auth_mode": "windows" }
     Mật khẩu ghi trong tệp này luôn BỊ BỎ QUA (tệp có thể bị đóng gói vào exe hoặc đưa lên git).
  4. Giá trị mặc định của dự án mẫu: máy chủ localhost, cơ sở dữ liệu DucQuanApp.

Chưa có nguồn 1-3 nào -> `load()` ném DatabaseNotConfiguredError và chương trình mở hộp thoại cấu hình.

Cách dùng (xem main.run_app):

    settings = DatabaseSettings.load()
    database = MyDatabase.from_settings(settings)      # tạo MỘT lần, truyền cho mọi trang

Phân biệt hai loại kết nối trong dự án:
- `MyDatabase` (services/database_service.py): CSDL của chính ứng dụng (tài khoản, phiên đăng nhập).
  Mỗi thao tác mượn một connection từ ODBC pool, số connection đồng thời bị giới hạn bằng semaphore.
- `SqlServerSession` (services/sql_server_session.py): kết nối quản trị tới máy chủ SQL bất kỳ do
  người dùng nhập ở trang "Cơ sở dữ liệu" (sao lưu, khôi phục, kiểm tra...).
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union

from core.env import decode_secret, load_env_files
from core.paths import data_path, shipped_data_path
from services import db_embedded_config, db_machine_config
from utils.constants import FILE_PATH
from utils.secret_box import SecretUnavailableError, load_protected_json, save_protected_json

logger = logging.getLogger(__name__)

_SECRET_PURPOSE = "DatabaseConfig"
_SECRET_FIELDS = ("password",)
_TRUE_VALUES = {"1", "true", "yes", "y", "on"}
_FALSE_VALUES = {"0", "false", "no", "n", "off"}


class DatabaseConfigError(ValueError):
    """Thông số kết nối cơ sở dữ liệu không hợp lệ (thông báo hiển thị được cho người dùng)."""


class DatabaseNotConfiguredError(DatabaseConfigError):
    """Máy này chưa được cấu hình kết nối cơ sở dữ liệu (lần chạy đầu tiên)."""


@dataclass(frozen=True)
class DatabaseSettings:
    """Thông số kết nối tới cơ sở dữ liệu của ứng dụng."""

    server: str = "localhost"
    database: str = "DucQuanApp"
    auth_mode: str = "sql"                                       # "sql" hoặc "windows"
    username: Optional[str] = None                               # Không có mặc định: nhập trên từng máy
    password: Optional[str] = field(default=None, repr=False)    # Không bao giờ nằm trong mã nguồn
    driver: Optional[str] = None                                 # None = ODBC Driver mới nhất trên máy
    trust_server_certificate: bool = True
    connect_timeout: int = 5                                     # giây chờ thiết lập kết nối
    query_timeout: int = 15                                      # giây chờ một truy vấn
    max_concurrent_connections: int = 4                          # số connection đồng thời tối đa
    acquire_timeout: float = 10                                  # giây chờ tới lượt dùng connection
    application_name: str = "DucQuanApp"                         # hiện ở program_name trên SQL Server

    # ------------------------------------------------------------------ kiểm tra
    def validated(self) -> "DatabaseSettings":
        """Trả về chính nó nếu hợp lệ, ngược lại ném DatabaseConfigError."""
        if not isinstance(self.server, str) or not self.server.strip():
            raise DatabaseConfigError("Thiếu tên máy chủ SQL Server (server)")
        if not isinstance(self.database, str) or not self.database.strip():
            raise DatabaseConfigError("Thiếu tên cơ sở dữ liệu (database)")
        if self.auth_mode not in ("sql", "windows"):
            raise DatabaseConfigError("auth_mode phải là 'sql' hoặc 'windows'")
        if self.auth_mode == "sql" and (not self.username or not self.password):
            raise DatabaseConfigError(
                "Chế độ đăng nhập SQL cần cả tên đăng nhập và mật khẩu (chưa được cấu hình trên máy này)")
        for name in ("connect_timeout", "query_timeout", "max_concurrent_connections"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:  # pylint: disable=unidiomatic-typecheck
                raise DatabaseConfigError(f"{name} phải là số nguyên dương")
        if not isinstance(self.acquire_timeout, (int, float)) or self.acquire_timeout <= 0:
            raise DatabaseConfigError("acquire_timeout phải là số dương")
        return self

    def to_database_kwargs(self) -> Dict[str, Any]:
        """Tham số để khởi tạo MyDatabase(**kwargs)."""
        use_sql_login = self.auth_mode == "sql"
        return {
            "server_name": self.server,
            "database_name": self.database,
            "user_name": self.username if use_sql_login else "",
            "password": self.password if use_sql_login else None,
            "connect_timeout": self.connect_timeout,
            "query_timeout": self.query_timeout,
            "trust_server_certificate": self.trust_server_certificate,
            "max_concurrent_connections": self.max_concurrent_connections,
            "acquire_timeout": self.acquire_timeout,
            "driver": self.driver,
            "application_name": self.application_name,
        }

    # ------------------------------------------------------------------- nạp/lưu
    @staticmethod
    def local_config_path() -> Path:
        """Tệp cấu hình của máy này (trong %APPDATA%), nơi hộp thoại cấu hình ghi thông số."""
        return data_path(FILE_PATH["DATABASE_CONFIG"], for_write=True)

    @classmethod
    def load(cls, config_path: Union[str, os.PathLike, None] = None,
             environ: Optional[Mapping[str, str]] = None) -> "DatabaseSettings":
        """
        Nạp thông số theo thứ tự ưu tiên: biến môi trường > tệp của máy > tệp mặc định đi kèm.
        Ném DatabaseNotConfiguredError nếu máy chưa được cấu hình, DatabaseConfigError nếu thông số
        không hợp lệ.
        """
        settings, problem = cls.load_draft(config_path, environ)
        if problem is not None:
            raise problem
        return settings

    @classmethod
    def load_draft(cls, config_path: Union[str, os.PathLike, None] = None,
                   environ: Optional[Mapping[str, str]] = None,
                   machine_path: Union[str, os.PathLike, None] = None,
                   ) -> Tuple["DatabaseSettings", Optional[DatabaseConfigError]]:
        """
        Như load() nhưng KHÔNG ném lỗi: trả về (thông số đọc được, lỗi hoặc None).
        Dùng cho hộp thoại cấu hình để điền sẵn những gì đã có kể cả khi cấu hình chưa đủ/chưa đúng.

        - config_path: chỉ định trực tiếp tệp của máy (dùng trong kiểm thử); khi đó bỏ qua tệp mặc định
          và tệp dùng chung (trừ khi truyền machine_path).
        - environ: bảng biến môi trường thay cho os.environ (dùng trong kiểm thử).
        - machine_path: chỉ định tệp dùng chung cho cả máy (mặc định %PROGRAMDATA%, dùng trong kiểm thử).
        """
        problems: List[DatabaseConfigError] = []
        values: Dict[str, Any] = {}
        configured = False

        if config_path:
            local_path = Path(config_path)
        else:
            local_path = cls.local_config_path()
            shipped_path = shipped_data_path(FILE_PATH["DATABASE_CONFIG"])
            if shipped_path is not None and not _same_file(shipped_path, local_path):
                shipped = _read_config_file(shipped_path, problems, shipped=True)
                configured = configured or bool(shipped)
                values.update(shipped)
            if machine_path is None:
                machine_path = db_machine_config.machine_config_path()

        locked = False
        # Tùy chọn 2: cấu hình nhúng sẵn trong exe lúc đóng gói (services/db_embedded_config.py).
        # Không có thì bỏ qua -> tùy chọn 1 (hộp thoại hỏi người dùng). Kiểm thử truyền config_path
        # nên không bị ảnh hưởng bởi cấu hình nhúng trên máy lập trình.
        if not config_path:
            embedded, locked = _read_embedded(problems)
            configured = configured or bool(embedded)
            values.update(embedded)

        # Tệp dùng chung cho cả máy (do quản trị viên cấp bằng --provision-db): ghi đè cấu hình nhúng
        if machine_path is not None:
            machine, machine_locked = _read_machine_file(Path(machine_path), problems)
            locked = locked or machine_locked
            configured = configured or bool(machine)
            values.update(machine)

        # Tệp của từng người dùng: bị bỏ qua khi quản trị viên đã KHÓA cấu hình chung
        if locked:
            logger.info("Cấu hình kết nối CSDL do quản trị viên khóa: bỏ qua %s", local_path)
        else:
            local = _read_config_file(local_path, problems, shipped=False)
            configured = configured or bool(local)
            values.update(local)

        # Biến môi trường / .env: người dùng tự đặt được nên cũng bị bỏ qua khi cấu hình chung bị khóa
        if not locked:
            if environ is None:
                load_env_files()
                environ = os.environ
            from_environment = _read_environment(environ, problems)
            configured = configured or bool(from_environment)
            values.update(from_environment)

        try:
            settings = replace(cls(), **values)
        except TypeError as exc:
            return cls(), DatabaseConfigError(f"Thông số kết nối không hợp lệ: {exc}")

        if problems:
            return settings, problems[0]
        if not configured:
            return settings, DatabaseNotConfiguredError(
                "Máy này chưa được cấu hình kết nối cơ sở dữ liệu.")
        try:
            settings.validated()
        except DatabaseConfigError as exc:
            return settings, exc
        return settings, None

    def save(self, config_path: Union[str, os.PathLike, None] = None) -> Path:
        """
        Ghi thông số ra tệp cấu hình của máy (mật khẩu được mã hóa bằng DPAPI). Trả về đường dẫn tệp.
        Ném DatabaseConfigError nếu thông số không hợp lệ, OSError nếu không ghi được tệp.
        """
        path = Path(config_path) if config_path else self.local_config_path()
        payload = asdict(self.validated())
        if self.auth_mode != "sql":
            # Đăng nhập bằng tài khoản Windows: không lưu tên/mật khẩu SQL còn sót lại
            payload["username"] = None
            payload["password"] = None
        save_protected_json(path, payload, _SECRET_FIELDS, _SECRET_PURPOSE)
        return path


_FIELD_TYPES = {
    "server": str, "database": str, "auth_mode": str, "username": str, "password": str,
    "driver": str, "application_name": str, "trust_server_certificate": bool,
    "connect_timeout": int, "query_timeout": int, "max_concurrent_connections": int,
    "acquire_timeout": float,
}

_ENVIRONMENT_NAMES = {
    "DB_SERVER": "server", "DB_NAME": "database", "DB_AUTH_MODE": "auth_mode",
    "DB_USER": "username", "DB_PASSWORD": "password", "DB_DRIVER": "driver",
    "DB_TRUST_SERVER_CERTIFICATE": "trust_server_certificate",
    "DB_CONNECT_TIMEOUT": "connect_timeout", "DB_QUERY_TIMEOUT": "query_timeout",
    "DB_MAX_CONNECTIONS": "max_concurrent_connections", "DB_ACQUIRE_TIMEOUT": "acquire_timeout",
    "DB_APPLICATION_NAME": "application_name",
}


def environment_overrides(environ: Optional[Mapping[str, str]] = None) -> List[str]:
    """
    Tên các biến môi trường DB_* đang được đặt (kể cả trong tệp .env). Những biến này được ưu tiên
    hơn tệp cấu hình của máy, nên hộp thoại cấu hình dùng danh sách này để nhắc người dùng.
    """
    if environ is None:
        load_env_files()
        environ = os.environ
    return [variable for variable in _ENVIRONMENT_NAMES if environ.get(variable)]


def _same_file(first: Path, second: Path) -> bool:
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))


def _convert(name: str, value: Any) -> Any:
    """Ép kiểu một giá trị đọc từ tệp/biến môi trường về đúng kiểu của trường `name`."""
    expected = _FIELD_TYPES[name]
    if value is None:
        return None
    try:
        if expected is bool:
            if isinstance(value, bool):
                return value
            text = str(value).strip().lower()
            if text in _TRUE_VALUES:
                return True
            if text in _FALSE_VALUES:
                return False
            raise ValueError(value)
        if expected is int:
            if isinstance(value, bool):
                raise ValueError(value)
            return int(str(value).strip())
        if expected is float:
            if isinstance(value, bool):
                raise ValueError(value)
            return float(str(value).strip())
        return str(value)
    except (TypeError, ValueError) as exc:
        # Không đưa giá trị vào thông báo nếu đó là mật khẩu
        shown = "***" if name == "password" else repr(value)
        raise DatabaseConfigError(f"Giá trị của '{name}' không hợp lệ: {shown}") from exc


def _convert_all(raw: Mapping[str, Any], problems: List[DatabaseConfigError]) -> Dict[str, Any]:
    """Ép kiểu các trường đã biết; trường sai kiểu được ghi vào `problems` và bỏ qua."""
    values: Dict[str, Any] = {}
    for name in _FIELD_TYPES:
        if raw.get(name) is None:
            continue
        try:
            values[name] = _convert(name, raw[name])
        except DatabaseConfigError as exc:
            problems.append(exc)
    if values.get("auth_mode"):
        values["auth_mode"] = values["auth_mode"].strip().lower()
    return values


def _read_environment(environ: Mapping[str, str],
                      problems: List[DatabaseConfigError]) -> Dict[str, Any]:
    raw: Dict[str, Any] = {}
    for variable, name in _ENVIRONMENT_NAMES.items():
        value = environ.get(variable)
        if value is None or value == "":
            continue
        if name == "password":
            # Chấp nhận DB_PASSWORD=dpapi:... (tạo bằng python -m utils.secret_box)
            value = decode_secret(value, variable)
            if value is None:
                problems.append(DatabaseConfigError(
                    "Không giải mã được DB_PASSWORD trong tệp .env (được mã hóa trên máy hoặc tài "
                    "khoản Windows khác). Hãy tạo lại bằng: python -m utils.secret_box"))
                continue
        raw[name] = value
    return _convert_all(raw, problems)


def settings_from_mapping(raw: Mapping[str, Any]) -> DatabaseSettings:
    """
    Tạo DatabaseSettings đã kiểm tra từ một dict (ví dụ tệp nguồn của lệnh --provision-db).
    Ném DatabaseConfigError nếu sai kiểu hoặc thiếu thông số bắt buộc.
    """
    problems: List[DatabaseConfigError] = []
    values = _convert_all(raw, problems)
    if problems:
        raise problems[0]
    return replace(DatabaseSettings(), **values).validated()


def configuration_locked() -> bool:
    """
    Người dùng có bị cấm tự cấu hình kết nối không: cấu hình nhúng trong exe hoặc cấu hình chung
    của máy được tạo với --lock. Màn hình đăng nhập dùng hàm này để ẩn liên kết cấu hình.
    """
    return (db_embedded_config.is_embedded_config_locked()
            or db_machine_config.is_machine_config_locked())


def _read_embedded(problems: List[DatabaseConfigError]) -> Tuple[Dict[str, Any], bool]:
    """Đọc cấu hình nhúng trong exe. Trả về (thông số, có bị khóa không)."""
    try:
        raw = db_embedded_config.load_embedded_config()
    except db_embedded_config.EmbeddedConfigError as exc:
        problems.append(DatabaseConfigError(f"{exc}. Hãy tải lại bản cài đặt phần mềm."))
        return {}, db_embedded_config.is_embedded_config_locked()
    if not raw:
        return {}, False
    return _convert_all(raw, problems), bool(raw.get(db_embedded_config.LOCK_FIELD))


def _read_machine_file(path: Path, problems: List[DatabaseConfigError]) -> Tuple[Dict[str, Any], bool]:
    """
    Đọc tệp dùng chung cho cả máy. Trả về (thông số, có bị khóa không).
    Lỗi đọc/giải mã được ghi vào `problems` -> phần mềm mở hộp thoại cấu hình kèm lời nhắc.
    """
    try:
        raw = db_machine_config.read_machine_config(path)
    except db_machine_config.MachineSecretError as exc:
        problems.append(DatabaseConfigError(str(exc)))
        # Vẫn dùng các thông số không bí mật để điền sẵn hộp thoại
        locked = db_machine_config.is_machine_config_locked(path)
        try:
            with open(path, "r", encoding="utf-8-sig") as stream:
                raw = json.load(stream)
            raw.pop("password", None)
        except (OSError, ValueError, AttributeError):
            return {}, locked
        return _convert_all(raw, problems), locked
    except db_machine_config.MachineConfigError as exc:
        problems.append(DatabaseConfigError(str(exc)))
        return {}, False
    if not raw:
        return {}, False
    return _convert_all(raw, problems), bool(raw.get(db_machine_config.LOCK_FIELD))


def _read_config_file(path: Path, problems: List[DatabaseConfigError], *,
                      shipped: bool) -> Dict[str, Any]:
    """
    Đọc một tệp database.json.
    - shipped=False: tệp của máy; mật khẩu dạng thường được mã hóa lại ngay trong tệp.
    - shipped=True : tệp mặc định đi kèm chương trình; mật khẩu (nếu ai đó lỡ ghi vào) bị bỏ qua.
    """
    try:
        if shipped:
            raw = load_protected_json(path, (), _SECRET_PURPOSE, encrypt_in_place=False)
        else:
            raw = load_protected_json(path, _SECRET_FIELDS, _SECRET_PURPOSE)
    except SecretUnavailableError:
        problems.append(DatabaseConfigError(
            "Không giải mã được mật khẩu đã lưu (tệp cấu hình được tạo trên máy hoặc tài khoản "
            "Windows khác). Hãy nhập lại mật khẩu kết nối cơ sở dữ liệu."))
        # Vẫn dùng các thông số còn lại để điền sẵn vào hộp thoại cấu hình
        try:
            raw = load_protected_json(path, (), _SECRET_PURPOSE, encrypt_in_place=False)
        except (OSError, ValueError):
            return {}
        raw.pop("password", None)
    except (OSError, ValueError) as exc:
        problems.append(DatabaseConfigError(
            f"Không đọc được tệp cấu hình cơ sở dữ liệu {path}: {exc}"))
        return {}

    if shipped and raw.get("password"):
        logger.warning(
            "Bỏ qua mật khẩu ghi trong tệp mặc định %s: tệp này có thể bị đóng gói vào exe hoặc "
            "đưa lên git. Hãy xóa mật khẩu khỏi tệp và nhập trên từng máy.", path)
        raw.pop("password", None)
    return _convert_all(raw, problems)
