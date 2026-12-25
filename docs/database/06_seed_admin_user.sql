/* =============================================================================
   Tệp        : 06_seed_admin_user.sql   (README cũ cuối mục 2.2 - "thêm 1 dòng dữ liệu ban đầu")
   Mục đích   : Tạo SẴN một tài khoản Admin đã kích hoạt (Users + UserProfiles) để đăng nhập
                lần đầu, rồi dùng chính phần mềm để quản lý các tài khoản khác.
   Khi nào chạy: sau 01 và 02, MỘT lần khi cài CSDL mới (tùy chọn).
   Chạy lại được không: CÓ - nếu UserId hoặc Email đã tồn tại thì bỏ qua, không ghi đè.
   Phụ thuộc  : 01_table_users.sql, 02_table_user_profiles.sql.
   Cách chạy  : chọn CSDL > sửa khối THAM SỐ > F5.

   CÁCH LẤY @PasswordHash / @PasswordSalt (bắt buộc đúng cách mã hóa của src/services/hash.py,
   thuật toán scrypt, trả về (salt, hash) dạng HEX). Ở thư mục gốc dự án chạy:
       cd src
       ..\.venv_source\Scripts\python.exe -c "from services.hash import Hash; s, h = Hash.scrypt('MatKhauCuaBan'); print('SALT =', s); print('HASH =', h)"
   rồi dán HASH vào @PasswordHash, SALT vào @PasswordSalt. KHÔNG lưu mật khẩu gốc vào tệp này
   và không commit tệp đã điền hash thật lên git.

   Khác với README cũ: email/hash mẫu được thay bằng chuỗi giữ chỗ; ActivatedAt dùng
   SYSUTCDATETIME() (giờ UTC, thống nhất với các cột thời gian khác) thay cho GETDATE().
   Khi còn chuỗi giữ chỗ '<...>' tệp chỉ in cảnh báo và KHÔNG ghi gì (để 99_run_all.sql chạy tiếp).
   ============================================================================= */
SET NOCOUNT ON;
SET XACT_ABORT ON;

-- ===== THAM SỐ (sửa ở đây) ===========================================================
DECLARE @DatabaseName sysname        = N'DucQuanApp';            -- Tên CSDL đích
DECLARE @UserId       VARCHAR(16)    = 'D1203F8451E2D547';       -- 16 ký tự HEX (giữ như README hoặc tự đặt)
DECLARE @UserName     NVARCHAR(200)  = N'Nguyễn Đức Quân';         -- Tên hiển thị
DECLARE @FullName     NVARCHAR(200)  = N'Nguyễn Đức Quân';         -- Họ tên trong UserProfiles
DECLARE @Email        NVARCHAR(320)  = N'nguyenducquan2001@gmail.com';         -- Email đăng nhập (viết thường), ĐỔI trước khi chạy
DECLARE @PasswordHash NVARCHAR(500)  = N'152a4a4f24e8481810b9b01c1ef148034f38c17fb40175e29201b767906558f455032735d0f144f052bd10bac553191dbd02c8d3d3c594023c8517ea72f47955';     -- HASH sinh bằng lệnh ở trên, ĐỔI trước khi chạy
DECLARE @PasswordSalt NVARCHAR(500)  = N'ca5e4c62a549cbe349b5cb78822ad671';     -- SALT sinh bằng lệnh ở trên, ĐỔI trước khi chạy
DECLARE @Privilege    NVARCHAR(50)   = N'Admin';                 -- Quyền: 'Admin' hoặc 'User'
DECLARE @Status       NVARCHAR(50)   = N'new account';           -- Thông tin phụ (có thể NULL)
-- =====================================================================================

IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));

-- Chốt an toàn: tệp này chỉ có 1 batch nên dùng RETURN để dừng khi chọn sai CSDL.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    RETURN;
END;

IF OBJECT_ID(N'dbo.Users', N'U') IS NULL OR OBJECT_ID(N'dbo.UserProfiles', N'U') IS NULL
BEGIN
    RAISERROR(N'Chưa có bảng dbo.Users/dbo.UserProfiles - hãy chạy 01 và 02 trước.', 16, 1);
    RETURN;
END;

IF @Email LIKE N'<%' OR @PasswordHash LIKE N'<%' OR @PasswordSalt LIKE N'<%'
BEGIN
    PRINT N'CẢNH BÁO: chưa thay chuỗi giữ chỗ (<EMAIL_ADMIN>/<HASH_...>/<SALT_...>) - BỎ QUA tạo tài khoản Admin.';
    RETURN;
END;

SET @Email = LOWER(LTRIM(RTRIM(@Email)));

IF EXISTS (SELECT 1 FROM dbo.Users WHERE UserId = @UserId OR Email = @Email)
BEGIN
    PRINT N'Tài khoản có UserId/Email này đã tồn tại - bỏ qua.';
    RETURN;
END;

BEGIN TRANSACTION;

-- Thêm dữ liệu mới vào bảng
INSERT INTO dbo.Users
(
    UserId,
    UserName,
    Email,
    PasswordHash,
    PasswordSalt,
    IsActivate,
    ActivatedAt,
    Privilege,
    Status
)
VALUES (
    @UserId,
    @UserName,
    @Email,
    @PasswordHash,
    @PasswordSalt,
    1,
    SYSUTCDATETIME(), -- Lấy thời gian hiện tại (UTC)
    @Privilege,
    @Status
);

INSERT INTO dbo.UserProfiles
(
    UserId,
    FullName
)
VALUES
(
    @UserId,
    @FullName
);

COMMIT TRANSACTION;
PRINT N'Đã tạo tài khoản ' + @Privilege + N' cho ' + @Email + N'.';
GO
