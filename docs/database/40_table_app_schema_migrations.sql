/* =============================================================================
   Tệp        : 40_table_app_schema_migrations.sql   (module Chatbot - tùy chọn)
   Đối tượng  : bảng dbo.AppSchemaMigrations
   Mục đích   : Ghi nhận các script bổ sung (ngoài CSDL gốc 00 -> 25) đã chạy trên CSDL này.
   Khi nào chạy: một lần cho mỗi CSDL, trước 41_proc_chatbot_resolve_session.sql.
   Chạy lại được không: CÓ - bảng đã có thì bỏ qua, giữ nguyên dữ liệu.
   Phụ thuộc  : 00_create_database.sql.
   Quyền      : cần CREATE TABLE (db_owner / DBA). Tài khoản của phần mềm KHÔNG chạy được.
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL của phần mềm. Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: sai CSDL -> báo lỗi và SET NOEXEC ON: các batch phía sau (sau GO) chỉ được
-- biên dịch, KHÔNG thực thi.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;
END
GO

IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AppSchemaMigrations
    (
        MigrationId NVARCHAR(200) NOT NULL,
        AppliedAt DATETIME2(7) NOT NULL CONSTRAINT DF_AppSchemaMigrations_AppliedAt DEFAULT SYSUTCDATETIME(),
        AppliedBy NVARCHAR(128) NOT NULL CONSTRAINT DF_AppSchemaMigrations_AppliedBy DEFAULT SUSER_SNAME(),
        CONSTRAINT PK_AppSchemaMigrations PRIMARY KEY (MigrationId)
    );
    PRINT N'Đã tạo dbo.AppSchemaMigrations.';
END
ELSE
    PRINT N'dbo.AppSchemaMigrations đã tồn tại - bỏ qua.';
GO

-- Tắt chốt an toàn (nếu đã bật ở trên) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
