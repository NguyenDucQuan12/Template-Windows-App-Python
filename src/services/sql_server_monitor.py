"""
Giám sát SQL Server: SQL Server Agent, job sao lưu tự động, lịch sử chạy job, mức độ bao phủ của
sao lưu, nhật ký lỗi (error log), sức khỏe cơ sở dữ liệu và các yêu cầu đang chạy.

Mọi hàm ở đây:
- CHỈ ĐỌC (SELECT và thủ tục hệ thống chỉ đọc) - không thay đổi bất cứ thứ gì trên máy chủ;
- nhận `SqlServerSession` và trả về dataclass thuần Python (không có widget) nên kiểm thử được;
- CHẶN theo thời gian mạng -> chỉ gọi trong luồng nền (BasePage.run_async);
- chịu được việc thiếu quyền: phần nào không đọc được thì bỏ qua kèm một dòng ghi chú (`notes`)
  thay vì làm hỏng cả trang.

Câu hỏi "SQL Server có đang tự sao lưu không?" được trả lời từ ba nguồn độc lập:
  1. SQL Server Agent: dịch vụ có chạy không, có job nào chứa bước BACKUP, job có bật và có lịch không.
     (SQL Server Express KHÔNG có Agent - khi đó sao lưu tự động chỉ có thể đến từ nguồn 2 hoặc 3.)
  2. Lịch sử sao lưu trong msdb: các bản sao lưu có đều đặn không, do tài khoản nào thực hiện, bằng
     thiết bị gì -> nhận ra sao lưu do Task Scheduler/script/phần mềm ngoài thực hiện.
  3. Windows Task Scheduler trên máy đang chạy phần mềm (các tác vụ BK_* do mục "Lịch Backup" tạo).

Lưu ý khi viết truy vấn cho pyodbc: các kiểu sql_variant (SERVERPROPERTY, DATABASEPROPERTYEX,
sys.configurations.value), datetimeoffset và uniqueidentifier phải CAST về kiểu thường, nếu không
pyodbc báo "ODBC SQL type -16/-155 is not yet supported".
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import logging
import re
import subprocess
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from services.sql_server_session import SqlServerSession, quote_literal

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Ngưỡng đánh giá (đổi ở đây nếu chính sách sao lưu của đơn vị khác đi)
# ---------------------------------------------------------------------------
FULL_BACKUP_WARNING_DAYS = 8        # Bản FULL/DIFF gần nhất cũ hơn bấy nhiêu ngày -> cảnh báo
LOG_BACKUP_WARNING_HOURS = 24       # CSDL recovery FULL không có bản LOG trong bấy nhiêu giờ -> cảnh báo
CHECKDB_WARNING_DAYS = 30           # DBCC CHECKDB gần nhất cũ hơn bấy nhiêu ngày -> cảnh báo
LOG_USED_WARNING_PERCENT = 85.0     # Tệp log đã dùng quá mức này -> cảnh báo
VOLUME_FREE_WARNING_PERCENT = 10.0  # Ổ đĩa còn trống dưới mức này -> cảnh báo
AUTOMATIC_MIN_COUNT = 3             # Ít nhất bấy nhiêu bản trong kỳ mới xét là "đều đặn"
AUTOMATIC_MANY_COUNT = 20           # Từ bấy nhiêu bản trong kỳ trở lên thì chắc chắn là tự động
AUTOMATIC_TIME_SPREAD_MINUTES = 45  # Các bản chạy cùng giờ trong ngày (lệch dưới mức này) -> theo lịch

SEVERITY_OK = "ok"
SEVERITY_INFO = "info"
SEVERITY_WARNING = "warning"
SEVERITY_CRITICAL = "critical"
_SEVERITY_ORDER = {SEVERITY_OK: 0, SEVERITY_INFO: 1, SEVERITY_WARNING: 2, SEVERITY_CRITICAL: 3}

ENGINE_EDITION_EXPRESS = 4
ENGINE_EDITION_AZURE_SQL_DATABASE = 5

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def worst_severity(levels: Iterable[str]) -> str:
    """Mức nghiêm trọng cao nhất trong danh sách."""
    result = SEVERITY_OK
    for level in levels:
        if _SEVERITY_ORDER.get(level, 0) > _SEVERITY_ORDER[result]:
            result = level
    return result


# ---------------------------------------------------------------------------
# Định dạng
# ---------------------------------------------------------------------------

def format_moment(value: Any) -> str:
    """Ngày giờ dạng 2026-12-04 21:30:05 (rỗng nếu không có)."""
    return value.strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, dt.datetime) else ""


def format_age(moment: Optional[dt.datetime], now: Optional[dt.datetime] = None) -> str:
    """Khoảng thời gian đã trôi qua kể từ `moment`, ví dụ "3 ngày 4 giờ", "15 phút"."""
    if not isinstance(moment, dt.datetime):
        return ""
    seconds = max(0, int(((now or dt.datetime.now()) - moment).total_seconds()))
    return format_span(seconds)


def format_span(seconds: float) -> str:
    """Số giây -> "2 ngày 3 giờ" / "4 giờ 10 phút" / "15 phút" / "40 giây"."""
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:
        return f"{days} ngày {hours} giờ" if hours else f"{days} ngày"
    if hours:
        return f"{hours} giờ {minutes} phút" if minutes else f"{hours} giờ"
    if minutes:
        return f"{minutes} phút"
    return f"{secs} giây"


def format_interval(seconds: Optional[float]) -> str:
    """Chu kỳ trung bình giữa hai bản sao lưu, ví dụ "~15 phút/lần", "~7 ngày/lần"."""
    if not seconds or seconds <= 0:
        return ""
    if seconds < 90 * 60:
        return f"~{max(1, round(seconds / 60))} phút/lần"
    if seconds < 36 * 3600:
        return f"~{round(seconds / 3600)} giờ/lần"
    return f"~{round(seconds / 86400)} ngày/lần"


def format_size(byte_count: Optional[float]) -> str:
    """Dung lượng dạng dễ đọc (KB/MB/GB/TB)."""
    if byte_count is None:
        return ""
    value = float(byte_count)
    for unit in ("B", "KB", "MB", "GB"):
        if abs(value) < 1024.0:
            return f"{value:,.0f} {unit}" if unit in ("B", "KB") else f"{value:,.1f} {unit}"
        value /= 1024.0
    return f"{value:,.2f} TB"


def agent_datetime(date_number: Any, time_number: Any) -> Optional[dt.datetime]:
    """
    Đổi cặp số nguyên của msdb (ngày YYYYMMDD, giờ HHMMSS) thành datetime.
    Trả None nếu ngày bằng 0 (chưa từng chạy / không có lịch).
    """
    try:
        date_number = int(date_number or 0)
        time_number = int(time_number or 0)
        if date_number <= 0:
            return None
        return dt.datetime(date_number // 10000, date_number // 100 % 100, date_number % 100,
                           time_number // 10000, time_number // 100 % 100, time_number % 100)
    except (TypeError, ValueError):
        return None


def agent_duration(duration_number: Any) -> str:
    """Thời lượng kiểu msdb (số nguyên HHMMSS, giờ có thể vượt 99) -> "H:MM:SS"."""
    try:
        value = int(duration_number or 0)
    except (TypeError, ValueError):
        return ""
    return f"{value // 10000}:{value // 100 % 100:02d}:{value % 100:02d}"


def _clock(time_number: Any) -> str:
    try:
        value = int(time_number or 0)
    except (TypeError, ValueError):
        value = 0
    return f"{value // 10000:02d}:{value // 100 % 100:02d}"


_WEEKDAY_BITS = ((2, "Thứ 2"), (4, "Thứ 3"), (8, "Thứ 4"), (16, "Thứ 5"), (32, "Thứ 6"),
                 (64, "Thứ 7"), (1, "Chủ nhật"))
_RELATIVE_NAMES = {1: "đầu tiên", 2: "thứ hai", 4: "thứ ba", 8: "thứ tư", 16: "cuối cùng"}
_RELATIVE_DAYS = {1: "Chủ nhật", 2: "Thứ 2", 3: "Thứ 3", 4: "Thứ 4", 5: "Thứ 5", 6: "Thứ 6",
                  7: "Thứ 7", 8: "ngày", 9: "ngày làm việc", 10: "ngày cuối tuần"}


def describe_schedule(freq_type: Any, freq_interval: Any = 0, freq_subday_type: Any = 1,
                      freq_subday_interval: Any = 0, freq_relative_interval: Any = 0,
                      freq_recurrence_factor: Any = 0, active_start_time: Any = 0) -> str:
    """
    Diễn giải lịch của SQL Server Agent (các cột freq_* của msdb.dbo.sysschedules) thành tiếng Việt,
    ví dụ "Hằng ngày lúc 01:00", "Hằng tuần vào Thứ 2, Thứ 5, mỗi 15 phút từ 08:00".
    """
    def number(value: Any) -> int:
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    freq_type, interval = number(freq_type), number(freq_interval)
    factor = number(freq_recurrence_factor)
    if freq_type == 64:
        return "Khi SQL Server Agent khởi động"
    if freq_type == 128:
        return "Khi máy chủ rảnh (CPU nhàn rỗi)"
    if freq_type == 1:
        day_part = "Một lần"
    elif freq_type == 4:
        day_part = "Hằng ngày" if interval <= 1 else f"Mỗi {interval} ngày"
    elif freq_type == 8:
        days = [name for bit, name in _WEEKDAY_BITS if interval & bit]
        every = "Hằng tuần" if factor <= 1 else f"Mỗi {factor} tuần"
        day_part = f"{every} vào {', '.join(days)}" if days else every
    elif freq_type == 16:
        every = "Hằng tháng" if factor <= 1 else f"Mỗi {factor} tháng"
        day_part = f"{every} vào ngày {interval}"
    elif freq_type == 32:
        every = "Hằng tháng" if factor <= 1 else f"Mỗi {factor} tháng"
        which = _RELATIVE_NAMES.get(number(freq_relative_interval), "")
        day_part = f"{every} vào {_RELATIVE_DAYS.get(interval, 'ngày')} {which}".rstrip()
    else:
        return f"Lịch không xác định (freq_type={freq_type})"

    subday_type, subday_interval = number(freq_subday_type), number(freq_subday_interval)
    start = _clock(active_start_time)
    units = {2: "giây", 4: "phút", 8: "giờ"}
    if subday_type in units and subday_interval > 0:
        return f"{day_part}, mỗi {subday_interval} {units[subday_type]} từ {start}"
    return f"{day_part} lúc {start}"


_SECRET_ARGUMENT = re.compile(
    r"(?i)((?:-SqlPass|-Password|-Passwd|-Pass|-Pwd|/RP|/P)\s+)(\"[^\"]*\"|'[^']*'|\S+)")
_SQLCMD_PASSWORD = re.compile(r"(\s-P\s+)(\"[^\"]*\"|'[^']*'|\S+)")
_SQL_PASSWORD = re.compile(r"(?i)(PASSWORD\s*=\s*)N?'(?:[^']|'')*'")


def mask_secrets(text: Any) -> str:
    """
    Che mật khẩu trong dòng lệnh / câu SQL trước khi hiển thị hoặc ghi ra tệp
    (ví dụ -SqlPass xxx, sqlcmd -P xxx, /RP xxx, PASSWORD = 'xxx').
    """
    value = "" if text is None else str(text)
    value = _SECRET_ARGUMENT.sub(r"\1***", value)
    value = _SQLCMD_PASSWORD.sub(r"\1***", value)
    return _SQL_PASSWORD.sub(r"\1'***'", value)


def _short(text: Any, limit: int = 200) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= limit else value[:limit - 3] + "..."


def _try_query(sql: SqlServerSession, statement: str, params: Sequence[Any] = (), *,
               notes: Optional[List[str]] = None, label: str = "",
               query_timeout: int = 60, database: str = "master") -> Optional[List[Tuple[Any, ...]]]:
    """
    Chạy một truy vấn tùy chọn. Lỗi (thiếu quyền, phiên bản SQL Server không có đối tượng đó...) được
    ghi vào `notes` và hàm trả về None để nơi gọi bỏ qua phần này.
    """
    try:
        return [tuple(row) for row in sql.query(statement, params, database=database,
                                                query_timeout=query_timeout)]
    except Exception as error:  # pylint: disable=broad-except
        logger.info("Không đọc được %s: %s", label or "dữ liệu giám sát", _short(error, 300))
        if notes is not None and label:
            notes.append(f"Không đọc được {label}: {_short(error, 160)}")
        return None


# ---------------------------------------------------------------------------
# Tổng quan máy chủ và SQL Server Agent
# ---------------------------------------------------------------------------

@dataclass
class ServiceInfo:
    """Một dịch vụ của SQL Server (theo sys.dm_server_services)."""
    name: str
    startup: str
    status: str
    account: str
    started: Optional[dt.datetime] = None


@dataclass
class AgentStatus:
    """Tình trạng SQL Server Agent."""
    available: bool                     # False: phiên bản không có Agent (Express, Azure SQL Database)
    running: Optional[bool]             # None: không xác định được (thiếu quyền)
    startup: str = ""
    account: str = ""
    summary: str = ""                   # Câu mô tả tiếng Việt
    severity: str = SEVERITY_OK


@dataclass
class ServerOverview:
    """Thông tin chung của máy chủ SQL đang kết nối."""
    server_name: str = ""
    machine_name: str = ""
    edition: str = ""
    version: str = ""
    product_level: str = ""
    engine_edition: int = 0
    start_time: Optional[dt.datetime] = None
    login: str = ""
    is_sysadmin: bool = False
    services: List[ServiceInfo] = field(default_factory=list)
    agent: AgentStatus = field(default_factory=lambda: AgentStatus(True, None))
    notes: List[str] = field(default_factory=list)

    @property
    def title(self) -> str:
        """Một dòng nhận diện máy chủ."""
        level = f" {self.product_level}" if self.product_level else ""
        return f"{self.server_name} - SQL Server {self.version}{level} ({self.edition})"


_SERVER_PROPERTIES_SQL = """
SELECT CAST(SERVERPROPERTY('ServerName') AS nvarchar(256)),
       CAST(SERVERPROPERTY('MachineName') AS nvarchar(256)),
       CAST(SERVERPROPERTY('Edition') AS nvarchar(256)),
       CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(64)),
       CAST(SERVERPROPERTY('ProductLevel') AS nvarchar(64)),
       CAST(SERVERPROPERTY('EngineEdition') AS int),
       SUSER_SNAME(),
       CAST(ISNULL(IS_SRVROLEMEMBER('sysadmin'), 0) AS int);
