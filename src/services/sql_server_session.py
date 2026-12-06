"""
SqlServerSession: kết nối tới SQL Server cho nhóm trang quản trị / sao lưu / khôi phục.

Vì sao cần lớp này
------------------
Bản cũ để mỗi trang tự xoay xở: trang thì dùng `owner.conn` (một connection dùng chung không bao giờ
được gán nên luôn báo "chưa kết nối"), trang thì tự `pyodbc.connect(owner.connection_string)` rồi
`finally: self.conn.close()` (lỗi khi conn là None). Lớp này gom về một cách dùng duy nhất:

    with owner.sql.connect() as conn:          # mở connection ngắn hạn, tự đóng
        ...
    rows = owner.sql.query("SELECT name FROM sys.databases")
    owner.sql.execute("BACKUP DATABASE ...")   # chạy lệnh và đọc hết các result set

- Mỗi thao tác dùng connection riêng -> an toàn khi nhiều luồng nền cùng chạy
  (pyodbc không cho phép dùng chung một connection giữa các luồng cùng lúc).
- ODBC connection pooling (bật trong services.database_service) giúp việc mở lại connection rẻ.
- Mật khẩu chỉ nằm trong bộ nhớ, không ghi ra tệp cấu hình.

Mọi hàm ở đây đều CHẶN (gọi mạng) -> chỉ gọi trong luồng nền.
"""
from __future__ import annotations

import logging
import re
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator, List, Optional, Sequence

import pyodbc

logger = logging.getLogger(__name__)

SYSTEM_DATABASES = frozenset({"master", "model", "msdb", "tempdb"})


class NotConnectedError(RuntimeError):
    """Chưa kết nối SQL Server (chưa bấm Kết nối ở trang "Kết nối")."""


def quote_identifier(name: str) -> str:
    """Bọc tên đối tượng SQL trong [] và thoát ký tự ] (ví dụ tên CSDL có dấu ngoặc)."""
    return "[" + str(name).replace("]", "]]") + "]"


def quote_literal(text: str) -> str:
    """Tạo hằng chuỗi Unicode N'...' an toàn (thoát dấu nháy đơn)."""
    return "N'" + str(text).replace("'", "''") + "'"


def odbc_value(value: Any) -> str:
    """Bọc giá trị trong {} và thoát dấu } để mật khẩu chứa ; không phá chuỗi kết nối."""
    text = str(value)
    if "\x00" in text:
        raise ValueError("Giá trị kết nối không hợp lệ")
    return "{" + text.replace("}", "}}") + "}"


@dataclass(frozen=True)
class SqlConnectionInfo:
    """Thông số kết nối do người dùng nhập ở trang "Kết nối"."""
    driver: str
    server: str
    auth_mode: str = "windows"                      # "windows" hoặc "sql"
    username: Optional[str] = None
    password: Optional[str] = field(default=None, repr=False)

    def connection_string(self, database: str = "master") -> str:
        """Chuỗi kết nối ODBC tới `database`."""
        parts = [
            f"DRIVER={odbc_value(self.driver)}",
            f"SERVER={odbc_value(self.server)}",
            f"DATABASE={odbc_value(database)}",
        ]
        if self.auth_mode == "sql":
            parts.append(f"UID={odbc_value(self.username or '')}")
            parts.append(f"PWD={odbc_value(self.password or '')}")
        else:
            parts.append("Trusted_Connection=Yes")
        parts.append("TrustServerCertificate=yes")
        parts.append("APP=DucQuanApp.Backup")
        return ";".join(parts) + ";"


def sql_error_numbers(error: BaseException) -> List[int]:
    """Các mã lỗi SQL Server (số trong ngoặc đơn) có trong thông báo của trình điều khiển ODBC."""
    return [int(number) for number in re.findall(r"\((\d{1,6})\)", str(error))]


def describe_sql_error(error: BaseException) -> str:
    """
    Diễn giải lỗi kết nối/truy vấn SQL Server thành câu tiếng Việt kèm gợi ý xử lý.
    Thông báo gốc của trình điều khiển (đã rút gọn) được giữ ở cuối để người quản trị tra cứu.
    Thông báo của ODBC không chứa mật khẩu.
    """
    text = str(error)
    lowered = text.lower()
    state = ""
    if isinstance(error, pyodbc.Error) and error.args and isinstance(error.args[0], str):
        state = error.args[0]
    numbers = set(sql_error_numbers(error))

    if 18456 in numbers or "login failed" in lowered:
        hint = ("Đăng nhập bị từ chối: sai tên đăng nhập/mật khẩu, tài khoản bị khóa, hoặc máy chủ "
                "chưa bật chế độ đăng nhập bằng tài khoản SQL (Mixed Mode).")
    elif 4060 in numbers or 4064 in numbers or "cannot open database" in lowered:
        hint = ("Đăng nhập được vào máy chủ nhưng không mở được cơ sở dữ liệu: sai tên cơ sở dữ liệu "
                "hoặc tài khoản chưa được cấp quyền vào cơ sở dữ liệu đó.")
    elif 18488 in numbers or 18487 in numbers:
        hint = "Mật khẩu của tài khoản SQL đã hết hạn hoặc bắt buộc phải đổi trước khi đăng nhập."
    elif "certificate" in lowered or "ssl provider" in lowered:
        hint = ("Không xác minh được chứng chỉ của máy chủ. Với máy chủ nội bộ dùng chứng chỉ tự ký, "
                "hãy bật tùy chọn tin cậy chứng chỉ của máy chủ.")
    elif state == "IM002" or "data source name not found" in lowered:
        hint = "Không tìm thấy ODBC Driver đã chọn. Hãy cài \"ODBC Driver for SQL Server\" của Microsoft."
    elif (state in ("08001", "HYT00", "HYT01", "08S01") or "server was not found" in lowered
          or "timeout" in lowered or "network-related" in lowered or "tcp provider" in lowered
          or "named pipes provider" in lowered):
        hint = ("Không kết nối được tới máy chủ. Kiểm tra: tên máy chủ/instance, dịch vụ SQL Server "
                "đang chạy, đã bật TCP/IP, dịch vụ SQL Server Browser (với instance có tên) và tường "
                "lửa (cổng 1433).")
    elif 229 in numbers or 297 in numbers or 300 in numbers or "permission" in lowered:
        hint = "Tài khoản đang kết nối không đủ quyền thực hiện thao tác này."
    else:
        hint = "Máy chủ SQL trả về lỗi."

    # Rút gọn thông báo gốc: bỏ các tiền tố [..][..] lặp lại của ODBC
    original = re.sub(r"\[(Microsoft|ODBC[^\]]*|SQL Server)\]", "", text)
    original = re.sub(r"\s+", " ", original).strip(" ()'\",")
    if len(original) > 260:
        original = original[:257] + "..."
    return f"{hint}\nChi tiết: {original}" if original else hint


