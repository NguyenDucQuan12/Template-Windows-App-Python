/* =============================================================================
   Tệp        : 15_proc_user_delete.sql
   Đối tượng  : dbo.usp_User_Delete (STORED PROCEDURE) - README cũ mục 2.6 mục 6
   Mục đích   : Xóa VĨNH VIỄN một tài khoản theo UserId hoặc Email. ON DELETE CASCADE xóa luôn
   UserProfiles, UserExternalLogin, AuthSessions, UserOTP của tài khoản đó.
   Không truyền tham số / không tìm thấy -> lỗi, không bao giờ xóa cả bảng.
   Muốn khóa tạm thời: dùng usp_User_Deactivate.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles), 03, 04, 05 (CASCADE).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51100: không tìm thấy tài khoản / thiếu UserId-Email / liên kết hỏng
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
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

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
-- CẢNH BÁO: lệnh dưới XÓA THẬT dữ liệu. Chỉ chạy trên CSDL thử nghiệm.
DECLARE @MauEmail NVARCHAR(320) = N'quan.new@example.com';

EXEC dbo.usp_User_Delete @Email=@MauEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
