/* =============================================================================
   LỊCH SAO LƯU BẰNG SQL SERVER AGENT (tùy chọn - chỉ dùng khi máy chủ KHÔNG phải bản Express)
   -----------------------------------------------------------------------------
   Nguồn: assets/sql/sql_agent_backup_jobs.sql của dự án mẫu (cùng nội dung, chỉ đưa giá trị lên biến).
   Phần mềm cũng tạo được các job này ở trang "Cơ sở dữ liệu" > "Lịch Backup" > "Tạo job SQL Agent".

   Tạo:
     - master.dbo.usp_BackupDatabase : thủ tục sao lưu dùng chung (FULL/DIFF/LOG)
     - 3 job BK_FULL_<CSDL>, BK_DIFF_<CSDL>, BK_LOG_<CSDL> trong SQL Server Agent
   Tệp sao lưu: <BackupPath>\<CSDL>\<Full|Diff|Log>\<yyyyMMdd>\<CSDL>_<LOẠI>_<HHmmss>_<n>.<bak|dif|trn>

   Yêu cầu: tài khoản sysadmin; dịch vụ "SQL Server Agent" đang chạy (Startup type = Automatic);
   tài khoản dịch vụ SQL Server có quyền GHI vào BackupPath. Sao lưu LOG cần recovery FULL.
   Cách chạy: mở trong SSMS, bật Query > SQLCMD Mode, sửa PHẦN 0, bấm Execute (F5).
   Chạy lại bao nhiêu lần cũng được (job cũ cùng tên bị xóa và tạo lại).
   ============================================================================= */

/* =============================================================================
   PHẦN 0: BIẾN - CHỈ SỬA Ở ĐÂY
   ============================================================================= */
-- CSDL cần sao lưu (thường trùng DbName trong 01_cai_dat_csdl.sql)
:setvar BackupDbName     "DucQuanApp"
-- Thư mục trên MÁY SQL SERVER (ổ cục bộ hoặc \\server\share)
:setvar BackupPath       "D:\Backup"
-- Số tệp chia nhỏ mỗi bản sao lưu (1..64)
:setvar BackupStripes    "2"
-- Chủ sở hữu job; để trống "" = tài khoản sa (kể cả khi đã đổi tên)
:setvar JobOwner         ""
-- 1 = tạo 3 job; 0 = chỉ tạo thủ tục usp_BackupDatabase
:setvar CreateJobs       "1"

-- Lịch. Ngày trong tuần là tổng các giá trị: CN=1, T2=2, T3=4, T4=8, T5=16, T6=32, T7=64
-- Giờ viết dạng HHMMSS không có số 0 đầu: 0 = 00:00:00, 3000 = 00:30:00, 233000 = 23:30:00
:setvar FullWeekdays     "1"
:setvar FullStartTime    "0"
:setvar DiffWeekdays     "126"
:setvar DiffStartTime    "3000"
:setvar LogEveryMinutes  "15"
:setvar LogStartTime     "100"

:on error exit
GO

SET NOEXEC OFF;
IF N'$(BackupDbName)' = N'$' + N'(BackupDbName)'
BEGIN
    RAISERROR(N'CHƯA BẬT SQLCMD MODE: chọn menu Query > SQLCMD Mode rồi chạy lại. Script không thay đổi gì.', 16, 1);
    SET NOEXEC ON;
END
GO
IF TRY_CONVERT(int, N'$(BackupStripes)') NOT BETWEEN 1 AND 64
    RAISERROR(N'BackupStripes phải là số từ 1 đến 64.', 16, 1);
IF TRY_CONVERT(int, N'$(FullWeekdays)') NOT BETWEEN 1 AND 127 OR TRY_CONVERT(int, N'$(DiffWeekdays)') NOT BETWEEN 1 AND 127
    RAISERROR(N'FullWeekdays/DiffWeekdays phải là số từ 1 đến 127.', 16, 1);
IF TRY_CONVERT(int, N'$(FullStartTime)') NOT BETWEEN 0 AND 235959
   OR TRY_CONVERT(int, N'$(DiffStartTime)') NOT BETWEEN 0 AND 235959
   OR TRY_CONVERT(int, N'$(LogStartTime)') NOT BETWEEN 0 AND 235959
    RAISERROR(N'Giờ bắt đầu phải dạng HHMMSS từ 0 đến 235959.', 16, 1);
IF TRY_CONVERT(int, N'$(LogEveryMinutes)') NOT BETWEEN 1 AND 1440
    RAISERROR(N'LogEveryMinutes phải từ 1 đến 1440.', 16, 1);
GO

USE master;
GO

/* ----------------------------------------------------------------------------
   PHẦN 1: thủ tục sao lưu dùng chung cho mọi CSDL (giống Backup-Db.ps1)
   Tệp tạo ra: <BasePath>\<CSDL>\<Full|Diff|Log>\<yyyyMMdd>\<CSDL>_<LOẠI>_<HHmmss>_<n>.<bak|dif|trn>
   ---------------------------------------------------------------------------- */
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
        -- Bản Express không hỗ trợ COMPRESSION
        + CASE WHEN CAST(SERVERPROPERTY('EngineEdition') AS int) <> 4 THEN N', COMPRESSION' ELSE N'' END
        + N';';
    EXEC sys.sp_executesql @sql;

    IF @Verify = 1
    BEGIN
        SET @sql = N'RESTORE VERIFYONLY FROM ' + @disks + N' WITH CHECKSUM;';
        EXEC sys.sp_executesql @sql;
    END;
END;
GO

