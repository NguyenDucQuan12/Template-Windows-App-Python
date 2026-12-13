/* =============================================================================
   Tệp        : 21_proc_user_get_local_credentials.sql
   Đối tượng  : dbo.usp_User_GetLocalCredentials (STORED PROCEDURE) - README cũ mục 2.6 mục 12
   Mục đích   : Lấy UserId/Email/PasswordHash/PasswordSalt/IsActivate/AuthVersion theo email để BACKEND
   tự kiểm tra mật khẩu (SQL không so mật khẩu). Không trả Status.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51117: email khớp nhiều tài khoản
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

CREATE OR ALTER PROCEDURE dbo.usp_User_GetLocalCredentials
    @Email NVARCHAR(320)
AS
BEGIN
    SET NOCOUNT ON;
    SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
    -- Snapshot tránh hai lần đọc nhìn thấy hai phiên bản dữ liệu khác nhau.
    DECLARE @Credentials TABLE (
        UserId VARCHAR(16),Email NVARCHAR(320),PasswordHash NVARCHAR(500),
        PasswordSalt NVARCHAR(500),IsActivate BIT,AuthVersion INT);
    INSERT @Credentials
    SELECT UserId,Email,PasswordHash,PasswordSalt,IsActivate,AuthVersion
    FROM dbo.Users
    WHERE LOWER(LTRIM(RTRIM(Email)))=@Email COLLATE Latin1_General_100_CI_AS;
    -- [Giải thích] Đọc 1 lần vào biến bảng rồi đếm/trả từ biến bảng, để số dòng đếm và dữ liệu trả về là cùng một lần đọc.
    IF (SELECT COUNT(*) FROM @Credentials)>1
        THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng.',1;
    -- Không trả Status trong dữ liệu xác thực vì đó chỉ là thông tin phụ.
    SELECT * FROM @Credentials;
END;
GO

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail           NVARCHAR(320) = N'quan@example.com';
DECLARE @MauUserId          VARCHAR(16)   = '0123456789ABCDEF';
DECLARE @MauExpectedVersion INT           = 2;   -- minh họa: phải dùng AuthVersion THẬT vừa đọc

EXEC dbo.usp_User_GetLocalCredentials @Email=@MauEmail;
-- Backend verify mật khẩu; nếu đúng, truyền UserId/AuthVersion của dòng vừa đọc:
EXEC dbo.usp_User_RecordLocalLogin
@UserId=@MauUserId,@ExpectedAuthVersion=@MauExpectedVersion;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
