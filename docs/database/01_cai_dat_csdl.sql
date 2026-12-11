/* =============================================================================
   CÀI ĐẶT CƠ SỞ DỮ LIỆU CHO DỰ ÁN MẪU Template-Windows-App-Python
   -----------------------------------------------------------------------------
   Tổng hợp từ README.md (mục 2 -> 2.7) của dự án mẫu. Gồm:
     PHẦN 1  Tạo CSDL và login SQL Server            (cơ sở dữ liệu master)
     PHẦN 2  Tạo 5 bảng + index                       (Users, UserProfiles, AuthSessions,
                                                       UserOTP, UserExternalLogin)
     PHẦN 3  Tạo 16 stored procedure
     PHẦN 4  Tạo tài khoản quản trị đầu tiên để đăng nhập phần mềm
     PHẦN 5  Tạo user trong CSDL và cấp quyền cho login của phần mềm
     PHẦN 6  Tổng kết

   CÁCH CHẠY (chi tiết: docs/database/README.md)
     1. Mở SSMS bằng tài khoản có quyền sysadmin (hoặc dbcreator + securityadmin).
     2. File > Open > tệp này.
     3. BẬT SQLCMD MODE: menu Query > SQLCMD Mode (bắt buộc, vì biến dùng cú pháp :setvar).
     4. Sửa các giá trị ở PHẦN 0 bên dưới, rồi bấm Execute (F5).
   Chạy lại bao nhiêu lần cũng được: đối tượng đã có thì giữ nguyên, procedure được cập nhật
   bằng CREATE OR ALTER, tài khoản quản trị đã có thì bỏ qua.
   ============================================================================= */

/* =============================================================================
   PHẦN 0: BIẾN - CHỈ SỬA Ở ĐÂY
   Giá trị đặt trong dấu "...". Không dùng dấu ' hoặc " bên trong giá trị.
   ============================================================================= */

-- ---- Cơ sở dữ liệu
:setvar DbName              "DucQuanApp"
-- Thư mục chứa tệp .mdf/.ldf trên MÁY SQL SERVER. Để trống "" = thư mục mặc định của SQL Server
:setvar DbDataPath          ""

-- ---- Login SQL Server mà phần mềm dùng để kết nối (khớp với DB_USER/DB_PASSWORD trong .env)
:setvar AppLogin            "ducquan_user"
-- BẮT BUỘC đổi mật khẩu dưới đây, script sẽ dừng nếu còn giữ nguyên giá trị mẫu
:setvar AppLoginPassword    "DOI_MAT_KHAU_NAY"
-- ON = áp chính sách mật khẩu của Windows (khuyên dùng); OFF = cho phép mật khẩu đơn giản
:setvar LoginCheckPolicy    "ON"

-- ---- Mức quyền của login trong CSDL
--   OWNER     : db_datareader + db_datawriter + db_owner (giống README gốc, toàn quyền CSDL)
--   READWRITE : db_datareader + db_datawriter + EXECUTE trên schema dbo
--   EXECUTE   : chỉ EXECUTE trên schema dbo (ít quyền nhất: phần mềm chỉ gọi procedure)
:setvar AppAccessMode       "OWNER"
-- 1 = cấp VIEW SERVER STATE cho login (để trang Giám sát xem được dịch vụ/yêu cầu đang chạy)
:setvar GrantViewServerState "0"

-- ---- Tài khoản quản trị đầu tiên của phần mềm (bảng Users). 0 = không tạo
:setvar CreateAdmin         "1"
-- Để trống "" = tự sinh mã 16 ký tự hex giống procedure usp_User_RegisterLocal
:setvar AdminUserId         ""
:setvar AdminName           "Quản trị viên"
:setvar AdminEmail          "admin@example.com"
:setvar AdminPrivilege      "Admin"
-- Hash/Salt tạo bằng src/services/hash.py (Hash.scrypt). Giá trị mẫu dưới đây ứng với mật khẩu: 123456789
-- -> Đăng nhập xong hãy đổi mật khẩu, hoặc tạo hash mới theo docs/database/README.md mục 4.
:setvar AdminPasswordHash   "152a4a4f24e8481810b9b01c1ef148034f38c17fb40175e29201b767906558f455032735d0f144f052bd10bac553191dbd02c8d3d3c594023c8517ea72f47955"
:setvar AdminPasswordSalt   "ca5e4c62a549cbe349b5cb78822ad671"

-- Dừng toàn bộ script ngay khi có lỗi
:on error exit
GO

/* ---- Kiểm tra SQLCMD Mode và giá trị biến ---------------------------------- */
SET NOEXEC OFF;
IF N'$(DbName)' = N'$' + N'(DbName)'
BEGIN
    RAISERROR(N'CHƯA BẬT SQLCMD MODE: chọn menu Query > SQLCMD Mode rồi chạy lại. Script không thay đổi gì.', 16, 1);
    SET NOEXEC ON;   -- các lệnh phía sau chỉ được biên dịch, không thực thi
END
GO
IF N'$(AppLoginPassword)' IN (N'', N'DOI_MAT_KHAU_NAY')
    RAISERROR(N'Hãy đổi biến AppLoginPassword ở PHẦN 0 trước khi chạy.', 16, 1);
IF UPPER(N'$(LoginCheckPolicy)') NOT IN (N'ON', N'OFF')
    RAISERROR(N'LoginCheckPolicy chỉ nhận ON hoặc OFF.', 16, 1);
IF UPPER(N'$(AppAccessMode)') NOT IN (N'OWNER', N'READWRITE', N'EXECUTE')
    RAISERROR(N'AppAccessMode chỉ nhận OWNER, READWRITE hoặc EXECUTE.', 16, 1);
IF N'$(CreateAdmin)' = N'1' AND (LEN(N'$(AdminEmail)') = 0 OR CHARINDEX(N'@', N'$(AdminEmail)') = 0)
    RAISERROR(N'AdminEmail không hợp lệ.', 16, 1);
IF N'$(CreateAdmin)' = N'1' AND LEN(N'$(AdminUserId)') NOT IN (0, 16)
    RAISERROR(N'AdminUserId phải để trống hoặc đúng 16 ký tự.', 16, 1);
GO
PRINT N'== Cài đặt CSDL [$(DbName)] cho login [$(AppLogin)] trên máy chủ ' + @@SERVERNAME;
GO

/* =============================================================================
   PHẦN 1: TẠO CSDL VÀ LOGIN (README mục 2 và 2.7 - bước 1)
   ============================================================================= */
USE master;
GO
IF DB_ID(N'$(DbName)') IS NULL
BEGIN
    DECLARE @db sysname = N'$(DbName)', @path NVARCHAR(400) = N'$(DbDataPath)', @sql NVARCHAR(MAX);
    IF LEN(@path) = 0
        SET @sql = N'CREATE DATABASE ' + QUOTENAME(@db) + N';';
    ELSE
    BEGIN
        IF RIGHT(@path, 1) <> N'\' SET @path = @path + N'\';
        SET @sql = N'CREATE DATABASE ' + QUOTENAME(@db)
            + N' ON PRIMARY (NAME = N''' + REPLACE(@db, N'''', N'''''') + N''', FILENAME = N'''
            + REPLACE(@path + @db + N'.mdf', N'''', N'''''') + N''')'
            + N' LOG ON (NAME = N''' + REPLACE(@db + N'_log', N'''', N'''''') + N''', FILENAME = N'''
            + REPLACE(@path + @db + N'_log.ldf', N'''', N'''''') + N''');';
    END;
    EXEC sys.sp_executesql @sql;
    PRINT N'  + Đã tạo CSDL [$(DbName)]';
END
ELSE PRINT N'  = CSDL [$(DbName)] đã có - giữ nguyên';
GO

IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'$(AppLogin)')
BEGIN
    DECLARE @sql NVARCHAR(MAX) =
        N'CREATE LOGIN ' + QUOTENAME(N'$(AppLogin)')
        + N' WITH PASSWORD = N''' + REPLACE(N'$(AppLoginPassword)', N'''', N'''''') + N''''
        + N', DEFAULT_DATABASE = ' + QUOTENAME(N'$(DbName)')
        + N', CHECK_POLICY = ' + UPPER(N'$(LoginCheckPolicy)') + N';';
    EXEC sys.sp_executesql @sql;
    PRINT N'  + Đã tạo login [$(AppLogin)]';
END
ELSE PRINT N'  = Login [$(AppLogin)] đã có - KHÔNG đổi mật khẩu (xem README mục 6 nếu cần đổi)';
GO

IF N'$(GrantViewServerState)' = N'1'
BEGIN
    DECLARE @sql NVARCHAR(MAX) = N'GRANT VIEW SERVER STATE TO ' + QUOTENAME(N'$(AppLogin)') + N';';
    EXEC sys.sp_executesql @sql;
    PRINT N'  + Đã cấp VIEW SERVER STATE cho [$(AppLogin)]';
END;
GO

/* =============================================================================
   PHẦN 2: TẠO BẢNG (README mục 2.1 -> 2.5)
   Bảng đã có thì giữ nguyên (không ALTER, không xóa dữ liệu).
   ============================================================================= */
USE [$(DbName)];
GO

-- ---- dbo.Users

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
    PRINT N'  + Đã tạo bảng dbo.Users';
END
ELSE PRINT N'  = Bảng dbo.Users đã có - giữ nguyên';
GO

-- Index theo README gốc (trùng chức năng với UQ_Users_Email, giữ để giống mẫu)
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'UX_Users_Email' AND object_id = OBJECT_ID(N'dbo.Users'))
    CREATE UNIQUE INDEX UX_Users_Email
    ON dbo.Users(Email);
GO

-- ---- dbo.UserProfiles

IF OBJECT_ID(N'dbo.UserProfiles', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserProfiles
    (
        UserId VARCHAR(16) NOT NULL,
        FullName NVARCHAR(200) NULL,
        PhoneNumber NVARCHAR(30) NULL,
        DateOfBirth DATE NULL,
        Address NVARCHAR(500) NULL,
        AvatarUrl NVARCHAR(2048) NULL,
        CreatedAt DATETIME2(7) NOT NULL
            CONSTRAINT DF_UserProfiles_CreatedAt DEFAULT SYSUTCDATETIME(),
        UpdatedAt DATETIME2(7) NOT NULL
            CONSTRAINT DF_UserProfiles_UpdatedAt DEFAULT SYSUTCDATETIME(),
        -- Khóa chính
        CONSTRAINT PK_UserProfiles PRIMARY KEY (UserId),
        -- Khóa ngoại và quy tắc xóa: Xóa người dùng ở Users sẽ tự động xóa hồ sơ tương ứng ở UserProfiles
        CONSTRAINT FK_UserProfiles_Users FOREIGN KEY (UserId)
            REFERENCES dbo.Users (UserId) ON DELETE CASCADE
    );
    PRINT N'  + Đã tạo bảng dbo.UserProfiles';
END
ELSE PRINT N'  = Bảng dbo.UserProfiles đã có - giữ nguyên';
GO

-- ---- dbo.AuthSessions

IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AuthSessions
    (
        SessionId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AuthSessions PRIMARY KEY,
        UserId VARCHAR(16) NOT NULL,
        UserEmail NVARCHAR(256) NOT NULL,
        AuthVersion INT NOT NULL,
        TokenHash BINARY(32) NOT NULL,
        DeviceInfo NVARCHAR(256) NULL,
        CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_AuthSessions_CreatedAt DEFAULT SYSUTCDATETIME(),
        ExpiresAt DATETIME2(7) NOT NULL,
        RevokedAt DATETIME2(7) NULL,
        -- Định nghĩa các Ràng buộc (Constraints)
        CONSTRAINT UQ_AuthSessions_TokenHash UNIQUE(TokenHash),
        -- Khi xóa tài khoản ở Users thì cũng xóa các dòng ở AuthSession
        CONSTRAINT FK_AuthSessions_Users FOREIGN KEY(UserId)
            REFERENCES dbo.Users(UserId) ON DELETE CASCADE,
        CONSTRAINT CK_AuthSessions_AuthVersion CHECK(AuthVersion>=1),
        CONSTRAINT CK_AuthSessions_Expires CHECK(ExpiresAt>CreatedAt)
    );
    PRINT N'  + Đã tạo bảng dbo.AuthSessions';
END
ELSE PRINT N'  = Bảng dbo.AuthSessions đã có - giữ nguyên';
GO

-- 2. Tạo các chỉ mục (Indexes) tối ưu hiệu năng
-- Index tìm kiếm phiên hoạt động theo User và sắp xếp theo Session mới nhất
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_AuthSession_UserActive' AND object_id = OBJECT_ID(N'dbo.AuthSessions'))
    CREATE INDEX IX_AuthSession_UserActive
    ON dbo.AuthSessions (UserEmail, SessionId DESC)
    INCLUDE (ExpiresAt, CreatedAt, DeviceInfo)
    WHERE RevokedAt IS NULL;
GO

-- Index phục vụ cho việc dọn dẹp các token đã hết hạn (Cron job/Clean up)
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_AuthSession_Expiry' AND object_id = OBJECT_ID(N'dbo.AuthSessions'))
    CREATE INDEX IX_AuthSession_Expiry
    ON dbo.AuthSessions (ExpiresAt);
GO

-- Index phục vụ tìm kiếm các phiên đã bị hủy (Filtered Index)
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'IX_AuthSession_Revoked' AND object_id = OBJECT_ID(N'dbo.AuthSessions'))
    CREATE INDEX IX_AuthSession_Revoked
    ON dbo.AuthSessions (RevokedAt)
    WHERE RevokedAt IS NOT NULL;
GO

-- ---- dbo.UserOTP

