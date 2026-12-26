# Script SQL (4): thủ tục mật khẩu và đăng nhập, khóa tài khoản, phiên Chatbot, tài khoản SQL và phân quyền

Nhóm này gồm ba phần. Sáu tệp đầu tạo thủ tục (stored procedure: đoạn T-SQL đặt tên sẵn, lưu trong CSDL và được gọi bằng `EXEC`) cho việc đọc hash mật khẩu, ghi nhận đăng nhập, đổi mật khẩu, khóa tài khoản và cho server Chatbot kiểm tra phiên. Tệp `30_` tạo tài khoản SQL Server để phần mềm kết nối. Hai tệp `31_`, `32_` là công cụ chỉnh quyền và xem quyền.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`docs/database/21_proc_user_get_local_credentials.sql`](../database/21_proc_user_get_local_credentials.sql) | 80 | Đọc hash, salt và `AuthVersion` theo email |
| [`docs/database/22_proc_user_record_local_login.sql`](../database/22_proc_user_record_local_login.sql) | 130 | Ghi nhận đăng nhập bằng mật khẩu thành công |
| [`docs/database/23_proc_user_set_password.sql`](../database/23_proc_user_set_password.sql) | 134 | Đặt hoặc đổi mật khẩu nội bộ |
| [`docs/database/24_proc_user_deactivate.sql`](../database/24_proc_user_deactivate.sql) | 121 | Khóa tài khoản, không xóa dữ liệu |
| [`docs/database/25_proc_update_last_login_at.sql`](../database/25_proc_update_last_login_at.sql) | 77 | Thủ tục cũ cập nhật `LastLoginAt`, hiện không ai gọi |
| [`docs/database/41_proc_chatbot_resolve_session.sql`](../database/41_proc_chatbot_resolve_session.sql) | 126 | Đổi mã băm token thành danh tính cho server Chatbot |
| [`docs/database/30_create_login_and_user.sql`](../database/30_create_login_and_user.sql) | 115 | Tạo LOGIN, USER và cấp quyền cho phần mềm |
| [`docs/database/31_permissions_grant_deny_revoke.sql`](../database/31_permissions_grant_deny_revoke.sql) | 100 | Sinh và chạy một lệnh phân quyền theo tham số |
| [`docs/database/32_query_permissions.sql`](../database/32_query_permissions.sql) | 103 | Xem vai trò và quyền đã cấp (chỉ đọc) |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: phần sau dấu `-- ◄` là lời giải thích của tài liệu, không có trong tệp nguồn. Chú thích `--` thường là của tác giả. Sơ đồ bảng và các luồng đăng nhập đầy đủ nằm ở [HUONG_DAN_CO_SO_DU_LIEU.md](../HUONG_DAN_CO_SO_DU_LIEU.md).

**Ba khái niệm dùng suốt tài liệu**

- **`AuthVersion`** là số nguyên trong `dbo.Users`, tăng 1 mỗi khi thông tin xác thực đổi (mật khẩu, quyền, khóa tài khoản). Mỗi phiên trong `dbo.AuthSessions` ghi lại số này lúc tạo. Hai số lệch nhau thì phiên coi như hết hiệu lực, không cần sửa từng dòng phiên.
- **Khóa `UserManagement.Write`** là một khóa đặt tên, do lập trình viên tự quy ước. Mọi thủ tục ghi tài khoản lấy khóa này trước khi sửa, nên trong một CSDL chỉ có một thao tác ghi tài khoản chạy tại một thời điểm. Hàm Python `_lock_user()` (`src/services/database_service.py` dòng 994–997) lấy đúng khóa cùng tên khi tạo phiên, đổi quyền hoặc xử lý OTP.
- **Đường gọi từ Python**: `_call()` (dòng 527–538) tra tên thủ tục trong từ điển `PROCEDURES` rồi chạy `EXEC dbo.<tên> @thamso=?`. Khi thủ tục phát lỗi, `_failure()` (dòng 462–490) lấy mã lỗi trong thông báo ODBC và tra từ điển `ERRORS` để ra thông báo tiếng Việt.

---

## `docs/database/21_proc_user_get_local_credentials.sql`

**Vai trò.** Tạo thủ tục `usp_User_GetLocalCredentials`: đưa vào một email, trả về hash và salt để Python tự kiểm tra mật khẩu. Phía Python gọi bằng khóa `'credentials'` (dòng 58 của `src/services/database_service.py`) trong hàm `get_local_credentials()` (dòng 781–787). Hàm đó được dùng bởi `login_local()` (dòng 850) và `get_password_salt_password_privilege_user()` (dòng 797); hàm sau được `password_login()` trong `src/services/auth_adapter.py` gọi khi người dùng đăng nhập trên màn hình.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–18 | Mục đích, phụ thuộc, mã lỗi, cách chạy |
| Tham số và chốt an toàn | 19–41 | Chọn CSDL đích, chặn chạy nhầm CSDL |
| `usp_User_GetLocalCredentials` | 42–62 | Đọc thông tin xác thực theo email |
| Chạy thử và tắt chốt | 64–80 | Ví dụ gọi, trả cửa sổ SSMS về bình thường |

### Dòng 1–18 — Phần giới thiệu của tác giả

```sql
/* =============================================================================
   Tệp        : 21_proc_user_get_local_credentials.sql
   Đối tượng  : dbo.usp_User_GetLocalCredentials (STORED PROCEDURE) - README cũ mục 2.6 mục 12
   Mục đích   : Lấy UserId/Email/PasswordHash/PasswordSalt/IsActivate/AuthVersion theo email để BACKEND
   tự kiểm tra mật khẩu (SQL không so mật khẩu). Không trả Status.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51117: email khớp nhiều tài khoản
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
```

Tệp chạy lại bao nhiêu lần cũng được: nó chỉ ghi đè định nghĩa thủ tục, không đụng dữ liệu. SQL Server cho tạo thủ tục khi bảng chưa có (tên bảng chỉ được kiểm tra lúc gọi), nên chạy sai thứ tự sẽ không báo lỗi ngay mà lỗi khi phần mềm gọi. Dòng 17–18 là lệnh `USE` để sẵn dưới dạng chú thích, bỏ `--` nếu muốn tệp tự chuyển CSDL.

### Dòng 19–41 — Tham số `@DatabaseName` và chốt an toàn chọn đúng CSDL

```sql
SET NOCOUNT ON;                              -- ◄ không gửi thông báo "(n rows affected)" sau mỗi lệnh, cho cửa sổ kết quả gọn
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ DECLARE tạo biến cục bộ (tên bắt đầu bằng @); sysname là kiểu của tên đối tượng, tức nvarchar(128) không nhận NULL; N'...' là chuỗi Unicode
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ SESSION_CONTEXT là ngăn nhớ khóa/giá trị gắn với kết nối; 99_run_all.sql đặt tên CSDL đích vào đây
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    -- ◄ có giá trị thì dùng nó thay cho tên viết sẵn; CONVERT cần vì SESSION_CONTEXT trả kiểu sql_variant
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                -- ◄ DB_NAME() là CSDL đang chọn trong SSMS; <> nghĩa là "khác"
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();  -- ◄ giữ tên CSDL hiện tại để đưa vào câu báo lỗi
    -- ◄ báo lỗi mức 16 (lỗi do người dùng); hai chỗ %s lần lượt nhận hai biến cuối; WITH NOWAIT in ra ngay
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                           -- ◄ từ đây SQL Server chỉ biên dịch chứ không thực thi các lệnh sau
END
GO                                           -- ◄ GO không phải lệnh SQL: nó báo cho SSMS gửi phần phía trên thành một "batch" (một lần gửi)
SET ANSI_NULLS ON;                           -- ◄ so sánh với NULL theo chuẩn ANSI; giá trị này được lưu kèm thủ tục lúc tạo
GO
SET QUOTED_IDENTIFIER ON;                    -- ◄ dấu nháy kép dùng cho tên đối tượng, không phải chuỗi; cũng được lưu kèm thủ tục
GO

```

**Vì sao dùng `NOEXEC` thay vì `RETURN`.** `RETURN` chỉ thoát khỏi batch hiện tại; SSMS vẫn gửi các batch sau `GO`, nên thủ tục sẽ bị tạo nhầm trong CSDL khác, ví dụ `master`. `SET NOEXEC ON` gắn với kết nối nên còn hiệu lực qua các `GO`. Biến như `@DatabaseName` thì ngược lại, mất ngay sau `GO`.

`CREATE PROCEDURE` phải là lệnh đầu tiên của batch, đó là lý do có các chữ `GO` ở dòng 36–40.

### Dòng 42–62 — `usp_User_GetLocalCredentials`: đọc thông tin xác thực

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_GetLocalCredentials -- ◄ tạo mới nếu chưa có, ghi đè nếu đã có; dbo là schema (ngăn chứa đối tượng) mặc định
    @Email NVARCHAR(320)                     -- ◄ tham số vào duy nhất; dài bằng cột Users.Email
AS
BEGIN
    SET NOCOUNT ON;                          -- ◄ nên luôn có: thông báo số dòng xen vào có thể làm Python đọc nhầm tập kết quả
    SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N''); -- ◄ bỏ khoảng trắng hai đầu, đổi chữ thường; chuỗi rỗng thành NULL
    -- Snapshot tránh hai lần đọc nhìn thấy hai phiên bản dữ liệu khác nhau.
    DECLARE @Credentials TABLE (             -- ◄ biến bảng: bảng tạm chỉ sống trong lần gọi này
        UserId VARCHAR(16),Email NVARCHAR(320),PasswordHash NVARCHAR(500),
        PasswordSalt NVARCHAR(500),IsActivate BIT,AuthVersion INT);
    INSERT @Credentials                      -- ◄ chép kết quả của SELECT bên dưới vào biến bảng
    SELECT UserId,Email,PasswordHash,PasswordSalt,IsActivate,AuthVersion
    FROM dbo.Users
    -- ◄ chuẩn hóa cả cột lẫn tham số rồi so; COLLATE chọn quy tắc so chuỗi: CI không phân biệt hoa/thường, AS có phân biệt dấu
    WHERE LOWER(LTRIM(RTRIM(Email)))=@Email COLLATE Latin1_General_100_CI_AS;
    -- [Giải thích] Đọc 1 lần vào biến bảng rồi đếm/trả từ biến bảng, để số dòng đếm và dữ liệu trả về là cùng một lần đọc.
    IF (SELECT COUNT(*) FROM @Credentials)>1 -- ◄ nhiều hơn một dòng nghĩa là dữ liệu email bị trùng (chỉ khác khoảng trắng hoặc kiểu chữ)
        -- ◄ THROW phát lỗi: mã, thông báo, trạng thái; thủ tục dừng tại đây
        THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng.',1;
    -- Không trả Status trong dữ liệu xác thực vì đó chỉ là thông tin phụ.
    SELECT * FROM @Credentials;              -- ◄ tập kết quả trả cho Python; không tìm thấy email thì là 0 dòng, không phải lỗi
END;
GO
```

**Tham số và kết quả.** Vào: `@Email`. Ra: 0 hoặc 1 dòng gồm `UserId`, `Email`, `PasswordHash`, `PasswordSalt`, `IsActivate`, `AuthVersion`. Thủ tục không mở giao dịch và không lấy khóa vì nó chỉ đọc.

**Mã lỗi.** `51117` → `AMBIGUOUS_EMAIL`, "Email khớp nhiều tài khoản; cần kiểm tra dữ liệu." (dòng 81 của `database_service.py`). Ràng buộc `UQ_Users_Email` đã chặn hai email giống hệt nhau, nhưng ví dụ một email có khoảng trắng đứng đầu vẫn lọt qua ràng buộc đó.

**Vì sao SQL không tự so mật khẩu.** Hash dùng scrypt, tính trong `src/services/hash.py`; SQL Server không có sẵn hàm này. Email không tồn tại trả 0 dòng, và Python tự quyết định câu báo lỗi: `login_local()` dùng chung câu "Email hoặc mật khẩu không đúng." cho cả email lạ lẫn mật khẩu sai.

Điều kiện dòng 55 bọc cột `Email` trong hàm nên SQL Server không tra nhanh được bằng chỉ mục của `UQ_Users_Email` mà phải duyệt các dòng. Với vài nghìn tài khoản, việc này không đáng kể.

### Dòng 64–80 — Khối chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail           NVARCHAR(320) = N'quan@example.com';
DECLARE @MauUserId          VARCHAR(16)   = '0123456789ABCDEF';
DECLARE @MauExpectedVersion INT           = 2;   -- minh họa: phải dùng AuthVersion THẬT vừa đọc

EXEC dbo.usp_User_GetLocalCredentials @Email=@MauEmail;
-- Backend verify mật khẩu; nếu đúng, truyền UserId/AuthVersion của dòng vừa đọc:
EXEC dbo.usp_User_RecordLocalLogin
@UserId=@MauUserId,@ExpectedAuthVersion=@MauExpectedVersion;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                              -- ◄ bật lại việc thực thi; nếu quên, mọi lệnh gõ tiếp trong cửa sổ này sẽ im lặng không chạy
GO
```

