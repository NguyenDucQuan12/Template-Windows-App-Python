/* =============================================================================
   Tệp        : 16_proc_user_link_external.sql
   Đối tượng  : dbo.usp_User_LinkExternal (STORED PROCEDURE) - README cũ mục 2.6 mục 7
   Mục đích   : Liên kết tài khoản nội bộ ĐANG ĐĂNG NHẬP với Google/Facebook. Cột result_code:
     LINKED                  : vừa liên kết thành công (tăng AuthVersion)
     ALREADY_LINKED          : đúng định danh này đã thuộc tài khoản này
     EXTERNAL_ACCOUNT_IN_USE : định danh ngoài thuộc tài khoản nội bộ khác
     PROVIDER_ALREADY_LINKED : tài khoản đã liên kết định danh khác cùng provider
     USER_NOT_FOUND          : không có tài khoản nội bộ tương ứng
     USER_INACTIVE           : tài khoản có IsActivate = 0
   Email provider không cần giống email chính. Backend lấy UserId từ phiên đã xác thực.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles), 05 (UserExternalLogin).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51109: Provider/ProviderUserId không hợp lệ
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

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauUserId         VARCHAR(16)   = '0123456789ABCDEF';
DECLARE @MauProvider       NVARCHAR(50)  = N'facebook';
DECLARE @MauProviderUserId NVARCHAR(255) = N'<ID_FACEBOOK_DA_XAC_THUC>';
DECLARE @MauProviderEmail  NVARCHAR(320) = N'quan.facebook@example.com';

EXEC dbo.usp_User_LinkExternal @UserId=@MauUserId,
@Provider=@MauProvider,@ProviderUserId=@MauProviderUserId,
@ProviderEmail=@MauProviderEmail;
-- Nếu định danh đã thuộc người khác: result_code = EXTERNAL_ACCOUNT_IN_USE;
-- không chuyển quyền sở hữu tự động.
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
