"""
Gửi email qua SMTP (Gmail / Outlook / máy chủ mail nội bộ).

CẤU HÌNH
--------
Trong mã nguồn KHÔNG có tài khoản hay mật khẩu nào. Thông số được nạp theo thứ tự ưu tiên
(nguồn trên ghi đè nguồn dưới):

  1. Biến môi trường / tệp .env cạnh chương trình (xem core/env.py và tệp .env.example):
        EMAIL_SERVICES=gmail | outlook | internal
        EMAIL_SENDER=dia-chi-gui@congty.com
        PASSWORD_EMAIL_SENDER=...   Gmail: "Mật khẩu ứng dụng" 16 ký tự (không phải mật khẩu tài khoản).
                                    Có thể viết dạng đã mã hóa dpapi:... (python -m utils.secret_box)
        SMTP_HOST=...  SMTP_PORT=...   Bắt buộc với internal; gmail/outlook đã có sẵn giá trị chuẩn.
     Tùy chọn:
        SMTP_SECURITY=auto | starttls | ssl | none   auto: cổng 465 dùng SSL, cổng khác dùng STARTTLS
                                                     nếu máy chủ hỗ trợ
        SMTP_USERNAME=...           Tên đăng nhập SMTP nếu khác địa chỉ gửi
        SMTP_VERIFY_TLS=1 | 0       0 = chấp nhận chứng chỉ tự ký của máy chủ mail nội bộ
        SMTP_TIMEOUT=20             Giây chờ máy chủ mail phản hồi
        EMAIL_SENDER_NAME=...       Tên hiển thị của người gửi
        EMAIL_MAX_ATTACHMENT_MB=25  Tổng dung lượng tệp đính kèm tối đa
  2. Tệp của từng máy  %APPDATA%/<APP_FOLDER_DATA>/data/email.json  với các khóa: service, sender,
     password, host, port, security, username, sender_name, verify_tls, timeout, max_attachment_mb.
     Mật khẩu viết dạng thường được TỰ ĐỘNG mã hóa bằng Windows DPAPI ở lần đọc đầu tiên.
  3. Kho khóa bí mật (services/secret_store.py): cùng tên với các biến ở mục 1, do người phát hành nhúng
     sẵn vào exe (tools/embed_secrets.py) hoặc quản trị viên cấp cho máy (<exe> --provision-secrets).
     Đây là cách để người dùng cuối gửi được thư mà KHÔNG cần biết mật khẩu hộp thư.
  4. Tệp mặc định đi kèm chương trình  data/email.json  (chỉ thông tin không bí mật; mật khẩu ghi
     trong tệp này bị bỏ qua vì tệp có thể bị đóng gói vào exe hoặc đưa lên git).

Kiểm tra cấu hình và gửi thư thử:

    cd src
    python -m services.email_service                      (chỉ thử kết nối + đăng nhập)
    python -m services.email_service --to ban@congty.com  (gửi một thư thử)

----------------------------------
- Chưa cấu hình thì bản cũ báo ngay "chưa cấu hình" kèm tên biến còn thiếu.
- Tự chọn SSL/STARTTLS theo cổng.
- STARTTLS không kiểm tra chứng chỉ máy chủ (kẻ đứng giữa đọc được mật khẩu). Có kiểm tra;
  máy chủ nội bộ dùng chứng chỉ tự ký thì đặt SMTP_VERIFY_TLS=0. Mật khẩu không bao giờ được gửi
  qua kết nối không mã hóa (trừ khi chủ động đặt SMTP_SECURITY=none).
- Chỉ thử lại với lỗi TẠM THỜI (mất kết nối, máy chủ bận); lỗi vĩnh viễn dừng ngay và nêu rõ lý do.
- Các hàm gửi theo mẫu luôn trả về True/False; thêm tham số wait=True để gửi đồng bộ và nhận lý do thất bại (EmailResult.error).
- Nhận danh sách hoặc chuỗi ngăn cách bằng dấu ; hoặc , và có thêm CC/BCC, nhiều tệp đính kèm.
- Một luồng nền duy nhất gửi lần lượt các thư trong hàng đợi.
"""
from __future__ import annotations

import datetime
import functools
import html
import logging
import mimetypes
import os
import queue
import re
import smtplib
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from core.env import decode_secret, load_env_files
from core.paths import data_path, shipped_data_path
from utils.constants import FILE_PATH
from utils.secret_box import SecretUnavailableError, load_protected_json


logger = logging.getLogger(__name__)

MAX_RETRY_ATTEMPTS = 3              # Số lần thử tối đa với lỗi TẠM THỜI (mất kết nối, máy chủ bận)
RETRY_DELAYS_SECONDS = (2, 6)       # Thời gian chờ trước lần thử thứ 2 và thứ 3
DEFAULT_TIMEOUT_SECONDS = 20        # Quá thời gian này mà máy chủ mail không phản hồi thì coi như lỗi
DEFAULT_MAX_ATTACHMENT_MB = 25      # Gmail/Outlook giới hạn khoảng 25 MB cho cả thư
SUPPORTED_SERVICES = ("gmail", "outlook", "internal")
SUPPORTED_SECURITY = ("auto", "starttls", "ssl", "none")

# Thông số chuẩn của từng dịch vụ (dùng khi không khai báo SMTP_HOST / SMTP_PORT)
_SERVICE_PRESETS = {
    "gmail": ("smtp.gmail.com", 587),
    "outlook": ("smtp.office365.com", 587),
}
_SECRET_PURPOSE = "EmailConfig"
_SECRET_FIELDS = ("password",)
_EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9_.+%'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
_ADDRESS_SEPARATORS = re.compile(r"[;,]")

AddressList = Union[str, Iterable[str], None]
PathList = Union[str, os.PathLike, Iterable[Union[str, os.PathLike]], None]


