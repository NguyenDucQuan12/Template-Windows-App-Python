/* =============================================================================
   Tệp        : 30_create_login_and_user.sql   (README cũ mục 2.7, bước 1-4)
   Mục đích   : Tạo tài khoản SQL Server cho PHẦN MỀM kết nối vào CSDL:
                  B1. LOGIN cấp máy chủ (tên + mật khẩu)  - chỉ đăng nhập được SQL Server,
                      CHƯA truy cập được CSDL nào.
                  B2. USER trong CSDL, gắn với LOGIN ở B1.
                  B3. Thêm USER vào các vai trò / cấp quyền EXECUTE.
                  B4. In ra các vai trò của USER để kiểm tra.
   Khi nào chạy: sau 00_create_database.sql (nên sau cả các bảng/procedure). Một lần cho mỗi
                máy chủ; chạy lại khi cần đổi vai trò.
   Chạy lại được không: CÓ - LOGIN/USER đã có thì bỏ qua (KHÔNG đổi mật khẩu login cũ);
                ALTER ROLE ... ADD MEMBER với thành viên đã có không gây lỗi.
   CSDL đã tạo bằng bản cũ của tệp này (USER tên ducquan_user): đổi tên USER MỘT lần trong CSDL đó rồi mới
                chạy lại, các quyền được giữ nguyên:
                    ALTER USER [ducquan_user] WITH NAME = [ducquanapp_login];
                Chưa đổi thì CREATE USER báo lỗi 15063 (login đã có USER tên khác).
   Phụ thuộc  : 00_create_database.sql. Cần quyền sysadmin hoặc securityadmin + db_owner.
   Cách chạy  : đứng ở CSDL bất kỳ (không cần chọn CSDL) > sửa khối THAM SỐ > F5.
                Tệp tự chuyển ngữ cảnh sang @DatabaseName bằng <CSDL>.sys.sp_executesql.

   BẢO MẬT:
     - ĐỔI @Password trước khi chạy (tệp từ chối chạy nếu còn mật khẩu giữ chỗ). README cũ dùng
       mật khẩu '123456789' - KHÔNG dùng lại.
     - Không lưu mật khẩu thật vào tệp này / git. Mật khẩu kết nối của phần mềm nằm trong
       cấu hình được mã hóa (xem README gốc mục 6), không nằm trong mã nguồn.
     - README cũ thêm user vào db_owner (toàn quyền CSDL). Mặc định ở đây TẮT (@AddDbOwner = 0):
       phần mềm cần đọc/ghi bảng (db_datareader + db_datawriter, vì một số truy vấn trong
       src/services/database_service.py dùng trực tiếp bảng Users/AuthSessions/UserOTP)
       và EXECUTE các procedure. Chỉ bật db_owner khi thật sự cần.
       Các trang quản trị (sao lưu, SQL Agent job, giám sát) cần quyền cấp máy chủ riêng,
       nên đăng nhập bằng tài khoản quản trị khác, không cấp cho tài khoản ứng dụng.
   ============================================================================= */
SET NOCOUNT ON;

-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName    sysname       = N'DucQuanApp';         -- CSDL mà phần mềm dùng
DECLARE @LoginName       sysname       = N'ducquanapp_login';   -- Tên LOGIN cấp máy chủ
DECLARE @Password        nvarchar(128) = N'DoiMatKhauNay!123';  -- Mật khẩu LOGIN - ĐỔI TRƯỚC KHI CHẠY
DECLARE @UserName        sysname       = N'ducquanapp_login';   -- Tên USER trong CSDL (nên trùng LOGIN)
DECLARE @CheckPolicy     bit           = 1;   -- 1 = áp chính sách mật khẩu của Windows (độ dài/độ phức tạp)
DECLARE @AddDataReader   bit           = 1;   -- 1 = thêm vào db_datareader (đọc mọi bảng)
DECLARE @AddDataWriter   bit           = 1;   -- 1 = thêm vào db_datawriter (ghi mọi bảng)
DECLARE @GrantExecute    bit           = 1;   -- 1 = GRANT EXECUTE ON SCHEMA::dbo (gọi mọi procedure dbo)
DECLARE @AddDbOwner      bit           = 0;   -- 1 = thêm vào db_owner (TOÀN QUYỀN - README cũ có bật)
-- =====================================================================================

IF @Password = N'DoiMatKhauNay!123' OR NULLIF(@Password, N'') IS NULL
BEGIN
    RAISERROR(N'Hãy đổi @Password (đang là mật khẩu giữ chỗ) rồi chạy lại.', 16, 1);
    RETURN;
