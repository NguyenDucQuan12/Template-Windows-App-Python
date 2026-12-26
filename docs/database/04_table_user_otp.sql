/* =============================================================================
   Tệp        : 04_table_user_otp.sql   (README cũ mục 2.4)
   Đối tượng  : bảng dbo.UserOTP
   Mục đích   : Lưu mã OTP (quên mật khẩu, xác minh email...): mỗi (UserId, Purpose) chỉ có
                1 mã đang dùng; chỉ lưu HMAC-SHA256 của mã (CodeHash, 32 byte - khóa OTP_HMAC_KEY
                nằm ở phía phần mềm, không nằm trong CSDL), số lần nhập sai (0..5),
                hạn dùng, thời điểm đã dùng. Xóa người dùng sẽ tự xóa OTP (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql.
   Chạy lại được không: CÓ - bảng đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 01_table_users.sql (FK tới dbo.Users).
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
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

IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.UserOTP', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserOTP
    (
        UserId VARCHAR(16) NOT NULL,
        Purpose NVARCHAR(100) NOT NULL,
        ChallengeId VARCHAR(32) NOT NULL,
        CodeHash BINARY(32) NOT NULL,
        AuthVersion INT NOT NULL,
        Attempts INT NOT NULL CONSTRAINT DF_UserOTP_Attempts DEFAULT(0),
        CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_UserOTP_CreatedAt DEFAULT SYSUTCDATETIME(),
        ExpiresAt DATETIME2(7) NOT NULL,
        ConsumedAt DATETIME2(7) NULL,
        CONSTRAINT PK_UserOTP PRIMARY KEY(UserId,Purpose),
        CONSTRAINT FK_UserOTP_Users FOREIGN KEY(UserId)
            REFERENCES dbo.Users(UserId) ON DELETE CASCADE,
        CONSTRAINT CK_UserOTP_Attempts CHECK(Attempts BETWEEN 0 AND 5),
        CONSTRAINT CK_UserOTP_AuthVersion CHECK(AuthVersion>=1),
        CONSTRAINT CK_UserOTP_Expires CHECK(ExpiresAt>CreatedAt)
    );
    PRINT N'Đã tạo bảng dbo.UserOTP.';
END
ELSE
    PRINT N'Bảng dbo.UserOTP đã tồn tại - bỏ qua.';
GO

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
