# SQL Agent job, phiên kết nối quản trị và giới hạn kết nối

Ba tệp này là hạ tầng phía dưới của trang sao lưu SQL Server và của lớp truy cập CSDL chính. `sql_server_session.py` giữ thông số kết nối quản trị và mở connection ngắn hạn cho các trang backup/restore/giám sát. `sql_agent_jobs.py` dùng phiên đó để cài thủ tục `usp_BackupDatabase` và các job SQL Server Agent. `db_concurrency.py` là mixin giới hạn số kết nối đồng thời của lớp `MyDatabase` (dùng cho dữ liệu nghiệp vụ của phần mềm, không phải trang backup).

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`src/services/sql_agent_jobs.py`](../../src/services/sql_agent_jobs.py) | 316 | Tạo thủ tục `usp_BackupDatabase`, tạo/xóa/tìm job sao lưu của SQL Server Agent |
| [`src/services/sql_server_session.py`](../../src/services/sql_server_session.py) | 241 | Phiên kết nối quản trị: chuỗi kết nối, mở connection ngắn hạn, dịch lỗi sang tiếng Việt |
| [`src/utils/db_concurrency.py`](../../src/utils/db_concurrency.py) | 250 | Mixin semaphore giới hạn số connection và đo thời gian từng giai đoạn |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-25. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

---

## `src/services/sql_agent_jobs.py`

**Vai trò.** Tạo, xóa và tra cứu ba job sao lưu (FULL, DIFF, LOG) cho một CSDL bằng SQL Server Agent, thay cho Windows Task Scheduler. Người gọi là `src/gui/backup_page/schedule_frame.py` (mục "Lịch Backup"): nút tạo job gọi `create_backup_jobs` (dòng 1340), nút kiểm tra gọi `find_backup_jobs` (dòng 1368), nút xóa gọi `delete_backup_jobs` (dòng 1396), cả ba qua `run_async` nên chạy ở luồng nền. Tệp dựa vào `SqlServerSession` (phiên kết nối), `drain_result_sets`, và `AgentJob`, `describe_schedule`, `load_agent_jobs` của `services/sql_server_monitor.py`. Biểu thức CRON được dịch bằng `cron_to_schtasks_args` của `schedule_frame.py`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng | 1–38 | Giới thiệu và các hằng cấu hình job |
| `BACKUP_PROCEDURE_SQL` | 41–103 | Câu T-SQL tạo thủ tục `usp_BackupDatabase` |
| `AgentSchedule`, `cron_to_agent_schedule` | 106–170 | Dịch CRON sang tham số lịch của Agent |
| `job_names`, `_sql_text`, `backup_step_command` | 173–200 | Tên job và lệnh của bước job |
| `JobCreationResult`, `create_backup_jobs` | 203–294 | Tạo (lại) các job trong một giao dịch |
| `delete_backup_jobs`, `find_backup_jobs` | 297–316 | Xóa job và đọc tình trạng job |

### Dòng 1–20 — Docstring đầu tệp

```python
"""
Tạo / xóa / kiểm tra JOB SAO LƯU của SQL Server Agent cho một cơ sở dữ liệu.

Đây là cách lập lịch sao lưu thay thế cho Windows Task Scheduler (mục "Lịch Backup" > "Tạo schtasks"),
dùng khi máy chủ SQL Server CÓ SQL Server Agent (bản Standard / Enterprise / Developer; bản Express
không có Agent).

So với tác vụ Windows:
  - Không cần tài khoản/mật khẩu Windows, không cần sqlcmd hay script PS1: job chạy BÊN TRONG SQL Server.
  - Lịch sử chạy nằm trong msdb (xem ở mục "Giám sát" > "Lịch sử job" hoặc trong SSMS).
  - Tệp backup do TÀI KHOẢN DỊCH VỤ SQL Server ghi -> tài khoản đó phải có quyền ghi vào thư mục đích.
  - Agent không chạy bù lượt bị lỡ khi máy chủ tắt (máy chủ thường bật liên tục nên ít khi là vấn đề).

Mỗi CSDL có 3 job:  BK_FULL_<CSDL>, BK_DIFF_<CSDL>, BK_LOG_<CSDL>.
Mỗi job có MỘT bước T-SQL gọi thủ tục master.dbo.usp_BackupDatabase (tạo ở lần đầu, xem
BACKUP_PROCEDURE_SQL bên dưới) và MỘT lịch được dịch từ biểu thức CRON mà người dùng nhập.

Mọi hàm có truy vấn ở đây đều CHẶN (gọi mạng) -> chỉ gọi trong luồng nền (BasePage.run_async).
Toàn bộ câu lệnh SQL tạo thủ tục và job nằm trong tệp này, không có script riêng để chạy tay trong SSMS.
"""
```

**Vì sao viết như vậy.** Docstring nêu rõ hai điều quan trọng: bản Express của SQL Server không có Agent nên tính năng này vô dụng ở đó, và tệp backup do tài khoản dịch vụ SQL Server ghi chứ không phải người dùng Windows đang chạy phần mềm.

### Dòng 21–38 — Import và hằng cấu hình job

```python
from __future__ import annotations  # ◄ Cho phép dùng chú thích kiểu kiểu mới ở mọi phiên bản Python 3.x

from dataclasses import dataclass, field  # ◄ `dataclass` và `field` tạo lớp dữ liệu gọn
from typing import Dict, List, Optional  # ◄ Kiểu dùng khi khai báo hàm

# ◄ Kiểu mô tả một job, hàm mô tả lịch bằng tiếng Việt và hàm đọc danh sách job từ máy chủ
from services.sql_server_monitor import AgentJob, describe_schedule, load_agent_jobs
# ◄ Lớp phiên kết nối và hàm đọc hết kết quả của lệnh
from services.sql_server_session import SqlServerSession, drain_result_sets

# Ba loại sao lưu, theo thứ tự hiển thị. Giá trị là tên thư mục con/tham số @Type của thủ tục.
# ◄ Ba loại backup theo thứ tự hiển thị; cũng là giá trị tham số `@Type` của thủ tục
BACKUP_TYPES = ("FULL", "DIFF", "LOG")

# Tên nhóm (category) có sẵn trong msdb dành cho job bảo trì CSDL
JOB_CATEGORY = "Database Maintenance"  # ◄ Nhóm job có sẵn của SQL Server cho việc bảo trì CSDL
# Đánh dấu trong phần mô tả job để biết job do phần mềm này tạo
# ◄ Chuỗi mô tả gắn vào job để nhận ra job do phần mềm tạo
JOB_DESCRIPTION = "Sao lưu tự động - tạo bởi phần mềm (mục Lịch Backup)"
# Số lần tự thử lại khi một lượt sao lưu lỗi, và khoảng cách giữa hai lần thử (phút)
JOB_RETRY_ATTEMPTS = 2  # ◄ Số lần Agent tự thử lại bước job khi lỗi
JOB_RETRY_INTERVAL_MINUTES = 5  # ◄ Khoảng cách giữa hai lần thử, tính bằng phút
```

### Dòng 41–58 — T-SQL `usp_BackupDatabase`: khai báo thủ tục

```python
# ---------------------------------------------------------------------------
# 1. Thủ tục sao lưu dùng chung (được tạo trong master ở lần tạo job đầu tiên)
# ---------------------------------------------------------------------------
# Làm đúng việc của script Backup-Db.ps1:
#   tệp ra: <BasePath>\<CSDL>\<Full|Diff|Log>\<yyyyMMdd>\<CSDL>_<LOẠI>_<HHmmss>_<n>.<bak|dif|trn>
#   có CHECKSUM, nén khi bản SQL Server hỗ trợ, chia nhiều tệp (stripes), kiểm tra lại bản FULL.
# "CREATE OR ALTER" nên chạy lại nhiều lần không lỗi (cần SQL Server 2016 SP1 trở lên).
# ◄ Hằng chuỗi thô chứa câu T-SQL; mở đầu bằng xuống dòng nên `CREATE` là lệnh đầu của lô
BACKUP_PROCEDURE_SQL = r"""
-- ◄ `CREATE OR ALTER` tạo mới hoặc ghi đè thủ tục cũ nên chạy lặp lại không lỗi (cần SQL Server 2016 SP1 trở lên)
CREATE OR ALTER PROCEDURE dbo.usp_BackupDatabase
    @Database sysname,  -- ◄ Tên CSDL cần sao lưu (`sysname` là kiểu tên đối tượng của SQL Server)
    @BasePath nvarchar(200),  -- ◄ Thư mục gốc chứa các tệp backup
    @Type     varchar(4),          -- FULL | DIFF | LOG  -- ◄ Loại backup, chỉ nhận FULL, DIFF hoặc LOG
    -- ◄ Số tệp chia nhỏ (stripes); mặc định 1
    @Stripes  int = 1,             -- số tệp chia nhỏ bản sao lưu (1..64)
    -- ◄ Cờ kiểm tra lại bản backup bằng RESTORE VERIFYONLY; mặc định tắt
    @Verify   bit = 0              -- 1 = RESTORE VERIFYONLY sau khi sao lưu
AS
BEGIN  -- ◄ Mở thân thủ tục
    SET NOCOUNT ON;  -- ◄ `NOCOUNT ON` bỏ thông báo "n dòng bị ảnh hưởng", giảm kết quả phụ
    SET XACT_ABORT ON;  -- ◄ `XACT_ABORT ON` bất kỳ lỗi runtime nào cũng hủy giao dịch hiện tại và dừng lô
```

### Dòng 60–78 — T-SQL: kiểm tra đầu vào và dựng đường dẫn thư mục

