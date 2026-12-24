-- =============================================================================
-- 000_app_schema_migrations.sql
-- Bảng ghi nhận các migration đã chạy. Chạy MỘT lần cho mỗi CSDL, trước mọi
-- migration khác. Chạy lại nhiều lần không sao (đã có thì bỏ qua).
--
-- Cách chạy: mở tệp trong SSMS, chọn đúng CSDL của app (ví dụ LabelInspection)
-- ở ô "Available Databases", bấm F5. Tài khoản chạy cần quyền CREATE TABLE
-- (db_owner / DBA) – tài khoản của app (quyền tối giản) KHÔNG chạy được.
-- =============================================================================
SET NOCOUNT ON;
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
    PRINT N'dbo.AppSchemaMigrations đã có - bỏ qua.';
