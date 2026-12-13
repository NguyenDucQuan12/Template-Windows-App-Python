/* =============================================================================
   Tệp        : 02_table_user_profiles.sql   (README cũ mục 2.2)
   Đối tượng  : bảng dbo.UserProfiles
   Mục đích   : Hồ sơ cá nhân (họ tên, SĐT, ngày sinh, địa chỉ, ảnh đại diện), quan hệ 1-1 với
                Users. Xóa người dùng ở Users sẽ tự xóa hồ sơ (ON DELETE CASCADE).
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
ELSE IF OBJECT_ID(N'dbo.UserProfiles', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserProfiles
    (
        UserId VARCHAR(16) NOT NULL,
        FullName NVARCHAR(200) NULL,
        PhoneNumber NVARCHAR(30) NULL,
        DateOfBirth DATE NULL,
        Address NVARCHAR(500) NULL,
        AvatarUrl NVARCHAR(2048) NULL,
        CreatedAt DATETIME2(7) NOT NULL
            CONSTRAINT DF_UserProfiles_CreatedAt DEFAULT SYSUTCDATETIME(),
        UpdatedAt DATETIME2(7) NOT NULL
            CONSTRAINT DF_UserProfiles_UpdatedAt DEFAULT SYSUTCDATETIME(),
        -- Khóa chính
        CONSTRAINT PK_UserProfiles PRIMARY KEY (UserId),
        -- Khóa ngoại và quy tắc xóa: Xóa người dùng ở Users sẽ tự động xóa hồ sơ tương ứng ở UserProfiles
        CONSTRAINT FK_UserProfiles_Users FOREIGN KEY (UserId)
            REFERENCES dbo.Users (UserId) ON DELETE CASCADE
    );
    PRINT N'Đã tạo bảng dbo.UserProfiles.';
END
ELSE
    PRINT N'Bảng dbo.UserProfiles đã tồn tại - bỏ qua.';
GO

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