Khối `/* ... */` là chú thích nên không chạy khi nhấn F5 cả tệp. Muốn thử thì bôi đen từ dòng 68 tới dòng 75. Lần gọi thứ hai chỉ thành công khi `UserId` và `AuthVersion` là giá trị thật vừa đọc từ lần gọi đầu.

**Tóm tắt luồng chạy**
- Người dùng nhập email và mật khẩu; `password_login()` gọi xuống `get_local_credentials()`.
- Thủ tục trả hash, salt, `IsActivate`, `AuthVersion`.
- Python tính hash của mật khẩu vừa nhập và so với hash đã lưu.
- Đúng thì Python mang `UserId` và `AuthVersion` vừa đọc sang `usp_User_RecordLocalLogin`.

**Lưu ý khi sửa tệp này**
- Python đọc theo tên cột, nên đổi tên cột trong biến bảng sẽ làm hỏng đăng nhập.
- Kết quả có hash và salt: không đưa thẳng ra giao diện hay nhật ký.

---

## `docs/database/22_proc_user_record_local_login.sql`

**Vai trò.** Tạo thủ tục `usp_User_RecordLocalLogin`: ghi giờ đăng nhập sau khi Python đã kiểm tra mật khẩu đúng. Khóa Python là `'login'` (dòng 59), hàm gọi là `record_local_login()` (dòng 817–824). Hàm này được `login_local()`, `update_last_login_at()` và `password_login()` (`src/services/auth_adapter.py` dòng 295) dùng.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–24 | Mục đích và danh sách mã lỗi |
| Tham số và chốt an toàn | 25–47 | Như mục "Dòng 19–41" của tệp `21_` |
| `usp_User_RecordLocalLogin` | 48–115 | Kiểm tra lại rồi cập nhật `LastLoginAt` |
| Chạy thử và tắt chốt | 117–130 | Ví dụ gọi |

### Dòng 1–24 — Phần giới thiệu của tác giả

```sql
/* =============================================================================
   Tệp        : 22_proc_user_record_local_login.sql
   Đối tượng  : dbo.usp_User_RecordLocalLogin (STORED PROCEDURE) - README cũ mục 2.6 mục 13
   Mục đích   : Ghi nhận đăng nhập bằng mật khẩu nội bộ thành công (cập nhật LastLoginAt).
   Chỉ chấp nhận khi tài khoản đang hoạt động, còn mật khẩu và AuthVersion KHÔNG đổi
   kể từ lúc backend đọc bằng usp_User_GetLocalCredentials (chống đổi mật khẩu song song).
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51100: không tìm thấy tài khoản / thiếu UserId-Email / liên kết hỏng
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51104: tài khoản chưa kích hoạt hoặc đã bị vô hiệu hóa
     51115: AuthVersion đã thay đổi, cần xác thực lại
     51117: email khớp nhiều tài khoản
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
```

Chạy lại an toàn. Cần bảng `Users` và `UserProfiles` vì kết quả trả về ghép hồ sơ từ cả hai bảng.

### Dòng 25–47 — Tham số và chốt an toàn

```sql
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích, sửa nếu CSDL của bạn tên khác
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ chạy qua 99_run_all.sql thì lấy tên CSDL từ đó
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                -- ◄ chọn sai CSDL: báo lỗi và bật NOEXEC để không tạo thủ tục nhầm chỗ
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;
END
GO
SET ANSI_NULLS ON;                           -- ◄ hai thiết lập được lưu kèm thủ tục
GO
SET QUOTED_IDENTIFIER ON;
GO

```

Ý nghĩa từng dòng giống mục "Dòng 19–41" của `21_proc_user_get_local_credentials.sql` ở đầu tài liệu này.

### Dòng 48–62 — Khai báo tham số, chế độ giao dịch và bảng kết quả

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_RecordLocalLogin
    @UserId VARCHAR(16), @ExpectedAuthVersion INT -- ◄ AuthVersion mà Python đọc được lúc kiểm tra mật khẩu
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;                       -- ◄ gặp lỗi lúc chạy thì hủy cả giao dịch, không để lại nửa chừng
    -- ◄ @@TRANCOUNT là số giao dịch đang mở trên kết nối; khác 0 nghĩa là nơi gọi đã mở sẵn một giao dịch
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (                  -- ◄ biến bảng giữ hồ sơ sẽ trả về; cột trùng với kết quả của các thủ tục usp_User_* khác
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
```

**Vì sao từ chối giao dịch bao ngoài.** Trong SQL Server, `ROLLBACK` hủy toàn bộ giao dịch chứ không chỉ phần bên trong. Nếu nơi gọi đang mở giao dịch, `ROLLBACK` ở đây sẽ xóa cả việc của nơi gọi, còn `COMMIT` ở đây lại chưa ghi thật. Vì vậy `_call()` trong Python luôn dùng `transactional=False`. Mã `51102` → "Cấu hình transaction chưa phù hợp."

### Dòng 63–69 — Mở giao dịch và lấy khóa ghi tài khoản

```sql
    BEGIN TRY                                -- ◄ lỗi trong khối TRY sẽ nhảy xuống khối CATCH ở dòng 109
        BEGIN TRANSACTION;                   -- ◄ từ đây tới COMMIT, mọi thay đổi cùng thành công hoặc cùng bị hủy
        DECLARE @LockResult INT;             -- ◄ nhận kết quả xin khóa
        -- ◄ thủ tục hệ thống cấp "application lock": khóa theo tên tự đặt, không gắn với bảng nào
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ Exclusive: chỉ một phiên giữ; Transaction: tự nhả khi COMMIT/ROLLBACK; chờ tối đa 10000 ms
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        -- ◄ số âm là không lấy được (hết giờ chờ, bị hủy, deadlock)
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
```

Mã `51103` → `BUSY`, "Hệ thống đang bận; vui lòng thử lại." (dòng 68 của `database_service.py`). Khóa này không tự chặn ai sửa bảng `Users` trực tiếp; nó chỉ có tác dụng với những đoạn mã cùng xin đúng tên khóa.

### Dòng 70–91 — Xác định tài khoản

```sql
        DECLARE @Email NVARCHAR(320)=NULL;   -- ◄ thủ tục này không có tham số @Email; biến luôn là NULL, giữ lại để đoạn mã giống các thủ tục khác
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),''); -- ◄ bỏ khoảng trắng; chuỗi rỗng thành NULL
        -- ◄ NULL qua các hàm vẫn là NULL
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;        -- ◄ mã tài khoản tìm thấy; NULL là chưa thấy
    DECLARE @EmailMatches BIGINT=0;          -- ◄ số dòng khớp email
        IF @UserId IS NOT NULL
        BEGIN
            -- ◄ có trong bảng thì @Id nhận giá trị; không có thì @Id giữ NULL
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL           -- ◄ nhánh này không bao giờ chạy ở đây vì @Email luôn NULL
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        -- ◄ không thấy tài khoản, hoặc UserId rỗng
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
```

Giờ `@Now` (dòng 69, khối trên) lấy bằng `SYSUTCDATETIME()`: giờ máy chủ theo UTC. Toàn bộ cột thời gian trong CSDL dùng UTC; giao diện tự đổi sang giờ địa phương khi hiển thị.

Vì `@Email` luôn `NULL`, mã `51117` ghi ở đầu tệp thực tế không thể xảy ra trong thủ tục này. Mã `51100` → "Không tìm thấy tài khoản."

### Dòng 92–107 — Kiểm tra lại điều kiện, ghi giờ đăng nhập, chụp kết quả

```sql
        -- ◄ tài khoản phải đang hoạt động ngay tại thời điểm này
        IF NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id AND IsActivate=1)
            -- ◄ đã bị khóa trong lúc đăng nhập
            THROW 51104,N'Tài khoản chưa được kích hoạt hoặc đã bị vô hiệu hóa.',1;
        -- ◄ NOT EXISTS(SELECT 1 ...) đúng khi không có dòng nào thỏa điều kiện
        IF @ExpectedAuthVersion IS NULL OR NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id
            -- ◄ phiên bản phải trùng lúc kiểm tra mật khẩu, và tài khoản vẫn còn mật khẩu nội bộ
            AND AuthVersion=@ExpectedAuthVersion AND PasswordHash IS NOT NULL)
            -- ◄ có người vừa đổi mật khẩu/quyền: lần kiểm tra trước không còn giá trị
            THROW 51115,N'Dữ liệu xác thực đã thay đổi; cần đăng nhập lại.',1;
        -- ◄ chỉ đổi LastLoginAt; không đụng UpdatedAt và không tăng AuthVersion, nên phiên cũ vẫn dùng được
        UPDATE dbo.Users SET LastLoginAt=@Now WHERE UserId=@Id;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        -- ◄ chép hồ sơ vào biến bảng khi vẫn còn giữ khóa
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               -- ◄ chỉ báo có/không có mật khẩu, không trả hash
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        -- ◄ LEFT JOIN: tài khoản chưa có hồ sơ vẫn trả về, các cột hồ sơ là NULL
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;                              -- ◄ ghi thật và nhả khóa UserManagement.Write
```

**Ví dụ tình huống `51115`.** Máy A đọc `AuthVersion = 5` và kiểm tra mật khẩu cũ đúng. Trước khi máy A ghi nhận, quản trị viên đổi mật khẩu, số này thành 6. Máy A gửi số 5 nên bị từ chối với thông báo "Thông tin xác thực đã thay đổi; hãy xác thực lại." Thứ tự kiểm tra cũng quan trọng: khóa tài khoản vừa đặt `IsActivate = 0` vừa tăng `AuthVersion`, và người dùng nhận `51104` ("Tài khoản chưa kích hoạt hoặc đã bị vô hiệu hóa.") vì điều kiện đó đứng trước.

### Dòng 108–115 — Xử lý lỗi và trả kết quả

```sql
    END TRY
    BEGIN CATCH                              -- ◄ mọi lỗi ở khối TRY, kể cả THROW, tới đây
        IF XACT_STATE()<>0 ROLLBACK;         -- ◄ XACT_STATE() khác 0 là còn giao dịch mở (1: còn ghi được; -1: chỉ còn cách hủy)
        -- ◄ THROW không tham số phát lại đúng lỗi ban đầu
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;                   -- ◄ chỉ trả dữ liệu sau khi COMMIT xong
END;
GO
```

**Kết quả.** Một dòng 19 cột: hồ sơ tài khoản, `AuthVersion` và `HasLocalPassword`. Python nhận qua `records[0]`.

### Dòng 117–130 — Khối chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauUserId          VARCHAR(16) = '0123456789ABCDEF';
DECLARE @MauExpectedVersion INT         = 2;   -- AuthVersion đọc từ usp_User_GetLocalCredentials

EXEC dbo.usp_User_RecordLocalLogin
@UserId=@MauUserId,@ExpectedAuthVersion=@MauExpectedVersion;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                              -- ◄ trả cửa sổ truy vấn về trạng thái thực thi bình thường
GO
```

Bôi đen dòng 121–125 để thử. Giá trị `2` chỉ là minh họa; `AuthVersion` sai sẽ cho lỗi `51115`.

**Tóm tắt luồng chạy**
- Python kiểm tra mật khẩu xong, gọi thủ tục với `UserId` và `AuthVersion` vừa đọc.
- Thủ tục mở giao dịch, lấy khóa, tìm tài khoản, kiểm tra `IsActivate` rồi `AuthVersion`.
- Cập nhật `LastLoginAt`, chụp hồ sơ, `COMMIT`, trả hồ sơ.
- `password_login()` không xét kết quả: ghi giờ đăng nhập lỗi thì vẫn đi tiếp sang `create_session_by_email()`, nơi `AuthVersion` được kiểm tra lần nữa trước khi tạo phiên.

**Lưu ý khi sửa tệp này**
- Thêm một cột vào `@Result` thì phải thêm vào `INSERT ... SELECT` đúng vị trí: `INSERT` ở đây ghép theo thứ tự, không theo tên.
- Đừng để việc lâu bên trong giao dịch: mọi thao tác ghi tài khoản khác đang xếp hàng chờ khóa.