class EmailError(Exception):
    """Lỗi gửi email, mang thông báo tiếng Việt hiển thị được cho người dùng."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable      # True: lỗi tạm thời, thử lại có thể thành công


@dataclass(frozen=True)
class EmailResult:
    """Kết quả gửi một thư. Dùng được như True/False; `error` chứa lý do khi thất bại."""

    success: bool
    error: str = ""
    refused: Dict[str, str] = field(default_factory=dict)   # Người nhận bị máy chủ từ chối -> lý do
    attempts: int = 0

    def __bool__(self) -> bool:
        return self.success


@dataclass(frozen=True)
class EmailSettings:
    """Thông số gửi email của máy này."""

    service: str = "internal"                 # gmail | outlook | internal
    sender: str = ""                          # Địa chỉ gửi
    password: str = field(default="", repr=False)
    host: str = ""
    port: int = 0
    security: str = "auto"                    # auto | starttls | ssl | none
    username: str = ""                        # Tên đăng nhập SMTP nếu khác địa chỉ gửi
    sender_name: str = ""                     # Tên hiển thị của người gửi
    verify_tls: bool = True                   # Kiểm tra chứng chỉ của máy chủ mail
    timeout: float = DEFAULT_TIMEOUT_SECONDS
    max_attachment_mb: float = DEFAULT_MAX_ATTACHMENT_MB
    config_problem: str = field(default="", repr=False)   # Lỗi gặp phải khi đọc cấu hình

    # ------------------------------------------------------------------ nạp
    @classmethod
    def load(cls, environ: Optional[Mapping[str, str]] = None,
             config_path: Union[str, os.PathLike, None] = None) -> "EmailSettings":
        """
        Nạp cấu hình: biến môi trường/.env > tệp của máy > kho khóa bí mật > tệp mặc định đi kèm. Không ném lỗi:
        thiếu hay sai thông số thì `problem()` của kết quả trả về câu mô tả.
        """
        problems: List[str] = []
        values: Dict[str, Any] = {}
        if config_path:
            values.update(_read_email_file(Path(config_path), problems, shipped=False))
        else:
            local = data_path(FILE_PATH["EMAIL_CONFIG"], for_write=True)
            shipped = shipped_data_path(FILE_PATH["EMAIL_CONFIG"])
            if shipped is not None and os.path.normcase(str(shipped)) != os.path.normcase(str(local)):
                values.update(_read_email_file(shipped, problems, shipped=True))
            # Kho khóa bí mật (nhúng trong exe, cấp cho máy, hoặc của người dùng): xếp SAU tệp đi kèm và TRƯỚC
            # tệp riêng của máy, nên máy nào cần cấu hình khác vẫn ghi đè được bằng email.json hoặc .env
            values.update(_read_email_secret_store())
            values.update(_read_email_file(local, problems, shipped=False))
        if environ is None:
            load_env_files()
            environ = os.environ
        values.update(_read_email_environment(environ, problems))
        return cls._build(values, problems)

    @classmethod
    def _build(cls, values: Mapping[str, Any], problems: List[str]) -> "EmailSettings":
        """Ép kiểu, điền giá trị chuẩn theo dịch vụ và gom các lỗi cấu hình."""
        def text(name: str) -> str:
            value = values.get(name)
            return "" if value is None else str(value).strip()

        service = text("service").lower() or "internal"
        security = text("security").lower() or "auto"
        host = text("host")
        port = _to_number(values.get("port"), int, 0, "cổng SMTP (SMTP_PORT)", problems)
        if service in _SERVICE_PRESETS:
            preset_host, preset_port = _SERVICE_PRESETS[service]
            host = host or preset_host
            port = port or preset_port
        elif service == "internal" and host and not port:
            port = 25
        password = "" if values.get("password") is None else str(values.get("password"))
        if service == "gmail":
            # Google hiển thị mật khẩu ứng dụng thành 4 nhóm cách nhau bằng dấu cách
            password = password.replace(" ", "")
        verify = values.get("verify_tls")
        return cls(
            service=service,
            sender=text("sender"),
            password=password,
            host=host,
            port=port,
            security=security,
            username=text("username"),
            sender_name=text("sender_name"),
            verify_tls=True if verify is None else _to_flag(verify, True, "SMTP_VERIFY_TLS", problems),
            timeout=_to_number(values.get("timeout"), float, DEFAULT_TIMEOUT_SECONDS,
                               "thời gian chờ (SMTP_TIMEOUT)", problems) or DEFAULT_TIMEOUT_SECONDS,
            max_attachment_mb=_to_number(values.get("max_attachment_mb"), float,
                                         DEFAULT_MAX_ATTACHMENT_MB,
                                         "dung lượng đính kèm (EMAIL_MAX_ATTACHMENT_MB)",
                                         problems) or DEFAULT_MAX_ATTACHMENT_MB,
            config_problem="; ".join(problems),
        )

    def with_overrides(self, **overrides: Any) -> "EmailSettings":
        """Bản sao với một số thông số được thay (tham số truyền trực tiếp cho InternalEmailSender)."""
        values = {name: getattr(self, name) for name in (
            "service", "sender", "password", "host", "port", "security", "username", "sender_name",
            "verify_tls", "timeout", "max_attachment_mb")}
        if "service" in overrides and "host" not in overrides and "port" not in overrides:
            # Đổi dịch vụ thì máy chủ/cổng lấy theo dịch vụ mới nếu không chỉ định riêng
            values["host"], values["port"] = "", 0
        values.update(overrides)
        problems = [self.config_problem] if self.config_problem else []
        return self._build(values, problems)

    # --------------------------------------------------------------- kiểm tra
    @property
    def login_name(self) -> str:
        """Tên đăng nhập SMTP (mặc định là địa chỉ gửi)."""
        return self.username or self.sender

    def effective_security(self) -> str:
        """Cách mã hóa thực tế: 'ssl' (cổng 465), 'starttls' (bắt buộc), 'auto' hoặc 'none'."""
        if self.security == "auto":
            if self.port == 465:
                return "ssl"
            return "starttls" if self.service in _SERVICE_PRESETS else "auto"
        return self.security

    def problem(self) -> Optional[str]:
        """None nếu đủ thông số để gửi; ngược lại là câu mô tả điều còn thiếu/sai."""
        if self.config_problem:
            return f"Cấu hình email không hợp lệ: {self.config_problem}"
        if self.service not in SUPPORTED_SERVICES:
            return (f"Dịch vụ email '{self.service}' không được hỗ trợ "
                    "(EMAIL_SERVICES phải là gmail, outlook hoặc internal).")
        if self.security not in SUPPORTED_SECURITY:
            return f"SMTP_SECURITY '{self.security}' không hợp lệ (auto, starttls, ssl hoặc none)."
        missing = []
        if not self.sender:
            missing.append("EMAIL_SENDER (địa chỉ gửi)")
        if not self.host:
            missing.append("SMTP_HOST (máy chủ mail)")
        if not 0 < self.port < 65536:
            missing.append("SMTP_PORT (cổng)")
        if self.service in _SERVICE_PRESETS and not self.password:
            missing.append("PASSWORD_EMAIL_SENDER (mật khẩu)")
        if missing:
            return ("Chưa cấu hình gửi email: thiếu " + ", ".join(missing) + ". "
                    "Khai báo trong tệp .env cạnh chương trình (xem .env.example).")
        if not _EMAIL_PATTERN.match(self.sender):
            return f"Địa chỉ gửi (EMAIL_SENDER) không hợp lệ: {self.sender}"
        return None

    def describe(self) -> str:
        """Mô tả cấu hình để hiển thị/ghi log. KHÔNG chứa mật khẩu."""
        return (f"dịch vụ={self.service}, máy chủ={self.host or '(chưa đặt)'}:{self.port or '?'}, "
                f"mã hóa={self.effective_security()}, người gửi={self.sender or '(chưa đặt)'}, "
                f"mật khẩu={'đã đặt' if self.password else 'không có'}, "
                f"kiểm tra chứng chỉ={'có' if self.verify_tls else 'không'}")


_EMAIL_ENVIRONMENT_NAMES = {
    "EMAIL_SERVICES": "service", "EMAIL_SENDER": "sender", "PASSWORD_EMAIL_SENDER": "password",
    "SMTP_HOST": "host", "SMTP_PORT": "port", "SMTP_SECURITY": "security",
    "SMTP_USERNAME": "username", "SMTP_VERIFY_TLS": "verify_tls", "SMTP_TIMEOUT": "timeout",
    "EMAIL_SENDER_NAME": "sender_name", "EMAIL_MAX_ATTACHMENT_MB": "max_attachment_mb",
}
_EMAIL_FILE_FIELDS = tuple(_EMAIL_ENVIRONMENT_NAMES.values())


def _to_number(value: Any, kind: type, default: Any, label: str, problems: List[str]) -> Any:
    """Ép `value` về số; để trống thì dùng `default`, sai định dạng thì ghi vào `problems`."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        if isinstance(value, bool):
            raise ValueError(value)
        number = kind(str(value).strip())
        if number < 0:
            raise ValueError(value)
        return number
    except (TypeError, ValueError):
        problems.append(f"{label} không hợp lệ: {value!r}")
        return default


