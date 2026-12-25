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
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from services.sql_server_monitor import AgentJob, describe_schedule, load_agent_jobs
from services.sql_server_session import SqlServerSession, drain_result_sets

# Ba loại sao lưu, theo thứ tự hiển thị. Giá trị là tên thư mục con/tham số @Type của thủ tục.
BACKUP_TYPES = ("FULL", "DIFF", "LOG")

# Tên nhóm (category) có sẵn trong msdb dành cho job bảo trì CSDL
JOB_CATEGORY = "Database Maintenance"
# Đánh dấu trong phần mô tả job để biết job do phần mềm này tạo
JOB_DESCRIPTION = "Sao lưu tự động - tạo bởi phần mềm (mục Lịch Backup)"
# Số lần tự thử lại khi một lượt sao lưu lỗi, và khoảng cách giữa hai lần thử (phút)
JOB_RETRY_ATTEMPTS = 2
JOB_RETRY_INTERVAL_MINUTES = 5


# ---------------------------------------------------------------------------
# 1. Thủ tục sao lưu dùng chung (được tạo trong master ở lần tạo job đầu tiên)
# ---------------------------------------------------------------------------
# Làm đúng việc của script Backup-Db.ps1:
#   tệp ra: <BasePath>\<CSDL>\<Full|Diff|Log>\<yyyyMMdd>\<CSDL>_<LOẠI>_<HHmmss>_<n>.<bak|dif|trn>
#   có CHECKSUM, nén khi bản SQL Server hỗ trợ, chia nhiều tệp (stripes), kiểm tra lại bản FULL.
# "CREATE OR ALTER" nên chạy lại nhiều lần không lỗi (cần SQL Server 2016 SP1 trở lên).
BACKUP_PROCEDURE_SQL = r"""
CREATE OR ALTER PROCEDURE dbo.usp_BackupDatabase
    @Database sysname,
    @BasePath nvarchar(200),
    @Type     varchar(4),          -- FULL | DIFF | LOG
    @Stripes  int = 1,             -- số tệp chia nhỏ bản sao lưu (1..64)
    @Verify   bit = 0              -- 1 = RESTORE VERIFYONLY sau khi sao lưu
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF DB_ID(@Database) IS NULL
        THROW 50001, N'CSDL không tồn tại.', 1;
    IF @Type NOT IN ('FULL', 'DIFF', 'LOG')
        THROW 50002, N'@Type phải là FULL, DIFF hoặc LOG.', 1;
    IF @Stripes NOT BETWEEN 1 AND 64
        THROW 50003, N'@Stripes phải từ 1 đến 64.', 1;
    IF @Type = 'LOG' AND CAST(DATABASEPROPERTYEX(@Database, 'Recovery') AS nvarchar(20)) = N'SIMPLE'
        THROW 50004, N'CSDL đang ở recovery SIMPLE nên không sao lưu LOG được.', 1;

    DECLARE @now    datetime     = GETDATE();
    DECLARE @folder nvarchar(4)  = CASE @Type WHEN 'FULL' THEN N'Full' WHEN 'DIFF' THEN N'Diff' ELSE N'Log' END;
    DECLARE @ext    nvarchar(3)  = CASE @Type WHEN 'FULL' THEN N'bak'  WHEN 'DIFF' THEN N'dif'  ELSE N'trn' END;
    DECLARE @stamp  nvarchar(6)  = REPLACE(CONVERT(nchar(8), @now, 108), N':', N'');
    DECLARE @dir    nvarchar(400) =
        @BasePath + CASE WHEN RIGHT(@BasePath, 1) = N'\' THEN N'' ELSE N'\' END
        + @Database + N'\' + @folder + N'\' + CONVERT(nchar(8), @now, 112);

    -- BACKUP không tự tạo thư mục
    EXEC master.dbo.xp_create_subdir @dir;

    DECLARE @disks nvarchar(max) = N'', @i int = 1;
    WHILE @i <= @Stripes
    BEGIN
        SET @disks += CASE WHEN @i > 1 THEN N', ' ELSE N'' END
            + N'DISK = N''' + REPLACE(@dir + N'\' + @Database + N'_' + @Type + N'_' + @stamp + N'_'
                                      + CAST(@i AS nvarchar(3)) + N'.' + @ext, N'''', N'''''') + N'''';
        SET @i += 1;
    END;

    DECLARE @sql nvarchar(max) =
        CASE WHEN @Type = 'LOG' THEN N'BACKUP LOG ' ELSE N'BACKUP DATABASE ' END
        + QUOTENAME(@Database) + N' TO ' + @disks + N' WITH CHECKSUM, STATS = 10'
        + CASE WHEN @Type = 'DIFF' THEN N', DIFFERENTIAL' ELSE N'' END
        + CASE WHEN CAST(SERVERPROPERTY('EngineEdition') AS int) <> 4 THEN N', COMPRESSION' ELSE N'' END
        + N';';
    EXEC sys.sp_executesql @sql;

    IF @Verify = 1
    BEGIN
        SET @sql = N'RESTORE VERIFYONLY FROM ' + @disks + N' WITH CHECKSUM;';
        EXEC sys.sp_executesql @sql;
    END;
END;
"""


