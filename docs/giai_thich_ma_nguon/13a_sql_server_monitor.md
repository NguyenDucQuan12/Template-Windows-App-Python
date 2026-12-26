# Giám sát SQL Server (thu thập số liệu)

Tệp `sql_server_monitor.py` là tầng "thu thập số liệu" của mục Giám sát: nó gửi các truy vấn chỉ đọc tới SQL Server
(các DMV như `sys.dm_server_services`, `sys.dm_os_*`, `sys.dm_exec_*`, các bảng `msdb.dbo.sysjob*`, `msdb.dbo.backupset`,
thủ tục `sp_readerrorlog`...), rồi đổi kết quả thành các `dataclass` thuần Python để giao diện chỉ việc hiển thị.
Không có widget nào ở đây, nên toàn bộ có thể kiểm thử mà không cần mở cửa sổ. Kết nối quản trị đến từ
`src/services/sql_server_session.py` (lớp `SqlServerSession`).

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/sql_server_monitor.py`](../../src/services/sql_server_monitor.py) | 1807 | Truy vấn DMV/msdb, đánh giá sức khỏe và việc sao lưu tự động, trả dataclass cho giao diện |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/services/sql_server_monitor.py`

**Vai trò.** Gom mọi truy vấn "chỉ đọc" phục vụ trang Giám sát: tình trạng SQL Server Agent, job sao lưu, lịch sử job,
độ bao phủ sao lưu theo từng CSDL, nhật ký lỗi, sức khỏe CSDL, các yêu cầu đang chạy. Được gọi bởi
`src/gui/backup_page/monitor_frame.py` (toàn bộ trang Giám sát), `src/gui/backup_page/dashboard_frame.py`
(`load_dashboard_data`), `src/gui/backup_page/schedule_frame.py` (`format_moment`, `load_server_overview`) và
`src/services/sql_agent_jobs.py` (`AgentJob`, `describe_schedule`, `load_agent_jobs`). Tệp dựa vào
`SqlServerSession.query(...)` và `quote_literal(...)` của `src/services/sql_server_session.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, ngưỡng, hằng mức nghiêm trọng | 1–60 | Quy ước chung và các ngưỡng cảnh báo |
| `worst_severity()` | 62–68 | Chọn mức nghiêm trọng cao nhất |
| `format_*`, `agent_datetime`, `agent_duration`, `describe_schedule()` | 75–208 | Đổi số liệu của msdb thành chữ tiếng Việt |
| `mask_secrets()`, `_short()`, `_try_query()` | 211–247 | Che mật khẩu, rút gọn chuỗi, chạy truy vấn có dung thứ lỗi |
| `ServerOverview`, `load_server_overview()`, `_resolve_agent_status()` | 254–377 | Phiên bản, dịch vụ, tình trạng SQL Server Agent |
| `AgentJob`, `detect_backup_command()`, `load_agent_jobs()`, `_classify_job()` | 384–671 | Đọc job Agent và nhận diện job sao lưu |
| `JobRun`, `load_job_history()` | 678–734 | Lịch sử chạy job (`msdb.dbo.sysjobhistory`) |
| `BackupPattern`, `DatabaseBackupStatus`, `BackupOverview`, `load_backup_overview()`, `assess_backup_status()` | 741–1116 | Độ bao phủ sao lưu theo từng CSDL |
| `WindowsTask`, `load_windows_backup_tasks()` | 1123–1261 | Tác vụ Task Scheduler (qua PowerShell) |
| `read_error_log()`, `list_error_logs()`, `load_failed_backups()` | 1268–1427 | Nhật ký lỗi SQL Server/Agent và bản sao lưu thất bại |
| `DatabaseHealth`, `load_database_health()`, `assess_database_health()` | 1434–1639 | Sức khỏe CSDL, tệp log, ổ đĩa, CHECKDB |
| `ActiveRequest`, `load_active_requests()` | 1646–1700 | Các yêu cầu đang chạy, chặn nhau, tiến độ BACKUP |
| `load_dashboard_data()` | 1707–1807 | Số liệu thật cho trang Dashboard |

### Dòng 1–36 — Docstring đầu tệp, import, logger

```python
# ◄ Docstring của module: nêu mục đích, ba nguồn trả lời câu hỏi "có tự sao lưu không" và cái bẫy kiểu dữ liệu của pyodbc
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
from __future__ import annotations                  # ◄ hoãn việc đánh giá chú thích kiểu: cho phép viết kiểu tham chiếu tới lớp chưa định nghĩa

import base64                                       # ◄ giải mã chuỗi Base64 (dùng khi đọc lệnh PowerShell đã mã hóa của Task Scheduler)
import datetime as dt                               # ◄ ngày giờ, đặt bí danh `dt` cho gọn
import json                                         # ◄ đọc kết quả JSON do PowerShell trả về
import logging                                      # ◄ ghi nhật ký kỹ thuật
import re                                           # ◄ biểu thức chính quy để nhận dạng lệnh BACKUP và che mật khẩu
import subprocess                                   # ◄ chạy PowerShell để liệt kê tác vụ của Windows Task Scheduler
from dataclasses import dataclass, field            # ◄ dataclass: lớp dữ liệu tự sinh __init__; field(default_factory=...) cho giá trị mặc định là danh sách/đối tượng
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple    # ◄ các kiểu dùng trong chú thích

from services.sql_server_session import SqlServerSession, quote_literal    # ◄ phiên kết nối quản trị và hàm đặt chuỗi vào dấu nháy đơn an toàn

logger = logging.getLogger(__name__)                # ◄ logger riêng của module, tên là "services.sql_server_monitor"
```

**Vì sao viết như vậy.** Lỗi `ODBC SQL type -16/-155 is not yet supported` là lỗi thật của pyodbc khi gặp cột
`sql_variant` (-16), `datetimeoffset` (-155) hay `uniqueidentifier`. Vì thế mọi truy vấn bên dưới đều `CAST(...)` các
cột đó trước khi trả về. Khi thêm truy vấn mới hãy nhớ quy tắc này.

### Dòng 38–68 — Ngưỡng đánh giá, mức nghiêm trọng, `worst_severity()`

```python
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

# ◄ bốn mức nghiêm trọng, dùng làm chuỗi để giao diện chọn màu
SEVERITY_OK = "ok"
SEVERITY_INFO = "info"
SEVERITY_WARNING = "warning"
SEVERITY_CRITICAL = "critical"
# ◄ thứ hạng số của từng mức để so sánh "mức nào nặng hơn"
_SEVERITY_ORDER = {SEVERITY_OK: 0, SEVERITY_INFO: 1, SEVERITY_WARNING: 2, SEVERITY_CRITICAL: 3}

ENGINE_EDITION_EXPRESS = 4          # ◄ mã `SERVERPROPERTY('EngineEdition')` của bản Express (không có SQL Server Agent)
ENGINE_EDITION_AZURE_SQL_DATABASE = 5    # ◄ mã EngineEdition của Azure SQL Database (cũng không có Agent)

# ◄ cờ Windows CREATE_NO_WINDOW để tiến trình con không bật cửa sổ đen; `getattr` phòng khi chạy trên hệ không có hằng này
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def worst_severity(levels: Iterable[str]) -> str:
    """Mức nghiêm trọng cao nhất trong danh sách."""
    result = SEVERITY_OK                            # ◄ bắt đầu từ mức nhẹ nhất
    for level in levels:
        if _SEVERITY_ORDER.get(level, 0) > _SEVERITY_ORDER[result]:    # ◄ mức lạ (không có trong bảng) tính như "ok"
            result = level                          # ◄ giữ lại mức nặng hơn
    return result
```

**Vì sao viết như vậy.** Các ngưỡng gom lên đầu tệp để người quản trị đổi chính sách ở một chỗ. `worst_severity`
cho phép một thẻ tổng hợp (ví dụ "Sức khỏe CSDL") lấy màu của mục tệ nhất bên trong.

### Dòng 71–123 — Hàm định dạng ngày giờ, khoảng thời gian, dung lượng

```python
# ---------------------------------------------------------------------------
# Định dạng
# ---------------------------------------------------------------------------

def format_moment(value: Any) -> str:
    """Ngày giờ dạng 2026-12-04 21:30:05 (rỗng nếu không có)."""
    return value.strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, dt.datetime) else ""    # ◄ chỉ định dạng khi đúng là datetime; None/chuỗi -> rỗng


def format_age(moment: Optional[dt.datetime], now: Optional[dt.datetime] = None) -> str:
    """Khoảng thời gian đã trôi qua kể từ `moment`, ví dụ "3 ngày 4 giờ", "15 phút"."""
    if not isinstance(moment, dt.datetime):
        return ""
    # ◄ `now` cho phép kiểm thử truyền giờ giả; max(0, ...) chặn số âm khi đồng hồ máy chủ SQL lệch về phía tương lai
    seconds = max(0, int(((now or dt.datetime.now()) - moment).total_seconds()))
    return format_span(seconds)


def format_span(seconds: float) -> str:
    """Số giây -> "2 ngày 3 giờ" / "4 giờ 10 phút" / "15 phút" / "40 giây"."""
    seconds = max(0, int(seconds))
    days, rest = divmod(seconds, 86400)             # ◄ 86400 giây = 1 ngày; divmod trả (thương, số dư)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:                                        # ◄ chỉ hiện hai đơn vị lớn nhất để dễ đọc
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
    if seconds < 90 * 60:                           # ◄ dưới 90 phút: nói bằng phút
        return f"~{max(1, round(seconds / 60))} phút/lần"
    if seconds < 36 * 3600:                         # ◄ dưới 36 giờ: nói bằng giờ
        return f"~{round(seconds / 3600)} giờ/lần"
    return f"~{round(seconds / 86400)} ngày/lần"    # ◄ còn lại: nói bằng ngày


def format_size(byte_count: Optional[float]) -> str:
    """Dung lượng dạng dễ đọc (KB/MB/GB/TB)."""
    if byte_count is None:
        return ""
    value = float(byte_count)
    for unit in ("B", "KB", "MB", "GB"):
        if abs(value) < 1024.0:                     # ◄ dừng ở đơn vị đầu tiên mà giá trị còn dưới 1024
            return f"{value:,.0f} {unit}" if unit in ("B", "KB") else f"{value:,.1f} {unit}"    # ◄ B/KB làm tròn nguyên, MB/GB lấy một số lẻ
        value /= 1024.0
    return f"{value:,.2f} TB"                       # ◄ quá 1024 GB thì là TB