def _to_flag(value: Any, default: bool, label: str, problems: List[str]) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y", "on"):
        return True
    if text in ("0", "false", "no", "n", "off"):
        return False
    problems.append(f"{label} không hợp lệ: {value!r} (dùng 1 hoặc 0)")
    return default


def _read_email_environment(environ: Mapping[str, str], problems: List[str]) -> Dict[str, Any]:
    values: Dict[str, Any] = {}
    for variable, name in _EMAIL_ENVIRONMENT_NAMES.items():
        value = environ.get(variable)
        if value is None or value.strip() == "":
            continue
        if name == "password":
            value = decode_secret(value.strip(), variable)
            if value is None:
                problems.append("không giải mã được PASSWORD_EMAIL_SENDER (được mã hóa trên máy hoặc "
                                "tài khoản Windows khác; tạo lại bằng: python -m utils.secret_box)")
                continue
        values[name] = value
    return values


def _read_email_secret_store() -> Dict[str, Any]:
    """
    Thông số email lấy từ kho khóa bí mật (services/secret_store.py), dùng CÙNG TÊN với biến môi trường:
    EMAIL_SERVICES, EMAIL_SENDER, PASSWORD_EMAIL_SENDER, SMTP_HOST... Nhờ vậy người phát hành nhúng sẵn vào
    exe (tools/embed_secrets.py) hoặc cấp sẵn cho máy (--provision-secrets); người dùng cuối gửi được thư mà
    không cần biết mật khẩu hộp thư. Xem docs/HUONG_DAN_KHOA_BI_MAT.md.
    """
    # Nhập muộn: kho khóa kéo theo các module DPAPI và cấu hình CSDL, chỉ cần tới khi thật sự nạp cấu hình email
    from services.secret_store import get_secret  # pylint: disable=import-outside-toplevel

    values: Dict[str, Any] = {}
    for variable, name in _EMAIL_ENVIRONMENT_NAMES.items():
        # include_env=False: biến môi trường/.env do _read_email_environment() đọc riêng, có ưu tiên cao nhất
        value = get_secret(variable, include_env=False)
        if value:
            values[name] = value
    return values


def _read_email_file(path: Path, problems: List[str], *, shipped: bool) -> Dict[str, Any]:
    """Đọc email.json. Tệp đi kèm chương trình (shipped=True) không được dùng để chứa mật khẩu."""
    try:
        raw = load_protected_json(path, () if shipped else _SECRET_FIELDS, _SECRET_PURPOSE,
                                  encrypt_in_place=not shipped)
    except SecretUnavailableError:
        problems.append(f"không giải mã được mật khẩu trong {path} (tệp được tạo trên máy hoặc tài "
                        "khoản Windows khác; hãy ghi lại mật khẩu vào tệp)")
        return {}
    except (OSError, ValueError) as exc:
        problems.append(f"không đọc được {path}: {exc}")
        return {}
    if shipped and raw.get("password"):
        logger.warning("Bỏ qua mật khẩu ghi trong tệp mặc định %s: tệp này có thể bị đóng gói vào exe "
                       "hoặc đưa lên git.", path)
        raw.pop("password", None)
    return {name: raw[name] for name in _EMAIL_FILE_FIELDS if raw.get(name) is not None}


class _MailQueue:
    """
    Một luồng nền duy nhất gửi lần lượt các thư được xếp hàng.
    Tránh mở hàng chục kết nối SMTP cùng lúc (máy chủ mail thường giới hạn số kết nối đồng thời).
    Luồng tự kết thúc sau 30 giây không có thư và được tạo lại khi cần.
    """
    IDLE_SECONDS = 30

    def __init__(self) -> None:
        self._jobs: "queue.SimpleQueue[Callable[[], None]]" = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def submit(self, job: Callable[[], None]) -> None:
        """Xếp một việc gửi thư vào hàng đợi. Gọi được từ mọi luồng."""
        self._jobs.put(job)
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                # daemon: đóng ứng dụng không phải chờ máy chủ mail phản hồi
                self._thread = threading.Thread(target=self._run, name="SendEmail", daemon=True)
                self._thread.start()

    def _run(self) -> None:
        while True:
            try:
                job = self._jobs.get(timeout=self.IDLE_SECONDS)
            except queue.Empty:
                with self._lock:
                    if self._jobs.empty():
                        self._thread = None
                        return
                continue
            try:
                job()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi không mong muốn trong luồng gửi email")


_mail_queue = _MailQueue()