"""

_SERVICES_SQL = """
SELECT servicename, startup_type_desc, status_desc, service_account,
       CAST(last_startup_time AS datetime2(0))
FROM sys.dm_server_services;
"""


def load_server_overview(sql: SqlServerSession) -> ServerOverview:
    """Phiên bản, thời điểm khởi động, tài khoản đang kết nối, các dịch vụ và tình trạng Agent."""
    overview = ServerOverview()
    row = sql.query(_SERVER_PROPERTIES_SQL)[0]
    (overview.server_name, overview.machine_name, overview.edition, overview.version,
     overview.product_level, engine_edition, overview.login, is_sysadmin) = row
    overview.engine_edition = int(engine_edition or 0)
    overview.is_sysadmin = bool(is_sysadmin)

    started = _try_query(sql, "SELECT sqlserver_start_time FROM sys.dm_os_sys_info;",
                         notes=overview.notes, label="thời điểm khởi động máy chủ")
    if started:
        overview.start_time = started[0][0]

    services = _try_query(sql, _SERVICES_SQL, notes=overview.notes, label="danh sách dịch vụ")
    for name, startup, status, account, started_at in services or []:
        overview.services.append(ServiceInfo(str(name or ""), str(startup or ""), str(status or ""),
                                             str(account or ""), started_at))
    overview.agent = _resolve_agent_status(sql, overview, services is not None)
    return overview


def _resolve_agent_status(sql: SqlServerSession, overview: ServerOverview,
                          services_known: bool) -> AgentStatus:
    if overview.engine_edition == ENGINE_EDITION_EXPRESS:
        return AgentStatus(
            available=False, running=False, severity=SEVERITY_INFO,
            summary=("KHÔNG CÓ - SQL Server Express không có SQL Server Agent, nên máy chủ này không thể "
                     "tự sao lưu bằng Agent. Sao lưu tự động (nếu có) phải do Windows Task Scheduler, "
                     "script hoặc phần mềm bên ngoài thực hiện."))
    if overview.engine_edition == ENGINE_EDITION_AZURE_SQL_DATABASE:
        return AgentStatus(
            available=False, running=False, severity=SEVERITY_INFO,
            summary=("KHÔNG CÓ - Azure SQL Database không có SQL Server Agent; việc sao lưu do nền tảng "
                     "Azure tự thực hiện."))

    for service in overview.services:
        if service.name.lower().startswith("sql server agent"):
            running = service.status.lower() == "running"
            if running:
                summary = f"ĐANG CHẠY (khởi động: {service.startup}; tài khoản: {service.account})"
                severity = SEVERITY_OK
            else:
                summary = (f"ĐANG DỪNG (trạng thái: {service.status}; khởi động: {service.startup}) - "
                           "mọi job của Agent, kể cả job sao lưu, sẽ KHÔNG chạy cho tới khi dịch vụ "
                           "được bật lại.")
                severity = SEVERITY_CRITICAL
            return AgentStatus(True, running, service.startup, service.account, summary, severity)

    # Không đọc được sys.dm_server_services (thiếu quyền VIEW SERVER STATE): suy đoán từ cấu hình
    # "Agent XPs" - SQL Server tự bật tùy chọn này khi Agent khởi động và tắt khi Agent dừng.
    rows = _try_query(sql, "SELECT CAST(value_in_use AS int) FROM sys.configurations "
                           "WHERE name = N'Agent XPs';")
    if rows:
        running = bool(rows[0][0])
        note = "" if services_known else " (suy đoán từ cấu hình 'Agent XPs' vì thiếu quyền xem dịch vụ)"
        if running:
            return AgentStatus(True, True, summary="ĐANG CHẠY" + note)
        return AgentStatus(True, False, severity=SEVERITY_CRITICAL,
                           summary="ĐANG DỪNG" + note + " - các job của Agent sẽ không chạy.")
    return AgentStatus(True, None, severity=SEVERITY_WARNING,
                       summary="Không xác định được (tài khoản đang kết nối thiếu quyền VIEW SERVER STATE).")


# ---------------------------------------------------------------------------
# Job của SQL Server Agent
# ---------------------------------------------------------------------------

@dataclass
class JobStep:
    """Một bước của job."""
    step_id: int
    name: str
    subsystem: str
    database: str
    command: str            # Đã che mật khẩu


@dataclass
class JobSchedule:
    """Một lịch gắn với job."""
    name: str
    enabled: bool
    description: str
    next_run: Optional[dt.datetime] = None


@dataclass
class AgentJob:
    """Một job của SQL Server Agent kèm đánh giá "có phải job sao lưu không"."""
    job_id: str
    name: str
    enabled: bool
    owner: str = ""
    category: str = ""
    description: str = ""
    steps: List[JobStep] = field(default_factory=list)
    schedules: List[JobSchedule] = field(default_factory=list)
    is_backup: bool = False
    backup_kind: str = ""               # "Lệnh T-SQL BACKUP", "Ola Hallengren", "Kế hoạch bảo trì"...
    targets: List[str] = field(default_factory=list)    # CSDL được nhắc tới; ["*"] = mọi CSDL
    targets_known: bool = True          # False: không xác định được CSDL đích từ nội dung lệnh
    running: bool = False
    next_run: Optional[dt.datetime] = None
    last_run: Optional[dt.datetime] = None
    last_outcome: str = ""
    last_outcome_code: Optional[int] = None
    last_duration: str = ""
    last_message: str = ""

    @property
    def scheduled(self) -> bool:
        """Job đang bật và có ít nhất một lịch đang bật."""
        return self.enabled and any(schedule.enabled for schedule in self.schedules)

    @property
    def schedule_text(self) -> str:
        """Mô tả các lịch đang bật (hoặc ghi chú nếu không có)."""
        active = [schedule.description for schedule in self.schedules if schedule.enabled]
        if active:
            return "; ".join(active)
        return "(lịch đang tắt)" if self.schedules else "(không có lịch)"

    @property
    def targets_text(self) -> str:
        """CSDL đích dạng chữ."""
        if not self.is_backup:
            return ""
        if not self.targets_known:
            return "(không xác định từ lệnh)"
        if "*" in self.targets:
            return "Tất cả CSDL"
        return ", ".join(self.targets)

    def covers(self, database: str) -> Optional[bool]:
        """Job có sao lưu `database` không: True / False / None (không xác định được)."""
        if not self.is_backup:
            return False
        if not self.targets_known:
            return None
        lowered = database.lower()
        system = lowered in ("master", "model", "msdb")
        for target in self.targets:
            key = target.lower()
            if key in ("*", "all_databases"):
                return True
            if key == "user_databases" and not system:
                return True
            if key == "system_databases" and system:
                return True
            if key == lowered:
                return True
        return False


JOB_OUTCOMES = {0: "Thất bại", 1: "Thành công", 2: "Thử lại", 3: "Đã hủy", 4: "Đang chạy",
                5: "Chưa rõ"}

_BACKUP_STATEMENT = re.compile(
    r"(?i)\bBACKUP\s+(?:DATABASE|LOG)\s+(\[[^\]]+\]|\"[^\"]+\"|@\w+|[\w$#]+)")
_OLA_DATABASES = re.compile(r"(?i)@Databases\s*=\s*N?'([^']*)'")
_SP_BACKUP_DATABASES = re.compile(r"(?i)@databaseName\s*=\s*N?'([^']*)'")
_USP_BACKUP_DATABASE = re.compile(r"(?i)@Database\s*=\s*N?'((?:[^']|'')+)'")
_POWERSHELL_BACKUP = re.compile(r"(?i)\b(Backup-SqlDatabase|Backup-DbaDatabase)\b")
_POWERSHELL_DATABASE = re.compile(r"(?i)-Database\s+(\"[^\"]+\"|'[^']+'|[\w$#\[\]]+)")


def detect_backup_command(command: str, subsystem: str = "") -> Tuple[bool, str, List[str], bool]:
    """
    Xét nội dung một bước job có phải lệnh sao lưu không.
    Trả về (là sao lưu?, loại, danh sách CSDL đích, xác định được đích?).
    Danh sách đích có thể chứa "*" (mọi CSDL), USER_DATABASES, SYSTEM_DATABASES (quy ước của
    bộ script Ola Hallengren).
    """
    text = command or ""
    if re.search(r"(?i)\bDatabaseBackup\b", text):
        match = _OLA_DATABASES.search(text)
        if match:
            targets = [item.strip() for item in match.group(1).split(",") if item.strip()]
            return True, "Ola Hallengren DatabaseBackup", targets, True
        return True, "Ola Hallengren DatabaseBackup", [], False

    if re.search(r"(?i)\bsp_BackupDatabases\b", text):
        match = _SP_BACKUP_DATABASES.search(text)
        if match and match.group(1).strip():
            return True, "sp_BackupDatabases", [match.group(1).strip()], True
        return True, "sp_BackupDatabases", ["*"], True

    if re.search(r"(?i)\busp_BackupDatabase\b", text):
        # Thủ tục trong assets/sql/sql_agent_backup_jobs.sql: EXEC ... @Database = N'Ten', ...
        match = _USP_BACKUP_DATABASE.search(text)
        if match:
            return True, "usp_BackupDatabase", [match.group(1).replace("''", "'")], True
        return True, "usp_BackupDatabase", [], False

    statements = _BACKUP_STATEMENT.findall(text)
    if statements:
        targets: List[str] = []
        known = True
        for name in statements:
            if name.startswith("@"):
                known = False       # BACKUP DATABASE @ten: CSDL do biến quyết định lúc chạy
                continue
            cleaned = name.strip("[]\"")
            if cleaned.lower() not in (item.lower() for item in targets):
                targets.append(cleaned)
        return True, "Lệnh T-SQL BACKUP", targets, known and bool(targets)

    if _POWERSHELL_BACKUP.search(text):
        targets = [item.strip("\"'[]") for item in _POWERSHELL_DATABASE.findall(text)]
        return True, "PowerShell (Backup-SqlDatabase)", targets, bool(targets)

    if re.search(r"(?i)\bsqlmaint\b.*-BkUp", text, re.S):
        return True, "Kế hoạch bảo trì kiểu cũ (sqlmaint)", [], False

    if (subsystem or "").upper() in ("CMDEXEC", "POWERSHELL") and re.search(r"(?i)backup", text) \
            and re.search(r"(?i)sqlcmd|\.ps1|\.bat|\.cmd", text):
        return True, "Script ngoài (tên lệnh có chữ 'backup')", [], False
    return False, "", [], True


_JOBS_SQL = """
SELECT CAST(j.job_id AS nvarchar(36)), j.name, j.enabled, j.description,
       SUSER_SNAME(j.owner_sid), c.name