```python
    IF DB_ID(@Database) IS NULL  -- ◄ `DB_ID` trả `NULL` nếu CSDL không tồn tại
        -- ◄ `THROW 50001, ...` ném lỗi tùy biến mã 50001 (mã người dùng bắt đầu từ 50000)
        THROW 50001, N'CSDL không tồn tại.', 1;
    IF @Type NOT IN ('FULL', 'DIFF', 'LOG')  -- ◄ Loại backup phải thuộc ba giá trị cho phép
        THROW 50002, N'@Type phải là FULL, DIFF hoặc LOG.', 1;
    IF @Stripes NOT BETWEEN 1 AND 64  -- ◄ Số stripes phải từ 1 đến 64 (giới hạn của BACKUP là 64 thiết bị)
        THROW 50003, N'@Stripes phải từ 1 đến 64.', 1;
    -- ◄ Backup LOG không thực hiện được khi CSDL ở recovery SIMPLE; `DATABASEPROPERTYEX(..., 'Recovery')` cho biết mô hình hiện tại
    IF @Type = 'LOG' AND CAST(DATABASEPROPERTYEX(@Database, 'Recovery') AS nvarchar(20)) = N'SIMPLE'
        THROW 50004, N'CSDL đang ở recovery SIMPLE nên không sao lưu LOG được.', 1;

    DECLARE @now    datetime     = GETDATE();  -- ◄ Thời điểm bắt đầu, dùng chung cho tên thư mục và tên tệp
    -- ◄ Tên thư mục con theo loại: Full, Diff hoặc Log
    DECLARE @folder nvarchar(4)  = CASE @Type WHEN 'FULL' THEN N'Full' WHEN 'DIFF' THEN N'Diff' ELSE N'Log' END;
    -- ◄ Đuôi tệp: `bak` cho full, `dif` cho differential, `trn` cho log
    DECLARE @ext    nvarchar(3)  = CASE @Type WHEN 'FULL' THEN N'bak'  WHEN 'DIFF' THEN N'dif'  ELSE N'trn' END;
    -- ◄ Giờ dạng `HHmmss`: kiểu chuyển đổi 108 cho `hh:mi:ss`, rồi bỏ dấu `:`
    DECLARE @stamp  nvarchar(6)  = REPLACE(CONVERT(nchar(8), @now, 108), N':', N'');
    DECLARE @dir    nvarchar(400) =  -- ◄ Thư mục đích:
        -- ◄ `<BasePath>` thêm `\` nếu chưa có
        @BasePath + CASE WHEN RIGHT(@BasePath, 1) = N'\' THEN N'' ELSE N'\' END
        -- ◄ `\<CSDL>\<Full|Diff|Log>\<yyyyMMdd>`; kiểu 112 cho `yyyymmdd`
        + @Database + N'\' + @folder + N'\' + CONVERT(nchar(8), @now, 112);

    -- BACKUP không tự tạo thư mục
    -- ◄ `xp_create_subdir` (thủ tục mở rộng) tạo cả chuỗi thư mục con nếu thiếu
    EXEC master.dbo.xp_create_subdir @dir;
```

### Dòng 80–103 — T-SQL: dựng danh sách tệp, chạy BACKUP, kiểm tra lại