IF OBJECT_ID(N'dbo.UserOTP', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserOTP
    (
        UserId VARCHAR(16) NOT NULL,
        Purpose NVARCHAR(100) NOT NULL,
        ChallengeId VARCHAR(32) NOT NULL,
        CodeHash BINARY(32) NOT NULL,
        AuthVersion INT NOT NULL,
        Attempts INT NOT NULL CONSTRAINT DF_UserOTP_Attempts DEFAULT(0),
        CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_UserOTP_CreatedAt DEFAULT SYSUTCDATETIME(),
        ExpiresAt DATETIME2(7) NOT NULL,
        ConsumedAt DATETIME2(7) NULL,
        CONSTRAINT PK_UserOTP PRIMARY KEY(UserId,Purpose),
        CONSTRAINT FK_UserOTP_Users FOREIGN KEY(UserId)
            REFERENCES dbo.Users(UserId) ON DELETE CASCADE,
        CONSTRAINT CK_UserOTP_Attempts CHECK(Attempts BETWEEN 0 AND 5),
        CONSTRAINT CK_UserOTP_AuthVersion CHECK(AuthVersion>=1),
        CONSTRAINT CK_UserOTP_Expires CHECK(ExpiresAt>CreatedAt)
    );
    PRINT N'  + Đã tạo bảng dbo.UserOTP';
END
ELSE PRINT N'  = Bảng dbo.UserOTP đã có - giữ nguyên';
GO

-- ---- dbo.UserExternalLogin

IF OBJECT_ID(N'dbo.UserExternalLogin', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserExternalLogin
    (
        UserId VARCHAR(16) NOT NULL,
        UserEmail NVARCHAR(320) NOT NULL,
        Provider NVARCHAR(50) NOT NULL,
        -- BIN2 giúp so sánh định danh theo quy tắc nhị phân, phân biệt chữ hoa và chữ thường
        ProviderUserId NVARCHAR(255) COLLATE Latin1_General_100_BIN2 NOT NULL,
        ProviderEmail NVARCHAR(320) NULL,
        CreatedAt DATETIME2(7) NOT NULL,
        UpdatedAt DATETIME2(7) NOT NULL,

        -- Khóa chính
        CONSTRAINT PK_UserExternalLogin PRIMARY KEY (Provider, ProviderUserId),
        -- Khóa ngoại và quy tắc xóa: Xóa userId ở User sẽ xóa dòng tương ứng ở UserExternalLogin
        CONSTRAINT FK_UserExternalLogin_Users FOREIGN KEY (UserId)
            REFERENCES dbo.Users (UserId) ON DELETE CASCADE
    );
    PRINT N'  + Đã tạo bảng dbo.UserExternalLogin';
END
ELSE PRINT N'  = Bảng dbo.UserExternalLogin đã có - giữ nguyên';
GO

-- Index theo README gốc (trùng với khóa chính, giữ để giống mẫu)
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'UX_ExternalLogin_Provider_ProviderUserId' AND object_id = OBJECT_ID(N'dbo.UserExternalLogin'))
    CREATE UNIQUE INDEX UX_ExternalLogin_Provider_ProviderUserId
    ON dbo.UserExternalLogin(Provider, ProviderUserId);
GO

/* =============================================================================
   PHẦN 3: TẠO STORED PROCEDURE (README mục 2.6)
   usp_User_Get, usp_User_List, usp_User_RegisterLocal, usp_User_LoginExternal, usp_User_UpdateProfile, usp_User_Delete, usp_User_LinkExternal, usp_User_UnlinkExternal, usp_User_Activate, usp_User_SetStatus, usp_User_ChangeEmail, usp_User_GetLocalCredentials, usp_User_RecordLocalLogin, usp_User_SetPassword, usp_User_Deactivate, usp_UpdateLastLoginAt
   CREATE OR ALTER: chạy lại sẽ cập nhật procedure theo nội dung mới nhất.
   ============================================================================= */
USE [$(DbName)];
GO

-- ---------------------------------------------------------------------------
-- 1. dbo.usp_User_Get  (README: 1. Procedure lấy thông tin chi tiết 1 người)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_Get
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
    -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
    SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
    SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
    DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
    IF @UserId IS NOT NULL
    BEGIN
        SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
    END
    ELSE IF @Email IS NOT NULL
    BEGIN
        -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
        SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
        FROM dbo.Users AS u
        WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
        IF @EmailMatches>1
            THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
    END
    -- ID không tồn tại không được chuyển sang tìm một email khác.
    IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
    SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
           p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
           u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
           p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
           CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
    FROM dbo.Users AS u
    LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
    WHERE u.UserId=@Id;
    SELECT Provider,ProviderUserId,ProviderEmail,CreatedAt,UpdatedAt
    FROM dbo.UserExternalLogin WHERE UserId=@Id ORDER BY Provider,ProviderUserId;
END;
GO

-- ---------------------------------------------------------------------------
-- 2. dbo.usp_User_List  (README: 2. Danh sách người dùng sử dụng phân trang)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_List
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL,
    @PageNumber INT=1, @PageSize INT=20
AS
BEGIN
    SET NOCOUNT ON;
    IF @PageNumber IS NULL OR @PageNumber<1 OR @PageSize IS NULL OR @PageSize<1 OR @PageSize>200
        THROW 51101,N'Trang phải >=1; số dòng mỗi trang từ 1 đến 200.',1;
    -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
    -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
    SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
    SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
    DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
    IF @UserId IS NOT NULL
    BEGIN
        SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
    END
    ELSE IF @Email IS NOT NULL
    BEGIN
        -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
        SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
        FROM dbo.Users AS u
        WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
        IF @EmailMatches>1
            THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
    END
    -- ID không tồn tại không được chuyển sang tìm một email khác.
    DECLARE @All BIT=CASE WHEN @UserId IS NULL AND @Email IS NULL THEN 1 ELSE 0 END;
    SELECT COUNT_BIG(*) AS TotalRows FROM dbo.Users WHERE @All=1 OR UserId=@Id;
    SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
           p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
           u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
           p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
           CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
    FROM dbo.Users AS u
    LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
    WHERE @All=1 OR u.UserId=@Id
    ORDER BY u.CreatedAt DESC,u.UserId
    OFFSET (CONVERT(BIGINT,@PageNumber)-1)*@PageSize ROWS FETCH NEXT @PageSize ROWS ONLY;
END;
GO

-- ---------------------------------------------------------------------------
-- 3. dbo.usp_User_RegisterLocal  (README: 3. Tạo tài khoản đăng nhập nội bộ và hồ sơ người dùng)
-- ---------------------------------------------------------------------------
/* Tạo tài khoản nội bộ và hồ sơ.
   Thu thập dữ liệu nghiệp vụ; UserId/thời gian/quyền/trạng thái do hệ thống đặt.
   Không cho người đăng ký tự chọn quyền Admin hay trạng thái kích hoạt.
   Tài khoản ban đầu IsActivate=0; gọi Activate sau bước xác minh/phê duyệt.
   FullName bắt buộc ở luồng này; SĐT/ngày sinh/địa chỉ/ảnh có thể bổ sung sau.
   Ghi nhiều bảng trong cùng transaction: hoặc hoàn thành hết, hoặc rollback hết.
   Application lock ngăn hai procedure ghi trong bộ này tranh chấp tạo/liên kết.
*/
CREATE OR ALTER PROCEDURE [dbo].[usp_User_RegisterLocal]

	-- Các trường thông tin ghi vào CSDL
    @Email NVARCHAR(320), 
	@UserName NVARCHAR(200), 
	@PasswordHash NVARCHAR(500),
	@PasswordSalt NVARCHAR(500)=NULL,
    @FullName NVARCHAR(200), 
	@PhoneNumber NVARCHAR(30)=NULL,
    @DateOfBirth DATE=NULL, 
	@Address NVARCHAR(500)=NULL,
    @AvatarUrl NVARCHAR(2048)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;

	-- Tạo bảng Result chứa kết quả sau cùng
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);

    BEGIN TRY
        BEGIN TRANSACTION;

		-- Tạo khóa và lấy khóa để tiến hành
        DECLARE @LockResult INT;
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;

		-- Lấy thời gian hiện tại
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
		-- Xác thực lại địa chỉ email
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        IF @Email IS NULL OR @Email NOT LIKE N'%_@_%._%'
            THROW 51105,N'Email không hợp lệ.',1;

		-- Kiểm tra xem địa chỉ email này đã đăng ký chưa
        IF EXISTS(SELECT 1 FROM dbo.Users WHERE LOWER(LTRIM(RTRIM(Email)))=@Email COLLATE Latin1_General_100_CI_AS)
            THROW 51106,N'Email đã có tài khoản. Không thể đăng ký mới.',1;


		-- Chuẩn hóa lại tên người dùng
        SET @UserName=NULLIF(LTRIM(RTRIM(@UserName)),N'');
        SET @FullName=NULLIF(LTRIM(RTRIM(@FullName)),N'');

		-- Xác thực tên và mật khẩu
        IF @UserName IS NULL OR @FullName IS NULL OR NULLIF(LTRIM(RTRIM(@PasswordHash)),N'') IS NULL
            THROW 51107,N'Phải có tên hiển thị, họ tên và hash mật khẩu.',1;

        IF @DateOfBirth>CONVERT(DATE,@Now) THROW 51108,N'Ngày sinh không được ở tương lai.',1;

		-- Sinh 8 byte ngẫu nhiên thành 16 ký tự HEX. Không cắt GUID.
        DECLARE @Id VARCHAR(16);
        SET @Id=CONVERT(VARCHAR(16),CRYPT_GEN_RANDOM(8),2);
		-- Kiểm tra lại để xử lý va chạm; PK vẫn là lớp bảo vệ cuối cùng.
        WHILE EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id)
            SET @Id=CONVERT(VARCHAR(16),CRYPT_GEN_RANDOM(8),2);

		-- Thêm bản ghi dữ liệu đăng nhập cho người dùng
        INSERT dbo.Users
				(UserId, UserName, Email, PasswordHash, PasswordSalt, IsActivate,
				ActivatedAt, Privilege, Status, CreatedAt, UpdatedAt)
        VALUES
				(@Id, @UserName, @Email, @PasswordHash, @PasswordSalt, 0, NULL, N'User', NULL, @Now, @Now);

		-- Thêm bản ghi cho dữ liệu cá nhân người dùng
        INSERT dbo.UserProfiles
				(UserId, FullName, PhoneNumber, DateOfBirth, Address, AvatarUrl, CreatedAt, UpdatedAt)
        VALUES
				(@Id, @FullName, NULLIF(LTRIM(RTRIM(@PhoneNumber)), N''), @DateOfBirth, NULLIF(LTRIM(RTRIM(@Address)), N''), NULLIF(LTRIM(RTRIM(@AvatarUrl)), N''), @Now, @Now);

        -- Gán kết quả vào bảng Result để trả thông tin về cho người dùng
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword

        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;

        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;
END;
GO

-- ---------------------------------------------------------------------------
-- 4. dbo.usp_User_LoginExternal  (README: 4. Tạo tài khoản mới khi đăng nhập bằng Google hoặc Facebook)
-- ---------------------------------------------------------------------------
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO

/*
Đăng nhập Google/Facebook SAU khi backend xác thực token.
result_code là KẾT QUẢ
LINK_REQUIRED: định danh ngoài chưa liên kết nhưng email chính đã tồn tại.
CREATED_PENDING: đã tạo đủ ba bảng, quyền User, IsActivate=0, chờ duyệt.
ACCOUNT_INACTIVE: định danh đã liên kết nhưng tài khoản có IsActivate=0.
LOGIN_ALLOWED: định danh đã liên kết và tài khoản có IsActivate=1.
*/
CREATE OR ALTER PROCEDURE dbo.usp_User_LoginExternal
    @Provider NVARCHAR(50),
    @ProviderUserId NVARCHAR(255),
    @AccountEmail NVARCHAR(320) = NULL,
    @ProviderEmail NVARCHAR(320) = NULL,
    @UserName NVARCHAR(200) = NULL,
    @FullName NVARCHAR(200) = NULL,
    @PhoneNumber NVARCHAR(30) = NULL,
    @DateOfBirth DATE = NULL,
    @Address NVARCHAR(500) = NULL,
    @AvatarUrl NVARCHAR(2048) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT <> 0
        THROW 51102, N'Procedure cần kết nối không có transaction bao ngoài.', 1;

    DECLARE @ResultCode NVARCHAR(32) = NULL;
    DECLARE @Id VARCHAR(16) = NULL;
    DECLARE @Email NVARCHAR(320) = NULL;
    DECLARE @IsActivate BIT = NULL;

	-- Bảng kết quả trả về kết quả cùng @Result_code
	-- Chỉ trả về các tham số trong bảng này theo thứ tự khai báo ở hàm SELECT cuối cùng
    DECLARE @Result TABLE
    (
        UserId VARCHAR(16), UserName NVARCHAR(200), Email NVARCHAR(320),
        FullName NVARCHAR(200), Privilege NVARCHAR(50), IsActivate BIT,
        Provider NVARCHAR(200), ProviderUserId NVARCHAR(255), AuthVersion INT
    );

    BEGIN TRY
        BEGIN TRANSACTION;

        -- Cùng tên khóa với các procedure quản lý người dùng còn lại để tránh race condition
        DECLARE @LockResult INT;
        EXEC @LockResult = sys.sp_getapplock
            @Resource = N'UserManagement.Write',
            @LockMode = N'Exclusive',
            @LockOwner = N'Transaction',
            @LockTimeout = 10000;

        IF @LockResult < 0
            THROW 51103, N'Không lấy được khóa cập nhật; thử lại có giới hạn.', 1;
		
		-- Lấy thời gian hiện tại
        DECLARE @Now DATETIME2(7) = SYSUTCDATETIME();
        SET @Provider = LOWER(LTRIM(RTRIM(@Provider)));
		-- Xác thực Provider chỉ cho phép là Google/Facebook
        IF @Provider IS NULL
           OR @Provider NOT IN (N'google', N'facebook')
           OR NULLIF(LTRIM(RTRIM(@ProviderUserId)), N'') IS NULL
            THROW 51109, N'Provider/ProviderUserId không hợp lệ.', 1;

        -- Tìm kiếm trên DB xem có người dùng nào đã kết nối tới Provider và có ID không
        SELECT @Id = e.UserId
        FROM dbo.UserExternalLogin AS e
        WHERE e.Provider = @Provider
          AND e.ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;

		-- Nếu có UserId thỏa mãn thì tức là đã liên kết với Google/Facebook
        IF @Id IS NOT NULL
        BEGIN
            -- Kiểm tra xem người dùng có bị khóa hay không
            SELECT @IsActivate = u.IsActivate
            FROM dbo.Users AS u
            WHERE u.UserId = @Id;

            -- Bình thường FK đã ngăn trường hợp này; nếu có thì là lỗi dữ liệu.
            IF @IsActivate IS NULL
                THROW 51100, N'Liên kết không có tài khoản Users hợp lệ.', 1;

			-- IsActivate = 0 nghĩa là đang bị khóa tài khoản, trả thông báo tới người dùng
			-- Không cập nhật LastLoginAt, không tự kích hoạt lại.
            IF @IsActivate = 0
            BEGIN
                SET @ResultCode = N'ACCOUNT_INACTIVE';
            END
			-- Cón nếu không bị khóa thì cho phép đăng nhập
            ELSE
            BEGIN
                SET @ResultCode = N'LOGIN_ALLOWED';

				-- Cập nhật lại email của người dùng với email từ Provide
                UPDATE dbo.UserExternalLogin
                SET ProviderEmail = @ProviderEmail,
                    UpdatedAt = @Now
                WHERE Provider = @Provider
                  AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;

				-- Cập nhật thời gian login
                UPDATE dbo.Users
                SET LastLoginAt = @Now
                WHERE UserId = @Id;
            END;
        END
		-- Nếu không tìm thấy người dùng thì có nghĩa là người dùng chưa liên kết với Google/Facebook
        ELSE
        BEGIN
            -- Xác thực email trả về từ nhà cung cấp
            SET @Email = NULLIF(LOWER(LTRIM(RTRIM(@ProviderEmail))), N'');

            IF @Email IS NULL OR @Email NOT LIKE N'%_@_%._%'
                BEGIN
					-- Tạo chuỗi thông báo lỗi chứa cả giá trị thực tế của @Email
					DECLARE @ErrorMessage NVARCHAR(2048);
					SET @ErrorMessage = FORMATMESSAGE(N'Email không hợp lệ. Giá trị nhận được: "%s"', ISNULL(@ProviderEmail, N'NULL'));
					-- Throw lỗi ra ngoài
					THROW 51105, @ErrorMessage, 1;
				END;

			-- Nếu tồn tại thông tin người dùng trong DB, có nghĩa là trước đây đã đăng nhập bằng tài khoản nội bộ, bây giừo sử dụng liên kết với Google/Facebook
            IF EXISTS
            (
                SELECT 1 FROM dbo.Users
                WHERE LOWER(LTRIM(RTRIM(Email))) =
                      @Email COLLATE Latin1_General_100_CI_AS
            )
            BEGIN
                SET @ResultCode = N'LINK_REQUIRED';
                -- Không tự liên kết, không trả hồ sơ của tài khoản trùng email.
            END
			-- Nếu không tồn tại thông tin có nghĩa là tài khoản này mới tinh, thực hiện tạo hồ sơ ban đầu cho tài khoản này
            ELSE
            BEGIN
				-- Xác thực ngày sinh
                IF @DateOfBirth > CONVERT(DATE, @Now)
                    THROW 51108, N'Ngày sinh không được ở tương lai.', 1;
				-- Validation họ tên người dùng
				SET @UserName = COALESCE(
                    NULLIF(LTRIM(RTRIM(@UserName)), N''),
                    NULLIF(LTRIM(RTRIM(@FullName)), N''),
                    N'Người dùng'
                );
				-- Nếu không có tên thì lấy tên từ tài khoản google cung cấp
				IF @FullName IS NULL
					SET @FullName = @UserName;

                -- Sinh ID ngẫu nhiên 16 ký tự; PK bảo vệ tính duy nhất.
                SET @Id = CONVERT(VARCHAR(16), CRYPT_GEN_RANDOM(8), 2);
				-- Kiểm tra lại lần nữa ID này đã tồn tại trong DB chưa, nếu đã có thì tiếp tục tạo mới ID cho đến khi không trùng
                WHILE EXISTS (SELECT 1 FROM dbo.Users WHERE UserId = @Id)
                    SET @Id = CONVERT(VARCHAR(16), CRYPT_GEN_RANDOM(8), 2);

                -- Tạo thông tin đăng nhập, với quyền mặc định 'User' và chưa kích hoạt
                INSERT dbo.Users
                (
                    UserId, UserName, Email, PasswordHash, PasswordSalt,
                    IsActivate, ActivatedAt, Privilege, Status,
                    CreatedAt, UpdatedAt, LastLoginAt
                )
                VALUES
                (
                    @Id, @UserName, @Email, NULL, NULL,
                    0, NULL, N'User', NULL,
                    @Now, @Now, NULL
                );
				-- Tạo thông tin hồ sơ người dùng
                INSERT dbo.UserProfiles
                (
                    UserId, FullName, PhoneNumber, DateOfBirth,
                    Address, AvatarUrl, CreatedAt, UpdatedAt
                )
                VALUES
                (
                    @Id, NULLIF(LTRIM(RTRIM(@FullName)), N''),
                    NULLIF(LTRIM(RTRIM(@PhoneNumber)), N''), @DateOfBirth,
                    NULLIF(LTRIM(RTRIM(@Address)), N''),
                    NULLIF(LTRIM(RTRIM(@AvatarUrl)), N''), @Now, @Now
                );
				-- Tạo thông tin đăng nhập bằng Google/Facebook
                INSERT dbo.UserExternalLogin
                (
                    UserId, UserEmail, Provider, ProviderUserId,
                    ProviderEmail, CreatedAt, UpdatedAt
                )
                VALUES
                (
                    @Id, @Email, @Provider, @ProviderUserId,
                    @ProviderEmail, @Now, @Now
                );

                SET @ResultCode = N'CREATED_PENDING';
            END;
        END;

        -- Nếu cho phép đăng nhập hoặc vừa tạo tài khoản thì lấy thông tin ra trả về cho người dùng
        IF @ResultCode IN (N'LOGIN_ALLOWED', N'CREATED_PENDING')
        BEGIN
            INSERT @Result
            SELECT
                u.UserId, u.UserName, u.Email,
                p.FullName, u.Privilege, u.IsActivate,
				e.Provider, e.ProviderUserId, u.AuthVersion
            FROM dbo.Users AS u
            LEFT JOIN dbo.UserProfiles AS p ON p.UserId = u.UserId
            LEFT JOIN dbo.UserExternalLogin AS e ON e.UserId = u.UserId
            WHERE u.UserId = @Id;
        END;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW; -- Giữ lỗi dữ liệu đầu vào/lỗi SQL; không giả làm thành công.
    END CATCH;

    -- Trả về Result_code để biết kết quả
    -- Nếu @Result rỗng, các cột hồ sơ NULL nhưng result_code vẫn có giá trị.
    SELECT code.result_code, detail.*
    FROM (VALUES (@ResultCode)) AS code(result_code)
    LEFT JOIN @Result AS detail ON 1 = 1;