---

## `docs/database/23_proc_user_set_password.sql`

**Vai trò.** Tạo thủ tục `usp_User_SetPassword`: lưu hash và salt mới, đồng thời làm mọi phiên cũ hết hiệu lực. Khóa Python là `'password'` (dòng 60), hàm gọi là `update_password_user()` (dòng 871–895). Hai nơi dùng: quản trị viên đổi mật khẩu (`change_password_user()`, `src/gui/home_window.py` dòng 1245) và quên mật khẩu qua OTP (`update_password_for_user_in_thread()`, `src/gui/login_gui.py` dòng 1047).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–24 | Mục đích và danh sách mã lỗi |
| Tham số và chốt an toàn | 25–47 | Như mục "Dòng 19–41" của tệp `21_` |
| `usp_User_SetPassword` | 48–117 | Kiểm tra phiên bản, lưu hash mới, tăng `AuthVersion` |
| Chạy thử và tắt chốt | 119–134 | Ví dụ gọi |

### Dòng 1–24 — Phần giới thiệu của tác giả

```sql
/* =============================================================================
   Tệp        : 23_proc_user_set_password.sql
   Đối tượng  : dbo.usp_User_SetPassword (STORED PROCEDURE) - README cũ mục 2.6 mục 14
   Mục đích   : Đặt/đổi mật khẩu nội bộ (hash/salt do backend tạo), tăng AuthVersion để các phiên cũ
   hết hiệu lực. Yêu cầu @ExpectedAuthVersion khớp phiên bản hiện tại.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51100: không tìm thấy tài khoản / thiếu UserId-Email / liên kết hỏng
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51104: tài khoản chưa kích hoạt hoặc đã bị vô hiệu hóa
     51115: AuthVersion đã thay đổi, cần xác thực lại
     51116: hash mật khẩu rỗng
     51117: email khớp nhiều tài khoản
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
```

Chạy lại an toàn, không đổi mật khẩu của ai. Thủ tục chỉ nhận hash; mật khẩu gốc không bao giờ được gửi tới SQL Server.

### Dòng 25–47 — Tham số và chốt an toàn

```sql
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ ưu tiên tên do 99_run_all.sql đặt
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                -- ◄ sai CSDL thì báo lỗi và ngừng thực thi các batch sau
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;
END
GO
SET ANSI_NULLS ON;                           -- ◄ hai thiết lập được lưu kèm thủ tục
GO
SET QUOTED_IDENTIFIER ON;
GO

```

Ý nghĩa từng dòng giống mục "Dòng 19–41" của tệp `21_` ở đầu tài liệu này.

### Dòng 48–63 — Khai báo tham số và bảng kết quả

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_SetPassword
    @UserId VARCHAR(16), @PasswordHash NVARCHAR(500), -- ◄ hash mới do Python tính sẵn
    -- ◄ phiên bản Python đã đọc; salt có thể bỏ trống nếu hash tự chứa salt
    @ExpectedAuthVersion INT, @PasswordSalt NVARCHAR(500)=NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;                       -- ◄ lỗi lúc chạy thì hủy cả giao dịch
    -- ◄ từ chối nếu nơi gọi đang mở giao dịch, để ROLLBACK bên dưới không hủy nhầm việc của họ
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (                  -- ◄ hồ sơ trả về sau khi đổi; không có hash hay salt
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
```

### Dòng 64–70 — Mở giao dịch và lấy khóa ghi tài khoản

```sql
    BEGIN TRY
        BEGIN TRANSACTION;                   -- ◄ bắt đầu nhóm thay đổi không tách rời
        DECLARE @LockResult INT;
        -- ◄ xin khóa chung của mọi thao tác ghi tài khoản
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ giữ một mình, tự nhả khi giao dịch kết thúc, chờ tối đa 10 giây
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        -- ◄ số âm là không lấy được khóa: Python báo BUSY
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME(); -- ◄ giờ UTC của máy chủ, dùng cho UpdatedAt
```

### Dòng 71–92 — Xác định tài khoản

```sql
        DECLARE @Email NVARCHAR(320)=NULL;   -- ◄ không có tham số @Email nên biến này luôn NULL
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),''); -- ◄ bỏ khoảng trắng; rỗng thành NULL
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;        -- ◄ mã tài khoản tìm thấy
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL
        BEGIN
            -- ◄ tìm đúng theo khóa chính
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL           -- ◄ nhánh theo email không bao giờ chạy trong thủ tục này
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        -- ◄ không có tài khoản: Python báo "Không tìm thấy tài khoản."
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
```

Giống `usp_User_RecordLocalLogin`, mã `51117` được viết trong nhánh email nên không thể xảy ra ở đây. `update_password_user()` tự tra `UserId` từ email trước khi gọi, nếu nơi gọi chưa có.

### Dòng 93–109 — Kiểm tra điều kiện, lưu mật khẩu mới, chụp kết quả

```sql
        -- ◄ tài khoản chưa kích hoạt hoặc đã khóa thì không được đổi mật khẩu
        IF NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id AND IsActivate=1)
            THROW 51104,N'Tài khoản chưa được kích hoạt hoặc đã bị vô hiệu hóa.',1;
        -- ◄ hash rỗng hoặc toàn khoảng trắng: chặn để không tạo tài khoản không đăng nhập được
        IF NULLIF(LTRIM(RTRIM(@PasswordHash)),N'') IS NULL THROW 51116,N'Hash mật khẩu không được rỗng.',1;
        -- ◄ phiên bản phải khớp; không đòi phải có mật khẩu cũ, nên tài khoản Google/Facebook cũng đặt được
        IF @ExpectedAuthVersion IS NULL OR NOT EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id AND AuthVersion=@ExpectedAuthVersion)
            -- ◄ có thay đổi khác xen vào từ lúc xác thực
            THROW 51115,N'Dữ liệu xác thực đã thay đổi; cần xác thực lại.',1;
        -- ◄ ghi đè hash và salt cùng lúc
        UPDATE dbo.Users SET PasswordHash=@PasswordHash,PasswordSalt=@PasswordSalt,
            -- ◄ tăng phiên bản: mọi phiên và mã OTP cũ mang số cũ nên hết giá trị
            UpdatedAt=@Now,AuthVersion=AuthVersion+1 WHERE UserId=@Id;
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        -- ◄ chụp hồ sơ khi còn giữ khóa; AuthVersion ở đây là số đã tăng
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        -- ◄ vẫn trả tài khoản chưa có dòng hồ sơ
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;                              -- ◄ ghi thật và nhả khóa
```

**Mã lỗi riêng.** `51116` → `INVALID_HASH`, "Hash mật khẩu không hợp lệ."; `51115` → "Thông tin xác thực đã thay đổi; hãy xác thực lại."; `51104` → "Tài khoản chưa kích hoạt hoặc đã bị vô hiệu hóa."

**Vì sao không sửa bảng `AuthSessions`.** Câu truy vấn khôi phục phiên (`get_user_by_session()`, dòng 1128–1148 của `database_service.py`) đòi `s.AuthVersion=u.AuthVersion`. Tăng số ở `Users` là đủ để mọi thiết bị phải đăng nhập lại, dù cột `RevokedAt` của các phiên cũ vẫn trống.

### Dòng 110–117 — Xử lý lỗi và trả kết quả

```sql
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;         -- ◄ còn giao dịch mở thì hủy, nhả luôn khóa
        -- ◄ phát lại lỗi gốc để Python tra đúng mã trong ERRORS
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;                   -- ◄ một dòng hồ sơ có AuthVersion mới
END;
GO
```

### Dòng 119–134 — Khối chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauUserId          VARCHAR(16)   = '0123456789ABCDEF';
DECLARE @MauHash            NVARCHAR(500) = N'<HASH_MOI_HOP_LE>';   -- sinh bằng src/services/hash.py
DECLARE @MauSalt            NVARCHAR(500) = N'SALT_HOP_LE';
DECLARE @MauExpectedVersion INT           = 3;                      -- AuthVersion hiện tại (minh họa)

EXEC dbo.usp_User_SetPassword @UserId=@MauUserId,
@PasswordHash=@MauHash, @PasswordSalt=@MauSalt,@ExpectedAuthVersion=@MauExpectedVersion;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                              -- ◄ trả cửa sổ truy vấn về bình thường
GO
```

Hash trong ví dụ là chuỗi giữ chỗ. Nếu chạy nguyên như vậy với một tài khoản thật, thủ tục vẫn lưu chuỗi đó (nó chỉ kiểm tra không rỗng) và người dùng sẽ không đăng nhập được. Hash thật phải do `src/services/hash.py` tạo.

**Tóm tắt luồng chạy**
- Quên mật khẩu: `verify_and_consume_otp()` xác nhận mã và trả `UserId`, `AuthVersion`; quản trị viên thì lấy `AuthVersion` từ dòng đang chọn trên bảng.
- Python băm mật khẩu bằng scrypt rồi gọi thủ tục.
- Thủ tục khóa, kiểm tra, lưu hash, tăng `AuthVersion`, trả hồ sơ.
- Các thiết bị đang đăng nhập bị từ chối ở lần kiểm tra phiên kế tiếp.

**Lưu ý khi sửa tệp này**
- Bỏ `AuthVersion=AuthVersion+1` thì kẻ đang giữ phiên cũ vẫn dùng tiếp được sau khi chủ tài khoản đổi mật khẩu.
- Thủ tục không kiểm tra người gọi có phải quản trị viên. Việc đó nằm ở phía Python.

---


## `docs/database/24_proc_user_deactivate.sql`

**Vai trò.** Tạo thủ tục `usp_User_Deactivate`: khóa tài khoản nhưng giữ nguyên dữ liệu. Khóa Python là `'deactivate'` (dòng 55), được `activate_user(activate=False)` gọi (dòng 745–753). Trên giao diện, đó là nút khóa trong `activate_account_user()` (`src/gui/home_window.py` dòng 1114–1134).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–21 | Mục đích và danh sách mã lỗi |
| Tham số và chốt an toàn | 22–44 | Như mục "Dòng 19–41" của tệp `21_` |
| `usp_User_Deactivate` | 45–108 | Tìm theo ID hoặc email rồi khóa |
| Chạy thử và tắt chốt | 110–121 | Ví dụ gọi |

### Dòng 1–21 — Phần giới thiệu của tác giả

```sql
/* =============================================================================
   Tệp        : 24_proc_user_deactivate.sql
   Đối tượng  : dbo.usp_User_Deactivate (STORED PROCEDURE) - README cũ mục 2.6 mục 15
   Mục đích   : Vô hiệu hóa (khóa) tài khoản: IsActivate = 0, tăng AuthVersion; giữ ActivatedAt và Status.
   Không xóa dữ liệu (muốn xóa hẳn: usp_User_Delete).
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles).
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
```

Chạy lại an toàn. Khóa là thao tác đảo ngược được bằng `usp_User_Activate`; còn xóa hẳn là việc của `usp_User_Delete`.

### Dòng 22–44 — Tham số và chốt an toàn

```sql
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ ưu tiên tên do 99_run_all.sql đặt
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                -- ◄ sai CSDL thì báo lỗi và ngừng thực thi các batch sau
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;
END
GO
SET ANSI_NULLS ON;                           -- ◄ hai thiết lập được lưu kèm thủ tục
GO
SET QUOTED_IDENTIFIER ON;
GO

```

Ý nghĩa từng dòng giống mục "Dòng 19–41" của tệp `21_` ở đầu tài liệu này.