class InternalEmailSender():
    """
    Gửi email tới người dùng qua SMTP.

    - Không truyền tham số: dùng cấu hình của máy (tệp .env / email.json, xem đầu tệp).
    - Truyền email/password/smtp_host/smtp_port/email_service: ghi đè từng thông số tương ứng.
    - Khi sử dụng dịch vụ internal thì cần có địa chỉ host SMTP và PORT email service của công ty.

    Ba cách gửi:
        deliver(...)            gửi ngay trong luồng đang gọi, trả về EmailResult (có lý do thất bại)
        send_email(...)         như trên nhưng chỉ trả về True/False (tương thích mã cũ)
        send_email_async(...)   xếp vào hàng đợi của luồng gửi mail rồi trả về ngay
    Các hàm gửi đều CHẶN theo thời gian mạng -> không gọi deliver()/send_email() trên luồng giao diện.
    """
    def __init__(self, email=None, password=None, smtp_host=None, smtp_port=None, email_service=None,
                 *, settings: Optional[EmailSettings] = None):
        """
        Nạp cấu hình (không kết nối tới máy chủ mail ở bước này).
        """
        overrides: Dict[str, Any] = {}
        if email is not None:
            overrides["sender"] = email
        if password is not None:
            overrides["password"] = password
        if smtp_host is not None:
            overrides["host"] = smtp_host
        if smtp_port is not None:
            overrides["port"] = smtp_port
        if email_service is not None:
            overrides["service"] = email_service
        base = settings if settings is not None else EmailSettings.load()
        self.settings: EmailSettings = base.with_overrides(**overrides) if overrides else base

        # Các thuộc tính của bản cũ, giữ lại để mã đang dùng không phải sửa
        self.email = self.settings.sender
        self.password = self.settings.password
        self.email_service = self.settings.service
        self.smtp_host = self.settings.host
        self.smtp_port = self.settings.port
        # Số lần thử với lỗi tạm thời. Giảm xuống (ví dụ 2) cho thao tác mà người dùng đang ngồi chờ.
        self.max_attempts = MAX_RETRY_ATTEMPTS

        # Tạo chữ ký mặc định cho email
        self.signature_email = """
                <br>
                <p style="color: #000000; font-size: 17px; font-weight: bold; line-height: 1; font-family: Calibri, sans-serif;">
                    Thank and best regards,
                </p>
                <p style="color: #000000; font-size: 17px; font-weight: bold; line-height: 1; font-family: Calibri, sans-serif;">
                    Ứng dụng phát triển bởi Nguyễn Đức Quân
                </p>
                <br>
            """

    # ------------------------------------------------------------------
    # Cấu hình
    # ------------------------------------------------------------------
    @property
    def is_configured(self) -> bool:
        """Đã đủ thông số để gửi email hay chưa."""
        return self.settings.problem() is None

    def configuration_problem(self) -> Optional[str]:
        """None nếu cấu hình dùng được; ngược lại là câu mô tả điều còn thiếu/sai."""
        return self.settings.problem()

    # ------------------------------------------------------------------
    # Kết nối
    # ------------------------------------------------------------------
    def _tls_context(self) -> ssl.SSLContext:
        """Ngữ cảnh TLS: mặc định có kiểm tra chứng chỉ và tên máy chủ."""
        context = ssl.create_default_context()
        if not self.settings.verify_tls:
            # SMTP_VERIFY_TLS=0 (máy chủ nội bộ dùng chứng chỉ tự ký): vẫn mã hóa đường truyền
            # nhưng không xác minh danh tính máy chủ
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        return context

    def _open_connection(self) -> smtplib.SMTP:
        """
        Mở kết nối tới máy chủ mail, bật mã hóa và đăng nhập (nếu cần). Ném lỗi nếu thất bại.
        Nơi gọi có trách nhiệm đóng kết nối (xem _close_connection).
        """
        settings = self.settings
        problem = settings.problem()
        if problem:
            raise EmailError(problem)

        security = settings.effective_security()
        server: Optional[smtplib.SMTP] = None
        try:
            # Có timeout để luồng gửi mail không treo vô hạn khi máy chủ mail không phản hồi.
            # local_hostname được tính một lần cho cả tiến trình: mặc định smtplib tra tên máy
            # (socket.getfqdn) ở MỖI kết nối, trên Windows mất gần 1 giây mỗi lần.
            if security == "ssl":
                server = smtplib.SMTP_SSL(settings.host, settings.port, timeout=settings.timeout,
                                          local_hostname=_local_hostname(),
                                          context=self._tls_context())
            else:
                server = smtplib.SMTP(settings.host, settings.port, timeout=settings.timeout,
                                      local_hostname=_local_hostname())
            server.ehlo_or_helo_if_needed()

            encrypted = security == "ssl"
            if security in ("starttls", "auto"):
                if server.has_extn("starttls"):
                    server.starttls(context=self._tls_context())  # Bật mã hóa TLS
                    server.ehlo_or_helo_if_needed()
                    encrypted = True
                elif security == "starttls":
                    raise EmailError(
                        f"Máy chủ mail {settings.host}:{settings.port} không hỗ trợ STARTTLS. Kiểm tra "
                        "lại SMTP_PORT (587 cho STARTTLS, 465 cho SSL) hoặc SMTP_SECURITY.")

            # Gmail/Outlook bắt buộc đăng nhập; mail nội bộ chỉ đăng nhập khi có mật khẩu và máy chủ yêu cầu
            if settings.password:
                if settings.service == "internal" and not server.has_extn("auth"):
                    logger.debug("Máy chủ mail nội bộ không yêu cầu đăng nhập: bỏ qua mật khẩu")
                elif not encrypted and security != "none":
                    raise EmailError(
                        "Máy chủ mail không hỗ trợ mã hóa nên chương trình không gửi mật khẩu qua kết "
                        "nối này. Nếu máy chủ nội bộ không cần đăng nhập, hãy bỏ PASSWORD_EMAIL_SENDER; "
                        "nếu chấp nhận gửi mật khẩu không mã hóa trong mạng nội bộ, đặt SMTP_SECURITY=none.")
                else:
                    server.login(settings.login_name, settings.password)
            return server
        except BaseException:
            if server is not None:
                try:
                    server.close()
                except OSError:
                    pass
            raise

    @staticmethod
    def _close_connection(server) -> None:
        """Đóng kết nối SMTP; lỗi khi đóng không làm hỏng kết quả gửi thư trước đó."""
        try:
            server.quit()
        except (smtplib.SMTPException, OSError):
            try:
                server.close()
            except OSError:
                pass

    def connect_to_email_server(self):
        """
        Kết nối tới máy chủ email theo từng dịch vụ mail.
        Trả về kết nối SMTP (đã mã hóa và đăng nhập) hoặc None nếu không kết nối/đăng nhập được.
        Nơi gọi có trách nhiệm đóng kết nối bằng server.quit().
        """
        try:
            return self._open_connection()
        except Exception as error:  # pylint: disable=broad-except
            logger.error("Lỗi khi kết nối/đăng nhập máy chủ email: %s", self._translate_error(error))
            return None

    def test_connection(self) -> Tuple[bool, str]:
        """
        Thử kết nối + đăng nhập mà KHÔNG gửi thư. Trả về (thành công?, câu mô tả kết quả).
        Hàm CHẶN (gọi mạng) -> chỉ gọi trong luồng nền.
        """
        try:
            server = self._open_connection()
        except Exception as error:  # pylint: disable=broad-except
            return False, str(self._translate_error(error))
        try:
            server.noop()
        except (smtplib.SMTPException, OSError):
            pass
        finally:
            self._close_connection(server)
        return True, f"Kết nối và đăng nhập máy chủ mail thành công ({self.settings.describe()})."

    def _translate_error(self, error: BaseException) -> EmailError:
        """
        Đổi lỗi của smtplib/mạng thành EmailError: thông báo tiếng Việt kèm gợi ý xử lý, và cờ
        `retryable` cho biết thử lại có ích hay không (sai mật khẩu, sai địa chỉ... thì không).
        """
        if isinstance(error, EmailError):
            return error
        settings = self.settings
        where = f"{settings.host}:{settings.port}"
        mismatch_hint = "SMTP_PORT và SMTP_SECURITY có khớp nhau không (465 = ssl, 587 = starttls)"

        if isinstance(error, smtplib.SMTPAuthenticationError):
            if settings.service == "gmail":
                hint = ("Gmail từ chối đăng nhập. Gmail không nhận mật khẩu tài khoản: hãy bật Xác minh "
                        "2 bước, tạo \"Mật khẩu ứng dụng\" (16 ký tự) rồi đặt vào PASSWORD_EMAIL_SENDER.")
            elif settings.service == "outlook":
                hint = ("Outlook/Microsoft 365 từ chối đăng nhập. Kiểm tra mật khẩu; nhiều tổ chức đã tắt "
                        "SMTP AUTH - cần quản trị viên bật \"Authenticated SMTP\" cho hộp thư này hoặc "
                        "dùng máy chủ chuyển tiếp nội bộ.")
            else:
                hint = ("Máy chủ mail từ chối đăng nhập: kiểm tra tên đăng nhập (SMTP_USERNAME hoặc "
                        "EMAIL_SENDER) và mật khẩu.")
            return EmailError(f"{hint} (mã {error.smtp_code}: {_smtp_text(error.smtp_error)})")

        if isinstance(error, smtplib.SMTPRecipientsRefused):
            refused = error.recipients or {}
            details = "; ".join(f"{address}: {code} {_smtp_text(reason)}"
                                for address, (code, reason) in refused.items())
            temporary = bool(refused) and all(400 <= code < 500 for code, _reason in refused.values())
            return EmailError(f"Máy chủ mail từ chối người nhận ({details}).", retryable=temporary)

        if isinstance(error, smtplib.SMTPSenderRefused):
            return EmailError(
                f"Máy chủ mail từ chối địa chỉ gửi {error.sender} (mã {error.smtp_code}: "
                f"{_smtp_text(error.smtp_error)}). Kiểm tra EMAIL_SENDER có khớp với tài khoản đăng nhập "
                "và được phép gửi qua máy chủ này không.", retryable=400 <= error.smtp_code < 500)

        if isinstance(error, smtplib.SMTPNotSupportedError):
            return EmailError(f"Máy chủ mail {where} không hỗ trợ thao tác được yêu cầu: {error}")

        if isinstance(error, smtplib.SMTPResponseException):
            # SMTPDataError, SMTPConnectError, SMTPHeloError...: 4xx là lỗi tạm thời, 5xx là vĩnh viễn
            code = error.smtp_code
            detail = _smtp_text(error.smtp_error)
            if code in (552, 523) or "too large" in detail.lower() or "size limit" in detail.lower():
                message = (f"Máy chủ mail từ chối vì thư quá lớn (mã {code}: {detail}). "
                           "Hãy giảm dung lượng tệp đính kèm.")
            else:
                message = f"Máy chủ mail {where} trả về lỗi {code}: {detail}"
            return EmailError(message, retryable=400 <= code < 500)

        if isinstance(error, smtplib.SMTPServerDisconnected):
            return EmailError(f"Máy chủ mail {where} ngắt kết nối giữa chừng. Nếu lỗi lặp lại, kiểm tra "
                              f"{mismatch_hint}.", retryable=True)

        if isinstance(error, ssl.SSLCertVerificationError):
            return EmailError(
                f"Không xác minh được chứng chỉ của máy chủ mail {where}: "
                f"{getattr(error, 'verify_message', '') or error}. Với máy chủ nội bộ dùng chứng chỉ "
                "tự ký, đặt SMTP_VERIFY_TLS=0.")

        if isinstance(error, ssl.SSLError):
            transient = isinstance(error, (ssl.SSLEOFError, ssl.SSLZeroReturnError))
            return EmailError(f"Lỗi mã hóa khi kết nối máy chủ mail {where}: {error}. Kiểm tra "
                              f"{mismatch_hint}.", retryable=transient)

        if isinstance(error, socket.gaierror):
            return EmailError(f"Không tìm thấy máy chủ mail '{settings.host}' (sai SMTP_HOST hoặc mất "
                              "mạng/DNS).", retryable=True)

        if isinstance(error, TimeoutError):
            return EmailError(
                f"Máy chủ mail {where} không phản hồi sau {settings.timeout:g} giây (sai cổng, tường lửa "
                f"chặn hoặc mất mạng). Kiểm tra thêm {mismatch_hint}.", retryable=True)

        if isinstance(error, ConnectionRefusedError):
            return EmailError(f"Máy chủ mail {where} từ chối kết nối (sai cổng hoặc dịch vụ mail chưa "
                              "chạy).", retryable=True)

        if isinstance(error, smtplib.SMTPException):
            return EmailError(f"Lỗi SMTP khi làm việc với máy chủ mail {where}: {error}")

        if isinstance(error, OSError):
            return EmailError(f"Lỗi mạng khi kết nối máy chủ mail {where}: {error}", retryable=True)

        return EmailError(f"Lỗi không mong muốn khi gửi email: {error}")

    # ------------------------------------------------------------------
    # Địa chỉ, nội dung, tệp đính kèm
    # ------------------------------------------------------------------
    def is_valid_email(self, email):
        """
        Kiểm tra tính hợp lệ của địa chỉ email bằng biểu thức chính quy.
        """
        return (isinstance(email, str) and len(email) <= 254
                and _EMAIL_PATTERN.match(email.strip()) is not None)

    def parse_addresses(self, value: AddressList, label: str = "người nhận") -> List[str]:
        """
        Chuẩn hóa danh sách địa chỉ: nhận một chuỗi (nhiều địa chỉ ngăn cách bằng ; hoặc ,) hoặc một
        danh sách; bỏ khoảng trắng thừa và địa chỉ trùng. Ném EmailError nếu có địa chỉ không hợp lệ.
        """
        if value is None:
            return []
        if isinstance(value, str):
            items = [value]
        else:
            try:
                items = list(value)
            except TypeError:
                raise EmailError(f"Địa chỉ email {label} không hợp lệ: {value!r}") from None

        addresses: List[str] = []
        seen = set()
        for item in items:
            if not isinstance(item, str):
                raise EmailError(f"Địa chỉ email {label} không hợp lệ: {item!r}")
            for address in _ADDRESS_SEPARATORS.split(item):
                address = address.strip()
                if not address:
                    continue
                if not self.is_valid_email(address):
                    raise EmailError(f"Địa chỉ email {label} không hợp lệ: {address}")
                if address.lower() not in seen:
                    seen.add(address.lower())
                    addresses.append(address)
        return addresses

    def attach_file(self, msg, attachment_path, used_bytes: int = 0) -> int:
        """
        Đính kèm một tệp vào email. Trả về số byte đã đính kèm (0 nếu tệp bị bỏ qua).

        Tệp không tồn tại, không đọc được, hoặc làm tổng dung lượng đính kèm vượt giới hạn thì bị
        BỎ QUA (thư vẫn được gửi không kèm tệp đó) và có cảnh báo trong log.

        :param msg: Đối tượng email (email.message.EmailMessage).
        :param attachment_path: Đường dẫn tệp đính kèm.
        :param used_bytes: Tổng dung lượng các tệp đã đính kèm trước đó.
        """
        path = os.fspath(attachment_path)
        # Lấy tên tệp từ đường dẫn
        filename = os.path.basename(path)

        if not os.path.isfile(path):
            logger.warning("Không tìm thấy tệp tin: %s. Gửi mail mà không đính kèm tệp tin.", path)
            return 0

        limit_mb = self.settings.max_attachment_mb
        try:
            # Kiểm tra dung lượng TRƯỚC khi đọc để không nạp tệp quá lớn vào bộ nhớ
            size = os.path.getsize(path)
            if used_bytes + size > limit_mb * 1024 * 1024:
                logger.warning(
                    "Tệp đính kèm %s (%.2f MB) làm tổng dung lượng đính kèm vượt giới hạn %g MB. "
                    "Không gửi tệp này.", filename, size / (1024 * 1024), limit_mb)
                return 0
            with open(path, "rb") as attachment:
                data = attachment.read()
        except OSError as error:
            logger.error("Không thể đính kèm tệp tin: %s. Lỗi xuất hiện: %s. "
                         "Gửi mail mà không đính kèm tệp tin", path, error)
            return 0

        content_type, encoding = mimetypes.guess_type(filename)
        if content_type is None or encoding is not None:
            content_type = "application/octet-stream"
        maintype, _, subtype = content_type.partition("/")
        parameters = None
        if maintype == "text":
            # Tệp văn bản (.txt, .csv, .html...) phải khai báo bảng mã, nếu không trình đọc thư sẽ hiển
            # thị sai tiếng Việt. Không phải UTF-8 thì gửi như tệp nhị phân để giữ nguyên từng byte.
            try:
                data.decode("utf-8")
                parameters = {"charset": "utf-8"}
            except UnicodeDecodeError:
                maintype, subtype = "application", "octet-stream"
        # Truyền filename qua tham số để tên có dấu cách/tiếng Việt được mã hóa đúng chuẩn
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename,
                           params=parameters)
        return len(data)

    def build_message(self, to_email: AddressList, subject: str, body: str, signature: str = "",
                      attachment_path: PathList = None, cc_email: AddressList = None,
                      bcc_email: AddressList = None) -> Tuple[EmailMessage, List[str]]:
        """
        Dựng thư hoàn chỉnh. Trả về (thư, danh sách MỌI người nhận kể cả CC/BCC).
        Ném EmailError nếu chưa cấu hình hoặc địa chỉ không hợp lệ.
        """
        settings = self.settings
        problem = settings.problem()
        if problem:
            raise EmailError(problem)

        to_list = self.parse_addresses(to_email, "người nhận")
        if not to_list:
            raise EmailError("Chưa có địa chỉ email người nhận.")
        cc_list = self.parse_addresses(cc_email, "CC")
        bcc_list = self.parse_addresses(bcc_email, "BCC")

        message = EmailMessage()
        if settings.sender_name:
            message["From"] = Address(display_name=settings.sender_name, addr_spec=settings.sender)
        else:
            message["From"] = settings.sender
        message["To"] = ", ".join(to_list)
        if cc_list:
            message["Cc"] = ", ".join(cc_list)
        # Tiêu đề chỉ nằm trên một dòng: ký tự xuống dòng trong tiêu đề là cách chèn header giả mạo
        message["Subject"] = " ".join(str(subject or "").split()) or "(không có tiêu đề)"
        # Thiếu Date/Message-ID thì nhiều máy chủ chấm điểm thư rác cao hoặc từ chối thư
        message["Date"] = formatdate(localtime=True)
        message["Message-ID"] = make_msgid(domain=settings.sender.rpartition("@")[2] or None)
        # Thư tự động: đề nghị hệ thống mail của người nhận không gửi thư trả lời tự động
        message["Auto-Submitted"] = "auto-generated"
        message["X-Auto-Response-Suppress"] = "All"

        # Nội dung gồm bản văn bản thuần (cho trình đọc thư không hiển thị HTML) và bản HTML
        html_body = _merge_signature(str(body or ""), str(signature or ""))
        message.set_content(_html_to_text(html_body) or " ", subtype="plain", charset="utf-8",
                            cte="quoted-printable")
        message.add_alternative(html_body, subtype="html", charset="utf-8", cte="quoted-printable")

        # Nếu có tệp đính kèm (một đường dẫn hoặc danh sách đường dẫn)
        used_bytes = 0
        for path in _as_path_list(attachment_path):
            used_bytes += self.attach_file(message, path, used_bytes)

        recipients: List[str] = []
        seen = set()
        for address in to_list + cc_list + bcc_list:    # BCC chỉ nằm ở đây, không có trong header
            if address.lower() not in seen:
                seen.add(address.lower())
                recipients.append(address)
        return message, recipients

    # ------------------------------------------------------------------
    # Gửi thư
    # ------------------------------------------------------------------
    def _send_once(self, message: EmailMessage, recipients: List[str]) -> Dict[str, Tuple[int, bytes]]:
        """Một lượt gửi: kết nối, gửi, đóng kết nối. Trả về những người nhận bị máy chủ từ chối."""
        server = self._open_connection()
        try:
            return server.send_message(message, from_addr=self.settings.sender, to_addrs=recipients)
        finally:
            # Luôn đóng kết nối, kể cả khi gửi lỗi
            self._close_connection(server)

    def deliver(self, to_email: AddressList, subject: str, body: str, signature: str = "",
                attachment_path: PathList = None, cc_email: AddressList = None,
                bcc_email: AddressList = None) -> EmailResult:
        """
        Gửi email NGAY trong luồng đang gọi và trả về EmailResult. Hàm không ném ngoại lệ.

        - to_email / cc_email / bcc_email: một địa chỉ, chuỗi nhiều địa chỉ (ngăn cách ; hoặc ,)
          hoặc danh sách địa chỉ.
        - body, signature: nội dung và chữ ký dạng HTML.
        - attachment_path: một đường dẫn hoặc danh sách đường dẫn tệp đính kèm.
        Chỉ thử lại (tối đa self.max_attempts lần) với lỗi tạm thời như mất kết nối, máy chủ bận.
        """
        try:
            message, recipients = self.build_message(to_email, subject, body, signature,
                                                     attachment_path, cc_email, bcc_email)
        except EmailError as error:
            logger.error("Không gửi được email tới %s: %s", to_email, error)
            return EmailResult(False, str(error))
        except Exception as error:  # pylint: disable=broad-except
            logger.exception("Lỗi khi dựng nội dung email gửi tới %s", to_email)
            return EmailResult(False, f"Không dựng được nội dung email: {error}")

        target = ", ".join(recipients)
        failure = EmailError("Không gửi được email.")
        max_attempts = max(1, int(self.max_attempts))
        for attempt in range(1, max_attempts + 1):
            try:
                refused = self._send_once(message, recipients)
            except Exception as error:  # pylint: disable=broad-except
                failure = self._translate_error(error)
                logger.error("Gửi email tới %s thất bại (lần %s/%s): %s",
                             target, attempt, max_attempts, failure)
                if not failure.retryable or attempt >= max_attempts:
                    return EmailResult(False, str(failure), attempts=attempt)
                # Chỉ chờ khi còn lượt thử lại
                time.sleep(RETRY_DELAYS_SECONDS[min(attempt, len(RETRY_DELAYS_SECONDS)) - 1])
                continue

            refused_text = {address: f"{code} {_smtp_text(reason)}"
                            for address, (code, reason) in (refused or {}).items()}
            if refused_text:
                logger.warning("Email đã gửi nhưng máy chủ từ chối một số người nhận: %s", refused_text)
            logger.info("Email gửi thành công tới %s.", target)
            return EmailResult(True, refused=refused_text, attempts=attempt)
        return EmailResult(False, str(failure), attempts=max_attempts)

    def send_email(self, to_email, subject, body, signature='', attachment_path=None, cc_email=None,
                   bcc_email=None):
        """
        Gửi email với nội dung và tệp đính kèm, trả về True/False (xem deliver() để biết lý do thất bại).
        Thử gửi tối đa 3 lần nếu gặp lỗi tạm thời.
        to_email: Địa chỉ email người nhận (một địa chỉ, chuỗi nhiều địa chỉ, hoặc danh sách).
        subject: Tiêu đề email.
        body: Nội dung email (HTML).
        signature: Chữ ký email (HTML).
        attachment_path: Đường dẫn tệp đính kèm (hoặc danh sách đường dẫn).
        cc_email, bcc_email: Địa chỉ email CC/BCC (có thể là 1 string hoặc list)
        """
        return self.deliver(to_email, subject, body, signature, attachment_path, cc_email,
                            bcc_email).success

    def send_email_async(self, to_email, subject, body, signature='', attachment_path=None, callback=None,
                         cc_email=None, bcc_email=None):
        """
        Xếp email vào hàng đợi của luồng gửi mail rồi trả về NGAY (không chặn luồng đang gọi).

        Trả về True nếu thư được nhận để gửi; False nếu chắc chắn không gửi được (chưa cấu hình gửi
        mail hoặc địa chỉ người nhận không hợp lệ). Kết quả gửi thật sự được báo qua
        callback(to_email, success) - để xác nhận xem email gửi thành công hay không.
        """
        accepted = self.settings.problem() is None
        if accepted:
            try:
                accepted = bool(self.parse_addresses(to_email, "người nhận"))
            except EmailError:
                accepted = False

        def run():
            try:
                success = self.deliver(to_email, subject, body, signature, attachment_path, cc_email,
                                       bcc_email).success
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi không mong muốn khi gửi email tới %s", to_email)
                success = False
            self._notify(callback, to_email, success)

        # Thư không gửi được vẫn đi qua hàng đợi để lý do được ghi log và callback được gọi như mọi thư khác
        _mail_queue.submit(run)
        return accepted

    @staticmethod
    def _notify(callback, to_email, success: bool) -> None:
        """
        Gọi hàm callback nếu có (hàm này có thể là gửi lại email lần nữa nếu success là False chẳng hạn).
        LƯU Ý: callback chạy trong luồng gửi mail -> không được chạm trực tiếp vào widget giao diện.
        """
        if callback:
            try:
                callback(to_email, success)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Lỗi trong callback sau khi gửi email tới %s", to_email)

    def _send_template(self, to_email, subject, body, attachment_path=None, callback=None, wait=False):
        """
        Gửi một thư theo mẫu, kèm chữ ký mặc định.
        - wait=False: xếp hàng gửi nền; trả về True nếu thư được nhận để gửi (xem send_email_async).
        - wait=True : gửi ngay trong luồng đang gọi; trả về EmailResult (dùng như True/False,
          thuộc tính `error` chứa lý do thất bại). Chỉ dùng wait=True trong luồng nền.
        """
        if not wait:
            return self.send_email_async(to_email=to_email, subject=subject, body=body,
                                         signature=self.signature_email,
                                         attachment_path=attachment_path, callback=callback)
        result = self.deliver(to_email, subject, body, self.signature_email, attachment_path)
        self._notify(callback, to_email, result.success)
        return result

    # ------------------------------------------------------------------
    # Các mẫu thư
    # Mọi giá trị chèn vào HTML đều đi qua _esc(): tên người dùng, User-Agent... là dữ liệu do người
    # ngoài nhập, không được phép trở thành mã HTML trong thư.
    # Tham số chung: callback(to_email, success) và wait (xem _send_template).
    # ------------------------------------------------------------------
    def send_mail_alert(self, to_email, subject_mail, ip, reason, path_api, user_agent, time_ban, attachment_path=None, callback=None, wait=False):
        """
        Gửi email cảnh báo tới quản trị viên hệ thống.
        """
        body_alert = f"""
        <html>
            <body style="font-family: Arial, sans-serif; color: #333;">
                <p>Thông báo từ hệ thống,</p>
                <p>Hệ thống vừa ngăn chặn truy cập của thiết bị có IP: <strong>{_esc(ip)}</strong></p>
                <p><strong>Lý do:</strong> {_esc(reason)}</p>
                <p><strong>Đường dẫn truy cập:</strong> {_esc(path_api)}</p>
                <p><strong>User-Agent:</strong> {_esc(user_agent or '-')}</p>
                <p><strong>Thời gian bị chặn (giây):</strong> {_esc(time_ban)}</p>
                <br>
                <p>Đây là mail tự động, vui lòng không phản hồi mail này!</p>
            </body>
        </html>
        """
        # Gửi email với nội dung và chữ ký
        return self._send_template(to_email, subject_mail, body_alert, attachment_path, callback, wait)

    def send_email_for_new_account(self, to_email, name, website_name, attachment_path=None, callback=None, wait=False):
        """
        Gửi email thông báo tài khoản và mật khẩu đến người dùng tạo mới mật khẩu
        """
        subject_mail = f"Tạo tài khoản mới tại {website_name}"
        body_account_creation = f"""
        <html>
            <body style="font-family: Arial, sans-serif; color: #333;">
                <h2 style="color: #007BFF;">Tạo tài khoản thành công!</h2>
                <p>Chào {_esc(name)},</p>
                <p><strong>{_esc(website_name)}</strong> thông báo rằng tài khoản của bạn đã được tạo mới thành công.</p>
                <p>Để có thể truy cập vào <strong>{_esc(website_name)}</strong>, hãy liên hệ với nhà phát triển để kích hoạt tài khoản.</p>
                <p></p>
                <p>Đây là mail tự động, vui lòng không phản hồi mail này!</p>
            </body>
        </html>
        """
        # Gửi email với nội dung và chữ ký
        return self._send_template(to_email, subject_mail, body_account_creation, attachment_path, callback, wait)

    def send_mail_for_activate_account(self, to_email, name, website_name, username, email, attachment_path=None, callback=None, wait=False):
        """
        Gửi email thông báo tài khoản đã được kích hoạt.
        """
        subject_mail = f"Tài khoản của bạn đã được kích hoạt tại {website_name}"
        body_account_creation = f"""
        <html>
            <body style="font-family: Arial, sans-serif; color: #333;">
                <h2 style="color: #007BFF;">Chúc mừng bạn! Tài khoản của bạn đã được kích hoạt thành công!</h2>
                <p>Chào {_esc(name)},</p>
                <p>Chúng tôi xin thông báo rằng tài khoản của bạn tại <strong>{_esc(website_name)}</strong> đã được kích hoạt thành công. Bạn có thể bắt đầu sử dụng dịch vụ ngay bây giờ.</p>
                <p><strong>Thông tin tài khoản của bạn:</strong></p>
                <ul>
                    <li><strong>Tên đăng nhập:</strong> {_esc(username)}</li>
                    <li><strong>Email:</strong> {_esc(email)}</li>
                </ul>
                <p>Hãy truy cập vào trang web của chúng tôi và đăng nhập để trải nghiệm các dịch vụ. Nếu bạn gặp bất kỳ vấn đề nào trong quá trình sử dụng, đừng ngần ngại liên hệ với chúng tôi.</p>
                <p><strong>Đây là email tự động, vui lòng không phản hồi trực tiếp email này.</strong></p>
                <br>
                <p style="font-size: 12px; color: #777;">Nếu bạn không phải là người yêu cầu kích hoạt tài khoản này, vui lòng liên hệ với chúng tôi ngay lập tức.</p>
            </body>
        </html>
        """
        # Gửi email với nội dung và chữ ký
        return self._send_template(to_email, subject_mail, body_account_creation, attachment_path, callback, wait)

    def send_email_for_password_reset(self, to_email, name, website_name, OTP, attachment_path=None, callback= None, wait=False):
        """
        Gửi email thông báo thay đổi mật khẩu cho người dùng khi quên mật khẩu.
        Nên gọi với wait=True (trong luồng nền) để biết chắc thư chứa mã OTP đã được gửi đi.
        """
        subject_mail = f"Thay đổi mật khẩu tài khoản tại {website_name}"
        body_password_reset = f"""
        <html>
            <body style="font-family: Arial, sans-serif; color: #333;">
                <h2 style="color: #b34700;">Mã OTP thay đổi mật khẩu!</h2>
                <p>Chào {_esc(name)},</p>
                <p>Chúng tôi muốn thông báo rằng mật khẩu tài khoản của bạn tại <strong>{_esc(website_name)}</strong> đã được yêu cầu thay đổi.</p>
                <p>Vui lòng sử dụng mã OTP dưới đây để thay đổi mật khẩu tài khoản của bạn:</p>
                <ul>
                    <li><strong>Mã OTP:</strong> {_esc(OTP)}</li>
                </ul>
                <p>Lưu ý mã OTP chỉ có hiệu lực trong 10 phút!</p>
                <p>Vui lòng truy cập hệ thống nếu bạn không phải là người thực hiện thay đổi này.</p>
            </body>
        </html>
        """
        # Gửi email với nội dung và chữ ký
        return self._send_template(to_email, subject_mail, body_password_reset, attachment_path, callback, wait)

    def send_mail_on_startup(self, to_email, website_name, timestamp = None, wait=False):
        """
        Gửi email thông báo khi ứng dụng FastAPI đã được khởi động thành công.
        """
        # Tính thời gian tại lúc gọi (giá trị mặc định trong chữ ký hàm chỉ được tính 1 lần lúc import)
        timestamp = timestamp or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        subject_mail = f"Thông báo: Máy chủ {website_name} đã được khởi động"
        body_startup_notification = f"""
        <html>
            <body style="font-family: Arial, sans-serif; color: #333;">
                <h2 style="color: #007BFF;">Máy chủ {_esc(website_name)} đã được khởi động thành công!</h2>
                <p>Chào Admin,</p>
                <p>Chúng tôi xin thông báo rằng máy chủ <strong>{_esc(website_name)}</strong> đã được khởi động vào lúc <strong>{_esc(timestamp)}</strong>. Các dịch vụ của chúng tôi hiện đã sẵn sàng và bạn có thể bắt đầu sử dụng ngay lập tức.</p>
                <p>Cảm ơn bạn đã tin tưởng và sử dụng dịch vụ của chúng tôi!</p>
                <br>
                <p style="font-size: 12px; color: #777;">Đây là email tự động, vui lòng không phản hồi trực tiếp email này.</p>
            </body>
        </html>
        """
        # Gửi email với nội dung và chữ ký
        return self._send_template(to_email, subject_mail, body_startup_notification, wait=wait)

    def send_mail_on_shutdown(self, to_email, website_name, timestamp = None, wait=False):
        """
        Gửi email thông báo khi ứng dụng FastAPI đã dừng.
        Khi gọi lúc chương trình sắp thoát, dùng wait=True: thư đang nằm trong hàng đợi của luồng
        nền sẽ không kịp gửi nếu tiến trình kết thúc.
        """
        timestamp = timestamp or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        subject_mail = f"Thông báo: Máy chủ {website_name} đã dừng hoạt động"
        body_shutdown_notification = f"""
        <html>
            <body style="font-family: Arial, sans-serif; color: #333;">
                <h2 style="color: #007BFF;">Máy chủ {_esc(website_name)} đã dừng hoạt động!</h2>
                <p>Chào Admin,</p>
                <p>Chúng tôi xin thông báo rằng máy chủ <strong>{_esc(website_name)}</strong> đã dừng hoạt động vào lúc <strong>{_esc(timestamp)}</strong>. Các dịch vụ hiện không còn khả dụng cho đến khi ứng dụng được khởi động lại.</p>
                <p>Chúng tôi xin lỗi về sự bất tiện này và sẽ cố gắng khôi phục dịch vụ nhanh nhất có thể.</p>
                <br>
                <p style="font-size: 12px; color: #777;">Đây là email tự động, vui lòng không phản hồi trực tiếp email này.</p>
            </body>
        </html>
        """
        # Gửi email với nội dung và chữ ký
        return self._send_template(to_email, subject_mail, body_shutdown_notification, wait=wait)