END;
GO

-- ---------------------------------------------------------------------------
-- 5. dbo.usp_User_UpdateProfile  (README: 5. Cập nhật hồ sơ người dùng)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_UpdateProfile
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL,
    @UserName NVARCHAR(200)=NULL,
    @FullName NVARCHAR(200)=NULL, @SetFullName BIT=0,
    @PhoneNumber NVARCHAR(30)=NULL, @SetPhoneNumber BIT=0,
    @DateOfBirth DATE=NULL, @SetDateOfBirth BIT=0,
    @Address NVARCHAR(500)=NULL, @SetAddress BIT=0,
    @AvatarUrl NVARCHAR(2048)=NULL, @SetAvatarUrl BIT=0
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @LockResult INT;
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
        IF @UserName IS NOT NULL AND NULLIF(LTRIM(RTRIM(@UserName)),N'') IS NULL
            THROW 51110,N'Tên hiển thị không được rỗng.',1;
        IF @SetDateOfBirth=1 AND @DateOfBirth>CONVERT(DATE,@Now)
            THROW 51108,N'Ngày sinh không được ở tương lai.',1;
        IF NOT EXISTS(SELECT 1 FROM dbo.UserProfiles WHERE UserId=@Id)
            INSERT dbo.UserProfiles(UserId) VALUES(@Id);
        UPDATE dbo.Users SET UserName=COALESCE(LTRIM(RTRIM(@UserName)),UserName),UpdatedAt=@Now WHERE UserId=@Id;
        UPDATE dbo.UserProfiles SET
            FullName=CASE WHEN @SetFullName=1 THEN NULLIF(LTRIM(RTRIM(@FullName)),N'') ELSE FullName END,
            PhoneNumber=CASE WHEN @SetPhoneNumber=1 THEN NULLIF(LTRIM(RTRIM(@PhoneNumber)),N'') ELSE PhoneNumber END,
            DateOfBirth=CASE WHEN @SetDateOfBirth=1 THEN @DateOfBirth ELSE DateOfBirth END,
            Address=CASE WHEN @SetAddress=1 THEN NULLIF(LTRIM(RTRIM(@Address)),N'') ELSE Address END,
            AvatarUrl=CASE WHEN @SetAvatarUrl=1 THEN NULLIF(LTRIM(RTRIM(@AvatarUrl)),N'') ELSE AvatarUrl END,
            UpdatedAt=@Now WHERE UserId=@Id;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;
END;
GO

-- ---------------------------------------------------------------------------
-- 6. dbo.usp_User_Delete  (README: 6. Xóa thông tin một người dùng)
-- ---------------------------------------------------------------------------
/* Xóa VĨNH VIỄN một tài khoản.
   CASCADE xóa luôn UserProfiles và tất cả UserExternalLogin.
   Không có tham số/không tìm thấy => lỗi, không bao giờ xóa cả bảng.
   Nếu có bảng đơn hàng/lịch sử khác tham chiếu Users, FK có thể chặn xóa;
   cần chính sách lưu trữ riêng cho các bảng đó. Vô hiệu hóa tạm dùng usp_User_Deactivate.
   Ghi nhiều bảng trong cùng transaction: hoặc hoàn thành hết, hoặc rollback hết.
   Application lock ngăn hai procedure ghi trong bộ này tranh chấp tạo/liên kết.
*/
CREATE OR ALTER PROCEDURE [dbo].[usp_User_Delete]
	-- Hai tham số chính
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    BEGIN TRY
        BEGIN TRANSACTION;

        DECLARE @LockResult INT; -- Khóa  
		-- Chỉ một thao tác ghi user được thực hiện tại một thời điểm. Khóa tồn tại đến khi COMMIT hoặc ROLLBACK.
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write', 
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;  -- chờ tối đa 10 giây.
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;

		-- Lấy thời gian hiện tại, chuẩn hóa ID và Email
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
		-- Biến lưu UserId tìm được và đếm số email khớp
        DECLARE @Id VARCHAR(16)=NULL;
		DECLARE @EmailMatches BIGINT=0;

		-- Nếu có UserId thì sử dụng
        IF @UserId IS NOT NULL
        BEGIN
			-- Tìm User có UserId và gán biến đó vào ID
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
		-- Nếu chỉ truyền vào Email thì chạy câu lệnh tìm kiếm với điều kiện email
        ELSE IF @Email IS NOT NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS; -- So sánh không phân biệt hoa thường (CI) nhưng so sánh có phân biệt dấu (AS)
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;

		-- Lưu thông tin email và tên tài khoản sắp bị xóa
        DECLARE @DeletedEmail NVARCHAR(320),@DeletedName NVARCHAR(200);
        SELECT @DeletedEmail=Email,@DeletedName=UserName FROM dbo.Users WHERE UserId=@Id;

		-- Tiến hành xóa tài khoản, tự động xóa luôn UserProfiles và UserExternalLogin vì đều có khóa ngoại đến UserId của bảng Users
        DELETE dbo.Users WHERE UserId=@Id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT @Id AS UserId,@DeletedEmail AS Email,@DeletedName AS UserName,CONVERT(BIT,1) AS Deleted;
END;
GO