FROM msdb.dbo.sysjobs AS j
LEFT JOIN msdb.dbo.syscategories AS c ON c.category_id = j.category_id
ORDER BY j.name;
"""
_JOB_STEPS_SQL = """
SELECT CAST(job_id AS nvarchar(36)), step_id, step_name, subsystem, database_name, command
FROM msdb.dbo.sysjobsteps
ORDER BY job_id, step_id;
"""
_JOB_SCHEDULES_SQL = """
SELECT CAST(js.job_id AS nvarchar(36)), s.name, s.enabled, s.freq_type, s.freq_interval,
       s.freq_subday_type, s.freq_subday_interval, s.freq_relative_interval,
       s.freq_recurrence_factor, s.active_start_time, js.next_run_date, js.next_run_time
FROM msdb.dbo.sysjobschedules AS js
JOIN msdb.dbo.sysschedules AS s ON s.schedule_id = js.schedule_id;
"""
_JOB_ACTIVITY_SQL = """
SELECT CAST(ja.job_id AS nvarchar(36)), ja.next_scheduled_run_date, ja.start_execution_date,
       ja.stop_execution_date
FROM msdb.dbo.sysjobactivity AS ja
WHERE ja.session_id = (SELECT MAX(session_id) FROM msdb.dbo.syssessions);
"""
_JOB_LAST_OUTCOME_SQL = """
SELECT CAST(job_id AS nvarchar(36)), last_run_outcome, last_run_date, last_run_time,
       last_run_duration, last_outcome_message
FROM msdb.dbo.sysjobservers;
"""
# Job của kế hoạch bảo trì (Maintenance Plan) mà gói SSIS có chứa tác vụ Backup Database
_MAINTENANCE_BACKUP_JOBS_SQL = """
SELECT CAST(sp.job_id AS nvarchar(36)), p.name,
       CASE WHEN CAST(CAST(p.packagedata AS varbinary(max)) AS varchar(max))
                 LIKE '%DbMaintenanceBackupTask%' THEN 1 ELSE 0 END
FROM msdb.dbo.sysmaintplan_subplans AS sp
JOIN msdb.dbo.sysssispackages AS p ON p.id = sp.plan_id;
"""


def load_agent_jobs(sql: SqlServerSession, notes: Optional[List[str]] = None) -> List[AgentJob]:
    """
    Mọi job của SQL Server Agent kèm các bước, lịch, lần chạy gần nhất/kế tiếp và đánh giá job nào
    là job sao lưu. Job sao lưu được xếp lên đầu. Không đọc được msdb thì trả danh sách rỗng và
    ghi lý do vào `notes`.
    """
    notes = notes if notes is not None else []
    rows = _try_query(sql, _JOBS_SQL, notes=notes, label="danh sách job của SQL Server Agent")
    if rows is None:
        return []
    jobs: Dict[str, AgentJob] = {}
    for job_id, name, enabled, description, owner, category in rows:
        jobs[str(job_id).upper()] = AgentJob(
            job_id=str(job_id), name=str(name or ""), enabled=bool(enabled),
            owner=str(owner or ""), category=str(category or ""),
            description=str(description or ""))

    for job_id, step_id, step_name, subsystem, database, command in \
            _try_query(sql, _JOB_STEPS_SQL, notes=notes, label="các bước của job") or []:
        job = jobs.get(str(job_id).upper())
        if job is not None:
            job.steps.append(JobStep(int(step_id or 0), str(step_name or ""), str(subsystem or ""),
                                     str(database or ""), mask_secrets(command)))

    for row in _try_query(sql, _JOB_SCHEDULES_SQL, notes=notes, label="lịch của job") or []:
        job = jobs.get(str(row[0]).upper())
        if job is not None:
            job.schedules.append(JobSchedule(
                name=str(row[1] or ""), enabled=bool(row[2]),
                description=describe_schedule(*row[3:10]),
                next_run=agent_datetime(row[10], row[11])))

    for job_id, next_run, started, stopped in \
            _try_query(sql, _JOB_ACTIVITY_SQL, notes=notes, label="hoạt động của job") or []:
        job = jobs.get(str(job_id).upper())
        if job is not None:
            job.next_run = next_run
            job.running = started is not None and stopped is None

    for job_id, outcome, run_date, run_time, duration, message in \
            _try_query(sql, _JOB_LAST_OUTCOME_SQL, notes=notes, label="kết quả chạy job") or []:
        job = jobs.get(str(job_id).upper())
        if job is not None:
            job.last_run = agent_datetime(run_date, run_time)
            if job.last_run is not None:
                job.last_outcome_code = int(outcome) if outcome is not None else None
                job.last_outcome = JOB_OUTCOMES.get(job.last_outcome_code, "Chưa rõ")
                job.last_duration = agent_duration(duration)
                job.last_message = str(message or "")
            else:
                job.last_outcome = "Chưa chạy"

    # Kế hoạch bảo trì: không có ở mọi phiên bản / không phải lúc nào cũng có quyền đọc -> tùy chọn
    maintenance = _try_query(sql, _MAINTENANCE_BACKUP_JOBS_SQL) or []
    maintenance_jobs = {str(job_id).upper(): (str(plan or ""), bool(has_backup))
                        for job_id, plan, has_backup in maintenance}

    for key, job in jobs.items():
        if job.next_run is None:
            upcoming = [schedule.next_run for schedule in job.schedules
                        if schedule.enabled and schedule.next_run is not None]
            job.next_run = min(upcoming) if upcoming else None
        _classify_job(job, maintenance_jobs.get(key))

    return sorted(jobs.values(), key=lambda job: (not job.is_backup, not job.enabled, job.name.lower()))


def _classify_job(job: AgentJob, maintenance: Optional[Tuple[str, bool]]) -> None:
    """Gắn nhãn job sao lưu dựa trên nội dung các bước (và gói kế hoạch bảo trì nếu có)."""
    kinds: List[str] = []
    targets: List[str] = []
    known = True
    for step in job.steps:
        is_backup, kind, step_targets, step_known = detect_backup_command(step.command, step.subsystem)
        if not is_backup:
            continue
        job.is_backup = True
        if kind not in kinds:
            kinds.append(kind)
        known = known and step_known
        for target in step_targets:
            if target.lower() not in (item.lower() for item in targets):
                targets.append(target)
    if maintenance is not None:
        plan_name, has_backup_task = maintenance
        if has_backup_task:
            job.is_backup = True
            kinds.append(f"Kế hoạch bảo trì '{plan_name}' (có tác vụ Backup Database)")
            known = False       # CSDL đích nằm trong gói SSIS, không đọc được từ lệnh của job
        elif not job.is_backup:
            job.backup_kind = f"Kế hoạch bảo trì '{plan_name}' (không có tác vụ sao lưu)"
    if job.is_backup:
        job.backup_kind = "; ".join(kinds)
        job.targets = targets
        job.targets_known = known and bool(targets)


# ---------------------------------------------------------------------------
# Lịch sử chạy job
# ---------------------------------------------------------------------------

@dataclass
class JobRun:
    """Một dòng lịch sử chạy job (step_id = 0 là kết quả chung của cả job)."""
    job_name: str
    step_id: int
    step_name: str
    status_code: int
    status: str
    started: Optional[dt.datetime]
    duration: str
    message: str

    @property
    def failed(self) -> bool:
        """Lần chạy thất bại hoặc bị hủy."""
        return self.status_code in (0, 3)


def load_job_history(sql: SqlServerSession, *, days: int = 7, limit: int = 500,
                     only_failed: bool = False, job_name: Optional[str] = None,
                     outcomes_only: bool = False) -> List[JobRun]:
    """
    Lịch sử chạy job trong `days` ngày gần đây (mới nhất trước), tối đa `limit` dòng.
    - only_failed  : chỉ các lần thất bại/bị hủy.
    - job_name     : chỉ một job.
    - outcomes_only: chỉ dòng kết quả chung của job (bỏ các dòng từng bước).
    """
    days = max(1, min(3650, int(days)))
    limit = max(1, min(20000, int(limit)))
    since = int((dt.date.today() - dt.timedelta(days=days)).strftime("%Y%m%d"))
    conditions = ["h.run_date >= ?"]
    params: List[Any] = [since]
    if only_failed:
        conditions.append("h.run_status IN (0, 3)")
    if outcomes_only:
        conditions.append("h.step_id = 0")
    if job_name:
        conditions.append("j.name = ?")
        params.append(job_name)
    statement = f"""
