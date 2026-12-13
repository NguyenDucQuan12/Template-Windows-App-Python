/* =============================================================================
   Tệp        : 12_proc_user_register_local.sql
   Đối tượng  : dbo.usp_User_RegisterLocal (STORED PROCEDURE) - README cũ mục 2.6 mục 3
   Mục đích   : Đăng ký tài khoản nội bộ (email + mật khẩu) và tạo hồ sơ trong CÙNG transaction.
   UserId/thời gian/quyền (User)/trạng thái do hệ thống đặt; tài khoản mới IsActivate=0,
   cần gọi usp_User_Activate sau bước xác minh/phê duyệt.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51105: email không hợp lệ
     51106: email đã có tài khoản
     51107: thiếu tên hiển thị / họ tên / hash mật khẩu
     51108: ngày sinh ở tương lai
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
        -- [Giải thích] sp_getapplock: khóa "ảo" theo tên, sở hữu bởi transaction, tự nhả khi COMMIT/ROLLBACK.
        -- Mọi procedure ghi dùng chung tên 'UserManagement.Write' nên các thao tác ghi tài khoản chạy tuần tự.
        -- Giá trị trả về < 0 = hết thời gian chờ (10 giây) / bị hủy / deadlock.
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
        -- [Giải thích] CONVERT(..., 2) đổi 8 byte nhị phân thành 16 ký tự HEX không có tiền tố '0x'.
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

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
-- Hash/salt phải sinh bằng backend (src/services/hash.py), KHÔNG tự gõ.
DECLARE @MauHash     NVARCHAR(500)  = N'<HASH_THAT_TU_BACKEND>';
DECLARE @MauSalt     NVARCHAR(500)  = NULL;                 -- salt tương ứng (NULL nếu hash tự chứa salt)
DECLARE @MauEmail    NVARCHAR(320)  = N'quan@example.com';
DECLARE @MauUserName NVARCHAR(200)  = N'Đức Quân';
DECLARE @MauFullName NVARCHAR(200)  = N'Nguyễn Đức Quân';

EXEC dbo.usp_User_RegisterLocal
@Email=@MauEmail,@UserName=@MauUserName,@PasswordHash=@MauHash,@PasswordSalt=@MauSalt,
@FullName=@MauFullName,@PhoneNumber=N'0901234567',
@DateOfBirth='1995-06-20',@Address=N'Hà Nội',@AvatarUrl=NULL;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