-- ---------------------------------------------------------------------------
-- 7. dbo.usp_User_LinkExternal  (README: 7. Liên kết tài khoản đã đăng nhập với Google/Facebook)
-- ---------------------------------------------------------------------------
/*
LINKED: vừa liên kết thành công.
ALREADY_LINKED: đúng định danh này đã thuộc người dùng này.
EXTERNAL_ACCOUNT_IN_USE: định danh này thuộc người dùng khác.
PROVIDER_ALREADY_LINKED: người dùng đã liên kết định danh khác cùng provider.
USER_NOT_FOUND: không có tài khoản nội bộ tương ứng.
USER_INACTIVE: tài khoản có IsActivate=0.
*/
CREATE OR ALTER PROCEDURE dbo.usp_User_LinkExternal
	-- Các tham số cần truyền vào
    @UserId VARCHAR(16),
    @Provider NVARCHAR(50),
    @ProviderUserId NVARCHAR(255),
    @ProviderEmail NVARCHAR(320) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    IF @@TRANCOUNT <> 0
        THROW 51102, N'Procedure cần kết nối không có transaction bao ngoài.', 1;

	-- Các trường kết quả trả về
    DECLARE @ResultCode NVARCHAR(32) = NULL;
    DECLARE @Id VARCHAR(16) = NULL;
    DECLARE @Email NVARCHAR(320) = NULL;
    DECLARE @IsActivate BIT = NULL;
    DECLARE @Owner VARCHAR(16) = NULL;
    DECLARE @AuthVersion INT = NULL;

	-- Chuẩn hóa lại thông tin từ người dùng
    SET @UserId = NULLIF(LTRIM(RTRIM(@UserId)), '');
    SET @Provider = LOWER(LTRIM(RTRIM(@Provider)));
    SET @ProviderEmail = NULLIF(LTRIM(RTRIM(@ProviderEmail)), N'');

    IF @Provider IS NULL
       OR @Provider NOT IN (N'google', N'facebook')
       OR NULLIF(LTRIM(RTRIM(@ProviderUserId)), N'') IS NULL
        THROW 51109, N'Provider/ProviderUserId không hợp lệ.', 1;

    -- ProviderUserId là định danh opaque: không strip/lower hay sửa nội dung.
    BEGIN TRY
        BEGIN TRANSACTION;
		-- Tạo khóa có tên giống với các procedure chỉnh sửa tài khoản người dùng
		-- Tại 1 thời điểm chỉ cho phép 1 thao tác với tài khoản người dùng
        DECLARE @LockResult INT;
        EXEC @LockResult = sys.sp_getapplock
            @Resource = N'UserManagement.Write',
            @LockMode = N'Exclusive',
            @LockOwner = N'Transaction',
            @LockTimeout = 10000;

        IF @LockResult < 0
            THROW 51103, N'Không lấy được khóa cập nhật; thử lại có giới hạn.', 1;

		-- Lấy thời gian hiện tại
        DECLARE @Now DATETIME2(7) = SYSUTCDATETIME();
		-- Lấy thông tin người dùng thông qua ID
        SELECT
            @Id = u.UserId,
            @Email = u.Email,
            @IsActivate = u.IsActivate
        FROM dbo.Users AS u
        WHERE u.UserId = @UserId;

        IF @Id IS NULL
        BEGIN
            SET @ResultCode = N'USER_NOT_FOUND';
        END
        ELSE IF @IsActivate = 0
        BEGIN
            SET @ResultCode = N'USER_INACTIVE';
        END
        ELSE
        BEGIN
            -- Bước 1: định danh provider đang thuộc tài khoản nội bộ nào?
            SELECT @Owner = e.UserId
            FROM dbo.UserExternalLogin AS e
            WHERE e.Provider = @Provider
              AND e.ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;

			-- Nếu định danh này đã có (tức là đã liên kết với tài khoản khác)
            IF @Owner IS NOT NULL AND @Owner <> @Id
            BEGIN
                -- Ưu tiên xung đột sở hữu định danh bên ngoài.
                SET @ResultCode = N'EXTERNAL_ACCOUNT_IN_USE';
            END
            ELSE IF @Owner = @Id
            BEGIN
                -- Cùng UserId + Provider + ProviderUserId: không INSERT thêm dòng.
                SET @ResultCode = N'ALREADY_LINKED';

                -- Chỉ cập nhật metadata như bản trước, không tăng AuthVersion.
                UPDATE dbo.UserExternalLogin
                SET ProviderEmail = @ProviderEmail,
                    UpdatedAt = @Now
                WHERE UserId = @Id
                  AND Provider = @Provider
                  AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;
            END
            ELSE IF EXISTS
            (
                -- Kiểm tra xem tài khoản này đã liên kết với tài khoản Google/Facebook nào khác chưa
                SELECT 1
                FROM dbo.UserExternalLogin AS e
                WHERE e.UserId = @Id
                  AND e.Provider = @Provider
            )
            BEGIN
				-- Nếu có rồi thì không cho phép liên kết tài khoản thứ 2
                SET @ResultCode = N'PROVIDER_ALREADY_LINKED';
            END
            ELSE
            BEGIN
				-- Nếu tài khoản này chưa được liên kết thì tiến hành thêm tài khoản này vào
                INSERT dbo.UserExternalLogin
                (
                    UserId, UserEmail, Provider, ProviderUserId, ProviderEmail, CreatedAt, UpdatedAt
                )
                VALUES
                (
                    @Id, @Email, @Provider, @ProviderUserId, @ProviderEmail, @Now, @Now
                );

                -- Thêm phương thức đăng nhập mới: đổi phiên bản xác thực.
                UPDATE dbo.Users
                SET UpdatedAt = @Now,
                    AuthVersion = AuthVersion + 1
                WHERE UserId = @Id;

                SET @ResultCode = N'LINKED';
            END;

            IF @ResultCode IN (N'LINKED', N'ALREADY_LINKED')
            BEGIN
                -- Chụp version trong transaction; không đọc lại sau COMMIT.
                SELECT @AuthVersion = AuthVersion
                FROM dbo.Users
                WHERE UserId = @Id;
            END;
        END;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW;
    END CATCH;
	
	-- Trả về các trường cần theiets
    SELECT
        @ResultCode AS result_code,
        CASE WHEN @ResultCode IN (N'LINKED', N'ALREADY_LINKED')
             THEN @Id END AS UserId,
        @Provider AS Provider,
        CASE WHEN @ResultCode IN (N'LINKED', N'ALREADY_LINKED')
             THEN @ProviderUserId END AS ProviderUserId,
        CASE WHEN @ResultCode IN (N'LINKED', N'ALREADY_LINKED')
             THEN @ProviderEmail END AS ProviderEmail,
        @AuthVersion AS AuthVersion;
END;
GO

-- ---------------------------------------------------------------------------
-- 8. dbo.usp_User_UnlinkExternal  (README: 8. Hủy liên kết tài khoản với Google/Facebook)
-- ---------------------------------------------------------------------------
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO

/* Hủy một liên kết Google/Facebook của tài khoản đang đăng nhập.
   Backend phải lấy UserId từ phiên đã xác thực, không tin UserId tùy ý từ client.

   Kết quả nghiệp vụ: cột đầu tiên là result_code:
     UNLINKED          : Đã xóa liên kết và tăng AuthVersion.
     NOT_LINKED        : Liên kết không thuộc người dùng này hoặc đã bị xóa.
     LAST_LOGIN_METHOD : Không thể xóa phương thức đăng nhập cuối cùng.
     USER_NOT_FOUND    : UserId rỗng hoặc tài khoản không tồn tại.
     USER_INACTIVE     : IsActivate = 0.
*/
CREATE OR ALTER PROCEDURE dbo.usp_User_UnlinkExternal
    @UserId VARCHAR(16),
    @Provider NVARCHAR(50),
    @ProviderUserId NVARCHAR(255)
