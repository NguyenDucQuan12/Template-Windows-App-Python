/* =============================================================================
   Tệp        : 11_proc_user_list.sql
   Đối tượng  : dbo.usp_User_List (STORED PROCEDURE) - README cũ mục 2.6 mục 2
   Mục đích   : Danh sách người dùng có phân trang. Không truyền ID/email: lấy tất cả;
   có ID: chỉ lọc theo ID (bỏ qua email); chỉ có email: khớp email chính xác.
   Result set 1: TotalRows (tổng trước phân trang); result set 2: dữ liệu của trang.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51101: thông tin phân trang không hợp lệ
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
    -- [Giải thích] Đổi sang BIGINT trước khi nhân để tránh tràn số INT khi số trang rất lớn.
    OFFSET (CONVERT(BIGINT,@PageNumber)-1)*@PageSize ROWS FETCH NEXT @PageSize ROWS ONLY;
END;
GO

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauPageNumber INT = 1;                        -- trang cần lấy (>= 1)
DECLARE @MauPageSize   INT = 20;                       -- số dòng mỗi trang (1..200)
DECLARE @MauEmail      NVARCHAR(320) = N'quan@example.com';

EXEC dbo.usp_User_List @PageNumber=@MauPageNumber,@PageSize=@MauPageSize;
EXEC dbo.usp_User_List @Email=@MauEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;
GO
