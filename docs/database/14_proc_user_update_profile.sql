/* =============================================================================
   Tệp        : 14_proc_user_update_profile.sql
   Đối tượng  : dbo.usp_User_UpdateProfile (STORED PROCEDURE) - README cũ mục 2.6 mục 5
   Mục đích   : Cập nhật hồ sơ người dùng (UserName ở Users và các trường ở UserProfiles).
   Cờ @SetX = 1 mới ghi trường X (cho phép ghi NULL để xóa giá trị); @SetX = 0 giữ nguyên.
   Nếu chưa có dòng UserProfiles thì tự tạo.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51100: không tìm thấy tài khoản / thiếu UserId-Email / liên kết hỏng
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51108: ngày sinh ở tương lai
     51110: tên hiển thị rỗng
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

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail NVARCHAR(320) = N'quan@example.com';

EXEC dbo.usp_User_UpdateProfile @Email=@MauEmail,
@SetPhoneNumber=1,@PhoneNumber=N'0912345678',
@SetAddress=1,@Address=N'Đông Anh, Hà Nội';

-- Xóa ảnh, giữ nguyên các trường khác.
EXEC dbo.usp_User_UpdateProfile @Email=@MauEmail,
@SetAvatarUrl=1,@AvatarUrl=NULL;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