```python
    -- ◄ `@disks` sẽ chứa phần `DISK = N'...', DISK = N'...'`; `@i` là bộ đếm stripes
    DECLARE @disks nvarchar(max) = N'', @i int = 1;
    WHILE @i <= @Stripes  -- ◄ Lặp từ 1 đến số stripes
    BEGIN
        -- ◄ Từ tệp thứ hai trở đi, thêm dấu phẩy ngăn cách
        SET @disks += CASE WHEN @i > 1 THEN N', ' ELSE N'' END
            -- ◄ Tên tệp `<đường dẫn>\<CSDL>_<LOẠI>_<HHmmss>_<n>.<đuôi>`; dấu `'` trong đường dẫn được nhân đôi để nằm an toàn trong chuỗi
            + N'DISK = N''' + REPLACE(@dir + N'\' + @Database + N'_' + @Type + N'_' + @stamp + N'_'
                                      + CAST(@i AS nvarchar(3)) + N'.' + @ext, N'''', N'''''') + N'''';
        SET @i += 1;  -- ◄ Tăng bộ đếm
    END;

    DECLARE @sql nvarchar(max) =  -- ◄ `@sql` là câu BACKUP hoàn chỉnh dạng chuỗi, chạy bằng SQL động
        -- ◄ LOG dùng `BACKUP LOG`, loại khác dùng `BACKUP DATABASE`
        CASE WHEN @Type = 'LOG' THEN N'BACKUP LOG ' ELSE N'BACKUP DATABASE ' END
        -- ◄ `QUOTENAME` bọc tên CSDL trong `[]`; `CHECKSUM` kiểm tra trang; `STATS = 10` báo tiến độ mỗi 10%
        + QUOTENAME(@Database) + N' TO ' + @disks + N' WITH CHECKSUM, STATS = 10'
        + CASE WHEN @Type = 'DIFF' THEN N', DIFFERENTIAL' ELSE N'' END  -- ◄ DIFF thêm `DIFFERENTIAL`
        -- ◄ Thêm `COMPRESSION` trừ khi `EngineEdition = 4` (Express không hỗ trợ nén)
        + CASE WHEN CAST(SERVERPROPERTY('EngineEdition') AS int) <> 4 THEN N', COMPRESSION' ELSE N'' END
        + N';';
    EXEC sys.sp_executesql @sql;  -- ◄ `sp_executesql` chạy câu lệnh vừa dựng

    IF @Verify = 1  -- ◄ Chỉ kiểm tra lại khi `@Verify = 1`
    BEGIN
        -- ◄ `RESTORE VERIFYONLY` đọc lại tệp backup và kiểm tra checksum mà không khôi phục
        SET @sql = N'RESTORE VERIFYONLY FROM ' + @disks + N' WITH CHECKSUM;';
        EXEC sys.sp_executesql @sql;  -- ◄ Chạy bằng SQL động
    END;
END;
"""
```

**Ý nghĩa SQL.** Với CSDL `Docker`, thư mục gốc `D:\Backup`, loại `FULL`, 2 stripes, thủ tục tạo thư mục `D:\Backup\Docker\Full\20261225` rồi chạy `BACKUP DATABASE [Docker] TO DISK = N'...Docker_FULL_083000_1.bak', DISK = N'...Docker_FULL_083000_2.bak' WITH CHECKSUM, STATS = 10, COMPRESSION;`. Tên tệp chỉ khác nhau theo giây, không có `INIT`: hai lần chạy trùng giây sẽ ghi nối vào cùng tệp (hiếm khi xảy ra vì mỗi job chạy theo lịch riêng).

### Dòng 106–133 — `AgentSchedule`: lịch của Agent dạng dữ liệu

```python
# ---------------------------------------------------------------------------
# 2. Dịch biểu thức CRON sang lịch của SQL Server Agent
# ---------------------------------------------------------------------------

# ◄ `@dataclass(frozen=True)`: tự sinh `__init__`, và `frozen` làm đối tượng bất biến, không sửa được sau khi tạo
@dataclass(frozen=True)
class AgentSchedule:  # ◄ Lớp giữ các tham số của `sp_add_jobschedule`
    """
    Các tham số lịch của msdb.dbo.sp_add_jobschedule.

    freq_type      : 4 = hằng ngày, 8 = hằng tuần, 16 = hằng tháng
    freq_interval  : hằng ngày -> mỗi N ngày; hằng tuần -> các thứ (cộng bit: CN=1, T2=2, T3=4, T4=8,
                     T5=16, T6=32, T7=64); hằng tháng -> ngày trong tháng (1..31)
    subday_type    : 1 = chạy một lần lúc start_time; 4 = lặp mỗi `subday_interval` phút
    recurrence     : hằng tuần/tháng -> mỗi N tuần/tháng (luôn 1 ở đây)
    start_time     : giờ bắt đầu dạng số HHMMSS (ví dụ 3000 = 00:30:00, 233000 = 23:30:00)
    """
    freq_type: int  # ◄ Loại tần suất: 4 hằng ngày, 8 hằng tuần, 16 hằng tháng
    freq_interval: int  # ◄ Giá trị đi kèm tùy loại (xem docstring)
    subday_type: int = 1  # ◄ 1 = chạy một lần lúc `start_time`; 4 = lặp mỗi N phút
    subday_interval: int = 0  # ◄ Số phút giữa hai lượt khi `subday_type` là 4
    recurrence: int = 0  # ◄ Cứ N tuần/tháng một lần
    start_time: int = 0  # ◄ Giờ bắt đầu dạng số HHMMSS

    @property  # ◄ `@property` biến phương thức thành thuộc tính chỉ đọc
    def description(self) -> str:  # ◄ Mô tả bằng tiếng Việt cho giao diện
        """Mô tả tiếng Việt, ví dụ "Hằng tuần vào Chủ nhật lúc 00:00"."""
        # ◄ Gọi `describe_schedule` của `sql_server_monitor.py`
        return describe_schedule(self.freq_type, self.freq_interval, self.subday_type,
                                 self.subday_interval, 0, self.recurrence, self.start_time)
```

### Dòng 136–156 — `cron_to_agent_schedule()`: đọc CRON

```python
# Bit của từng thứ trong tuần theo quy ước của SQL Server Agent
# ◄ Bit của từng thứ trong tuần: Agent cộng bit các ngày được chọn thành một số
_WEEKDAY_BITS = {"SUN": 1, "MON": 2, "TUE": 4, "WED": 8, "THU": 16, "FRI": 32, "SAT": 64}


def cron_to_agent_schedule(expression: str) -> AgentSchedule:  # ◄ Dịch CRON sang `AgentSchedule`
    """
    Dịch biểu thức CRON (5 trường) sang lịch của SQL Server Agent.
    Dùng chung bộ phân tích CRON với tác vụ Windows nên hỗ trợ đúng các mẫu như mục "Lịch Backup":
      */N * * * *   -> hằng ngày, lặp mỗi N phút (khác Task Scheduler: Agent tự lặp cả ngày,
                       không phụ thuộc lượt đầu tiên lúc nửa đêm)
      M H * * *     -> hằng ngày lúc H:M
      M H * * D     -> hằng tuần vào các thứ D lúc H:M
      M H DOM * *   -> hằng tháng vào ngày DOM lúc H:M
    Ném ValueError (thông báo tiếng Việt) nếu mẫu không được hỗ trợ.
    """
    # Nạp trễ để tránh vòng import (schedule_frame thuộc tầng giao diện)
    # ◄ Nạp trễ (import trong hàm) để tránh vòng import với lớp giao diện
    from gui.backup_page.schedule_frame import cron_to_schtasks_args  # pylint: disable=import-outside-toplevel

    # ◄ Dùng chung bộ phân tích CRON với tác vụ Windows; kết quả là từ điển có khóa `type`, `st` và các khóa khác
    parsed = cron_to_schtasks_args(expression)
    # ◄ `st` có dạng `"HH:MM"`; tách ra hai số nguyên
    hour, minute = (int(part) for part in parsed["st"].split(":"))
    # ◄ Đổi sang số HHMMSS, ví dụ 02:30 thành 23000
    start_time = hour * 10000 + minute * 100            # HHMMSS
```

### Dòng 158–170 — `cron_to_agent_schedule()`: ánh xạ từng loại

```python
    if parsed["type"] == "MINUTE":  # ◄ Mẫu `*/N * * * *`
        # Bắt đầu từ 00:00 và lặp mỗi N phút suốt cả ngày
        # ◄ Hằng ngày (`freq_type=4`), lặp mỗi N phút (`subday_type=4`)
        return AgentSchedule(freq_type=4, freq_interval=1, subday_type=4,
                             # ◄ Lấy N từ khóa `mo`; bắt đầu từ 00:00
                             subday_interval=int(parsed["mo"]), start_time=0)
    if parsed["type"] == "DAILY":  # ◄ Mẫu một lần mỗi ngày
        # ◄ Hằng ngày, chạy một lần lúc `start_time`
        return AgentSchedule(freq_type=4, freq_interval=1, start_time=start_time)
    if parsed["type"] == "WEEKLY":  # ◄ Mẫu theo thứ trong tuần
        # ◄ Cộng bit các thứ; ví dụ `SUN,MON` thành 1 + 2 = 3
        days = sum(_WEEKDAY_BITS[name] for name in parsed["dlist"].split(","))
        # ◄ Hằng tuần (`freq_type=8`), mỗi 1 tuần
        return AgentSchedule(freq_type=8, freq_interval=days, recurrence=1, start_time=start_time)
    if parsed["type"] == "MONTHLY":  # ◄ Mẫu theo ngày trong tháng
        # ◄ Hằng tháng (`freq_type=16`), `freq_interval` là ngày trong tháng
        return AgentSchedule(freq_type=16, freq_interval=int(parsed["dom"]), recurrence=1,
                             start_time=start_time)
    raise ValueError("Không hỗ trợ loại CRON này.")  # ◄ Các mẫu còn lại không hỗ trợ
```

### Dòng 173–184 — `job_names()` và `_sql_text()`

```python
# ---------------------------------------------------------------------------
# 3. Tên job và lệnh của bước job
# ---------------------------------------------------------------------------

def job_names(database: str) -> Dict[str, str]:  # ◄ Ba tên job cho một CSDL
    """Tên 3 job của một CSDL: {"FULL": "BK_FULL_<CSDL>", "DIFF": ..., "LOG": ...}."""
    # ◄ Từ điển `{"FULL": "BK_FULL_<CSDL>", ...}`
    return {backup_type: f"BK_{backup_type}_{database}" for backup_type in BACKUP_TYPES}


def _sql_text(value: str) -> str:  # ◄ Tạo hằng chuỗi Unicode an toàn
    """Hằng chuỗi Unicode N'...' an toàn (nhân đôi dấu nháy đơn)."""
    # ◄ Nhân đôi dấu `'` để không thoát khỏi chuỗi (chống SQL injection)
    return "N'" + str(value).replace("'", "''") + "'"
```

### Dòng 187–200 — `backup_step_command()`: câu lệnh của bước job

```python
# ◄ Dựng câu T-SQL mà Agent sẽ chạy mỗi lượt
def backup_step_command(database: str, base_path: str, backup_type: str, stripes: int) -> str:
    """
    Lệnh T-SQL của bước job, ví dụ:
      EXEC master.dbo.usp_BackupDatabase @Database = N'Docker', @BasePath = N'D:\\Backup',
           @Type = 'FULL', @Stripes = 2, @Verify = 1;
    Chỉ bản FULL được kiểm tra lại bằng RESTORE VERIFYONLY (giống script PS1).
    """
    if backup_type not in BACKUP_TYPES:  # ◄ Chặn loại backup lạ
        raise ValueError(f"Loại sao lưu không hợp lệ: {backup_type}")  # ◄ Báo lỗi rõ cho người gọi
    stripes = max(1, min(64, int(stripes)))  # ◄ Ép số stripes vào khoảng 1..64
    verify = 1 if backup_type == "FULL" else 0  # ◄ Chỉ bản FULL được kiểm tra lại
    # ◄ Nối câu lệnh `EXEC master.dbo.usp_BackupDatabase ...`
    return (f"EXEC master.dbo.usp_BackupDatabase @Database = {_sql_text(database)}, "
            # ◄ `@Type` được ghép trực tiếp nhưng đã kiểm tra thuộc ba giá trị cố định
            f"@BasePath = {_sql_text(base_path)}, @Type = '{backup_type}', "
            f"@Stripes = {stripes}, @Verify = {verify};")
```

**Ý nghĩa SQL.** Kết quả có dạng `EXEC master.dbo.usp_BackupDatabase @Database = N'Docker', @BasePath = N'D:\Backup', @Type = 'FULL', @Stripes = 2, @Verify = 1;`. Chuỗi này được truyền cho `sp_add_jobstep` như văn bản của bước job; Agent sẽ chạy nó theo lịch, trong ngữ cảnh CSDL `master`.

### Dòng 203–212 — `JobCreationResult`

```python
# ---------------------------------------------------------------------------
# 4. Thao tác với SQL Server (chạy trong luồng nền)
# ---------------------------------------------------------------------------

@dataclass  # ◄ `@dataclass` thường (không frozen) vì danh sách bên trong sẽ được thêm dần
class JobCreationResult:  # ◄ Kết quả của một lần tạo job
    """Kết quả create_backup_jobs(): job đã tạo và job bị bỏ qua (kèm lý do)."""
    # ◄ Tên các job đã tạo; `default_factory=list` tạo danh sách mới cho mỗi đối tượng (tránh dùng chung một danh sách)
    created: List[str] = field(default_factory=list)
    skipped: Dict[str, str] = field(default_factory=dict)  # ◄ Tên job bị bỏ qua và lý do

```

### Dòng 214–228 — `create_backup_jobs()`: chữ ký, tài liệu, khởi tạo

```python
# ◄ Hàm chính, chạy ở luồng nền
def create_backup_jobs(sql: SqlServerSession, database: str, base_path: str, stripes: int,
                       schedules: Dict[str, AgentSchedule]) -> JobCreationResult:
    """
    Tạo (hoặc tạo lại) các job sao lưu của `database`.

    - schedules: {"FULL": AgentSchedule, ...}; loại nào không có trong dict thì không tạo job.
    - CSDL ở recovery SIMPLE: KHÔNG tạo job LOG (SQL Server không cho sao lưu LOG) và xóa job LOG cũ
      nếu có; lý do được ghi vào `skipped`.
    - Job cũ cùng tên bị xóa trước rồi tạo lại -> bấm nhiều lần không sinh job trùng.
    - Mọi lệnh tạo job chạy trong MỘT giao dịch (transaction): lỗi ở bước nào thì không job nào bị
      tạo dở dang.
    Cần quyền sysadmin (tạo thủ tục trong master và job thuộc sở hữu của sa).
    """
    result = JobCreationResult()  # ◄ Đối tượng kết quả
    names = job_names(database)  # ◄ Bảng tên job
```

### Dòng 230–243 — Bước 0 và bước 1: kiểm tra CSDL và cài thủ tục

```python
    # Bước 0: kiểm tra CSDL có tồn tại và đang ở recovery model nào  # ◄ Bước 0
    # ◄ `DATABASEPROPERTYEX(?, 'Recovery')` trả `FULL`/`SIMPLE`/`BULK_LOGGED`, hoặc `NULL` khi CSDL không tồn tại
    rows = sql.query("SELECT CAST(DATABASEPROPERTYEX(?, 'Recovery') AS nvarchar(20));", (database,))
    recovery = rows[0][0] if rows else None  # ◄ `rows[0][0]` là giá trị ô đầu
    if recovery is None:  # ◄ Không có giá trị thì CSDL không tồn tại
        raise ValueError(f"Không tìm thấy CSDL [{database}] trên máy chủ.")  # ◄ Báo lỗi cho người gọi
    schedules = dict(schedules)  # ◄ Sao chép từ điển để không sửa dữ liệu của người gọi
    if recovery == "SIMPLE" and "LOG" in schedules:  # ◄ CSDL SIMPLE mà người dùng đặt lịch LOG
        schedules.pop("LOG")  # ◄ Bỏ job LOG khỏi danh sách tạo
        # ◄ Ghi lý do bỏ qua
        result.skipped[names["LOG"]] = ("CSDL đang ở recovery SIMPLE nên không sao lưu LOG được "
                                        "(đổi sang FULL ở mục Database > Recovery Model nếu cần)")

    # Bước 1: tạo/cập nhật thủ tục sao lưu trong master (ngoài giao dịch: CREATE PROCEDURE phải là
    # lệnh duy nhất của batch)
    # ◄ Tạo hoặc cập nhật thủ tục trong `master` bằng một connection riêng, tự động commit; timeout 60 giây
    sql.execute(BACKUP_PROCEDURE_SQL, database="master", query_timeout=60)
```

### Dòng 245–257 — Mở giao dịch trong msdb

```python
    created = result.created  # ◄ Tên ngắn của danh sách job đã tạo
    # ◄ Mở connection tới `msdb` với `autocommit=False`: mọi lệnh nằm trong MỘT giao dịch
    with sql.connect(database="msdb", autocommit=False, query_timeout=60) as connection:
        cursor = connection.cursor()  # ◄ Cursor dùng chung cho cả giao dịch

        def run(statement: str, *params) -> None:  # ◄ Hàm con chạy một lệnh
            """Chạy một lệnh trong giao dịch và đọc hết kết quả (để lỗi được báo ngay tại đây)."""
            cursor.execute(statement, params)  # ◄ Truyền tham số `?` dạng tuple
            drain_result_sets(cursor)  # ◄ Đọc hết kết quả để mọi lỗi được ném ngay tại đây

        try:  # ◄ Bắt đầu khối bảo vệ giao dịch
            # Chủ sở hữu job là tài khoản sa (SID 0x01) để job vẫn chạy khi người tạo rời công ty
            # ◄ `SUSER_SNAME(0x01)` trả tên đăng nhập của login có SID 0x01, chính là `sa` (dù được đổi tên)
            cursor.execute("SELECT SUSER_SNAME(0x01);")
            owner = cursor.fetchone()[0]  # ◄ Lấy tên chủ sở hữu
```

### Dòng 259–288 — Vòng lặp tạo từng job

```python
            for backup_type in BACKUP_TYPES:  # ◄ Lần lượt FULL, DIFF, LOG
                name = names[backup_type]  # ◄ Tên job
                schedule = schedules.get(backup_type)  # ◄ Lịch của loại này; `None` nếu không tạo

                # Xóa job cũ cùng tên (kèm lịch không còn dùng) nếu có
                # ◄ Đếm job cùng tên trong bảng `msdb.dbo.sysjobs`
                cursor.execute("SELECT COUNT(*) FROM msdb.dbo.sysjobs WHERE name = ?;", (name,))
                if cursor.fetchone()[0]:  # ◄ Có job cũ
                    # ◄ `sp_delete_job` xóa job; `@delete_unused_schedule = 1` xóa luôn lịch không còn job nào dùng
                    run("EXEC msdb.dbo.sp_delete_job @job_name = ?, @delete_unused_schedule = 1;", name)
                if schedule is None:  # ◄ Loại này không cần tạo (đã xóa job cũ rồi)
                    # ◄ Bỏ qua phần tạo
                    continue        # Loại này không tạo (ví dụ LOG khi recovery SIMPLE)

                # Job
                # ◄ `sp_add_job` tạo job, bật sẵn, chủ sở hữu là `sa`, nhóm "Database Maintenance", kèm mô tả
                run("EXEC msdb.dbo.sp_add_job @job_name = ?, @enabled = 1, @owner_login_name = ?, "
                    "@category_name = ?, @description = ?;",
                    name, owner, JOB_CATEGORY, JOB_DESCRIPTION)  # ◄ Tham số theo đúng thứ tự dấu `?`
                # Bước duy nhất của job: gọi thủ tục sao lưu
                # ◄ `sp_add_jobstep` thêm một bước T-SQL tên "Backup", chạy trong CSDL `master`
                run("EXEC msdb.dbo.sp_add_jobstep @job_name = ?, @step_name = N'Backup', "
                    "@subsystem = N'TSQL', @database_name = N'master', @command = ?, "
                    # ◄ Số lần thử lại và khoảng cách giữa các lần
                    "@retry_attempts = ?, @retry_interval = ?;",
                    # ◄ `@command` là câu lệnh `EXEC ... usp_BackupDatabase` dựng bởi `backup_step_command`
                    name, backup_step_command(database, base_path, backup_type, stripes),
                    JOB_RETRY_ATTEMPTS, JOB_RETRY_INTERVAL_MINUTES)
                # Lịch chạy (tên lịch trùng tên job cho dễ nhận biết)
                # ◄ `sp_add_jobschedule` gắn lịch cùng tên job: loại tần suất, khoảng, chu kỳ trong ngày, hệ số lặp, giờ bắt đầu
                run("EXEC msdb.dbo.sp_add_jobschedule @job_name = ?, @name = ?, @enabled = 1, "
                    "@freq_type = ?, @freq_interval = ?, @freq_subday_type = ?, "
                    "@freq_subday_interval = ?, @freq_recurrence_factor = ?, @active_start_time = ?;",
                    # ◄ Tham số lịch lấy từ `AgentSchedule`
                    name, name, schedule.freq_type, schedule.freq_interval, schedule.subday_type,
                    schedule.subday_interval, schedule.recurrence, schedule.start_time)
                # Gắn job với máy chủ hiện tại (thiếu bước này job không bao giờ chạy)
                # ◄ `sp_add_jobserver` gắn job vào máy chủ cục bộ; thiếu bước này job không bao giờ chạy
                run("EXEC msdb.dbo.sp_add_jobserver @job_name = ?, @server_name = N'(local)';", name)
                created.append(name)  # ◄ Ghi nhận job đã tạo
```

### Dòng 290–294 — Commit hoặc rollback

```python
            connection.commit()  # ◄ Mọi job tạo thành công thì commit một lần
        except BaseException:  # ◄ Mọi lỗi (kể cả bị ngắt) đều vào đây
            connection.rollback()  # ◄ Hủy cả giao dịch để không còn job tạo dở
            raise  # ◄ Ném lại lỗi cho giao diện hiển thị
    return result  # ◄ Trả kết quả
```

### Dòng 297–316 — `delete_backup_jobs()` và `find_backup_jobs()`

```python
# ◄ Xóa các job sao lưu của một CSDL
def delete_backup_jobs(sql: SqlServerSession, database: str) -> List[str]:
    """Xóa các job sao lưu của `database` (nếu có). Trả về tên các job đã xóa."""
    deleted: List[str] = []  # ◄ Danh sách tên job đã xóa
    for name in job_names(database).values():  # ◄ Duyệt ba tên job
        # ◄ Đếm job cùng tên trong `sysjobs`; `[0][0]` là ô đầu của hàng đầu tiên
        exists = sql.query("SELECT COUNT(*) FROM msdb.dbo.sysjobs WHERE name = ?;", (name,))[0][0]
        if exists:  # ◄ Có job
            # ◄ Xóa job và lịch không còn dùng
            sql.execute("EXEC msdb.dbo.sp_delete_job @job_name = ?, @delete_unused_schedule = 1;",
                        (name,), database="msdb", query_timeout=60)  # ◄ Chạy trong `msdb`, timeout 60 giây
            deleted.append(name)  # ◄ Ghi nhận đã xóa
    return deleted  # ◄ Trả danh sách tên


# ◄ Tra tình trạng job
def find_backup_jobs(sql: SqlServerSession, database: str) -> Dict[str, Optional[AgentJob]]:
    """
    Tình trạng các job sao lưu của `database`: {"FULL": AgentJob hoặc None nếu chưa có, ...}.
    AgentJob cho biết job có bật không, lịch, lần chạy gần nhất/kế tiếp và kết quả.
    """
    names = job_names(database)  # ◄ Ba tên job
    # ◄ Đọc mọi job của Agent rồi lập chỉ mục theo tên
    by_name = {job.name: job for job in load_agent_jobs(sql)}
    # ◄ Trả `AgentJob` hoặc `None` cho từng loại
    return {backup_type: by_name.get(name) for backup_type, name in names.items()}
```

**Tóm tắt luồng chạy**
- Giao diện (`schedule_frame.py`) gọi `cron_to_agent_schedule` cho từng ô CRON để có `AgentSchedule`, rồi `run_async(create_backup_jobs, self.sql, ...)`.
- `create_backup_jobs`: kiểm tra CSDL và recovery model -> cài `usp_BackupDatabase` trong `master` -> mở giao dịch trong `msdb` -> với mỗi loại: xóa job cũ, `sp_add_job`, `sp_add_jobstep`, `sp_add_jobschedule`, `sp_add_jobserver` -> commit.
- Đến giờ, SQL Server Agent chạy `EXEC master.dbo.usp_BackupDatabase ...` và ghi lịch sử vào msdb.
- `find_backup_jobs` và `delete_backup_jobs` chỉ đọc/xóa theo tên `BK_<LOẠI>_<CSDL>`.

**Lưu ý khi sửa tệp này**
- Đổi tên mẫu job (`BK_...`) sẽ làm job cũ không còn được nhận ra để xóa hoặc thay thế.
- Tên job tối đa 128 ký tự: tên CSDL dài gần giới hạn sẽ làm `sp_add_job` lỗi (cả giao dịch bị hủy, thủ tục vẫn đã được cài).
- Thêm tham số vào `usp_BackupDatabase` phải sửa đồng thời `backup_step_command`.

---

## `src/services/sql_server_session.py`

**Vai trò.** Gom mọi việc kết nối SQL Server của nhóm trang backup về một lớp: `SqlServerSession`. `DatabasePage` (`src/gui/database_window.py`, dòng 77) tạo một đối tượng duy nhất `self.sql`; trang "Kết nối" (`connection_frame.py`) gọi `test()` rồi `configure()`; các khung con như `DatabaseAdminFrame`, `ScheduleFrame`, `RestoreFrame`, `MonitorFrame` dùng `self.sql.query/execute/connect`. Tệp còn có các hàm thoát ký tự SQL (`quote_identifier`, `quote_literal`), chuỗi kết nối ODBC và hàm dịch lỗi (`describe_sql_error`) được `connection_frame.py`, `dashboard_frame.py`, `monitor_frame.py`, `schedule_frame.py`, `db_setup_dialog.py` dùng.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, hằng | 1–35 | Giới thiệu, `SYSTEM_DATABASES` |
| `NotConnectedError`, `quote_identifier`, `quote_literal`, `odbc_value` | 38–57 | Lỗi chưa kết nối và các hàm thoát ký tự |
| `SqlConnectionInfo` | 60–83 | Thông số kết nối và chuỗi kết nối ODBC |
| `sql_error_numbers`, `describe_sql_error` | 86–133 | Đọc mã lỗi và diễn giải lỗi tiếng Việt |
| `drain_result_sets` | 136–149 | Đọc hết các result set |
| `SqlServerSession` | 152–241 | Giữ thông số, mở connection, `query`, `execute` |

### Dòng 1–21 — Docstring đầu tệp

```python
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
```

### Dòng 22–35 — Import và hằng CSDL hệ thống

```python
from __future__ import annotations  # ◄ Cho phép dùng chú thích kiểu kiểu mới

import logging  # ◄ Ghi log gỡ lỗi
import re  # ◄ `re` dùng để tìm mã lỗi trong thông báo
import threading  # ◄ `threading` để tạo khóa cho `configure/clear`
from contextlib import contextmanager  # ◄ `contextmanager` biến hàm sinh thành khối `with`
from dataclasses import dataclass, field  # ◄ `dataclass` và `field` cho lớp thông số kết nối
from typing import Any, Iterator, List, Optional, Sequence  # ◄ Kiểu dùng cho chú thích

import pyodbc  # ◄ Thư viện kết nối SQL Server qua ODBC

logger = logging.getLogger(__name__)  # ◄ Logger của module

# ◄ Bốn CSDL hệ thống; `frozenset` bất biến, tìm nhanh; các khung quản trị dùng để loại ra khỏi thao tác
SYSTEM_DATABASES = frozenset({"master", "model", "msdb", "tempdb"})
```

### Dòng 38–57 — Lỗi chưa kết nối và các hàm thoát ký tự

```python
class NotConnectedError(RuntimeError):  # ◄ Lỗi riêng để giao diện nhận ra trường hợp chưa kết nối
    """Chưa kết nối SQL Server (chưa bấm Kết nối ở trang "Kết nối")."""


def quote_identifier(name: str) -> str:  # ◄ Bọc tên đối tượng trong dấu ngoặc vuông
    """Bọc tên đối tượng SQL trong [] và thoát ký tự ] (ví dụ tên CSDL có dấu ngoặc)."""
    return "[" + str(name).replace("]", "]]") + "]"  # ◄ Nhân đôi `]` bên trong tên, đúng quy tắc của T-SQL


def quote_literal(text: str) -> str:  # ◄ Tạo hằng chuỗi Unicode
    """Tạo hằng chuỗi Unicode N'...' an toàn (thoát dấu nháy đơn)."""
    return "N'" + str(text).replace("'", "''") + "'"  # ◄ Nhân đôi `'` bên trong


def odbc_value(value: Any) -> str:  # ◄ Thoát giá trị cho chuỗi kết nối ODBC
    """Bọc giá trị trong {} và thoát dấu } để mật khẩu chứa ; không phá chuỗi kết nối."""
    text = str(value)  # ◄ Ép về chuỗi
    # ◄ Ký tự rỗng `\x00` có thể cắt chuỗi kết nối ở lớp C của trình điều khiển nên bị từ chối
    if "\x00" in text:
        raise ValueError("Giá trị kết nối không hợp lệ")
    # ◄ Bọc trong `{}` và nhân đôi `}`; nhờ đó mật khẩu chứa dấu `;` hay `}` không phá chuỗi kết nối
    return "{" + text.replace("}", "}}") + "}"
```

### Dòng 60–83 — `SqlConnectionInfo`: chuỗi kết nối ODBC

```python
@dataclass(frozen=True)  # ◄ `frozen=True`: đối tượng bất biến, không bị luồng khác sửa lén
class SqlConnectionInfo:
    """Thông số kết nối do người dùng nhập ở trang "Kết nối"."""  # ◄ Docstring
    driver: str  # ◄ Tên ODBC Driver, ví dụ "ODBC Driver 17 for SQL Server"
    server: str  # ◄ Địa chỉ máy chủ hoặc `máy\instance`
    auth_mode: str = "windows"                      # "windows" hoặc "sql"  # ◄ `windows` hoặc `sql`
    username: Optional[str] = None  # ◄ Tên đăng nhập SQL (chỉ dùng khi `auth_mode == "sql"`)
    # ◄ Mật khẩu; `repr=False` để mật khẩu không lộ khi in đối tượng ra log
    password: Optional[str] = field(default=None, repr=False)

    # ◄ Tạo chuỗi kết nối tới một CSDL, mặc định `master`
    def connection_string(self, database: str = "master") -> str:
        """Chuỗi kết nối ODBC tới `database`."""
        parts = [  # ◄ Danh sách các cặp `KHÓA=giá trị`
            f"DRIVER={odbc_value(self.driver)}",  # ◄ Driver
            f"SERVER={odbc_value(self.server)}",  # ◄ Máy chủ
            f"DATABASE={odbc_value(database)}",  # ◄ CSDL đích
        ]
        if self.auth_mode == "sql":  # ◄ Đăng nhập bằng tài khoản SQL
            parts.append(f"UID={odbc_value(self.username or '')}")  # ◄ Thêm tên đăng nhập
            parts.append(f"PWD={odbc_value(self.password or '')}")  # ◄ Thêm mật khẩu
        else:  # ◄ Ngược lại
            parts.append("Trusted_Connection=Yes")  # ◄ Đăng nhập bằng tài khoản Windows hiện tại
        # ◄ Tin cậy chứng chỉ máy chủ (chấp nhận chứng chỉ tự ký, đổi lại không chống được tấn công xen giữa)
        parts.append("TrustServerCertificate=yes")
        # ◄ Tên ứng dụng hiện trong `sys.dm_exec_sessions`, giúp quản trị viên nhận ra kết nối của phần mềm
        parts.append("APP=DucQuanApp.Backup")
        return ";".join(parts) + ";"  # ◄ Nối bằng dấu `;`
```

### Dòng 86–88 — `sql_error_numbers()`

```python
def sql_error_numbers(error: BaseException) -> List[int]:  # ◄ Lấy mã lỗi SQL Server từ thông báo ODBC
    """Các mã lỗi SQL Server (số trong ngoặc đơn) có trong thông báo của trình điều khiển ODBC."""
    # ◄ Tìm mọi số 1 đến 6 chữ số nằm trong ngoặc đơn, ví dụ `(18456)`, rồi đổi sang `int`
    return [int(number) for number in re.findall(r"\((\d{1,6})\)", str(error))]
```

### Dòng 91–116 — `describe_sql_error()`: nhận dạng lỗi (phần 1)

```python
def describe_sql_error(error: BaseException) -> str:  # ◄ Dịch lỗi sang câu tiếng Việt kèm gợi ý
    """
    Diễn giải lỗi kết nối/truy vấn SQL Server thành câu tiếng Việt kèm gợi ý xử lý.
    Thông báo gốc của trình điều khiển (đã rút gọn) được giữ ở cuối để người quản trị tra cứu.
    Thông báo của ODBC không chứa mật khẩu.
    """
    text = str(error)  # ◄ Nội dung thông báo gốc
    lowered = text.lower()  # ◄ Chữ thường để so khớp không phân biệt hoa thường
    state = ""  # ◄ Mã SQLSTATE rỗng ban đầu
    # ◄ Với lỗi `pyodbc.Error`, phần tử đầu của `args` là SQLSTATE
    if isinstance(error, pyodbc.Error) and error.args and isinstance(error.args[0], str):
        state = error.args[0]  # ◄ Gán SQLSTATE
    numbers = set(sql_error_numbers(error))  # ◄ Tập mã lỗi SQL Server

    if 18456 in numbers or "login failed" in lowered:  # ◄ Lỗi đăng nhập 18456
        hint = ("Đăng nhập bị từ chối: sai tên đăng nhập/mật khẩu, tài khoản bị khóa, hoặc máy chủ "
                "chưa bật chế độ đăng nhập bằng tài khoản SQL (Mixed Mode).")
    # ◄ Lỗi không mở được CSDL (4060, 4064)
    elif 4060 in numbers or 4064 in numbers or "cannot open database" in lowered:
        hint = ("Đăng nhập được vào máy chủ nhưng không mở được cơ sở dữ liệu: sai tên cơ sở dữ liệu "
                "hoặc tài khoản chưa được cấp quyền vào cơ sở dữ liệu đó.")
    elif 18488 in numbers or 18487 in numbers:  # ◄ Mật khẩu hết hạn (18487, 18488)
        hint = "Mật khẩu của tài khoản SQL đã hết hạn hoặc bắt buộc phải đổi trước khi đăng nhập."
    elif "certificate" in lowered or "ssl provider" in lowered:  # ◄ Lỗi chứng chỉ SSL
        hint = ("Không xác minh được chứng chỉ của máy chủ. Với máy chủ nội bộ dùng chứng chỉ tự ký, "
                "hãy bật tùy chọn tin cậy chứng chỉ của máy chủ.")
    elif state == "IM002" or "data source name not found" in lowered:  # ◄ `IM002`: không thấy ODBC Driver
        hint = "Không tìm thấy ODBC Driver đã chọn. Hãy cài \"ODBC Driver for SQL Server\" của Microsoft."
```

### Dòng 117–133 — `describe_sql_error()`: các nhánh còn lại và rút gọn thông báo

```python
    # ◄ Nhóm lỗi mạng: SQLSTATE kết nối hoặc timeout, hoặc từ khóa trong thông báo
    elif (state in ("08001", "HYT00", "HYT01", "08S01") or "server was not found" in lowered
          or "timeout" in lowered or "network-related" in lowered or "tcp provider" in lowered
          or "named pipes provider" in lowered):
        # ◄ Hướng dẫn kiểm tra TCP/IP, dịch vụ, Browser, tường lửa
        hint = ("Không kết nối được tới máy chủ. Kiểm tra: tên máy chủ/instance, dịch vụ SQL Server "
                "đang chạy, đã bật TCP/IP, dịch vụ SQL Server Browser (với instance có tên) và tường "
                "lửa (cổng 1433).")
    # ◄ Lỗi thiếu quyền (229, 297, 300)
    elif 229 in numbers or 297 in numbers or 300 in numbers or "permission" in lowered:
        hint = "Tài khoản đang kết nối không đủ quyền thực hiện thao tác này."
    else:  # ◄ Mọi lỗi còn lại
        hint = "Máy chủ SQL trả về lỗi."

    # Rút gọn thông báo gốc: bỏ các tiền tố [..][..] lặp lại của ODBC  # ◄ Chú thích
    # ◄ Bỏ các tiền tố `[Microsoft]`, `[ODBC ...]`, `[SQL Server]` do ODBC thêm vào
    original = re.sub(r"\[(Microsoft|ODBC[^\]]*|SQL Server)\]", "", text)
    original = re.sub(r"\s+", " ", original).strip(" ()'\",")  # ◄ Gộp khoảng trắng và bỏ ký tự dư ở hai đầu
    if len(original) > 260:  # ◄ Thông báo quá dài thì cắt còn 260 ký tự
        original = original[:257] + "..."
    return f"{hint}\nChi tiết: {original}" if original else hint  # ◄ Ghép gợi ý và chi tiết gốc
```

**Vì sao viết như vậy.** Thứ tự các nhánh `if/elif` quan trọng: lỗi đăng nhập (18456) được kiểm tra trước nhánh mạng. Nhánh mạng cũng khớp với `HYT00`/`HYT01` và từ "timeout", nên một truy vấn chạy quá thời gian (query timeout) có thể bị mô tả là "không kết nối được tới máy chủ" dù thực ra đã kết nối.

### Dòng 136–149 — `drain_result_sets()`

```python
def drain_result_sets(cursor) -> None:
    """
    Đọc hết mọi result set của lệnh vừa chạy.
    Với BACKUP/RESTORE, SQL Server trả kết quả theo từng giai đoạn; nếu không đọc hết thì lệnh bị
    hủy giữa chừng (không báo lỗi nhưng cũng không sinh tệp). Lỗi ở giai đoạn sau sẽ được ném ra tại đây.
    """
    while True:  # ◄ Lặp qua từng result set
        try:  # ◄ Khối bắt lỗi khi không có tập kết quả để đọc
            if cursor.description:  # ◄ `cursor.description` khác rỗng nghĩa là lệnh trả về dòng dữ liệu
                cursor.fetchall()  # ◄ Đọc và bỏ đi, để SQL Server chạy tiếp
        # ◄ Phòng hờ: đọc một result set không có dữ liệu sẽ khiến pyodbc ném `ProgrammingError`
        except pyodbc.ProgrammingError:
            pass  # ◄ Bỏ qua
        # ◄ `nextset()` chuyển sang result set kế; hết thì `False`; lỗi ở giai đoạn sau của BACKUP/RESTORE được ném ra tại đây
        if not cursor.nextset():
            break  # ◄ Thoát vòng lặp
```

### Dòng 152–181 — `SqlServerSession`: trạng thái

```python
class SqlServerSession:  # ◄ Lớp phiên
    """Giữ thông số kết nối hiện tại và mở connection theo yêu cầu. An toàn đa luồng."""

    DEFAULT_LOGIN_TIMEOUT = 8      # giây chờ thiết lập kết nối  # ◄ Giây chờ thiết lập kết nối
    # ◄ Giây chờ một truy vấn thông thường
    DEFAULT_QUERY_TIMEOUT = 30     # giây chờ một truy vấn thông thường

    def __init__(self) -> None:  # ◄ Khởi tạo
        self._lock = threading.Lock()  # ◄ Khóa luồng (`threading.Lock`) bảo vệ việc ghi `_info`
        self._info: Optional[SqlConnectionInfo] = None  # ◄ Thông số hiện tại, `None` khi chưa kết nối

    # ------------------------------------------------------------ trạng thái
    @property  # ◄ `@property`: thuộc tính chỉ đọc
    def info(self) -> Optional[SqlConnectionInfo]:  # ◄ `info`
        """Thông số kết nối hiện tại (None nếu chưa kết nối)."""
        return self._info  # ◄ Đọc không cần khóa vì gán một tham chiếu là thao tác nguyên tử trong Python

    @property  # ◄ Thuộc tính
    def is_configured(self) -> bool:  # ◄ `is_configured`
        """Đã có thông số kết nối hợp lệ (đã kết nối thành công ít nhất một lần)."""
        return self._info is not None  # ◄ Đã có thông số

    def configure(self, info: SqlConnectionInfo) -> None:
        """Ghi nhận thông số kết nối sau khi đã kiểm tra thành công."""
        with self._lock:  # ◄ Giữ khóa khi ghi
            self._info = info  # ◄ Gán thông số

    def clear(self) -> None:  # ◄ Quên thông số
        """Quên thông số kết nối (ví dụ khi kết nối thử thất bại)."""
        with self._lock:  # ◄ Giữ khóa
            self._info = None  # ◄ Xóa
```

### Dòng 183–216 — `test()` và `connect()`

```python
    # --------------------------------------------------------------- kết nối
    def test(self, info: SqlConnectionInfo) -> None:  # ◄ Thử kết nối bằng thông số mới, chưa lưu vào phiên
        """Thử kết nối với thông số `info`. Ném pyodbc.Error nếu thất bại."""
        # ◄ Mở connection tự commit với login timeout 8 giây
        conn = pyodbc.connect(info.connection_string(), autocommit=True,
                              # ◄ Tham số timeout của `pyodbc.connect` là thời gian chờ đăng nhập
                              timeout=self.DEFAULT_LOGIN_TIMEOUT)
        try:
            cursor = conn.cursor()  # ◄ Lấy cursor
            cursor.execute("SELECT 1")  # ◄ Chạy một lệnh nhẹ để chắc chắn thật sự dùng được
            cursor.fetchone()  # ◄ Đọc kết quả
            cursor.close()  # ◄ Đóng cursor
        finally:  # ◄ `finally`: dù lỗi cũng đóng connection
            conn.close()  # ◄ Đóng connection

    @contextmanager  # ◄ Decorator biến hàm sinh `connect` thành trình quản lý ngữ cảnh dùng được với `with`
    # ◄ Tham số sau dấu `*` bắt buộc gọi theo tên
    def connect(self, *, database: str = "master", autocommit: bool = True,
                query_timeout: Optional[int] = None) -> Iterator[pyodbc.Connection]:
        """  # ◄ Docstring: nêu `autocommit` bắt buộc cho BACKUP/RESTORE/ALTER DATABASE
        Mở một connection ngắn hạn và tự đóng khi ra khỏi khối `with`.
        - autocommit=True là bắt buộc với BACKUP/RESTORE/ALTER DATABASE.
        - query_timeout: giây; 0 = không giới hạn (dùng cho BACKUP/RESTORE chạy lâu).
        """
        info = self._info  # ◄ Lấy thông số hiện tại một lần để cả hàm dùng nhất quán
        if info is None:  # ◄ Chưa kết nối
            # ◄ Ném `NotConnectedError`
            raise NotConnectedError("Chưa kết nối SQL Server. Hãy kết nối ở trang \"Kết nối\" trước.")
        # ◄ Mở connection mới tới CSDL yêu cầu
        conn = pyodbc.connect(info.connection_string(database), autocommit=autocommit,
                              timeout=self.DEFAULT_LOGIN_TIMEOUT)
        try:  # ◄ Từ đây phải luôn đóng connection
            # ◄ `conn.timeout` là timeout truy vấn; `None` thì dùng mặc định 30 giây; 0 là không giới hạn
            conn.timeout = self.DEFAULT_QUERY_TIMEOUT if query_timeout is None else query_timeout
            yield conn  # ◄ Giao connection cho khối `with` của người gọi
        finally:  # ◄ Chạy khi khối `with` kết thúc, kể cả có lỗi
            try:  # ◄ Đóng connection
                conn.close()
            except pyodbc.Error as exc:  # ◄ Lỗi khi đóng chỉ ghi log mức debug rồi bỏ qua
                logger.debug("Lỗi khi đóng kết nối SQL Server (bỏ qua): %s", exc)
```

### Dòng 218–241 — `query()` và `execute()`

```python
    # ◄ Chạy truy vấn trả dữ liệu
    def query(self, sql: str, params: Sequence[Any] = (), *, database: str = "master",
              query_timeout: Optional[int] = None) -> List[Any]:
        """Chạy truy vấn và trả về danh sách dòng (pyodbc.Row). Lệnh không trả dữ liệu -> []."""
        # ◄ Mở connection ngắn hạn với timeout đã chọn
        with self.connect(database=database, query_timeout=query_timeout) as conn:
            cursor = conn.cursor()  # ◄ Tạo cursor
            try:  # ◄ Đảm bảo đóng cursor
                cursor.execute(sql, tuple(params))  # ◄ Chạy với tham số `?` (tuple)
                # ◄ `description` rỗng nghĩa là lệnh không trả dòng nào
                return cursor.fetchall() if cursor.description else []
            finally:  # ◄ Luôn đóng cursor
                cursor.close()  # ◄ Đóng

    # ◄ Chạy lệnh không cần kết quả
    def execute(self, sql: str, params: Sequence[Any] = (), *, database: str = "master",
                query_timeout: Optional[int] = 0) -> None:  # ◄ Mặc định `query_timeout=0` (không giới hạn)
        """  # ◄ Docstring: dành cho BACKUP, RESTORE, ALTER DATABASE, DBCC
        Chạy một lệnh (BACKUP, RESTORE, ALTER DATABASE, DBCC...) và đọc hết các result set.
        Mặc định không giới hạn thời gian vì các lệnh này có thể chạy rất lâu.
        """
        with self.connect(database=database, query_timeout=query_timeout) as conn:  # ◄ Mở connection
            cursor = conn.cursor()  # ◄ Cursor
            try:
                cursor.execute(sql, tuple(params))  # ◄ Chạy lệnh
                drain_result_sets(cursor)  # ◄ Đọc hết result set để lệnh chạy trọn vẹn
            finally:
                cursor.close()  # ◄ Đóng cursor
```

**Tóm tắt luồng chạy**
- Người dùng bấm "Kết nối" -> `connection_frame.py` tạo `SqlConnectionInfo` -> `sql.test(info)` (luồng nền) -> thành công thì `sql.configure(info)`.
- Mọi khung con dùng `self.sql.query(...)`/`execute(...)`/`connect(...)` trong luồng nền; mỗi lần mở một connection riêng và đóng ngay.
- Lỗi được đổi sang tiếng Việt bằng `describe_sql_error(error)` trước khi hiện cho người dùng.

**Lưu ý khi sửa tệp này**
- `query()` mặc định giới hạn 30 giây, `execute()` mặc định không giới hạn; đừng đổi hai mặc định này mà không rà các nơi gọi.
- Luôn truyền giá trị qua tham số `?`; chỉ dùng `quote_identifier`/`quote_literal` khi bắt buộc ghép chuỗi (tên đối tượng, `DBCC`, `BACKUP`).
- Đối tượng này không bị giới hạn bởi semaphore của `db_concurrency.py`; số connection đồng thời chỉ do số luồng nền quyết định.

---

## `src/utils/db_concurrency.py`

**Vai trò.** Mixin `DatabaseConcurrencyMixin` cho `MyDatabase` trong `src/services/database_service.py` (kế thừa ở dòng 239, gọi `_init_concurrency(max_concurrent_connections, acquire_timeout)` ở dòng 262, gọi `begin_db_measurement()` ở dòng 484, bắt `DatabaseCapacityTimeout` và `DatabaseReentrantCall` ở dòng 451–453). Mixin giới hạn số connection mở cùng lúc bằng một semaphore và đo thời gian chờ/kết nối/chạy/dọn dẹp của từng lượt. Lớp con phải tự cung cấp phương thức `_connect(autocommit=...)`. `src/services/test_database_load.py` dùng `begin_db_measurement()` để đo tải. Lưu ý: `MyDatabase` mặc định truyền `max_concurrent_connections=4, acquire_timeout=10` (dòng 245), khác với mặc định 6 và 3 giây của chính mixin này.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Docstring, import, logger | 1–13 | Giới thiệu |
| `DatabaseCapacityTimeout`, `DatabaseReentrantCall` | 16–27 | Hai loại lỗi riêng |
| `_init_concurrency` | 37–59 | Kiểm tra tham số, tạo semaphore |
| `begin_db_measurement`, `end_db_measurement` | 61–130 | Bật/tắt thu số đo của luồng hiện tại |
| `_cursor` | 132–250 | Cấp cursor an toàn, đo từng giai đoạn |

### Dòng 1–13 — Docstring và import

```python
"""
Giới hạn và đo thời gian dùng database, không chứa SQL hay tham số kết nối.
Mỗi đối tượng `MyDatabase` nên dùng một instance mixin duy nhất cho toàn bộ
các màn hình/worker trong process. Mixin này không tự mở connection; lớp con
phải cung cấp `_connect(autocommit=...)`.
"""
from contextlib import contextmanager  # ◄ Công cụ biến hàm sinh thành khối `with`
import logging  # ◄ Ghi log cảnh báo khi dọn dẹp lỗi
import math  # ◄ Để kiểm tra giá trị hữu hạn (`isfinite`)
import threading  # ◄ Khóa, semaphore và dữ liệu riêng của từng luồng
import time  # ◄ Đo thời gian chính xác cao

logger = logging.getLogger(__name__)  # ◄ Logger của module
```

### Dòng 16–27 — Hai loại lỗi riêng

```python
class DatabaseCapacityTimeout(RuntimeError):  # ◄ Ném khi chờ semaphore quá lâu
    """
    Chờ semaphore quá lâu; chưa gửi truy vấn tới SQL Server.
    Đây là lỗi hết chỗ trong lớp giới hạn cục bộ, không phải lỗi SQL Server.
    """

class DatabaseReentrantCall(RuntimeError):  # ◄ Ném khi một luồng mở `_cursor` lồng nhau
    """
    Không được lấy connection lồng nhau trong cùng luồng của cùng db.
    Nếu đã có ``with db._cursor()`` thì phải truyền cursor đó xuống hàm con,
    thay vì gọi thêm một thao tác database trên cùng thread.
    """
```

### Dòng 29–59 — `DatabaseConcurrencyMixin` và `_init_concurrency()`

```python
class DatabaseConcurrencyMixin:  # ◄ Lớp mixin: được kế thừa thêm, không dùng một mình
    """
    Cung cấp semaphore và context manager dùng connection an toàn.
    Semaphore nằm trên instance, nên ``maximum=6`` có nghĩa là tối đa sáu
    context ``_cursor`` của *instance đó* cùng giữ connection. Tạo nhiều
    instance sẽ tạo nhiều semaphore độc lập và tổng giới hạn sẽ tăng theo.
    """

    def _init_concurrency(self, maximum=6, acquire_timeout=3):  # ◄ Số tối đa mặc định 6; chờ tối đa 3 giây
        """
        Khởi tạo semaphore để giới hạn số kết nối đồng thời và đo thời gian chờ.
        """
        # Dùng type(...) thay vì isinstance(...) để không chấp nhận bool, vì bool là lớp con của int nhưng không phải cấu hình hợp lệ ở đây.
        # ◄ `type(...) is not int` loại cả `bool` (lớp con của `int`); số nguyên phải >= 1
        if type(maximum) is not int or maximum < 1:
            # ◄ Báo lỗi cấu hình
            raise ValueError('Số kết nối đồng thời tối đa phải là số nguyên dương > 0')

        # Timeout phải là số dương hữu hạn; bool cũng bị loại vì True/False không diễn đạt rõ một khoảng thời gian chờ.
        # ◄ Thời gian chờ phải là số hữu hạn và dương; `bool`, chuỗi, `nan`, `inf` đều bị loại (dòng dài)
        if isinstance(acquire_timeout, bool) or not isinstance(acquire_timeout, (int, float)) or not math.isfinite(acquire_timeout) or acquire_timeout <= 0:
            # ◄ Báo lỗi cấu hình
            raise ValueError('Thời gian chờ tối đa để acquire semaphore phải là số dương hữu hạn > 0')

        # Là số kết nối đồng thời tối đa mà instance này có thể cấp, mặc định 6.
        # Để đảm bảo cả chương trình chỉ sử dụng tối đa 6 connection, chỉ khai báo một instance duy nhất của lớp MyDatabase và truyền instance đó cho tất cả màn hình/worker cần dùng Database
        self.max_concurrent_connections = maximum  # ◄ Số kết nối tối đa của instance này
        # Thời gian chờ để có thể nhận một slot truy cập database, mặc định 3 giây. Nếu hết thời gian chờ, sẽ ném DatabaseCapacityTimeout.
        self._acquire_timeout = acquire_timeout  # ◄ Thời gian chờ tối đa lấy một chỗ, tính bằng giây

        # Mỗi token đại diện cho một lượt được phép giữ connection. Semaphore không mở sẵn connection; nó chỉ chặn trước khi _connect được gọi.
        # ◄ `BoundedSemaphore(n)` là bộ đếm cho phép tối đa n luồng cùng giữ chỗ; "Bounded" nghĩa là release dư sẽ báo lỗi
        self._db_slots = threading.BoundedSemaphore(maximum)

        # Dữ liệu đo của mỗi thread độc lập, tránh thread này đọc/xóa số đo của thread khác khi benchmark chạy song song.
        # ◄ `threading.local()` giữ dữ liệu riêng cho từng luồng: số đo và cờ "đang giữ cursor"
        self._metric_local = threading.local()
```

### Dòng 61–96 — `begin_db_measurement()`

````python
    def begin_db_measurement(self):  # ◄ Bắt đầu thu số đo cho luồng hiện tại
        """
        Bắt đầu gom metric cho thao tác database hiện tại của thread.
        Cách dùng: gọi ``begin`` trước operation và ``end`` trong ``finally``.
        Ví dụ:
        ```python
        def load_user(db, user_id):
            # Bắt đầu gom metric cho thao tác database hiện tại của thread
            db.begin_db_measurement()
            try:
                with db._cursor() as cursor:
                    cursor.execute(
                        "SELECT UserId, Email FROM Users WHERE UserId = ?",
                        user_id,
                    )
                    rows = cursor.fetchall()

                return rows
            except Exception as e:
                logger.error("Lỗi khi load user %s: %s", user_id, e)
                raise
            finally:
                # Kết thúc gom metric cho thao tác database hiện tại của thread
                spans = db.end_db_measurement()
                # In ra metric cho từng cursor được cấp trong operation. Nếu operation mở nhiều cursor, sẽ có nhiều span.
                for span in spans:
                    print("Chờ semaphore:", span["wait_ms"], "ms")
                    print("Kết nối:", span["connect_ms"], "ms")
                    print("Thực thi:", span["work_ms"], "ms")
                    print("Dọn dẹp:", span["cleanup_ms"], "ms")
        ```
        """
        # Nếu thread này đã gọi begin nhưng chưa gọi end, thì không được gọi begin lần nữa. Điều này tránh việc gom metric lồng nhau và làm rối danh sách spans.
        if getattr(self._metric_local, 'spans', None) is not None:  # ◄ Luồng này đã bật mà chưa tắt
            # ◄ Chặn bật hai lần để tránh trộn số đo
            raise RuntimeError('Một phép đo đang mở trên luồng này')
        # ◄ Tạo danh sách rỗng chứa số đo; từ nay mỗi `_cursor` thêm một phần tử
        self._metric_local.spans = []
````

### Dòng 98–130 — `end_db_measurement()`

````python
    def end_db_measurement(self):  # ◄ Kết thúc thu số đo
        """
        Kết thúc gom metric cho thao tác database hiện tại của thread.
        Trả về danh sách metric cho từng cursor được cấp trong operation.
        Nếu operation mở nhiều cursor, sẽ có nhiều span.
        Ví dụ:
        ```python
        def load_user(db, user_id):
            # Bắt đầu gom metric cho thao tác database hiện tại của thread
            db.begin_db_measurement()
            try:
                with db._cursor() as cursor:
                    cursor.execute("SELECT 1")

                with db._cursor() as cursor:
                    cursor.execute("SELECT 2")
            except Exception as e:
                logger.error("Lỗi khi load user %s: %s", user_id, e)
                raise
            finally:
                # Kết thúc gom metric cho thao tác database hiện tại của thread
                spans = db.end_db_measurement()
                # In ra metric cho từng cursor được cấp trong operation. Nếu operation mở nhiều cursor, sẽ có nhiều span.
                for span in spans:
                    print("Chờ semaphore:", span["wait_ms"], "ms")
                    print("Kết nối:", span["connect_ms"], "ms")
                    print("Thực thi:", span["work_ms"], "ms")
                    print("Dọn dẹp:", span["cleanup_ms"], "ms")
        ```
        """
        # ◄ Lấy danh sách của luồng này, `None` nếu chưa bật
        spans = getattr(self._metric_local, 'spans', None)
        self._metric_local.spans = None  # ◄ Đặt về `None` để lần `begin` sau hợp lệ
        return spans or []  # ◄ Trả danh sách (rỗng nếu chưa bật)
````

**Vì sao viết như vậy.** Dữ liệu đo nằm trong `threading.local` nên mỗi luồng chỉ thấy và xóa số đo của chính nó. Nếu người gọi quên `end_db_measurement()` trong `finally`, luồng đó (nhất là luồng của pool được dùng lại) sẽ bị `RuntimeError` ở lần `begin` kế tiếp.

### Dòng 132–148 — `_cursor()`: chữ ký và mô tả

````python
    @contextmanager  # ◄ Decorator `contextmanager`: dùng được dạng `with db._cursor() as cursor:`
    # ◄ Tham số chỉ gọi theo tên; `transactional=False` là chế độ autocommit
    def _cursor(self, *, transactional=False):
        """
        cấp cursor từ connection, đảm bảo commit/rollback và close connection/cursor, đồng thời đo metric.
        Trình tự chính là:
        ```python
        acquire semaphore -> connect -> execute/fetch ->
        commit hoặc rollback -> close cursor/connection -> release semaphore.
        ```
        Vì semaphore chỉ giới hạn instance hiện tại, toàn bộ nơi gọi `_cursor`
        phải dùng chung một instance `MyDatabase` nếu muốn có một giới hạn
        chung. Ta khai báo 1 `MyDatabase` rồi truyền instance này cho những nơi khác.

        `transactional=False` dùng autocommit, phù hợp với procedure tự
        quản lý transaction. `transactional=True` dành cho SQL phụ cần
        transaction do Python quản lý.
        """
````

### Dòng 149–172 — `_cursor()`: chống lồng nhau và khởi tạo số đo

```python
        # Cùng thread không được giữ hai cursor của cùng database. Nếu cần nhiều câu SQL trong một transaction, dùng lại cursor đã cấp.
        # ◄ Luồng này đã giữ một cursor của instance này
        if getattr(self._metric_local, 'in_cursor', False):
            # ◄ Từ chối vì mở cursor thứ hai có thể tự làm kẹt chờ slot của chính mình
            raise DatabaseReentrantCall('Không mở _cursor lồng nhau; dùng cursor đã có')

        # Tạo metric trước khi acquire để cả thời gian chờ semaphore cũng được đo. Các giá trị None nghĩa là giai đoạn tương ứng chưa bắt đầu.
        started = time.perf_counter()  # ◄ Mốc thời gian bắt đầu, để đo cả thời gian chờ semaphore
        # Metric mặc định, sẽ được cập nhật trong try/finally. Nếu caller không bật phép đo, metric này sẽ bị bỏ qua.
        # wait_ms: thời gian chờ semaphore;
        # connect_ms: thời gian gọi _connect;
        # work_ms: thời gian execute/fetch/commit;
        # cleanup_ms: thời gian close cursor/connection;
        # lease_ms: tổng thời gian giữ slot (từ acquire đến release);
        # acquired: có lấy được slot hay không;
        # error_type: loại lỗi nếu có exception;
        # cleanup_failed: True nếu close cursor/connection ném exception.
        # Các metric này sẽ được cập nhật trong try/finally.
        # ◄ Từ điển số đo mặc định; các giá trị `None` nghĩa là giai đoạn chưa bắt đầu
        metric = dict(wait_ms=0.0, connect_ms=None, work_ms=None,
                      cleanup_ms=None, lease_ms=None, acquired=False,
                      error_type='', cleanup_failed=False)

        # Các biến này được khởi tạo trước try/finally để finally luôn có thể đo thời gian và dọn dẹp, kể cả khi connect hoặc execute/fetch ném exception.
        conn = cursor = None  # ◄ Kết nối và cursor chưa có
        acquired = False  # ◄ Chưa giữ slot
        lease_start = work_start = cleanup_start = None  # ◄ Các mốc thời gian chưa có
```

### Dòng 174–192 — `_cursor()`: lấy slot và mở connection

```python
        try:  # ◄ Bắt đầu khối chính
            # Chờ tối đa _acquire_timeout để nhận một slot. Chưa acquire được cursor thì chưa gọi _connect và chưa gửi bất kỳ SQL nào.
            # ◄ Chờ tối đa `_acquire_timeout` giây; trả `True` nếu được, `False` nếu hết giờ
            acquired = self._db_slots.acquire(timeout=self._acquire_timeout)
            # Bắt đầu đo thời gian chờ semaphore. Nếu không acquire được slot, sẽ ném exception.
            metric['wait_ms'] = (time.perf_counter() - started) * 1000  # ◄ Ghi thời gian chờ (miligiây)
            metric['acquired'] = acquired  # ◄ Ghi có lấy được slot không
            if not acquired:  # ◄ Không lấy được
                # ◄ Ném `DatabaseCapacityTimeout` (dòng dài); chưa gửi bất kỳ SQL nào tới máy chủ
                raise DatabaseCapacityTimeout(f'Hiện đã có {self.max_concurrent_connections} cursor đang giữ connection; không thể cấp thêm trong {self._acquire_timeout} giây')

            # Đánh dấu thread đang giữ cursor trước khi gọi _connect, để mọi lời gọi lồng nhau phát hiện được trạng thái này.
            self._metric_local.in_cursor = True  # ◄ Đánh dấu luồng đang giữ cursor trước khi gọi `_connect`
            # Đo thời gian connect, kể cả khi _connect ném exception. Nếu connect thất bại, sẽ ném exception và không có cursor nào được cấp.
            lease_start = time.perf_counter()  # ◄ Mốc bắt đầu giữ slot
            try:  # ◄ Bọc việc kết nối để đo kể cả khi lỗi
                # Connection chỉ được tạo sau khi đã giữ slot, nên số connection đang hoạt động không vượt quá maximum.
                # ◄ `_connect` do lớp con cung cấp; giao dịch kiểu Python (`transactional`) thì tắt autocommit
                conn = self._connect(autocommit=not transactional)
            finally:  # ◄ Dù kết nối thành công hay lỗi
                # Đo cả trường hợp connect thất bại để phân biệt lỗi mạng với thời gian chờ slot.
                metric['connect_ms'] = (time.perf_counter() - lease_start) * 1000  # ◄ Ghi thời gian kết nối
```

### Dòng 194–208 — `_cursor()`: giao cursor cho người gọi

```python
            # Đo thời gian thực hiện SQL và commit/rollback. Nếu execute/fetch ném exception, sẽ ném exception và không commit.
            work_start = time.perf_counter()  # ◄ Mốc bắt đầu làm việc
            # Lấy cursor từ connection. Nếu connection ném exception, sẽ ném exception và không có cursor nào được cấp.
            cursor = conn.cursor()  # ◄ Tạo cursor

            # Nếu transactional, bật XACT_ABORT để SQL Server tự rollback transaction khi gặp lỗi runtime, và NOCOUNT để tránh result phụ không cần.
            if transactional:  # ◄ Chế độ giao dịch
                # ◄ Bật `XACT_ABORT` (lỗi runtime tự hủy giao dịch), `NOCOUNT` (bỏ kết quả phụ) và mở giao dịch nếu chưa có
                cursor.execute('SET XACT_ABORT ON; SET NOCOUNT ON; IF @@TRANCOUNT=0 BEGIN TRANSACTION;')

            # Trả cursor cho caller. Caller phải dùng ``with db._cursor() as cursor:`` để đảm bảo cursor được close và slot được release, kể cả khi execute/fetch ném exception.
            # ◄ `yield` giao cursor cho khối `with` của người gọi; mã của người gọi chạy tại đây
            yield cursor

            # Nếu transactional, commit transaction sau khi caller thoát khỏi yield mà không có lỗi. Nếu caller ném exception, sẽ vào except và rollback.
            if transactional:  # ◄ Người gọi thoát bình thường
                conn.commit()  # ◄ Commit giao dịch
```

### Dòng 209–220 — `_cursor()`: nhánh lỗi

```python
        except BaseException as exc:  # ◄ Bắt mọi ngoại lệ, kể cả `KeyboardInterrupt`
            # Ghi lại loại lỗi rồi ném lại lỗi gốc cho lớp nghiệp vụ xử lý.
            metric['error_type'] = type(exc).__name__  # ◄ Ghi loại lỗi vào số đo
            # ◄ Chỉ rollback ở chế độ giao dịch và khi đã có connection
            if conn is not None and transactional:
                try:
                    # Rollback cả lỗi trong execute/fetch lẫn lỗi commit.
                    conn.rollback()  # ◄ Hủy giao dịch (cả lỗi commit)
                except Exception: # pylint: disable=broad-except  # ◄ Rollback lỗi
                    # Không che lỗi gốc; chỉ đánh dấu cleanup không hoàn chỉnh.
                    # ◄ Đánh dấu dọn dẹp không hoàn chỉnh nhưng không che lỗi gốc
                    metric['cleanup_failed'] = True
                    # ◄ Ghi cảnh báo
                    logger.warning('Không rollback được transaction sau lỗi %s', type(exc).__name__)
            raise  # ◄ Ném lại lỗi gốc cho lớp nghiệp vụ
```

### Dòng 221–236 — `_cursor()`: khối `finally` (dọn dẹp)

```python
        finally:  # ◄ Luôn chạy
            # finally đảm bảo cleanup và trả slot kể cả khi connect, SQL, commit hoặc rollback ném exception.
            # Đo thời gian cleanup, kể cả khi close ném exception. Nếu caller không bật phép đo, metric này sẽ bị bỏ qua.
            cleanup_start = time.perf_counter()  # ◄ Mốc bắt đầu dọn dẹp
            if work_start is not None:  # ◄ Có bắt đầu làm việc chưa
                metric['work_ms'] = (cleanup_start - work_start) * 1000  # ◄ Thời gian làm việc

            try:  # ◄ Lớp `try` ngoài để luôn trả slot
                # Cố đóng cả cursor và connection. Nếu một close lỗi, vẫn thử tài nguyên còn lại để tránh rò rỉ connection.
                for resource in (cursor, conn):  # ◄ Đóng cursor trước rồi đến connection
                    if resource is not None:  # ◄ Có tài nguyên mới đóng
                        try:  # ◄ Mỗi lần đóng được bảo vệ riêng, lỗi ở cái này không cản cái kia
                            resource.close()  # ◄ Đóng
                        except Exception as e: # pylint: disable=broad-except  # ◄ Lỗi khi đóng
                            metric['cleanup_failed'] = True  # ◄ Đánh dấu dọn dẹp lỗi
                            # ◄ Ghi cảnh báo
                            logger.warning('Không close được %s: %s', type(resource).__name__, e)
```

### Dòng 237–250 — `_cursor()`: trả slot và lưu số đo

```python
            finally:  # ◄ Luôn chạy, kể cả khi đóng lỗi
                # Đo thời gian cleanup và trả slot, kể cả khi close ném exception. Nếu caller không bật phép đo, metric này sẽ bị bỏ qua.
                ended = time.perf_counter()  # ◄ Mốc kết thúc
                metric['cleanup_ms'] = (ended - cleanup_start) * 1000  # ◄ Thời gian dọn dẹp
                if acquired:  # ◄ Chỉ trả slot nếu đã lấy được
                    # lease_ms là toàn bộ thời gian giữ slot, gồm connect, làm việc và cleanup; sau đó mới trả slot cho thread khác.
                    metric['lease_ms'] = (ended - lease_start) * 1000  # ◄ Tổng thời gian giữ slot
                    self._metric_local.in_cursor = False  # ◄ Luồng không còn giữ cursor
                    self._db_slots.release()  # ◄ `release()` trả một chỗ cho luồng khác đang chờ

                # Chỉ lưu metric nếu caller đã bật phép đo. Không bật đo thì operation vẫn hoạt động nhưng không tạo danh sách vô hạn.
                # ◄ Danh sách số đo của luồng (hoặc `None` nếu không bật)
                spans = getattr(self._metric_local, 'spans', None)
                if spans is not None:  # ◄ Chỉ lưu khi người gọi đã bật đo
                    spans.append(metric)
```

**Tóm tắt luồng chạy**
- `MyDatabase.__init__` gọi `_init_concurrency(max, timeout)`: tạo `BoundedSemaphore` và `threading.local`.
- Mỗi thao tác DB dùng `with self._cursor() as cursor:`: lấy slot (chờ tối đa `acquire_timeout`) -> `_connect` -> (giao dịch: `BEGIN`) -> mã của người gọi -> commit/rollback -> đóng cursor, connection -> trả slot.
- Hết slot thì ném `DatabaseCapacityTimeout` trước khi gửi SQL; mở lồng nhau trong cùng luồng thì ném `DatabaseReentrantCall`.
- Muốn đo: `begin_db_measurement()` ... `finally: end_db_measurement()`.

**Lưu ý khi sửa tệp này**
- Giới hạn là theo từng instance. Chỉ nên tạo một `MyDatabase` dùng chung toàn chương trình, nếu không tổng số connection sẽ vượt giới hạn mong muốn.
- Không gọi thao tác DB khác trong thân `with db._cursor()`; truyền cursor xuống hàm con.
- Mọi nhánh thoát đều phải đi qua `finally` để `release()` đúng một lần.