### Dòng 45–59 — Khai báo tham số và bảng kết quả

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_Deactivate
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL -- ◄ "=NULL" là giá trị mặc định: chỉ cần truyền một trong hai
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;                       -- ◄ lỗi lúc chạy thì hủy cả giao dịch
    -- ◄ không chạy bên trong giao dịch của nơi gọi
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
    DECLARE @Result TABLE (                  -- ◄ hồ sơ trả về cho Python
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
```

### Dòng 60–66 — Mở giao dịch và lấy khóa ghi tài khoản

```sql
    BEGIN TRY
        BEGIN TRANSACTION;                   -- ◄ bắt đầu nhóm thay đổi không tách rời
        DECLARE @LockResult INT;
        -- ◄ xin khóa chung của mọi thao tác ghi tài khoản
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ giữ một mình, tự nhả khi giao dịch kết thúc, chờ tối đa 10 giây
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        -- ◄ không lấy được khóa: Python báo BUSY
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME(); -- ◄ giờ UTC của máy chủ
```

### Dòng 67–87 — Tìm tài khoản theo ID hoặc email

```sql
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),''); -- ◄ rỗng coi như không truyền
        -- ◄ chuẩn hóa email; ở thủ tục này @Email là tham số thật
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');
        DECLARE @Id VARCHAR(16)=NULL;
    DECLARE @EmailMatches BIGINT=0;
        IF @UserId IS NOT NULL               -- ◄ có ID thì chỉ tìm theo ID, bỏ qua email
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
        END
        ELSE IF @Email IS NOT NULL           -- ◄ chỉ khi không có ID mới tìm theo email
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            -- ◄ MIN lấy một ID làm đại diện, COUNT_BIG đếm số dòng khớp trong cùng một lần đọc
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
            FROM dbo.Users AS u
            -- ◄ so không phân biệt hoa/thường, đã bỏ khoảng trắng
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1               -- ◄ trùng thì dừng, không khóa bừa một người
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        -- ◄ không thấy, hoặc cả hai tham số đều rỗng
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
```

ID sai không được chuyển sang tìm theo email. Nếu chuyển, một ID gõ nhầm kèm email của người khác có thể khóa nhầm người. Khác với hai thủ tục trước, mã `51117` ở đây xảy ra được: khi gọi chỉ bằng email và dữ liệu có email trùng sau chuẩn hóa.

### Dòng 88–100 — Khóa tài khoản và chụp kết quả

```sql
        -- Giữ ActivatedAt như thời điểm kích hoạt lần đầu. Không đổi Status.
        -- ◄ cấm đăng nhập và làm mọi phiên đang mở hết hiệu lực
        UPDATE dbo.Users SET IsActivate=0,UpdatedAt=@Now,AuthVersion=AuthVersion+1
        WHERE UserId=@Id AND IsActivate=1;   -- ◄ đã khóa rồi thì không cập nhật dòng nào, AuthVersion không tăng thêm
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        -- ◄ đọc lại hồ sơ hiện tại, dù vừa đổi hay đã khóa từ trước
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        -- ◄ vẫn trả tài khoản chưa có dòng hồ sơ
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;
        COMMIT;                              -- ◄ ghi thật và nhả khóa
```

Gọi hai lần cho cùng kết quả: lần hai vẫn báo thành công với `IsActivate = 0`. `ActivatedAt` được giữ để phân biệt "từng kích hoạt rồi bị khóa" với "đăng ký mới, chưa duyệt lần nào".

### Dòng 101–108 — Xử lý lỗi và trả kết quả

```sql
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;         -- ◄ còn giao dịch mở thì hủy
        -- ◄ phát lại lỗi gốc
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;                   -- ◄ một dòng hồ sơ
END;
GO
```

### Dòng 110–121 — Khối chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail NVARCHAR(320) = N'quan.new@example.com';

EXEC dbo.usp_User_Deactivate @Email=@MauEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                              -- ◄ trả cửa sổ truy vấn về bình thường
GO
```

Khác với hai thủ tục trên, ví dụ này không cần `AuthVersion`: chạy phần bôi đen với email thật là khóa tài khoản đó ngay.

**Tóm tắt luồng chạy**
- Quản trị viên chọn một dòng, nhấn khóa, xác nhận trong hộp thoại.
- Python gọi thủ tục với cả `UserId` và email; `UserId` được ưu tiên.
- Thủ tục đặt `IsActivate = 0` và tăng `AuthVersion`.
- Người bị khóa không đăng nhập lại được, và các phiên đang có bị từ chối ở lần kiểm tra kế tiếp.

**Lưu ý khi sửa tệp này**
- Thủ tục không chặn việc khóa quản trị viên cuối cùng. Giao diện chỉ chặn tự khóa chính mình (`_block_self_action()`, dòng 1102–1112 của `home_window.py`). Gọi từ SSMS thì không có lớp chặn nào.

---

## `docs/database/25_proc_update_last_login_at.sql`

**Vai trò.** Tạo thủ tục cũ `usp_UpdateLastLoginAt`: ghi giờ đăng nhập theo email. Thủ tục không có trong từ điển `PROCEDURES`, và tìm trong `src/` không thấy nơi nào gọi. Hàm Python tên gần giống, `update_last_login_at()` (dòng 826–837), thật ra gọi `usp_User_RecordLocalLogin`.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–18 | Mục đích, ghi rõ đây là thủ tục cũ |
| Tham số và chốt an toàn | 19–41 | Như mục "Dòng 19–41" của tệp `21_` |
| `usp_UpdateLastLoginAt` | 42–64 | Cập nhật hai cột thời gian |
| Chạy thử và tắt chốt | 66–77 | Ví dụ gọi |

### Dòng 1–18 — Phần giới thiệu của tác giả

```sql
/* =============================================================================
   Tệp        : 25_proc_update_last_login_at.sql
   Đối tượng  : dbo.usp_UpdateLastLoginAt (STORED PROCEDURE) - README cũ mục 2.6 (Procedure cập nhật thời gian đăng nhập)
   Mục đích   : Cập nhật LastLoginAt/UpdatedAt theo email mỗi khi đăng nhập thành công (procedure cũ,
   đơn giản; luồng mới dùng usp_User_RecordLocalLogin).
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     (không có)
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
```

Chạy lại an toàn. Tệp được giữ để công cụ cũ còn gọi thủ tục này không bị hỏng.

### Dòng 19–41 — Tham số và chốt an toàn

```sql
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ ưu tiên tên do 99_run_all.sql đặt
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                -- ◄ sai CSDL thì báo lỗi và ngừng thực thi các batch sau
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;
END
GO
SET ANSI_NULLS ON;                           -- ◄ hai thiết lập được lưu kèm thủ tục
GO
SET QUOTED_IDENTIFIER ON;
GO

```

Ý nghĩa từng dòng giống mục cùng số dòng của tệp `21_` ở đầu tài liệu này.

### Dòng 42–64 — `usp_UpdateLastLoginAt`: ghi giờ đăng nhập theo email

```sql
CREATE OR ALTER PROCEDURE [dbo].[usp_UpdateLastLoginAt] -- ◄ dấu [ ] bao tên đối tượng; dbo.usp_... và [dbo].[usp_...] là một
    @Email NVARCHAR(320)                     -- ◄ tham số vào duy nhất
AS
BEGIN
    SET NOCOUNT ON;

    -- Chuẩn hóa email giống các procedure usp_User_* (bỏ khoảng trắng hai đầu, chữ thường);
    -- chuỗi rỗng coi như không truyền -> không cập nhật gì.
    SET @Email = NULLIF(LOWER(LTRIM(RTRIM(@Email))), N''); -- ◄ chuẩn hóa email; rỗng thành NULL
    IF @Email IS NULL
        RETURN;                              -- ◄ thoát thủ tục, không làm gì và không báo lỗi

    DECLARE @Now DATETIME2(7) = SYSUTCDATETIME(); -- ◄ giờ UTC; giữ trong biến để hai cột nhận cùng một giá trị

    -- Chỉ ghi nhận đăng nhập cho tài khoản đang hoạt động (IsActivate = 1),
    -- giống usp_User_RecordLocalLogin / usp_User_LoginExternal.
    UPDATE dbo.Users
    SET LastLoginAt = @Now,
        UpdatedAt   = @Now                   -- ◄ khác bản mới: bản này sửa cả UpdatedAt
    -- ◄ so theo cùng quy tắc với các thủ tục usp_User_*
    WHERE LOWER(LTRIM(RTRIM(Email))) = @Email COLLATE Latin1_General_100_CI_AS
      AND IsActivate = 1;                    -- ◄ tài khoản bị khóa thì bỏ qua
END;
GO
```

Thủ tục không trả dòng nào và không phát mã lỗi: email không tồn tại, bị khóa hay thành công đều trông giống nhau với nơi gọi. Nó không mở giao dịch riêng; một lệnh `UPDATE` đơn lẻ tự nó đã trọn vẹn.

So với `usp_User_RecordLocalLogin`, bản này không kiểm tra `AuthVersion`, không lấy khóa `UserManagement.Write` và không chặn email trùng (sẽ cập nhật mọi dòng khớp). Mã mới nên dùng `usp_User_RecordLocalLogin`.

### Dòng 66–77 — Khối chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail NVARCHAR(320) = N'quan@example.com';

EXEC dbo.usp_UpdateLastLoginAt @Email=@MauEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                              -- ◄ trả cửa sổ truy vấn về bình thường
GO
```

**Tóm tắt luồng chạy**
- Hiện không có luồng nào của phần mềm chạy qua thủ tục này.
- Nếu gọi tay: chuẩn hóa email, rỗng thì thoát, còn lại cập nhật hai cột thời gian.

**Lưu ý khi sửa tệp này**
- Muốn bỏ hẳn thủ tục thì kiểm tra công cụ bên ngoài trước, rồi sửa cả `99_run_all.sql` (dòng 78) và `docs/database/README.md`.

---

## `docs/database/41_proc_chatbot_resolve_session.sql`

**Vai trò.** Tạo thủ tục `usp_Chatbot_ResolveSession` và vai trò `role_chatbot_auth`. Server Chatbot (dự án khác, chạy ở máy khác) nhận token từ phần mềm desktop và cần biết token đó của ai. Nơi gọi là server Chatbot, không phải phần mềm này; `src/services/chatbot_client.py` chỉ gửi token đi. Mã lỗi vẫn được khai báo trong `ERRORS` (dòng 93–94) để thông báo thống nhất.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–28 | Lý do dùng thủ tục, mã lỗi, cách chạy |
| Tham số và chốt an toàn | 29–46 | Chặn chạy nhầm CSDL |
| Kiểm tra điều kiện | 47–72 | Đủ bảng chưa, có xung đột tên không |
| `usp_Chatbot_ResolveSession` | 73–102 | Kiểm tra phiên và trả danh tính |
| Vai trò và ghi nhận | 104–112 | Tạo role, cấp quyền, ghi mã script |
| Chạy thử và tắt chốt | 114–126 | Ví dụ gọi |

### Dòng 1–28 — Phần giới thiệu của tác giả

```sql
/* =============================================================================
   Tệp        : 41_proc_chatbot_resolve_session.sql   (module Chatbot - tùy chọn)
   Đối tượng  : dbo.usp_Chatbot_ResolveSession (STORED PROCEDURE) + role role_chatbot_auth
   Mục đích   : Chatbot (dự án AI_chatbot, chạy ở máy khác) cần biết "token mà app desktop gửi kèm
                là của ai" để mỗi người chỉ thấy hội thoại của chính mình. Procedure nhận MÃ BĂM
                SHA-256 của token, kiểm tra y hệt điều kiện app dùng khi khôi phục phiên
                (database_service.get_user_by_session) và trả về đúng 1 dòng:
                UserId, Email, UserName, Privilege, ExpiresAt.
   Vì sao dùng procedure: login của chatbot chỉ được EXECUTE procedure này (qua role
                role_chatbot_auth), KHÔNG đọc được bảng Users (mật khẩu băm, salt...) và KHÔNG ghi
                được AuthSessions. Procedure và bảng cùng chủ dbo ("ownership chaining") nên không
                cần cấp quyền SELECT trên bảng.
   Khi nào chạy: khi Chatbot dùng APP_AUTH_METHOD=procedure (khuyên dùng khi chạy thật).
   Chạy lại được không: CÓ - CREATE OR ALTER, không đụng tới dữ liệu.
   Phụ thuộc  : bảng 01 (Users), 03 (AuthSessions) và 40 (AppSchemaMigrations).
   Quyền      : tài khoản DBA / db_owner.
   Mã lỗi THROW (module Chatbot dùng khối 52000-52099):
     52000: token sai / hết hạn / đã đăng xuất / tài khoản bị khóa
     52001: không truyền mã băm
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
                Sau đó tạo login cho chatbot và thêm vào role: chạy
                scripts\sql\03_app_auth_login.sql trong dự án AI_chatbot.
   LƯU Ý      : GIỮ NGUYÊN mã '010_chatbot_resolve_session' ghi trong dbo.AppSchemaMigrations (tên cũ
                của tệp này). CSDL đã chạy bản cũ nhận ra nhờ mã đó; đổi mã sẽ báo xung đột nhầm.
   ============================================================================= */
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
```

**"Ownership chaining" là gì.** Khi một thủ tục đọc bảng và cả hai cùng chủ sở hữu (`dbo`), SQL Server chỉ kiểm tra quyền `EXECUTE` trên thủ tục, không kiểm tra quyền `SELECT` trên bảng. Nhờ vậy server Chatbot hỏi được "token này của ai" mà không thể đọc cột hash mật khẩu. Đây cũng là nền tảng của cách phân quyền ở tệp `30_`.

Tệp thuộc module tùy chọn nên `99_run_all.sql` để sẵn dưới dạng chú thích. Phải chạy `40_table_app_schema_migrations.sql` trước.

### Dòng 29–46 — Tham số và chốt an toàn

```sql
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL của phần mềm. Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ ưu tiên tên do 99_run_all.sql đặt
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: sai CSDL -> báo lỗi và SET NOEXEC ON: các batch phía sau (sau GO) chỉ được
-- biên dịch, KHÔNG thực thi.
IF DB_NAME() <> @DatabaseName                -- ◄ sai CSDL thì báo lỗi
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                           -- ◄ các batch sau chỉ biên dịch, không thực thi
END
GO

