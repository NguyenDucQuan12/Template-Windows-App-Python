"""
Mục "Lịch Backup": kịch bản sao lưu SQL Server cho từng CSDL.

  - Chọn DB, thư mục backup (trên máy SQL Server)
  - Lịch CRON (tham khảo → ánh xạ sang schtasks của Windows Task Scheduler)
  - Tạo script PS1 (ghi lịch sử)
  - Tạo/Xoá Task (run whether user is logged on or not) → bắt buộc nhập RU/RP
  - Hiển thị lệnh để copy
  - Backup thủ công
"""
import base64
import ctypes
import json
import logging
import os
import re
import subprocess
import tempfile
import time
from datetime import datetime
from tkinter import filedialog
from xml.sax.saxutils import escape as xml_escape
from typing import Any, Dict, List, Optional, Tuple

import customtkinter as ctk

from gui.backup_page.base import BackupFrame
from gui.dpi import hide_grid_widget, show_grid_widget
from gui.widgets import LogBox
from services import sql_agent_jobs
from services.sql_server_monitor import format_moment, load_server_overview
from services.sql_server_session import describe_sql_error, drain_result_sets, quote_identifier
from utils.secure_session_store import DPAPIProtector, StoreError

logger = logging.getLogger(__name__)

# Regex để bắt 5 trường CRON (minute hour day-of-month month day-of-week):
#   ^\s*        : cho phép khoảng trắng đầu chuỗi
#   ([^\s]+)    : 1 trường bất kỳ (không chứa whitespace) – lặp 5 lần, ngăn cách bởi \s+
#   \s*$        : cho phép khoảng trắng cuối chuỗi
_CRON_RE = re.compile(r"^\s*([^\s]+)\s+([^\s]+)\s+([^\s]+)\s+([^\s]+)\s+([^\s]+)\s*$")

DEFAULT_SCHEDULE = {"full": "0 0 * * 0", "diff": "30 0 * * 1-6", "log": "*/15 * * * *"}
DEFAULT_INSTANCE = ".\\SQLEXPRESS"
DEFAULT_PS1_PATH = "C:\\Scripts\\Backup-Db.ps1"
DEFAULT_STRIPES = 2
MANUAL_BACKUP_FALLBACK_STRIPES = 4
# schtasks giới hạn độ dài lệnh của tác vụ khi truyền bằng /TR. Tác vụ nay được tạo từ tệp XML
# (/XML) - chương trình và tham số nằm ở hai trường riêng, không còn giới hạn này.
SCHTASKS_TR_MAX_LENGTH = 261
# Giới hạn độ dài trường Arguments của một tác vụ trong Task Scheduler
TASK_ARGUMENTS_MAX_LENGTH = 32000
# Đánh thức máy tính khỏi chế độ ngủ để chạy sao lưu (False: chỉ chạy khi máy đang thức; lượt bị lỡ
# do máy ngủ/tắt sẽ chạy bù ngay khi máy thức dậy nhờ StartWhenAvailable)
TASK_WAKE_TO_RUN = False
# Một lượt sao lưu chạy quá thời gian này thì Task Scheduler dừng nó
TASK_EXECUTION_TIME_LIMIT = "PT8H"
# Entropy DPAPI của tệp tài khoản SQL (phải trùng với script PS1)
SQL_CREDENTIAL_ENTROPY = b"Quan.BackupSqlCredential.v1"
# Ẩn cửa sổ console khi gọi schtasks từ ứng dụng không có console
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Dòng cuối của tệp .cmd tạm chạy bằng quyền Administrator (xem _run_elevated_batch).
# Tệp có thể chứa mật khẩu Windows nên phải tự xóa TRƯỚC khi dừng chờ phím: nếu xóa sau lệnh pause, người dùng
# đóng cửa sổ bằng nút X là tệp nằm lại trong thư mục TEMP. "(goto) 2>nul" kết thúc việc đọc tệp lệnh, các
# lệnh còn lại trên CÙNG dòng (đã được cmd đọc vào bộ nhớ) vẫn chạy tiếp: xóa tệp, in thông báo, chờ phím.
BATCH_SELF_DELETE_LINE = ('(goto) 2>nul & del "%~f0" & echo. & '
                          'echo ===== Done. Press any key to close... ===== & pause > nul')

# Script PowerShell dùng chung cho mọi CSDL (tên CSDL truyền qua tham số -Database)
PS1_VERSION_MARKER = "# Backup-Db.ps1 - phien ban 2"
_PS1_CONTENT = PS1_VERSION_MARKER + r''' (tao boi phan mem; tao lai bang nut "Tao file script")
param(
  [Parameter(Mandatory=$true)] [string]$Instance,
  [Parameter(Mandatory=$true)] [string]$Database,
  [Parameter(Mandatory=$true)] [string]$BasePath,
  [Parameter(Mandatory=$true)] [ValidateSet("Full","Diff","Log")] [string]$Type,
  [Parameter(Mandatory=$true)] [int]$Stripes,
  [Parameter(Mandatory=$false)] [string]$LogPath,
  [Parameter(Mandatory=$false)] [string]$SqlUser,
  [Parameter(Mandatory=$false)] [string]$SqlPass,
  [Parameter(Mandatory=$false)] [string]$CredFile
)

$ErrorActionPreference = "Stop"

# Tep log mac dinh: <BasePath>\_TaskLogs\<Database>.log
if ([string]::IsNullOrWhiteSpace($LogPath)) {
  $LogPath = Join-Path $BasePath (Join-Path "_TaskLogs" "$Database.log")
}

# Tai khoan SQL (tuy chon): KHONG truyen mat khau tren dong lenh cua tac vu (ai mo Task Scheduler cung
# doc duoc). Phan mem ghi tai khoan vao <thu muc script>\cred\<Database>.sqlcred, mat khau ma hoa bang
# Windows DPAPI pham vi may (chi giai ma duoc tren chinh may nay), quyen doc chi danh cho tai khoan
# chay tac vu va Administrators. Khong co tep nay thi dang nhap SQL bang tai khoan Windows (-E).
if ([string]::IsNullOrWhiteSpace($SqlUser)) {
  if ([string]::IsNullOrWhiteSpace($CredFile)) {
    $CredFile = Join-Path $PSScriptRoot (Join-Path "cred" "$Database.sqlcred")
  }
  if (Test-Path -LiteralPath $CredFile) {
    Add-Type -AssemblyName System.Security
    $cred = Get-Content -LiteralPath $CredFile -Raw | ConvertFrom-Json
    $entropy = [Text.Encoding]::UTF8.GetBytes("Quan.BackupSqlCredential.v1")
    $plain = [Security.Cryptography.ProtectedData]::Unprotect(
      [Convert]::FromBase64String($cred.password), $entropy,
      [Security.Cryptography.DataProtectionScope]::LocalMachine)
    $SqlUser = [string]$cred.user
    $SqlPass = [Text.Encoding]::UTF8.GetString($plain)
  }
}

function Write-Log($ok, $targets) {
  try {
    $logDir = Split-Path -Parent $LogPath
    if ($logDir -and -not (Test-Path -LiteralPath $logDir)) {
      New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    }
    $ts = (Get-Date).ToString("s")
    $status = if ($ok) { "OK" } else { "FAIL" }
    $files = ($targets -join ";")
    "$ts|$Database|$Type|$status|$files" | Add-Content -LiteralPath $LogPath -Encoding UTF8
  } catch { }
}

# Ten CSDL dang an toan cho T-SQL: [ten] va N'ten'
$dbName = "[" + $Database.Replace("]", "]]") + "]"
$dbText = $Database.Replace("'", "''")

# 1) Tao thu muc dich theo ngay
$day = Get-Date -Format "yyyyMMdd"
$dir = Join-Path $BasePath (Join-Path $Database (Join-Path $Type $day))
New-Item -ItemType Directory -Force -Path $dir | Out-Null

# 2) Danh sach file striped
$time   = Get-Date -Format "HHmmss"
$ext    = if ($Type -eq "Log") { "trn" } elseif ($Type -eq "Diff") { "dif" } else { "bak" }
$targets = @()
for ($i=1; $i -le $Stripes; $i++) {
  $targets += (Join-Path $dir ("${Database}_$($Type.ToUpper())_${time}_$i.$ext"))
}
$disks = ($targets | ForEach-Object { "DISK = N'" + $_.Replace("'", "''") + "'" }) -join ", "

# 3) Chon chuoi T-SQL theo Type
if ($Type -eq "Full") {
  $tsql = @"
IF SERVERPROPERTY('EngineEdition') <> 4
BEGIN
  BACKUP DATABASE $dbName
  TO $disks
  WITH COMPRESSION, CHECKSUM, STATS = 5;
END
ELSE
BEGIN
  BACKUP DATABASE $dbName
  TO $disks
  WITH CHECKSUM, STATS = 5;
END;
RESTORE VERIFYONLY FROM $disks WITH CHECKSUM;
"@
}
elseif ($Type -eq "Diff") {
  $tsql = @"
BACKUP DATABASE $dbName
TO $disks
WITH DIFFERENTIAL, CHECKSUM, STATS = 5;
"@
}
else {
  $tsql = @"
IF EXISTS (
  SELECT 1
  FROM sys.dm_exec_requests
  WHERE command IN ('BACKUP DATABASE','BACKUP LOG')
    AND database_id = DB_ID(N'$dbText')
)
BEGIN
  PRINT 'Backup in progress. Skipping LOG backup.';
  RETURN;
END;

BACKUP LOG $dbName
TO $disks
WITH CHECKSUM, STATS = 5;
"@
}

# 4) Goi sqlcmd: uu tien SQL Auth neu co, neu khong dung -E
try {
  if ([string]::IsNullOrWhiteSpace($SqlUser) -or [string]::IsNullOrWhiteSpace($SqlPass)) {
    & sqlcmd -S $Instance -d master -E -b -Q $tsql
  } else {
    # Mat khau qua bien moi truong SQLCMDPASSWORD thay vi -P (tham so -P hien trong danh sach tien trinh)
    $env:SQLCMDPASSWORD = $SqlPass
    try { & sqlcmd -S $Instance -d master -U $SqlUser -b -Q $tsql }
    finally { Remove-Item Env:SQLCMDPASSWORD -ErrorAction SilentlyContinue }
  }
  if ($LASTEXITCODE -ne 0) { throw "Backup failed with exit code $LASTEXITCODE" }
  Write-Log $true $targets
}
catch {
  Write-Log $false $targets
  throw
}
'''


# =============================================================================
# CRON → schtasks
# =============================================================================

def _parse_cron(expr: str) -> Tuple[str, str, str, str, str]:
    """
    Tách 5 trường từ chuỗi CRON: phút, giờ, ngày-tháng, tháng, thứ.
    Báo lỗi nếu không đúng định dạng
    """
    match = _CRON_RE.match(expr or "")
    if not match:
        raise ValueError("Chuỗi CRON không hợp lệ (phải có 5 trường).")
    # Trả về 5 nhóm: minute, hour, day-of-month (DOM), month (MON), day-of-week (DOW).
    return match.group(1), match.group(2), match.group(3), match.group(4), match.group(5)