```

**Vì sao viết như vậy.** `format_age` so sánh với `dt.datetime.now()` (giờ máy chạy phần mềm) trong khi `moment` đến từ
SQL Server (giờ máy chủ SQL). Nếu hai máy khác múi giờ, "tuổi" sẽ lệch; xem phần Nghi vấn lỗi.

### Dòng 126–156 — Đổi số nguyên của msdb thành ngày giờ và thời lượng

```python
def agent_datetime(date_number: Any, time_number: Any) -> Optional[dt.datetime]:
    """
    Đổi cặp số nguyên của msdb (ngày YYYYMMDD, giờ HHMMSS) thành datetime.
    Trả None nếu ngày bằng 0 (chưa từng chạy / không có lịch).
    """
    try:
        date_number = int(date_number or 0)         # ◄ msdb lưu ngày dạng số, ví dụ 20261204; None -> 0
        time_number = int(time_number or 0)         # ◄ giờ dạng số, ví dụ 213005 = 21:30:05
        if date_number <= 0:
            return None                             # ◄ 0 nghĩa là "chưa chạy" hoặc "không có lịch kế tiếp"
        # ◄ tách số bằng phép chia nguyên và chia lấy dư: 20261204 -> năm 2026, tháng 12, ngày 04
        return dt.datetime(date_number // 10000, date_number // 100 % 100, date_number % 100,
                           time_number // 10000, time_number // 100 % 100, time_number % 100)
    except (TypeError, ValueError):                 # ◄ số vô lý (tháng 13...) làm datetime() ném ValueError -> coi như không có
        return None


def agent_duration(duration_number: Any) -> str:
    """Thời lượng kiểu msdb (số nguyên HHMMSS, giờ có thể vượt 99) -> "H:MM:SS"."""
    try:
        value = int(duration_number or 0)
    except (TypeError, ValueError):
        return ""
    return f"{value // 10000}:{value // 100 % 100:02d}:{value % 100:02d}"    # ◄ giờ không đệm số 0, phút và giây luôn 2 chữ số


def _clock(time_number: Any) -> str:
    try:
        value = int(time_number or 0)
    except (TypeError, ValueError):
        value = 0
    return f"{value // 10000:02d}:{value // 100 % 100:02d}"    # ◄ "HH:MM" từ số HHMMSS (bỏ giây)
```

**Vì sao viết như vậy.** SQL Server Agent lưu ngày/giờ trong `msdb.dbo.sysjobhistory`, `sysjobschedules`,
`sysjobservers` dưới dạng số nguyên (không phải kiểu `datetime`), nên cần các hàm đổi ngược này.

### Dòng 159–208 — `describe_schedule()`: diễn giải lịch của Agent

```python
# ◄ bit của cột freq_interval khi freq_type = 8 (hằng tuần): 1=Chủ nhật, 2=Thứ 2, 4=Thứ 3 ... 64=Thứ 7
_WEEKDAY_BITS = ((2, "Thứ 2"), (4, "Thứ 3"), (8, "Thứ 4"), (16, "Thứ 5"), (32, "Thứ 6"),
                 (64, "Thứ 7"), (1, "Chủ nhật"))
# ◄ freq_relative_interval (lịch "hằng tháng theo thứ tự tuần"): 1=đầu tiên, 2=thứ hai, 4=thứ ba, 8=thứ tư, 16=cuối cùng
_RELATIVE_NAMES = {1: "đầu tiên", 2: "thứ hai", 4: "thứ ba", 8: "thứ tư", 16: "cuối cùng"}
# ◄ freq_interval khi freq_type = 32: 1..7 là một thứ trong tuần, 8 = ngày, 9 = ngày làm việc, 10 = ngày cuối tuần
_RELATIVE_DAYS = {1: "Chủ nhật", 2: "Thứ 2", 3: "Thứ 3", 4: "Thứ 4", 5: "Thứ 5", 6: "Thứ 6",
                  7: "Thứ 7", 8: "ngày", 9: "ngày làm việc", 10: "ngày cuối tuần"}


def describe_schedule(freq_type: Any, freq_interval: Any = 0, freq_subday_type: Any = 1,
                      freq_subday_interval: Any = 0, freq_relative_interval: Any = 0,
                      freq_recurrence_factor: Any = 0, active_start_time: Any = 0) -> str:
    """
    Diễn giải lịch của SQL Server Agent (các cột freq_* của msdb.dbo.sysschedules) thành tiếng Việt,
    ví dụ "Hằng ngày lúc 01:00", "Hằng tuần vào Thứ 2, Thứ 5, mỗi 15 phút từ 08:00".
    """
    def number(value: Any) -> int:                  # ◄ hàm lồng: đổi giá trị bất kỳ thành int, lỗi/None -> 0
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    freq_type, interval = number(freq_type), number(freq_interval)
    factor = number(freq_recurrence_factor)         # ◄ "mỗi N tuần/tháng"
    if freq_type == 64:                             # ◄ freq_type: 1 một lần, 4 ngày, 8 tuần, 16 tháng, 32 tháng tương đối, 64 khi Agent khởi động, 128 khi CPU rảnh
        return "Khi SQL Server Agent khởi động"
    if freq_type == 128:
        return "Khi máy chủ rảnh (CPU nhàn rỗi)"
    if freq_type == 1:
        day_part = "Một lần"
    elif freq_type == 4:
        day_part = "Hằng ngày" if interval <= 1 else f"Mỗi {interval} ngày"
    elif freq_type == 8:
        days = [name for bit, name in _WEEKDAY_BITS if interval & bit]    # ◄ `&` kiểm tra bit: các thứ được chọn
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
    start = _clock(active_start_time)               # ◄ giờ bắt đầu "HH:MM"
    units = {2: "giây", 4: "phút", 8: "giờ"}        # ◄ freq_subday_type: 1 = một lần/ngày, 2 = giây, 4 = phút, 8 = giờ
    if subday_type in units and subday_interval > 0:
        return f"{day_part}, mỗi {subday_interval} {units[subday_type]} từ {start}"
    return f"{day_part} lúc {start}"
```

**Vì sao viết như vậy.** Các tham số có thứ tự đúng bằng thứ tự cột trong `_JOB_SCHEDULES_SQL` (xem phía dưới) để gọi
`describe_schedule(*row[3:10])`. Bảng `msdb.dbo.sysschedules` mã hóa lịch bằng các cột `freq_*` rất khó đọc; hàm này là
"phiên dịch" sang câu thường.

### Dòng 211–247 — Che mật khẩu, rút gọn chuỗi, `_try_query()`

```python
# ◄ bắt tham số mật khẩu kiểu dòng lệnh (-SqlPass xxx, -Password "xxx", /RP xxx, /P xxx); nhóm 1 là tên tham số, nhóm 2 là giá trị
_SECRET_ARGUMENT = re.compile(
    r"(?i)((?:-SqlPass|-Password|-Passwd|-Pass|-Pwd|/RP|/P)\s+)(\"[^\"]*\"|'[^']*'|\S+)")
_SQLCMD_PASSWORD = re.compile(r"(\s-P\s+)(\"[^\"]*\"|'[^']*'|\S+)")    # ◄ `sqlcmd -P xxx` (phân biệt hoa/thường vì -p thường là tham số khác)
_SQL_PASSWORD = re.compile(r"(?i)(PASSWORD\s*=\s*)N?'(?:[^']|'')*'")    # ◄ `PASSWORD = 'xxx'` trong câu T-SQL (CREATE LOGIN, BACKUP ... MEDIAPASSWORD...)


def mask_secrets(text: Any) -> str:
    """
    Che mật khẩu trong dòng lệnh / câu SQL trước khi hiển thị hoặc ghi ra tệp
    (ví dụ -SqlPass xxx, sqlcmd -P xxx, /RP xxx, PASSWORD = 'xxx').
    """
    value = "" if text is None else str(text)
    value = _SECRET_ARGUMENT.sub(r"\1***", value)   # ◄ giữ tên tham số (nhóm 1), thay giá trị bằng ***
    value = _SQLCMD_PASSWORD.sub(r"\1***", value)
    return _SQL_PASSWORD.sub(r"\1'***'", value)


def _short(text: Any, limit: int = 200) -> str:
    value = " ".join(str(text or "").split())       # ◄ gộp mọi khoảng trắng/xuống dòng thành một dấu cách
    return value if len(value) <= limit else value[:limit - 3] + "..."    # ◄ cắt và thêm "..." nếu quá dài


def _try_query(sql: SqlServerSession, statement: str, params: Sequence[Any] = (), *,
               notes: Optional[List[str]] = None, label: str = "",
               query_timeout: int = 60, database: str = "master") -> Optional[List[Tuple[Any, ...]]]:
    """
    Chạy một truy vấn tùy chọn. Lỗi (thiếu quyền, phiên bản SQL Server không có đối tượng đó...) được
    ghi vào `notes` và hàm trả về None để nơi gọi bỏ qua phần này.
    """
    try:
        # ◄ đổi mỗi pyodbc.Row thành tuple thường để dùng được sau khi kết nối đóng
        return [tuple(row) for row in sql.query(statement, params, database=database,
                                                query_timeout=query_timeout)]
    except Exception as error:  # pylint: disable=broad-except    # ◄ cố ý bắt mọi lỗi: một mục không đọc được không được làm hỏng cả trang
        logger.info("Không đọc được %s: %s", label or "dữ liệu giám sát", _short(error, 300))
        if notes is not None and label:             # ◄ chỉ ghi chú cho người dùng khi có nhãn; truy vấn "tùy chọn" im lặng
            notes.append(f"Không đọc được {label}: {_short(error, 160)}")
        return None                                 # ◄ None khác với [] : None = lỗi, [] = đọc được nhưng không có dòng
```

**Vì sao viết như vậy.** `_try_query` là nền của nguyên tắc "chịu được thiếu quyền" nêu trong docstring. Mỗi lần gọi
`sql.query` mở một kết nối mới rồi đóng (xem `SqlServerSession.connect` ở `src/services/sql_server_session.py`),
nên một trang giám sát đầy đủ có thể mở hàng chục kết nối nối tiếp.

### Dòng 250–295 — Các dataclass tổng quan máy chủ

```python
# ---------------------------------------------------------------------------
# Tổng quan máy chủ và SQL Server Agent
# ---------------------------------------------------------------------------

@dataclass                                          # ◄ decorator tự sinh __init__, __repr__, __eq__ cho lớp dữ liệu
class ServiceInfo:
    """Một dịch vụ của SQL Server (theo sys.dm_server_services)."""
    name: str                                       # ◄ tên dịch vụ, ví dụ "SQL Server (MSSQLSERVER)"
    startup: str                                    # ◄ kiểu khởi động (Automatic/Manual/Disabled)
    status: str                                     # ◄ trạng thái (Running/Stopped)
    account: str                                    # ◄ tài khoản Windows chạy dịch vụ
    started: Optional[dt.datetime] = None           # ◄ lần khởi động gần nhất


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
    services: List[ServiceInfo] = field(default_factory=list)    # ◄ default_factory: mỗi đối tượng có danh sách riêng, không dùng chung một list
    agent: AgentStatus = field(default_factory=lambda: AgentStatus(True, None))    # ◄ mặc định "có Agent nhưng chưa biết đang chạy hay không"
    notes: List[str] = field(default_factory=list)  # ◄ các ghi chú "không đọc được ..." để giao diện hiện cho người dùng

    @property                                       # ◄ thuộc tính tính toán: gọi như `overview.title`, không cần ngoặc
    def title(self) -> str:
        """Một dòng nhận diện máy chủ."""
        level = f" {self.product_level}" if self.product_level else ""
        return f"{self.server_name} - SQL Server {self.version}{level} ({self.edition})"
```

### Dòng 298–335 — Hai truy vấn và `load_server_overview()`

```python
# ◄ SERVERPROPERTY trả sql_variant nên phải CAST; SUSER_SNAME() = tên đăng nhập hiện tại; IS_SRVROLEMEMBER('sysadmin') cho biết có phải quản trị viên toàn máy chủ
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

# ◄ sys.dm_server_services: DMV liệt kê các dịch vụ Windows của SQL Server (Database Engine, Agent...) cùng trạng thái và tài khoản chạy; cần quyền VIEW SERVER STATE
_SERVICES_SQL = """
SELECT servicename, startup_type_desc, status_desc, service_account,
       CAST(last_startup_time AS datetime2(0))
FROM sys.dm_server_services;
"""


def load_server_overview(sql: SqlServerSession) -> ServerOverview:
    """Phiên bản, thời điểm khởi động, tài khoản đang kết nối, các dịch vụ và tình trạng Agent."""
    overview = ServerOverview()
    row = sql.query(_SERVER_PROPERTIES_SQL)[0]      # ◄ truy vấn bắt buộc: lỗi ở đây được ném lên cho nơi gọi (khác với truy vấn tùy chọn)
    # ◄ giải nén một dòng kết quả vào thuộc tính của `overview`, trừ hai giá trị cần ép kiểu
    (overview.server_name, overview.machine_name, overview.edition, overview.version,
     overview.product_level, engine_edition, overview.login, is_sysadmin) = row
    overview.engine_edition = int(engine_edition or 0)
    overview.is_sysadmin = bool(is_sysadmin)

    # ◄ sys.dm_os_sys_info.sqlserver_start_time: thời điểm tiến trình SQL Server khởi động (để tính "đã chạy được bao lâu")
    started = _try_query(sql, "SELECT sqlserver_start_time FROM sys.dm_os_sys_info;",
                         notes=overview.notes, label="thời điểm khởi động máy chủ")
    if started:
        overview.start_time = started[0][0]

    services = _try_query(sql, _SERVICES_SQL, notes=overview.notes, label="danh sách dịch vụ")
    for name, startup, status, account, started_at in services or []:    # ◄ `services or []`: None (lỗi) -> vòng lặp rỗng
        overview.services.append(ServiceInfo(str(name or ""), str(startup or ""), str(status or ""),
                                             str(account or ""), started_at))
    overview.agent = _resolve_agent_status(sql, overview, services is not None)    # ◄ tham số thứ ba: đã đọc được danh sách dịch vụ hay chưa
    return overview
```

### Dòng 338–377 — `_resolve_agent_status()`: SQL Server Agent có chạy không

```python
def _resolve_agent_status(sql: SqlServerSession, overview: ServerOverview,
                          services_known: bool) -> AgentStatus:
    if overview.engine_edition == ENGINE_EDITION_EXPRESS:    # ◄ Express: chắc chắn không có Agent, khỏi hỏi thêm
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

    for service in overview.services:               # ◄ cách chính xác nhất: tìm dịch vụ có tên bắt đầu bằng "SQL Server Agent"
        if service.name.lower().startswith("sql server agent"):
            running = service.status.lower() == "running"
            if running:
                summary = f"ĐANG CHẠY (khởi động: {service.startup}; tài khoản: {service.account})"
                severity = SEVERITY_OK
            else:
                summary = (f"ĐANG DỪNG (trạng thái: {service.status}; khởi động: {service.startup}) - "
                           "mọi job của Agent, kể cả job sao lưu, sẽ KHÔNG chạy cho tới khi dịch vụ "
                           "được bật lại.")
                severity = SEVERITY_CRITICAL        # ◄ Agent dừng = sao lưu theo job ngừng: mức nghiêm trọng nhất
            return AgentStatus(True, running, service.startup, service.account, summary, severity)

    # Không đọc được sys.dm_server_services (thiếu quyền VIEW SERVER STATE): suy đoán từ cấu hình
    # "Agent XPs" - SQL Server tự bật tùy chọn này khi Agent khởi động và tắt khi Agent dừng.
    # ◄ sys.configurations: bảng tùy chọn cấu hình; value_in_use là giá trị đang áp dụng (cột sql_variant nên phải CAST)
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
```

**Vì sao viết như vậy.** Hàm đi ba bước theo độ tin cậy giảm dần: (1) loại theo edition, (2) đọc dịch vụ thật từ
`sys.dm_server_services`, (3) suy từ `Agent XPs`. Nếu cả ba đều không có thì báo "không xác định" ở mức cảnh báo,
không báo sai là "đang chạy".

**Tóm tắt luồng chạy (phần tổng quan)**
- `load_server_overview` chạy truy vấn bắt buộc `SERVERPROPERTIES`, rồi hai truy vấn tùy chọn (giờ khởi động, dịch vụ).
- `_resolve_agent_status` quyết định `AgentStatus` theo edition, dịch vụ, hoặc `Agent XPs`.
- Mọi lỗi của truy vấn tùy chọn đi vào `overview.notes`, giao diện hiện thành dòng ghi chú.

### Dòng 380–424 — Dataclass `JobStep`, `JobSchedule`, `AgentJob` (các trường)

```python
# ---------------------------------------------------------------------------
# Job của SQL Server Agent
# ---------------------------------------------------------------------------

@dataclass
class JobStep:
    """Một bước của job."""
    step_id: int                                    # ◄ số thứ tự bước trong job (msdb.dbo.sysjobsteps.step_id)
    name: str
    subsystem: str                                  # ◄ loại bước: TSQL, CmdExec, PowerShell...
    database: str                                   # ◄ CSDL ngữ cảnh mà bước chạy trong đó
    command: str            # Đã che mật khẩu


@dataclass
class JobSchedule:
    """Một lịch gắn với job."""
    name: str
    enabled: bool
    description: str                                # ◄ câu tiếng Việt do `describe_schedule` sinh ra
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
```

**Vì sao viết như vậy.** `is_backup`, `backup_kind`, `targets`, `targets_known` là phần "suy luận" do `_classify_job` điền;
các trường còn lại là dữ liệu thô lấy từ msdb. Lệnh của mỗi bước luôn được `mask_secrets` che mật khẩu trước khi lưu.

### Dòng 426–468 — Thuộc tính và `covers()` của `AgentJob`

```python
    @property
    def scheduled(self) -> bool:
        """Job đang bật và có ít nhất một lịch đang bật."""
        return self.enabled and any(schedule.enabled for schedule in self.schedules)    # ◄ job bật mà không lịch nào bật thì sẽ không tự chạy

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
            return None                             # ◄ "không biết" khác "không": giao diện hiển thị là chưa rõ chứ không báo thiếu
        lowered = database.lower()
        system = lowered in ("master", "model", "msdb")    # ◄ ba CSDL hệ thống có thể sao lưu; tempdb không sao lưu được
        for target in self.targets:
            key = target.lower()
            if key in ("*", "all_databases"):
                return True
            if key == "user_databases" and not system:    # ◄ từ khóa USER_DATABASES của Ola Hallengren: mọi CSDL người dùng
                return True
            if key == "system_databases" and system:
                return True
            if key == lowered:                      # ◄ nêu đích danh tên CSDL
                return True
        return False
```

**Vì sao viết như vậy.** `covers()` là chỗ nối giữa "job" và "độ bao phủ sao lưu của từng CSDL" (xem phần
`load_backup_coverage` về sau): CSDL nào có ít nhất một job sao lưu bật + có lịch + bao phủ nó thì được coi là
"có sao lưu tự động bằng Agent".

### Dòng 471–480 — Bảng kết quả job và các biểu thức nhận diện lệnh sao lưu

```python
# ◄ run_status của msdb.dbo.sysjobhistory / last_run_outcome của sysjobservers
JOB_OUTCOMES = {0: "Thất bại", 1: "Thành công", 2: "Thử lại", 3: "Đã hủy", 4: "Đang chạy",
                5: "Chưa rõ"}

# ◄ `BACKUP DATABASE|LOG <tên>`: tên có thể là [ngoặc vuông], "nháy kép", @biến hoặc chữ trơn
_BACKUP_STATEMENT = re.compile(
    r"(?i)\bBACKUP\s+(?:DATABASE|LOG)\s+(\[[^\]]+\]|\"[^\"]+\"|@\w+|[\w$#]+)")
_OLA_DATABASES = re.compile(r"(?i)@Databases\s*=\s*N?'([^']*)'")    # ◄ tham số @Databases của thủ tục DatabaseBackup (bộ script Ola Hallengren)
_SP_BACKUP_DATABASES = re.compile(r"(?i)@databaseName\s*=\s*N?'([^']*)'")    # ◄ tham số của sp_BackupDatabases (tên thủ tục thường gặp trong các bộ script sao lưu tự viết)
_USP_BACKUP_DATABASE = re.compile(r"(?i)@Database\s*=\s*N?'((?:[^']|'')+)'")    # ◄ tham số @Database của thủ tục usp_BackupDatabase do phần mềm này tạo; '' là nháy đơn được thoát
_POWERSHELL_BACKUP = re.compile(r"(?i)\b(Backup-SqlDatabase|Backup-DbaDatabase)\b")    # ◄ cmdlet sao lưu của module SqlServer và dbatools
_POWERSHELL_DATABASE = re.compile(r"(?i)-Database\s+(\"[^\"]+\"|'[^']+'|[\w$#\[\]]+)")    # ◄ đối số -Database của cmdlet PowerShell
```

### Dòng 483–509 — `detect_backup_command()`: Ola Hallengren, `sp_BackupDatabases`, `usp_BackupDatabase`

```python
def detect_backup_command(command: str, subsystem: str = "") -> Tuple[bool, str, List[str], bool]:
    """
    Xét nội dung một bước job có phải lệnh sao lưu không.
    Trả về (là sao lưu?, loại, danh sách CSDL đích, xác định được đích?).
    Danh sách đích có thể chứa "*" (mọi CSDL), USER_DATABASES, SYSTEM_DATABASES (quy ước của
    bộ script Ola Hallengren).
    """
    text = command or ""
    if re.search(r"(?i)\bDatabaseBackup\b", text):  # ◄ bộ script Ola Hallengren: EXECUTE dbo.DatabaseBackup @Databases = 'USER_DATABASES', ...
        match = _OLA_DATABASES.search(text)
        if match:
            targets = [item.strip() for item in match.group(1).split(",") if item.strip()]    # ◄ @Databases có thể là danh sách phân cách bằng dấu phẩy
            return True, "Ola Hallengren DatabaseBackup", targets, True
        return True, "Ola Hallengren DatabaseBackup", [], False    # ◄ là lệnh sao lưu nhưng không đọc được đích

    if re.search(r"(?i)\bsp_BackupDatabases\b", text):
        match = _SP_BACKUP_DATABASES.search(text)
        if match and match.group(1).strip():
            return True, "sp_BackupDatabases", [match.group(1).strip()], True
        return True, "sp_BackupDatabases", ["*"], True    # ◄ không nêu @databaseName: thủ tục này sao lưu mọi CSDL

    if re.search(r"(?i)\busp_BackupDatabase\b", text):
        # Thủ tục do services/sql_agent_jobs.py tạo: EXEC ... @Database = N'Ten', ...
        match = _USP_BACKUP_DATABASE.search(text)
        if match:
            return True, "usp_BackupDatabase", [match.group(1).replace("''", "'")], True    # ◄ trả '' về thành ' (tên CSDL có dấu nháy đơn)
        return True, "usp_BackupDatabase", [], False
```

**Vì sao viết như vậy.** Hàm thử lần lượt các "dạng" lệnh sao lưu phổ biến, dạng nhận dạng chắc chắn nhất đặt trước.
Giá trị trả về là bộ bốn: `(là_sao_lưu, loại, đích, biết_đích)`. Khi chưa biết đích thì `biết_đích=False` để giao
diện nói "không xác định" thay vì báo sai CSDL nào đó thiếu sao lưu.

### Dòng 511–534 — `detect_backup_command()`: T-SQL thuần, PowerShell, sqlmaint, script ngoài

```python
    statements = _BACKUP_STATEMENT.findall(text)    # ◄ mọi chỗ có "BACKUP DATABASE x" hoặc "BACKUP LOG x" trong lệnh
    if statements:
        targets: List[str] = []
        known = True
        for name in statements:
            if name.startswith("@"):
                known = False       # BACKUP DATABASE @ten: CSDL do biến quyết định lúc chạy
                continue
            cleaned = name.strip("[]\"")            # ◄ bỏ ngoặc vuông/nháy kép quanh tên
            if cleaned.lower() not in (item.lower() for item in targets):    # ◄ chống trùng không phân biệt hoa thường
                targets.append(cleaned)
        return True, "Lệnh T-SQL BACKUP", targets, known and bool(targets)

    if _POWERSHELL_BACKUP.search(text):
        targets = [item.strip("\"'[]") for item in _POWERSHELL_DATABASE.findall(text)]
        return True, "PowerShell (Backup-SqlDatabase)", targets, bool(targets)

    if re.search(r"(?i)\bsqlmaint\b.*-BkUp", text, re.S):    # ◄ tiện ích sqlmaint cũ (kế hoạch bảo trì SQL 2000); re.S cho phép `.` khớp cả xuống dòng
        return True, "Kế hoạch bảo trì kiểu cũ (sqlmaint)", [], False

    # ◄ cuối cùng: bước CmdExec/PowerShell gọi sqlcmd hoặc tệp .ps1/.bat/.cmd mà trong lệnh có chữ "backup" -> đoán là script sao lưu
    if (subsystem or "").upper() in ("CMDEXEC", "POWERSHELL") and re.search(r"(?i)backup", text) \
            and re.search(r"(?i)sqlcmd|\.ps1|\.bat|\.cmd", text):
        return True, "Script ngoài (tên lệnh có chữ 'backup')", [], False
    return False, "", [], True                      # ◄ không phải sao lưu
```

**Lưu ý.** Phép phát hiện bằng biểu thức chính quy là heuristic: lệnh có chữ `BACKUP DATABASE` nằm trong chuỗi
chú thích hay câu `PRINT` cũng bị tính là sao lưu. Đây là thiên về "báo thừa" hơn là "báo thiếu".

### Dòng 537–574 — Sáu truy vấn đọc job từ msdb

```python
# ◄ msdb.dbo.sysjobs: mỗi dòng một job (tên, bật/tắt, mô tả, chủ sở hữu). syscategories cho tên danh mục job. job_id là uniqueidentifier nên CAST ra nvarchar(36)
_JOBS_SQL = """
SELECT CAST(j.job_id AS nvarchar(36)), j.name, j.enabled, j.description,
       SUSER_SNAME(j.owner_sid), c.name
FROM msdb.dbo.sysjobs AS j
LEFT JOIN msdb.dbo.syscategories AS c ON c.category_id = j.category_id
ORDER BY j.name;
"""
# ◄ msdb.dbo.sysjobsteps: các bước của mọi job; cột `command` chứa mã mà bước sẽ chạy -> nguyên liệu để nhận ra BACKUP
_JOB_STEPS_SQL = """
SELECT CAST(job_id AS nvarchar(36)), step_id, step_name, subsystem, database_name, command
FROM msdb.dbo.sysjobsteps
ORDER BY job_id, step_id;
"""
# ◄ sysjobschedules nối job với lịch; sysschedules giữ các cột freq_* mô tả lịch; next_run_date/time là lần chạy kế tiếp (số nguyên)
_JOB_SCHEDULES_SQL = """
SELECT CAST(js.job_id AS nvarchar(36)), s.name, s.enabled, s.freq_type, s.freq_interval,
       s.freq_subday_type, s.freq_subday_interval, s.freq_relative_interval,
       s.freq_recurrence_factor, s.active_start_time, js.next_run_date, js.next_run_time
FROM msdb.dbo.sysjobschedules AS js
JOIN msdb.dbo.sysschedules AS s ON s.schedule_id = js.schedule_id;
"""
# ◄ sysjobactivity: hoạt động của job trong phiên Agent hiện tại (session_id lớn nhất trong syssessions): đang chạy nếu có start mà chưa có stop
_JOB_ACTIVITY_SQL = """
SELECT CAST(ja.job_id AS nvarchar(36)), ja.next_scheduled_run_date, ja.start_execution_date,
       ja.stop_execution_date
FROM msdb.dbo.sysjobactivity AS ja
WHERE ja.session_id = (SELECT MAX(session_id) FROM msdb.dbo.syssessions);
"""
# ◄ sysjobservers: kết quả lần chạy gần nhất của từng job (outcome 0/1/2/3/5, ngày giờ, thời lượng, thông điệp)
_JOB_LAST_OUTCOME_SQL = """
SELECT CAST(job_id AS nvarchar(36)), last_run_outcome, last_run_date, last_run_time,
       last_run_duration, last_outcome_message
FROM msdb.dbo.sysjobservers;
"""
# Job của kế hoạch bảo trì (Maintenance Plan) mà gói SSIS có chứa tác vụ Backup Database
# ◄ Maintenance Plan lưu thành gói SSIS trong msdb.dbo.sysssispackages; sysmaintplan_subplans nối gói với job. Tìm chuỗi 'DbMaintenanceBackupTask' trong dữ liệu gói để biết có tác vụ Backup Database
_MAINTENANCE_BACKUP_JOBS_SQL = """
SELECT CAST(sp.job_id AS nvarchar(36)), p.name,
       CASE WHEN CAST(CAST(p.packagedata AS varbinary(max)) AS varchar(max))
                 LIKE '%DbMaintenanceBackupTask%' THEN 1 ELSE 0 END
FROM msdb.dbo.sysmaintplan_subplans AS sp
JOIN msdb.dbo.sysssispackages AS p ON p.id = sp.plan_id;
"""
```

**Vì sao viết như vậy.** Thay vì gọi một lần cho từng job, mã nạp cả bảng rồi ghép bằng `job_id` trong Python
(`jobs` là từ điển khóa theo `job_id` viết hoa). Ít vòng đi lại hơn nhiều khi máy chủ có hàng trăm job. Truy vấn kế hoạch
bảo trì đọc cột `packagedata` (có thể rất lớn) nên chỉ là tùy chọn, và có thể chậm với msdb lớn.

### Dòng 577–607 — `load_agent_jobs()`: nạp job, bước, lịch

```python
def load_agent_jobs(sql: SqlServerSession, notes: Optional[List[str]] = None) -> List[AgentJob]:
    """
    Mọi job của SQL Server Agent kèm các bước, lịch, lần chạy gần nhất/kế tiếp và đánh giá job nào
    là job sao lưu. Job sao lưu được xếp lên đầu. Không đọc được msdb thì trả danh sách rỗng và
    ghi lý do vào `notes`.
    """
    notes = notes if notes is not None else []
    rows = _try_query(sql, _JOBS_SQL, notes=notes, label="danh sách job của SQL Server Agent")
    if rows is None:
        return []                                   # ◄ không đọc được danh sách job (Express không có bảng, hoặc thiếu quyền) thì dừng
    jobs: Dict[str, AgentJob] = {}
    for job_id, name, enabled, description, owner, category in rows:
        jobs[str(job_id).upper()] = AgentJob(       # ◄ khóa viết hoa để các truy vấn sau ghép đúng dù hoa/thường khác nhau
            job_id=str(job_id), name=str(name or ""), enabled=bool(enabled),
            owner=str(owner or ""), category=str(category or ""),
            description=str(description or ""))

    for job_id, step_id, step_name, subsystem, database, command in \
            _try_query(sql, _JOB_STEPS_SQL, notes=notes, label="các bước của job") or []:
        job = jobs.get(str(job_id).upper())
        if job is not None:                         # ◄ bỏ qua bước thuộc job không có trong danh sách (hiếm)
            job.steps.append(JobStep(int(step_id or 0), str(step_name or ""), str(subsystem or ""),
                                     str(database or ""), mask_secrets(command)))    # ◄ che mật khẩu ngay từ lúc nạp

    for row in _try_query(sql, _JOB_SCHEDULES_SQL, notes=notes, label="lịch của job") or []:
        job = jobs.get(str(row[0]).upper())
        if job is not None:
            job.schedules.append(JobSchedule(
                name=str(row[1] or ""), enabled=bool(row[2]),
                description=describe_schedule(*row[3:10]),    # ◄ dải cột 3..9 = freq_type ... active_start_time, đúng thứ tự tham số của describe_schedule
                next_run=agent_datetime(row[10], row[11])))
```

### Dòng 609–641 — `load_agent_jobs()`: hoạt động, kết quả, sắp xếp

```python
    for job_id, next_run, started, stopped in \
            _try_query(sql, _JOB_ACTIVITY_SQL, notes=notes, label="hoạt động của job") or []:
        job = jobs.get(str(job_id).upper())
        if job is not None:
            job.next_run = next_run
            job.running = started is not None and stopped is None    # ◄ có giờ bắt đầu mà chưa có giờ kết thúc = đang chạy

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
    maintenance = _try_query(sql, _MAINTENANCE_BACKUP_JOBS_SQL) or []    # ◄ không truyền `notes`: lỗi ở đây cố ý im lặng
    maintenance_jobs = {str(job_id).upper(): (str(plan or ""), bool(has_backup))
                        for job_id, plan, has_backup in maintenance}

    for key, job in jobs.items():
        if job.next_run is None:                    # ◄ không có lần chạy kế tiếp từ sysjobactivity thì lấy sớm nhất trong các lịch đang bật
            upcoming = [schedule.next_run for schedule in job.schedules
                        if schedule.enabled and schedule.next_run is not None]
            job.next_run = min(upcoming) if upcoming else None
        _classify_job(job, maintenance_jobs.get(key))    # ◄ gắn nhãn job sao lưu

    # ◄ sắp xếp: job sao lưu lên trước, rồi job đang bật, rồi theo tên (False < True nên dùng `not`)
    return sorted(jobs.values(), key=lambda job: (not job.is_backup, not job.enabled, job.name.lower()))
```

**Lưu ý.** `ja.next_scheduled_run_date` đã là `datetime` (khác với `sysjobschedules` dùng số nguyên), nên gán thẳng.
Nếu cột đó là `NULL` (job vừa tạo, chưa có lần chạy kế), hàm rơi về nhánh `min(upcoming)`.

### Dòng 644–671 — `_classify_job()`: gắn nhãn job sao lưu

```python
def _classify_job(job: AgentJob, maintenance: Optional[Tuple[str, bool]]) -> None:
    """Gắn nhãn job sao lưu dựa trên nội dung các bước (và gói kế hoạch bảo trì nếu có)."""
    kinds: List[str] = []                           # ◄ các loại sao lưu phát hiện được (không trùng)
    targets: List[str] = []
    known = True                                    # ◄ chỉ True khi MỌI bước sao lưu đều xác định được đích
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
```

**Tóm tắt luồng chạy (phần job)**
- `load_agent_jobs` nạp 5 bảng msdb bằng 5 truy vấn, ghép theo `job_id`, rồi gọi `_classify_job` cho từng job.
- `_classify_job` chạy `detect_backup_command` trên từng bước, gộp loại và đích, cộng thêm thông tin kế hoạch bảo trì.
- `sql_agent_jobs.py` và trang Giám sát dùng danh sách này; `covers()` sẽ được gọi ở phần độ bao phủ sao lưu.

### Dòng 674–693 — Dataclass `JobRun`

```python
# ---------------------------------------------------------------------------
# Lịch sử chạy job
# ---------------------------------------------------------------------------

@dataclass
class JobRun:
    """Một dòng lịch sử chạy job (step_id = 0 là kết quả chung của cả job)."""
    job_name: str
    step_id: int                                    # ◄ 0 = dòng tổng kết cả job; 1, 2... = từng bước
    step_name: str
    status_code: int                                # ◄ mã run_status (xem JOB_OUTCOMES)
    status: str
    started: Optional[dt.datetime]
    duration: str
    message: str

    @property
    def failed(self) -> bool:
        """Lần chạy thất bại hoặc bị hủy."""
        return self.status_code in (0, 3)
```

### Dòng 696–734 — `load_job_history()`: đọc `sysjobhistory`

```python
def load_job_history(sql: SqlServerSession, *, days: int = 7, limit: int = 500,
                     only_failed: bool = False, job_name: Optional[str] = None,
                     outcomes_only: bool = False) -> List[JobRun]:
    """
    Lịch sử chạy job trong `days` ngày gần đây (mới nhất trước), tối đa `limit` dòng.
    - only_failed  : chỉ các lần thất bại/bị hủy.
    - job_name     : chỉ một job.
    - outcomes_only: chỉ dòng kết quả chung của job (bỏ các dòng từng bước).
    """
    days = max(1, min(3650, int(days)))             # ◄ kẹp giá trị vào khoảng hợp lý, chặn đầu vào bất thường
    limit = max(1, min(20000, int(limit)))
    since = int((dt.date.today() - dt.timedelta(days=days)).strftime("%Y%m%d"))    # ◄ đổi ngày giới hạn sang dạng số YYYYMMDD để so với cột run_date của msdb
    conditions = ["h.run_date >= ?"]                # ◄ dấu ? là tham số truy vấn của pyodbc (tránh chèn chuỗi, chống SQL injection)
    params: List[Any] = [since]
    if only_failed:
        conditions.append("h.run_status IN (0, 3)")    # ◄ 0 = thất bại, 3 = bị hủy
    if outcomes_only:
        conditions.append("h.step_id = 0")
    if job_name:
        conditions.append("j.name = ?")
        params.append(job_name)
    # ◄ sysjobhistory: mỗi lần chạy của mỗi bước là một dòng; instance_id tăng dần theo thời gian nên ORDER BY ... DESC cho "mới nhất trước". `limit` đã được ép int nên nhúng thẳng vào TOP là an toàn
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
            sql.query(statement, params, query_timeout=60):    # ◄ truy vấn bắt buộc, không bọc _try_query: lỗi được ném cho nơi gọi
        code = int(status) if status is not None else 5
        runs.append(JobRun(
            job_name=str(name or ""), step_id=int(step_id or 0),
            step_name=str(step_name or ""), status_code=code,
            status=JOB_OUTCOMES.get(code, "Chưa rõ"), started=agent_datetime(run_date, run_time),
            duration=agent_duration(duration), message=mask_secrets(message)))    # ◄ thông điệp lỗi có thể chứa dòng lệnh -> che mật khẩu
    return runs
```

### Dòng 737–745 — Hằng số cho phần "mức độ bao phủ của sao lưu"

```python
# ---------------------------------------------------------------------------
# Mức độ bao phủ của sao lưu
# ---------------------------------------------------------------------------

# ◄ cột `type` của msdb.dbo.backupset: D = FULL, I = DIFF, L = LOG, F/G = theo tệp, P/Q = từng phần
BACKUP_TYPE_NAMES = {"D": "FULL", "I": "DIFF", "L": "LOG", "F": "FILE", "G": "FILE DIFF",
                     "P": "PARTIAL", "Q": "PARTIAL DIFF"}
# ◄ cột device_type của msdb.dbo.backupmediafamily: nơi bản sao lưu được ghi
_DEVICE_NAMES = {2: "đĩa", 5: "băng từ", 7: "thiết bị ảo (phần mềm sao lưu bên ngoài)",
                 9: "Azure Storage (URL)", 105: "thiết bị sao lưu cố định"}
_AGENT_ACCOUNT = re.compile(r"(?i)sqlserveragent|sqlagent\$")    # ◄ nhận ra tài khoản dịch vụ Agent (SQLSERVERAGENT / SQLAgent$tên-instance)
```

### Dòng 748–781 — `BackupPattern`: thống kê một loại sao lưu của một CSDL

```python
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
        return (self.last - self.first).total_seconds() / (self.count - 1)    # ◄ dự phòng: trung bình = (bản cuối - bản đầu) / số khoảng

    @property
    def looks_scheduled(self) -> bool:
        """Các bản sao lưu loại này có vẻ được chạy theo lịch (không phải bấm tay)."""
        if self.count >= AUTOMATIC_MANY_COUNT:      # ◄ từ 20 bản trong kỳ: chắc chắn tự động
            return True
        if self.count < AUTOMATIC_MIN_COUNT:        # ◄ dưới 3 bản: chưa đủ để gọi là đều đặn
            return False
        # ◄ 3..19 bản: coi là theo lịch nếu giờ trong ngày của chúng chụm trong 45 phút
        return (self.time_spread_seconds is not None
                and self.time_spread_seconds <= AUTOMATIC_TIME_SPREAD_MINUTES * 60)
```

**Vì sao viết như vậy.** Phần mềm không thể biết bản sao lưu do ai lên lịch, nên suy ra từ hành vi: nhiều bản, hoặc
bản chạy cùng một giờ mỗi ngày thì là tự động. Dùng trung vị thay trung bình vì máy tắt cuối tuần tạo vài khoảng trống
rất dài.

### Dòng 784–807 — `DatabaseBackupStatus`

```python
@dataclass
class DatabaseBackupStatus:
    """Tình trạng sao lưu của một CSDL."""
    name: str
    state: str                                      # ◄ ONLINE, OFFLINE, RESTORING...
    recovery_model: str                             # ◄ SIMPLE / FULL / BULK_LOGGED
    created: Optional[dt.datetime] = None
    is_system: bool = False
    read_only: bool = False
    last_full: Optional[dt.datetime] = None
    last_diff: Optional[dt.datetime] = None
    last_log: Optional[dt.datetime] = None
    patterns: Dict[str, BackupPattern] = field(default_factory=dict)    # ◄ khóa "FULL"/"DIFF"/"LOG"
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
```

### Dòng 810–855 — `BackupOverview` và `summary_lines()`

```python
@dataclass
class BackupOverview:
    """Kết quả kiểm tra "máy chủ có đang tự sao lưu không"."""
    server: ServerOverview
    jobs: List[AgentJob]
    databases: List[DatabaseBackupStatus]
    window_days: int                                # ◄ số ngày của "kỳ xét" (mặc định 30)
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
        if self.server.agent.available:             # ◄ máy chủ Express không có Agent nên bỏ dòng về job
            if backup_jobs:
                scheduled = [job for job in backup_jobs if job.scheduled]
                lines.append(f"Job sao lưu của Agent: {len(backup_jobs)} job, trong đó {len(scheduled)} "
                             "job đang bật và có lịch.")
                failed = [job.name for job in backup_jobs if job.last_outcome_code == 0]
                if failed:
                    lines.append("  ! Lần chạy gần nhất THẤT BẠI: " + ", ".join(failed))
            else:
                lines.append("Job sao lưu của Agent: KHÔNG có job nào chứa lệnh sao lưu.")

        counted = [item for item in self.databases if item.state == "ONLINE"]    # ◄ chỉ đếm CSDL đang ONLINE
        by_kind = {kind: [item.name for item in counted if item.automatic == kind]    # ◄ phân CSDL theo 5 nhóm `automatic`
                   for kind in ("agent", "scheduled", "stopped", "manual", "none")}
        protected = len(by_kind["agent"]) + len(by_kind["scheduled"])    # ◄ "được sao lưu tự động" = qua Agent + qua nguồn khác
        lines.append(f"Kết luận ({self.window_days} ngày gần đây): {protected}/{len(counted)} CSDL đang "
                     f"được sao lưu tự động (qua Agent: {len(by_kind['agent'])}; qua Task Scheduler/"
                     f"script/phần mềm ngoài: {len(by_kind['scheduled'])}).")
        if by_kind["stopped"]:
            lines.append("  ! Từng được sao lưu đều đặn nhưng ĐÃ NGỪNG: " + ", ".join(by_kind["stopped"]))
        if by_kind["manual"]:
            lines.append("  - Chỉ có bản sao lưu lẻ (không theo lịch): " + ", ".join(by_kind["manual"]))
        if by_kind["none"]:
            lines.append("  ! Không có bản sao lưu nào trong kỳ: " + ", ".join(by_kind["none"]))
        lines.extend("  (" + note + ")" for note in self.notes + self.server.notes)    # ◄ nối ghi chú "không đọc được ..." vào cuối
        return lines
```

### Dòng 858–887 — Truy vấn danh sách CSDL, bản sao lưu gần nhất, thống kê trong kỳ

```python
# ◄ sys.databases: danh sách CSDL. Loại tempdb (không sao lưu được) và snapshot (source_database_id không NULL)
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
# ◄ msdb.dbo.backupset: mỗi bản sao lưu đã thực hiện là một dòng. Lấy thời điểm kết thúc lớn nhất theo (CSDL, loại) = bản gần nhất mỗi loại
_LAST_BACKUPS_SQL = f"""
SELECT bs.database_name, bs.type, MAX(bs.backup_finish_date)
FROM msdb.dbo.backupset AS bs
WHERE {_SERVER_FILTER}
GROUP BY bs.database_name, bs.type;
"""
# ◄ thống kê trong kỳ, nhóm theo (CSDL, loại, tài khoản, thiết bị): số bản, bản đầu/cuối, tổng dung lượng (ưu tiên kích thước đã nén), và giờ-trong-ngày sớm nhất/muộn nhất (tính bằng giây kể từ nửa đêm). backupmediafamily cho biết thiết bị đích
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
```

**Vì sao viết như vậy.** `_SERVER_FILTER` tránh nhầm khi người dùng khôi phục một tệp `.bak` lấy từ máy khác: msdb
vẫn lưu cả lịch sử sao lưu gốc (mang `server_name` của máy kia), mà bản đó không phải sao lưu của máy này. Tham số `?`
trong `DATEADD(DAY, -?, GETDATE())` là số ngày của kỳ xét; `GETDATE()` là giờ máy chủ SQL.

### Dòng 888–905 — Truy vấn trung vị khoảng cách giữa hai bản sao lưu

```python
# Trung vị khoảng cách giữa hai bản sao lưu liên tiếp cùng loại (cần SQL Server 2012 trở lên;
# phiên bản cũ hơn sẽ báo lỗi cú pháp và chương trình dùng giá trị trung bình thay thế)
# ◄ LAG(...) lấy thời điểm bản liền trước trong cùng (CSDL, loại); DATEDIFF ra khoảng cách giây; PERCENTILE_CONT(0.5) là trung vị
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
```

### Dòng 908–923 — `load_backup_overview()`: điểm vào của kiểm tra sao lưu

```python
def load_backup_overview(sql: SqlServerSession, window_days: int = 30) -> BackupOverview:
    """
    Kiểm tra toàn diện việc sao lưu tự động của máy chủ: tình trạng Agent, các job sao lưu và,
    với từng CSDL, bản sao lưu gần nhất + có được sao lưu theo lịch hay không + cảnh báo.
    """
    window_days = max(1, min(365, int(window_days)))
    notes: List[str] = []
    server = load_server_overview(sql)
    jobs = load_agent_jobs(sql, notes) if server.agent.available else []    # ◄ Express/Azure không có Agent nên khỏi hỏi msdb về job
    databases = _load_database_backup_status(sql, window_days, notes)
    now = dt.datetime.now()                         # ◄ MỘT mốc giờ dùng cho mọi CSDL để kết quả nhất quán
    for database in databases:
        _attach_agent_jobs(database, jobs, server.agent)    # ◄ bước 1: ghép job Agent vào từng CSDL
        assess_backup_status(database, now=now)             # ◄ bước 2: đánh giá (hàm thuần, không truy vấn)
    return BackupOverview(server=server, jobs=jobs, databases=databases, window_days=window_days,
                          checked_at=now, notes=notes)
```

### Dòng 926–946 — `_load_database_backup_status()`: danh sách CSDL và bản gần nhất

```python
def _load_database_backup_status(sql: SqlServerSession, window_days: int,
                                 notes: List[str]) -> List[DatabaseBackupStatus]:
    statuses: Dict[str, DatabaseBackupStatus] = {}  # ◄ khóa là tên CSDL viết thường để ghép với kết quả msdb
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
            continue                                # ◄ CSDL đã bị xóa nhưng lịch sử còn trong msdb: bỏ qua
        if backup_type == "D":
            status.last_full = finished
        elif backup_type == "I":
            status.last_diff = finished
        elif backup_type == "L":
            status.last_log = finished
```

### Dòng 948–974 — Gộp thống kê trong kỳ theo từng loại sao lưu

```python
    pattern_rows = _try_query(sql, _BACKUP_PATTERNS_SQL, (window_days,), notes=notes,
                              query_timeout=120, label="thống kê sao lưu trong kỳ")
    for (database, backup_type, user, device_type, count, first, last, total_bytes,
         earliest_second, latest_second) in pattern_rows or []:
        status = statuses.get(str(database or "").lower())
        type_name = BACKUP_TYPE_NAMES.get(str(backup_type or ""), "")
        if status is None or type_name not in ("FULL", "DIFF", "LOG"):    # ◄ bỏ qua sao lưu theo tệp/từng phần: không dùng để đánh giá
            continue
        pattern = status.patterns.setdefault(type_name, BackupPattern(type_name))    # ◄ lấy sẵn hoặc tạo mới
        merged_earliest, merged_latest = earliest_second, latest_second
        if pattern.count:
            # Cùng loại nhưng do tài khoản/thiết bị khác nhau thực hiện: gộp lại
            previous = getattr(pattern, "_time_range", (earliest_second, latest_second))    # ◄ thuộc tính tạm gắn thêm vào đối tượng để nhớ dải giờ đã gộp
            merged_earliest = min(previous[0], earliest_second)
            merged_latest = max(previous[1], latest_second)
        setattr(pattern, "_time_range", (merged_earliest, merged_latest))
        pattern.count += int(count or 0)
        pattern.first = first if pattern.first is None else min(pattern.first, first)
        pattern.last = last if pattern.last is None else max(pattern.last, last)
        pattern.total_bytes += float(total_bytes or 0.0)
        pattern.time_spread_seconds = float(merged_latest - merged_earliest)    # ◄ độ rộng dải giờ-trong-ngày (giây): nhỏ = các bản chạy cùng giờ
        if user and user not in pattern.users:
            pattern.users.append(str(user))
        device = _DEVICE_NAMES.get(int(device_type), f"thiết bị loại {device_type}") \
            if device_type is not None else ""
        if device and device not in pattern.devices:
            pattern.devices.append(device)
```

**Lưu ý.** Truy vấn nhóm theo cả `user_name` và `device_type`, nên một loại có thể ra nhiều dòng; đoạn trên gộp lại thành
một `BackupPattern` mỗi loại. Độ lệch giờ tính theo giây từ nửa đêm nên một lịch chạy quanh 00:00 (ví dụ 23:55 và
00:05) bị tính là lệch gần cả ngày: xem phần Nghi vấn lỗi.

### Dòng 976–983 — Gắn trung vị khoảng cách vào từng `BackupPattern`

```python
    for database, backup_type, median_gap in \
            _try_query(sql, _BACKUP_MEDIAN_GAP_SQL, (window_days,), query_timeout=120) or []:
        status = statuses.get(str(database or "").lower())
        pattern = status.patterns.get(BACKUP_TYPE_NAMES.get(str(backup_type or ""), "")) \
            if status is not None else None
        if pattern is not None and median_gap:
            pattern.median_interval_seconds = float(median_gap)
    return list(statuses.values())
```

### Dòng 986–998 — `_attach_agent_jobs()`: job Agent nào bao phủ CSDL này

```python
def _attach_agent_jobs(database: DatabaseBackupStatus, jobs: List[AgentJob],
                       agent: AgentStatus) -> None:
    """Ghi nhận các job Agent (đang bật, có lịch, Agent đang chạy) có sao lưu CSDL này."""
    if not agent.available or agent.running is False:    # ◄ Agent không có hoặc đang dừng thì job không thể chạy -> không tính là được bao phủ
        return
    for job in jobs:
        if not job.is_backup or not job.scheduled:
            continue
        covered = job.covers(database.name)
        if covered:
            database.agent_jobs.append(job.name)    # ◄ chắc chắn bao phủ
        elif covered is None:
            database.possible_agent_jobs.append(job.name)    # ◄ có thể bao phủ nhưng không rõ đích
```

### Dòng 1001–1028 — `assess_backup_status()`: xác định nhịp sao lưu tự động

```python
def assess_backup_status(database: DatabaseBackupStatus,
                         now: Optional[dt.datetime] = None) -> DatabaseBackupStatus:
    """
    Điền các trường đánh giá của một CSDL: `automatic`, `automatic_text`, `issues`, `severity`.
    Hàm thuần (không truy vấn) nên kiểm thử được với dữ liệu dựng sẵn.
    """
    now = now or dt.datetime.now()
    database.issues = []                            # ◄ làm mới danh sách vấn đề để gọi lại nhiều lần không bị cộng dồn
    levels: List[str] = []                          # ◄ gom các mức nghiêm trọng của từng vấn đề, cuối hàm lấy mức tệ nhất

    # --- 1. Có được sao lưu tự động không? ---
    scheduled = [pattern for pattern in database.patterns.values() if pattern.looks_scheduled]    # ◄ các loại (FULL/DIFF/LOG) có vẻ chạy theo lịch
    stale = []                                      # ◄ trong số đó, loại nào đã "im lặng" quá lâu
    for pattern in scheduled:
        interval = pattern.interval_seconds or 0
        # Đều đặn nhưng bản gần nhất đã quá 3 chu kỳ (và quá 2 giờ) -> lịch có vẻ đã dừng
        if pattern.last and (now - pattern.last).total_seconds() > max(3 * interval, 2 * 3600):
            stale.append(pattern)
    type_order = ("FULL", "DIFF", "LOG")            # ◄ thứ tự hiển thị cố định
    rhythm = ", ".join(                             # ◄ chuỗi nhịp, ví dụ "FULL ~1 ngày/lần, LOG ~15 phút/lần"
        f"{pattern.backup_type} {format_interval(pattern.interval_seconds)}".strip()
        for pattern in sorted(scheduled, key=lambda item: type_order.index(item.backup_type)))
    users = sorted({user for pattern in scheduled for user in pattern.users})    # ◄ tập hợp (set) -> loại trùng
    devices = sorted({device for pattern in scheduled for device in pattern.devices})
    source = _describe_source(users, devices)
    stale_types = [pattern.backup_type
                   for pattern in sorted(stale, key=lambda item: type_order.index(item.backup_type))]
    partially_stopped = f" - riêng {', '.join(stale_types)} ĐÃ NGỪNG" if stale else ""
```

**Vì sao viết như vậy.** "Đã ngừng" được định nghĩa bằng thực nghiệm: bản gần nhất cũ hơn 3 chu kỳ điển hình và hơn 2 giờ.
Ví dụ sao lưu LOG mỗi 15 phút (chu kỳ 900 giây) mà bản cuối đã 3 giờ trước thì `max(3*900, 7200) = 7200` giây, 3 giờ vượt
ngưỡng nên bị coi là dừng.

### Dòng 1030–1055 — `assess_backup_status()`: phân loại `automatic`

```python
    if database.agent_jobs:                         # ◄ nhóm 1: có job Agent đang bật + có lịch bao phủ CSDL này
        database.automatic = "agent"
        database.automatic_text = "Có - SQL Server Agent: " + ", ".join(database.agent_jobs)
        if rhythm:
            database.automatic_text += f" ({rhythm})"
        database.automatic_text += partially_stopped
    elif scheduled and len(stale) < len(scheduled):    # ◄ nhóm 2: không có job Agent nhưng lịch sử cho thấy chạy đều và còn hoạt động
        database.automatic = "scheduled"
        via = "có thể qua job " + ", ".join(database.possible_agent_jobs) if database.possible_agent_jobs \
            else source
        database.automatic_text = f"Có - đều đặn: {rhythm}; {via}{partially_stopped}"
    elif scheduled:                                 # ◄ nhóm 3: từng đều đặn nhưng tất cả các loại đã ngừng
        database.automatic = "stopped"
        newest = max(pattern.last for pattern in scheduled if pattern.last)
        database.automatic_text = (f"ĐÃ NGỪNG - trước đây đều đặn ({rhythm}; {source}) nhưng bản gần nhất "
                                   f"cách đây {format_age(newest, now)}")
    elif database.patterns:                         # ◄ nhóm 4: có bản sao lưu nhưng lẻ tẻ
        database.automatic = "manual"
        total = sum(pattern.count for pattern in database.patterns.values())
        database.automatic_text = f"Không - chỉ có {total} bản sao lưu lẻ, không theo lịch"
    else:                                           # ◄ nhóm 5: không có bản nào trong kỳ
        database.automatic = "none"
        database.automatic_text = "Không - không có bản sao lưu nào trong kỳ"
        if database.possible_agent_jobs:
            database.automatic_text += " (có job sao lưu không rõ CSDL đích: " \
                                       + ", ".join(database.possible_agent_jobs) + ")"
```

### Dòng 1057–1087 — `assess_backup_status()`: an toàn dữ liệu (FULL và LOG)

```python
    # --- 2. Mức độ an toàn dữ liệu ---
    if database.state != "ONLINE":                  # ◄ CSDL OFFLINE/RESTORING... không đánh giá, trả về sớm với mức "info"
        database.issues.append(f"CSDL đang ở trạng thái {database.state} (không đánh giá sao lưu)")
        database.severity = SEVERITY_INFO
        return database

    newest_data_backup = max((moment for moment in (database.last_full, database.last_diff)
                              if moment is not None), default=None)    # ◄ bản FULL hoặc DIFF mới nhất, `default=None` khi cả hai đều chưa có
    if database.last_full is None:
        fresh = database.created is not None and (now - database.created).total_seconds() < 86400    # ◄ CSDL tạo chưa đầy 24 giờ thì chưa đòi hỏi có bản FULL
        if fresh:
            database.issues.append("CSDL mới tạo trong 24 giờ qua, chưa có bản FULL")
            levels.append(SEVERITY_INFO)
        else:
            database.issues.append("CHƯA TỪNG có bản sao lưu FULL trên máy chủ này")
            levels.append(SEVERITY_WARNING if database.is_system else SEVERITY_CRITICAL)    # ◄ CSDL hệ thống chỉ cảnh báo; CSDL người dùng là nghiêm trọng
    elif (now - newest_data_backup).total_seconds() > FULL_BACKUP_WARNING_DAYS * 86400 \
            and not database.read_only:
        database.issues.append(f"Bản FULL/DIFF gần nhất đã {format_age(newest_data_backup, now)} trước")
        levels.append(SEVERITY_WARNING)

    if database.recovery_model in ("FULL", "BULK_LOGGED") and database.last_full is not None \
            and not database.read_only:            # ◄ mô hình khôi phục FULL/BULK_LOGGED đòi hỏi sao lưu LOG, nếu không tệp log phình mãi
        if database.last_log is None:
            database.issues.append(f"Recovery {database.recovery_model} nhưng chưa từng sao lưu LOG "
                                   "(tệp log sẽ lớn dần)")
            levels.append(SEVERITY_WARNING)
        elif (now - database.last_log).total_seconds() > LOG_BACKUP_WARNING_HOURS * 3600:
            database.issues.append(f"Bản LOG gần nhất đã {format_age(database.last_log, now)} trước "
                                   f"(recovery {database.recovery_model})")
            levels.append(SEVERITY_WARNING)
```

### Dòng 1089–1103 — `assess_backup_status()`: kết luận

```python
    if stale:
        # Từng chạy đều theo lịch nhưng nay im lặng quá 3 chu kỳ: tác vụ/job sao lưu nhiều khả năng đã
        # hỏng (đổi mật khẩu tài khoản chạy tác vụ, ổ đích đầy, tác vụ bị tắt...)
        details = "; ".join(
            f"{pattern.backup_type} (bình thường {format_interval(pattern.interval_seconds)}, bản gần "
            f"nhất {format_age(pattern.last, now)} trước)" for pattern in stale)
        database.issues.append(f"Sao lưu tự động có vẻ ĐÃ DỪNG: {details}")
        levels.append(SEVERITY_CRITICAL if database.automatic == "stopped" else SEVERITY_WARNING)    # ◄ dừng hoàn toàn là nghiêm trọng, dừng một phần là cảnh báo
    elif database.automatic in ("manual", "none") and not database.read_only \
            and not (database.last_full is None and levels):    # ◄ đã có vấn đề "chưa từng có FULL" rồi thì khỏi báo thêm "không tự động"
        database.issues.append("Không có sao lưu tự động")
        levels.append(SEVERITY_WARNING)

    database.severity = worst_severity(levels)
    return database
```

### Dòng 1106–1116 — `_describe_source()`: ai đã thực hiện sao lưu

```python
def _describe_source(users: List[str], devices: List[str]) -> str:
    """Suy ra nguồn thực hiện sao lưu từ tài khoản và loại thiết bị ghi trong msdb."""
    parts = []
    if any("thiết bị ảo" in device for device in devices):    # ◄ thiết bị ảo (VDI/VSS) = phần mềm sao lưu của hãng khác
        parts.append("phần mềm sao lưu bên ngoài (VSS/VDI)")
    if any(_AGENT_ACCOUNT.search(user) for user in users):
        parts.append("tài khoản dịch vụ của SQL Server Agent")
    plain = [user for user in users if not _AGENT_ACCOUNT.search(user)]
    if plain:
        parts.append("do " + ", ".join(plain) + " thực hiện (Task Scheduler/script/ứng dụng)")
    return "; ".join(parts) if parts else "không rõ nguồn thực hiện"
```

### Dòng 1119–1148 — `WindowsTask`: một tác vụ Task Scheduler

```python
# ---------------------------------------------------------------------------
# Tác vụ Windows Task Scheduler (trên máy đang chạy phần mềm)
# ---------------------------------------------------------------------------

@dataclass
class WindowsTask:
    """Một tác vụ của Windows Task Scheduler có vẻ liên quan tới sao lưu SQL."""
    name: str
    path: str                                       # ◄ thư mục chứa tác vụ trong Task Scheduler, ví dụ "\"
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
        # ◄ các mã 0x4130x không phải lỗi (sẵn sàng, đang chạy, chưa chạy, đang chờ); 0 = thành công
        return self.last_result not in (None, 0, 0x41300, 0x41301, 0x41303, 0x41325)
```

### Dòng 1151–1176 — Bảng mã kết quả của Task Scheduler

```python
# ◄ LastTaskResult của Windows Task Scheduler: số 32 bit; 0x4130x là trạng thái, 0x8007xxxx là mã lỗi Win32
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
    code = int(code) & 0xFFFFFFFF                   # ◄ ép về số không dấu 32 bit: PowerShell có thể trả số âm cho 0x8007xxxx
    return _TASK_RESULTS.get(code, f"Lỗi (mã 0x{code:X})")
```

### Dòng 1179–1202 — Biểu thức nhận diện tác vụ sao lưu và script PowerShell liệt kê tác vụ

```python
# ◄ tác vụ coi là "liên quan sao lưu" nếu tên hoặc lệnh có chữ backup/sao lưu/.bak/sqlcmd hoặc tên kiểu BK_FULL_... do mục "Lịch Backup" của phần mềm tạo
_BACKUP_TASK_HINT = re.compile(r"(?i)backup|sao.?l[uư]u|\.bak\b|sqlcmd|BK_(FULL|DIFF|LOG)_")

# ◄ script PowerShell (chuỗi thô r"""...""" để giữ nguyên dấu \). Chạy trên máy đang mở phần mềm, không phải trên máy chủ SQL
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
```

**Giải thích script PowerShell.** `Get-ScheduledTask` liệt kê mọi tác vụ, bỏ thư mục `\Microsoft\*` (tác vụ của Windows);
với mỗi tác vụ lấy `Get-ScheduledTaskInfo` (lần chạy trước/sau và `LastTaskResult`), ghép các hành động
(`Execute` + `Arguments`) thành một chuỗi; ngày giờ xuất dạng ISO (`ToString('s')`, ví dụ `2026-12-25T01:00:00`);
`LastRunTime` có năm nhỏ hơn hoặc bằng 2000 nghĩa là "chưa từng chạy" (Windows dùng năm 1999/1601) nên bị bỏ. Kết quả
là một mảng JSON in ra stdout. `@(...)` bảo đảm luôn là mảng; nếu chỉ có một phần tử, một số bản PowerShell vẫn xuất
đối tượng đơn lẻ, và `parse_windows_tasks` đã tính tới điều đó.

### Dòng 1205–1237 — `parse_windows_tasks()` và `_parse_iso()`

```python
def parse_windows_tasks(payload: str, only_backup: bool = True) -> List[WindowsTask]:
    """Đổi kết quả JSON của script liệt kê tác vụ thành danh sách WindowsTask (đã che mật khẩu)."""
    text = (payload or "").strip().lstrip("﻿")    # ◄ bỏ dấu BOM (U+FEFF, ký tự đánh dấu thứ tự byte của UTF-8) ở đầu nếu PowerShell chèn vào
    if not text:
        return []
    data = json.loads(text)                         # ◄ JSON hỏng sẽ ném ValueError; hàm gọi đổi thành RuntimeError
    if isinstance(data, dict):                      # ◄ PowerShell xuất đối tượng đơn lẻ thay vì mảng khi chỉ có một tác vụ
        data = [data]
    tasks: List[WindowsTask] = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        command = str(item.get("actions") or "")
        if only_backup and not (_BACKUP_TASK_HINT.search(name) or _BACKUP_TASK_HINT.search(command)):
            continue                                # ◄ bỏ tác vụ không liên quan đến sao lưu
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
```

### Dòng 1240–1261 — `load_windows_backup_tasks()`: chạy PowerShell

```python
def load_windows_backup_tasks(timeout: float = 40.0, only_backup: bool = True) -> List[WindowsTask]:
    """
    Các tác vụ của Windows Task Scheduler TRÊN MÁY NÀY có vẻ dùng để sao lưu SQL (tên hoặc lệnh có
    chữ backup/sqlcmd/.bak, gồm cả các tác vụ BK_* do mục "Lịch Backup" tạo). Bỏ qua tác vụ của
    Windows (\\Microsoft\\...). Ném OSError/RuntimeError nếu không gọi được PowerShell.
    """
    # ◄ -EncodedCommand nhận script dạng Base64 của UTF-16-LE: tránh mọi rắc rối về dấu nháy/ký tự đặc biệt khi truyền qua dòng lệnh
    encoded = base64.b64encode(_LIST_TASKS_SCRIPT.encode("utf-16-le")).decode("ascii")
    try:
        process = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", encoded],
            capture_output=True, timeout=timeout, check=False, creationflags=_CREATE_NO_WINDOW)    # ◄ không bật cửa sổ console; hết `timeout` giây thì giết tiến trình
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Windows Task Scheduler không phản hồi (quá thời gian chờ)") from error
    output = process.stdout.decode("utf-8", "replace")    # ◄ script đã đặt OutputEncoding = UTF-8; "replace" thay byte lỗi bằng ký tự thay thế thay vì ném lỗi
    if process.returncode != 0 and not output.strip():
        detail = _short(process.stderr.decode("utf-8", "replace"), 200)
        raise RuntimeError(f"Không đọc được Windows Task Scheduler: {detail or process.returncode}")
    try:
        return parse_windows_tasks(output, only_backup)
    except ValueError as error:
        raise RuntimeError(f"Kết quả của Windows Task Scheduler không đọc được: {error}") from error
