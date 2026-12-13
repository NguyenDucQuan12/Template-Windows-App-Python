/* =============================================================================
   Tệp        : 01_table_users.sql   (README cũ mục 2.1)
   Đối tượng  : bảng dbo.Users + ràng buộc UQ_Email (dự phòng); xóa chỉ mục thừa UX_Users_Email (CSDL cũ)
   Mục đích   : Bảng thông tin đăng nhập: UserId (16 ký tự HEX), email, hash/salt mật khẩu,
                trạng thái kích hoạt, quyền (Privilege), AuthVersion (tăng mỗi khi thông tin
                xác thực thay đổi để vô hiệu hóa phiên cũ)...
   Khi nào chạy: sau 00_create_database.sql, trước mọi bảng khác (các bảng khác có FK tới Users).
   Chạy lại được không: CÓ - bảng/ràng buộc/chỉ mục đã có thì bỏ qua (KHÔNG sửa bảng cũ:
                nếu bảng cũ khác cấu trúc, tệp này không tự đổi).
   Phụ thuộc  : 00_create_database.sql.
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : KHÔNG đổi tên bảng/cột/ràng buộc/chỉ mục - mã nguồn và check_sql_conflicts.py
                dựa vào các tên này.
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

-- 1. Bảng Users
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Users
    (
        UserId VARCHAR(16) NOT NULL,
        UserName NVARCHAR(200) NOT NULL,
        Email NVARCHAR(320) NOT NULL,
        -- OAuth chưa đặt mật khẩu nội bộ: cả hai cột có thể NULL.
        -- Hash tự chứa salt/tham số thì PasswordSalt có thể NULL.
        PasswordHash NVARCHAR(500) NULL,
        PasswordSalt NVARCHAR(500) NULL,
        IsActivate BIT NOT NULL
            CONSTRAINT DF_Users_IsActive DEFAULT (0),
        ActivatedAt DATETIME2(7) NULL,
        Privilege NVARCHAR(50) NOT NULL
            CONSTRAINT DF_Users_Privilege DEFAULT (N'User'),
        Status NVARCHAR(50) NULL,

        CreatedAt DATETIME2(7) NOT NULL
            CONSTRAINT DF_Users_CreatedAt DEFAULT SYSUTCDATETIME(),
        UpdatedAt DATETIME2(7) NOT NULL
            CONSTRAINT DF_Users_UpdatedAt DEFAULT SYSUTCDATETIME(),
        LastLoginAt DATETIME2(7) NULL,
        AuthVersion INT NOT NULL
            CONSTRAINT DF_Users_AuthVersion DEFAULT (1),

        -- Khóa chính
        CONSTRAINT PK_Users PRIMARY KEY (UserId),
        CONSTRAINT UQ_Users_Email UNIQUE (Email)
    );
    PRINT N'Đã tạo bảng dbo.Users.';
END
ELSE
    PRINT N'Bảng dbo.Users đã tồn tại - bỏ qua.';
GO

-- 2. (Dự phòng) Bảng Users tạo từ bản cũ mà QUÊN ràng buộc duy nhất cho Email:
--    chỉ thêm UQ_Email khi chưa có UQ_Users_Email lẫn UQ_Email. Bảng tạo ở bước 1 đã có
--    UQ_Users_Email nên bước này sẽ bỏ qua.
IF NOT EXISTS (SELECT 1 FROM sys.key_constraints
               WHERE parent_object_id = OBJECT_ID(N'dbo.Users')
                 AND type = 'UQ' AND name IN (N'UQ_Users_Email', N'UQ_Email'))
BEGIN
    -- Thêm ràng buộc cho bảng nếu quên lúc tạo
    ALTER TABLE dbo.Users
    ADD CONSTRAINT UQ_Email UNIQUE (Email);
    PRINT N'Đã thêm ràng buộc UQ_Email.';
END
GO

-- 3. Ràng buộc UNIQUE ở trên đã tự tạo một chỉ mục duy nhất trên Email (dùng cho tìm kiếm theo
--    email). Bản cũ tạo thêm chỉ mục UX_Users_Email trên cùng cột -> trùng chức năng, tốn thêm dung
--    lượng và mỗi lần ghi. Xóa nó nếu CSDL cũ còn, CHỈ KHI đã có ràng buộc UNIQUE thay thế.
IF EXISTS (SELECT 1 FROM sys.indexes
           WHERE object_id = OBJECT_ID(N'dbo.Users') AND name = N'UX_Users_Email')
   AND EXISTS (SELECT 1 FROM sys.key_constraints
               WHERE parent_object_id = OBJECT_ID(N'dbo.Users')
                 AND type = 'UQ' AND name IN (N'UQ_Users_Email', N'UQ_Email'))
BEGIN
    DROP INDEX UX_Users_Email ON dbo.Users;
    PRINT N'Đã xóa chỉ mục thừa UX_Users_Email (đã có ràng buộc UNIQUE trên Email).';
END
GO

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