SELECT TOP ({limit}) j.name, h.step_id, h.step_name, h.run_status, h.run_date, h.run_time,
       h.run_duration, h.message
FROM msdb.dbo.sysjobhistory AS h
JOIN msdb.dbo.sysjobs AS j ON j.job_id = h.job_id
WHERE {' AND '.join(conditions)}
ORDER BY h.instance_id DESC;
"""
    runs = []
    for name, step_id, step_name, status, run_date, run_time, duration, message in \
            sql.query(statement, params, query_timeout=60):
        code = int(status) if status is not None else 5
        runs.append(JobRun(
            job_name=str(name or ""), step_id=int(step_id or 0),
            step_name=str(step_name or ""), status_code=code,
            status=JOB_OUTCOMES.get(code, "Chưa rõ"), started=agent_datetime(run_date, run_time),
            duration=agent_duration(duration), message=mask_secrets(message)))
    return runs


# ---------------------------------------------------------------------------
# Mức độ bao phủ của sao lưu
# ---------------------------------------------------------------------------

BACKUP_TYPE_NAMES = {"D": "FULL", "I": "DIFF", "L": "LOG", "F": "FILE", "G": "FILE DIFF",
                     "P": "PARTIAL", "Q": "PARTIAL DIFF"}
_DEVICE_NAMES = {2: "đĩa", 5: "băng từ", 7: "thiết bị ảo (phần mềm sao lưu bên ngoài)",
                 9: "Azure Storage (URL)", 105: "thiết bị sao lưu cố định"}
_AGENT_ACCOUNT = re.compile(r"(?i)sqlserveragent|sqlagent\$")


@dataclass
class BackupPattern:
    """Thống kê các bản sao lưu cùng loại của một CSDL trong kỳ xét."""
    backup_type: str                    # FULL / DIFF / LOG
    count: int = 0
    first: Optional[dt.datetime] = None
    last: Optional[dt.datetime] = None
    users: List[str] = field(default_factory=list)
    devices: List[str] = field(default_factory=list)
    total_bytes: float = 0.0
    time_spread_seconds: Optional[float] = None    # Độ lệch giờ-trong-ngày giữa các bản
    median_interval_seconds: Optional[float] = None    # Khoảng cách điển hình giữa hai bản liên tiếp

    @property
    def interval_seconds(self) -> Optional[float]:
        """
        Chu kỳ sao lưu. Ưu tiên TRUNG VỊ của khoảng cách giữa hai bản liên tiếp: máy tắt qua đêm hay
        nghỉ cuối tuần tạo ra vài khoảng trống rất dài, làm giá trị trung bình lệch xa chu kỳ thật.
        """
        if self.median_interval_seconds:
            return self.median_interval_seconds
        if self.count < 2 or self.first is None or self.last is None:
            return None
        return (self.last - self.first).total_seconds() / (self.count - 1)

    @property
    def looks_scheduled(self) -> bool:
        """Các bản sao lưu loại này có vẻ được chạy theo lịch (không phải bấm tay)."""
        if self.count >= AUTOMATIC_MANY_COUNT:
            return True
        if self.count < AUTOMATIC_MIN_COUNT:
            return False
        return (self.time_spread_seconds is not None
                and self.time_spread_seconds <= AUTOMATIC_TIME_SPREAD_MINUTES * 60)


@dataclass
class DatabaseBackupStatus:
    """Tình trạng sao lưu của một CSDL."""
    name: str
    state: str
    recovery_model: str
    created: Optional[dt.datetime] = None
    is_system: bool = False
    read_only: bool = False
    last_full: Optional[dt.datetime] = None
    last_diff: Optional[dt.datetime] = None
    last_log: Optional[dt.datetime] = None
    patterns: Dict[str, BackupPattern] = field(default_factory=dict)
    agent_jobs: List[str] = field(default_factory=list)         # Job Agent đang bật + có lịch sao lưu CSDL này
    possible_agent_jobs: List[str] = field(default_factory=list)    # Job sao lưu không rõ CSDL đích
    automatic: str = "none"             # agent | scheduled | stopped | manual | none
    automatic_text: str = ""
    severity: str = SEVERITY_OK
    issues: List[str] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        """Câu đánh giá ngắn hiển thị trong bảng."""
        return "; ".join(self.issues) if self.issues else "Đạt"


@dataclass
class BackupOverview:
    """Kết quả kiểm tra "máy chủ có đang tự sao lưu không"."""
    server: ServerOverview
    jobs: List[AgentJob]
    databases: List[DatabaseBackupStatus]
    window_days: int
    checked_at: dt.datetime
    notes: List[str] = field(default_factory=list)

    @property
    def backup_jobs(self) -> List[AgentJob]:
        """Các job của Agent được nhận diện là job sao lưu."""
        return [job for job in self.jobs if job.is_backup]

    def summary_lines(self) -> List[str]:
        """Các dòng kết luận hiển thị ở đầu trang."""
        lines = [self.server.title,
                 f"SQL Server Agent: {self.server.agent.summary}"]
        backup_jobs = self.backup_jobs
        if self.server.agent.available:
            if backup_jobs:
                scheduled = [job for job in backup_jobs if job.scheduled]
                lines.append(f"Job sao lưu của Agent: {len(backup_jobs)} job, trong đó {len(scheduled)} "
                             "job đang bật và có lịch.")
                failed = [job.name for job in backup_jobs if job.last_outcome_code == 0]
                if failed:
                    lines.append("  ! Lần chạy gần nhất THẤT BẠI: " + ", ".join(failed))
            else:
                lines.append("Job sao lưu của Agent: KHÔNG có job nào chứa lệnh sao lưu.")

        counted = [item for item in self.databases if item.state == "ONLINE"]
        by_kind = {kind: [item.name for item in counted if item.automatic == kind]
                   for kind in ("agent", "scheduled", "stopped", "manual", "none")}
        protected = len(by_kind["agent"]) + len(by_kind["scheduled"])
        lines.append(f"Kết luận ({self.window_days} ngày gần đây): {protected}/{len(counted)} CSDL đang "
                     f"được sao lưu tự động (qua Agent: {len(by_kind['agent'])}; qua Task Scheduler/"
                     f"script/phần mềm ngoài: {len(by_kind['scheduled'])}).")
        if by_kind["stopped"]:
            lines.append("  ! Từng được sao lưu đều đặn nhưng ĐÃ NGỪNG: " + ", ".join(by_kind["stopped"]))
        if by_kind["manual"]:
            lines.append("  - Chỉ có bản sao lưu lẻ (không theo lịch): " + ", ".join(by_kind["manual"]))
        if by_kind["none"]:
            lines.append("  ! Không có bản sao lưu nào trong kỳ: " + ", ".join(by_kind["none"]))
        lines.extend("  (" + note + ")" for note in self.notes + self.server.notes)
        return lines


_DATABASES_SQL = """
SELECT name, state_desc, recovery_model_desc, create_date, is_read_only
FROM sys.databases
WHERE name <> N'tempdb' AND source_database_id IS NULL
ORDER BY name;
"""
# Chỉ tính bản sao lưu thực hiện TRÊN máy chủ này: khi khôi phục một tệp .bak lấy từ máy khác,
# msdb cũng ghi lại bản sao lưu gốc (với server_name của máy kia).
_SERVER_FILTER = ("(bs.server_name = CAST(SERVERPROPERTY('ServerName') AS nvarchar(128)) "
                  "OR bs.server_name = @@SERVERNAME)")
_LAST_BACKUPS_SQL = f"""
SELECT bs.database_name, bs.type, MAX(bs.backup_finish_date)
FROM msdb.dbo.backupset AS bs
WHERE {_SERVER_FILTER}
GROUP BY bs.database_name, bs.type;
"""
_BACKUP_PATTERNS_SQL = f"""
SELECT bs.database_name, bs.type, bs.user_name, bmf.device_type,
       COUNT(*) AS backup_count,
       MIN(bs.backup_start_date) AS first_start,
       MAX(bs.backup_start_date) AS last_start,
       SUM(CAST(COALESCE(bs.compressed_backup_size, bs.backup_size, 0) AS float)) AS total_bytes,
       MIN(DATEDIFF(SECOND, CAST(CAST(bs.backup_start_date AS date) AS datetime), bs.backup_start_date)),
       MAX(DATEDIFF(SECOND, CAST(CAST(bs.backup_start_date AS date) AS datetime), bs.backup_start_date))
FROM msdb.dbo.backupset AS bs
LEFT JOIN msdb.dbo.backupmediafamily AS bmf
       ON bmf.media_set_id = bs.media_set_id AND bmf.family_sequence_number = 1
WHERE bs.backup_start_date >= DATEADD(DAY, -?, GETDATE()) AND {_SERVER_FILTER}
GROUP BY bs.database_name, bs.type, bs.user_name, bmf.device_type;
"""
# Trung vị khoảng cách giữa hai bản sao lưu liên tiếp cùng loại (cần SQL Server 2012 trở lên;
# phiên bản cũ hơn sẽ báo lỗi cú pháp và chương trình dùng giá trị trung bình thay thế)
_BACKUP_MEDIAN_GAP_SQL = f"""
WITH gaps AS (
    SELECT bs.database_name, bs.type,
           DATEDIFF(SECOND,
                    LAG(bs.backup_start_date) OVER (PARTITION BY bs.database_name, bs.type
                                                    ORDER BY bs.backup_start_date),
                    bs.backup_start_date) AS gap_seconds
    FROM msdb.dbo.backupset AS bs
    WHERE bs.backup_start_date >= DATEADD(DAY, -?, GETDATE()) AND {_SERVER_FILTER}
)
SELECT DISTINCT database_name, type,
       PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY gap_seconds)
           OVER (PARTITION BY database_name, type)