```

Ý nghĩa từng dòng giống mục "Dòng 19–41" của tệp `21_` ở đầu tài liệu này.

### Dòng 47–72 — Kiểm tra điều kiện trước khi tạo

```sql
-- Kiểm tra điều kiện. Không đạt -> báo lỗi và SET NOEXEC ON để các batch sau KHÔNG chạy
-- (chỉ THROW thì SSMS vẫn chạy tiếp các batch sau GO).
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL -- ◄ OBJECT_ID trả mã của đối tượng, NULL nếu chưa có; N'U' là bảng người dùng
BEGIN
    RAISERROR(N'Chưa có dbo.AppSchemaMigrations: chạy 40_table_app_schema_migrations.sql trước.', 16, 1) WITH NOWAIT;
    SET NOEXEC ON;                           -- ◄ ngừng thực thi mọi batch sau, dòng 73 sẽ không tạo thủ tục
END
-- ◄ hai bảng mà thủ tục sẽ đọc
ELSE IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NULL OR OBJECT_ID(N'dbo.Users', N'U') IS NULL
BEGIN
    RAISERROR(N'Chưa có dbo.Users / dbo.AuthSessions: chạy các tệp 01 và 03 trước.', 16, 1) WITH NOWAIT;
    SET NOEXEC ON;
END
-- Chặn xung đột: tên đã có trong CSDL mà không do tệp này tạo
-- ◄ sổ ghi chưa có mã của tệp này, tức tệp chưa từng chạy xong
ELSE IF NOT EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'010_chatbot_resolve_session')
     -- ◄ ... nhưng thủ tục đã tồn tại
     AND (OBJECT_ID(N'dbo.usp_Chatbot_ResolveSession') IS NOT NULL
          -- ◄ ... hoặc vai trò đã tồn tại; "principal" là mọi đối tượng nhận quyền: user, role
          OR DATABASE_PRINCIPAL_ID(N'role_chatbot_auth') IS NOT NULL)
BEGIN
    -- ◄ đối tượng trùng tên do người khác tạo: dừng thay vì ghi đè
    RAISERROR(N'Xung đột: dbo.usp_Chatbot_ResolveSession hoặc role_chatbot_auth đã tồn tại, không do tệp này tạo.', 16, 1) WITH NOWAIT;
    SET NOEXEC ON;
END
GO
SET ANSI_NULLS ON;                           -- ◄ hai thiết lập được lưu kèm thủ tục
GO
SET QUOTED_IDENTIFIER ON;
GO

```

`AppSchemaMigrations` là sổ ghi những script đã chạy. Nhờ nó, lần chạy lại hợp lệ (đã có mã) được phân biệt với trường hợp đụng tên. Vì mã chỉ được ghi ở bước cuối (dòng 110), nếu lần chạy đầu đứt giữa chừng sau khi thủ tục đã tạo thì lần sau sẽ báo "Xung đột". Khi đó kiểm tra chắc thủ tục là của tệp này, xóa nó (và vai trò nếu có) rồi chạy lại.

### Dòng 73–102 — `usp_Chatbot_ResolveSession`: từ mã băm ra danh tính

```sql
CREATE OR ALTER PROCEDURE dbo.usp_Chatbot_ResolveSession
    @TokenHash BINARY(32)                    -- ◄ 32 byte SHA-256 của token; token gốc không gửi vào SQL
AS
BEGIN
    SET NOCOUNT ON;
    IF @TokenHash IS NULL                    -- ◄ thiếu tham số là lỗi của nơi gọi, dùng mã riêng
        THROW 52001, N'Thiếu mã băm token.', 1;

    -- Điều kiện GIỐNG HỆT database_service.get_user_by_session của app
    IF NOT EXISTS (                          -- ◄ có phiên nào hợp lệ không
        SELECT 1
        FROM dbo.AuthSessions AS s
        JOIN dbo.Users AS u ON u.UserId = s.UserId -- ◄ ghép phiên với chủ của nó
        WHERE s.TokenHash = @TokenHash       -- ◄ cột này có ràng buộc UNIQUE nên khớp tối đa một dòng
          AND s.RevokedAt IS NULL            -- ◄ chưa đăng xuất / chưa bị thu hồi
          AND s.ExpiresAt > SYSUTCDATETIME() -- ◄ chưa hết hạn; cả hai vế đều là giờ UTC
          AND u.IsActivate = 1               -- ◄ tài khoản chưa bị khóa
          AND s.AuthVersion = u.AuthVersion) -- ◄ chưa đổi mật khẩu/quyền kể từ khi tạo phiên
        -- ◄ gộp mọi lý do vào một mã, không cho biết token sai hay đã hết hạn
        THROW 52000, N'Phiên đăng nhập không hợp lệ hoặc đã hết hạn.', 1;

    -- ◄ TOP (1) lấy tối đa một dòng; chỉ trả năm cột cần thiết
    SELECT TOP (1) u.UserId, u.Email, u.UserName, u.Privilege, s.ExpiresAt
    FROM dbo.AuthSessions AS s
    JOIN dbo.Users AS u ON u.UserId = s.UserId
    WHERE s.TokenHash = @TokenHash           -- ◄ lặp lại đủ năm điều kiện ở trên
      AND s.RevokedAt IS NULL
      AND s.ExpiresAt > SYSUTCDATETIME()
      AND u.IsActivate = 1
      AND s.AuthVersion = u.AuthVersion;
END;
GO
```

**Tham số và kết quả.** Vào: `@TokenHash`. Ra: `UserId`, `Email`, `UserName`, `Privilege`, `ExpiresAt` (UTC). Không mở giao dịch, không lấy khóa.

**Mã lỗi.** `52000` → `SESSION_INVALID`, "Phiên đăng nhập không hợp lệ hoặc đã hết hạn."; `52001` → `TOKEN_HASH_REQUIRED`, "Thiếu mã phiên đăng nhập."

Điều kiện được đọc hai lần (dòng 82 và 93). Nếu phiên hết hạn hoặc bị thu hồi đúng giữa hai lần đó, thủ tục trả 0 dòng mà không báo `52000`. Nơi gọi nên coi 0 dòng là phiên không hợp lệ.

### Dòng 103–112 — Tạo vai trò, cấp quyền, ghi nhận đã chạy

```sql

-- Role chỉ có đúng một quyền: EXECUTE procedure trên. Login của chatbot được thêm vào role này
-- bằng scripts\sql\03_app_auth_login.sql (dự án AI_chatbot).
IF DATABASE_PRINCIPAL_ID(N'role_chatbot_auth') IS NULL -- ◄ chưa có vai trò thì mới tạo
    CREATE ROLE role_chatbot_auth AUTHORIZATION dbo; -- ◄ ROLE là nhóm quyền; AUTHORIZATION dbo đặt dbo làm chủ
-- ◄ GRANT cấp quyền; EXECUTE là quyền gọi, chỉ trên đúng thủ tục này
GRANT EXECUTE ON OBJECT::dbo.usp_Chatbot_ResolveSession TO role_chatbot_auth;
-- ◄ chưa ghi thì mới ghi, để chạy lại không trùng khóa chính
IF NOT EXISTS (SELECT 1 FROM dbo.AppSchemaMigrations WHERE MigrationId = N'010_chatbot_resolve_session')
    -- ◄ AppliedAt và AppliedBy tự điền bằng giá trị mặc định của bảng
    INSERT dbo.AppSchemaMigrations (MigrationId) VALUES (N'010_chatbot_resolve_session');
-- ◄ in thông báo ra tab Messages
PRINT N'Đã tạo/cập nhật dbo.usp_Chatbot_ResolveSession và role role_chatbot_auth.';
GO
```

`GRANT` lặp lại không gây lỗi. Vai trò lúc này chưa có thành viên; login của Chatbot được thêm bằng script ở dự án kia.

### Dòng 113–126 — Khối chạy thử và tắt chốt an toàn

```sql

/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection).
   Token mẫu không có thật nên kết quả đúng là lỗi 52000.
   ----------------------------------------------------------------------------
DECLARE @MauTokenHash BINARY(32) = HASHBYTES('SHA2_256', 'token-khong-co-that');

EXEC dbo.usp_Chatbot_ResolveSession @TokenHash=@MauTokenHash;
*/

-- Tắt chốt an toàn (nếu đã bật ở trên) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                              -- ◄ trả cửa sổ truy vấn về bình thường
GO
```

`HASHBYTES('SHA2_256', ...)` tính SHA-256 ngay trong SQL. Kết quả đúng của ví dụ là lỗi `52000` vì token mẫu không có thật.

**Tóm tắt luồng chạy**
- Phần mềm desktop gửi token cho server Chatbot.
- Server băm token bằng SHA-256 và gọi thủ tục.
- Thủ tục kiểm tra năm điều kiện rồi trả danh tính, hoặc phát `52000`.
- Server dùng `UserId` để chỉ hiện hội thoại của người đó.

**Lưu ý khi sửa tệp này**
- Năm điều kiện phải giống `get_user_by_session()` (dòng 1142–1147 của `database_service.py`). Sửa một bên mà quên bên kia thì người bị khóa ở app có thể vẫn dùng được Chatbot, hoặc ngược lại.
- Sửa điều kiện thì sửa cả hai chỗ trong thủ tục. Không đổi mã `010_chatbot_resolve_session`.

---

## `docs/database/30_create_login_and_user.sql`

**Vai trò.** Tạo tài khoản SQL Server mà phần mềm dùng để kết nối, rồi cấp quyền trong CSDL. Người quản trị chạy tay trong SSMS; phần mềm không gọi tệp này. Tên và mật khẩu đặt ở đây chính là thứ khai báo trong cấu hình kết nối của phần mềm.

**LOGIN và USER khác nhau thế nào**

| | LOGIN | USER |
|---|---|---|
| Cấp | Máy chủ SQL Server | Một CSDL cụ thể |
| Trả lời câu hỏi | "Bạn là ai, mật khẩu đúng không?" | "Trong CSDL này bạn được làm gì?" |
| Lưu ở | `sys.server_principals` | `sys.database_principals` của CSDL đó |
| Có mật khẩu | Có (login kiểu SQL) | Không; gắn với một LOGIN |
| Thiếu nó thì | Không vào được máy chủ | Vào được máy chủ nhưng không mở được CSDL |

Hình dung: LOGIN là thẻ qua cổng tòa nhà, USER là tên trong danh sách của từng phòng. SQL Server nối hai bên bằng một mã số ẩn gọi là SID, không phải bằng tên.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–32 | Các bước và lưu ý bảo mật |
| Tham số | 33–45 | Tên, mật khẩu, năm công tắc |
| Kiểm tra đầu vào | 47–58 | Chặn mật khẩu giữ chỗ, CSDL chưa có |
| Bước 1 | 60–72 | Tạo LOGIN |
| Bước 2–4 | 74–106 | Tạo USER, cấp quyền, in vai trò |
| Ví dụ tham khảo | 108–115 | Câu lệnh tương đương |

### Dòng 1–32 — Phần giới thiệu của tác giả

```sql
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
```

Chạy lại không gây hại nhưng cũng không sửa mọi thứ: LOGIN đã có thì mật khẩu giữ nguyên, và công tắc đặt về `0` không gỡ vai trò đã cấp. Muốn gỡ thì dùng tệp `31_` với `DROP_ROLE` hoặc `REVOKE`.

### Dòng 33–45 — Khối tham số

```sql
SET NOCOUNT ON;                              -- ◄ tắt thông báo số dòng