```

**Lưu ý.** Hàm này chạy `powershell.exe` thật (không phải SQL) nên chặn tới 40 giây; chỉ gọi từ luồng nền. Nó cho
biết tác vụ trên MÁY CHẠY PHẦN MỀM, không phải trên máy chủ SQL: nếu SQL Server ở máy khác thì tác vụ sao lưu trên máy
đó sẽ không hiện ra ở đây.

### Dòng 1264–1288 — `ErrorLogFile` và `LogEntry`

```python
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
    source: str                                     # ◄ với nhật ký SQL Server: tên tiến trình (spid, Server, Logon...); với Agent: "Lỗi/Cảnh báo/Thông tin"
    text: str
    level: str = SEVERITY_INFO
```

### Dòng 1291–1306 — Phân loại mức độ dòng nhật ký

```python
# ◄ dấu hiệu của dòng nghiêm trọng: lỗi mức 17-29, stack dump, hỏng dữ liệu, lỗi I/O, đĩa đầy, BACKUP/RESTORE thất bại, hết bộ nhớ/đĩa, suspect...
_LOG_CRITICAL = re.compile(
    r"(?i)Severity: (1[7-9]|2\d)|stack dump|corrupt|I/O error|is full\b|terminating|"
    r"BACKUP failed|RESTORE failed|insufficient (memory|disk)|fatal|access violation|"
    r"SQL Server Assertion|suspect")
