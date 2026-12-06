/* =============================================================================
   LỊCH SAO LƯU BẰNG SQL SERVER AGENT (dùng khi máy chủ KHÔNG phải bản Express)

   Tương đương với 3 tác vụ BK_FULL / BK_DIFF / BK_LOG mà mục "Lịch Backup" tạo trong Windows
   Task Scheduler, nhưng chạy ngay bên trong SQL Server:
     - Không cần tài khoản/mật khẩu Windows, không cần sqlcmd, không cần script PS1.
     - Lịch sử chạy nằm trong msdb: xem ở SSMS (SQL Server Agent > Jobs > View History) hoặc
       mục "Giám sát" > "Lịch sử job" của phần mềm.
     - Job chạy dưới tài khoản dịch vụ SQL Server Agent; TỆP BACKUP do tài khoản dịch vụ
       SQL Server ghi -> tài khoản đó phải có quyền ghi vào thư mục @BasePath.

   Cách dùng: mở SSMS bằng tài khoản sysadmin, sửa các giá trị ở PHẦN 2 rồi chạy cả tệp (F5).
   Chạy lại bao nhiêu lần cũng được (job cũ cùng tên bị xóa và tạo lại).
   Yêu cầu: dịch vụ "SQL Server Agent" đang chạy và đặt Startup type = Automatic.
   ============================================================================= */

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
   PHẦN 2: tạo 3 job FULL / DIFF / LOG cho một CSDL. SỬA CÁC GIÁ TRỊ DƯỚI ĐÂY.
   Lịch mặc định giống mục "Lịch Backup" của phần mềm:
     FULL: Chủ nhật 00:00 | DIFF: Thứ 2 - Thứ 7 lúc 00:30 | LOG: mỗi 15 phút
   ---------------------------------------------------------------------------- */
USE msdb;
GO

DECLARE @Database sysname       = N'Docker';        -- CSDL cần sao lưu
DECLARE @BasePath nvarchar(200) = N'D:\Backup';     -- thư mục trên MÁY SQL SERVER (ổ cục bộ hoặc \\server\share)
DECLARE @Stripes  int           = 2;
DECLARE @Owner    sysname       = SUSER_SNAME(0x01);   -- tài khoản sa (kể cả khi đã đổi tên)

DECLARE @jobs TABLE (
    BackupType varchar(4), Verify bit,
    FreqType int, FreqInterval int, SubdayType int, SubdayInterval int, StartTime int);
INSERT INTO @jobs VALUES
    ('FULL', 1,  8,   1, 1,  0,   0),    -- hằng tuần (8), Chủ nhật (1), lúc 00:00:00
    ('DIFF', 0,  8, 126, 1,  0,  3000),  -- hằng tuần, T2..T7 (2+4+8+16+32+64 = 126), lúc 00:30:00
    ('LOG',  0,  4,   1, 4, 15,   100);  -- hằng ngày (4), lặp mỗi 15 phút (subday 4 = phút) từ 00:01:00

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

/* ----------------------------------------------------------------------------
   Tham khảo:
   - Chạy thử ngay một job:   EXEC msdb.dbo.sp_start_job @job_name = N'BK_FULL_Docker';
   - Xóa các job:             EXEC msdb.dbo.sp_delete_job @job_name = N'BK_LOG_Docker';
   - Nhận email khi job lỗi: cấu hình Database Mail + Operator rồi dùng
       EXEC msdb.dbo.sp_update_job @job_name = N'BK_FULL_Docker',
            @notify_level_email = 2, @notify_email_operator_name = N'<tên operator>';
   - Agent KHÔNG chạy bù lượt bị lỡ khi máy chủ tắt/dừng dịch vụ: lượt kế tiếp chạy theo lịch.
   ---------------------------------------------------------------------------- */