def _dow_to_names(dow_field: str) -> List[str]:
    """
    Chuyển trường 'thứ' của CRON thành danh sách tên viết tắt MON..SUN.
    Hỗ trợ số (0..7), tên (MON..SUN), dải (MON-FRI), danh sách (MON,WED,FRI).
    """
    # Bản đồ số->tên: CRON cho phép 0 hoặc 7 đều là Chủ nhật.
    num_map = {0: "SUN", 7: "SUN", 1: "MON", 2: "TUE", 3: "WED", 4: "THU", 5: "FRI", 6: "SAT"}
    # Mảng thứ theo thứ tự tuần để duyệt dải bằng tên (MON-FRI, v.v.).
    order = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"]

    field = (dow_field or "").strip().upper()
    # "*" hoặc "?" nghĩa là “mọi thứ”/“không chỉ định” ⇒ không lọc theo thứ ⇒ trả [].
    if field in ("*", "?"):
        return []

    names: List[str] = []
    try:
        for part in [p.strip() for p in field.replace(" ", "").split(",") if p.strip()]:
            if "-" in part:
                # Dải: ví dụ "MON-FRI" hoặc "1-5" (số).
                start, end = part.split("-", 1)
                if start.isalpha():
                    first, last = order.index(start[:3]), order.index(end[:3])
                    # Nếu dải “quấn tuần” (vd SAT-MON), ghép đuôi + đầu.
                    names.extend(order[first:last + 1] if first <= last else order[first:] + order[:last + 1])
                else:
                    first, last = int(start), int(end)
                    numbers = range(first, last + 1) if first <= last \
                        else list(range(first, 7)) + list(range(0, last + 1))
                    names.extend(num_map.get(number, "") for number in numbers)
            elif part.isalpha():
                if part[:3] not in order:
                    raise ValueError(part)
                names.append(part[:3])              # Tên (MON, TUE, ...)
            else:
                names.append(num_map.get(int(part), ""))    # Số (0..7) → tên
    except ValueError as exc:
        raise ValueError(f"Trường 'thứ' của CRON không hợp lệ: {dow_field}") from exc

    result: List[str] = []
    for name in names:
        # Loại trùng và bỏ rỗng (“” có thể do số ngoài 0..7).
        if name and name not in result:
            result.append(name)
    return result


def _safe_time(minute: str, hour: str) -> str:
    """Chuẩn hoá giờ/phút → 'HH:MM' cho schtasks /ST (nếu '*' thì 00)."""
    def clamp(text: str, upper: int) -> int:
        try:
            value = int(text)
        except ValueError as exc:
            raise ValueError(f"Giá trị giờ/phút của CRON không hợp lệ: {text}") from exc
        return min(max(value, 0), upper)

    # Nếu hour là "*", chọn 00. Ngược lại ép về 0..23.
    hours = 0 if hour == "*" else clamp(hour, 23)
    # minute là "*" hoặc kiểu mỗi-N-phút (“*/N”) thì chọn 00; còn lại ép về 0..59.
    minutes = 0 if minute == "*" or minute.startswith("*/") else clamp(minute, 59)
    return f"{hours:02d}:{minutes:02d}"


def cron_to_schtasks_args(expr: str) -> Dict[str, str]:
    """
    Ánh xạ CRON (5 trường) sang tham số schtasks:
      - Mỗi N phút:  */N * * * *  → /SC DAILY /ST 00:01 /RI N /DU 24:00
      - Hằng ngày   :   M H * * *  → /SC DAILY  /ST H:M
      - Hằng tuần   :   M H * * D  → /SC WEEKLY /D Dlist /ST H:M
      - Hàng tháng  :   M H DOM * * → /SC MONTHLY /D DOM /ST H:M (chỉ 1 ngày)
    Ném ValueError với thông báo tiếng Việt nếu mẫu CRON không được hỗ trợ.
    """
    minute, hour, dom, mon, dow = _parse_cron(expr)

    # Mỗi N phút: chỉ hỗ trợ mẫu đúng “*/N * * * *”.
    if minute.startswith("*/") and hour == "*" and dom == "*" and mon == "*" and dow == "*":
        try:
            every = int(minute[2:])
            if every <= 0:
                raise ValueError
        except ValueError as exc:
            raise ValueError("CRON không hợp lệ: '*/N * * * *' yêu cầu N > 0.") from exc
        # Bắt đầu 00:01 để tránh trùng mốc 00:00 của các lịch khác.
        return {"type": "MINUTE", "st": "00:01", "mo": str(every), "du": "24:00"}

    # Hằng tuần: có chỉ định DOW; không chỉ định DOM, MON; có HOUR cố định; MINUTE không phải “*/N”.
    day_names = _dow_to_names(dow)
    if day_names and dom == "*" and mon == "*" and hour != "*" and not minute.startswith("*/"):
        return {"type": "WEEKLY", "st": _safe_time(minute, hour), "dlist": ",".join(day_names)}

    # Hằng ngày: không chỉ định DOM, MON, DOW (hoặc “?”), giờ cố định, phút không phải “*/N”.
    if dom == "*" and mon == "*" and dow in ("*", "?") and hour != "*" and not minute.startswith("*/"):
        return {"type": "DAILY", "st": _safe_time(minute, hour)}

    # Hàng tháng (DOM = 1..31)
    if mon == "*" and dow in ("*", "?") and hour != "*" and dom not in ("*", "?"):
        if "," in dom or "-" in dom:
            raise ValueError("CRON hàng tháng chỉ hỗ trợ 1 ngày cố định (vd: '0 2 1 * *').")
        try:
            day_number = int(dom)
            if not 1 <= day_number <= 31:
                raise ValueError
        except ValueError as exc:
            raise ValueError("Giá trị ngày-tháng (DOM) không hợp lệ 1..31.") from exc
        return {"type": "MONTHLY", "st": _safe_time(minute, hour), "dom": str(day_number)}

    # Các mẫu CRON phức tạp hơn (đồng thời ràng buộc DOM + DOW, bước ở giờ, “L”, “#”, v.v.) chưa hỗ trợ.
    raise ValueError("CRON chưa hỗ trợ ánh xạ sang schtasks (mẫu quá phức tạp).")


# =============================================================================
# Định nghĩa tác vụ Task Scheduler dạng XML
# =============================================================================

_WEEKDAY_XML = {"MON": "Monday", "TUE": "Tuesday", "WED": "Wednesday", "THU": "Thursday",
                "FRI": "Friday", "SAT": "Saturday", "SUN": "Sunday"}
_MONTHS_XML = ("January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December")


def build_task_xml(cron_expr: str, command: str, arguments: str, user: str, *,
                   description: str = "", now: Optional[datetime] = None,
                   wake_to_run: Optional[bool] = None) -> str:
    """
    Dựng tệp XML định nghĩa một tác vụ Task Scheduler từ biểu thức CRON.

    Vì sao dùng XML thay cho `schtasks /Create /TR "<lệnh>"`:
      - /TR giới hạn 261 ký tự cho CẢ chương trình lẫn tham số; trong XML chúng là hai trường riêng,
        tham số dài tới hàng nghìn ký tự.
      - Lịch "mỗi N phút" của schtasks (/SC DAILY /ST 00:01 /RI N /DU 24:00) chỉ bắt đầu chuỗi lặp của
        một ngày khi lượt 00:01 của ngày đó được kích hoạt. Máy ngủ/tắt lúc nửa đêm là cả ngày hôm đó
        KHÔNG có bản sao lưu LOG nào. Ở đây dùng một trigger lặp vô thời hạn nên không phụ thuộc nửa đêm.
      - Bật StartWhenAvailable (lượt bị lỡ do máy ngủ/tắt chạy bù khi máy thức dậy), cho phép chạy khi
        dùng pin, không chạy chồng hai lượt, giới hạn thời gian chạy.
    Tệp KHÔNG chứa mật khẩu: tài khoản chạy tác vụ được nhập qua /RU /RP lúc tạo.
    """
    schedule = cron_to_schtasks_args(cron_expr)
    start = f"{(now or datetime.now()).date().isoformat()}T{schedule['st']}:00"
    if schedule["type"] == "MINUTE":
        trigger = (f"<TimeTrigger><Repetition><Interval>PT{int(schedule['mo'])}M</Interval>"
                   f"<StopAtDurationEnd>false</StopAtDurationEnd></Repetition>"
                   f"<StartBoundary>{start}</StartBoundary><Enabled>true</Enabled></TimeTrigger>")
    elif schedule["type"] == "DAILY":
        trigger = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                   f"<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>")
    elif schedule["type"] == "WEEKLY":
        days = "".join(f"<{_WEEKDAY_XML[name]} />" for name in schedule["dlist"].split(","))
        trigger = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                   f"<ScheduleByWeek><DaysOfWeek>{days}</DaysOfWeek><WeeksInterval>1</WeeksInterval>"
                   f"</ScheduleByWeek></CalendarTrigger>")
    elif schedule["type"] == "MONTHLY":
        months = "".join(f"<{month} />" for month in _MONTHS_XML)
        trigger = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                   f"<ScheduleByMonth><DaysOfMonth><Day>{int(schedule['dom'])}</Day></DaysOfMonth>"
                   f"<Months>{months}</Months></ScheduleByMonth></CalendarTrigger>")
    else:
        raise ValueError("Không hỗ trợ loại CRON này.")
    if len(arguments) > TASK_ARGUMENTS_MAX_LENGTH:
        raise ValueError("Tham số của tác vụ quá dài.")
    wake = TASK_WAKE_TO_RUN if wake_to_run is None else wake_to_run
    return (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        f"  <RegistrationInfo><Description>{xml_escape(description)}</Description></RegistrationInfo>\n"
        f"  <Triggers>{trigger}</Triggers>\n"
        '  <Principals><Principal id="Author">'
        f"<UserId>{xml_escape(user)}</UserId><LogonType>Password</LogonType>"
        "<RunLevel>HighestAvailable</RunLevel></Principal></Principals>\n"
        "  <Settings>"
        "<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
        "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
        "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>"
        "<AllowHardTerminate>true</AllowHardTerminate>"
        "<StartWhenAvailable>true</StartWhenAvailable>"
        "<RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>"
        "<IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>"
        "<AllowStartOnDemand>true</AllowStartOnDemand>"
        "<Enabled>true</Enabled><Hidden>false</Hidden><RunOnlyIfIdle>false</RunOnlyIfIdle>"
        f"<WakeToRun>{'true' if wake else 'false'}</WakeToRun>"
        f"<ExecutionTimeLimit>{TASK_EXECUTION_TIME_LIMIT}</ExecutionTimeLimit>"
        "<Priority>7</Priority></Settings>\n"
        '  <Actions Context="Author"><Exec>'
        f"<Command>{xml_escape(command)}</Command><Arguments>{xml_escape(arguments)}</Arguments>"
        "</Exec></Actions>\n"
        "</Task>\n"
    )


class _MachineProtector(DPAPIProtector):
    """DPAPI phạm vi MÁY: mọi tài khoản trên máy này giải mã được (quyền đọc tệp do icacls giới hạn)."""
    ENTROPY = SQL_CREDENTIAL_ENTROPY
    FLAGS = 0x1 | 0x4       # UI_FORBIDDEN | LOCAL_MACHINE