# ◄ dấu hiệu cảnh báo: đăng nhập thất bại, lỗi mức 11-16, "Error: số", failed, deadlock, timeout, bị từ chối...
_LOG_WARNING = re.compile(
    r"(?i)Login failed|Severity: 1[1-6]|\bError: \d+|failed|warning|took longer than|deadlock|"
    r"cannot |could not |unable to |denied|timed out|time-out")


def classify_log_line(text: str) -> str:
    """Mức độ của một dòng nhật ký: critical / warning / info (ước lượng theo nội dung)."""
    if _LOG_CRITICAL.search(text or ""):            # ◄ kiểm tra mức nặng trước để dòng vừa "failed" vừa "BACKUP failed" ra "critical"
        return SEVERITY_CRITICAL
    if _LOG_WARNING.search(text or ""):
        return SEVERITY_WARNING
    return SEVERITY_INFO
```

### Dòng 1309–1319 — `list_error_logs()` và `_literal_or_null()`

```python
def list_error_logs(sql: SqlServerSession, agent: bool = False) -> List[ErrorLogFile]:
    """Danh sách tệp nhật ký hiện có (của SQL Server, hoặc của SQL Server Agent nếu agent=True)."""
    files = []
    # ◄ sys.xp_enumerrorlogs: thủ tục mở rộng (không công bố chính thức) liệt kê các tệp ERRORLOG; tham số 1 = SQL Server, 2 = Agent. Trả (số thứ tự, ngày, dung lượng byte)
    for number, date_text, size in sql.query(f"EXEC sys.xp_enumerrorlogs {2 if agent else 1};"):
        files.append(ErrorLogFile(int(number or 0), " ".join(str(date_text or "").split()),
                                  int(size or 0)))
    return files


