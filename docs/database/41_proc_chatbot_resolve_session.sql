/* =============================================================================
   Tệp        : 41_proc_chatbot_resolve_session.sql   (module Chatbot - tùy chọn)
   Đối tượng  : dbo.usp_Chatbot_ResolveSession (STORED PROCEDURE) + role role_chatbot_auth
   Mục đích   : Chatbot (dự án AI_chatbot, chạy ở máy khác) cần biết "token mà app desktop gửi kèm
                là của ai" để mỗi người chỉ thấy hội thoại của chính mình. Procedure nhận MÃ BĂM
                SHA-256 của token, kiểm tra y hệt điều kiện app dùng khi khôi phục phiên
                (database_service.get_user_by_session) và trả về đúng 1 dòng:
                UserId, Email, UserName, Privilege, ExpiresAt.
   Vì sao dùng procedure: login của chatbot chỉ được EXECUTE procedure này (qua role
                role_chatbot_auth), KHÔNG đọc được bảng Users (mật khẩu băm, salt...) và KHÔNG ghi
                được AuthSessions. Procedure và bảng cùng chủ dbo ("ownership chaining") nên không
                cần cấp quyền SELECT trên bảng.
   Khi nào chạy: khi Chatbot dùng APP_AUTH_METHOD=procedure (khuyên dùng khi chạy thật).
   Chạy lại được không: CÓ - CREATE OR ALTER, không đụng tới dữ liệu.
   Phụ thuộc  : bảng 01 (Users), 03 (AuthSessions) và 40 (AppSchemaMigrations).
   Quyền      : tài khoản DBA / db_owner.
   Mã lỗi THROW (module Chatbot dùng khối 52000-52099):
     52000: token sai / hết hạn / đã đăng xuất / tài khoản bị khóa
     52001: không truyền mã băm
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
                Sau đó tạo login cho chatbot và thêm vào role: chạy
                scripts\sql\03_app_auth_login.sql trong dự án AI_chatbot.
   LƯU Ý      : GIỮ NGUYÊN mã '010_chatbot_resolve_session' ghi trong dbo.AppSchemaMigrations (tên cũ
                của tệp này). CSDL đã chạy bản cũ nhận ra nhờ mã đó; đổi mã sẽ báo xung đột nhầm.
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

-- Kiểm tra điều kiện. Không đạt -> báo lỗi và SET NOEXEC ON để các batch sau KHÔNG chạy
-- (chỉ THROW thì SSMS vẫn chạy tiếp các batch sau GO).
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL
BEGIN
    RAISERROR(N'Chưa có dbo.AppSchemaMigrations: chạy 40_table_app_schema_migrations.sql trước.', 16, 1) WITH NOWAIT;
    SET NOEXEC ON;
END
ELSE IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NULL OR OBJECT_ID(N'dbo.Users', N'U') IS NULL
BEGIN
    RAISERROR(N'Chưa có dbo.Users / dbo.AuthSessions: chạy các tệp 01 và 03 trước.', 16, 1) WITH NOWAIT;
    SET NOEXEC ON;
END
-- Chặn xung đột: tên đã có trong CSDL mà không do tệp này tạo
ELSE IF NOT EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'010_chatbot_resolve_session')
     AND (OBJECT_ID(N'dbo.usp_Chatbot_ResolveSession') IS NOT NULL
          OR DATABASE_PRINCIPAL_ID(N'role_chatbot_auth') IS NOT NULL)
BEGIN
    RAISERROR(N'Xung đột: dbo.usp_Chatbot_ResolveSession hoặc role_chatbot_auth đã tồn tại, không do tệp này tạo.', 16, 1) WITH NOWAIT;
    SET NOEXEC ON;
END
GO
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO

CREATE OR ALTER PROCEDURE dbo.usp_Chatbot_ResolveSession
    @TokenHash BINARY(32)
AS
BEGIN
    SET NOCOUNT ON;
    IF @TokenHash IS NULL
        THROW 52001, N'Thiếu mã băm token.', 1;

    -- Điều kiện GIỐNG HỆT database_service.get_user_by_session của app
    IF NOT EXISTS (
        SELECT 1
        FROM dbo.AuthSessions AS s
        JOIN dbo.Users AS u ON u.UserId = s.UserId
        WHERE s.TokenHash = @TokenHash
          AND s.RevokedAt IS NULL
          AND s.ExpiresAt > SYSUTCDATETIME()
          AND u.IsActivate = 1
          AND s.AuthVersion = u.AuthVersion)
        THROW 52000, N'Phiên đăng nhập không hợp lệ hoặc đã hết hạn.', 1;

    SELECT TOP (1) u.UserId, u.Email, u.UserName, u.Privilege, s.ExpiresAt
    FROM dbo.AuthSessions AS s
    JOIN dbo.Users AS u ON u.UserId = s.UserId
    WHERE s.TokenHash = @TokenHash
      AND s.RevokedAt IS NULL
      AND s.ExpiresAt > SYSUTCDATETIME()
      AND u.IsActivate = 1
      AND s.AuthVersion = u.AuthVersion;
END;
GO

-- Role chỉ có đúng một quyền: EXECUTE procedure trên. Login của chatbot được thêm vào role này
-- bằng scripts\sql\03_app_auth_login.sql (dự án AI_chatbot).
IF DATABASE_PRINCIPAL_ID(N'role_chatbot_auth') IS NULL
    CREATE ROLE role_chatbot_auth AUTHORIZATION dbo;
GRANT EXECUTE ON OBJECT::dbo.usp_Chatbot_ResolveSession TO role_chatbot_auth;
IF NOT EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'010_chatbot_resolve_session')
    INSERT dbo.AppSchemaMigrations (MigrationId) VALUES (N'010_chatbot_resolve_session');
PRINT N'Đã tạo/cập nhật dbo.usp_Chatbot_ResolveSession và role role_chatbot_auth.';
GO

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection).
   Token mẫu không có thật nên kết quả đúng là lỗi 52000.
   ----------------------------------------------------------------------------
DECLARE @MauTokenHash BINARY(32) = HASHBYTES('SHA2_256', 'token-khong-co-that');

EXEC dbo.usp_Chatbot_ResolveSession @TokenHash=@MauTokenHash;
*/

-- Tắt chốt an toàn (nếu đã bật ở trên) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