FROM gaps
WHERE gap_seconds IS NOT NULL AND gap_seconds > 0;
"""


def load_backup_overview(sql: SqlServerSession, window_days: int = 30) -> BackupOverview:
    """
    Kiểm tra toàn diện việc sao lưu tự động của máy chủ: tình trạng Agent, các job sao lưu và,
    với từng CSDL, bản sao lưu gần nhất + có được sao lưu theo lịch hay không + cảnh báo.
    """
    window_days = max(1, min(365, int(window_days)))
    notes: List[str] = []
    server = load_server_overview(sql)
    jobs = load_agent_jobs(sql, notes) if server.agent.available else []
    databases = _load_database_backup_status(sql, window_days, notes)
    now = dt.datetime.now()
    for database in databases:
        _attach_agent_jobs(database, jobs, server.agent)
        assess_backup_status(database, now=now)
    return BackupOverview(server=server, jobs=jobs, databases=databases, window_days=window_days,
                          checked_at=now, notes=notes)


def _load_database_backup_status(sql: SqlServerSession, window_days: int,
                                 notes: List[str]) -> List[DatabaseBackupStatus]:
    statuses: Dict[str, DatabaseBackupStatus] = {}
    for name, state, recovery, created, read_only in sql.query(_DATABASES_SQL, query_timeout=60):
        statuses[str(name).lower()] = DatabaseBackupStatus(
            name=str(name), state=str(state or ""), recovery_model=str(recovery or ""),
            created=created, is_system=str(name).lower() in ("master", "model", "msdb"),
            read_only=bool(read_only))

    last_rows = _try_query(sql, _LAST_BACKUPS_SQL, notes=notes, query_timeout=120,
                           label="lịch sử sao lưu trong msdb")
    for database, backup_type, finished in last_rows or []:
        status = statuses.get(str(database or "").lower())
        if status is None:
            continue
        if backup_type == "D":
            status.last_full = finished
        elif backup_type == "I":
            status.last_diff = finished
        elif backup_type == "L":
            status.last_log = finished

    pattern_rows = _try_query(sql, _BACKUP_PATTERNS_SQL, (window_days,), notes=notes,
                              query_timeout=120, label="thống kê sao lưu trong kỳ")
    for (database, backup_type, user, device_type, count, first, last, total_bytes,
         earliest_second, latest_second) in pattern_rows or []:
        status = statuses.get(str(database or "").lower())
        type_name = BACKUP_TYPE_NAMES.get(str(backup_type or ""), "")
        if status is None or type_name not in ("FULL", "DIFF", "LOG"):
            continue
        pattern = status.patterns.setdefault(type_name, BackupPattern(type_name))
        merged_earliest, merged_latest = earliest_second, latest_second
        if pattern.count:
            # Cùng loại nhưng do tài khoản/thiết bị khác nhau thực hiện: gộp lại
            previous = getattr(pattern, "_time_range", (earliest_second, latest_second))
            merged_earliest = min(previous[0], earliest_second)
            merged_latest = max(previous[1], latest_second)
        setattr(pattern, "_time_range", (merged_earliest, merged_latest))
        pattern.count += int(count or 0)
        pattern.first = first if pattern.first is None else min(pattern.first, first)
        pattern.last = last if pattern.last is None else max(pattern.last, last)
        pattern.total_bytes += float(total_bytes or 0.0)
        pattern.time_spread_seconds = float(merged_latest - merged_earliest)
        if user and user not in pattern.users:
            pattern.users.append(str(user))
        device = _DEVICE_NAMES.get(int(device_type), f"thiết bị loại {device_type}") \
            if device_type is not None else ""
        if device and device not in pattern.devices:
            pattern.devices.append(device)

    for database, backup_type, median_gap in \
            _try_query(sql, _BACKUP_MEDIAN_GAP_SQL, (window_days,), query_timeout=120) or []:
        status = statuses.get(str(database or "").lower())
        pattern = status.patterns.get(BACKUP_TYPE_NAMES.get(str(backup_type or ""), "")) \
            if status is not None else None
        if pattern is not None and median_gap:
            pattern.median_interval_seconds = float(median_gap)
    return list(statuses.values())


def _attach_agent_jobs(database: DatabaseBackupStatus, jobs: List[AgentJob],
                       agent: AgentStatus) -> None:
    """Ghi nhận các job Agent (đang bật, có lịch, Agent đang chạy) có sao lưu CSDL này."""
    if not agent.available or agent.running is False:
        return
    for job in jobs:
        if not job.is_backup or not job.scheduled:
            continue
        covered = job.covers(database.name)
        if covered:
            database.agent_jobs.append(job.name)
        elif covered is None:
            database.possible_agent_jobs.append(job.name)


def assess_backup_status(database: DatabaseBackupStatus,
                         now: Optional[dt.datetime] = None) -> DatabaseBackupStatus:
    """
    Điền các trường đánh giá của một CSDL: `automatic`, `automatic_text`, `issues`, `severity`.
    Hàm thuần (không truy vấn) nên kiểm thử được với dữ liệu dựng sẵn.
    """
    now = now or dt.datetime.now()
    database.issues = []
    levels: List[str] = []

    # --- 1. Có được sao lưu tự động không? ---
    scheduled = [pattern for pattern in database.patterns.values() if pattern.looks_scheduled]
    stale = []
    for pattern in scheduled:
        interval = pattern.interval_seconds or 0
        # Đều đặn nhưng bản gần nhất đã quá 3 chu kỳ (và quá 2 giờ) -> lịch có vẻ đã dừng
        if pattern.last and (now - pattern.last).total_seconds() > max(3 * interval, 2 * 3600):
            stale.append(pattern)
    type_order = ("FULL", "DIFF", "LOG")
    rhythm = ", ".join(
        f"{pattern.backup_type} {format_interval(pattern.interval_seconds)}".strip()
        for pattern in sorted(scheduled, key=lambda item: type_order.index(item.backup_type)))
    users = sorted({user for pattern in scheduled for user in pattern.users})
    devices = sorted({device for pattern in scheduled for device in pattern.devices})
    source = _describe_source(users, devices)
    stale_types = [pattern.backup_type
                   for pattern in sorted(stale, key=lambda item: type_order.index(item.backup_type))]
    partially_stopped = f" - riêng {', '.join(stale_types)} ĐÃ NGỪNG" if stale else ""

    if database.agent_jobs:
        database.automatic = "agent"
        database.automatic_text = "Có - SQL Server Agent: " + ", ".join(database.agent_jobs)
        if rhythm:
            database.automatic_text += f" ({rhythm})"
        database.automatic_text += partially_stopped
    elif scheduled and len(stale) < len(scheduled):
        database.automatic = "scheduled"
        via = "có thể qua job " + ", ".join(database.possible_agent_jobs) if database.possible_agent_jobs \
            else source
        database.automatic_text = f"Có - đều đặn: {rhythm}; {via}{partially_stopped}"
    elif scheduled:
        database.automatic = "stopped"
        newest = max(pattern.last for pattern in scheduled if pattern.last)
        database.automatic_text = (f"ĐÃ NGỪNG - trước đây đều đặn ({rhythm}; {source}) nhưng bản gần nhất "
                                   f"cách đây {format_age(newest, now)}")
    elif database.patterns:
        database.automatic = "manual"
        total = sum(pattern.count for pattern in database.patterns.values())
        database.automatic_text = f"Không - chỉ có {total} bản sao lưu lẻ, không theo lịch"
    else:
        database.automatic = "none"
        database.automatic_text = "Không - không có bản sao lưu nào trong kỳ"
        if database.possible_agent_jobs:
            database.automatic_text += " (có job sao lưu không rõ CSDL đích: " \
                                       + ", ".join(database.possible_agent_jobs) + ")"

    # --- 2. Mức độ an toàn dữ liệu ---
    if database.state != "ONLINE":
        database.issues.append(f"CSDL đang ở trạng thái {database.state} (không đánh giá sao lưu)")
        database.severity = SEVERITY_INFO
        return database

    newest_data_backup = max((moment for moment in (database.last_full, database.last_diff)
                              if moment is not None), default=None)
    if database.last_full is None:
        fresh = database.created is not None and (now - database.created).total_seconds() < 86400
        if fresh:
            database.issues.append("CSDL mới tạo trong 24 giờ qua, chưa có bản FULL")
            levels.append(SEVERITY_INFO)
        else:
            database.issues.append("CHƯA TỪNG có bản sao lưu FULL trên máy chủ này")
            levels.append(SEVERITY_WARNING if database.is_system else SEVERITY_CRITICAL)
    elif (now - newest_data_backup).total_seconds() > FULL_BACKUP_WARNING_DAYS * 86400 \
            and not database.read_only:
        database.issues.append(f"Bản FULL/DIFF gần nhất đã {format_age(newest_data_backup, now)} trước")
        levels.append(SEVERITY_WARNING)

    if database.recovery_model in ("FULL", "BULK_LOGGED") and database.last_full is not None \
            and not database.read_only:
        if database.last_log is None:
            database.issues.append(f"Recovery {database.recovery_model} nhưng chưa từng sao lưu LOG "
                                   "(tệp log sẽ lớn dần)")
            levels.append(SEVERITY_WARNING)
        elif (now - database.last_log).total_seconds() > LOG_BACKUP_WARNING_HOURS * 3600:
            database.issues.append(f"Bản LOG gần nhất đã {format_age(database.last_log, now)} trước "
                                   f"(recovery {database.recovery_model})")
            levels.append(SEVERITY_WARNING)

    if stale:
        # Từng chạy đều theo lịch nhưng nay im lặng quá 3 chu kỳ: tác vụ/job sao lưu nhiều khả năng đã
        # hỏng (đổi mật khẩu tài khoản chạy tác vụ, ổ đích đầy, tác vụ bị tắt...)
        details = "; ".join(
            f"{pattern.backup_type} (bình thường {format_interval(pattern.interval_seconds)}, bản gần "
            f"nhất {format_age(pattern.last, now)} trước)" for pattern in stale)
        database.issues.append(f"Sao lưu tự động có vẻ ĐÃ DỪNG: {details}")
        levels.append(SEVERITY_CRITICAL if database.automatic == "stopped" else SEVERITY_WARNING)
    elif database.automatic in ("manual", "none") and not database.read_only \
            and not (database.last_full is None and levels):
        database.issues.append("Không có sao lưu tự động")
        levels.append(SEVERITY_WARNING)

    database.severity = worst_severity(levels)
    return database


def _describe_source(users: List[str], devices: List[str]) -> str:
    """Suy ra nguồn thực hiện sao lưu từ tài khoản và loại thiết bị ghi trong msdb."""
    parts = []
    if any("thiết bị ảo" in device for device in devices):
        parts.append("phần mềm sao lưu bên ngoài (VSS/VDI)")
    if any(_AGENT_ACCOUNT.search(user) for user in users):
        parts.append("tài khoản dịch vụ của SQL Server Agent")
    plain = [user for user in users if not _AGENT_ACCOUNT.search(user)]
    if plain:
        parts.append("do " + ", ".join(plain) + " thực hiện (Task Scheduler/script/ứng dụng)")
    return "; ".join(parts) if parts else "không rõ nguồn thực hiện"


# ---------------------------------------------------------------------------
# Tác vụ Windows Task Scheduler (trên máy đang chạy phần mềm)
# ---------------------------------------------------------------------------

@dataclass
class WindowsTask:
    """Một tác vụ của Windows Task Scheduler có vẻ liên quan tới sao lưu SQL."""
    name: str
    path: str
    state: str
    command: str                # Đã che mật khẩu
    run_as: str = ""
    last_run: Optional[dt.datetime] = None
    last_result: Optional[int] = None
    next_run: Optional[dt.datetime] = None

    @property
    def enabled(self) -> bool:
        """Tác vụ đang bật (Ready/Running/Queued)."""
        return self.state.lower() not in ("disabled", "unknown", "")

    @property
    def result_text(self) -> str:
        """Kết quả lần chạy gần nhất dạng chữ."""
        return describe_task_result(self.last_result)

    @property
    def failed(self) -> bool:
        """Lần chạy gần nhất kết thúc với mã lỗi."""
        return self.last_result not in (None, 0, 0x41300, 0x41301, 0x41303, 0x41325)


_TASK_RESULTS = {
    0: "Thành công",
    1: "Lỗi (mã 1 - lệnh/script trả về lỗi)",
    0x41300: "Sẵn sàng",
    0x41301: "Đang chạy",
    0x41302: "Đã tắt",
    0x41303: "Chưa chạy lần nào",
    0x41306: "Bị người dùng dừng",
    0x41325: "Đang chờ tới lượt",
    0x8004131F: "Đã có một phiên của tác vụ đang chạy",
    0x80070002: "Không tìm thấy tệp chương trình/script",
    0x80070005: "Bị từ chối truy cập",
    0x8007052E: "Sai tài khoản hoặc mật khẩu chạy tác vụ",
    0x800710E0: ("Bị từ chối (0x800710E0) - thường do mật khẩu Windows lưu trong tác vụ không còn đúng "
                 "hoặc đã hết hạn, tài khoản không có quyền \"Log on as a batch job\", hoặc tác vụ chỉ "
                 "được chạy khi có nguồn điện"),
    0xC000013A: "Bị ngắt (Ctrl+C / đóng cửa sổ)",
}


def describe_task_result(code: Optional[int]) -> str:
    """Diễn giải mã kết quả của Task Scheduler (LastTaskResult)."""
    if code is None:
        return ""
    code = int(code) & 0xFFFFFFFF
    return _TASK_RESULTS.get(code, f"Lỗi (mã 0x{code:X})")


_BACKUP_TASK_HINT = re.compile(r"(?i)backup|sao.?l[uư]u|\.bak\b|sqlcmd|BK_(FULL|DIFF|LOG)_")

_LIST_TASKS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$items = @(Get-ScheduledTask | Where-Object { $_.TaskPath -notlike '\Microsoft\*' } | ForEach-Object {
    $task = $_
    $info = $null
    try { $info = $task | Get-ScheduledTaskInfo } catch { }
    $actions = @($task.Actions | ForEach-Object { ('{0} {1}' -f $_.Execute, $_.Arguments).Trim() }) -join ' ; '
    $last = $null; $next = $null; $result = $null
    if ($info) {
        $result = [int64]$info.LastTaskResult
        if ($info.LastRunTime -and $info.LastRunTime.Year -gt 2000) { $last = $info.LastRunTime.ToString('s') }
        if ($info.NextRunTime) { $next = $info.NextRunTime.ToString('s') }
    }
    [pscustomobject]@{
        name = [string]$task.TaskName; path = [string]$task.TaskPath; state = [string]$task.State
        actions = [string]$actions; run_as = [string]$task.Principal.UserId
        last_run = $last; last_result = $result; next_run = $next
    }
})
ConvertTo-Json -InputObject $items -Compress -Depth 3
"""