AS
BEGIN
    SET NOCOUNT ON; -- Không gửi thông báo số dòng bị ảnh hưởng tới Python.
    SET XACT_ABORT ON; -- Lỗi thực thi được xử lý bằng rollback trong CATCH.

    -- Procedure tự quản lý transaction; pyodbc nên gọi bằng autocommit=True.
    IF @@TRANCOUNT <> 0
        THROW 51102, N'Procedure cần kết nối không có transaction bao ngoài.', 1;

    DECLARE @ResultCode NVARCHAR(32) = NULL;
    DECLARE @Id VARCHAR(16) = NULL;
    DECLARE @IsActivate BIT = NULL;
    DECLARE @HasLocalPassword BIT = 0;

    -- Bảng tạm trong biến chỉ có một dòng khi hủy liên kết thành công.
    DECLARE @Result TABLE (
        UserId VARCHAR(16), UserName NVARCHAR(200), Email NVARCHAR(320),
        FullName NVARCHAR(200), PhoneNumber NVARCHAR(30), DateOfBirth DATE,
        Address NVARCHAR(500), AvatarUrl NVARCHAR(2048), IsActivate BIT,
        ActivatedAt DATETIME2(7), Privilege NVARCHAR(50), Status NVARCHAR(50),
        CreatedAt DATETIME2(7), UpdatedAt DATETIME2(7), LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7), ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT, HasLocalPassword BIT
    );

    SET @UserId = NULLIF(LTRIM(RTRIM(@UserId)), '');
    SET @Provider = LOWER(LTRIM(RTRIM(@Provider)));

    -- Chỉ chấp nhận hai nhà cung cấp đã được chương trình hỗ trợ.
    -- Kiểm tra chuỗi rỗng nhưng KHÔNG sửa nội dung ProviderUserId.
    IF @Provider IS NULL
       OR @Provider NOT IN (N'google', N'facebook')
       OR NULLIF(LTRIM(RTRIM(@ProviderUserId)), N'') IS NULL
        THROW 51109, N'Provider/ProviderUserId không hợp lệ.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;

        -- Các procedure ghi dùng cùng tên khóa và lấy khóa trước khi đọc/ghi.
        -- Khóa tự giải phóng khi COMMIT/ROLLBACK; tối đa chờ 10 giây.
        DECLARE @LockResult INT;
        EXEC @LockResult = sys.sp_getapplock
            @Resource = N'UserManagement.Write',
            @LockMode = N'Exclusive',
            @LockOwner = N'Transaction',
            @LockTimeout = 10000;

        IF @LockResult < 0
            THROW 51103, N'Không lấy được khóa cập nhật; thử lại có giới hạn.', 1;

        DECLARE @Now DATETIME2(7) = SYSUTCDATETIME();

        -- Tìm bằng UserId của phiên đăng nhập. Không có nhánh tìm bằng email.
        -- Hash rỗng/khoảng trắng không được coi là có mật khẩu nội bộ.
        -- Backend phải bảo đảm hash đúng định dạng và salt hợp lệ nếu cần.
        SELECT
            @Id = u.UserId,
            @IsActivate = u.IsActivate,
            @HasLocalPassword = CONVERT(BIT, CASE
                WHEN NULLIF(LTRIM(RTRIM(u.PasswordHash)), N'') IS NULL
                    THEN 0 ELSE 1 END)
        FROM dbo.Users AS u
        WHERE u.UserId = @UserId;

        -- Thứ tự ưu tiên: tồn tại -> kích hoạt -> có liên kết -> còn cách đăng nhập.
        IF @Id IS NULL
            SET @ResultCode = N'USER_NOT_FOUND';
        ELSE IF @IsActivate = 0
            SET @ResultCode = N'USER_INACTIVE';
        ELSE IF NOT EXISTS (
            SELECT 1 FROM dbo.UserExternalLogin
            WHERE UserId = @Id AND Provider = @Provider
              AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2
        )
            -- Cũng trả mã này nếu định danh thuộc người khác; không tiết lộ chủ sở hữu.
            SET @ResultCode = N'NOT_LINKED';
        ELSE IF @HasLocalPassword = 0 AND NOT EXISTS (
            SELECT 1 FROM dbo.UserExternalLogin
            WHERE UserId = @Id
              AND NOT (
                  Provider = @Provider
                  AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2
              )
        )
            -- Không có mật khẩu và không có liên kết khác: từ chối xóa.
            SET @ResultCode = N'LAST_LOGIN_METHOD';
        ELSE
        BEGIN
            -- Chỉ xóa đúng liên kết được yêu cầu, không xóa Users/UserProfiles.
            DELETE FROM dbo.UserExternalLogin
            WHERE UserId = @Id AND Provider = @Provider
              AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;

            -- Bất thường dữ liệu/luồng ghi: không được báo thành công giả.
            IF @@ROWCOUNT <> 1
                THROW 51118, N'Số liên kết bị xóa không đúng dự kiến.', 1;

            -- Thay đổi bảo mật: tăng phiên bản để backend loại bỏ phiên cũ.
            -- Không thay IsActivate, Status, mật khẩu hoặc LastLoginAt.
            UPDATE dbo.Users
            SET UpdatedAt = @Now, AuthVersion = AuthVersion + 1
            WHERE UserId = @Id;

            IF @@ROWCOUNT <> 1
                THROW 51118, N'Số tài khoản được cập nhật không đúng dự kiến.', 1;

            -- Chụp thông tin trong transaction, tránh đọc AuthVersion của lần ghi khác.
            -- Không trả PasswordHash hoặc PasswordSalt về giao diện.
            INSERT INTO @Result
            SELECT
                u.UserId, u.UserName, u.Email,
                p.FullName, p.PhoneNumber, p.DateOfBirth, p.Address, p.AvatarUrl,
                u.IsActivate, u.ActivatedAt, u.Privilege, u.Status,
                u.CreatedAt, u.UpdatedAt, u.LastLoginAt,
                p.CreatedAt, p.UpdatedAt, u.AuthVersion, @HasLocalPassword
            FROM dbo.Users AS u
            LEFT JOIN dbo.UserProfiles AS p ON p.UserId = u.UserId
            WHERE u.UserId = @Id;

            SET @ResultCode = N'UNLINKED';
        END;

        -- Kết quả từ chối cũng đi qua COMMIT để giải phóng khóa;
        -- các nhánh từ chối ở trên không sửa dữ liệu.
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW; -- Giữ nguyên lỗi gốc. Không biến lỗi database thành mã thành công.
    END CATCH;

    -- VALUES luôn tạo một dòng; LEFT JOIN giữ dòng đó ngay cả khi @Result rỗng.
    -- Python: rows[0][0] là result_code; rows[0][1] là UserId.
    -- Đây là cột của result set, KHÔNG phải tham số OUTPUT hay RETURN integer.
    SELECT code.result_code, detail.*
    FROM (VALUES (@ResultCode)) AS code(result_code)
    LEFT JOIN @Result AS detail ON 1 = 1;
END;
GO

-- ---------------------------------------------------------------------------
-- 9. dbo.usp_User_Activate  (README: 9. Kích hoạt tài khoản)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_Activate
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @LockResult INT;
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
        UPDATE dbo.Users SET IsActivate=1,ActivatedAt=COALESCE(ActivatedAt,@Now),
            UpdatedAt=@Now,AuthVersion=AuthVersion+1
        WHERE UserId=@Id AND IsActivate=0;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;
END;
GO

-- ---------------------------------------------------------------------------
-- 10. dbo.usp_User_SetStatus  (README: 10. Sửa thông tin phụ (Status))
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_SetStatus
    @Status NVARCHAR(50), @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @LockResult INT;
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
        -- Chuyển chuỗi rỗng thành NULL. Status không tham gia xác thực.
        SET @Status=NULLIF(LTRIM(RTRIM(@Status)),N'');
        UPDATE dbo.Users SET Status=@Status,UpdatedAt=@Now WHERE UserId=@Id;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;
END;
GO

-- ---------------------------------------------------------------------------
-- 11. dbo.usp_User_ChangeEmail  (README: 11. Đổi email chính sau khi xác minh email mới)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_ChangeEmail
    @NewEmail NVARCHAR(320), @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @LockResult INT;
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
        IF NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id AND IsActivate=1)
            THROW 51104,N'Tài khoản chưa được kích hoạt hoặc đã bị vô hiệu hóa.',1;
        SET @NewEmail=NULLIF(LOWER(LTRIM(RTRIM(@NewEmail))),N'');
        IF @NewEmail IS NULL OR @NewEmail NOT LIKE N'%_@_%._%' THROW 51105,N'Email không hợp lệ.',1;
        IF EXISTS(SELECT 1 FROM dbo.Users WHERE LOWER(LTRIM(RTRIM(Email)))=@NewEmail COLLATE Latin1_General_100_CI_AS AND UserId<>@Id)
            THROW 51106,N'Email đã có tài khoản.',1;
        UPDATE dbo.Users SET Email=@NewEmail,UpdatedAt=@Now,AuthVersion=AuthVersion+1 WHERE UserId=@Id;
        UPDATE dbo.UserExternalLogin SET UserEmail=@NewEmail,UpdatedAt=@Now WHERE UserId=@Id;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;
END;
GO

-- ---------------------------------------------------------------------------
-- 12. dbo.usp_User_GetLocalCredentials  (README: 12. Lấy Hash/Satl Password để xác thực đăng nhập)
-- ---------------------------------------------------------------------------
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
    IF (SELECT COUNT(*) FROM @Credentials)>1
        THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng.',1;
    -- Không trả Status trong dữ liệu xác thực vì đó chỉ là thông tin phụ.
    SELECT * FROM @Credentials;
END;
GO

-- ---------------------------------------------------------------------------
-- 13. dbo.usp_User_RecordLocalLogin  (README: 13. Ghi lại lịch sử đăng nhập)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_RecordLocalLogin
    @UserId VARCHAR(16), @ExpectedAuthVersion INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @LockResult INT;
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        DECLARE @Email NVARCHAR(320)=NULL;
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
        IF NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id AND IsActivate=1)
            THROW 51104,N'Tài khoản chưa được kích hoạt hoặc đã bị vô hiệu hóa.',1;
        IF @ExpectedAuthVersion IS NULL OR NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id
            AND AuthVersion=@ExpectedAuthVersion AND PasswordHash IS NOT NULL)
            THROW 51115,N'Dữ liệu xác thực đã thay đổi; cần đăng nhập lại.',1;
        UPDATE dbo.Users SET LastLoginAt=@Now WHERE UserId=@Id;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;