def _literal_or_null(value: Optional[str]) -> str:
    return quote_literal(value) if value else "NULL"    # ◄ giá trị rỗng -> NULL của T-SQL; còn lại đặt vào dấu nháy đơn an toàn
```

### Dòng 1322–1355 — `_read_error_log_once()`: đọc một lần nhật ký bằng `xp_readerrorlog`

```python
def _read_error_log_once(sql: SqlServerSession, archive: int, agent: bool, first: Optional[str],
                         second: Optional[str], since: Optional[dt.datetime],
                         until: Optional[dt.datetime], limit: int) -> Tuple[List[LogEntry], bool]:
    # xp_readerrorlog không nhận tham số kiểu "?" của ODBC một cách ổn định (kén kiểu dữ liệu) nên
    # câu lệnh được dựng bằng hằng: số nguyên đã ép kiểu và chuỗi qua quote_literal().
    # ◄ tham số của xp_readerrorlog theo thứ tự: số tệp (0 = hiện tại), loại nhật ký (1 SQL / 2 Agent), chuỗi tìm 1, chuỗi tìm 2 (cả hai phải có), từ lúc, đến lúc, thứ tự sắp xếp
    statement = (
        f"EXEC sys.xp_readerrorlog {int(archive)}, {2 if agent else 1}, "
        f"{_literal_or_null(first)}, {_literal_or_null(second)}, "
        f"{_literal_or_null(since.strftime('%Y-%m-%dT%H:%M:%S') if since else None)}, "
        f"{_literal_or_null(until.strftime('%Y-%m-%dT%H:%M:%S') if until else None)}, N'desc';")
    entries: List[LogEntry] = []
    with sql.connect(query_timeout=120) as connection:    # ◄ dùng trực tiếp context manager `connect` để tự gọi fetchmany (chỉ lấy một phần)
        cursor = connection.cursor()
        try:
            cursor.execute(statement)
            # Sắp xếp mới nhất trước và chỉ lấy `limit` dòng: tệp log có thể dài hàng trăm nghìn dòng
            rows = cursor.fetchmany(limit + 1) if cursor.description else []    # ◄ lấy dư 1 dòng để biết kết quả có bị cắt không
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
```

**Vì sao viết như vậy.** Dựng câu lệnh bằng chuỗi (không dùng `?`) là cố ý và an toàn vì số nguyên được ép `int(...)` còn chuỗi
đi qua `quote_literal`. Chuỗi thời gian dùng định dạng ISO `YYYY-MM-DDTHH:MM:SS` không phụ thuộc cài đặt ngôn ngữ của
máy chủ.

### Dòng 1358–1387 — `read_error_log()`: lọc theo nhiều từ khóa

```python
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
    terms = [term for term in (item.strip() for item in any_of) if term]    # ◄ bỏ chuỗi rỗng/chỉ có khoảng trắng
    contains = (contains or "").strip()
    if not terms:
        return _read_error_log_once(sql, archive, agent, contains or None, None, since, until, limit)

    merged: Dict[Tuple[Any, str, str], LogEntry] = {}    # ◄ khóa (giờ, nguồn, nội dung) để loại dòng trùng khi một dòng khớp nhiều từ khóa
    truncated = False
    for term in terms:                              # ◄ xp_readerrorlog chỉ hỗ trợ "và" nên "hoặc" được làm bằng cách gọi mỗi từ khóa một lần rồi gộp
        entries, cut = _read_error_log_once(sql, archive, agent, term, contains or None, since, until,
                                            limit)
        truncated = truncated or cut
        for entry in entries:
            merged.setdefault((entry.when, entry.source, entry.text), entry)
    ordered = sorted(merged.values(), key=lambda entry: entry.when or dt.datetime.min, reverse=True)
    return ordered[:limit], truncated or len(ordered) > limit
