/* =============================================================================
   Tệp        : 25_proc_update_last_login_at.sql
   Đối tượng  : dbo.usp_UpdateLastLoginAt (STORED PROCEDURE) - README cũ mục 2.6 (Procedure cập nhật thời gian đăng nhập)
   Mục đích   : Cập nhật LastLoginAt/UpdatedAt theo email mỗi khi đăng nhập thành công (procedure cũ,
   đơn giản; luồng mới dùng usp_User_RecordLocalLogin).
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     (không có)
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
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

CREATE OR ALTER PROCEDURE [dbo].[usp_UpdateLastLoginAt]
    @Email NVARCHAR(320)
AS
BEGIN
    SET NOCOUNT ON;

    -- Chuẩn hóa email giống các procedure usp_User_* (bỏ khoảng trắng hai đầu, chữ thường);
    -- chuỗi rỗng coi như không truyền -> không cập nhật gì.
    SET @Email = NULLIF(LOWER(LTRIM(RTRIM(@Email))), N'');
    IF @Email IS NULL
        RETURN;

    DECLARE @Now DATETIME2(7) = SYSUTCDATETIME();

    -- Chỉ ghi nhận đăng nhập cho tài khoản đang hoạt động (IsActivate = 1),
    -- giống usp_User_RecordLocalLogin / usp_User_LoginExternal.
    UPDATE dbo.Users
    SET LastLoginAt = @Now,
        UpdatedAt   = @Now
    WHERE LOWER(LTRIM(RTRIM(Email))) = @Email COLLATE Latin1_General_100_CI_AS
      AND IsActivate = 1;
END;
GO

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail NVARCHAR(320) = N'quan@example.com';

EXEC dbo.usp_UpdateLastLoginAt @Email=@MauEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