def parse_windows_tasks(payload: str, only_backup: bool = True) -> List[WindowsTask]:
    """Đổi kết quả JSON của script liệt kê tác vụ thành danh sách WindowsTask (đã che mật khẩu)."""
    text = (payload or "").strip().lstrip("﻿")
    if not text:
        return []
    data = json.loads(text)
    if isinstance(data, dict):
        data = [data]
    tasks: List[WindowsTask] = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        command = str(item.get("actions") or "")
        if only_backup and not (_BACKUP_TASK_HINT.search(name) or _BACKUP_TASK_HINT.search(command)):
            continue
        result = item.get("last_result")
        tasks.append(WindowsTask(
            name=name, path=str(item.get("path") or "\\"), state=str(item.get("state") or ""),
            command=mask_secrets(command), run_as=str(item.get("run_as") or ""),
            last_run=_parse_iso(item.get("last_run")),
            last_result=int(result) & 0xFFFFFFFF if result is not None else None,
            next_run=_parse_iso(item.get("next_run"))))
    return sorted(tasks, key=lambda task: task.name.lower())


def _parse_iso(value: Any) -> Optional[dt.datetime]:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(str(value))
    except ValueError:
        return None


def load_windows_backup_tasks(timeout: float = 40.0, only_backup: bool = True) -> List[WindowsTask]:
    """
    Các tác vụ của Windows Task Scheduler TRÊN MÁY NÀY có vẻ dùng để sao lưu SQL (tên hoặc lệnh có
    chữ backup/sqlcmd/.bak, gồm cả các tác vụ BK_* do mục "Lịch Backup" tạo). Bỏ qua tác vụ của
    Windows (\\Microsoft\\...). Ném OSError/RuntimeError nếu không gọi được PowerShell.
    """
    encoded = base64.b64encode(_LIST_TASKS_SCRIPT.encode("utf-16-le")).decode("ascii")
    try:
        process = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", encoded],
            capture_output=True, timeout=timeout, check=False, creationflags=_CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Windows Task Scheduler không phản hồi (quá thời gian chờ)") from error
    output = process.stdout.decode("utf-8", "replace")
    if process.returncode != 0 and not output.strip():
        detail = _short(process.stderr.decode("utf-8", "replace"), 200)
        raise RuntimeError(f"Không đọc được Windows Task Scheduler: {detail or process.returncode}")
    try:
        return parse_windows_tasks(output, only_backup)
    except ValueError as error:
        raise RuntimeError(f"Kết quả của Windows Task Scheduler không đọc được: {error}") from error


# ---------------------------------------------------------------------------
# Nhật ký lỗi (error log) của SQL Server và SQL Server Agent
# ---------------------------------------------------------------------------

@dataclass
class ErrorLogFile:
    """Một tệp nhật ký (0 = tệp hiện tại, 1..n = các tệp lưu trữ)."""
    number: int
    date_text: str
    size_bytes: int

    @property
    def label(self) -> str:
        """Nhãn hiển thị trong ô chọn."""
        name = "Hiện tại" if self.number == 0 else f"Lưu trữ #{self.number}"
        return f"{name} - {self.date_text} ({format_size(self.size_bytes)})"


@dataclass
class LogEntry:
    """Một dòng nhật ký."""
    when: Optional[dt.datetime]
    source: str
    text: str
    level: str = SEVERITY_INFO


_LOG_CRITICAL = re.compile(
    r"(?i)Severity: (1[7-9]|2\d)|stack dump|corrupt|I/O error|is full\b|terminating|"
    r"BACKUP failed|RESTORE failed|insufficient (memory|disk)|fatal|access violation|"
    r"SQL Server Assertion|suspect")
_LOG_WARNING = re.compile(
    r"(?i)Login failed|Severity: 1[1-6]|\bError: \d+|failed|warning|took longer than|deadlock|"
    r"cannot |could not |unable to |denied|timed out|time-out")


def classify_log_line(text: str) -> str:
    """Mức độ của một dòng nhật ký: critical / warning / info (ước lượng theo nội dung)."""
    if _LOG_CRITICAL.search(text or ""):
        return SEVERITY_CRITICAL
    if _LOG_WARNING.search(text or ""):
        return SEVERITY_WARNING
    return SEVERITY_INFO


def list_error_logs(sql: SqlServerSession, agent: bool = False) -> List[ErrorLogFile]:
    """Danh sách tệp nhật ký hiện có (của SQL Server, hoặc của SQL Server Agent nếu agent=True)."""
    files = []
    for number, date_text, size in sql.query(f"EXEC sys.xp_enumerrorlogs {2 if agent else 1};"):
        files.append(ErrorLogFile(int(number or 0), " ".join(str(date_text or "").split()),
                                  int(size or 0)))
    return files


def _literal_or_null(value: Optional[str]) -> str:
    return quote_literal(value) if value else "NULL"


def _read_error_log_once(sql: SqlServerSession, archive: int, agent: bool, first: Optional[str],
                         second: Optional[str], since: Optional[dt.datetime],
                         until: Optional[dt.datetime], limit: int) -> Tuple[List[LogEntry], bool]:
    # xp_readerrorlog không nhận tham số kiểu "?" của ODBC một cách ổn định (kén kiểu dữ liệu) nên
    # câu lệnh được dựng bằng hằng: số nguyên đã ép kiểu và chuỗi qua quote_literal().
    statement = (
        f"EXEC sys.xp_readerrorlog {int(archive)}, {2 if agent else 1}, "
        f"{_literal_or_null(first)}, {_literal_or_null(second)}, "
        f"{_literal_or_null(since.strftime('%Y-%m-%dT%H:%M:%S') if since else None)}, "
        f"{_literal_or_null(until.strftime('%Y-%m-%dT%H:%M:%S') if until else None)}, N'desc';")
    entries: List[LogEntry] = []
    with sql.connect(query_timeout=120) as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(statement)
            # Sắp xếp mới nhất trước và chỉ lấy `limit` dòng: tệp log có thể dài hàng trăm nghìn dòng
            rows = cursor.fetchmany(limit + 1) if cursor.description else []
        finally:
            cursor.close()
    truncated = len(rows) > limit
    for row in rows[:limit]:
        when, source, text = row[0], row[1], row[2]
        text = str(text or "").rstrip()
        # Nhật ký của Agent: cột thứ hai là mức lỗi (1 = lỗi, 2 = cảnh báo, 3 = thông tin)
        if agent:
            level = {1: SEVERITY_CRITICAL, 2: SEVERITY_WARNING}.get(
                int(source) if str(source or "").isdigit() else 3, SEVERITY_INFO)
            source_text = {SEVERITY_CRITICAL: "Lỗi", SEVERITY_WARNING: "Cảnh báo"}.get(level, "Thông tin")
        else:
            level = classify_log_line(text)
            source_text = str(source or "")
        entries.append(LogEntry(when if isinstance(when, dt.datetime) else None, source_text,
                                mask_secrets(text), level))
    return entries, truncated