END;
IF DB_ID(@DatabaseName) IS NULL
BEGIN
    RAISERROR(N'Không có CSDL [%s] - hãy chạy 00_create_database.sql trước.', 16, 1, @DatabaseName);
    RETURN;
END;

DECLARE @Sql nvarchar(max);

-- Bước 1: LOGIN cấp máy chủ. Tên dùng QUOTENAME(...) -> [ten]; mật khẩu dùng
-- QUOTENAME(@Password, '''') -> 'matkhau' (nhân đôi dấu ' bên trong, chống SQL injection).
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = @LoginName)
BEGIN
    SET @Sql = N'CREATE LOGIN ' + QUOTENAME(@LoginName)
             + N' WITH PASSWORD = ' + QUOTENAME(@Password, '''')
             + N', DEFAULT_DATABASE = ' + QUOTENAME(@DatabaseName)
             + N', CHECK_POLICY = ' + CASE WHEN @CheckPolicy = 1 THEN N'ON' ELSE N'OFF' END + N';';
    EXEC sys.sp_executesql @Sql;
    PRINT N'Đã tạo LOGIN [' + @LoginName + N'].';
END
ELSE
    PRINT N'LOGIN [' + @LoginName + N'] đã tồn tại - giữ nguyên (không đổi mật khẩu).';

-- Bước 2 + 3: chạy trong ngữ cảnh CSDL đích. "[CSDL].sys.sp_executesql" thực thi câu lệnh
-- như thể đang USE CSDL đó (USE không nhận biến nên dùng cách này).
DECLARE @ExecInDb nvarchar(400) = QUOTENAME(@DatabaseName) + N'.sys.sp_executesql';

SET @Sql = N'
IF DATABASE_PRINCIPAL_ID(@UserName) IS NULL
BEGIN
    DECLARE @s nvarchar(max) = N''CREATE USER '' + QUOTENAME(@UserName) + N'' FOR LOGIN '' + QUOTENAME(@LoginName) + N'';'';
    EXEC (@s);
    PRINT N''Đã tạo USER ['' + @UserName + N''] trong CSDL ['' + DB_NAME() + N''].'';
END
ELSE
    PRINT N''USER ['' + @UserName + N''] đã tồn tại trong CSDL ['' + DB_NAME() + N''] - bỏ qua.'';

DECLARE @u nvarchar(300) = QUOTENAME(@UserName), @r nvarchar(max) = N'''';
IF @AddDataReader = 1 SET @r += N''ALTER ROLE db_datareader ADD MEMBER '' + @u + N'';'';   -- quyền đọc dữ liệu
IF @AddDataWriter = 1 SET @r += N''ALTER ROLE db_datawriter ADD MEMBER '' + @u + N'';'';   -- quyền ghi dữ liệu
IF @GrantExecute  = 1 SET @r += N''GRANT EXECUTE ON SCHEMA::dbo TO '' + @u + N'';'';        -- gọi procedure
IF @AddDbOwner    = 1 SET @r += N''ALTER ROLE db_owner ADD MEMBER '' + @u + N'';'';        -- toàn quyền CSDL
IF @r <> N'''' EXEC (@r);

-- Bước 4: kiểm tra các vai trò của USER
SELECT dp.name AS UserName, dp.type_desc AS UserType, dr.name AS RoleName
FROM sys.database_principals dp
JOIN sys.database_role_members drm ON dp.principal_id = drm.member_principal_id
JOIN sys.database_principals dr ON drm.role_principal_id = dr.principal_id
WHERE dp.name = @UserName;';

EXEC @ExecInDb @Sql,
     N'@UserName sysname, @LoginName sysname, @AddDataReader bit, @AddDataWriter bit, @GrantExecute bit, @AddDbOwner bit',
     @UserName = @UserName, @LoginName = @LoginName, @AddDataReader = @AddDataReader,
     @AddDataWriter = @AddDataWriter, @GrantExecute = @GrantExecute, @AddDbOwner = @AddDbOwner;
GO

/* Câu lệnh tương đương (tên cố định, chỉ để tham khảo - ĐỪNG dùng mật khẩu này):
CREATE LOGIN ducquanapp_login WITH PASSWORD = '<MAT_KHAU>'
USE DucQuanApp
CREATE USER ducquanapp_login FOR LOGIN ducquanapp_login
ALTER ROLE db_datareader ADD MEMBER ducquanapp_login  -- Cấp quyền đọc dữ liệu
ALTER ROLE db_datawriter ADD MEMBER ducquanapp_login  -- cấp quyền ghi dữ liệu
ALTER ROLE db_owner ADD MEMBER ducquanapp_login       -- Cấp quyền quản trị CSDL (toàn quyền)
*/
