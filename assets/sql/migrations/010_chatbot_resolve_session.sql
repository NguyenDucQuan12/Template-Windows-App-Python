-- =============================================================================
-- 010_chatbot_resolve_session.sql – module Chatbot (mã lỗi 52000–52099)
--
-- MỤC ĐÍCH
--   Chatbot (dự án AI_chatbot, chạy ở máy khác) cần biết "token mà app desktop
--   gửi kèm là của ai" để mỗi người chỉ thấy hội thoại của chính mình.
--   Procedure này nhận MÃ BĂM SHA-256 của token, kiểm tra y hệt điều kiện app
--   dùng khi khôi phục phiên (database_service.get_user_by_session) và trả về
--   đúng 1 dòng: UserId, Email, UserName, Privilege, ExpiresAt.
--
--   Login của chatbot chỉ được EXECUTE procedure này (qua role role_chatbot_auth):
--   KHÔNG đọc được bảng Users (mật khẩu băm, salt...), KHÔNG ghi được AuthSessions.
--   Nhờ "ownership chaining" (procedure và bảng cùng chủ dbo) nên không cần cấp
--   quyền SELECT trên bảng.
--
-- MÃ LỖI
--   52000 SESSION_INVALID     : token sai / hết hạn / đã đăng xuất / tài khoản bị khoá
--   52001 TOKEN_HASH_REQUIRED : không truyền mã băm
--
-- CÁCH CHẠY (SSMS, tài khoản DBA / db_owner)
--   1. Chạy 000_app_schema_migrations.sql trước (một lần).
--   2. Mở tệp này, chọn CSDL của app (ví dụ LabelInspection), F5.
--   3. Tạo login cho chatbot và thêm vào role: chạy scripts\sql\03_app_auth_login.sql
--      trong dự án AI_chatbot.
--   Chạy lại nhiều lần không sao. CHẠY TRÊN CSDL THỬ NGHIỆM TRƯỚC.
-- =============================================================================
SET NOCOUNT ON;
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL
    THROW 59001, N'Chưa chạy 000_app_schema_migrations.sql.', 1;
IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NULL OR OBJECT_ID(N'dbo.Users', N'U') IS NULL
    THROW 59001, N'CSDL chưa có dbo.AuthSessions / dbo.Users của mẫu.', 1;
-- Chặn xung đột: tên đã có trong CSDL mà không do migration này tạo
IF NOT EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'010_chatbot_resolve_session')
BEGIN
    IF OBJECT_ID(N'dbo.usp_Chatbot_ResolveSession') IS NOT NULL
        THROW 59002, N'Xung đột: dbo.usp_Chatbot_ResolveSession đã tồn tại.', 1;
    IF DATABASE_PRINCIPAL_ID(N'role_chatbot_auth') IS NOT NULL
        THROW 59002, N'Xung đột: role role_chatbot_auth đã tồn tại.', 1;
END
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
-- Role chỉ có đúng một quyền: EXECUTE procedure trên. Login của chatbot được
-- thêm vào role này bằng scripts\sql\03_app_auth_login.sql (dự án AI_chatbot).
IF DATABASE_PRINCIPAL_ID(N'role_chatbot_auth') IS NULL
    CREATE ROLE role_chatbot_auth AUTHORIZATION dbo;
GRANT EXECUTE ON OBJECT::dbo.usp_Chatbot_ResolveSession TO role_chatbot_auth;
IF NOT EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'010_chatbot_resolve_session')
    INSERT dbo.AppSchemaMigrations (MigrationId) VALUES (N'010_chatbot_resolve_session');
PRINT N'Xong 010_chatbot_resolve_session.';
GO