def drain_result_sets(cursor) -> None:
    """
    Đọc hết mọi result set của lệnh vừa chạy.
    Với BACKUP/RESTORE, SQL Server trả kết quả theo từng giai đoạn; nếu không đọc hết thì lệnh bị
    hủy giữa chừng (không báo lỗi nhưng cũng không sinh tệp). Lỗi ở giai đoạn sau sẽ được ném ra tại đây.
    """
    while True:
        try:
            if cursor.description:
                cursor.fetchall()
        except pyodbc.ProgrammingError:
            pass
        if not cursor.nextset():
            break


class SqlServerSession:
    """Giữ thông số kết nối hiện tại và mở connection theo yêu cầu. An toàn đa luồng."""

    DEFAULT_LOGIN_TIMEOUT = 8      # giây chờ thiết lập kết nối
    DEFAULT_QUERY_TIMEOUT = 30     # giây chờ một truy vấn thông thường

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._info: Optional[SqlConnectionInfo] = None

    # ------------------------------------------------------------ trạng thái
    @property
    def info(self) -> Optional[SqlConnectionInfo]:
        """Thông số kết nối hiện tại (None nếu chưa kết nối)."""
        return self._info

    @property
    def is_configured(self) -> bool:
        """Đã có thông số kết nối hợp lệ (đã kết nối thành công ít nhất một lần)."""
        return self._info is not None

    def configure(self, info: SqlConnectionInfo) -> None:
        """Ghi nhận thông số kết nối sau khi đã kiểm tra thành công."""
        with self._lock:
            self._info = info

    def clear(self) -> None:
        """Quên thông số kết nối (ví dụ khi kết nối thử thất bại)."""
        with self._lock:
            self._info = None

    # --------------------------------------------------------------- kết nối
    def test(self, info: SqlConnectionInfo) -> None:
        """Thử kết nối với thông số `info`. Ném pyodbc.Error nếu thất bại."""
        conn = pyodbc.connect(info.connection_string(), autocommit=True,
                              timeout=self.DEFAULT_LOGIN_TIMEOUT)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
        finally:
            conn.close()

    @contextmanager
    def connect(self, *, database: str = "master", autocommit: bool = True,
                query_timeout: Optional[int] = None) -> Iterator[pyodbc.Connection]:
        """
        Mở một connection ngắn hạn và tự đóng khi ra khỏi khối `with`.
        - autocommit=True là bắt buộc với BACKUP/RESTORE/ALTER DATABASE.
        - query_timeout: giây; 0 = không giới hạn (dùng cho BACKUP/RESTORE chạy lâu).
        """
        info = self._info
        if info is None:
            raise NotConnectedError("Chưa kết nối SQL Server. Hãy kết nối ở trang \"Kết nối\" trước.")
        conn = pyodbc.connect(info.connection_string(database), autocommit=autocommit,
                              timeout=self.DEFAULT_LOGIN_TIMEOUT)
        try:
            conn.timeout = self.DEFAULT_QUERY_TIMEOUT if query_timeout is None else query_timeout
            yield conn
        finally:
            try:
                conn.close()
            except pyodbc.Error as exc:
                logger.debug("Lỗi khi đóng kết nối SQL Server (bỏ qua): %s", exc)

    def query(self, sql: str, params: Sequence[Any] = (), *, database: str = "master",
              query_timeout: Optional[int] = None) -> List[Any]:
        """Chạy truy vấn và trả về danh sách dòng (pyodbc.Row). Lệnh không trả dữ liệu -> []."""
        with self.connect(database=database, query_timeout=query_timeout) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(sql, tuple(params))
                return cursor.fetchall() if cursor.description else []
            finally:
                cursor.close()

    def execute(self, sql: str, params: Sequence[Any] = (), *, database: str = "master",
                query_timeout: Optional[int] = 0) -> None:
        """
        Chạy một lệnh (BACKUP, RESTORE, ALTER DATABASE, DBCC...) và đọc hết các result set.
        Mặc định không giới hạn thời gian vì các lệnh này có thể chạy rất lâu.
        """
        with self.connect(database=database, query_timeout=query_timeout) as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(sql, tuple(params))
                drain_result_sets(cursor)
            finally:
                cursor.close()
