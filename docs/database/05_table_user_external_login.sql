/* =============================================================================
   Tệp        : 05_table_user_external_login.sql   (README cũ mục 2.5)
   Đối tượng  : bảng dbo.UserExternalLogin; xóa chỉ mục thừa UX_ExternalLogin_Provider_ProviderUserId (CSDL cũ)
   Mục đích   : Liên kết tài khoản nội bộ với Google/Facebook. Khóa chính (Provider,
                ProviderUserId): một định danh bên ngoài chỉ thuộc một UserId.
                ProviderUserId dùng collation BIN2 (so khớp nhị phân, phân biệt hoa/thường).
                Xóa người dùng ở Users sẽ tự xóa liên kết (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql.
   Chạy lại được không: CÓ - bảng/chỉ mục đã có thì bỏ qua (không sửa bảng cũ).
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

-- 1. Bảng UserExternalLogin
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.UserExternalLogin', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserExternalLogin
    (
        UserId VARCHAR(16) NOT NULL,
        UserEmail NVARCHAR(320) NOT NULL,
        Provider NVARCHAR(50) NOT NULL,
        -- BIN2 giúp so sánh định danh theo quy tắc nhị phân, phân biệt chữ hoa và chữ thường
        ProviderUserId NVARCHAR(255) COLLATE Latin1_General_100_BIN2 NOT NULL,
        ProviderEmail NVARCHAR(320) NULL,
        CreatedAt DATETIME2(7) NOT NULL,
        UpdatedAt DATETIME2(7) NOT NULL,

        -- Khóa chính
        CONSTRAINT PK_UserExternalLogin PRIMARY KEY (Provider, ProviderUserId),
        -- Khóa ngoại và quy tắc xóa: Xóa userId ở User sẽ xóa dòng tương ứng ở UserExternalLogin
        CONSTRAINT FK_UserExternalLogin_Users FOREIGN KEY (UserId)
            REFERENCES dbo.Users (UserId) ON DELETE CASCADE
    );
    PRINT N'Đã tạo bảng dbo.UserExternalLogin.';
END
ELSE
    PRINT N'Bảng dbo.UserExternalLogin đã tồn tại - bỏ qua.';
GO

-- 2. Khóa chính PK_UserExternalLogin (Provider, ProviderUserId) đã là chỉ mục duy nhất trên đúng
--    hai cột này. Bản cũ tạo thêm UX_ExternalLogin_Provider_ProviderUserId trên cùng cột -> thừa.
--    Xóa nó nếu CSDL cũ còn, CHỈ KHI khóa chính đúng cột (Provider, ProviderUserId) đang tồn tại.
IF EXISTS (SELECT 1 FROM sys.indexes
           WHERE object_id = OBJECT_ID(N'dbo.UserExternalLogin')
             AND name = N'UX_ExternalLogin_Provider_ProviderUserId')
   AND EXISTS (SELECT 1 FROM sys.indexes AS i
               WHERE i.object_id = OBJECT_ID(N'dbo.UserExternalLogin') AND i.is_primary_key = 1
                 AND (SELECT COUNT(*) FROM sys.index_columns AS ic
                      WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.key_ordinal > 0) = 2
                 AND (SELECT COUNT(*) FROM sys.index_columns AS ic
                      JOIN sys.columns AS c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
                      WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.key_ordinal > 0
                        AND c.name IN (N'Provider', N'ProviderUserId')) = 2)
BEGIN
    DROP INDEX UX_ExternalLogin_Provider_ProviderUserId ON dbo.UserExternalLogin;
    PRINT N'Đã xóa chỉ mục thừa UX_ExternalLogin_Provider_ProviderUserId (trùng khóa chính).';
END
GO

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