```

### Dòng 1390–1401 — Nhận dạng dòng "BACKUP failed" và `FailedBackup`

```python
# ◄ dòng nhật ký SQL Server khi sao lưu hỏng: "BACKUP failed to complete the command BACKUP DATABASE [Ten]". Nhóm 1 = DATABASE|LOG, nhóm 2 = tên CSDL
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
```

### Dòng 1404–1427 — `load_failed_backups()`: tìm sao lưu thất bại trong nhật ký lỗi

```python
def load_failed_backups(sql: SqlServerSession, days: int = 7,
                        max_archives: int = 3) -> List[FailedBackup]:
    """
    Các lần sao lưu THẤT BẠI trong `days` ngày gần đây, đọc từ nhật ký lỗi (dòng "BACKUP failed to
    complete the command ..."). Ném lỗi nếu tài khoản không được đọc nhật ký.
    """
    since = dt.datetime.now() - dt.timedelta(days=max(1, int(days)))
    failures: List[FailedBackup] = []
    for archive in range(max(1, int(max_archives))):    # ◄ duyệt tệp hiện tại (0) và tối đa 2 tệp lưu trữ gần nhất (1, 2)
        try:
            entries, _cut = _read_error_log_once(sql, archive, False, "BACKUP failed", None, since,
                                                 None, 500)    # ◄ để máy chủ lọc sẵn theo chuỗi "BACKUP failed" và theo thời gian; tối đa 500 dòng/tệp
        except Exception:  # pylint: disable=broad-except
            if archive == 0:
                raise                               # ◄ không đọc nổi tệp hiện tại: báo lỗi cho nơi gọi (thường là thiếu quyền)
            break       # Không còn tệp lưu trữ cũ hơn
        for entry in entries:
            match = _BACKUP_FAILED.search(entry.text)
            if not match:
                continue                            # ◄ dòng có chữ "BACKUP failed" nhưng không đúng mẫu (ví dụ dòng lỗi đi kèm) thì bỏ
            kind = "LOG" if match.group(1).upper() == "LOG" else (
                "DIFF" if "WITH DIFFERENTIAL" in entry.text.upper() else "FULL")
            failures.append(FailedBackup(entry.when, match.group(2).strip("[]"), kind, entry.text))
    return sorted(failures, key=lambda item: item.when or dt.datetime.min, reverse=True)
