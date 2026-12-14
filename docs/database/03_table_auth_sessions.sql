/* =============================================================================
   Tệp        : 03_table_auth_sessions.sql   (README cũ mục 2.3)
   Đối tượng  : bảng dbo.AuthSessions + 3 chỉ mục IX_AuthSession_*
   Mục đích   : Lưu phiên đăng nhập ("ghi nhớ đăng nhập"): chỉ lưu SHA-256 của token
                (TokenHash, 32 byte), AuthVersion lúc tạo phiên, hạn dùng, thời điểm thu hồi.
                Xóa người dùng ở Users sẽ tự xóa các phiên (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql.
   Chạy lại được không: CÓ - bảng/chỉ mục đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 01_table_users.sql (FK tới dbo.Users).
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   Ghi chú    : chỉ mục có WHERE (filtered index) bắt buộc SET ANSI_NULLS ON và
                SET QUOTED_IDENTIFIER ON (đã đặt bên dưới).
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;
END
GO
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO

-- 1. Bảng AuthSessions
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AuthSessions
    (
        SessionId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AuthSessions PRIMARY KEY,
        UserId VARCHAR(16) NOT NULL,
        UserEmail NVARCHAR(256) NOT NULL,
        AuthVersion INT NOT NULL,
        TokenHash BINARY(32) NOT NULL,
        DeviceInfo NVARCHAR(256) NULL,
        CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_AuthSessions_CreatedAt DEFAULT SYSUTCDATETIME(),
        ExpiresAt DATETIME2(7) NOT NULL,
        RevokedAt DATETIME2(7) NULL,
        -- Định nghĩa các Ràng buộc (Constraints)
        CONSTRAINT UQ_AuthSessions_TokenHash UNIQUE(TokenHash),
        -- Khi xóa tài khoản ở Users thì cũng xóa các dòng ở AuthSession
        CONSTRAINT FK_AuthSessions_Users FOREIGN KEY(UserId)
            REFERENCES dbo.Users(UserId) ON DELETE CASCADE,
        CONSTRAINT CK_AuthSessions_AuthVersion CHECK(AuthVersion>=1),
        CONSTRAINT CK_AuthSessions_Expires CHECK(ExpiresAt>CreatedAt)
    );
    PRINT N'Đã tạo bảng dbo.AuthSessions.';
END
ELSE
    PRINT N'Bảng dbo.AuthSessions đã tồn tại - bỏ qua.';
GO

-- 2. Các chỉ mục (Indexes) tối ưu hiệu năng
-- Index tìm kiếm phiên hoạt động theo User và sắp xếp theo Session mới nhất
IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM sys.indexes
                   WHERE object_id = OBJECT_ID(N'dbo.AuthSessions') AND name = N'IX_AuthSession_UserActive')
    CREATE INDEX IX_AuthSession_UserActive
        ON dbo.AuthSessions (UserEmail, SessionId DESC)
        INCLUDE (ExpiresAt, CreatedAt, DeviceInfo)
        WHERE RevokedAt IS NULL;
GO

-- Index phục vụ cho việc dọn dẹp các token đã hết hạn (Cron job/Clean up)
IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM sys.indexes
                   WHERE object_id = OBJECT_ID(N'dbo.AuthSessions') AND name = N'IX_AuthSession_Expiry')
    CREATE INDEX IX_AuthSession_Expiry
        ON dbo.AuthSessions (ExpiresAt);
GO

-- Index phục vụ tìm kiếm các phiên đã bị hủy (Filtered Index)
IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM sys.indexes
                   WHERE object_id = OBJECT_ID(N'dbo.AuthSessions') AND name = N'IX_AuthSession_Revoked')
    CREATE INDEX IX_AuthSession_Revoked
        ON dbo.AuthSessions (RevokedAt)
        WHERE RevokedAt IS NOT NULL;
GO

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