# =============================================================================
# Ghép dòng lệnh Windows an toàn
# =============================================================================

def escape_for_cmd(command_line: str, *, batch_file: bool) -> str:
    """
    Thoát các ký tự đặc biệt của cmd.exe trong một dòng lệnh đã ghép bằng subprocess.list2cmdline.
    - Ngoài vùng nháy kép: & | < > ^ ( ) phải có dấu ^ đứng trước.
    - Trong tệp .cmd: % phải viết thành %% (kể cả trong vùng nháy kép).
    """
    result: List[str] = []
    in_quotes = False
    for character in command_line:
        if character == '"':
            in_quotes = not in_quotes
            result.append(character)
        elif character == "%" and batch_file:
            result.append("%%")
        elif not in_quotes and character in "&|<>^()":
            result.append("^" + character)
        else:
            result.append(character)
    return "".join(result)


def normalize_windows_directory(path: str) -> str:
    """
    Chuẩn hoá đường dẫn thư mục Windows: đổi '/' -> '\\', gộp các '\\' thừa, thêm '\\' cuối.
    Giữ nguyên hai dấu '\\' đầu của đường dẫn mạng (UNC: \\\\server\\share).
    """
    text = (path or "").strip().replace("/", "\\")
    if not text:
        return ""
    is_unc = text.startswith("\\\\")
    body = re.sub(r"\\{2,}", r"\\", text.lstrip("\\") if is_unc else text)
    text = ("\\\\" + body) if is_unc else body
    return text if text.endswith("\\") else text + "\\"