/* ----------------------------------------------------------------------------
   PHẦN 2: tạo 3 job FULL / DIFF / LOG cho CSDL $(BackupDbName) (giá trị lấy từ PHẦN 0).
   Lịch mặc định giống mục "Lịch Backup" của phần mềm:
     FULL: Chủ nhật 00:00 | DIFF: Thứ 2 - Thứ 7 lúc 00:30 | LOG: mỗi 15 phút
   ---------------------------------------------------------------------------- */
USE msdb;
GO

IF N'$(CreateJobs)' <> N'1'
BEGIN
    PRINT N'CreateJobs = 0: chỉ tạo/cập nhật thủ tục master.dbo.usp_BackupDatabase, không tạo job.';
    SET NOEXEC ON;
END;
GO

DECLARE @Database sysname       = N'$(BackupDbName)';
DECLARE @BasePath nvarchar(200) = N'$(BackupPath)';
DECLARE @Stripes  int           = $(BackupStripes);
DECLARE @Owner    sysname       = COALESCE(NULLIF(N'$(JobOwner)', N''), SUSER_SNAME(0x01));   -- trống = tài khoản sa

IF DB_ID(@Database) IS NULL
BEGIN
    RAISERROR(N'CSDL trong BackupDbName không tồn tại trên máy chủ này - không tạo job.', 16, 1);
    RETURN;
END;

DECLARE @jobs TABLE (
    BackupType varchar(4), Verify bit,
    FreqType int, FreqInterval int, SubdayType int, SubdayInterval int, StartTime int);
INSERT INTO @jobs VALUES
    ('FULL', 1,  8, $(FullWeekdays), 1,  0, $(FullStartTime)),                  -- hằng tuần (8)
    ('DIFF', 0,  8, $(DiffWeekdays), 1,  0, $(DiffStartTime)),                  -- hằng tuần (8)
    ('LOG',  0,  4, 1, 4, $(LogEveryMinutes), $(LogStartTime));               -- hằng ngày (4), lặp theo phút (subday 4)

DECLARE @type varchar(4), @verify bit, @ft int, @fi int, @st int, @si int, @start int;
DECLARE @job sysname, @command nvarchar(max);

DECLARE job_cursor CURSOR LOCAL FAST_FORWARD FOR
    SELECT BackupType, Verify, FreqType, FreqInterval, SubdayType, SubdayInterval, StartTime FROM @jobs;
OPEN job_cursor;
FETCH NEXT FROM job_cursor INTO @type, @verify, @ft, @fi, @st, @si, @start;
WHILE @@FETCH_STATUS = 0
BEGIN
    SET @job = N'BK_' + @type + N'_' + @Database;
    SET @command = N'EXEC master.dbo.usp_BackupDatabase @Database = N''' + REPLACE(@Database, N'''', N'''''')
        + N''', @BasePath = N''' + REPLACE(@BasePath, N'''', N'''''')
        + N''', @Type = ''' + @type + N''', @Stripes = ' + CAST(@Stripes AS nvarchar(3))
        + N', @Verify = ' + CAST(@verify AS nvarchar(1)) + N';';

    IF EXISTS (SELECT 1 FROM msdb.dbo.sysjobs WHERE name = @job)
        EXEC msdb.dbo.sp_delete_job @job_name = @job, @delete_unused_schedule = 1;

    EXEC msdb.dbo.sp_add_job
        @job_name = @job, @enabled = 1, @owner_login_name = @Owner,
        @category_name = N'Database Maintenance',
        @description = N'Sao lưu tự động (tạo từ sql_agent_backup_jobs.sql)';
    EXEC msdb.dbo.sp_add_jobstep
        @job_name = @job, @step_name = N'Backup', @subsystem = N'TSQL', @database_name = N'master',
        @command = @command,
        @retry_attempts = 2, @retry_interval = 5;      -- thử lại 2 lần, cách 5 phút
    EXEC msdb.dbo.sp_add_jobschedule
        @job_name = @job, @name = @job, @enabled = 1,
        @freq_type = @ft, @freq_interval = @fi, @freq_recurrence_factor = 1,
        @freq_subday_type = @st, @freq_subday_interval = @si,
        @active_start_time = @start;
    EXEC msdb.dbo.sp_add_jobserver @job_name = @job, @server_name = N'(local)';

    PRINT N'Đã tạo job ' + @job;
    FETCH NEXT FROM job_cursor INTO @type, @verify, @ft, @fi, @st, @si, @start;
END;
CLOSE job_cursor;
DEALLOCATE job_cursor;
GO

SET NOEXEC OFF;
GO

/* ----------------------------------------------------------------------------
   Tham khảo:
   - Chạy thử ngay một job:   EXEC msdb.dbo.sp_start_job @job_name = N'BK_FULL_$(BackupDbName)';
   - Xem lịch sử:             SSMS > SQL Server Agent > Jobs > BK_..._$(BackupDbName) > View History
   - Xóa các job:             EXEC msdb.dbo.sp_delete_job @job_name = N'BK_LOG_$(BackupDbName)';
   - Nhận email khi job lỗi: cấu hình Database Mail + Operator rồi dùng
       EXEC msdb.dbo.sp_update_job @job_name = N'BK_FULL_$(BackupDbName)',
            @notify_level_email = 2, @notify_email_operator_name = N'<tên operator>';
   - Agent KHÔNG chạy bù lượt bị lỡ khi máy chủ tắt/dừng dịch vụ: lượt kế tiếp chạy theo lịch.
   ---------------------------------------------------------------------------- */