# ---------------------------------------------------------------------------
# 2. Dịch biểu thức CRON sang lịch của SQL Server Agent
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AgentSchedule:
    """
    Các tham số lịch của msdb.dbo.sp_add_jobschedule.

    freq_type      : 4 = hằng ngày, 8 = hằng tuần, 16 = hằng tháng
    freq_interval  : hằng ngày -> mỗi N ngày; hằng tuần -> các thứ (cộng bit: CN=1, T2=2, T3=4, T4=8,
                     T5=16, T6=32, T7=64); hằng tháng -> ngày trong tháng (1..31)
    subday_type    : 1 = chạy một lần lúc start_time; 4 = lặp mỗi `subday_interval` phút
    recurrence     : hằng tuần/tháng -> mỗi N tuần/tháng (luôn 1 ở đây)
    start_time     : giờ bắt đầu dạng số HHMMSS (ví dụ 3000 = 00:30:00, 233000 = 23:30:00)
    """
    freq_type: int
    freq_interval: int
    subday_type: int = 1
    subday_interval: int = 0
    recurrence: int = 0
    start_time: int = 0

    @property
    def description(self) -> str:
        """Mô tả tiếng Việt, ví dụ "Hằng tuần vào Chủ nhật lúc 00:00"."""
        return describe_schedule(self.freq_type, self.freq_interval, self.subday_type,
                                 self.subday_interval, 0, self.recurrence, self.start_time)


# Bit của từng thứ trong tuần theo quy ước của SQL Server Agent
_WEEKDAY_BITS = {"SUN": 1, "MON": 2, "TUE": 4, "WED": 8, "THU": 16, "FRI": 32, "SAT": 64}


def cron_to_agent_schedule(expression: str) -> AgentSchedule:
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
    from gui.backup_page.schedule_frame import cron_to_schtasks_args  # pylint: disable=import-outside-toplevel

    parsed = cron_to_schtasks_args(expression)
    hour, minute = (int(part) for part in parsed["st"].split(":"))
    start_time = hour * 10000 + minute * 100            # HHMMSS

    if parsed["type"] == "MINUTE":
        # Bắt đầu từ 00:00 và lặp mỗi N phút suốt cả ngày
        return AgentSchedule(freq_type=4, freq_interval=1, subday_type=4,
                             subday_interval=int(parsed["mo"]), start_time=0)
    if parsed["type"] == "DAILY":
        return AgentSchedule(freq_type=4, freq_interval=1, start_time=start_time)
    if parsed["type"] == "WEEKLY":
        days = sum(_WEEKDAY_BITS[name] for name in parsed["dlist"].split(","))
        return AgentSchedule(freq_type=8, freq_interval=days, recurrence=1, start_time=start_time)
    if parsed["type"] == "MONTHLY":
        return AgentSchedule(freq_type=16, freq_interval=int(parsed["dom"]), recurrence=1,
                             start_time=start_time)
    raise ValueError("Không hỗ trợ loại CRON này.")


# ---------------------------------------------------------------------------
# 3. Tên job và lệnh của bước job
# ---------------------------------------------------------------------------

def job_names(database: str) -> Dict[str, str]:
    """Tên 3 job của một CSDL: {"FULL": "BK_FULL_<CSDL>", "DIFF": ..., "LOG": ...}."""
    return {backup_type: f"BK_{backup_type}_{database}" for backup_type in BACKUP_TYPES}


def _sql_text(value: str) -> str:
    """Hằng chuỗi Unicode N'...' an toàn (nhân đôi dấu nháy đơn)."""
    return "N'" + str(value).replace("'", "''") + "'"


def backup_step_command(database: str, base_path: str, backup_type: str, stripes: int) -> str:
    """
    Lệnh T-SQL của bước job, ví dụ:
      EXEC master.dbo.usp_BackupDatabase @Database = N'Docker', @BasePath = N'D:\\Backup',
           @Type = 'FULL', @Stripes = 2, @Verify = 1;
    Chỉ bản FULL được kiểm tra lại bằng RESTORE VERIFYONLY (giống script PS1).
    """
    if backup_type not in BACKUP_TYPES:
        raise ValueError(f"Loại sao lưu không hợp lệ: {backup_type}")
    stripes = max(1, min(64, int(stripes)))
    verify = 1 if backup_type == "FULL" else 0
    return (f"EXEC master.dbo.usp_BackupDatabase @Database = {_sql_text(database)}, "
            f"@BasePath = {_sql_text(base_path)}, @Type = '{backup_type}', "
            f"@Stripes = {stripes}, @Verify = {verify};")


# ---------------------------------------------------------------------------
# 4. Thao tác với SQL Server (chạy trong luồng nền)
# ---------------------------------------------------------------------------

