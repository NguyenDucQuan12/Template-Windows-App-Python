/* =============================================================================
   Tệp        : 08_table_user_notifications.sql
   Đối tượng  : bảng dbo.UserNotifications, chỉ mục IX_UserNotifications_CreatedAt
   Mục đích   : Lưu thông báo hiện ở chuông của phần mềm, mỗi tài khoản một danh sách riêng:
                  - thông báo do chính phần mềm tạo (Source = 'local'): đã cập nhật phiên bản mới,
                    tài khoản mới chờ kích hoạt, đăng nhập trên thiết bị mới, tác vụ tự động lỗi...
                  - thông báo lấy từ Notification Server (Source = 'server').
                Nhờ bảng này thông báo không mất khi thoát phần mềm, trạng thái "đã đọc" đi theo
                tài khoản sang máy khác, và phần mềm ở máy này gửi được thông báo cho tài khoản
                đang dùng máy khác.
                Thông báo chỉ được giữ 30 ngày: phần mềm tự xóa dòng cũ hơn (hằng số
                NOTIFICATION_KEEP_DAYS trong src/utils/constants.py). Xóa tài khoản ở Users thì
                thông báo của tài khoản đó tự xóa theo (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql. CSDL đang dùng: chạy riêng tệp này một lần.
   Chạy lại được không: CÓ - bảng / chỉ mục đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 01_table_users.sql (FK tới dbo.Users).
   Quyền      : cần CREATE TABLE (db_owner / DBA). Tài khoản của phần mềm cần SELECT, INSERT,
                UPDATE, DELETE trên bảng này: có sẵn khi tài khoản thuộc db_datareader +
                db_datawriter (mặc định của 30_create_login_and_user.sql).
   Chưa chạy tệp này: phần mềm vẫn chạy bình thường; thông báo chỉ nằm trong bộ nhớ (thoát phần
                mềm là mất) và không gửi được cho tài khoản khác.
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích. Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;
END
GO

IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.UserNotifications', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserNotifications
    (
        NotificationId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_UserNotifications PRIMARY KEY,
        -- Người nhận: mỗi tài khoản có danh sách và trạng thái "đã đọc" riêng
        UserId VARCHAR(16) NOT NULL,
        -- Nguồn: 'local' = phần mềm tạo, 'server' = Notification Server, hoặc tên nguồn tự viết
        Source NVARCHAR(32) NOT NULL,
        -- Mã của thông báo trong nguồn đó. Ghi lại cùng (UserId, Source, SourceId) là CẬP NHẬT dòng cũ
        SourceId NVARCHAR(128) NOT NULL,
        Title NVARCHAR(200) NOT NULL,
        Body NVARCHAR(2000) NOT NULL CONSTRAINT DF_UserNotifications_Body DEFAULT N'',
        -- Mức độ (màu chấm tròn trên chuông)
        Severity NVARCHAR(16) NOT NULL CONSTRAINT DF_UserNotifications_Severity DEFAULT N'info',
        -- Nhãn phân loại tự đặt: 'update', 'account', 'security', 'scheduler'...
        Kind NVARCHAR(64) NOT NULL CONSTRAINT DF_UserNotifications_Kind DEFAULT N'',
        -- Giờ UTC. Thông báo của Notification Server giữ giờ tạo của máy chủ đó
        CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_UserNotifications_CreatedAt DEFAULT SYSUTCDATETIME(),
        -- NULL = chưa đọc
        ReadAt DATETIME2(7) NULL,
        -- Chống ghi trùng; chỉ mục của ràng buộc này cũng phục vụ việc đọc theo từng tài khoản
        CONSTRAINT UQ_UserNotifications_Source UNIQUE (UserId, Source, SourceId),
        -- Xóa tài khoản ở Users thì xóa luôn thông báo của tài khoản đó
        CONSTRAINT FK_UserNotifications_Users FOREIGN KEY (UserId)
            REFERENCES dbo.Users(UserId) ON DELETE CASCADE,
        CONSTRAINT CK_UserNotifications_Severity
            CHECK (Severity IN (N'info', N'success', N'warning', N'error', N'critical'))
    );
    PRINT N'Đã tạo bảng dbo.UserNotifications.';
END
ELSE
    PRINT N'Bảng dbo.UserNotifications đã tồn tại - bỏ qua.';
GO

-- Chỉ mục phục vụ việc xóa thông báo quá hạn (DELETE ... WHERE CreatedAt < mốc)
IF OBJECT_ID(N'dbo.UserNotifications', N'U') IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM sys.indexes
                   WHERE object_id = OBJECT_ID(N'dbo.UserNotifications')
                     AND name = N'IX_UserNotifications_CreatedAt')
BEGIN
    CREATE INDEX IX_UserNotifications_CreatedAt
        ON dbo.UserNotifications (CreatedAt);
    PRINT N'Đã tạo chỉ mục IX_UserNotifications_CreatedAt.';
END
GO

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
