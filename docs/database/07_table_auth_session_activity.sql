/* =============================================================================
   Tệp        : 07_table_auth_session_activity.sql
   Đối tượng  : bảng dbo.AuthSessionActivity
   Mục đích   : Ghi lần hoạt động gần nhất của từng phiên đăng nhập. Phần mềm đang mở cập nhật
                LastSeenAt định kỳ ("nhịp hoạt động"); nhờ đó trang chủ phân biệt được phiên
                ĐANG MỞ phần mềm với phiên chỉ còn giữ đăng nhập (đã tắt phần mềm nhưng có chọn
                "ghi nhớ đăng nhập").
                Bảng tách riêng để KHÔNG phải sửa bảng dbo.AuthSessions. Xóa một phiên ở
                AuthSessions (dọn phiên cũ, xóa tài khoản) thì dòng ở đây tự xóa theo
                (ON DELETE CASCADE).
   Khi nào chạy: sau 03_table_auth_sessions.sql. CSDL đang dùng: chạy riêng tệp này một lần.
   Chạy lại được không: CÓ - bảng đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 03_table_auth_sessions.sql (FK tới dbo.AuthSessions).
   Quyền      : cần CREATE TABLE (db_owner / DBA). Tài khoản của phần mềm cần SELECT, INSERT,
                UPDATE trên bảng này: có sẵn khi tài khoản thuộc db_datareader + db_datawriter
                (mặc định của 30_create_login_and_user.sql).
   Chưa chạy tệp này: phần mềm vẫn chạy bình thường, kể cả việc đăng xuất từ xa; bảng "Phiên
                đăng nhập" ở trang chủ chỉ không biết phiên nào đang mở phần mềm.
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích. Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;
END
GO

IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NULL
    RAISERROR(N'Chưa có bảng dbo.AuthSessions - hãy chạy 03_table_auth_sessions.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.AuthSessionActivity', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AuthSessionActivity
    (
        -- Mỗi phiên đăng nhập có nhiều nhất một dòng
        SessionId BIGINT NOT NULL,
        -- Lần gần nhất phần mềm của phiên này báo "tôi đang chạy" (giờ UTC của máy chủ CSDL)
        LastSeenAt DATETIME2(7) NOT NULL CONSTRAINT DF_AuthSessionActivity_LastSeenAt DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_AuthSessionActivity PRIMARY KEY (SessionId),
        -- Xóa phiên ở AuthSessions thì xóa luôn dòng hoạt động của phiên đó
        CONSTRAINT FK_AuthSessionActivity_AuthSessions FOREIGN KEY (SessionId)
            REFERENCES dbo.AuthSessions(SessionId) ON DELETE CASCADE
    );
    PRINT N'Đã tạo bảng dbo.AuthSessionActivity.';
END
ELSE
    PRINT N'Bảng dbo.AuthSessionActivity đã tồn tại - bỏ qua.';
GO

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