-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL sẽ tạo USER; tệp này KHÔNG đọc tên từ SESSION_CONTEXT, phải sửa tại đây
DECLARE @DatabaseName    sysname       = N'DucQuanApp';         -- CSDL mà phần mềm dùng
-- ◄ tên dùng khi kết nối tới máy chủ
DECLARE @LoginName       sysname       = N'ducquanapp_login';   -- Tên LOGIN cấp máy chủ
-- ◄ giá trị giữ chỗ; dòng 47 từ chối chạy nếu chưa đổi
DECLARE @Password        nvarchar(128) = N'DoiMatKhauNay!123';  -- Mật khẩu LOGIN - ĐỔI TRƯỚC KHI CHẠY
-- ◄ đặt trùng LOGIN cho dễ nhớ, không bắt buộc
DECLARE @UserName        sysname       = N'ducquanapp_login';   -- Tên USER trong CSDL (nên trùng LOGIN)
-- ◄ bit là kiểu 0/1
DECLARE @CheckPolicy     bit           = 1;   -- 1 = áp chính sách mật khẩu của Windows (độ dài/độ phức tạp)
-- ◄ SELECT trên mọi bảng, kể cả bảng tạo sau này
DECLARE @AddDataReader   bit           = 1;   -- 1 = thêm vào db_datareader (đọc mọi bảng)
-- ◄ INSERT, UPDATE, DELETE trên mọi bảng
DECLARE @AddDataWriter   bit           = 1;   -- 1 = thêm vào db_datawriter (ghi mọi bảng)
-- ◄ gọi được mọi thủ tục trong schema dbo, kể cả thủ tục thêm sau này
DECLARE @GrantExecute    bit           = 1;   -- 1 = GRANT EXECUTE ON SCHEMA::dbo (gọi mọi procedure dbo)
-- ◄ để 0; db_owner xóa được bảng và đổi được quyền
DECLARE @AddDbOwner      bit           = 0;   -- 1 = thêm vào db_owner (TOÀN QUYỀN - README cũ có bật)
-- =====================================================================================
```

Đổi xong mật khẩu và chạy xong thì trả lại chuỗi giữ chỗ, đừng lưu mật khẩu thật vào tệp.

### Dòng 46–59 — Kiểm tra đầu vào

```sql

-- ◄ còn mật khẩu giữ chỗ hoặc để trống
IF @Password = N'DoiMatKhauNay!123' OR NULLIF(@Password, N'') IS NULL
BEGIN
    RAISERROR(N'Hãy đổi @Password (đang là mật khẩu giữ chỗ) rồi chạy lại.', 16, 1);
    RETURN;                                  -- ◄ thoát batch; cả phần thực thi nằm trong một batch nên RETURN là đủ, không cần NOEXEC
END;
IF DB_ID(@DatabaseName) IS NULL              -- ◄ DB_ID trả NULL khi không có CSDL tên này
BEGIN
    RAISERROR(N'Không có CSDL [%s] - hãy chạy 00_create_database.sql trước.', 16, 1, @DatabaseName);
    RETURN;
END;

DECLARE @Sql nvarchar(max);                  -- ◄ chỗ chứa câu lệnh sẽ ghép; nvarchar(max) không giới hạn độ dài thông thường

