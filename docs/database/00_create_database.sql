/* =============================================================================
   Tệp        : 00_create_database.sql   (README cũ mục "2. Tạo CSDL")
   Mục đích   : Tạo CSDL rỗng cho phần mềm (mặc định tên DucQuanApp).
   Khi nào chạy: ĐẦU TIÊN, một lần khi cài máy chủ mới.
   Chạy lại được không: CÓ - nếu CSDL đã tồn tại thì chỉ in thông báo, không tạo lại,
                không xóa dữ liệu.
   Phụ thuộc  : không. Cần quyền CREATE DATABASE (vd: sysadmin / dbcreator).
   Cách chạy  : SSMS > New Query (đang ở bất kỳ CSDL nào) > sửa @DatabaseName > F5.
                Sau đó CHỌN CSDL vừa tạo ở ô "Available Databases" (hoặc chạy
                USE [DucQuanApp];) rồi mới chạy các tệp 01_..., 02_...
   Ghi chú    : CREATE DATABASE không nhận biến -> dùng SQL động với QUOTENAME()
                để tên CSDL được đặt trong [] an toàn.
                Tệp dữ liệu/log dùng thư mục mặc định của SQL Server.
   ============================================================================= */
USE master;
GO
SET NOCOUNT ON;

-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL cần tạo (phải trùng cấu hình kết nối của phần mềm)
-- =====================================================================================

-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT).
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));

IF NULLIF(LTRIM(RTRIM(@DatabaseName)), N'') IS NULL
BEGIN
    RAISERROR(N'@DatabaseName không được rỗng.', 16, 1);
    RETURN;
END;

IF DB_ID(@DatabaseName) IS NULL
BEGIN
    DECLARE @Sql nvarchar(max) = N'CREATE DATABASE ' + QUOTENAME(@DatabaseName) + N';';
    EXEC sys.sp_executesql @Sql;
    PRINT N'Đã tạo CSDL [' + @DatabaseName + N'].';
END
ELSE
    PRINT N'CSDL [' + @DatabaseName + N'] đã tồn tại - bỏ qua.';
GO

/* Bước tiếp theo: chuyển vào CSDL vừa tạo (USE không nhận biến, sửa tên nếu khác):
USE [DucQuanApp];
*/
