/* =============================================================================
   Tệp        : 17_proc_user_unlink_external.sql
   Đối tượng  : dbo.usp_User_UnlinkExternal (STORED PROCEDURE) - README cũ mục 2.6 mục 8
   Mục đích   : Hủy một liên kết Google/Facebook của tài khoản đang đăng nhập. Cột result_code:
     UNLINKED          : đã xóa liên kết và tăng AuthVersion
     NOT_LINKED        : liên kết không thuộc người dùng này hoặc đã bị xóa
     LAST_LOGIN_METHOD : không được xóa cách đăng nhập cuối cùng
                         (phải còn mật khẩu nội bộ hoặc một liên kết khác)
     USER_NOT_FOUND    : UserId rỗng hoặc không tồn tại
     USER_INACTIVE     : IsActivate = 0
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles), 05 (UserExternalLogin).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51109: Provider/ProviderUserId không hợp lệ
     51118: số dòng bị xóa/cập nhật không đúng dự kiến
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
              -- [Giải thích] Còn liên kết NÀO KHÁC ngoài đúng cặp Provider/ProviderUserId đang muốn xóa không?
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

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauUserId         VARCHAR(16)   = '0123456789ABCDEF';
DECLARE @MauProvider       NVARCHAR(50)  = N'facebook';
DECLARE @MauProviderUserId NVARCHAR(255) = N'<ID_FACEBOOK_DA_XAC_THUC>';

-- Hủy liên kết, phải còn cách đăng nhập khác (mật khẩu hoặc liên kết khác).
EXEC dbo.usp_User_UnlinkExternal @UserId=@MauUserId,
@Provider=@MauProvider,@ProviderUserId=@MauProviderUserId;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