class ScheduleFrame(BackupFrame):
    """
    Khung “Kịch bản Backup”:
      - Chọn DB, thư mục backup
      - Lịch CRON (tham khảo → ánh xạ schtasks)
      - Tạo script PS1 (ghi lịch sử)
      - Tạo/Xoá Task (run whether user is logged on or not) → bắt buộc nhập RU/RP
      - Hiển thị lệnh để copy
      - Backup thủ công
    """

    # Nhãn của nút gạt chọn cách lập lịch sao lưu
    MODE_WINDOWS = "Task Scheduler (Windows)"
    MODE_AGENT = "SQL Server Agent"

    def __init__(self, parent, owner_page):
        super().__init__(parent, owner_page)

        self.current_db: Optional[str] = None   # Tên DB đang chọn
        self.owner.settings.setdefault("per_db", {})  # Đảm bảo có nhánh cấu hình theo DB.

        # Tình trạng SQL Server Agent của máy chủ đang kết nối (None = chưa kiểm tra / chưa kết nối)
        self._agent_status = None
        self._agent_check_token = 0     # Bỏ qua kết quả kiểm tra cũ khi kết nối thay đổi liên tiếp

        # Layout tổng thể: hàng 6 chiếm trọng số (log), cột 0 giãn
        self.grid_rowconfigure(6, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Tiêu đề
        ctk.CTkLabel(self, text="Kịch bản Backup", font=ctk.CTkFont(size=18, weight="bold"))\
            .grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        # Nút gạt chọn cách lập lịch, đặt bên phải tiêu đề. Chỉ hiện khi máy chủ có SQL Server Agent
        # (máy chủ Express chỉ có một cách là Task Scheduler nên không cần chọn).
        self.scheduler_mode = ctk.CTkSegmentedButton(
            self, values=[self.MODE_WINDOWS, self.MODE_AGENT], command=self._show_scheduler_mode)
        self.scheduler_mode.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="e")
        self.scheduler_mode.set(self.MODE_WINDOWS)
        self._mode_chosen_by_user = False   # Người dùng đã tự chọn thì không tự chuyển nữa

        # Dựng các cụm UI chính
        self._build_db_selector(row=1)
        self._build_storage(row=2)
        self._build_schedule(row=3)
        self._build_manual_backup(row=4)
        # Hai khung lập lịch dùng CHUNG hàng 5, mỗi lúc chỉ hiện một khung (theo nút gạt ở trên)
        self._build_task_scheduler(row=5)
        self._build_agent_jobs(row=5)
        hide_grid_widget(self.scheduler_mode)   # Ẩn cho tới khi biết máy chủ có Agent

        # Hộp log trạng thái dưới cùng (chiếm toàn bộ chiều cao còn lại)
        self.status_box = LogBox(self, width=1, height=1, wrap="word",
                                 font=ctk.CTkFont(family="Consolas", size=11))
        self.status_box.grid(row=6, column=0, padx=16, pady=(6, 16), sticky="nsew")
        self._log("• Chọn CSDL, nhập thư mục đích, cấu hình CRON, tạo PS1, lập lịch bằng schtasks, hoặc backup thủ công.")

        # Khởi tạo lựa chọn DB đầu tiên (nếu có)
        self._init_db_selection()

    # ------------------------ Khối UI: chọn DB ------------------------

    def _build_db_selector(self, row: int):
        """
        Frame chứa combobox lựa chọn DB để backup
        """
        wrap = ctk.CTkFrame(self)
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")
        wrap.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(wrap, text="Chọn CSDL:").grid(row=0, column=0, padx=(12, 8), pady=8, sticky="e")

        # Combobox chọn DB (danh sách DB “đã chọn” từ owner) – thay đổi gọi _on_change_db
        self.cbo_db = ctk.CTkComboBox(wrap, values=self._database_choices() or [""], width=260,
                                      state="readonly", command=lambda _value: self._on_change_db())
        self.cbo_db.grid(row=0, column=1, padx=8, pady=8, sticky="w")
        self.cbo_db.set("")

        # Nút tải lại danh sách DB (nếu bên owner thay đổi)
        ctk.CTkButton(wrap, text="↻ Tải danh sách CSDL", command=self._reload_db_list)\
            .grid(row=0, column=2, padx=8, pady=8, sticky="w")

    # --------------------- Khối UI: thư mục lưu trữ ---------------------

    def _build_storage(self, row: int):
        """
        Frame cấu hình thư mục lưu trữ các tệp backup
        """
        wrap = ctk.CTkFrame(self)
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")
        wrap.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(wrap, text="Thư mục lưu trữ (trên máy SQL Server):")\
            .grid(row=0, column=0, padx=(12, 8), pady=8, sticky="e")
        self.ent_dir = ctk.CTkEntry(wrap, width=460,
                                    placeholder_text=r"VD: E:\SQL_Backup\ hoặc \\server\share\backup")
        self.ent_dir.grid(row=0, column=1, padx=8, pady=8, sticky="w")

        ctk.CTkButton(wrap, text="Chọn thư mục", command=self._choose_local_dir)\
            .grid(row=0, column=2, padx=8, pady=8, sticky="w")

        self.btn_test_dir = ctk.CTkButton(wrap, text="Kiểm tra quyền ghi từ SQL Server",
                                          command=self._test_write_perm_model)
        self.btn_test_dir.grid(row=1, column=1, padx=8, pady=(0, 8), sticky="w")

        # Khi rời ô nhập, tự lưu config vào per_db[current_db]["backup_dir"]
        self.ent_dir.bind("<FocusOut>", lambda _event: self._persist_for_current_db())

    # --------------------- Khối UI: lịch (CRON tham khảo) ---------------------

    def _build_schedule(self, row: int):
        """
        Frame cấu hình lịch backup theo chuỗi CRON
        """
        wrap = ctk.CTkFrame(self)
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")
        wrap.grid_columnconfigure(1, weight=1)
        wrap.grid_columnconfigure(2, weight=1)

        # 3 ô cron: full/diff/log
        ctk.CTkLabel(wrap, text="Lịch FULL (CRON):").grid(row=0, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_full = ctk.CTkEntry(wrap, width=320)
        self.ent_full.grid(row=0, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(wrap, text="Lịch DIFF (CRON):").grid(row=1, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_diff = ctk.CTkEntry(wrap, width=320)
        self.ent_diff.grid(row=1, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(wrap, text="Lịch LOG (CRON):").grid(row=2, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_log = ctk.CTkEntry(wrap, width=320)
        self.ent_log.grid(row=2, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkButton(wrap, text="💾 Lưu lịch", command=self._save_schedule)\
            .grid(row=3, column=1, padx=8, pady=(6, 8), sticky="w")

        # Ghi chú ví dụ CRON
        cron_note = (
            "CRON 5 trường: phút giờ ngày-tháng tháng thứ\n"
            "Ví dụ:\n"
            "      0 0 * * 0      → Chủ nhật 00:00 (FULL)\n"
            "      30 0 * * 1-6   → T2–T7 00:30 (DIFF)\n"
            "      */15 * * * *   → Mỗi 15 phút (LOG)\n"
            "      0 2 1 * *      → Mùng 1 hàng tháng vào lúc 02:00"
        )
        ctk.CTkLabel(wrap, text=cron_note, justify="left", anchor="nw")\
            .grid(row=0, column=2, rowspan=4, padx=12, pady=6, sticky="nsew")

    # --------------------- Khối UI: backup thủ công ---------------------

    def _build_manual_backup(self, row: int):
        """
        Frame chức năng backup thủ công
        """
        wrap = ctk.CTkFrame(self)
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")

        ctk.CTkLabel(wrap, text="Backup thủ công:", font=ctk.CTkFont(weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        # Chọn chế độ để backup
        ctk.CTkLabel(wrap, text="Kiểu:").grid(row=1, column=0, padx=(12, 8), pady=6, sticky="e")
        self.cbo_type = ctk.CTkComboBox(wrap, values=["FULL", "DIFF", "LOG"], width=120, state="readonly")
        self.cbo_type.grid(row=1, column=1, padx=8, pady=6, sticky="w")
        self.cbo_type.set("FULL")

        # Nút chạy backup
        self.btn_manual = ctk.CTkButton(wrap, text="Chạy backup", command=self._run_manual_backup)
        self.btn_manual.grid(row=1, column=2, padx=8, pady=6, sticky="w")

    # --------------------- Khối UI: Task Scheduler ---------------------

    def _build_task_scheduler(self, row: int):
        """
        Frame thiết lập cấu hình tự động backup cùng với Task Scheduler
        """
        wrap = ctk.CTkFrame(self)
        # Giữ tham chiếu để nút gạt "Task Scheduler | SQL Server Agent" ẩn/hiện khung này
        self.task_frame = wrap
        wrap.grid(row=row, column=0, padx=16, pady=8, sticky="ew")
        wrap.grid_columnconfigure(1, weight=1)
        wrap.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(wrap, text="Task Scheduler (Windows)", font=ctk.CTkFont(weight="bold"))\
            .grid(row=0, column=0, padx=12, pady=(10, 6), sticky="w")

        # Thông số chính: Instance, số file stripe, vị trí lưu PS1
        ctk.CTkLabel(wrap, text="SQL Instance:").grid(row=1, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_instance = ctk.CTkEntry(wrap, width=240)
        self.ent_instance.grid(row=1, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(wrap, text="Số strips (file):").grid(row=1, column=2, padx=(12, 8), pady=6, sticky="e")
        self.spn_stripes = ctk.CTkEntry(wrap, width=80)
        self.spn_stripes.grid(row=1, column=3, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(wrap, text="Lưu script powershell vào:").grid(row=2, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_ps1 = ctk.CTkEntry(wrap, width=420, placeholder_text=r"VD: C:\Scripts\Backup-Db.ps1")
        self.ent_ps1.grid(row=2, column=1, columnspan=2, padx=8, pady=6, sticky="w")
        ctk.CTkButton(wrap, text="Thay đổi vị trí lưu", command=self._choose_ps1_path)\
            .grid(row=2, column=3, padx=8, pady=6, sticky="w")

        # Run whether user... (mặc định True, không cho tắt)
        self.chk_run_always_var = ctk.BooleanVar(value=True)
        checkbox = ctk.CTkCheckBox(
            wrap,
            text="Run whether user is logged on or not (chạy nền, cần User/Password)",
            variable=self.chk_run_always_var
        )
        checkbox.grid(row=3, column=0, columnspan=2, padx=8, pady=(0, 8), sticky="w")
        checkbox.configure(state="disabled")  # Không cho tắt

        # User/Pass của Windows (bắt buộc khi dùng run whether...)
        ctk.CTkLabel(wrap, text="User (DOMAIN\\User hoặc User):").grid(row=4, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_user = ctk.CTkEntry(wrap, width=240)
        self.ent_user.grid(row=4, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(wrap, text="Password:").grid(row=4, column=2, padx=(12, 8), pady=6, sticky="e")
        self.ent_pass = ctk.CTkEntry(wrap, width=180, show="*")
        self.ent_pass.grid(row=4, column=3, padx=8, pady=6, sticky="w")

        # SQL Auth (tuỳ chọn) – dùng khi tài khoản Windows KHÔNG có quyền trên SQL
        ctk.CTkLabel(wrap, text="SQL User (khi tài khoản windows ko có quyền đăng nhập SQL Server):")\
            .grid(row=5, column=0, padx=(12, 8), pady=6, sticky="e")
        self.ent_sql_user = ctk.CTkEntry(wrap, width=240)
        self.ent_sql_user.grid(row=5, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(wrap, text="SQL Pass:").grid(row=5, column=2, padx=(12, 8), pady=6, sticky="e")
        self.ent_sql_pass = ctk.CTkEntry(wrap, width=180, show="*")
        self.ent_sql_pass.grid(row=5, column=3, padx=8, pady=6, sticky="w")

        # Nút thao tác
        button_row = 6
        ctk.CTkButton(wrap, text="✍️ Tạo file script", command=self._generate_ps1)\
            .grid(row=button_row, column=1, padx=8, pady=(8, 8), sticky="w")
        self.btn_check_tasks = ctk.CTkButton(wrap, text="🔍 Kiểm tra task", command=self._check_tasks)
        self.btn_check_tasks.grid(row=button_row, column=2, padx=8, pady=(8, 8), sticky="w")
        ctk.CTkButton(wrap, text="📋 Hiển thị lệnh tạo (copy chạy Admin)", command=self._show_commands)\
            .grid(row=button_row, column=3, padx=8, pady=(8, 8), sticky="w")

        ctk.CTkButton(wrap, text="🛡️ Tạo schtasks (yêu cầu quyền Admin)", command=self._create_tasks_elevated)\
            .grid(row=button_row + 1, column=1, padx=8, pady=(0, 8), sticky="w")
        ctk.CTkButton(wrap, text="🗑️ Xóa task (yêu cầu quyền Admin)", command=self._delete_tasks_elevated)\
            .grid(row=button_row + 1, column=2, padx=8, pady=(0, 8), sticky="w")

    # ------------------ Khối UI: lịch bằng SQL Server Agent ------------------

    def _build_agent_jobs(self, row: int):
        """
        Khung "Lịch bằng SQL Server Agent": cách lập lịch thay cho Task Scheduler, dành cho máy chủ có
        SQL Server Agent. Khung nằm CÙNG chỗ với khung Task Scheduler và được dựng sẵn nhưng ẨN;
        người dùng chuyển qua lại bằng nút gạt ở tiêu đề. Nút gạt chỉ hiện khi đã kết nối tới máy
        chủ CÓ Agent (bản Express không có Agent nên không bao giờ hiện).
        Job dùng chung các ô đã nhập phía trên: CSDL, thư mục lưu trữ, 3 dòng CRON. Số tệp (strips)
        lấy từ ô "Số strips" của khung Task Scheduler.
        """
        self.agent_frame = ctk.CTkFrame(self)
        self.agent_frame.grid(row=row, column=0, padx=16, pady=8, sticky="ew")
        self.agent_frame.grid_columnconfigure(4, weight=1)

        ctk.CTkLabel(self.agent_frame, text="Lịch bằng SQL Server Agent (thay cho Task Scheduler)",
                     font=ctk.CTkFont(weight="bold"))\
            .grid(row=0, column=0, columnspan=5, padx=12, pady=(10, 2), sticky="w")
        # Dòng trạng thái Agent: đang chạy / đang dừng (cập nhật mỗi lần kiểm tra)
        self.lbl_agent = ctk.CTkLabel(self.agent_frame, text="", anchor="w", justify="left")
        self.lbl_agent.grid(row=1, column=0, columnspan=5, padx=12, pady=(0, 4), sticky="ew")

        # Số tệp mỗi bản sao lưu: cùng giá trị với ô "Số strips" của khung Task Scheduler (hai ô
        # được đồng bộ khi chuyển khung và khi đổi CSDL)
        ctk.CTkLabel(self.agent_frame, text="Số tệp (strips):")\
            .grid(row=2, column=0, padx=(12, 8), pady=(4, 4), sticky="w")
        self.ent_agent_stripes = ctk.CTkEntry(self.agent_frame, width=80)
        self.ent_agent_stripes.grid(row=2, column=1, padx=8, pady=(4, 4), sticky="w")

        self.btn_agent_create = ctk.CTkButton(self.agent_frame, text="🧩 Tạo job SQL Agent",
                                              command=self._create_agent_jobs)
        self.btn_agent_create.grid(row=3, column=0, padx=(12, 8), pady=(4, 10), sticky="w")
        self.btn_agent_check = ctk.CTkButton(self.agent_frame, text="🔍 Kiểm tra job",
                                             command=self._check_agent_jobs)
        self.btn_agent_check.grid(row=3, column=1, padx=8, pady=(4, 10), sticky="w")
        self.btn_agent_delete = ctk.CTkButton(self.agent_frame, text="🗑️ Xóa job SQL Agent",
                                              fg_color="#b91c1c", hover_color="#991b1b",
                                              command=self._delete_agent_jobs)
        self.btn_agent_delete.grid(row=3, column=2, padx=8, pady=(4, 10), sticky="w")
        ctk.CTkLabel(self.agent_frame, text_color="gray60", anchor="w",
                     text="Không cần User/Password Windows hay script PS1. Thư mục lưu trữ là thư mục "
                          "trên MÁY SQL SERVER.")\
            .grid(row=3, column=3, columnspan=2, padx=8, pady=(4, 10), sticky="w")

        # Ẩn cho tới khi biết máy chủ có Agent
        hide_grid_widget(self.agent_frame)

    def _show_scheduler_mode(self, mode: str, *, by_user: bool = True):
        """
        Hiện khung lập lịch tương ứng với lựa chọn trên nút gạt:
          MODE_WINDOWS -> khung Task Scheduler (tác vụ Windows chạy script PS1)
          MODE_AGENT   -> khung SQL Server Agent (job chạy bên trong SQL Server)
        by_user=False: phần mềm tự chuyển (ví dụ vừa phát hiện máy chủ có Agent).
        """
        if by_user:
            self._mode_chosen_by_user = True
        shown, hidden = ((self.agent_frame, self.task_frame) if mode == self.MODE_AGENT
                         else (self.task_frame, self.agent_frame))
        # Đồng bộ ô "số tệp" giữa hai khung: khung sắp hiện nhận giá trị của khung sắp ẩn
        if mode == self.MODE_AGENT:
            self._set_entry(self.ent_agent_stripes, self.spn_stripes.get().strip())
        else:
            self._set_entry(self.spn_stripes, self.ent_agent_stripes.get().strip()
                            or self.spn_stripes.get().strip())
        hide_grid_widget(hidden)
        show_grid_widget(shown)
        self.scheduler_mode.set(mode)

    def _set_agent_available(self, available: bool):
        """Máy chủ có/không có Agent: hiện/ẩn nút gạt; không có thì luôn quay về Task Scheduler."""
        if available:
            show_grid_widget(self.scheduler_mode)
            if not self._mode_chosen_by_user:
                # Máy chủ có Agent: mặc định mở khung Agent (cách được khuyên dùng)
                self._show_scheduler_mode(self.MODE_AGENT, by_user=False)
        else:
            hide_grid_widget(self.scheduler_mode)
            self._show_scheduler_mode(self.MODE_WINDOWS, by_user=False)

    def _set_agent_buttons(self, enabled: bool):
        """Khóa/mở 3 nút của khung Agent (khóa trong lúc đang chạy để không bấm chồng lượt)."""
        state = "normal" if enabled else "disabled"
        for button in (self.btn_agent_create, self.btn_agent_check, self.btn_agent_delete):
            button.configure(state=state)

    # ============================ Utils ============================

    def _log(self, text: str, clear: bool = False):
        """Ghi thêm một đoạn vào khung trạng thái (clear=True: xóa nội dung cũ trước). Gọi được từ mọi luồng."""
        if clear:
            self.status_box.clear()
        self.status_box.write(text)

    def _database_choices(self) -> List[str]:
        return sorted(self.owner.selected_databases)

    @staticmethod
    def _set_entry(entry: ctk.CTkEntry, value: Any):
        entry.delete(0, "end")
        if value not in (None, ""):
            entry.insert(0, str(value))

    def _db_settings(self, database: str) -> Dict[str, Any]:
        """Cấu hình riêng của một CSDL (tạo với giá trị mặc định nếu chưa có)."""
        per_db = self.owner.settings.setdefault("per_db", {})
        db_cfg: Dict[str, Any] = per_db.setdefault(database, {})
        db_cfg.setdefault("backup_dir", None)
        if not isinstance(db_cfg.get("schedule"), dict):
            db_cfg["schedule"] = dict(DEFAULT_SCHEDULE)
        if not isinstance(db_cfg.get("scheduler"), dict):
            db_cfg["scheduler"] = {
                "instance": DEFAULT_INSTANCE, "stripes": DEFAULT_STRIPES, "ps1_path": DEFAULT_PS1_PATH,
                "run_always": True, "user": "", "pass": "", "sql_user": "", "sql_pass": ""
            }
        return db_cfg

    def _read_stripes(self, fallback: int) -> int:
        try:
            return max(1, min(64, int(self.spn_stripes.get().strip() or fallback)))
        except ValueError:
            return fallback

    # ============================ DB selection ============================

    def on_show(self):
        """Mục Lịch Backup được mở: cập nhật danh sách CSDL (có thể vừa được thêm ở mục Kết nối)."""
        self._reload_db_list(keep_form=True)
        # Lần đầu mở (hoặc sau khi đổi kết nối): kiểm tra máy chủ có SQL Server Agent không
        if self._agent_status is None:
            self._refresh_agent_availability()

    def on_connection_changed(self):
        """Người dùng vừa kết nối (lại) ở mục Kết nối: máy chủ có thể khác -> kiểm tra Agent lại."""
        self._agent_status = None
        if self.winfo_ismapped():
            self._refresh_agent_availability()
        else:
            self._set_agent_available(False)

    def on_databases_changed(self):
        if self.winfo_ismapped():
            self._reload_db_list(keep_form=True)

    def _init_db_selection(self):
        """
        Khởi tạo giá trị cho combobox
        """
        values = self._database_choices()
        # Nếu có DB mà ComboBox đang trống → set DB đầu tiên, rồi nạp form.
        if values and not self.cbo_db.get():
            self.cbo_db.set(values[0])
        self._on_change_db()

    def _reload_db_list(self, keep_form: bool = False):
        """
        Tải lại danh sách DB và điền thông tin vào các trường nếu có dữ liệu.
        keep_form=True: không nạp lại form nếu CSDL đang chọn vẫn còn trong danh sách
        (tránh ghi đè những gì người dùng đang nhập dở).
        """
        values = self._database_choices()
        self.cbo_db.configure(values=values or [""])
        if not values:
            # Nếu không có giá trị thì xóa các thông tin
            self.cbo_db.set("")
            self.current_db = None
            self._clear_form()
            return
        if self.cbo_db.get() not in values:
            self.cbo_db.set(values[0])
            self._on_change_db()
        elif not keep_form or self.current_db != self.cbo_db.get():
            self._on_change_db()

    def _on_change_db(self):
        """
        Nạp cấu hình đã lưu cho DB hiện tại (nếu có).
        """
        self.current_db = self.cbo_db.get().strip() or None
        # Nếu không có DB thì xóa sạch thông tin điền sẵn
        if not self.current_db:
            self._clear_form()
            return

        db_cfg = self._db_settings(self.current_db)

        # Storage
        self._set_entry(self.ent_dir, db_cfg.get("backup_dir"))

        # Schedule
        schedule = db_cfg["schedule"]
        self._set_entry(self.ent_full, schedule.get("full", DEFAULT_SCHEDULE["full"]))
        self._set_entry(self.ent_diff, schedule.get("diff", DEFAULT_SCHEDULE["diff"]))
        self._set_entry(self.ent_log, schedule.get("log", DEFAULT_SCHEDULE["log"]))

        # Scheduler
        scheduler = db_cfg["scheduler"]
        self._set_entry(self.ent_instance, scheduler.get("instance", DEFAULT_INSTANCE))
        self._set_entry(self.spn_stripes, scheduler.get("stripes", DEFAULT_STRIPES))
        self._set_entry(self.ent_ps1, scheduler.get("ps1_path", DEFAULT_PS1_PATH))

        # 'Run whether...' mặc định True và bị khoá (đã set ở UI)
        self.chk_run_always_var.set(True)

        # RU/RP bắt buộc; SQL Auth tuỳ chọn
        self._set_entry(self.ent_user, scheduler.get("user", ""))
        self._set_entry(self.ent_pass, scheduler.get("pass", ""))
        self._set_entry(self.ent_sql_user, scheduler.get("sql_user", ""))
        self._set_entry(self.ent_sql_pass, scheduler.get("sql_pass", ""))
        # Ô số tệp của khung SQL Server Agent hiển thị cùng giá trị
        self._set_entry(self.ent_agent_stripes, scheduler.get("stripes", DEFAULT_STRIPES))

    def _clear_form(self):
        """
        Xoá nội dung UI khi chưa có DB.
        """
        for entry in (self.ent_dir, self.ent_full, self.ent_diff, self.ent_log, self.ent_instance,
                      self.spn_stripes, self.ent_ps1, self.ent_user, self.ent_pass,
                      self.ent_sql_user, self.ent_sql_pass):
            entry.delete(0, "end")
        self.chk_run_always_var.set(True)

    def _persist_for_current_db(self):
        """
        Lưu thư mục đích cho DB hiện tại khi người dùng nhập xong.
        """
        if not self.current_db or not self.is_alive:
            return
        path = self.ent_dir.get().strip() or None
        db_cfg = self._db_settings(self.current_db)
        if db_cfg.get("backup_dir") == path:
            return      # Không đổi gì thì không ghi tệp, không ghi log
        db_cfg["backup_dir"] = path
        if self.owner.save_config(silent=True):
            self._log(f"• Đã lưu thư mục lưu trữ cho [{self.current_db}]")

    # ============================ Storage actions ============================

    def _choose_local_dir(self):
        """
        Chọn thư mục cục bộ (máy đang chạy UI). LƯU Ý: SQL Server service mới là bên ghi file ra máy.
        """
        path = filedialog.askdirectory(title="Chọn thư mục (cục bộ)", parent=self.winfo_toplevel())
        if path:
            self._set_entry(self.ent_dir, normalize_windows_directory(path))
            self._persist_for_current_db()

    def _test_write_perm_model(self):
        """
        Kiểm tra quyền ghi của SQL Server vào thư mục đích bằng cách backup DB 'model' (nhẹ).
        - Không phụ thuộc DB đang chọn (tránh gây tải trên DB lớn).
        - Dùng COPY_ONLY để file nhỏ, không ảnh hưởng chuỗi backup chính.
        - Có thử xp_dirtree để 'nhìn' thư mục (không quyết định quyền ghi).
        - Thử xoá file test bằng xp_cmdshell (nếu tắt thì bỏ qua, chỉ log).
        """
        if not self.require_connection():
            return

        # Thư mục đích trên MÁY CHẠY SQL, không phải máy UI
        target_dir = normalize_windows_directory(self.ent_dir.get())
        if not target_dir:
            self.show_warning("Thiếu thông tin",
                              "Nhập thư mục đích backup (ví dụ: E:\\SQL_Backup\\ hoặc \\\\server\\share\\path\\).")
            return

        self._log("=== KIỂM TRA QUYỀN GHI BẰNG DB 'model' (nhẹ) ===", clear=True)
        self.btn_test_dir.configure(state="disabled")
        self.run_async(self.check_backup_folder, target_dir,
                       on_error=lambda error: self._log(
                           f"[THẤT BẠI] Không xác minh được quyền ghi bằng 'model': {error}"),
                       on_done=lambda: self.btn_test_dir.configure(state="normal"),
                       loading=True, name="CheckBackupFolder")

    def check_backup_folder(self, target_dir: str) -> bool:
        """
        Luồng nền: kiểm tra SQL Server có ghi được vào thư mục chứa tệp backup hay không.
        Trả True nếu ghi được.
        """
        with self.sql.connect(query_timeout=300) as conn:
            cursor = conn.cursor()
            try:
                # 1) xp_dirtree chỉ để "nhìn" thư mục, lỗi thì bỏ qua
                try:
                    cursor.execute("EXEC master..xp_dirtree ?, 1, 1", (target_dir,))
                    cursor.fetchall()
                except Exception as error:  # pylint: disable=broad-except
                    self._log(f"[CHÚ Ý] xp_dirtree lỗi (bỏ qua bước này): {error}")

                # 2) Sinh đường dẫn file test (tên có PID để tránh trùng)
                test_path = f"{target_dir}model_PERM_TEST_{os.getpid()}_{int(time.time())}.bak"

                # 3) Backup DB 'model' → file test (nhanh, nhỏ). Đây là bước QUYẾT ĐỊNH kết luận.
                #    COPY_ONLY: không ghi nhận vào chuỗi full/diff hiện hữu
                try:
                    cursor.execute(
                        """
                        BACKUP DATABASE [model]
                        TO DISK = ?
                        WITH COPY_ONLY, INIT, SKIP, CHECKSUM, STATS = 1;
                        """,
                        (test_path,)
                    )
                    drain_result_sets(cursor)
                except Exception as error:  # pylint: disable=broad-except
                    self._log(f"[THẤT BẠI] SQL Server KHÔNG ghi được vào thư mục: {error}")
                    return False

                # 4) Thử xoá file test (nếu xp_cmdshell bật)
                try:
                    escaped = test_path.replace('"', '""')
                    cursor.execute("EXEC master..xp_cmdshell ?", (f'del "{escaped}"',))
                    cursor.fetchall()
                except Exception:  # pylint: disable=broad-except
                    # Không sao nếu xp_cmdshell tắt — chỉ nhắc admin xoá tay
                    self._log(f"[CHÚ Ý] xp_cmdshell tắt/không xoá được. Hãy xoá tay file test nếu cần:\n   {test_path}")

                self._log("[KẾT LUẬN] SQL Server CÓ thể ghi vào thư mục (test bằng database 'model').")
                return True
            finally:
                cursor.close()

    # ============================= Schedule (CRON) =============================

    def _save_schedule(self):
        """
        Lưu 3 dòng CRON (tham khảo) – phục vụ biến sang schtasks.
        """
        if not self.current_db:
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return
        # Lấy thông tin lịch backup 3 trường: FULL, DIFF, LOG
        full = self.ent_full.get().strip()
        diff = self.ent_diff.get().strip()
        log = self.ent_log.get().strip()

        # Kiểm tra từng CRON: đúng 5 trường VÀ ánh xạ được sang schtasks
        for expression, name in ((full, "FULL"), (diff, "DIFF"), (log, "LOG")):
            try:
                cron_to_schtasks_args(expression)
            except ValueError as error:
                self.show_warning("CRON không hợp lệ", f"Lịch {name}: {error}")
                return

        # Nếu hợp lệ thì lưu vào tệp cấu hình
        self._db_settings(self.current_db)["schedule"] = {"full": full, "diff": diff, "log": log}
        if self.owner.save_config(silent=True):
            self.show_info("Đã lưu", f"Đã lưu lịch (tham khảo) cho [{self.current_db}].")

    # ============================== Manual backup ==============================

    def _run_manual_backup(self):
        """
        Chạy BACKUP trực tiếp (FULL/DIFF/LOG) thủ công
        """
        if not self.require_connection():
            return
        database = self.current_db
        if not database:
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước khi backup.")
            return

        backup_dir = normalize_windows_directory(self.ent_dir.get()) \
            or normalize_windows_directory(self._db_settings(database).get("backup_dir") or "")
        if not backup_dir:
            self.show_warning("Thiếu thông tin", "Chưa có thư mục lưu trữ cho CSDL này.")
            return

        # Lấy loại backup từ combobox: FULL DIFF hoặc LOG
        backup_type = self.cbo_type.get().strip().upper()
        stripes = self._read_stripes(MANUAL_BACKUP_FALLBACK_STRIPES)
        timestamp = self.owner.timestamp_str()

        self._log(f"=== BACKUP THỦ CÔNG [{database}] {backup_type} ===", clear=True)
        self.btn_manual.configure(state="disabled")
        self.run_async(self.backup_manual_in_thread, database, backup_type, backup_dir, stripes, timestamp,
                       on_error=self._on_manual_backup_error,
                       on_done=lambda: self.btn_manual.configure(state="normal"),
                       loading=True, name="ManualBackup")

    def _on_manual_backup_error(self, error: BaseException):
        # Gợi ý nhanh nếu là lỗi đường dẫn/quyền
        message = str(error)
        if "Operating system error 3" in message:
            hint = (
                "\n[HƯỚNG DẪN] Đường dẫn không tồn tại từ MÁY SQL.\n"
                "• Kiểm tra lại base path (ví dụ E:\\SQL_Backup\\) trên máy chạy dịch vụ SQL Server.\n"
                "• Bảo đảm các thư mục trung gian đã được tạo và đúng chính tả (ổ đĩa tồn tại).\n"
            )
        elif "Operating system error 5" in message:
            hint = (
                "\n[HƯỚNG DẪN] Access is denied.\n"
                "• Cấp quyền ghi cho tài khoản dịch vụ SQL Server (ví dụ NT SERVICE\\MSSQL$SQLEXPRESS hoặc tài khoản domain) lên thư mục đích.\n"
                "• Nếu backup qua UNC (\\\\server\\share\\...), cấp quyền share + NTFS cho tài khoản dịch vụ.\n"
            )
        else:
            hint = ""
        self._log(f"[LỖI] {message}{hint}")

    @staticmethod
    def _render_sql_for_log(sql: str, params: tuple) -> str:
        """
        Tạo bản SQL có thể copy-paste trong SSMS từ câu lệnh parameterized (dùng ?).
        Mặc định coi mọi tham số là chuỗi (đường dẫn). Nếu có số -> không bọc N''.
        """
        def to_tsql_literal(value):
            if value is None:
                return "NULL"
            if isinstance(value, (int, float)):
                return str(value)
            # escape single quote: ' -> '' ; ưu tiên N'...' để an toàn unicode
            return "N'" + str(value).replace("'", "''") + "'"

        values = iter(params or ())
        return "".join(to_tsql_literal(next(values, None)) if character == "?" else character
                       for character in sql)

    def backup_manual_in_thread(self, database: str, type_backup: str, backup_dir: str,
                                strip_file: int, timestamp: str) -> None:
        """
        Thực hiện backup thủ công trong một luồng riêng.
        - Chỉ nhận 1 base path (máy SQL phải nhìn thấy & có quyền).
        - FULL/DIFF: nhiều stripes trong cùng thư mục.
        - LOG: kiểm tra recovery model + yêu cầu có FULL backup trước.
        """
        # Type + phần mở rộng + tên hiển thị
        backup_type = (type_backup or "FULL").upper()
        if backup_type == "LOG":
            subdir, extension = "Log", "trn"
        elif backup_type == "DIFF":
            subdir, extension = "Diff", "dif"
        else:
            backup_type, subdir, extension = "FULL", "Full", "bak"

        # Timestamp & thư mục ngày
        date_part, _, time_part = timestamp.partition("_")
        # Thư mục đích: <base>\<DB>\<Subdir>\<YYYYMMDD>\
        folder = normalize_windows_directory(f"{backup_dir}{database}\\{subdir}\\{date_part}")
        quoted_db = quote_identifier(database)
        backup_name = f"{database} {subdir} {timestamp}".replace("'", "''")

        # query_timeout=0: backup có thể chạy rất lâu
        with self.sql.connect(query_timeout=0) as conn:
            cursor = conn.cursor()
            try:
                # LOG: kiểm tra điều kiện
                if backup_type == "LOG":
                    cursor.execute("SELECT recovery_model_desc FROM sys.databases WHERE name = ?", (database,))
                    row = cursor.fetchone()
                    if not row:
                        self._log(f"[LỖI] Không tìm thấy DB '{database}'.")
                        return
                    if (row[0] or "").upper() not in ("FULL", "BULK_LOGGED"):
                        self._log(
                            "[HƯỚNG DẪN] DB đang 'SIMPLE'. Hãy chuyển sang FULL/BULK_LOGGED và chạy 1 FULL BACKUP trước.\n"
                            f"  ALTER DATABASE {quoted_db} SET RECOVERY FULL;")
                        return

                    cursor.execute("""
                        SELECT TOP 1 backup_finish_date
                        FROM msdb.dbo.backupset
                        WHERE database_name = ? AND type = 'D'
                        ORDER BY backup_finish_date DESC
                    """, (database,))
                    if not cursor.fetchone():
                        self._log("[HƯỚNG DẪN] Chưa có FULL backup trước đó. Hãy chạy FULL trước khi backup LOG.")
                        return

                # Tạo thư mục ở máy SQL (xp_create_subdir tự tạo cả các cấp trung gian, không cần xp_cmdshell)
                try:
                    cursor.execute("EXEC master..xp_create_subdir ?", (folder,))
                    drain_result_sets(cursor)
                except Exception as error:  # pylint: disable=broad-except
                    # Không tạo được (không quyền...) thì để BACKUP báo lỗi cụ thể
                    logger.debug("xp_create_subdir lỗi (bỏ qua): %s", error)

                # Targets nhiều stripes trong CÙNG thư mục
                stripes = max(1, int(strip_file or 1))
                targets = [f"{folder}{database}_{backup_type}_{time_part}_{index}.{extension}"
                           for index in range(1, stripes + 1)]

                self._log(f"→ [{database}] [{backup_type}] STRIPES={stripes}")
                self._log("\n".join(f"   • {path}" for path in targets))

                # Xây lệnh BACKUP
                disks_sql = ", ".join(["DISK = ?"] * len(targets))
                options = "INIT, CHECKSUM, STATS = 5, MAXTRANSFERSIZE = 4194304, BUFFERCOUNT = 64"
                if backup_type == "LOG":
                    tsql = f"BACKUP LOG {quoted_db} TO {disks_sql} WITH {options};"
                elif backup_type == "DIFF":
                    tsql = (f"BACKUP DATABASE {quoted_db} TO {disks_sql} "
                            f"WITH DIFFERENTIAL, {options}, NAME = N'{backup_name}';")
                else:
                    tsql = (f"BACKUP DATABASE {quoted_db} TO {disks_sql} "
                            f"WITH {options}, NAME = N'{backup_name}';")

                # Ghi bản T-SQL đã render vào log của ứng dụng để kiểm tra/copy-paste khi cần
                logger.info("Backup thủ công: %s", self._render_sql_for_log(tsql, tuple(targets)))

                cursor.execute(tsql, tuple(targets))
                # Lệnh backup chạy theo từng giai đoạn: phải đọc hết các result set, nếu không kết nối
                # đóng lại giữa chừng và không có tệp backup nào được sinh ra (dù không báo lỗi).
                drain_result_sets(cursor)

                # ----- XÁC MINH sau khi backup: file phải tồn tại -----
                missing = []
                for path in targets:
                    try:
                        # master..xp_fileexist trả 3 cột (File Exists, File is a Directory, Parent Directory Exists)
                        cursor.execute("EXEC master..xp_fileexist ?", (path,))
                        row = cursor.fetchone()
                        if row is not None and not int(row[0] or 0):
                            missing.append(path)
                    except Exception:  # pylint: disable=broad-except
                        # Nếu xp_fileexist không khả dụng, bỏ qua kiểm tra chi tiết
                        pass

                if missing:
                    # Gợi ý nguyên nhân phổ biến
                    self._log(
                        "[CẢNH BÁO] BACKUP đã chạy nhưng không thấy file được tạo:\n"
                        + "\n".join(f"   • {path}" for path in missing)
                        + "\n\n• Kiểm tra quyền ghi của tài khoản dịch vụ SQL Server vào thư mục trên MÁY SQL."
                        "\n• Đảm bảo ổ đĩa/đường dẫn tồn tại và không bị phần mềm bảo vệ chặn ghi."
                        "\n• Nếu dùng antivirus/EDR, thử tạm thời exclude thư mục backup."
                    )
                else:
                    self._log("   ✓ Hoàn tất. Đã xác minh thấy các file backup.")
            finally:
                cursor.close()

    # ============================ SQL Server Agent ============================

    def _refresh_agent_availability(self):
        """
        Hỏi máy chủ đang kết nối có SQL Server Agent không (chạy ở luồng nền), rồi:
          - có Agent  -> hiện nút gạt "Task Scheduler | SQL Server Agent" và trạng thái Agent
                         (đang chạy / đang dừng) trong khung Agent;
          - không có  -> ẩn nút gạt, chỉ dùng Task Scheduler (ví dụ bản Express, Azure SQL Database).
        Chưa kết nối thì ẩn nút gạt, không gửi truy vấn nào.
        """
        if not self.sql.is_configured:
            self._agent_status = None
            self._set_agent_available(False)
            return

        self._agent_check_token += 1
        token = self._agent_check_token

        def loaded(overview):
            if token != self._agent_check_token:
                return      # Đã có lượt kiểm tra mới hơn (người dùng vừa đổi kết nối)
            self._agent_status = overview.agent
            if not overview.agent.available:
                self._set_agent_available(False)
                return
            # Agent đang dừng: vẫn cho tạo job nhưng nhắc rằng job chưa chạy được
            color = ("#b45309", "#f59e0b") if overview.agent.running is False else ("gray20", "gray80")
            self.lbl_agent.configure(text=f"Máy chủ {overview.server_name}: SQL Server Agent "
                                          f"{overview.agent.summary}", text_color=color)
            self._set_agent_available(True)

        def failed(error: BaseException):
            # Không xác định được thì ẩn khung (không làm phiền bằng hộp thoại)
            if token == self._agent_check_token:
                logger.info("Không kiểm tra được SQL Server Agent: %s", error)
                self._set_agent_available(False)

        self.run_async(load_server_overview, self.sql, on_success=loaded, on_error=failed,
                       name="CheckSqlAgent")

    def _collect_agent_job_input(self) -> Optional[Dict[str, Any]]:
        """
        Đọc và kiểm tra các ô nhập dùng cho job Agent (luồng giao diện).
        Trả về dict {database, base_path, stripes, schedules} hoặc None nếu thiếu/sai (đã báo lỗi).
        """
        if not self.require_connection():
            return None
        if not self.current_db:
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return None
        base_path = self._backup_dir_for_current_db()
        if not base_path:
            self.show_warning("Thiếu thông tin", "Nhập thư mục lưu trữ (trên máy SQL Server) trước.")
            return None
        # Số tệp nhập ở khung Agent -> ghi về ô "Số strips" chung rồi lưu cấu hình (lần sau mở vẫn còn)
        self._set_entry(self.spn_stripes, self.ent_agent_stripes.get().strip())
        stripes = self._read_stripes(DEFAULT_STRIPES)
        self._persist_scheduler_fields()

        # Dịch từng dòng CRON sang lịch của Agent; dòng nào sai thì báo rõ dòng đó
        schedules: Dict[str, sql_agent_jobs.AgentSchedule] = {}
        for backup_type, entry in (("FULL", self.ent_full), ("DIFF", self.ent_diff), ("LOG", self.ent_log)):
            try:
                schedules[backup_type] = sql_agent_jobs.cron_to_agent_schedule(entry.get().strip())
            except ValueError as error:
                self.show_error("CRON chưa hợp lệ", f"Lịch {backup_type}: {error}")
                return None

        # (CSDL ở recovery SIMPLE không sao lưu LOG được: create_backup_jobs tự bỏ qua job LOG)
        return {"database": self.current_db,
                "base_path": normalize_windows_directory(base_path).rstrip("\\") or base_path,
                "stripes": stripes,
                "schedules": schedules}

    def _create_agent_jobs(self):
        """Bấm "🧩 Tạo job SQL Agent": hỏi xác nhận rồi tạo 3 job FULL/DIFF/LOG ở luồng nền."""
        values = self._collect_agent_job_input()
        if values is None:
            return
        database, schedules = values["database"], values["schedules"]
        names = sql_agent_jobs.job_names(database)

        # Hộp thoại xác nhận liệt kê đúng những gì sẽ được tạo
        lines = [f"  • {names[backup_type]}: {schedule.description}"
                 for backup_type, schedule in schedules.items()]
        warning = ""
        if self._agent_status is not None and self._agent_status.running is False:
            warning = "\n\n⚠ SQL Server Agent đang DỪNG: job chỉ chạy sau khi dịch vụ được bật lại."
        if not self.ask_ok_cancel(
                "Tạo job SQL Server Agent",
                f"Tạo các job sao lưu cho CSDL [{database}] (job cũ cùng tên sẽ được thay thế):\n"
                + "\n".join(lines)
                + f"\n\nThư mục lưu trữ (trên máy SQL Server): {values['base_path']}"
                  f"\nSố tệp mỗi bản sao lưu: {values['stripes']}"
                + warning
                + "\n\nNếu CSDL này đã có tác vụ Windows Task Scheduler (BK_*), hãy xóa chúng sau "
                  "khi tạo job để không sao lưu hai lần."):
            return

        self._log(f"=== Tạo job SQL Server Agent cho [{database}] ===", clear=True)
        self._set_agent_buttons(False)

        def created(result: sql_agent_jobs.JobCreationResult):
            for name in result.created:
                self._log(f"[OK] Đã tạo job {name}")
            for name, reason in result.skipped.items():
                self._log(f"[BỎ QUA] {name}: {reason}")
            self._log("• Xem lịch sử chạy ở mục Giám sát > Lịch sử job, hoặc bấm '🔍 Kiểm tra job'.")
            message = "Đã tạo:\n" + "\n".join(result.created)
            if result.skipped:
                message += "\n\nBỏ qua:\n" + "\n".join(f"{name}: {reason}"
                                                       for name, reason in result.skipped.items())
            self.show_info("Đã tạo job", message)

        def failed(error: BaseException):
            # Lỗi thường gặp: tài khoản đang kết nối không phải sysadmin
            self._log(f"[LỖI] Không tạo được job:\n{describe_sql_error(error)}")
            self.show_error("Không tạo được job", describe_sql_error(error))

        self.run_async(sql_agent_jobs.create_backup_jobs, self.sql, database, values["base_path"],
                       values["stripes"], schedules,
                       on_success=created, on_error=failed,
                       on_done=lambda: self._set_agent_buttons(True),
                       loading=True, name="CreateAgentJobs")

    def _check_agent_jobs(self):
        """Bấm "🔍 Kiểm tra job": hiện tình trạng 3 job của CSDL đang chọn (lịch, lần chạy, kết quả)."""
        if not self.require_connection():
            return
        if not self.current_db:
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return
        database = self.current_db
        names = sql_agent_jobs.job_names(database)
        self._log(f"=== Job SQL Server Agent của [{database}] ===", clear=True)
        self._set_agent_buttons(False)

        def loaded(jobs):
            for backup_type, job in jobs.items():
                if job is None:
                    self._log(f"{names[backup_type]}: CHƯA CÓ")
                    continue
                self._log(f"{job.name}: {'BẬT' if job.enabled else 'TẮT'} | lịch: {job.schedule_text}\n"
                          f"   lần chạy gần nhất: {format_moment(job.last_run) or '(chưa chạy)'} "
                          f"{job.last_outcome}\n"
                          f"   lần chạy kế tiếp: {format_moment(job.next_run) or '-'}")

        self.run_async(sql_agent_jobs.find_backup_jobs, self.sql, database,
                       on_success=loaded,
                       on_error=lambda error: self._log(f"[LỖI] {describe_sql_error(error)}"),
                       on_done=lambda: self._set_agent_buttons(True),
                       name="CheckAgentJobs")

    def _delete_agent_jobs(self):
        """Bấm "🗑️ Xóa job SQL Agent": xóa 3 job của CSDL đang chọn (hỏi xác nhận trước)."""
        if not self.require_connection():
            return
        if not self.current_db:
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return
        database = self.current_db
        if not self.ask_ok_cancel("Xóa job SQL Server Agent",
                                  f"Xóa các job sao lưu tự động (FULL/DIFF/LOG) của CSDL [{database}]?\n"
                                  "Các tệp backup đã tạo không bị xóa."):
            return
        self._log(f"=== Xóa job SQL Server Agent của [{database}] ===", clear=True)
        self._set_agent_buttons(False)

        def deleted(job_list: List[str]):
            if job_list:
                for name in job_list:
                    self._log(f"[OK] Đã xóa job {name}")
            else:
                self._log("Không có job nào để xóa.")

        self.run_async(sql_agent_jobs.delete_backup_jobs, self.sql, database,
                       on_success=deleted,
                       on_error=lambda error: self._log(f"[LỖI] {describe_sql_error(error)}"),
                       on_done=lambda: self._set_agent_buttons(True),
                       name="DeleteAgentJobs")

    # ============================ Task Scheduler ============================

    def _choose_ps1_path(self):
        """Chọn nơi lưu script PS1."""
        path = filedialog.asksaveasfilename(
            title="Lưu file PowerShell", defaultextension=".ps1", parent=self.winfo_toplevel(),
            filetypes=[("PowerShell Script", "*.ps1"), ("All Files", "*.*")]
        )
        if path:
            self._set_entry(self.ent_ps1, path.replace("/", "\\"))
            self._persist_scheduler_fields()

    def _persist_scheduler_fields(self) -> bool:
        """Lưu các trường Task Scheduler vào config DB hiện tại. Trả True nếu ghi được tệp."""
        if not self.current_db:
            return False
        scheduler = self._db_settings(self.current_db)["scheduler"]
        scheduler["instance"] = self.ent_instance.get().strip() or DEFAULT_INSTANCE
        scheduler["stripes"] = self._read_stripes(1)
        scheduler["ps1_path"] = self.ent_ps1.get().strip() or DEFAULT_PS1_PATH
        scheduler["run_always"] = True  # cố định theo yêu cầu
        scheduler["user"] = self.ent_user.get().strip()
        # Mật khẩu giữ nguyên từng ký tự; khi ghi ra tệp sẽ được mã hóa bằng DPAPI (utils/app_config.py)
        scheduler["pass"] = self.ent_pass.get()
        scheduler["sql_user"] = self.ent_sql_user.get().strip()
        scheduler["sql_pass"] = self.ent_sql_pass.get()
        return self.owner.save_config(silent=True)

    def _backup_dir_for_current_db(self) -> Optional[str]:
        """Thư mục backup của CSDL đang chọn (ưu tiên ô nhập, sau đó tới cấu hình đã lưu)."""
        if not self.current_db:
            return None
        typed = self.ent_dir.get().strip()
        if typed:
            self._persist_for_current_db()
            return typed
        return self._db_settings(self.current_db).get("backup_dir")

    def _generate_ps1(self):
        """
        Sinh script PowerShell:
        - Có ghi log (BasePath\\_TaskLogs\\DB.log)
        - Hỗ trợ SqlUser/SqlPass (nếu tài khoản Windows không có quyền SQL)
        - Xử lý lỗi: ghi FAIL vào log và ném ngoại lệ (để Task thấy LastRun != 0)
        - Một tệp script dùng chung cho mọi CSDL (tên CSDL truyền qua tham số -Database)
        """
        if not self.current_db:
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return
        backup_dir = self._backup_dir_for_current_db()
        if not backup_dir:
            self.show_warning("Thiếu thông tin", "Chưa có thư mục lưu trữ cho CSDL này.")
            return

        ps1_path = self.ent_ps1.get().strip() or DEFAULT_PS1_PATH
        log_path = os.path.join(backup_dir.rstrip("\\/"), "_TaskLogs", f"{self.current_db}.log")
        self._persist_scheduler_fields()

        try:
            directory = os.path.dirname(ps1_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            # utf-8-sig: Windows PowerShell 5.1 cần BOM để đọc đúng tệp UTF-8
            with open(ps1_path, "w", encoding="utf-8-sig", newline="\r\n") as stream:
                stream.write(_PS1_CONTENT)
        except OSError as error:
            self.show_error("Lỗi", f"Không lưu được PS1: {error}")
            return

        self._log(f"[OK] Đã ghi PS1: {ps1_path}\n• Log: {log_path}\n• Hỗ trợ SqlUser/SqlPass (nếu cần).",
                  clear=True)
        self.show_info("Tạo PS1", f"Đã tạo script:\n{ps1_path}\nScript hỗ trợ SQL Auth tuỳ chọn.")

    def _task_names(self) -> Dict[str, str]:
        """Tên 3 task chuẩn hoá theo DB."""
        database = self.current_db or "DB"
        return {"FULL": f"BK_FULL_{database}", "DIFF": f"BK_DIFF_{database}", "LOG": f"BK_LOG_{database}"}

    @staticmethod
    def _cmd_line(arguments: List[str]) -> str:
        """Một dòng lệnh cho tệp .cmd (thoát ký tự đặc biệt của cmd.exe)."""
        return escape_for_cmd(subprocess.list2cmdline(arguments), batch_file=True)

    def _credential_target(self, ps1_path: str) -> str:
        """Nơi lưu tệp tài khoản SQL của CSDL đang chọn (script PS1 tự tìm ở đúng chỗ này)."""
        return os.path.join(os.path.dirname(ps1_path) or ".", "cred", f"{self.current_db}.sqlcred")

    def _task_creation_lines(self) -> Optional[List[str]]:
        """
        Chuẩn bị mọi thứ để tạo 3 tác vụ FULL/DIFF/LOG của CSDL đang chọn và trả về các dòng lệnh
        (chạy bằng quyền Administrator):
          - Tệp XML định nghĩa tác vụ: <thư mục script>\\tasks\\BK_<LOẠI>_<DB>.xml (không chứa mật khẩu).
            Tạo tác vụ bằng /XML thay cho /TR nên không còn giới hạn 261 ký tự của dòng lệnh.
          - schtasks /Create /XML ... /RU /RP (mật khẩu Windows chỉ nằm trong tệp .cmd tạm, tự xóa).
          - Tài khoản SQL (nếu có): ghi vào tệp mã hóa DPAPI phạm vi máy, giới hạn quyền đọc bằng icacls.
        """
        if not self.current_db:
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return None
        backup_dir = self._backup_dir_for_current_db()
        if not backup_dir:
            self.show_warning("Thiếu thông tin", "Chưa có thư mục lưu trữ cho CSDL này.")
            return None

        # Lấy thông tin MỚI NHẤT từ các ô nhập và lưu lại
        self._persist_scheduler_fields()
        db_cfg = self._db_settings(self.current_db)
        schedule = db_cfg["schedule"]
        scheduler = db_cfg["scheduler"]
        user, password = scheduler.get("user", ""), scheduler.get("pass", "")
        if not user or not password:
            self.show_error("Thiếu thông tin", "Cần nhập User/Password (Windows) để tạo task chạy nền.")
            return None

        ps1_path = scheduler.get("ps1_path") or DEFAULT_PS1_PATH
        if not os.path.isfile(ps1_path):
            self.show_error("Thiếu script PS1",
                            f"Không tìm thấy file PS1:\n{ps1_path}\nHãy tạo bằng '✍️ Tạo file script' trước.")
            return None
        if not self._ensure_current_ps1(ps1_path):
            return None

        base = normalize_windows_directory(backup_dir) or backup_dir
        if not re.fullmatch(r"[A-Za-z]:\\", base):
            base = base.rstrip("\\")    # Giữ "D:\" (bỏ "\" thì "D:" là thư mục hiện hành của ổ D)
        common = ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                  "-File", ps1_path,
                  "-Instance", scheduler.get("instance") or DEFAULT_INSTANCE,
                  "-Database", self.current_db,
                  "-BasePath", base,
                  "-Stripes", str(scheduler.get("stripes") or 1),
                  "-LogPath", os.path.join(base, "_TaskLogs", f"{self.current_db}.log")]

        task_folder = os.path.join(os.path.dirname(ps1_path) or ".", "tasks")
        names = self._task_names()
        lines: List[str] = []
        try:
            os.makedirs(task_folder, exist_ok=True)
            for key, cron_key, type_name in (("FULL", "full", "Full"), ("DIFF", "diff", "Diff"),
                                             ("LOG", "log", "Log")):
                arguments = subprocess.list2cmdline(common + ["-Type", type_name])
                xml = build_task_xml(schedule.get(cron_key, ""), "powershell.exe", arguments, user,
                                     description=f"Sao lưu {type_name.upper()} CSDL {self.current_db} "
                                                 f"(tạo bởi phần mềm)")
                xml_path = os.path.join(task_folder, f"{names[key]}.xml")
                # Task Scheduler đọc tệp XML dạng UTF-16 (có BOM)
                with open(xml_path, "w", encoding="utf-16", newline="\r\n") as stream:
                    stream.write(xml)
                lines.append(self._cmd_line(["schtasks", "/Create", "/TN", names[key], "/XML", xml_path,
                                             "/RU", user, "/RP", password, "/F"]))
        except ValueError as error:
            self.show_error("CRON/Thông tin chưa hợp lệ", str(error))
            return None
        except OSError as error:
            self.show_error("Lỗi", f"Không ghi được tệp định nghĩa tác vụ vào {task_folder}:\n{error}")
            return None

        credential_lines = self._credential_lines(ps1_path, user, scheduler.get("sql_user", ""),
                                                  scheduler.get("sql_pass", ""))
        if credential_lines is None:
            return None
        return credential_lines + lines

    def _ensure_current_ps1(self, ps1_path: str) -> bool:
        """Script PS1 do bản cũ tạo không đọc được tệp tài khoản SQL: tự cập nhật sang phiên bản mới."""
        try:
            with open(ps1_path, "r", encoding="utf-8-sig", errors="replace") as stream:
                if PS1_VERSION_MARKER in stream.read(400):
                    return True
            with open(ps1_path, "w", encoding="utf-8-sig", newline="\r\n") as stream:
                stream.write(_PS1_CONTENT)
        except OSError as error:
            self.show_error("Lỗi", f"Không cập nhật được script PS1:\n{ps1_path}\n{error}")
            return False
        self._log(f"• Đã cập nhật script PS1 lên phiên bản mới: {ps1_path}")
        return True

    def _credential_lines(self, ps1_path: str, run_as: str, sql_user: str,
                          sql_pass: str) -> Optional[List[str]]:
        """
        Các dòng lệnh ghi/xóa tệp tài khoản SQL của CSDL đang chọn.
        Mật khẩu được mã hóa bằng DPAPI PHẠM VI MÁY (tác vụ có thể chạy bằng tài khoản Windows khác
        với người đang dùng phần mềm), rồi icacls chỉ cho tài khoản chạy tác vụ, Administrators và
        SYSTEM đọc tệp. Tệp được ghi tạm rồi chuyển vào chỗ trong cửa sổ Administrator, vì tệp cũ đã
        bị khóa quyền nên tài khoản thường không ghi đè được.
        """
        target = self._credential_target(ps1_path)
        if not sql_user or not sql_pass:
            # Không dùng tài khoản SQL: xóa tệp cũ (nếu có) để script đăng nhập bằng tài khoản Windows
            return [escape_for_cmd(f'if exist "{target}" del /F /Q "{target}"', batch_file=True)]
        try:
            protected = _MachineProtector().protect(sql_pass.encode("utf-8"))
            payload = json.dumps({"user": sql_user, "password": base64.b64encode(protected).decode("ascii")})
            with tempfile.NamedTemporaryFile("w", prefix="sqlcred_", suffix=".tmp", delete=False,
                                             encoding="utf-8") as stream:
                stream.write(payload)
                temporary = stream.name
        except (StoreError, OSError) as error:
            self.show_error("Lỗi", f"Không mã hóa được mật khẩu SQL: {error}")
            return None
        folder = os.path.dirname(target)
        return [
            escape_for_cmd(f'if not exist "{folder}" mkdir "{folder}"', batch_file=True),
            self._cmd_line(["move", "/Y", temporary, target]),
            self._cmd_line(["icacls", target, "/inheritance:r", "/grant:r", f"{run_as}:R",
                            "*S-1-5-32-544:F", "*S-1-5-18:F"]),
        ]

    def _check_tasks(self):
        """Kiểm tra 3 task của CSDL hiện tại đã tồn tại trong Task Scheduler chưa (luồng nền)."""
        names = self._task_names()
        self._log("=== Kiểm tra Task Scheduler ===", clear=True)
        self.btn_check_tasks.configure(state="disabled")

        def work() -> Dict[str, Optional[bool]]:
            result: Dict[str, Optional[bool]] = {}
            for label in ("FULL", "DIFF", "LOG"):
                try:
                    process = subprocess.run(
                        ["schtasks", "/Query", "/TN", names[label]],
                        capture_output=True, text=True, shell=False, check=False,
                        timeout=30, creationflags=_CREATE_NO_WINDOW)
                    result[label] = process.returncode == 0
                except (OSError, subprocess.SubprocessError) as error:
                    logger.warning("Không truy vấn được task %s: %s", names[label], error)
                    result[label] = None
            return result

        def finished(result: Dict[str, Optional[bool]]):
            for label in ("FULL", "DIFF", "LOG"):
                state = {True: "ĐÃ TỒN TẠI", False: "CHƯA CÓ", None: "KHÔNG KIỂM TRA ĐƯỢC"}[result[label]]
                self._log(f"{label}: {names[label]} -> {state}")
            self.show_info("Kiểm tra task",
                           "Đã hoàn tất quá trình kiểm tra.\nXem kết quả trong khung trạng thái bên dưới.")

        self.run_async(work, on_success=finished,
                       on_error=lambda error: self._log(f"[LỖI] Không kiểm tra được task: {error}"),
                       on_done=lambda: self.btn_check_tasks.configure(state="normal"),
                       name="CheckTasks")

    def _run_elevated_batch(self, prefix: str, lines: List[str], success_title: str,
                            success_message: str):
        """
        Ghi các lệnh vào một tệp .cmd tạm rồi chạy bằng quyền Administrator (UAC).
        Tệp tạm có thể chứa mật khẩu nên tự xóa chính nó sau khi chạy xong.
        """
        try:
            with tempfile.NamedTemporaryFile(prefix=prefix, suffix=".cmd", delete=False, mode="w",
                                             encoding="utf-8", newline="") as stream:
                batch_path = stream.name
                stream.write("@echo on\r\n")
                # Đọc tệp theo UTF-8 để đường dẫn/tên có dấu tiếng Việt không bị sai mã
                stream.write("chcp 65001 > nul\r\n")
                for line in lines:
                    stream.write(line + "\r\n")
                stream.write(BATCH_SELF_DELETE_LINE + "\r\n")
        except OSError as error:
            self.show_error("Lỗi", f"Không tạo được file batch: {error}")
            return

        self._log(f"→ Mở Administrator và chạy: {batch_path}")
        try:
            result = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", f'/c "{batch_path}"', None, 1)
        except (AttributeError, OSError) as error:
            self._remove_file(batch_path)
            self.show_error("Lỗi", f"Không thể chạy nâng quyền: {error}")
            return
        if result <= 32:
            # Người dùng từ chối UAC hoặc lỗi: xóa tệp ngay vì nó sẽ không tự xóa được
            self._remove_file(batch_path)
            self.show_error("Không thể nâng quyền",
                            f"Mã lỗi ShellExecute: {result}\nHãy thử lại và chọn Yes ở hộp thoại xin quyền Administrator.")
        else:
            self.show_info(success_title, success_message)

    @staticmethod
    def _remove_file(path: str):
        try:
            os.remove(path)
        except OSError:
            pass

    def _create_tasks_elevated(self):
        """
        Tạo 3 task FULL/DIFF/LOG từ tệp XML (xem _task_creation_lines):
        - Gộp lệnh vào 1 .cmd tạm (tự xóa sau khi chạy vì có mật khẩu Windows)
        - Mở cmd.exe 'Run as Administrator' để thực thi (UAC)
        """
        lines = self._task_creation_lines()
        if not lines:
            return
        self._run_elevated_batch("create_tasks_", lines, "Đang tạo task",
                                 "Cửa sổ Administrator đã mở để tạo task.")

    def _delete_tasks_elevated(self):
        """Xoá 3 task tương ứng DB hiện tại (nâng quyền Admin)."""
        if not self.current_db:
            self.show_warning("Chưa chọn CSDL", "Chọn CSDL trước.")
            return
        names = self._task_names()
        if not self.ask_ok_cancel("Xóa task",
                                  "Xóa 3 tác vụ sao lưu tự động (FULL/DIFF/LOG) của CSDL "
                                  f"[{self.current_db}] khỏi Task Scheduler?"):
            return
        lines = [escape_for_cmd(subprocess.list2cmdline(["schtasks", "/Delete", "/TN", name, "/F"]),
                                batch_file=True)
                 for name in (names["FULL"], names["DIFF"], names["LOG"])]
        ps1_path = self.ent_ps1.get().strip() or DEFAULT_PS1_PATH
        target = self._credential_target(ps1_path)
        lines.append(escape_for_cmd(f'if exist "{target}" del /F /Q "{target}"', batch_file=True))
        self._run_elevated_batch("delete_tasks_", lines, "Đang xoá task",
                                 "Cửa sổ Administrator đã mở để xoá task.")

    def _show_commands(self):
        """Hiển thị các lệnh tạo task để copy (tự chạy trong Command Prompt Admin)."""
        lines = self._task_creation_lines()
        if not lines:
            return
        self._log("=== Lệnh tạo task (copy & chạy trong Command Prompt - Run as Administrator) ===", clear=True)
        for line in lines:
            # Dòng đã được thoát cho tệp .cmd; gõ trực tiếp vào cmd thì "%%" phải là "%"
            self._log(line.replace("%%", "%"))
        self.show_info("Lệnh đã sẵn sàng",
                       "Các lệnh đã hiển thị trong ô trạng thái phía dưới.\n"
                       "Hãy mở Command Prompt (cmd) 'Run as Administrator' và copy chạy.\n\n"
                       "Lưu ý: lệnh có chứa mật khẩu Windows, không gửi cho người khác.")