def read_error_log(sql: SqlServerSession, *, agent: bool = False, archive: int = 0,
                   any_of: Sequence[str] = (), contains: str = "",
                   since: Optional[dt.datetime] = None, until: Optional[dt.datetime] = None,
                   limit: int = 1000) -> Tuple[List[LogEntry], bool]:
    """
    Đọc nhật ký lỗi, mới nhất trước. Trả về (các dòng, có bị cắt bớt do vượt `limit` không).

    - agent   : False = nhật ký SQL Server, True = nhật ký SQL Server Agent.
    - archive : 0 = tệp hiện tại, 1..n = tệp lưu trữ (xem list_error_logs).
    - any_of  : chỉ lấy dòng chứa ÍT NHẤT MỘT trong các chuỗi này (không phân biệt hoa thường).
    - contains: và PHẢI chứa chuỗi này.
    - since / until: khoảng thời gian.
    Cần quyền sysadmin/securityadmin hoặc được cấp EXECUTE trên xp_readerrorlog.
    """
    limit = max(1, min(20000, int(limit)))
    terms = [term for term in (item.strip() for item in any_of) if term]
    contains = (contains or "").strip()
    if not terms:
        return _read_error_log_once(sql, archive, agent, contains or None, None, since, until, limit)

    merged: Dict[Tuple[Any, str, str], LogEntry] = {}
    truncated = False
    for term in terms:
        entries, cut = _read_error_log_once(sql, archive, agent, term, contains or None, since, until,
                                            limit)
        truncated = truncated or cut
        for entry in entries:
            merged.setdefault((entry.when, entry.source, entry.text), entry)
    ordered = sorted(merged.values(), key=lambda entry: entry.when or dt.datetime.min, reverse=True)
    return ordered[:limit], truncated or len(ordered) > limit


_BACKUP_FAILED = re.compile(
    r"(?i)BACKUP failed to complete the command BACKUP (DATABASE|LOG)(?: WITH DIFFERENTIAL)? "
    r"(\[[^\]]+\]|\S+?)\.?(?:\s|$)")


@dataclass
class FailedBackup:
    """Một lần sao lưu thất bại ghi trong nhật ký lỗi (msdb chỉ lưu các bản thành công)."""
    when: Optional[dt.datetime]
    database: str
    backup_type: str
    text: str


def load_failed_backups(sql: SqlServerSession, days: int = 7,
                        max_archives: int = 3) -> List[FailedBackup]:
    """
    Các lần sao lưu THẤT BẠI trong `days` ngày gần đây, đọc từ nhật ký lỗi (dòng "BACKUP failed to
    complete the command ..."). Ném lỗi nếu tài khoản không được đọc nhật ký.
    """
    since = dt.datetime.now() - dt.timedelta(days=max(1, int(days)))
    failures: List[FailedBackup] = []
    for archive in range(max(1, int(max_archives))):
        try:
            entries, _cut = _read_error_log_once(sql, archive, False, "BACKUP failed", None, since,
                                                 None, 500)
        except Exception:  # pylint: disable=broad-except
            if archive == 0:
                raise
            break       # Không còn tệp lưu trữ cũ hơn
        for entry in entries:
            match = _BACKUP_FAILED.search(entry.text)
            if not match:
                continue
            kind = "LOG" if match.group(1).upper() == "LOG" else (
                "DIFF" if "WITH DIFFERENTIAL" in entry.text.upper() else "FULL")
            failures.append(FailedBackup(entry.when, match.group(2).strip("[]"), kind, entry.text))
    return sorted(failures, key=lambda item: item.when or dt.datetime.min, reverse=True)


# ---------------------------------------------------------------------------
# Sức khỏe cơ sở dữ liệu
# ---------------------------------------------------------------------------

@dataclass
class DatabaseHealth:
    """Các chỉ số sức khỏe của một CSDL."""
    name: str
    state: str
    user_access: str = ""
    recovery_model: str = ""
    compatibility_level: int = 0
    page_verify: str = ""
    auto_close: bool = False
    auto_shrink: bool = False
    read_only: bool = False
    log_reuse_wait: str = ""
    owner: str = ""
    created: Optional[dt.datetime] = None
    data_mb: float = 0.0
    log_mb: float = 0.0
    log_used_percent: Optional[float] = None
    last_checkdb: Optional[dt.datetime] = None
    checkdb_known: bool = False         # False: phiên bản SQL Server không cung cấp thông tin này
    suspect_pages: int = 0
    severity: str = SEVERITY_OK
    issues: List[str] = field(default_factory=list)

    @property
    def checkdb_text(self) -> str:
        """Thời điểm DBCC CHECKDB thành công gần nhất dạng chữ."""
        if not self.checkdb_known:
            return "(không rõ)"
        return format_moment(self.last_checkdb) if self.last_checkdb else "Chưa từng"


@dataclass
class VolumeInfo:
    """Dung lượng một ổ đĩa đang chứa tệp CSDL."""
    mount: str
    total_bytes: float
    free_bytes: float

    @property
    def free_percent(self) -> float:
        """Phần trăm còn trống."""
        return 100.0 * self.free_bytes / self.total_bytes if self.total_bytes else 0.0

    @property
    def low(self) -> bool:
        """Ổ đĩa sắp đầy."""
        return self.free_percent < VOLUME_FREE_WARNING_PERCENT


@dataclass
class HealthReport:
    """Kết quả kiểm tra sức khỏe toàn máy chủ."""
    databases: List[DatabaseHealth]
    volumes: List[VolumeInfo]
    checked_at: dt.datetime
    notes: List[str] = field(default_factory=list)

    def summary_lines(self) -> List[str]:
        """Các dòng tóm tắt hiển thị dưới bảng."""
        critical = [item.name for item in self.databases if item.severity == SEVERITY_CRITICAL]
        warning = [item.name for item in self.databases if item.severity == SEVERITY_WARNING]
        lines = [f"Đã kiểm tra {len(self.databases)} CSDL lúc {format_moment(self.checked_at)}: "
                 f"{len(critical)} nghiêm trọng, {len(warning)} cảnh báo, "
                 f"{len(self.databases) - len(critical) - len(warning)} đạt."]
        for volume in self.volumes:
            flag = "  ! SẮP ĐẦY" if volume.low else ""
            lines.append(f"Ổ {volume.mount} còn trống {format_size(volume.free_bytes)} / "
                         f"{format_size(volume.total_bytes)} ({volume.free_percent:.1f}%){flag}")
        lines.extend("(" + note + ")" for note in self.notes)
        return lines


_HEALTH_DATABASES_SQL = """
SELECT d.name, d.database_id, d.state_desc, d.user_access_desc, d.recovery_model_desc,
       d.compatibility_level, d.page_verify_option_desc, d.is_auto_close_on, d.is_auto_shrink_on,
       d.is_read_only, d.log_reuse_wait_desc, SUSER_SNAME(d.owner_sid), d.create_date,
       CAST(DATABASEPROPERTYEX(d.name, 'LastGoodCheckDbTime') AS datetime)
FROM sys.databases AS d
WHERE d.source_database_id IS NULL
ORDER BY d.name;
"""
_FILE_SIZES_SQL = """
SELECT database_id, type, SUM(CAST(size AS bigint)) * 8.0 / 1024.0
FROM sys.master_files
GROUP BY database_id, type;
"""
_SUSPECT_PAGES_SQL = """
SELECT database_id, COUNT(*)
FROM msdb.dbo.suspect_pages
WHERE event_type IN (1, 2, 3)
GROUP BY database_id;
"""
_VOLUMES_SQL = """
SELECT DISTINCT vs.volume_mount_point, CAST(vs.total_bytes AS float), CAST(vs.available_bytes AS float)
FROM sys.master_files AS mf
CROSS APPLY sys.dm_os_volume_stats(mf.database_id, mf.file_id) AS vs;
"""


def load_database_health(sql: SqlServerSession) -> HealthReport:
    """
    Kiểm tra sức khỏe mọi CSDL: trạng thái, dung lượng, mức dùng tệp log, DBCC CHECKDB gần nhất,
    trang hỏng (suspect pages), các tùy chọn rủi ro và dung lượng trống của ổ đĩa.
    """
    notes: List[str] = []
    databases: Dict[int, DatabaseHealth] = {}
    for (name, database_id, state, access, recovery, level, page_verify, auto_close, auto_shrink,
         read_only, reuse_wait, owner, created, last_checkdb) in \
            sql.query(_HEALTH_DATABASES_SQL, query_timeout=60):
        item = DatabaseHealth(
            name=str(name), state=str(state or ""), user_access=str(access or ""),
            recovery_model=str(recovery or ""), compatibility_level=int(level or 0),
            page_verify=str(page_verify or ""), auto_close=bool(auto_close),
            auto_shrink=bool(auto_shrink), read_only=bool(read_only),
            log_reuse_wait=str(reuse_wait or ""), owner=str(owner or ""), created=created)
        # NULL: phiên bản cũ không có thuộc tính này; 1900-01-01: chưa từng chạy CHECKDB
        if last_checkdb is not None:
            item.checkdb_known = True
            item.last_checkdb = last_checkdb if last_checkdb.year > 1900 else None
        databases[int(database_id)] = item

    for database_id, file_type, size_mb in \
            _try_query(sql, _FILE_SIZES_SQL, notes=notes, label="dung lượng tệp") or []:
        item = databases.get(int(database_id))
        if item is None:
            continue
        if int(file_type) == 1:
            item.log_mb += float(size_mb or 0.0)
        else:
            item.data_mb += float(size_mb or 0.0)

    by_name = {item.name.lower(): item for item in databases.values()}
    for row in _try_query(sql, "DBCC SQLPERF(LOGSPACE) WITH NO_INFOMSGS;", notes=notes,
                          label="mức dùng tệp log") or []:
        item = by_name.get(str(row[0] or "").lower())
        if item is not None:
            item.log_used_percent = float(row[2] or 0.0)

    for database_id, count in \
            _try_query(sql, _SUSPECT_PAGES_SQL, notes=notes, label="danh sách trang hỏng") or []:
        item = databases.get(int(database_id))
        if item is not None:
            item.suspect_pages = int(count or 0)

    volumes = [VolumeInfo(str(mount or ""), float(total or 0.0), float(free or 0.0))
               for mount, total, free in
               _try_query(sql, _VOLUMES_SQL, notes=notes, label="dung lượng ổ đĩa") or []]

    now = dt.datetime.now()
    for item in databases.values():
        assess_database_health(item, now=now)
    ordered = sorted(databases.values(),
                     key=lambda item: (-_SEVERITY_ORDER[item.severity], item.name.lower()))
    return HealthReport(ordered, sorted(volumes, key=lambda volume: volume.mount), now, notes)