END;
GO

-- ---------------------------------------------------------------------------
-- 14. dbo.usp_User_SetPassword  (README: 14. Đặt/Đổi mật khẩu)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_SetPassword
    @UserId VARCHAR(16), @PasswordHash NVARCHAR(500),
    @ExpectedAuthVersion INT, @PasswordSalt NVARCHAR(500)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @LockResult INT;
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        DECLARE @Email NVARCHAR(320)=NULL;
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
        IF NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id AND IsActivate=1)
            THROW 51104,N'Tài khoản chưa được kích hoạt hoặc đã bị vô hiệu hóa.',1;
        IF NULLIF(LTRIM(RTRIM(@PasswordHash)),N'') IS NULL THROW 51116,N'Hash mật khẩu không được rỗng.',1;
        IF @ExpectedAuthVersion IS NULL OR NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id AND AuthVersion=@ExpectedAuthVersion)
            THROW 51115,N'Dữ liệu xác thực đã thay đổi; cần xác thực lại.',1;
        UPDATE dbo.Users SET PasswordHash=@PasswordHash,PasswordSalt=@PasswordSalt,
            UpdatedAt=@Now,AuthVersion=AuthVersion+1 WHERE UserId=@Id;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;
END;
GO

-- ---------------------------------------------------------------------------
-- 15. dbo.usp_User_Deactivate  (README: 15. Vô hiệu hóa)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE dbo.usp_User_Deactivate
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @LockResult INT;
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
        -- Giữ ActivatedAt như thời điểm kích hoạt lần đầu. Không đổi Status.
        UPDATE dbo.Users SET IsActivate=0,UpdatedAt=@Now,AuthVersion=AuthVersion+1
        WHERE UserId=@Id AND IsActivate=1;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;
END;
GO

-- ---------------------------------------------------------------------------
-- 16. dbo.usp_UpdateLastLoginAt  (README: 2. Procedure cập nhật thời gian đăng nhập)
-- ---------------------------------------------------------------------------
CREATE OR ALTER PROCEDURE [dbo].[usp_UpdateLastLoginAt]
    @Email NVARCHAR(320)
AS
BEGIN
    SET NOCOUNT ON;

    UPDATE Users
    SET LastLoginAt = SYSUTCDATETIME(),
        UpdatedAt   = SYSUTCDATETIME()
    WHERE Email = @Email;
END;
GO

/* =============================================================================
   PHẦN 4: TÀI KHOẢN QUẢN TRỊ ĐẦU TIÊN (README mục 2.2 - dữ liệu ban đầu)
   Email đã tồn tại thì bỏ qua. Email được lưu chữ thường giống các procedure.
   ============================================================================= */
USE [$(DbName)];
GO
IF N'$(CreateAdmin)' = N'1'
BEGIN
    SET XACT_ABORT ON;
    DECLARE @Email NVARCHAR(320) = LOWER(LTRIM(RTRIM(N'$(AdminEmail)')));
    DECLARE @Id VARCHAR(16) = NULLIF(UPPER(N'$(AdminUserId)'), N'');
    IF EXISTS (SELECT 1 FROM dbo.Users WHERE LOWER(LTRIM(RTRIM(Email))) = @Email)
        PRINT N'  = Tài khoản ' + @Email + N' đã có - bỏ qua';
    ELSE
    BEGIN
        WHILE @Id IS NULL OR EXISTS (SELECT 1 FROM dbo.Users WHERE UserId = @Id)
            SET @Id = CONVERT(VARCHAR(16), CRYPT_GEN_RANDOM(8), 2);
        BEGIN TRANSACTION;
        INSERT INTO dbo.Users
            (UserId, UserName, Email, PasswordHash, PasswordSalt, IsActivate, ActivatedAt, Privilege, Status)
        VALUES
            (@Id, N'$(AdminName)', @Email, N'$(AdminPasswordHash)', N'$(AdminPasswordSalt)',
             1, SYSUTCDATETIME(), N'$(AdminPrivilege)', N'new account');
        INSERT INTO dbo.UserProfiles (UserId, FullName) VALUES (@Id, N'$(AdminName)');
        COMMIT;
        PRINT N'  + Đã tạo tài khoản ' + @Email + N' (UserId ' + @Id + N', quyền $(AdminPrivilege))';
    END;
END
ELSE PRINT N'  = CreateAdmin = 0: không tạo tài khoản quản trị';
GO

/* =============================================================================
   PHẦN 5: USER TRONG CSDL VÀ CẤP QUYỀN (README mục 2.7 - bước 2, 3)
   Script chỉ CẤP THÊM quyền, không thu hồi quyền cũ. Muốn giảm quyền: xem README mục 6.
   ============================================================================= */
USE [$(DbName)];
GO
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'$(AppLogin)')
BEGIN
    DECLARE @sql NVARCHAR(MAX) = N'CREATE USER ' + QUOTENAME(N'$(AppLogin)')
        + N' FOR LOGIN ' + QUOTENAME(N'$(AppLogin)') + N';';
    EXEC sys.sp_executesql @sql;
    PRINT N'  + Đã tạo user [$(AppLogin)] trong CSDL';
END
ELSE PRINT N'  = User [$(AppLogin)] đã có trong CSDL';
GO

DECLARE @mode NVARCHAR(20) = UPPER(N'$(AppAccessMode)'), @user sysname = N'$(AppLogin)', @sql NVARCHAR(MAX);
DECLARE @roles TABLE (RoleName sysname);
IF @mode IN (N'OWNER', N'READWRITE') INSERT @roles VALUES (N'db_datareader'), (N'db_datawriter');
IF @mode = N'OWNER' INSERT @roles VALUES (N'db_owner');

DECLARE @role sysname;
DECLARE role_cursor CURSOR LOCAL FAST_FORWARD FOR SELECT RoleName FROM @roles;
OPEN role_cursor;
FETCH NEXT FROM role_cursor INTO @role;
WHILE @@FETCH_STATUS = 0
BEGIN
    IF IS_ROLEMEMBER(@role, @user) = 1
        PRINT N'  = [' + @user + N'] đã thuộc ' + @role;
    ELSE
    BEGIN
        SET @sql = N'ALTER ROLE ' + QUOTENAME(@role) + N' ADD MEMBER ' + QUOTENAME(@user) + N';';
        EXEC sys.sp_executesql @sql;
        PRINT N'  + Đã thêm [' + @user + N'] vào ' + @role;
    END;
    FETCH NEXT FROM role_cursor INTO @role;
END;
CLOSE role_cursor;
DEALLOCATE role_cursor;

IF @mode IN (N'READWRITE', N'EXECUTE')
BEGIN
    SET @sql = N'GRANT EXECUTE ON SCHEMA::dbo TO ' + QUOTENAME(@user) + N';';
    EXEC sys.sp_executesql @sql;
    PRINT N'  + Đã cấp EXECUTE trên schema dbo cho [' + @user + N']';
END;
GO

/* =============================================================================
   PHẦN 6: TỔNG KẾT (kiểm tra kỹ hơn: docs/database/03_kiem_tra.sql)
   ============================================================================= */
USE [$(DbName)];
GO
SELECT N'Bảng' AS Loai, COUNT(*) AS SoLuong, N'mong đợi 5' AS GhiChu
FROM sys.tables WHERE name IN (N'Users', N'UserProfiles', N'AuthSessions', N'UserOTP', N'UserExternalLogin')
UNION ALL
SELECT N'Procedure', COUNT(*), N'mong đợi 16'
FROM sys.procedures WHERE name LIKE N'usp[_]User[_]%' OR name = N'usp_UpdateLastLoginAt'
UNION ALL
SELECT N'Tài khoản phần mềm (Users)', COUNT(*), N'>= 1 nếu đã tạo admin' FROM dbo.Users;

SELECT dp.name AS UserName, dr.name AS RoleName
FROM sys.database_principals AS dp
JOIN sys.database_role_members AS drm ON dp.principal_id = drm.member_principal_id
JOIN sys.database_principals AS dr ON drm.role_principal_id = dr.principal_id
WHERE dp.name = N'$(AppLogin)';
GO
PRINT N'== Hoàn tất. Cập nhật .env của phần mềm: DB_NAME=$(DbName), DB_USER=$(AppLogin) và mật khẩu vừa đặt.';
GO
SET NOEXEC OFF;
GO