# ---------------------------------------------------------------------------
# Hàm phụ trợ
# ---------------------------------------------------------------------------

_TAG_HIDDEN = re.compile(r"(?is)<\s*(style|script|head)\b[^>]*>.*?</\s*\1\s*>")
_TAG_LIST_ITEM = re.compile(r"(?i)<\s*li\b[^>]*>")
_TAG_CELL = re.compile(r"(?i)</\s*t[dh]\s*>")
_TAG_BREAK = re.compile(r"(?i)<\s*br\s*/?\s*>|</\s*(p|div|h[1-6]|li|tr|table|ul|ol)\s*>")
_TAG_ANY = re.compile(r"(?s)<[^>]+>")
_BODY_END = re.compile(r"(?i)</\s*body\s*>")


def _esc(value: Any) -> str:
    """Thoát ký tự đặc biệt để chèn một giá trị bất kỳ vào HTML một cách an toàn."""
    return html.escape("" if value is None else str(value), quote=True)


@functools.lru_cache(maxsize=1)
def _local_hostname() -> str:
    """Tên máy dùng trong lệnh EHLO (cùng cách tính với smtplib nhưng chỉ tính một lần)."""
    try:
        fqdn = socket.getfqdn()
        if "." in fqdn:
            return fqdn
        return f"[{socket.gethostbyname(socket.gethostname())}]"
    except OSError:
        return "[127.0.0.1]"