@dataclass
class JobCreationResult:
    """Kết quả create_backup_jobs(): job đã tạo và job bị bỏ qua (kèm lý do)."""
    created: List[str] = field(default_factory=list)
    skipped: Dict[str, str] = field(default_factory=dict)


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
    result = JobCreationResult()
    names = job_names(database)

    # Bước 0: kiểm tra CSDL có tồn tại và đang ở recovery model nào
    rows = sql.query("SELECT CAST(DATABASEPROPERTYEX(?, 'Recovery') AS nvarchar(20));", (database,))
    recovery = rows[0][0] if rows else None
    if recovery is None:
        raise ValueError(f"Không tìm thấy CSDL [{database}] trên máy chủ.")
    schedules = dict(schedules)
    if recovery == "SIMPLE" and "LOG" in schedules:
        schedules.pop("LOG")
        result.skipped[names["LOG"]] = ("CSDL đang ở recovery SIMPLE nên không sao lưu LOG được "
                                        "(đổi sang FULL ở mục Database > Recovery Model nếu cần)")

    # Bước 1: tạo/cập nhật thủ tục sao lưu trong master (ngoài giao dịch: CREATE PROCEDURE phải là
    # lệnh duy nhất của batch)
    sql.execute(BACKUP_PROCEDURE_SQL, database="master", query_timeout=60)

    created = result.created
    with sql.connect(database="msdb", autocommit=False, query_timeout=60) as connection:
        cursor = connection.cursor()

        def run(statement: str, *params) -> None:
            """Chạy một lệnh trong giao dịch và đọc hết kết quả (để lỗi được báo ngay tại đây)."""
            cursor.execute(statement, params)
            drain_result_sets(cursor)

        try:
            # Chủ sở hữu job là tài khoản sa (SID 0x01) để job vẫn chạy khi người tạo rời công ty
            cursor.execute("SELECT SUSER_SNAME(0x01);")
            owner = cursor.fetchone()[0]

            for backup_type in BACKUP_TYPES:
                name = names[backup_type]
                schedule = schedules.get(backup_type)

                # Xóa job cũ cùng tên (kèm lịch không còn dùng) nếu có
                cursor.execute("SELECT COUNT(*) FROM msdb.dbo.sysjobs WHERE name = ?;", (name,))
                if cursor.fetchone()[0]:
                    run("EXEC msdb.dbo.sp_delete_job @job_name = ?, @delete_unused_schedule = 1;", name)
                if schedule is None:
                    continue        # Loại này không tạo (ví dụ LOG khi recovery SIMPLE)

                # Job
                run("EXEC msdb.dbo.sp_add_job @job_name = ?, @enabled = 1, @owner_login_name = ?, "
                    "@category_name = ?, @description = ?;",
                    name, owner, JOB_CATEGORY, JOB_DESCRIPTION)
                # Bước duy nhất của job: gọi thủ tục sao lưu
                run("EXEC msdb.dbo.sp_add_jobstep @job_name = ?, @step_name = N'Backup', "
                    "@subsystem = N'TSQL', @database_name = N'master', @command = ?, "
                    "@retry_attempts = ?, @retry_interval = ?;",
                    name, backup_step_command(database, base_path, backup_type, stripes),
                    JOB_RETRY_ATTEMPTS, JOB_RETRY_INTERVAL_MINUTES)
                # Lịch chạy (tên lịch trùng tên job cho dễ nhận biết)
                run("EXEC msdb.dbo.sp_add_jobschedule @job_name = ?, @name = ?, @enabled = 1, "
                    "@freq_type = ?, @freq_interval = ?, @freq_subday_type = ?, "
                    "@freq_subday_interval = ?, @freq_recurrence_factor = ?, @active_start_time = ?;",
                    name, name, schedule.freq_type, schedule.freq_interval, schedule.subday_type,
                    schedule.subday_interval, schedule.recurrence, schedule.start_time)
                # Gắn job với máy chủ hiện tại (thiếu bước này job không bao giờ chạy)
                run("EXEC msdb.dbo.sp_add_jobserver @job_name = ?, @server_name = N'(local)';", name)
                created.append(name)

            connection.commit()
        except BaseException:
            connection.rollback()
            raise
    return result


def delete_backup_jobs(sql: SqlServerSession, database: str) -> List[str]:
    """Xóa các job sao lưu của `database` (nếu có). Trả về tên các job đã xóa."""
    deleted: List[str] = []
    for name in job_names(database).values():
        exists = sql.query("SELECT COUNT(*) FROM msdb.dbo.sysjobs WHERE name = ?;", (name,))[0][0]
        if exists:
            sql.execute("EXEC msdb.dbo.sp_delete_job @job_name = ?, @delete_unused_schedule = 1;",
                        (name,), database="msdb", query_timeout=60)
            deleted.append(name)
    return deleted


def find_backup_jobs(sql: SqlServerSession, database: str) -> Dict[str, Optional[AgentJob]]:
    """
    Tình trạng các job sao lưu của `database`: {"FULL": AgentJob hoặc None nếu chưa có, ...}.
    AgentJob cho biết job có bật không, lịch, lần chạy gần nhất/kế tiếp và kết quả.
    """
    names = job_names(database)
    by_name = {job.name: job for job in load_agent_jobs(sql)}
    return {backup_type: by_name.get(name) for backup_type, name in names.items()}