```

**Vì sao viết như vậy.** Bảng `msdb.dbo.backupset` chỉ ghi các bản sao lưu thành công, nên cách duy nhất để đếm
bản thất bại là đọc nhật ký lỗi. Cách này chỉ đúng khi SQL Server có ghi lỗi sao lưu vào log (mặc định có) và nhật ký
chưa bị xoay vòng quá 3 tệp.

### Dòng 1430–1463 — `DatabaseHealth`

```python
# ---------------------------------------------------------------------------
# Sức khỏe cơ sở dữ liệu
# ---------------------------------------------------------------------------

@dataclass
class DatabaseHealth:
    """Các chỉ số sức khỏe của một CSDL."""
    name: str
    state: str
    user_access: str = ""                           # ◄ MULTI_USER / SINGLE_USER / RESTRICTED_USER
    recovery_model: str = ""
    compatibility_level: int = 0                    # ◄ mức tương thích (ví dụ 150 = SQL Server 2019)
    page_verify: str = ""                           # ◄ cách phát hiện trang hỏng: nên là CHECKSUM
    auto_close: bool = False
    auto_shrink: bool = False
    read_only: bool = False
    log_reuse_wait: str = ""                        # ◄ lý do tệp log chưa được dùng lại (NOTHING, LOG_BACKUP, ACTIVE_TRANSACTION...)
    owner: str = ""
    created: Optional[dt.datetime] = None
    data_mb: float = 0.0
    log_mb: float = 0.0
    log_used_percent: Optional[float] = None
    last_checkdb: Optional[dt.datetime] = None
    checkdb_known: bool = False         # False: phiên bản SQL Server không cung cấp thông tin này
    suspect_pages: int = 0                          # ◄ số trang bị ghi nhận hỏng trong msdb.dbo.suspect_pages
    severity: str = SEVERITY_OK
    issues: List[str] = field(default_factory=list)

    @property
    def checkdb_text(self) -> str:
        """Thời điểm DBCC CHECKDB thành công gần nhất dạng chữ."""
        if not self.checkdb_known:
            return "(không rõ)"
        return format_moment(self.last_checkdb) if self.last_checkdb else "Chưa từng"
```

### Dòng 1466–1481 — `VolumeInfo`

```python
@dataclass
class VolumeInfo:
    """Dung lượng một ổ đĩa đang chứa tệp CSDL."""
    mount: str
    total_bytes: float
    free_bytes: float

    @property
    def free_percent(self) -> float:
        """Phần trăm còn trống."""
        return 100.0 * self.free_bytes / self.total_bytes if self.total_bytes else 0.0    # ◄ tránh chia cho 0 khi tổng dung lượng không đọc được

    @property
    def low(self) -> bool:
        """Ổ đĩa sắp đầy."""
        return self.free_percent < VOLUME_FREE_WARNING_PERCENT
```

### Dòng 1484–1504 — `HealthReport`

```python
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
                 f"{len(self.databases) - len(critical) - len(warning)} đạt."]    # ◄ "đạt" = phần còn lại (gồm cả mức info/ok)
        for volume in self.volumes:
            flag = "  ! SẮP ĐẦY" if volume.low else ""
            lines.append(f"Ổ {volume.mount} còn trống {format_size(volume.free_bytes)} / "
                         f"{format_size(volume.total_bytes)} ({volume.free_percent:.1f}%){flag}")
        lines.extend("(" + note + ")" for note in self.notes)
        return lines
```

### Dòng 1507–1531 — Bốn truy vấn sức khỏe

```python
# ◄ sys.databases: trạng thái, quyền truy cập, mô hình khôi phục, mức tương thích, cách kiểm tra trang, AUTO_CLOSE/AUTO_SHRINK, chỉ đọc, lý do log chưa dùng lại, chủ sở hữu, ngày tạo. DATABASEPROPERTYEX(...,'LastGoodCheckDbTime') = lần DBCC CHECKDB thành công gần nhất (sql_variant nên CAST)
_HEALTH_DATABASES_SQL = """
SELECT d.name, d.database_id, d.state_desc, d.user_access_desc, d.recovery_model_desc,
       d.compatibility_level, d.page_verify_option_desc, d.is_auto_close_on, d.is_auto_shrink_on,
       d.is_read_only, d.log_reuse_wait_desc, SUSER_SNAME(d.owner_sid), d.create_date,
       CAST(DATABASEPROPERTYEX(d.name, 'LastGoodCheckDbTime') AS datetime)
FROM sys.databases AS d
WHERE d.source_database_id IS NULL
ORDER BY d.name;
"""
# ◄ sys.master_files: mọi tệp của mọi CSDL; size tính bằng trang 8 KB nên nhân 8 rồi chia 1024 ra MB; type = 0 dữ liệu, 1 log
_FILE_SIZES_SQL = """
SELECT database_id, type, SUM(CAST(size AS bigint)) * 8.0 / 1024.0
FROM sys.master_files
GROUP BY database_id, type;
"""
# ◄ msdb.dbo.suspect_pages: trang bị SQL Server phát hiện hỏng; event_type 1 = lỗi 823/824, 2 = bad checksum, 3 = torn page (các loại 4,5,7 là đã sửa/khôi phục nên không đếm)
_SUSPECT_PAGES_SQL = """
SELECT database_id, COUNT(*)
FROM msdb.dbo.suspect_pages
WHERE event_type IN (1, 2, 3)
GROUP BY database_id;
"""
# ◄ sys.dm_os_volume_stats(database_id, file_id): DMV trả tổng và dung lượng còn trống của ổ đĩa chứa từng tệp CSDL; CROSS APPLY gọi nó cho từng dòng của master_files, DISTINCT gộp các ổ trùng
_VOLUMES_SQL = """
SELECT DISTINCT vs.volume_mount_point, CAST(vs.total_bytes AS float), CAST(vs.available_bytes AS float)
FROM sys.master_files AS mf
CROSS APPLY sys.dm_os_volume_stats(mf.database_id, mf.file_id) AS vs;
"""
```

### Dòng 1534–1564 — `load_database_health()`: nạp CSDL và dung lượng tệp

```python
def load_database_health(sql: SqlServerSession) -> HealthReport:
    """
    Kiểm tra sức khỏe mọi CSDL: trạng thái, dung lượng, mức dùng tệp log, DBCC CHECKDB gần nhất,
    trang hỏng (suspect pages), các tùy chọn rủi ro và dung lượng trống của ổ đĩa.
    """
    notes: List[str] = []
    databases: Dict[int, DatabaseHealth] = {}       # ◄ khóa là database_id để ghép với master_files và suspect_pages
    for (name, database_id, state, access, recovery, level, page_verify, auto_close, auto_shrink,
         read_only, reuse_wait, owner, created, last_checkdb) in \
            sql.query(_HEALTH_DATABASES_SQL, query_timeout=60):    # ◄ truy vấn bắt buộc (không bọc _try_query)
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
        if int(file_type) == 1:                     # ◄ type 1 = tệp log
            item.log_mb += float(size_mb or 0.0)
        else:
            item.data_mb += float(size_mb or 0.0)   # ◄ mọi loại còn lại (dữ liệu, FILESTREAM...) tính vào dữ liệu