```

### Dòng 60–73 — Bước 1: tạo LOGIN cấp máy chủ

```sql
-- Bước 1: LOGIN cấp máy chủ. Tên dùng QUOTENAME(...) -> [ten]; mật khẩu dùng
-- QUOTENAME(@Password, '''') -> 'matkhau' (nhân đôi dấu ' bên trong, chống SQL injection).
-- ◄ sys.server_principals liệt kê mọi login của máy chủ
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = @LoginName)
BEGIN
    SET @Sql = N'CREATE LOGIN ' + QUOTENAME(@LoginName) -- ◄ CREATE LOGIN không nhận biến nên phải ghép câu lệnh dạng chuỗi (SQL động); QUOTENAME bọc tên trong [ ]
             -- ◄ bọc mật khẩu trong dấu nháy đơn và nhân đôi dấu nháy bên trong, để mật khẩu không phá câu lệnh
             + N' WITH PASSWORD = ' + QUOTENAME(@Password, '''')
             -- ◄ CSDL được chọn sẵn sau khi đăng nhập
             + N', DEFAULT_DATABASE = ' + QUOTENAME(@DatabaseName)
             -- ◄ ON: áp quy định độ dài/độ phức tạp mật khẩu của Windows
             + N', CHECK_POLICY = ' + CASE WHEN @CheckPolicy = 1 THEN N'ON' ELSE N'OFF' END + N';';
    EXEC sys.sp_executesql @Sql;             -- ◄ sp_executesql chạy một chuỗi như câu lệnh SQL
    PRINT N'Đã tạo LOGIN [' + @LoginName + N'].'; -- ◄ in ra tab Messages
END
ELSE
    -- ◄ đã có thì không đụng tới, kể cả khi mật khẩu trong tệp khác
    PRINT N'LOGIN [' + @LoginName + N'] đã tồn tại - giữ nguyên (không đổi mật khẩu).';

```

Nếu mật khẩu quá yếu so với chính sách Windows, dòng 68 báo lỗi đỏ nhưng batch vẫn đi tiếp, nên dòng "Đã tạo LOGIN" vẫn được in. Hãy đọc hết tab Messages. Câu lệnh ghép ở dòng 65 đặt mật khẩu trong `'...'` không có tiền tố `N`, vì vậy nên chỉ dùng ký tự ASCII; chữ có dấu tiếng Việt có thể bị đổi mất dấu và phần mềm sẽ không đăng nhập được.

### Dòng 74–94 — Bước 2 và 3: tạo USER và ghép lệnh cấp quyền

```sql
-- Bước 2 + 3: chạy trong ngữ cảnh CSDL đích. "[CSDL].sys.sp_executesql" thực thi câu lệnh
-- như thể đang USE CSDL đó (USE không nhận biến nên dùng cách này).
-- ◄ gọi sp_executesql của CSDL đích thì câu lệnh chạy bên trong CSDL đó
DECLARE @ExecInDb nvarchar(400) = QUOTENAME(@DatabaseName) + N'.sys.sp_executesql';

SET @Sql = N'                                -- ◄ từ đây tới dòng 100 là MỘT chuỗi; '' bên trong chuỗi nghĩa là một dấu nháy
IF DATABASE_PRINCIPAL_ID(@UserName) IS NULL  -- ◄ trong CSDL đích đã có USER tên này chưa
BEGIN
    -- ◄ CREATE USER cũng không nhận biến nên ghép chuỗi lần nữa; FOR LOGIN gắn USER với LOGIN
    DECLARE @s nvarchar(max) = N''CREATE USER '' + QUOTENAME(@UserName) + N'' FOR LOGIN '' + QUOTENAME(@LoginName) + N'';'';
    EXEC (@s);                               -- ◄ EXEC (chuỗi) chạy câu vừa ghép
    PRINT N''Đã tạo USER ['' + @UserName + N''] trong CSDL ['' + DB_NAME() + N''].'';
END
ELSE
    -- ◄ chỉ so tên USER, không kiểm tra USER đó có gắn đúng LOGIN hay không
    PRINT N''USER ['' + @UserName + N''] đã tồn tại trong CSDL ['' + DB_NAME() + N''] - bỏ qua.'';

-- ◄ @r gom các lệnh cấp quyền được bật
DECLARE @u nvarchar(300) = QUOTENAME(@UserName), @r nvarchar(max) = N'''';
-- ◄ ADD MEMBER thêm USER vào vai trò có sẵn; += là nối thêm vào chuỗi
IF @AddDataReader = 1 SET @r += N''ALTER ROLE db_datareader ADD MEMBER '' + @u + N'';'';   -- quyền đọc dữ liệu
-- ◄ vai trò ghi dữ liệu
IF @AddDataWriter = 1 SET @r += N''ALTER ROLE db_datawriter ADD MEMBER '' + @u + N'';'';   -- quyền ghi dữ liệu
-- ◄ quyền gọi thủ tục, cấp trên cả schema dbo; db_datareader/db_datawriter không bao gồm quyền này
IF @GrantExecute  = 1 SET @r += N''GRANT EXECUTE ON SCHEMA::dbo TO '' + @u + N'';'';        -- gọi procedure
-- ◄ chỉ chạy khi đã chủ động bật @AddDbOwner
IF @AddDbOwner    = 1 SET @r += N''ALTER ROLE db_owner ADD MEMBER '' + @u + N'';'';        -- toàn quyền CSDL
IF @r <> N'''' EXEC (@r);                    -- ◄ có ít nhất một lệnh thì chạy tất cả

```

Các dấu `-- ◄` nằm trong chuỗi chỉ có ở tài liệu này; đừng chép chúng vào tệp thật.

**USER "mồ côi".** Khi khôi phục CSDL từ bản sao lưu của máy chủ khác, USER đi theo CSDL nhưng LOGIN thì không. Chạy tệp này sẽ tạo LOGIN mới có SID khác, còn USER cũ bị "bỏ qua" ở dòng 86, nên phần mềm vẫn không mở được CSDL. Nối lại bằng lệnh sau, chạy trong CSDL đó:

```sql
ALTER USER [ducquanapp_login] WITH LOGIN = [ducquanapp_login];
```

### Dòng 95–106 — Bước 4: in vai trò và chạy toàn bộ chuỗi

```sql
-- Bước 4: kiểm tra các vai trò của USER
-- ◄ mỗi dòng kết quả là một vai trò của USER
SELECT dp.name AS UserName, dp.type_desc AS UserType, dr.name AS RoleName
FROM sys.database_principals dp              -- ◄ mọi user và role trong CSDL
-- ◄ bảng nối: ai là thành viên của vai trò nào
JOIN sys.database_role_members drm ON dp.principal_id = drm.member_principal_id
-- ◄ ghép lần hai với cùng bảng để lấy tên vai trò
JOIN sys.database_principals dr ON drm.role_principal_id = dr.principal_id
WHERE dp.name = @UserName;';                 -- ◄ dấu ' cuối dòng kết thúc chuỗi mở từ dòng 78

EXEC @ExecInDb @Sql,                         -- ◄ chạy chuỗi trong CSDL đích
     -- ◄ khai báo tham số của câu lệnh động: tên và kiểu
     N'@UserName sysname, @LoginName sysname, @AddDataReader bit, @AddDataWriter bit, @GrantExecute bit, @AddDbOwner bit',
     -- ◄ truyền giá trị; bên trái là tham số bên trong chuỗi, bên phải là biến của tệp này
     @UserName = @UserName, @LoginName = @LoginName, @AddDataReader = @AddDataReader,
     @AddDataWriter = @AddDataWriter, @GrantExecute = @GrantExecute, @AddDbOwner = @AddDbOwner;
GO                                           -- ◄ kết thúc batch
```

Kết quả mong đợi với giá trị mặc định là hai dòng: `db_datareader` và `db_datawriter`. Quyền `EXECUTE` không phải vai trò nên không hiện ở đây; xem bằng truy vấn 3b của tệp `32_`.

**Phần mềm thật sự cần quyền gì**

Với việc đi qua thủ tục, chỉ `EXECUTE` là đủ. Lý do là ownership chaining: thủ tục và bảng cùng chủ `dbo`, nên SQL Server không hỏi thêm quyền trên bảng. Lợi ích là tài khoản SQL chỉ làm được những việc thủ tục cho phép, kèm mọi bước kiểm tra trong đó.

Nhưng mã hiện tại **chưa** đi hết qua thủ tục, nên chỉ cấp `EXECUTE` là chưa đủ. `src/services/database_service.py` còn truy vấn trực tiếp ba bảng:

| Bảng | Quyền cần | Hàm Python dùng trực tiếp (dòng) |
|---|---|---|
| `dbo.Users` | `SELECT`, `UPDATE` | `_lock_user()` (1001), `change_role_user()` (1039), `get_user_by_session()` (1128), `revoke_all_sessions_by_email()` (1184) |
| `dbo.AuthSessions` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `create_session_by_email()` (1094), `get_user_by_session()` (1128), `revoke_session()` (1171), `cleanup_expired_sessions()` (1263) |
| `dbo.UserOTP` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `update_otp_and_time_expired()` (1314–1318), `verify_and_consume_otp()` (1357, 1386) |

Nếu chỉ có `EXECUTE`, bước kiểm tra mật khẩu vẫn qua nhưng không tạo được phiên, không gửi được mã OTP và không đổi được quyền. Mặc định của tệp này (`db_datareader` + `db_datawriter` + `EXECUTE`) dễ dùng nhưng rộng hơn cần thiết. Khi triển khai thật, nên cấp đúng bốn dòng ở [HUONG_DAN_KHOA_BI_MAT.md, mục 4.1](../HUONG_DAN_KHOA_BI_MAT.md#41-chuẩn-bị-tài-khoản-sql-quyền-tối-thiểu-làm-một-lần-bằng-ssms) và đặt `@AddDataReader = 0`, `@AddDataWriter = 0`. Chỉ khi các truy vấn trên được chuyển thành thủ tục thì `EXECUTE` mới là đủ.

### Dòng 107–115 — Câu lệnh tương đương để tham khảo

```sql

/* Câu lệnh tương đương (tên cố định, chỉ để tham khảo - ĐỪNG dùng mật khẩu này):
CREATE LOGIN ducquanapp_login WITH PASSWORD = '<MAT_KHAU>'
USE DucQuanApp
CREATE USER ducquanapp_login FOR LOGIN ducquanapp_login
ALTER ROLE db_datareader ADD MEMBER ducquanapp_login  -- Cấp quyền đọc dữ liệu
ALTER ROLE db_datawriter ADD MEMBER ducquanapp_login  -- cấp quyền ghi dữ liệu
ALTER ROLE db_owner ADD MEMBER ducquanapp_login       -- Cấp quyền quản trị CSDL (toàn quyền)
*/
```

Khối này là chú thích, không chạy. Nó cho thấy phần SQL động ở trên thực chất ghép ra những câu nào. Dòng 114 thêm `db_owner` theo hướng dẫn cũ; đừng làm theo.

**Tóm tắt luồng chạy**
- Quản trị viên sửa tham số, nhấn F5 ở CSDL bất kỳ.
- Tệp từ chối nếu còn mật khẩu giữ chỗ hoặc không có CSDL.
- Tạo LOGIN nếu chưa có, rồi chuyển vào CSDL đích tạo USER nếu chưa có.
- Cấp các quyền đang bật và in danh sách vai trò.

**Lưu ý khi sửa tệp này**
- Trong chuỗi dòng 78–100, mỗi dấu nháy đơn phải viết thành hai. Thêm tham số mới thì sửa cả ba chỗ: trong chuỗi, khai báo dòng 103, giá trị dòng 104–105.
- Muốn đổi mật khẩu login đã có thì dùng `ALTER LOGIN ... WITH PASSWORD`, chạy lại tệp không có tác dụng đó.
- Nếu gộp tệp vào `99_run_all.sql`, vẫn phải sửa `@DatabaseName` ở dòng 36 cho trùng.

---

## `docs/database/31_permissions_grant_deny_revoke.sql`

**Vai trò.** Công cụ sinh một lệnh phân quyền từ tham số, in ra để xem trước rồi mới chạy. Dùng khi cần thu hẹp hoặc mở rộng quyền đã cấp ở `30_`. Chỉ người quản trị chạy tay; phần mềm không gọi.

| Lệnh | Ý nghĩa | Ví dụ |
|---|---|---|
| `GRANT` | Cho phép | Cho gọi một thủ tục |
| `DENY` | Cấm, thắng mọi `GRANT` kể cả quyền có qua vai trò | Cấm đọc một bảng dù đang ở `db_datareader` |
| `REVOKE` | Xóa `GRANT` hoặc `DENY` đã đặt trực tiếp, đưa về "chưa nói gì" | Bỏ một `DENY` đặt nhầm |
| `ALTER ROLE` | Thêm hoặc bớt thành viên của vai trò | Gỡ khỏi `db_datawriter` |

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–16 | Mục đích, cách chạy |
| Tham số | 17–30 | Ai, quyền gì, trên đối tượng nào |
| Ghép lệnh | 32–70 | Kiểm tra quyền, tạo câu lệnh |
| In và thực thi | 72–83 | Xem trước hoặc chạy thật |
| Ví dụ | 85–100 | Các câu lệnh mẫu |

### Dòng 1–16 — Phần giới thiệu của tác giả

```sql
/* =============================================================================
   Tệp        : 31_permissions_grant_deny_revoke.sql   (README cũ mục 2.7.1 - 2.7.4)
   Mục đích   : Công cụ phân quyền chi tiết cho một USER/ROLE trong CSDL:
                  GRANT  - cấp quyền trên một đối tượng (bảng, view, procedure, schema)
                  DENY   - từ chối quyền (ưu tiên cao hơn GRANT, kể cả GRANT qua vai trò)
                  REVOKE - thu hồi GRANT/DENY đã đặt trực tiếp (không đụng quyền có qua vai trò)
                  ADD_ROLE / DROP_ROLE - ALTER ROLE <vai trò> ADD/DROP MEMBER <user>
                Giải thích chi tiết: docs/database/README.md mục "Phân quyền".
   Khi nào chạy: khi cần giới hạn/mở rộng quyền ngoài 30_create_login_and_user.sql.
   Chạy lại được không: CÓ - GRANT/DENY/REVOKE/ADD MEMBER lặp lại cho cùng kết quả.
   Phụ thuộc  : 30_create_login_and_user.sql (USER phải tồn tại), đối tượng phải tồn tại.
   Cách chạy  : sửa khối THAM SỐ > F5. Mặc định @DryRun = 1: CHỈ IN câu lệnh, không thực thi.
                Kiểm tra câu in ra đúng ý rồi đổi @DryRun = 0 và chạy lại.
   An toàn    : tên đối tượng/user/vai trò được QUOTENAME; danh sách quyền chỉ nhận các từ
                khóa trong danh sách cho phép (tránh chèn lệnh SQL).
   ============================================================================= */
```

### Dòng 17–30 — Khối tham số và biến làm việc

```sql
SET NOCOUNT ON;

-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL chứa USER
DECLARE @DatabaseName  sysname       = N'DucQuanApp';     -- CSDL chứa USER và đối tượng
-- ◄ USER hoặc ROLE nhận quyền
DECLARE @PrincipalName sysname       = N'ducquanapp_login'; -- USER (hoặc ROLE) nhận quyền
-- ◄ việc cần làm, một trong năm từ
DECLARE @Action        nvarchar(20)  = N'GRANT';          -- GRANT | DENY | REVOKE | ADD_ROLE | DROP_ROLE
-- ◄ có thể liệt kê nhiều quyền, cách nhau dấu phẩy; bỏ qua khi thao tác vai trò
DECLARE @Permissions   nvarchar(200) = N'SELECT';         -- vd: N'SELECT' hoặc N'SELECT, INSERT, UPDATE' (GRANT/DENY/REVOKE)
-- ◄ một đối tượng, hoặc cả schema khi viết SCHEMA::dbo
DECLARE @ObjectName    nvarchar(300) = N'dbo.Users';      -- vd: N'dbo.Users', N'dbo.usp_User_Get' hoặc N'SCHEMA::dbo'
-- ◄ chỉ dùng cho ADD_ROLE và DROP_ROLE
DECLARE @RoleName      sysname       = N'db_datareader';  -- vai trò cho ADD_ROLE/DROP_ROLE
-- ◄ mặc định chỉ xem trước, tránh đổi quyền do lỡ tay nhấn F5
DECLARE @DryRun        bit           = 1;                 -- 1 = chỉ in câu lệnh; 0 = thực thi
-- =====================================================================================

SET @Action = UPPER(LTRIM(RTRIM(@Action)));  -- ◄ chấp nhận chữ thường và khoảng trắng thừa
-- ◄ câu lệnh cuối, đối tượng đích, danh sách quyền đã kiểm tra
DECLARE @Sql nvarchar(max), @Target nvarchar(400), @PermList nvarchar(400) = N'';
```

### Dòng 32–50 — Kiểm tra CSDL và danh sách quyền

```sql
IF DB_ID(@DatabaseName) IS NULL              -- ◄ CSDL không tồn tại thì dừng
BEGIN
    RAISERROR(N'Không có CSDL [%s].', 16, 1, @DatabaseName);
    RETURN;
END;

IF @Action IN (N'GRANT', N'DENY', N'REVOKE') -- ◄ ba lệnh cùng một khuôn câu
BEGIN
    -- Kiểm tra và chuẩn hóa từng quyền theo danh sách cho phép
    -- ◄ cộng dồn từng quyền vào biến, chèn dấu phẩy từ quyền thứ hai
    SELECT @PermList = @PermList + CASE WHEN @PermList = N'' THEN N'' ELSE N', ' END + p.Perm
    -- ◄ STRING_SPLIT tách chuỗi thành nhiều dòng, cột kết quả tên value
    FROM (SELECT UPPER(LTRIM(RTRIM(value))) AS Perm FROM STRING_SPLIT(@Permissions, N',')) AS p
    -- ◄ danh sách cho phép: từ lạ bị loại, nên không chèn được lệnh SQL khác vào đây
    WHERE p.Perm IN (N'SELECT', N'INSERT', N'UPDATE', N'DELETE', N'EXECUTE', N'REFERENCES',
                     N'ALTER', N'CONTROL', N'VIEW DEFINITION');
    IF @PermList = N''
       -- ◄ số quyền đưa vào phải bằng số quyền còn lại (đếm dấu phẩy rồi cộng 1); lệch là có quyền sai
       OR (SELECT COUNT(*) FROM STRING_SPLIT(@Permissions, N',')) <> (LEN(@PermList) - LEN(REPLACE(@PermList, N',', N'')) + 1)
    BEGIN
        RAISERROR(N'@Permissions có quyền không hợp lệ: %s', 16, 1, @Permissions);
        RETURN;
    END;
```

Tên đối tượng bọc được bằng `QUOTENAME`, nhưng từ khóa như `SELECT` thì không, nên phải so với danh sách. `STRING_SPLIT` cần CSDL có mức tương thích (compatibility level) từ 130, tức SQL Server 2016 trở lên. Các quyền hay dùng: `EXECUTE` cho thủ tục; `SELECT/INSERT/UPDATE/DELETE` cho bảng; `VIEW DEFINITION` xem mã định nghĩa. `ALTER` và `CONTROL` rất mạnh, đừng cấp cho tài khoản của phần mềm.

### Dòng 51–61 — Ghép câu GRANT / DENY / REVOKE

```sql

    -- Đối tượng: 'SCHEMA::dbo' hoặc 'schema.object' / 'object' (mặc định schema dbo)
    IF @ObjectName LIKE N'SCHEMA::%'         -- ◄ LIKE với % là "bắt đầu bằng"
        -- ◄ lấy phần tên sau SCHEMA:: (8 ký tự đầu) rồi bọc [ ]
        SET @Target = N'SCHEMA::' + QUOTENAME(SUBSTRING(@ObjectName, 9, 128));
    ELSE
        -- ◄ PARSENAME tách tên theo dấu chấm: phần 1 là đối tượng, phần 2 là schema; thiếu schema thì dùng dbo
        SET @Target = QUOTENAME(ISNULL(PARSENAME(@ObjectName, 2), N'dbo')) + N'.' + QUOTENAME(PARSENAME(@ObjectName, 1));

    -- ◄ ví dụ: GRANT SELECT ON [dbo].[Users]
    SET @Sql = @Action + N' ' + @PermList + N' ON ' + @Target
             -- ◄ REVOKE đi với FROM, hai lệnh kia đi với TO
             + CASE WHEN @Action = N'REVOKE' THEN N' FROM ' ELSE N' TO ' END
             + QUOTENAME(@PrincipalName) + N';'; -- ◄ tên người nhận, bọc [ ]
END
```

### Dòng 62–70 — Ghép câu ALTER ROLE, từ chối việc lạ

```sql
ELSE IF @Action IN (N'ADD_ROLE', N'DROP_ROLE') -- ◄ hai việc liên quan tới vai trò
    SET @Sql = N'ALTER ROLE ' + QUOTENAME(@RoleName)
             -- ◄ thêm hoặc gỡ thành viên
             + CASE WHEN @Action = N'ADD_ROLE' THEN N' ADD MEMBER ' ELSE N' DROP MEMBER ' END
             + QUOTENAME(@PrincipalName) + N';';
ELSE                                         -- ◄ @Action không thuộc năm từ cho phép
BEGIN
    RAISERROR(N'@Action phải là GRANT, DENY, REVOKE, ADD_ROLE hoặc DROP_ROLE.', 16, 1);
    RETURN;
END;
```

### Dòng 71–84 — In câu lệnh rồi thực thi nếu được phép

```sql

PRINT N'-- CSDL [' + @DatabaseName + N']: ' + @Sql; -- ◄ luôn in câu lệnh đầy đủ để kiểm tra
IF @DryRun = 1                               -- ◄ chế độ xem trước thì dừng ở đây
BEGIN
    PRINT N'(@DryRun = 1: chưa thực thi. Đổi @DryRun = 0 để chạy thật.)';
    RETURN;
END;

-- Thực thi trong ngữ cảnh CSDL đích (USE không nhận biến)
-- ◄ tên thủ tục hệ thống trong CSDL đích
DECLARE @ExecInDb nvarchar(400) = QUOTENAME(@DatabaseName) + N'.sys.sp_executesql';
EXEC @ExecInDb @Sql;                         -- ◄ chạy câu lệnh bên trong CSDL đó
PRINT N'Đã thực thi.';                       -- ◄ in cả khi dòng 81 vừa báo lỗi, xem chữ đỏ phía trên mới chắc
GO

```

Lỗi thường gặp ở dòng 81 là sai tên đối tượng hoặc USER chưa có. Lỗi đó không dừng batch, nên "Đã thực thi." không phải bằng chứng thành công; hãy kiểm tra bằng tệp `32_`.

### Dòng 85–100 — Ví dụ gốc

```sql
/* Ví dụ gốc trong README cũ (chạy trong CSDL DucQuanApp; tương ứng các giá trị THAM SỐ ở trên):

-- 2.7.1 GRANT
GRANT SELECT ON dbo.Users TO ducquanapp_login;                  -- Chỉ cấp quyền SELECT trên bảng Users
GRANT SELECT, INSERT, UPDATE ON dbo.Users TO ducquanapp_login;  -- Cấp SELECT, INSERT, UPDATE; không cấp DELETE

-- 2.7.2 DENY
DENY SELECT ON dbo.Users TO ducquanapp_login;                   -- Từ chối quyền SELECT trên bảng Users

-- 2.7.3 REVOKE
REVOKE SELECT ON dbo.Users TO ducquanapp_login;                 -- Thu hồi quyền SELECT (TO hoặc FROM đều hợp lệ)

-- 2.7.4 ALTER ROLE
ALTER ROLE db_datareader ADD MEMBER ducquanapp_login;
ALTER ROLE db_datareader DROP MEMBER ducquanapp_login;
*/
```

Cả khối là chú thích. Nên hiểu đúng ví dụ `DENY SELECT ON dbo.Users`: với phần mềm này, chạy nó sẽ làm hỏng việc tạo phiên và OTP, vì `_lock_user()` đọc thẳng bảng `Users`. Ngược lại, các thủ tục `usp_User_*` vẫn đọc được `Users` nhờ ownership chaining, nên `DENY` trên bảng không che được dữ liệu mà thủ tục trả ra. `DENY` cũng không có tác dụng với thành viên `sysadmin`.

**Tóm tắt luồng chạy**
- Sửa tham số, chạy với `@DryRun = 1`, đọc câu lệnh in ra.
- Đúng ý thì đổi `@DryRun = 0` và chạy lại.
- Xác nhận kết quả bằng `32_query_permissions.sql`.

**Lưu ý khi sửa tệp này**
- Thêm quyền vào danh sách dòng 43–44 thì chỉ thêm từ khóa thật của SQL Server; đây là hàng rào chống chèn lệnh.
- Mỗi lần chạy chỉ xử lý một đối tượng. Thu hẹp quyền theo mục 4.1 cần chạy nhiều lần, hoặc chạy thẳng bốn câu `GRANT` ở tài liệu đó.

---

## `docs/database/32_query_permissions.sql`

**Vai trò.** Năm câu `SELECT` cho biết ai có vai trò và quyền gì trong CSDL. Tệp chỉ đọc, chạy lúc nào cũng được; dùng sau `30_` hoặc `31_`. Phần mềm không gọi tệp này.

Dữ liệu lấy từ ba khung nhìn hệ thống: `sys.database_principals` (user và role), `sys.database_role_members` (ai thuộc vai trò nào), `sys.database_permissions` (các `GRANT`/`DENY`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Phần giới thiệu | 1–12 | Danh sách truy vấn |
| Tham số và chốt an toàn | 13–27 | USER, đối tượng cần xem |
| Truy vấn 1, 2 | 29–56 | Vai trò của một USER, của mọi USER |
| Truy vấn 3, 3b | 58–87 | Quyền trực tiếp của một USER |
| Truy vấn 4 | 89–103 | Mọi quyền trên một đối tượng |

### Dòng 1–12 — Phần giới thiệu của tác giả

```sql
/* =============================================================================
   Tệp        : 32_query_permissions.sql   (README cũ mục 2.7.5)
   Mục đích   : Xem quyền đã cấp (CHỈ ĐỌC, không thay đổi gì):
                  1. Các vai trò (ALTER ROLE) của một USER
                  2. Vai trò của mọi USER trong CSDL
                  3. Quyền GRANT/DENY trực tiếp của một USER trên từng đối tượng
                  4. Mọi quyền GRANT/DENY trên một đối tượng (vd bảng Users)
   Khi nào chạy: bất cứ lúc nào, để kiểm tra sau 30_/31_.
   Chạy lại được không: CÓ (chỉ SELECT).
   Phụ thuộc  : không (USER/đối tượng chưa có thì kết quả rỗng).
   Cách chạy  : chọn CSDL ở ô "Available Databases" > sửa khối THAM SỐ > F5.
   ============================================================================= */
```

### Dòng 13–28 — Tham số và chốt an toàn

```sql
SET NOCOUNT ON;

-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ phải trùng CSDL đang chọn trong SSMS
DECLARE @DatabaseName sysname = N'DucQuanApp';     -- CSDL cần xem quyền
-- ◄ USER cần kiểm tra
DECLARE @UserName     sysname = N'ducquanapp_login';   -- USER cần xem (truy vấn 1 và 3)
-- ◄ chỉ tên, không kèm dbo.
DECLARE @ObjectName   sysname = N'Users';          -- Tên bảng/đối tượng cần xem (truy vấn 4, không kèm schema)
-- =====================================================================================

-- Chốt an toàn: tệp chỉ có 1 batch nên dùng RETURN khi chọn sai CSDL.
IF DB_NAME() <> @DatabaseName                -- ◄ khác các tệp thủ tục: không đọc SESSION_CONTEXT
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    RETURN;                                  -- ◄ cả tệp là một batch nên RETURN dừng được mọi truy vấn phía sau
END;

```

### Dòng 29–42 — Truy vấn 1: vai trò của một USER

```sql
-- 1. Các vai trò (thêm bằng ALTER ROLE) mà USER đã tham gia
SELECT
    dp.name AS UserName,                     -- ◄ dp là USER
    dp.type_desc AS UserType,                -- ◄ loại: SQL_USER, WINDOWS_USER...
    dr.name AS RoleName                      -- ◄ dr là vai trò
FROM
    sys.database_principals dp
JOIN
    -- ◄ JOIN chỉ giữ dòng khớp cả hai bên: USER không có vai trò nào thì kết quả rỗng
    sys.database_role_members drm ON dp.principal_id = drm.member_principal_id
JOIN
    -- ◄ ghép lại cùng bảng để đổi mã vai trò thành tên
    sys.database_principals dr ON drm.role_principal_id = dr.principal_id
WHERE
    dp.name = @UserName;                     -- ◄ chỉ USER đã chọn

```

### Dòng 43–57 — Truy vấn 2: mọi USER và vai trò

```sql
-- 2. Tất cả USER và vai trò trong CSDL
SELECT
    dp.name AS UserName,
    dr.name AS RoleName
FROM
    sys.database_principals dp
LEFT JOIN                                    -- ◄ LEFT JOIN: USER chưa có vai trò vẫn hiện, RoleName là NULL
    sys.database_role_members drm ON dp.principal_id = drm.member_principal_id
LEFT JOIN
    sys.database_principals dr ON drm.role_principal_id = dr.principal_id
WHERE
    -- ◄ chỉ user kiểu SQL và user Windows cá nhân
    dp.type IN ('S', 'U')  -- 'S' cho SQL_USER và 'U' cho Windows User
ORDER BY
    dp.name, dr.name;                        -- ◄ xếp theo tên USER rồi tên vai trò

```

Điều kiện dòng 54 bỏ qua loại `'G'` (nhóm Windows). Nếu bạn cấp quyền cho một nhóm AD theo mục 4.2 của [HUONG_DAN_KHOA_BI_MAT.md](../HUONG_DAN_KHOA_BI_MAT.md), nhóm đó không xuất hiện ở đây; dùng truy vấn 1 với tên nhóm, hoặc thêm `'G'` vào danh sách.

### Dòng 58–74 — Truy vấn 3: quyền trực tiếp trên từng đối tượng

```sql
-- 3. Quyền (GRANT/DENY) đặt trực tiếp cho USER trên các đối tượng cụ thể (bảng, view, procedure)
--    Lưu ý: quyền cấp trên SCHEMA (vd GRANT EXECUTE ON SCHEMA::dbo) không nằm trong sys.objects
--    nên không hiện ở đây - xem truy vấn 3b.
SELECT
    dp.name AS UserName,
    ob.name AS ObjectName,
    perm.permission_name,                    -- ◄ ví dụ SELECT, EXECUTE
    perm.state_desc AS PermissionState       -- ◄ GRANT hoặc DENY
FROM
    sys.database_permissions perm
JOIN
    sys.objects ob ON perm.major_id = ob.object_id -- ◄ major_id là mã đối tượng được cấp quyền
JOIN
    -- ◄ grantee là bên nhận quyền
    sys.database_principals dp ON perm.grantee_principal_id = dp.principal_id
WHERE
    dp.name = @UserName;                     -- ◄ chỉ USER đã chọn

```

Quyền có được nhờ vai trò không hiện ở truy vấn này. Với cấu hình mặc định của `30_`, kết quả rỗng là bình thường.

### Dòng 75–88 — Truy vấn 3b: quyền ở mọi cấp

```sql
-- 3b. (Bổ sung) Mọi quyền của USER kể cả cấp CSDL / SCHEMA
SELECT
    dp.name AS UserName,
    perm.class_desc,                         -- ◄ cấp của quyền: DATABASE, SCHEMA, OBJECT_OR_COLUMN...
    CASE perm.class WHEN 0 THEN DB_NAME()    -- ◄ class 0 là quyền trên cả CSDL
                    -- ◄ class 1 là đối tượng: ghép thành schema.tên
                    WHEN 1 THEN OBJECT_SCHEMA_NAME(perm.major_id) + N'.' + OBJECT_NAME(perm.major_id)
                    -- ◄ class 3 là schema; loại khác cho Target là NULL
                    WHEN 3 THEN SCHEMA_NAME(perm.major_id) END AS Target,
    perm.permission_name,
    perm.state_desc AS PermissionState
FROM sys.database_permissions perm
JOIN sys.database_principals dp ON perm.grantee_principal_id = dp.principal_id
WHERE dp.name = @UserName
ORDER BY perm.class, Target, perm.permission_name; -- ◄ cấp rộng xếp trước

```

Đây là truy vấn nên xem đầu tiên. Với mặc định của `30_`, kết quả gồm `CONNECT` ở cấp CSDL (tự có khi tạo USER) và `EXECUTE` trên schema `dbo`.

### Dòng 89–103 — Truy vấn 4: mọi quyền trên một đối tượng

```sql
-- 4. Tất cả quyền trên một đối tượng (vd bảng Users)
SELECT
    dp.name AS UserName,                     -- ◄ ở đây có thể là USER hoặc ROLE
    ob.name AS ObjectName,
    perm.permission_name,
    perm.state_desc AS PermissionState
FROM
    sys.database_permissions perm
JOIN
    sys.objects ob ON perm.major_id = ob.object_id -- ◄ chỉ quyền đặt trên đối tượng, không gồm quyền cấp ở schema
JOIN
    sys.database_principals dp ON perm.grantee_principal_id = dp.principal_id
WHERE
    -- ◄ so theo tên, không xét schema: hai bảng cùng tên khác schema đều hiện
    ob.name = @ObjectName;  -- Tên bảng hoặc đối tượng bạn muốn kiểm tra
GO                                           -- ◄ kết thúc batch
```

Kết quả rỗng không có nghĩa là không ai đọc được bảng: thành viên `db_datareader`, `db_owner` và `sysadmin` vẫn đọc được mà không có dòng nào ở đây. Phải xem cùng truy vấn 2.

**Tóm tắt luồng chạy**
- Chọn đúng CSDL trong SSMS, sửa ba tham số, nhấn F5.
- SSMS hiện năm bảng kết quả theo thứ tự 1, 2, 3, 3b, 4.
- Đọc 1 và 3b để biết đầy đủ quyền đã cấp cho USER của phần mềm.

**Lưu ý khi sửa tệp này**
- Thêm chữ `GO` ở giữa sẽ làm mất các biến và làm `RETURN` của chốt an toàn không còn chặn được phần sau.