def assess_database_health(item: DatabaseHealth,
                           now: Optional[dt.datetime] = None) -> DatabaseHealth:
    """Điền `issues` và `severity` cho một CSDL (hàm thuần, kiểm thử được)."""
    now = now or dt.datetime.now()
    item.issues = []
    levels: List[str] = []
    is_tempdb = item.name.lower() == "tempdb"

    if item.state != "ONLINE":
        item.issues.append(f"Trạng thái {item.state}")
        levels.append(SEVERITY_CRITICAL if item.state in ("SUSPECT", "EMERGENCY", "RECOVERY_PENDING")
                      else SEVERITY_WARNING)
    if item.suspect_pages:
        item.issues.append(f"Có {item.suspect_pages} trang dữ liệu hỏng (msdb.dbo.suspect_pages)")
        levels.append(SEVERITY_CRITICAL)
    if item.state == "ONLINE":
        if item.user_access and item.user_access != "MULTI_USER":
            item.issues.append(f"Chế độ truy cập {item.user_access}")
            levels.append(SEVERITY_WARNING)
        if item.page_verify and item.page_verify != "CHECKSUM" and not is_tempdb:
            item.issues.append(f"PAGE_VERIFY = {item.page_verify} (nên dùng CHECKSUM)")
            levels.append(SEVERITY_WARNING)
        if item.auto_close:
            item.issues.append("AUTO_CLOSE đang bật")
            levels.append(SEVERITY_WARNING)
        if item.auto_shrink:
            item.issues.append("AUTO_SHRINK đang bật (gây phân mảnh)")
            levels.append(SEVERITY_WARNING)
        if item.log_used_percent is not None and item.log_used_percent >= LOG_USED_WARNING_PERCENT:
            waiting = f", đang chờ: {item.log_reuse_wait}" if item.log_reuse_wait not in ("", "NOTHING") \
                else ""
            item.issues.append(f"Tệp log đã dùng {item.log_used_percent:.0f}%{waiting}")
            levels.append(SEVERITY_WARNING)
        elif item.log_reuse_wait == "LOG_BACKUP" and (item.log_used_percent or 0) >= 50:
            item.issues.append("Log chưa được cắt vì đang chờ sao lưu LOG")
            levels.append(SEVERITY_WARNING)
        if item.log_mb >= 1024 and item.log_mb > 2 * max(item.data_mb, 1.0) and not is_tempdb:
            item.issues.append(f"Tệp log ({item.log_mb:,.0f} MB) lớn hơn nhiều so với dữ liệu "
                               f"({item.data_mb:,.0f} MB): thường do thiếu sao lưu LOG định kỳ")
            levels.append(SEVERITY_WARNING)
        if item.checkdb_known and not is_tempdb and not item.read_only:
            if item.last_checkdb is None:
                item.issues.append("Chưa từng chạy DBCC CHECKDB")
                levels.append(SEVERITY_WARNING)
            elif (now - item.last_checkdb).days > CHECKDB_WARNING_DAYS:
                item.issues.append(f"DBCC CHECKDB gần nhất đã {(now - item.last_checkdb).days} ngày trước")
                levels.append(SEVERITY_WARNING)
    item.severity = worst_severity(levels)
    return item


# ---------------------------------------------------------------------------
# Các yêu cầu đang chạy
# ---------------------------------------------------------------------------

@dataclass
class ActiveRequest:
    """Một yêu cầu đang được máy chủ xử lý."""
    session_id: int
    status: str
    command: str
    database: str
    percent_complete: float
    started: Optional[dt.datetime]
    elapsed_seconds: float
    remaining_seconds: float
    blocking_session_id: int
    wait_type: str
    login: str
    host: str
    program: str
    text: str                   # Đã che mật khẩu

    @property
    def is_maintenance(self) -> bool:
        """Lệnh sao lưu/khôi phục/kiểm tra (những lệnh có báo phần trăm hoàn thành)."""
        return bool(re.match(r"(?i)BACKUP|RESTORE|DBCC|ALTER INDEX|ROLLBACK", self.command or ""))


_ACTIVE_REQUESTS_SQL = """
SELECT r.session_id, r.status, r.command, DB_NAME(r.database_id), r.percent_complete,
       r.start_time, r.total_elapsed_time, r.estimated_completion_time, r.blocking_session_id,
       r.wait_type, s.login_name, s.host_name, s.program_name,
       SUBSTRING(t.text, 1, 1000)
FROM sys.dm_exec_requests AS r
JOIN sys.dm_exec_sessions AS s ON s.session_id = r.session_id
OUTER APPLY sys.dm_exec_sql_text(r.sql_handle) AS t
WHERE s.is_user_process = 1 AND r.session_id <> @@SPID
ORDER BY r.total_elapsed_time DESC;
"""


def load_active_requests(sql: SqlServerSession) -> List[ActiveRequest]:
    """
    Các yêu cầu đang chạy của người dùng (không tính chính truy vấn này), lâu nhất trước.
    Thấy được tiến độ BACKUP/RESTORE/DBCC và phiên nào đang bị chặn. Cần quyền VIEW SERVER STATE
    để thấy phiên của tài khoản khác.
    """
    requests = []
    for (session_id, status, command, database, percent, started, elapsed_ms, remaining_ms, blocker,
         wait_type, login, host, program, text) in sql.query(_ACTIVE_REQUESTS_SQL, query_timeout=30):
        requests.append(ActiveRequest(
            session_id=int(session_id), status=str(status or ""), command=str(command or ""),
            database=str(database or ""), percent_complete=float(percent or 0.0), started=started,
            elapsed_seconds=float(elapsed_ms or 0) / 1000.0,
            remaining_seconds=float(remaining_ms or 0) / 1000.0,
            blocking_session_id=int(blocker or 0), wait_type=str(wait_type or ""),
            login=str(login or ""), host=str(host or ""), program=str(program or ""),
            text=mask_secrets(" ".join(str(text or "").split()))))
    return requests


# ---------------------------------------------------------------------------
# Số liệu cho trang Dashboard
# ---------------------------------------------------------------------------

_DASHBOARD_DAILY_SQL = f"""
SELECT CAST(bs.backup_finish_date AS date), bs.type, COUNT(*),
       SUM(CAST(COALESCE(bs.compressed_backup_size, bs.backup_size, 0) AS float))
FROM msdb.dbo.backupset AS bs
WHERE bs.backup_finish_date >= DATEADD(DAY, -?, CAST(GETDATE() AS date)) AND {_SERVER_FILTER}
GROUP BY CAST(bs.backup_finish_date AS date), bs.type;
"""
_DASHBOARD_LAST_DAY_SQL = f"""
SELECT bs.type, COUNT(*)
FROM msdb.dbo.backupset AS bs
WHERE bs.backup_finish_date >= DATEADD(HOUR, -24, GETDATE()) AND {_SERVER_FILTER}
GROUP BY bs.type;
"""
_DASHBOARD_RECENT_SQL = f"""
SELECT TOP (?) bs.backup_finish_date, bs.database_name, bs.type, bs.is_copy_only,
       CAST(COALESCE(bs.compressed_backup_size, bs.backup_size, 0) AS float)
FROM msdb.dbo.backupset AS bs
WHERE {_SERVER_FILTER}
ORDER BY bs.backup_finish_date DESC;
"""


def load_dashboard_data(sql: SqlServerSession, days: int = 12, recent: int = 18) -> Dict[str, Any]:
    """
    Số liệu THẬT cho trang Dashboard, cùng cấu trúc với dữ liệu minh họa của trang:
    cards, bar_series, line_series, recent_jobs (+ nhãn trục, dữ liệu biểu đồ tròn, ghi chú nguồn).
    """
    days = max(3, min(60, int(days)))
    notes: List[str] = []
    today = dt.date.today()
    dates = [today - dt.timedelta(days=offset) for offset in range(days - 1, -1, -1)]

    # Trung bình trượt 7 ngày cần thêm 6 ngày dữ liệu phía trước
    per_day: Dict[dt.date, int] = {}
    bytes_last_week = 0.0
    week_ago = today - dt.timedelta(days=6)
    for day, _backup_type, count, total_bytes in sql.query(_DASHBOARD_DAILY_SQL, (days + 6,),
                                                           query_timeout=120):
        if isinstance(day, dt.datetime):
            day = day.date()
        elif isinstance(day, str):
            day = dt.date.fromisoformat(day[:10])
        per_day[day] = per_day.get(day, 0) + int(count or 0)
        if day >= week_ago:
            bytes_last_week += float(total_bytes or 0.0)

    bars = [per_day.get(day, 0) for day in dates]
    line = []
    for day in dates:
        window = [per_day.get(day - dt.timedelta(days=offset), 0) for offset in range(7)]
        line.append(round(sum(window) / 7))

    last_day = {str(backup_type): int(count or 0)
                for backup_type, count in sql.query(_DASHBOARD_LAST_DAY_SQL, query_timeout=60)}
    pie = [("FULL", last_day.get("D", 0)), ("DIFF", last_day.get("I", 0)),
           ("LOG", last_day.get("L", 0))]

    jobs: List[Dict[str, Any]] = []
    for finished, database, backup_type, copy_only, size_bytes in \
            sql.query(_DASHBOARD_RECENT_SQL, (max(1, int(recent)),), query_timeout=60):
        type_name = BACKUP_TYPE_NAMES.get(str(backup_type or ""), str(backup_type or ""))
        jobs.append({"when": format_moment(finished), "db": str(database or ""),
                     "type": type_name + (" (copy)" if copy_only else ""), "status": "OK",
                     "size": format_size(size_bytes)})

    # Bản sao lưu thất bại không có trong msdb: đọc thêm từ nhật ký lỗi (nếu tài khoản được phép)
    failures: Optional[int]
    try:
        failed = load_failed_backups(sql, days=7)
        failures = len(failed)
        for item in failed:
            jobs.append({"when": format_moment(item.when), "db": item.database,
                         "type": item.backup_type, "status": "FAIL", "size": ""})
    except Exception as error:  # pylint: disable=broad-except
        failures = None
        notes.append("Không đếm được số lần sao lưu lỗi (tài khoản không được đọc nhật ký lỗi): "
                     + _short(error, 120))
    jobs.sort(key=lambda job: job["when"], reverse=True)

    user_databases = _try_query(sql, "SELECT COUNT(*) FROM sys.databases WHERE database_id > 4 "
                                     "AND source_database_id IS NULL;")
    return {
        "cards": {
            "databases": user_databases[0][0] if user_databases else "?",
            "backups_24h": sum(count for _name, count in pie),
            "failures_7d": "?" if failures is None else failures,
            "storage_used": format_size(bytes_last_week),
        },
        "bar_series": bars,
        "line_series": line,
        "x_labels": [day.strftime("%d/%m") for day in dates],
        "bar_label": "Số bản sao lưu trong ngày",
        "line_label": "Trung bình 7 ngày",
        "x_title": "Ngày",
        "y_title": "Số bản sao lưu",
        "pie": pie,
        "pie_title": "Tỷ lệ backup 24h",
        "recent_jobs": jobs[:max(1, int(recent))],
        "notes": notes,
        "live": True,
    }