```

### Dòng 1566–1588 — `load_database_health()`: log, trang hỏng, ổ đĩa, sắp xếp

```python
    by_name = {item.name.lower(): item for item in databases.values()}
    # ◄ DBCC SQLPERF(LOGSPACE): lệnh trả mỗi CSDL một dòng (Tên, Kích thước log MB, % log đã dùng, Trạng thái); cột thứ ba (chỉ số 2) là phần trăm đã dùng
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
                     key=lambda item: (-_SEVERITY_ORDER[item.severity], item.name.lower()))    # ◄ CSDL nghiêm trọng nhất lên đầu (dấu trừ đảo thứ tự), rồi theo tên
    return HealthReport(ordered, sorted(volumes, key=lambda volume: volume.mount), now, notes)
```

### Dòng 1591–1626 — `assess_database_health()`: các quy tắc đánh giá (phần 1)

```python
def assess_database_health(item: DatabaseHealth,
                           now: Optional[dt.datetime] = None) -> DatabaseHealth:
    """Điền `issues` và `severity` cho một CSDL (hàm thuần, kiểm thử được)."""
    now = now or dt.datetime.now()
    item.issues = []
    levels: List[str] = []
    is_tempdb = item.name.lower() == "tempdb"       # ◄ tempdb được miễn nhiều quy tắc vì tính chất tạm của nó

    if item.state != "ONLINE":
        item.issues.append(f"Trạng thái {item.state}")
        levels.append(SEVERITY_CRITICAL if item.state in ("SUSPECT", "EMERGENCY", "RECOVERY_PENDING")
                      else SEVERITY_WARNING)        # ◄ các trạng thái hỏng là nghiêm trọng; OFFLINE/RESTORING chỉ cảnh báo
    if item.suspect_pages:
        item.issues.append(f"Có {item.suspect_pages} trang dữ liệu hỏng (msdb.dbo.suspect_pages)")
        levels.append(SEVERITY_CRITICAL)
    if item.state == "ONLINE":                      # ◄ các quy tắc dưới chỉ có nghĩa khi CSDL đang chạy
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
```

### Dòng 1627–1639 — `assess_database_health()`: các quy tắc (phần 2)

```python
        if item.log_mb >= 1024 and item.log_mb > 2 * max(item.data_mb, 1.0) and not is_tempdb:    # ◄ log từ 1 GB trở lên và gấp hơn đôi dữ liệu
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
```

**Lưu ý.** Hàm này thuần (không truy vấn), nên có thể kiểm thử bằng cách dựng `DatabaseHealth` thủ công và gọi
`assess_database_health(item, now=...)`. Các quy tắc ngưỡng đọc từ các hằng ở đầu tệp (`LOG_USED_WARNING_PERCENT`,
`CHECKDB_WARNING_DAYS`).

### Dòng 1642–1667 — `ActiveRequest`

```python
# ---------------------------------------------------------------------------
# Các yêu cầu đang chạy
# ---------------------------------------------------------------------------

@dataclass
class ActiveRequest:
    """Một yêu cầu đang được máy chủ xử lý."""
    session_id: int                                 # ◄ SPID của phiên
    status: str                                     # ◄ running / runnable / suspended / sleeping
    command: str                                    # ◄ loại lệnh (SELECT, BACKUP DATABASE, DBCC...)
    database: str
    percent_complete: float
    started: Optional[dt.datetime]
    elapsed_seconds: float
    remaining_seconds: float
    blocking_session_id: int                        # ◄ phiên đang chặn yêu cầu này; 0 = không bị chặn
    wait_type: str                                  # ◄ loại chờ hiện tại (LCK_M_X, PAGEIOLATCH_SH, BACKUPIO...)
    login: str
    host: str
    program: str
    text: str                   # Đã che mật khẩu

    @property
    def is_maintenance(self) -> bool:
        """Lệnh sao lưu/khôi phục/kiểm tra (những lệnh có báo phần trăm hoàn thành)."""
        return bool(re.match(r"(?i)BACKUP|RESTORE|DBCC|ALTER INDEX|ROLLBACK", self.command or ""))
```

### Dòng 1670–1680 — Truy vấn các yêu cầu đang chạy

```python
# ◄ sys.dm_exec_requests: mỗi yêu cầu đang chạy một dòng (trạng thái, lệnh, % hoàn thành, thời gian đã trôi/còn lại tính bằng mili giây, phiên chặn, loại chờ). sys.dm_exec_sessions cho tên đăng nhập, máy, chương trình. sys.dm_exec_sql_text(sql_handle) trả nội dung câu lệnh (OUTER APPLY để vẫn giữ dòng nếu không lấy được). Loại phiên hệ thống và chính phiên của truy vấn này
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
```

### Dòng 1683–1700 — `load_active_requests()`

```python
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
            elapsed_seconds=float(elapsed_ms or 0) / 1000.0,    # ◄ mili giây -> giây
            remaining_seconds=float(remaining_ms or 0) / 1000.0,
            blocking_session_id=int(blocker or 0), wait_type=str(wait_type or ""),
            login=str(login or ""), host=str(host or ""), program=str(program or ""),
            text=mask_secrets(" ".join(str(text or "").split()))))    # ◄ gộp khoảng trắng rồi che mật khẩu trong câu lệnh đang chạy
    return requests
```

### Dòng 1703–1726 — Ba truy vấn cho Dashboard

```python
# ---------------------------------------------------------------------------
# Số liệu cho trang Dashboard
# ---------------------------------------------------------------------------

# ◄ số bản sao lưu và tổng dung lượng theo từng ngày và loại, trong N ngày gần nhất (CAST ... AS date cắt bỏ phần giờ)
_DASHBOARD_DAILY_SQL = f"""
SELECT CAST(bs.backup_finish_date AS date), bs.type, COUNT(*),
       SUM(CAST(COALESCE(bs.compressed_backup_size, bs.backup_size, 0) AS float))
FROM msdb.dbo.backupset AS bs
WHERE bs.backup_finish_date >= DATEADD(DAY, -?, CAST(GETDATE() AS date)) AND {_SERVER_FILTER}
GROUP BY CAST(bs.backup_finish_date AS date), bs.type;
"""
# ◄ số bản sao lưu theo loại trong 24 giờ qua (cho biểu đồ tròn)
_DASHBOARD_LAST_DAY_SQL = f"""
SELECT bs.type, COUNT(*)
FROM msdb.dbo.backupset AS bs
WHERE bs.backup_finish_date >= DATEADD(HOUR, -24, GETDATE()) AND {_SERVER_FILTER}
GROUP BY bs.type;
"""
# ◄ N bản sao lưu gần nhất (kèm cờ copy-only và dung lượng) cho bảng "hoạt động gần đây"
_DASHBOARD_RECENT_SQL = f"""
SELECT TOP (?) bs.backup_finish_date, bs.database_name, bs.type, bs.is_copy_only,
       CAST(COALESCE(bs.compressed_backup_size, bs.backup_size, 0) AS float)
FROM msdb.dbo.backupset AS bs
WHERE {_SERVER_FILTER}
ORDER BY bs.backup_finish_date DESC;
"""
```

### Dòng 1729–1762 — `load_dashboard_data()`: số bản theo ngày và biểu đồ tròn

```python
def load_dashboard_data(sql: SqlServerSession, days: int = 12, recent: int = 18) -> Dict[str, Any]:
    """
    Số liệu THẬT cho trang Dashboard, cùng cấu trúc với dữ liệu minh họa của trang:
    cards, bar_series, line_series, recent_jobs (+ nhãn trục, dữ liệu biểu đồ tròn, ghi chú nguồn).
    """
    days = max(3, min(60, int(days)))
    notes: List[str] = []
    today = dt.date.today()
    dates = [today - dt.timedelta(days=offset) for offset in range(days - 1, -1, -1)]    # ◄ danh sách ngày từ cũ đến mới, ngày cuối là hôm nay

    # Trung bình trượt 7 ngày cần thêm 6 ngày dữ liệu phía trước
    per_day: Dict[dt.date, int] = {}                # ◄ số bản sao lưu theo ngày
    bytes_last_week = 0.0
    week_ago = today - dt.timedelta(days=6)
    for day, _backup_type, count, total_bytes in sql.query(_DASHBOARD_DAILY_SQL, (days + 6,),
                                                           query_timeout=120):
        if isinstance(day, dt.datetime):            # ◄ đảm bảo `day` luôn là date dù driver trả datetime hay chuỗi
            day = day.date()
        elif isinstance(day, str):
            day = dt.date.fromisoformat(day[:10])
        per_day[day] = per_day.get(day, 0) + int(count or 0)
        if day >= week_ago:
            bytes_last_week += float(total_bytes or 0.0)    # ◄ cộng dung lượng 7 ngày gần nhất

    bars = [per_day.get(day, 0) for day in dates]   # ◄ dữ liệu cột: số bản mỗi ngày
    line = []
    for day in dates:
        window = [per_day.get(day - dt.timedelta(days=offset), 0) for offset in range(7)]    # ◄ 7 ngày kết thúc ở `day`
        line.append(round(sum(window) / 7))         # ◄ đường trung bình trượt 7 ngày

    last_day = {str(backup_type): int(count or 0)
                for backup_type, count in sql.query(_DASHBOARD_LAST_DAY_SQL, query_timeout=60)}
    pie = [("FULL", last_day.get("D", 0)), ("DIFF", last_day.get("I", 0)),
           ("LOG", last_day.get("L", 0))]           # ◄ biểu đồ tròn chỉ gồm ba loại chính
```

### Dòng 1764–1784 — `load_dashboard_data()`: hoạt động gần đây và sao lưu thất bại

```python
    jobs: List[Dict[str, Any]] = []
    for finished, database, backup_type, copy_only, size_bytes in \
            sql.query(_DASHBOARD_RECENT_SQL, (max(1, int(recent)),), query_timeout=60):
        type_name = BACKUP_TYPE_NAMES.get(str(backup_type or ""), str(backup_type or ""))
        jobs.append({"when": format_moment(finished), "db": str(database or ""),
                     "type": type_name + (" (copy)" if copy_only else ""), "status": "OK",
                     "size": format_size(size_bytes)})

    # Bản sao lưu thất bại không có trong msdb: đọc thêm từ nhật ký lỗi (nếu tài khoản được phép)
    failures: Optional[int]                         # ◄ chỉ khai báo kiểu; None nghĩa là không đếm được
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
    jobs.sort(key=lambda job: job["when"], reverse=True)    # ◄ trộn bản thành công và thất bại rồi sắp mới nhất trước (so sánh chuỗi "YYYY-MM-DD HH:MM:SS" cho đúng thứ tự thời gian)
```

### Dòng 1786–1807 — `load_dashboard_data()`: đóng gói kết quả

```python
    user_databases = _try_query(sql, "SELECT COUNT(*) FROM sys.databases WHERE database_id > 4 "
                                     "AND source_database_id IS NULL;")    # ◄ database_id 1-4 là master/tempdb/model/msdb nên phần còn lại là CSDL người dùng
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
        "live": True,                               # ◄ cờ cho `dashboard_frame.py` biết đây là số liệu thật, không phải minh họa
    }
```

**Tóm tắt luồng chạy**
- Giao diện (luồng nền `BasePage.run_async`) mở một `SqlServerSession` rồi gọi một trong các hàm `load_*`; mỗi lần `sql.query`
  mở và đóng một kết nối riêng.
- `load_backup_overview`: `load_server_overview` -> `load_agent_jobs` (nếu có Agent) -> `_load_database_backup_status`
  -> với từng CSDL `_attach_agent_jobs` rồi `assess_backup_status` -> `BackupOverview.summary_lines()` để hiển thị.
- `load_database_health`: bốn truy vấn tùy chọn + một bắt buộc, rồi `assess_database_health` cho từng CSDL.
- `load_job_history`, `load_active_requests`, `read_error_log`, `list_error_logs`, `load_windows_backup_tasks`
  chạy độc lập theo từng tab/nút của trang Giám sát.
- `load_dashboard_data` đóng gói thẻ số, chuỗi dữ liệu biểu đồ và danh sách hoạt động gần đây cho `dashboard_frame.py`.
- Mọi lỗi của truy vấn tùy chọn không làm hỏng trang: vào `notes` và hiện thành dòng ghi chú.

**Lưu ý khi sửa tệp này**
- Truy vấn mới phải `CAST` các cột `sql_variant`, `datetimeoffset`, `uniqueidentifier` (xem docstring đầu tệp), nếu không
  pyodbc báo lỗi `ODBC SQL type -16/-155`.
- Thứ tự cột trong `SELECT` gắn chặt với phép giải nén `for a, b, c in rows`; thêm/bớt cột phải sửa cả hai chỗ
  (đặc biệt `_JOB_SCHEDULES_SQL` -> `describe_schedule(*row[3:10])` và `_BACKUP_PATTERNS_SQL`).
- Câu lệnh có tham số dùng `?` (pyodbc); riêng `xp_readerrorlog` dựng bằng `quote_literal` nên mọi chuỗi chèn vào đó phải
  đi qua `_literal_or_null`.
- Các hàm `assess_*` thuần và có test; đổi quy tắc ở đó thì cập nhật cả test lẫn các hằng ngưỡng đầu tệp.
- Mọi hàm phải CHỈ ĐỌC: không thêm `EXEC` thủ tục có tác dụng phụ vào tệp này.