def _smtp_text(value: Any) -> str:
    """Thông báo của máy chủ SMTP (bytes) thành một dòng chữ gọn."""
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    return " ".join(str(value or "").split())


def _as_path_list(value: PathList) -> List[Union[str, os.PathLike]]:
    """Một đường dẫn hoặc danh sách đường dẫn -> danh sách đường dẫn (None -> rỗng)."""
    if value is None or value == "":
        return []
    if isinstance(value, (str, os.PathLike)):
        return [value]
    return [item for item in value if item]


def _merge_signature(body: str, signature: str) -> str:
    """Ghép chữ ký vào TRONG phần thân HTML (ngay trước </body>) thay vì nối sau thẻ </html>."""
    if not signature:
        return body
    matches = list(_BODY_END.finditer(body))
    if not matches:
        return body + signature
    position = matches[-1].start()
    return body[:position] + signature + body[position:]


def _html_to_text(markup: str) -> str:
    """Bản văn bản thuần của nội dung HTML, dùng làm phần text/plain của thư."""
    text = _TAG_HIDDEN.sub("", markup)
    text = _TAG_LIST_ITEM.sub("- ", text)
    text = _TAG_CELL.sub(" ", text)
    text = _TAG_BREAK.sub("\n", text)
    text = html.unescape(_TAG_ANY.sub("", text))
    lines: List[str] = []
    for line in text.splitlines():
        line = " ".join(line.split())
        if line:
            lines.append(line)
        elif lines and lines[-1] != "":
            lines.append("")        # Giữ tối đa một dòng trống giữa các đoạn
    return "\n".join(lines).strip()


def _main(argv: Optional[List[str]] = None) -> int:
    """Kiểm tra cấu hình gửi email từ dòng lệnh (xem hướng dẫn ở đầu tệp)."""
    import argparse  # pylint: disable=import-outside-toplevel

    parser = argparse.ArgumentParser(description="Kiểm tra cấu hình gửi email của ứng dụng.")
    parser.add_argument("--to", metavar="ĐỊA_CHỈ",
                        help="gửi một thư thử tới địa chỉ này (bỏ trống: chỉ thử kết nối và đăng nhập)")
    arguments = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    sender = InternalEmailSender()
    print("Cấu hình:", sender.settings.describe())
    connected, message = sender.test_connection()
    print(message)
    if not connected:
        return 1
    if arguments.to:
        result = sender.deliver(
            arguments.to, "Thư thử cấu hình gửi email",
            "<html><body><p>Đây là thư thử. Nếu bạn đọc được thư này thì cấu hình gửi email "
            "đã hoạt động.</p></body></html>", sender.signature_email)
        print("Đã gửi thư thử." if result else f"Không gửi được thư thử: {result.error}")
        return 0 if result else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())