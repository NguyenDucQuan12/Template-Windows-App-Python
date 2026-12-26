# Script SQL (2): thủ tục đọc tài khoản, đăng ký, đăng nhập bằng tài khoản ngoài, sửa hồ sơ

Năm script trong tài liệu này tạo năm thủ tục (stored procedure) làm việc với tài khoản: đọc một người, đọc danh sách, đăng ký bằng mật khẩu, đăng nhập bằng Google/Facebook và sửa hồ sơ. Thủ tục là một đoạn T-SQL có tên, lưu sẵn trong SQL Server; phía Python chỉ gửi lệnh `EXEC dbo.<tên> @tham_số=?` chứ không tự ghép câu `INSERT`/`UPDATE`. Hai thủ tục đầu chỉ đọc. Ba thủ tục sau ghi dữ liệu, nên có thêm giao dịch, khóa và khối bắt lỗi.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`docs/database/10_proc_user_get.sql`](../database/10_proc_user_get.sql) | 98 | `usp_User_Get`: chi tiết một tài khoản và các liên kết Google/Facebook của nó |
| [`docs/database/11_proc_user_list.sql`](../database/11_proc_user_list.sql) | 102 | `usp_User_List`: danh sách tài khoản có phân trang |
| [`docs/database/12_proc_user_register_local.sql`](../database/12_proc_user_register_local.sql) | 179 | `usp_User_RegisterLocal`: đăng ký bằng email và mật khẩu |
| [`docs/database/13_proc_user_login_external.sql`](../database/13_proc_user_login_external.sql) | 309 | `usp_User_LoginExternal`: đăng nhập hoặc tạo tài khoản bằng Google/Facebook |
| [`docs/database/14_proc_user_update_profile.sql`](../database/14_proc_user_update_profile.sql) | 147 | `usp_User_UpdateProfile`: sửa tên hiển thị và hồ sơ |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: trong khối mã, phần sau dấu `-- ◄` là lời giải thích của tài liệu, không có trong tệp nguồn. Chú thích `--` thường (kể cả loại mở đầu bằng `[Giải thích]`) là chú thích gốc.

**Các bảng được dùng.** Sơ đồ đầy đủ nằm ở [Hướng dẫn cơ sở dữ liệu](../HUONG_DAN_CO_SO_DU_LIEU.md), mục 2 và 3.

| Bảng | Nội dung | Điều cần nhớ khi đọc các thủ tục |
|---|---|---|
| `dbo.Users` | Tài khoản: email, hash mật khẩu, quyền, trạng thái | Khóa chính `UserId`; `Email` có ràng buộc duy nhất `UQ_Users_Email`; `IsActivate` mặc định 0; `AuthVersion` mặc định 1 |
| `dbo.UserProfiles` | Hồ sơ: họ tên, số điện thoại, ngày sinh, địa chỉ, ảnh | Mỗi tài khoản tối đa một dòng (khóa chính cũng là `UserId`); mọi cột hồ sơ đều có thể `NULL` |
| `dbo.UserExternalLogin` | Liên kết với Google/Facebook | Khóa chính là cặp `(Provider, ProviderUserId)`; một tài khoản có thể có nhiều dòng |

**Python gọi các thủ tục này thế nào.** Trong `src/services/database_service.py`, hàm `_call()` (dòng 527) tra từ điển `PROCEDURES` (dòng 40) để lấy tên thủ tục và thứ tự tham số, rồi chạy `EXEC` ở chế độ autocommit. Khi thủ tục phát lỗi `THROW 51xxx`, hàm `_failure()` (dòng 462) tách mã số khỏi lỗi ODBC và tra từ điển `ERRORS` (dòng 64) để có mã chữ và câu tiếng Việt cho giao diện. Vì vậy câu chữ trong `THROW` chủ yếu dành cho người chạy bằng SSMS; người dùng phần mềm thấy câu trong `ERRORS`.

---

## `docs/database/10_proc_user_get.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_Get`, lấy chi tiết một tài khoản theo `UserId` hoặc email. Phía Python gọi qua `get_user()` (`src/services/database_service.py` dòng 568, khóa `'get'` trong `PROCEDURES`). Hàm này lại được `get_username()` (dòng 676) dùng để biết một email đã có tài khoản hay chưa; `src/gui/login_gui.py` gọi `get_username()` ở các dòng 982, 1038 và 1078. Thủ tục chỉ đọc, không mở giao dịch và không lấy khóa ứng dụng.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối chú thích đầu tệp | 1–17 | Mục đích, phụ thuộc, mã lỗi, cách chạy |
| Mở đầu script | 18–41 | Xác định CSDL đích, chặn chạy nhầm CSDL |
| Tham số và bước tìm tài khoản | 43–68 | Đổi `UserId`/email thành đúng một `@Id` |
| Hai câu `SELECT` trả kết quả | 69–80 | Thông tin tài khoản, danh sách liên kết |
| Chạy thử, tắt chốt | 82–98 | Lệnh mẫu và `SET NOEXEC OFF` |

**Tham số, kết quả, mã lỗi**

| Loại | Tên | Ý nghĩa |
|---|---|---|
| Vào | `@UserId`, `@Email` | Cần ít nhất một; có cả hai thì `@UserId` thắng |
| Ra, bảng 1 | 19 cột, một dòng | Dữ liệu `Users` và `UserProfiles`, thêm `HasLocalPassword` |
| Ra, bảng 2 | 5 cột, 0 hoặc nhiều dòng | Các liên kết Google/Facebook |
| Lỗi 51100 | `NOT_FOUND` | "Không tìm thấy tài khoản." |
| Lỗi 51117 | `AMBIGUOUS_EMAIL` | "Email khớp nhiều tài khoản; cần kiểm tra dữ liệu." |

### Dòng 1–17 — Khối chú thích giới thiệu tệp

```sql
/* =============================================================================
   Tệp        : 10_proc_user_get.sql
   Đối tượng  : dbo.usp_User_Get (STORED PROCEDURE) - README cũ mục 2.6 mục 1
   Mục đích   : Lấy chi tiết MỘT người dùng theo UserId hoặc Email (UserId được ưu tiên).
   Trả về HAI result set: (1) thông tin Users + UserProfiles, (2) các liên kết Google/Facebook.
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles), 05 (UserExternalLogin).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51100: không tìm thấy tài khoản / thiếu UserId-Email / liên kết hỏng
     51117: email khớp nhiều tài khoản
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
   ============================================================================= */
```

Mọi thứ giữa `/*` và `*/` là chú thích, SQL Server bỏ qua. Ba điều cần rút ra:

- **Chạy khi nào.** Sau khi có các bảng 01, 02 và 05. SQL Server chỉ tra tên bảng lúc thủ tục chạy, nên tạo thủ tục trước bảng vẫn "thành công" nhưng gọi sẽ lỗi 208 (Python dịch thành "Thiếu bảng; kiểm tra script cài đặt.").
- **Chạy lại có an toàn không.** Có. Script chỉ thay phần định nghĩa thủ tục, không chạm dữ liệu.
- **Không đổi tên.** Tên thủ tục, tên tham số và mã lỗi là giao kèo với `database_service.py`; đổi một bên phải đổi bên kia.

"Result set" là một bảng kết quả. Một lần gọi thủ tục có thể trả nhiều bảng liên tiếp; `_read_sets()` ở phía Python (dòng 428) đọc lần lượt cho tới hết.

### Dòng 18–41 — Mở đầu: tên CSDL đích và chốt an toàn

```sql
-- ◄ Hai dòng đã tắt sẵn. USE đổi CSDL đang chọn của cửa sổ truy vấn; ở đây tắt vì USE không nhận tên từ biến.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;    -- ◄ không gửi thông báo "(n rows affected)" sau mỗi lệnh
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL đích. `sysname` là kiểu có sẵn của SQL Server dành cho tên đối tượng (tương đương nvarchar(128) NOT NULL).
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Đang chạy qua 99_run_all.sql? SESSION_CONTEXT là kho khóa–giá trị gắn với kết nối; chưa ai ghi khóa này thì ra NULL.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    -- ◄ Có giá trị thì dùng nó thay cho tên ghi cứng ở trên. Giá trị lưu kiểu sql_variant nên phải CONVERT về sysname.
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName    -- ◄ cửa sổ truy vấn đang đứng ở CSDL khác với CSDL đích
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();    -- ◄ nhớ tên CSDL hiện tại để đưa vào câu báo lỗi
    -- ◄ Báo lỗi mức 16 (lỗi do người dùng sửa được); hai chỗ %s lần lượt nhận hai biến; WITH NOWAIT đẩy ra màn hình ngay.
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ từ lệnh sau trở đi chỉ biên dịch, không chạy
END
GO    -- ◄ hết batch thứ nhất; các biến ở trên biến mất
SET ANSI_NULLS ON;    -- ◄ so sánh `= NULL` theo chuẩn: không bao giờ đúng
GO
SET QUOTED_IDENTIFIER ON;    -- ◄ dấu " bao tên đối tượng, không bao chuỗi
GO
```

**`GO` và batch.** `GO` không phải lệnh SQL. Đó là dấu để SSMS cắt tệp thành từng phần gọi là *batch* và gửi từng phần cho máy chủ. Có hai hệ quả ở đây: biến khai báo trong batch trước không còn trong batch sau, và `CREATE PROCEDURE` phải là lệnh đầu tiên của batch nên trước nó bắt buộc có `GO`.

**Vì sao dùng `SET NOEXEC ON`.** `RAISERROR` mức 16 chỉ báo lỗi; SSMS vẫn gửi tiếp các batch sau. Nếu không có gì chặn, thủ tục sẽ được tạo nhầm trong CSDL khác, ví dụ `master`. `SET NOEXEC ON` là thiết lập của cả kết nối nên còn hiệu lực qua `GO`: các batch sau được biên dịch nhưng không thực thi. Dòng cuối tệp tắt nó đi.

**`SESSION_CONTEXT`.** Tệp `99_run_all.sql` ghi tên CSDL vào khóa `TemplateApp.TargetDatabase` (dòng 42) rồi nạp lần lượt từng script trên cùng kết nối. Nhờ vậy khi cài hàng loạt chỉ phải sửa tên CSDL ở một nơi.

**Tiền tố `N'...'`** đánh dấu chuỗi Unicode. Thiếu chữ `N`, tiếng Việt có dấu có thể biến thành dấu `?`.

**`ANSI_NULLS` và `QUOTED_IDENTIFIER`.** SQL Server lưu giá trị của hai thiết lập này cùng thủ tục lúc tạo, và luôn dùng giá trị đã lưu khi chạy. Đặt rõ `ON` để thủ tục hoạt động như nhau dù được tạo từ công cụ nào.

### Dòng 43–68 — Tham số và bước xác định tài khoản

```sql
-- ◄ CREATE OR ALTER: chưa có thì tạo, có rồi thì thay định nghĩa và giữ nguyên quyền đã cấp. `dbo` là schema (ngăn chứa).
CREATE OR ALTER PROCEDURE dbo.usp_User_Get
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL    -- ◄ `=NULL` nghĩa là bên gọi được phép bỏ qua tham số
AS
BEGIN
    -- ◄ Đặt lại trong thủ tục: không để thông báo số dòng chen vào giữa các bảng kết quả mà pyodbc phải đọc.
    SET NOCOUNT ON;
    -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
    -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
    -- ◄ LTRIM/RTRIM cắt khoảng trắng hai đầu; NULLIF(x,'') đổi chuỗi rỗng thành NULL, tức là "không truyền".
    SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');
    SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');    -- ◄ email thêm bước đổi về chữ thường
    DECLARE @Id VARCHAR(16)=NULL;    -- ◄ UserId tìm được; còn NULL nghĩa là chưa tìm thấy
    DECLARE @EmailMatches BIGINT=0;    -- ◄ số tài khoản khớp email
    IF @UserId IS NOT NULL    -- ◄ nhánh ưu tiên: có UserId thì không nhìn tới email
    BEGIN
        -- ◄ Không có dòng khớp thì phép gán không diễn ra, @Id vẫn là NULL.
        SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
    END
    ELSE IF @Email IS NOT NULL    -- ◄ chỉ tìm theo email khi không có UserId
    BEGIN
        -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
        -- ◄ Hàm gộp luôn trả đúng một dòng: MIN lấy một ID, COUNT_BIG (đếm kiểu BIGINT) cho biết có bao nhiêu dòng khớp.
        SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
        FROM dbo.Users AS u
        -- ◄ Chuẩn hóa cả cột lẫn tham số. COLLATE chỉ định luật so sánh: CI = không phân biệt hoa/thường, AS = phân biệt dấu.
        WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
        IF @EmailMatches>1    -- ◄ nhiều tài khoản cùng khớp: từ chối thay vì đoán
            -- ◄ THROW phát lỗi rồi dừng thủ tục. Ba phần: mã lỗi (từ 50000 trở lên là mã tự đặt), câu báo lỗi, số trạng thái.
            THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
    END
    -- ID không tồn tại không được chuyển sang tìm một email khác.
    -- ◄ Tới đây chưa có ID: ID không tồn tại, email không có tài khoản, hoặc không truyền gì cả.
    IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
```

**Vì sao còn phòng email trùng khi cột `Email` đã duy nhất?** Ràng buộc `UQ_Users_Email` so giá trị thô. Hai giá trị khác nhau ở khoảng trắng đầu, ví dụ `' a@x.vn'` và `'a@x.vn'`, vẫn cùng tồn tại được nếu ai đó sửa bảng bằng tay. Sau khi chuẩn hóa chúng thành một, nên thủ tục phải kiểm tra.

**Vì sao ID sai không chuyển sang email?** Nếu bên gọi truyền ID sai kèm email của người khác, việc lặng lẽ chuyển sang email sẽ trả về nhầm người. Báo 51100 an toàn hơn. Phía Python cũng theo luật này: `_who()` (dòng 149) bỏ hẳn email khi đã có ID.

**Cái giá của việc chuẩn hóa cột.** Bọc cột trong `LOWER(LTRIM(RTRIM(...)))` khiến SQL Server không nhảy thẳng tới dòng cần tìm bằng chỉ mục của `Email`, mà phải duyệt mọi giá trị. Với vài nghìn tài khoản thì không đáng kể.

### Dòng 69–80 — Trả hai bảng kết quả

```sql
    -- ◄ Bảng kết quả thứ nhất: `u.` là cột của Users, `p.` là cột của UserProfiles.
    SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
           p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
           -- ◄ Hai bảng đều có CreatedAt/UpdatedAt nên cột của hồ sơ được đặt tên khác bằng AS.
           u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
           p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,    -- ◄ AuthVersion: số phiên bản thông tin xác thực
           -- ◄ Chỉ cho biết CÓ mật khẩu nội bộ hay không (BIT 0/1); không bao giờ trả hash ra ngoài.
           CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
    FROM dbo.Users AS u
    -- ◄ LEFT JOIN: tài khoản chưa có hồ sơ vẫn ra một dòng, các cột p.* là NULL.
    LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
    WHERE u.UserId=@Id;
    -- ◄ Bảng kết quả thứ hai: mỗi liên kết Google/Facebook một dòng; chưa liên kết thì bảng rỗng.
    SELECT Provider,ProviderUserId,ProviderEmail,CreatedAt,UpdatedAt
    -- ◄ ORDER BY giữ thứ tự ổn định giữa các lần gọi.
    FROM dbo.UserExternalLogin WHERE UserId=@Id ORDER BY Provider,ProviderUserId;
END;
GO    -- ◄ kết thúc batch tạo thủ tục
```

`get_user()` lấy dòng đầu của bảng thứ nhất làm `result['user']` và toàn bộ bảng thứ hai làm `result['external_logins']`. Các cột thời gian là `DATETIME2` không kèm múi giờ và chứa giờ UTC; muốn hiển thị phải đổi sang giờ địa phương.

### Dòng 82–98 — Lệnh chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauEmail  NVARCHAR(320) = N' QUAN@EXAMPLE.COM ';  -- email mẫu (có khoảng trắng/chữ hoa: procedure tự chuẩn hóa)
DECLARE @MauUserId VARCHAR(16)   = '0123456789ABCDEF';     -- UserId mẫu (16 ký tự HEX)
DECLARE @EmailKhac NVARCHAR(320) = N'khac@example.com';     -- email khác để thử quy tắc "ID ưu tiên"

EXEC dbo.usp_User_Get @Email=@MauEmail;
EXEC dbo.usp_User_Get @UserId=@MauUserId;
-- Có cả hai thì dùng ID; ID không có thì không chuyển sang email khác.
EXEC dbo.usp_User_Get @UserId=@MauUserId,@Email=@EmailKhac;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
-- ◄ Bỏ chế độ "chỉ biên dịch". Lệnh này vẫn có tác dụng khi NOEXEC đang bật, nên chạy sai CSDL xong cửa sổ vẫn dùng lại được.
SET NOEXEC OFF;
GO
```

Phần chạy thử nằm trong chú thích nên nhấn F5 cho cả tệp không gọi thủ tục. Muốn thử thì bôi đen từ `DECLARE @MauEmail` tới lệnh `EXEC` cuối rồi nhấn F5: SSMS chỉ gửi phần được bôi đen. `EXEC` là lệnh gọi thủ tục, truyền tham số theo tên nên không cần đúng thứ tự.

**Tóm tắt luồng chạy**
- Giao diện gọi `get_username(email)` hoặc `get_user(...)`; Python chuẩn hóa email và ID trước.
- `_call('get', ...)` gửi `EXEC dbo.usp_User_Get @UserId=?, @Email=?`.
- Thủ tục đổi `UserId` hoặc email thành `@Id`; không được thì phát 51100 hoặc 51117.
- Thủ tục trả hai bảng: thông tin tài khoản, rồi danh sách liên kết.

**Lưu ý khi sửa tệp này**
- Giữ thứ tự hai câu `SELECT`: Python lấy bảng theo vị trí (`result_sets[1]` là liên kết).
- `@UserId` là `VARCHAR(16)`: giá trị dài hơn truyền từ SSMS bị cắt còn 16 ký tự mà không báo lỗi. Phía Python đã chặn ở `_user_id()` (dòng 136).
- Đừng thêm `PasswordHash` hay `PasswordSalt` vào kết quả. Đăng nhập nội bộ có thủ tục riêng là `usp_User_GetLocalCredentials`.

---

## `docs/database/11_proc_user_list.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_List`, trả danh sách tài khoản theo từng trang. Phía Python gọi qua `list_users_page()` (`src/services/database_service.py` dòng 584, khóa `'list'`). Hàm `get_information_all_user()` (dòng 648) gọi lặp hàm đó với 200 dòng mỗi trang để lấy tất cả; kết quả dùng ở trang chủ quản trị (`src/gui/home_window.py` dòng 797), cửa sổ trò chuyện (`src/gui/chat_window.py` dòng 556) và tác vụ thống kê (`src/schedule_work/builtin_tasks.py` dòng 160). Thủ tục chỉ đọc, không mở giao dịch, không lấy khóa ứng dụng.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối chú thích đầu tệp | 1–18 | Mục đích, phụ thuộc, mã lỗi, cách chạy |
| Mở đầu script | 19–42 | Xác định CSDL đích, chặn chạy nhầm CSDL |
| Tham số và kiểm tra phân trang | 44–51 | Từ chối số trang, cỡ trang ngoài giới hạn |
| Xác định bộ lọc và đếm | 52–73 | Tìm `@Id`, trả `TotalRows` |
| Dữ liệu của trang | 74–86 | Câu `SELECT` có `OFFSET ... FETCH` |
| Chạy thử, tắt chốt | 88–102 | Lệnh mẫu và `SET NOEXEC OFF` |

**Tham số, kết quả, mã lỗi**

| Loại | Tên | Ý nghĩa |
|---|---|---|
| Vào | `@UserId`, `@Email` | Không truyền cả hai: lấy tất cả; có ID: chỉ lọc theo ID |
| Vào | `@PageNumber`, `@PageSize` | Mặc định trang 1, 20 dòng; tối đa 200 dòng mỗi trang |
| Ra, bảng 1 | `TotalRows` | Tổng số dòng trước khi chia trang |
| Ra, bảng 2 | 19 cột | Các tài khoản của trang, cùng bộ cột với bảng 1 của `usp_User_Get` |
| Lỗi 51101 | `INVALID_PAGE` | "Thông tin phân trang không hợp lệ." |
| Lỗi 51117 | `AMBIGUOUS_EMAIL` | "Email khớp nhiều tài khoản; cần kiểm tra dữ liệu." |

### Dòng 1–18 — Khối chú thích giới thiệu tệp

```sql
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
```

Chạy sau khi có bảng 01 và 02; chạy lại bao nhiêu lần cũng được vì chỉ thay định nghĩa thủ tục. Khác với `usp_User_Get`, danh sách mã lỗi không có 51100: tìm không thấy ai ở đây là kết quả rỗng hợp lệ, không phải lỗi.

### Dòng 19–42 — Mở đầu: tên CSDL đích và chốt an toàn

```sql
-- ◄ Phần mở đầu giống hệt tệp `10_proc_user_get.sql`; xem giải thích đầy đủ ở mục đó trong tài liệu này.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Chạy qua 99_run_all.sql thì lấy tên CSDL từ SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
-- ◄ Chốt an toàn: đang đứng sai CSDL thì báo lỗi và tắt thực thi phần còn lại.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ các batch sau chỉ được biên dịch
END
GO
-- ◄ Hai thiết lập này được lưu kèm procedure lúc tạo.
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO
```

### Dòng 44–51 — Tham số và kiểm tra số trang

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_List
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL,    -- ◄ bộ lọc, đều có thể bỏ qua
    @PageNumber INT=1, @PageSize INT=20    -- ◄ trang tính từ 1, không phải từ 0
AS
BEGIN
    SET NOCOUNT ON;
    -- ◄ Phải xét riêng NULL: so sánh NULL<1 cho kết quả "không xác định", IF coi như sai và sẽ bỏ lọt.
    IF @PageNumber IS NULL OR @PageNumber<1 OR @PageSize IS NULL OR @PageSize<1 OR @PageSize>200
        -- ◄ THROW dừng thủ tục ngay, trước khi đọc bảng nào.
        THROW 51101,N'Trang phải >=1; số dòng mỗi trang từ 1 đến 200.',1;
```

Mức trần 200 ngăn một lời gọi kéo cả bảng về máy trạm. `list_users_page()` cũng kiểm tra cùng giới hạn bằng `_positive()` trước khi gửi; phần kiểm tra trong SQL dành cho người gọi trực tiếp bằng SSMS hoặc phần mềm khác.

### Dòng 52–73 — Xác định bộ lọc và đếm tổng số dòng

```sql
    -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
    -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
    SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');    -- ◄ cắt khoảng trắng; rỗng coi như không truyền
    SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');    -- ◄ email thêm bước đổi về chữ thường
    DECLARE @Id VARCHAR(16)=NULL;    -- ◄ UserId sẽ dùng để lọc
    DECLARE @EmailMatches BIGINT=0;    -- ◄ số tài khoản khớp email
    IF @UserId IS NOT NULL
    BEGIN
        -- ◄ Không thấy thì @Id giữ NULL, danh sách sẽ rỗng.
        SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;
    END
    ELSE IF @Email IS NOT NULL
    BEGIN
        -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
        -- ◄ MIN và COUNT_BIG trong cùng một câu: vừa lấy ID vừa biết có trùng không.
        SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)
        FROM dbo.Users AS u
        -- ◄ So sánh sau khi chuẩn hóa cả hai vế; COLLATE ...CI_AS: không phân biệt hoa/thường, có phân biệt dấu.
        WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
        IF @EmailMatches>1
            -- ◄ Email khớp hơn một tài khoản: dừng, không chọn bừa.
            THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
    END
    -- ID không tồn tại không được chuyển sang tìm một email khác.
    -- ◄ Cờ "lấy tất cả": bằng 1 chỉ khi không truyền cả ID lẫn email.
    DECLARE @All BIT=CASE WHEN @UserId IS NULL AND @Email IS NULL THEN 1 ELSE 0 END;
    -- ◄ Bảng kết quả 1. @All=1 thì mọi dòng qua lọc; ngược lại chỉ dòng có đúng @Id (tối đa một).
    SELECT COUNT_BIG(*) AS TotalRows FROM dbo.Users WHERE @All=1 OR UserId=@Id;
```

Cờ `@All` tính từ tham số chứ không từ `@Id`. Đây là chi tiết quan trọng: nếu viết "`@Id` là NULL thì lấy tất cả", một email không tồn tại sẽ trả về toàn bộ danh sách. Với cách hiện tại, `UserId=@Id` khi `@Id` là NULL không khớp dòng nào, nên `TotalRows` bằng 0.

### Dòng 74–86 — Lấy dữ liệu của một trang

```sql
    -- ◄ Bảng kết quả 2: cùng 19 cột với bảng đầu của usp_User_Get.
    SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
           p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
           u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
           p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
           -- ◄ Đổi hash thành cờ có/không để không lộ hash.
           CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
    FROM dbo.Users AS u
    LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId    -- ◄ giữ cả tài khoản chưa có hồ sơ
    WHERE @All=1 OR u.UserId=@Id    -- ◄ cùng điều kiện với câu đếm ở trên
    -- ◄ Mới tạo đứng trước; thêm UserId để các dòng trùng thời gian vẫn có thứ tự cố định.
    ORDER BY u.CreatedAt DESC,u.UserId
    -- [Giải thích] Đổi sang BIGINT trước khi nhân để tránh tràn số INT khi số trang rất lớn.
    -- ◄ OFFSET bỏ qua các trang trước, FETCH NEXT lấy đúng một trang. Ví dụ trang 3, cỡ 20: bỏ 40 dòng, lấy dòng 41–60.
    OFFSET (CONVERT(BIGINT,@PageNumber)-1)*@PageSize ROWS FETCH NEXT @PageSize ROWS ONLY;
END;
GO
```

`OFFSET ... FETCH` chỉ dùng được khi có `ORDER BY`. Thứ tự phải cố định hoàn toàn, nếu không một tài khoản có thể xuất hiện ở hai trang. Trang vượt quá số dòng hiện có trả về bảng rỗng, không báo lỗi.

**Các trang không cùng một thời điểm.** Mỗi trang là một lần gọi riêng. Nếu có tài khoản mới được tạo giữa hai lần gọi, mọi dòng dịch xuống một nấc và dòng cuối của trang trước lặp lại ở đầu trang sau. Nếu có tài khoản bị xóa thì ngược lại, một dòng bị bỏ sót. `get_information_all_user()` chỉ gặp tình huống này khi có từ 200 tài khoản trở lên.

### Dòng 88–102 — Lệnh chạy thử và tắt chốt an toàn

```sql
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
SET NOEXEC OFF;    -- ◄ tắt chế độ "chỉ biên dịch"
GO
```

**Tóm tắt luồng chạy**
- Trang quản trị gọi `get_information_all_user()`, hàm này gọi `list_users_page(1, 200)`, rồi trang 2, 3... tới khi một trang có dưới 200 dòng.
- Thủ tục kiểm tra số trang, xác định bộ lọc, trả `TotalRows`, rồi trả các dòng của trang.
- Python đưa `TotalRows` vào `result['total_rows']` và các dòng vào `result['users']`.

**Lưu ý khi sửa tệp này**
- Điều kiện `WHERE` của câu đếm và câu lấy dữ liệu phải giống nhau, nếu không tổng số dòng sẽ sai.
- Nâng mức trần 200 thì phải sửa cả `list_users_page()`, `list_users()` và số 200 trong `get_information_all_user()`.
- `get_information_all_user()` đọc cột theo tên (`UserId`, `UserName`, `Email`, `IsActivate`, `ActivatedAt`, `Privilege`, `AuthVersion`); bỏ hoặc đổi tên cột nào trong số này sẽ gây `KeyError`.

---

## `docs/database/12_proc_user_register_local.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_RegisterLocal`, thêm một tài khoản dùng mật khẩu cùng hồ sơ của nó. Phía Python gọi qua `create_new_user()` (`src/services/database_service.py` dòng 704, khóa `'register'`); hàm này băm mật khẩu trước, SQL Server không bao giờ nhận mật khẩu gốc. Hai nơi dùng: màn hình đăng ký (`src/gui/login_gui.py` dòng 1085) và hộp thoại "Tạo tài khoản" của quản trị viên (`src/gui/home_window.py` dòng 1009).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối chú thích đầu tệp | 1–22 | Mục đích, phụ thuộc, mã lỗi, cách chạy |
| Mở đầu script | 23–46 | Xác định CSDL đích, chặn chạy nhầm CSDL |
| Ghi chú nghiệp vụ | 48–55 | Quy tắc của luồng đăng ký |
| Tham số, bảng tạm `@Result` | 56–82 | Đầu vào và chỗ chứa kết quả |
| Mở giao dịch, khóa, kiểm tra email | 84–105 | Xếp hàng rồi kiểm tra trùng |
| Kiểm tra tên, mật khẩu, ngày sinh | 107–116 | Chuẩn hóa và từ chối dữ liệu thiếu |
| Sinh ID và ghi hai bảng | 118–137 | `Users` và `UserProfiles` |
| Lấy kết quả, kết thúc giao dịch | 139–158 | `COMMIT`, khối `CATCH`, trả kết quả |
| Chạy thử, tắt chốt | 160–179 | Lệnh mẫu và `SET NOEXEC OFF` |

**Tham số, kết quả, mã lỗi**

| Loại | Tên | Ý nghĩa |
|---|---|---|
| Vào, bắt buộc | `@Email`, `@UserName`, `@PasswordHash`, `@FullName` | Python dùng tên hiển thị làm họ tên nếu không có họ tên riêng |
| Vào, tùy chọn | `@PasswordSalt`, `@PhoneNumber`, `@DateOfBirth`, `@Address`, `@AvatarUrl` | Bỏ qua thì ghi `NULL` |
| Ra | 19 cột, một dòng | Tài khoản vừa tạo, cùng bộ cột với `usp_User_Get` |

| Mã | Khi nào phát ra | Câu Python hiển thị (`ERRORS`) |
|---|---|---|
| 51102 | Bên gọi đang mở sẵn giao dịch | "Cấu hình transaction chưa phù hợp." |
| 51103 | Chờ khóa quá 10 giây, bị hủy hoặc bị chọn làm nạn nhân deadlock | "Hệ thống đang bận; vui lòng thử lại." |
| 51105 | Email rỗng hoặc sai dạng | "Email không hợp lệ." |
| 51106 | Email đã có tài khoản | "Email đã có tài khoản." |
| 51107 | Thiếu tên hiển thị, họ tên hoặc hash | "Thiếu thông tin đăng ký bắt buộc." |
| 51108 | Ngày sinh sau ngày hiện tại theo UTC | "Ngày sinh không được ở tương lai." |

### Dòng 1–22 — Khối chú thích giới thiệu tệp

```sql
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
```

Chạy sau khi có bảng 01 và 02; chạy lại an toàn, không ảnh hưởng tài khoản đã có. "Autocommit" (nhắc ở mã 51102) là chế độ mỗi lệnh tự hoàn tất, không cần gọi `commit()`. `_call()` của Python dùng chế độ này để thủ tục tự quản lý giao dịch của mình.

### Dòng 23–46 — Mở đầu: tên CSDL đích và chốt an toàn

```sql
-- ◄ Phần mở đầu giống hệt tệp `10_proc_user_get.sql`; xem giải thích đầy đủ ở mục đó trong tài liệu này.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Chạy qua 99_run_all.sql thì lấy tên CSDL từ SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
-- ◄ Chốt an toàn: đang đứng sai CSDL thì báo lỗi và tắt thực thi phần còn lại.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ các batch sau chỉ được biên dịch
END
GO
-- ◄ Hai thiết lập này được lưu kèm procedure lúc tạo.
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO
```

### Dòng 48–55 — Ghi chú nghiệp vụ của tác giả

```sql
/* Tạo tài khoản nội bộ và hồ sơ.
   Thu thập dữ liệu nghiệp vụ; UserId/thời gian/quyền/trạng thái do hệ thống đặt.
   Không cho người đăng ký tự chọn quyền Admin hay trạng thái kích hoạt.
   Tài khoản ban đầu IsActivate=0; gọi Activate sau bước xác minh/phê duyệt.
   FullName bắt buộc ở luồng này; SĐT/ngày sinh/địa chỉ/ảnh có thể bổ sung sau.
   Ghi nhiều bảng trong cùng transaction: hoặc hoàn thành hết, hoặc rollback hết.
   Application lock ngăn hai procedure ghi trong bộ này tranh chấp tạo/liên kết.
*/
```

*Giao dịch* (transaction) là một nhóm lệnh được coi như một việc: hoặc tất cả có hiệu lực (`COMMIT`), hoặc không lệnh nào có hiệu lực (`ROLLBACK`). Nhờ vậy không bao giờ có tài khoản mới mà thiếu hồ sơ do mất điện hoặc lỗi giữa chừng.

Thủ tục cố ý không có tham số quyền hay trạng thái. Dù ai gọi, tài khoản mới luôn là `User` và chưa kích hoạt. Quản trị viên chọn quyền khác thì `home_window.py` gọi thêm hàm kích hoạt và hàm đổi quyền sau khi tạo xong.

### Dòng 56–82 — Tham số, thiết lập và bảng tạm `@Result`

```sql
-- ◄ Dấu [ ] bao tên đối tượng, ở đây không bắt buộc. CREATE OR ALTER: chưa có thì tạo, có rồi thì thay.
CREATE OR ALTER PROCEDURE [dbo].[usp_User_RegisterLocal]

	-- Các trường thông tin ghi vào CSDL
    @Email NVARCHAR(320),    -- ◄ không có giá trị mặc định nên bắt buộc truyền
	@UserName NVARCHAR(200),
	@PasswordHash NVARCHAR(500),    -- ◄ chuỗi băm do Python tính, không phải mật khẩu
	@PasswordSalt NVARCHAR(500)=NULL,    -- ◄ muối (salt) dùng khi băm; tùy chọn
    @FullName NVARCHAR(200),
	@PhoneNumber NVARCHAR(30)=NULL,
    @DateOfBirth DATE=NULL,
	@Address NVARCHAR(500)=NULL,
    @AvatarUrl NVARCHAR(2048)=NULL
AS
BEGIN
    SET NOCOUNT ON;    -- ◄ không gửi thông báo số dòng bị ảnh hưởng
    -- ◄ Lỗi khi chạy sẽ hủy cả giao dịch, không để lại trạng thái làm dở.
    SET XACT_ABORT ON;
    -- ◄ @@TRANCOUNT là số giao dịch đang mở trên kết nối. Khác 0 tức là bên gọi đã mở trước: từ chối.
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;

	-- Tạo bảng Result chứa kết quả sau cùng
    -- ◄ Biến kiểu bảng: sống trong lần gọi này. 19 cột trùng thứ tự với câu SELECT đổ vào ở dưới.
    DECLARE @Result TABLE (
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
```

**Vì sao từ chối giao dịch bao ngoài?** Nếu bên gọi đã mở giao dịch, lệnh `COMMIT` trong thủ tục chỉ giảm bộ đếm chứ chưa ghi hẳn, còn `ROLLBACK` thì hủy luôn cả phần việc của bên gọi. Khóa ứng dụng lấy ở dưới cũng bị giữ tới khi bên gọi kết thúc. Báo lỗi ngay giúp phát hiện sớm. Lưu ý `XACT_ABORT` đã bật trước dòng 72, nên khi lỗi này xảy ra giao dịch của bên gọi cũng bị hủy theo (nếu bên gọi tự bắt lỗi thì giao dịch đó chỉ còn cách `ROLLBACK`).

**Vì sao cần `@Result`?** Kết quả được chụp lại trong giao dịch nhưng chỉ gửi về sau khi `COMMIT` thành công. Bên gọi không bao giờ thấy "đã tạo tài khoản" rồi mới nhận lỗi.

### Dòng 84–105 — Mở giao dịch, lấy khóa, kiểm tra email

```sql
    BEGIN TRY    -- ◄ mọi lỗi từ đây nhảy xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ từ đây tới COMMIT là một khối

		-- Tạo khóa và lấy khóa để tiến hành
        DECLARE @LockResult INT;    -- ◄ mã trả về của sp_getapplock
        -- [Giải thích] sp_getapplock: khóa "ảo" theo tên, sở hữu bởi transaction, tự nhả khi COMMIT/ROLLBACK.
        -- Mọi procedure ghi dùng chung tên 'UserManagement.Write' nên các thao tác ghi tài khoản chạy tuần tự.
        -- Giá trị trả về < 0 = hết thời gian chờ (10 giây) / bị hủy / deadlock.
        -- ◄ Xin khóa có tên chung; cú pháp `EXEC @biến = thủ_tục` lấy mã trả về của thủ tục.
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ Exclusive: mỗi lúc một phiên giữ. Transaction: tự nhả khi giao dịch kết thúc. Chờ tối đa 10000 mili giây.
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        -- ◄ 0 hoặc 1 là đã có khóa; số âm là không lấy được.
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;

		-- Lấy thời gian hiện tại
        -- ◄ Giờ UTC chính xác tới 100 nano giây. Lấy một lần để mọi cột thời gian của lần đăng ký này bằng nhau.
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();
		-- Xác thực lại địa chỉ email
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');    -- ◄ chuẩn hóa: cắt khoảng trắng, chữ thường
        -- ◄ Trong LIKE, `%` là chuỗi bất kỳ, `_` là đúng một ký tự. Mẫu đòi: có chữ, @, có chữ, dấu chấm, có chữ.
        IF @Email IS NULL OR @Email NOT LIKE N'%_@_%._%'
            THROW 51105,N'Email không hợp lệ.',1;

		-- Kiểm tra xem địa chỉ email này đã đăng ký chưa
        -- ◄ EXISTS dừng ở dòng khớp đầu tiên; SELECT 1 vì chỉ cần biết có hay không.
        IF EXISTS(SELECT 1 FROM dbo.Users WHERE LOWER(LTRIM(RTRIM(Email)))=@Email COLLATE Latin1_General_100_CI_AS)
            THROW 51106,N'Email đã có tài khoản. Không thể đăng ký mới.',1;
```

**Khóa ứng dụng giải quyết chuyện gì?** Không có khóa, hai người đăng ký cùng email có thể cùng chạy câu kiểm tra ở dòng 104, cùng thấy "chưa có", rồi cùng ghi. Ràng buộc `UQ_Users_Email` vẫn chặn người thứ hai, nhưng bằng lỗi 2627 chung chung ("Dữ liệu đã tồn tại."). Khi có khóa, người thứ hai phải chờ người thứ nhất xong rồi mới kiểm tra, và nhận đúng lỗi 51106. Khóa này chỉ có tác dụng với những đoạn mã cùng xin tên `UserManagement.Write`; một lệnh `INSERT` gõ tay trong SSMS không bị nó chặn.

**Thời gian chờ.** 10 giây chờ khóa ngắn hơn `query_timeout` mặc định 15 giây của `MyDatabase`, nên khi quá tải người dùng thường nhận câu "Hệ thống đang bận" thay vì lỗi hết giờ khó hiểu.

Mẫu `LIKE` chỉ kiểm tra thô: `a b@c.d` vẫn lọt. Với luồng này, `_email()` ở Python (dòng 123) kiểm tra chặt hơn, không cho khoảng trắng và chỉ cho một dấu `@`.

### Dòng 107–116 — Kiểm tra tên, mật khẩu và ngày sinh

```sql

		-- Chuẩn hóa lại tên người dùng
        SET @UserName=NULLIF(LTRIM(RTRIM(@UserName)),N'');    -- ◄ tên toàn khoảng trắng thành NULL
        SET @FullName=NULLIF(LTRIM(RTRIM(@FullName)),N'');    -- ◄ họ tên xử lý tương tự

		-- Xác thực tên và mật khẩu
        -- ◄ Hash chỉ bị kiểm tra rỗng, không bị cắt sửa: đổi một ký tự là không đăng nhập được nữa.
        IF @UserName IS NULL OR @FullName IS NULL OR NULLIF(LTRIM(RTRIM(@PasswordHash)),N'') IS NULL
            THROW 51107,N'Phải có tên hiển thị, họ tên và hash mật khẩu.',1;

        -- ◄ So phần ngày theo UTC. @DateOfBirth là NULL thì điều kiện không đúng, nên được bỏ qua.
        IF @DateOfBirth>CONVERT(DATE,@Now) THROW 51108,N'Ngày sinh không được ở tương lai.',1;
```

Ngày được so theo UTC, chậm hơn giờ Việt Nam 7 tiếng. Từ 0 giờ tới 7 giờ sáng, "hôm nay" ở Việt Nam vẫn là "ngày mai" theo UTC và sẽ bị từ chối. Với ngày sinh thật, điều này không gây phiền.

### Dòng 118–137 — Sinh `UserId` và ghi hai bảng

```sql
		-- Sinh 8 byte ngẫu nhiên thành 16 ký tự HEX. Không cắt GUID.
        DECLARE @Id VARCHAR(16);    -- ◄ khóa chính của tài khoản mới
        -- [Giải thích] CONVERT(..., 2) đổi 8 byte nhị phân thành 16 ký tự HEX không có tiền tố '0x'.
        -- ◄ CRYPT_GEN_RANDOM(8) sinh 8 byte ngẫu nhiên an toàn, không đoán được; kết quả dạng '9F3A...' đủ 16 ký tự.
        SET @Id=CONVERT(VARCHAR(16),CRYPT_GEN_RANDOM(8),2);
		-- Kiểm tra lại để xử lý va chạm; PK vẫn là lớp bảo vệ cuối cùng.
        -- ◄ Gần như không bao giờ lặp (2^64 khả năng), nhưng nếu trùng thì sinh lại.
        WHILE EXISTS(SELECT 1 FROM dbo.Users WHERE UserId=@Id)
            SET @Id=CONVERT(VARCHAR(16),CRYPT_GEN_RANDOM(8),2);

		-- Thêm bản ghi dữ liệu đăng nhập cho người dùng
        -- ◄ Chữ INTO sau INSERT là tùy chọn trong T-SQL.
        INSERT dbo.Users
				(UserId, UserName, Email, PasswordHash, PasswordSalt, IsActivate,
				ActivatedAt, Privilege, Status, CreatedAt, UpdatedAt)
        VALUES
				-- ◄ IsActivate=0 (chưa kích hoạt), ActivatedAt=NULL, quyền 'User', Status=NULL. AuthVersion lấy mặc định 1 của bảng.
				(@Id, @UserName, @Email, @PasswordHash, @PasswordSalt, 0, NULL, N'User', NULL, @Now, @Now);

		-- Thêm bản ghi cho dữ liệu cá nhân người dùng
        -- ◄ Hồ sơ dùng cùng @Id; khóa ngoại đòi Users phải có dòng này trước, nên thứ tự hai INSERT không đảo được.
        INSERT dbo.UserProfiles
				(UserId, FullName, PhoneNumber, DateOfBirth, Address, AvatarUrl, CreatedAt, UpdatedAt)
        VALUES
				-- ◄ Các trường tùy chọn: chuỗi rỗng đổi thành NULL để trong bảng chỉ có một cách biểu diễn "chưa có".
				(@Id, @FullName, NULLIF(LTRIM(RTRIM(@PhoneNumber)), N''), @DateOfBirth, NULLIF(LTRIM(RTRIM(@Address)), N''), NULLIF(LTRIM(RTRIM(@AvatarUrl)), N''), @Now, @Now);
```

### Dòng 139–158 — Chụp kết quả, `COMMIT` và khối bắt lỗi

```sql
        -- Gán kết quả vào bảng Result để trả thông tin về cho người dùng
        -- ◄ Đọc lại dòng vừa ghi vào @Result; các giá trị khớp cột theo VỊ TRÍ, không theo tên.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               -- ◄ Trả cờ có mật khẩu nội bộ, không trả hash.
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword

        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId
        WHERE u.UserId=@Id;

        COMMIT;    -- ◄ ghi hẳn hai dòng và nhả khóa ứng dụng
    END TRY
    BEGIN CATCH    -- ◄ chỉ chạy khi có lỗi trong khối TRY
        -- ◄ XACT_STATE(): 0 là không có giao dịch, 1 là còn dùng được, -1 là đã hỏng chỉ có thể ROLLBACK.
        IF XACT_STATE()<>0 ROLLBACK;
        -- ◄ THROW không tham số phát lại nguyên lỗi ban đầu.
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;    -- ◄ chỉ tới đây khi đã COMMIT thành công
END;
GO
```

Khối `TRY/CATCH` của T-SQL giống `try/except` của Python: `THROW` không tham số tương đương lệnh `raise` trống. Nhờ giữ mã gốc, `_failure()` vẫn tra được 51106 trong `ERRORS`. Nếu một lỗi có sẵn của SQL Server lọt qua (như 2627), mã đó cũng được giữ nguyên.

### Dòng 160–179 — Lệnh chạy thử và tắt chốt an toàn

```sql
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
SET NOEXEC OFF;    -- ◄ tắt chế độ "chỉ biên dịch"
GO
```

Nếu chạy thử với giá trị giữ chỗ của `@MauHash`, tài khoản vẫn được tạo (thủ tục chỉ kiểm tra hash khác rỗng) nhưng không ai đăng nhập được vào nó. Nên thử trên CSDL nháp.

**Tóm tắt luồng chạy**
- `create_new_user()` kiểm tra đầu vào, băm mật khẩu, gọi `_call('register', ...)`.
- Thủ tục từ chối giao dịch bao ngoài, mở giao dịch của mình, xin khóa `UserManagement.Write`.
- Kiểm tra lần lượt: dạng email, email trùng, tên và hash, ngày sinh.
- Sinh `UserId`, ghi `Users`, ghi `UserProfiles`, chụp kết quả.
- `COMMIT` rồi trả một dòng 19 cột; có lỗi thì `ROLLBACK` và phát lại lỗi gốc.
- Giao diện đọc `IsActivate` (luôn 0) để báo người dùng chờ quản trị viên kích hoạt.

**Lưu ý khi sửa tệp này**
- Thêm cột vào kết quả thì sửa cả khai báo `@Result` lẫn câu `SELECT` đổ vào nó, đúng cùng thứ tự.
- Thêm trường đăng ký thì sửa tham số ở đây và danh sách tham số của khóa `'register'` trong `PROCEDURES`.
- Mọi thủ tục ghi mới liên quan tài khoản nên xin cùng tên khóa `UserManagement.Write`.

---

## `docs/database/13_proc_user_login_external.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_LoginExternal`, quyết định chuyện gì xảy ra khi một người đăng nhập bằng Google hoặc Facebook. Phía Python gọi qua `resolve_or_register_external_user()` (`src/services/database_service.py` dòng 916, khóa `'external'`), và nơi dùng là `oauth_login()` trong `src/services/auth_adapter.py` (lời gọi ở dòng 350). Thủ tục tin tưởng hoàn toàn dữ liệu nhận được: việc kiểm tra người dùng có thật sự sở hữu tài khoản Google/Facebook phải xong trước đó, ở phía Python.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối chú thích đầu tệp | 1–26 | Bốn kết quả có thể, phụ thuộc, mã lỗi |
| Mở đầu script | 27–50 | Xác định CSDL đích, chặn chạy nhầm CSDL |
| Ghi chú nghiệp vụ | 52–59 | Ý nghĩa từng `result_code` |
| Tham số, biến, `@Result` | 60–93 | Đầu vào và chỗ chứa kết quả |
| Giao dịch, khóa, tìm liên kết | 95–122 | Đã liên kết hay chưa |
| Nhánh đã liên kết | 124–159 | `ACCOUNT_INACTIVE` hoặc `LOGIN_ALLOWED` |
| Nhánh chưa liên kết, email đã có | 160–185 | `LINK_REQUIRED` |
| Nhánh người hoàn toàn mới | 186–248 | Tạo ba dòng, `CREATED_PENDING` |
| Lấy hồ sơ, kết thúc giao dịch | 250–276 | `COMMIT` hoặc `ROLLBACK` |
| Trả kết quả | 278–286 | Luôn đúng một dòng |
| Chạy thử, tắt chốt | 288–309 | Lệnh mẫu và `SET NOEXEC OFF` |

**Bốn kết quả bình thường.** Đây không phải lỗi, nên thủ tục trả về bằng cột `result_code`, không dùng `THROW`.

| `result_code` | Tình huống | Ghi gì vào CSDL | `oauth_login()` làm gì |
|---|---|---|---|
| `LOGIN_ALLOWED` | Đã liên kết, tài khoản đang hoạt động | `LastLoginAt`, `ProviderEmail` | Tạo phiên đăng nhập |
| `ACCOUNT_INACTIVE` | Đã liên kết, chưa kích hoạt hoặc bị khóa | Không ghi | Báo liên hệ quản trị viên |
| `LINK_REQUIRED` | Chưa liên kết, email đã có tài khoản | Không ghi | Yêu cầu đăng nhập nội bộ rồi tự liên kết |
| `CREATED_PENDING` | Chưa liên kết, email chưa có | Ba dòng mới ở ba bảng | Báo chờ quản trị viên kích hoạt |

**Mã lỗi**

| Mã | Khi nào phát ra | Câu Python hiển thị (`ERRORS`) |
|---|---|---|
| 51100 | Liên kết trỏ tới tài khoản không tồn tại | "Không tìm thấy tài khoản." |
| 51102 | Bên gọi đang mở sẵn giao dịch | "Cấu hình transaction chưa phù hợp." |
| 51103 | Không lấy được khóa trong 10 giây | "Hệ thống đang bận; vui lòng thử lại." |
| 51105 | Người mới nhưng email rỗng hoặc sai dạng | "Email không hợp lệ." |
| 51108 | Ngày sinh sau ngày hiện tại theo UTC | "Ngày sinh không được ở tương lai." |
| 51109 | Nhà cung cấp lạ hoặc thiếu mã định danh | "Thông tin tài khoản bên ngoài không hợp lệ." |

### Dòng 1–26 — Khối chú thích giới thiệu tệp

```sql
/* =============================================================================
   Tệp        : 13_proc_user_login_external.sql
   Đối tượng  : dbo.usp_User_LoginExternal (STORED PROCEDURE) - README cũ mục 2.6 mục 4
   Mục đích   : Đăng nhập bằng Google/Facebook SAU KHI backend đã xác thực token. Cột đầu tiên result_code:
     LINK_REQUIRED    : định danh ngoài chưa liên kết nhưng email đã có tài khoản nội bộ
                        (KHÔNG tự liên kết - người dùng phải đăng nhập nội bộ rồi liên kết).
     CREATED_PENDING  : người dùng hoàn toàn mới -> tạo đủ Users/UserProfiles/UserExternalLogin,
                        quyền User, IsActivate=0, chờ Admin kích hoạt.
     ACCOUNT_INACTIVE : đã liên kết nhưng tài khoản đang IsActivate=0.
     LOGIN_ALLOWED    : đã liên kết và tài khoản đang hoạt động (cập nhật LastLoginAt).
   Khi nào chạy: sau khi đã tạo các bảng; chạy lại mỗi khi cần cập nhật procedure.
   Chạy lại được không: CÓ - CREATE OR ALTER ghi đè định nghĩa cũ, không đụng tới dữ liệu.
   Phụ thuộc  : 00_create_database.sql và bảng 01 (Users), 02 (UserProfiles), 05 (UserExternalLogin).
                (SQL Server cho phép tạo procedure trước khi có bảng, nhưng sẽ lỗi khi GỌI.)
   Mã lỗi THROW:
     51100: không tìm thấy tài khoản / thiếu UserId-Email / liên kết hỏng
     51102: đang có transaction bao ngoài (gọi bằng autocommit=True)
     51103: không lấy được application lock 'UserManagement.Write' trong 10 giây
     51105: email không hợp lệ
     51108: ngày sinh ở tương lai
     51109: Provider/ProviderUserId không hợp lệ
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : GIỮ NGUYÊN tên procedure, tên tham số và mã lỗi - mã nguồn Python
                (src/services/database_service.py) và check_sql_conflicts.py dựa vào chúng.
   ============================================================================= */
```

Chạy sau khi có bảng 01, 02 và 05; chạy lại an toàn. "Định danh ngoài" là mã cố định mà Google/Facebook gán cho một người (với Google là trường `sub` của token). Thủ tục nhận diện người dùng bằng mã này chứ không bằng email, vì email có thể đổi.

### Dòng 27–50 — Mở đầu: tên CSDL đích và chốt an toàn

```sql
-- ◄ Phần mở đầu giống hệt tệp `10_proc_user_get.sql`; xem giải thích đầy đủ ở mục đó trong tài liệu này.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Chạy qua 99_run_all.sql thì lấy tên CSDL từ SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
-- ◄ Chốt an toàn: đang đứng sai CSDL thì báo lỗi và tắt thực thi phần còn lại.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ các batch sau chỉ được biên dịch
END
GO
-- ◄ Hai thiết lập này được lưu kèm procedure lúc tạo.
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO
```

### Dòng 52–59 — Ý nghĩa của `result_code`

```sql
/*
Đăng nhập Google/Facebook SAU khi backend xác thực token.
result_code là KẾT QUẢ
LINK_REQUIRED: định danh ngoài chưa liên kết nhưng email chính đã tồn tại.
CREATED_PENDING: đã tạo đủ ba bảng, quyền User, IsActivate=0, chờ duyệt.
ACCOUNT_INACTIVE: định danh đã liên kết nhưng tài khoản có IsActivate=0.
LOGIN_ALLOWED: định danh đã liên kết và tài khoản có IsActivate=1.
*/
```

**Vì sao không tự liên kết khi trùng email?** Nếu tự liên kết, ai lập được một tài khoản bên ngoài mang email của người khác sẽ vào thẳng tài khoản nội bộ của người đó. Bắt đăng nhập bằng mật khẩu trước rồi mới liên kết là cách chứng minh cùng một người sở hữu cả hai.

### Dòng 60–93 — Tham số, biến làm việc và bảng tạm `@Result`

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_LoginExternal
    @Provider NVARCHAR(50),    -- ◄ 'google' hoặc 'facebook'
    @ProviderUserId NVARCHAR(255),    -- ◄ mã người dùng do nhà cung cấp cấp
    -- NGỪNG DÙNG: procedure bỏ qua tham số này (email tài khoản luôn lấy từ @ProviderEmail đã được
    -- backend xác thực). Chỉ giữ để exe bản cũ (vẫn truyền @AccountEmail=NULL) không lỗi
    -- "is not a parameter". Mã Python mới không truyền nữa; xóa dòng này khi mọi máy đã lên bản mới.
    -- ◄ Không dòng nào bên dưới đọc tham số này.
    @AccountEmail NVARCHAR(320) = NULL,
    @ProviderEmail NVARCHAR(320) = NULL,    -- ◄ email nhà cung cấp trả về; dùng để tạo tài khoản
    @UserName NVARCHAR(200) = NULL,    -- ◄ các tham số còn lại chỉ dùng khi tạo mới
    @FullName NVARCHAR(200) = NULL,
    @PhoneNumber NVARCHAR(30) = NULL,
    @DateOfBirth DATE = NULL,
    @Address NVARCHAR(500) = NULL,
    @AvatarUrl NVARCHAR(2048) = NULL
AS
BEGIN
    SET NOCOUNT ON;    -- ◄ không gửi thông báo số dòng bị ảnh hưởng
    SET XACT_ABORT ON;    -- ◄ lỗi khi chạy thì hủy cả giao dịch
    -- ◄ @@TRANCOUNT khác 0: bên gọi đang mở giao dịch, từ chối vì thủ tục phải tự COMMIT/ROLLBACK.
    IF @@TRANCOUNT <> 0
        THROW 51102, N'Procedure cần kết nối không có transaction bao ngoài.', 1;

    DECLARE @ResultCode NVARCHAR(32) = NULL;    -- ◄ kết luận cuối cùng, một trong bốn giá trị
    DECLARE @Id VARCHAR(16) = NULL;    -- ◄ UserId nội bộ; NULL là chưa liên kết
    DECLARE @Email NVARCHAR(320) = NULL;    -- ◄ email đã chuẩn hóa của người mới
    DECLARE @IsActivate BIT = NULL;    -- ◄ trạng thái tài khoản đã liên kết

	-- Bảng kết quả trả về kết quả cùng @Result_code
	-- Chỉ trả về các tham số trong bảng này theo thứ tự khai báo ở hàm SELECT cuối cùng
    -- ◄ Biến bảng chứa hồ sơ trả về; để rỗng trong hai trường hợp ACCOUNT_INACTIVE và LINK_REQUIRED.
    DECLARE @Result TABLE
    (
        UserId VARCHAR(16), UserName NVARCHAR(200), Email NVARCHAR(320),
        FullName NVARCHAR(200), Privilege NVARCHAR(50), IsActivate BIT,
        Provider NVARCHAR(200), ProviderUserId NVARCHAR(255), AuthVersion INT
    );
```

SQL Server báo lỗi nếu bên gọi truyền tên tham số mà thủ tục không khai báo. Vì vậy `@AccountEmail` phải ở lại cho tới khi không còn máy nào chạy bản exe cũ. Phía Python hiện tại không truyền nó (xem khóa `'external'` trong `PROCEDURES`, dòng 47).

### Dòng 95–122 — Mở giao dịch, lấy khóa và tìm liên kết

```sql
    BEGIN TRY    -- ◄ mọi lỗi từ đây nhảy xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ bắt đầu giao dịch

        -- Cùng tên khóa với các procedure quản lý người dùng còn lại để tránh race condition
        DECLARE @LockResult INT;    -- ◄ mã trả về của sp_getapplock
        -- ◄ sp_getapplock xin một khóa theo tên do ta đặt; ai xin cùng tên phải xếp hàng.
        EXEC @LockResult = sys.sp_getapplock
            @Resource = N'UserManagement.Write',    -- ◄ tên chung của mọi thủ tục ghi tài khoản
            @LockMode = N'Exclusive',    -- ◄ mỗi lúc chỉ một phiên giữ được
            @LockOwner = N'Transaction',    -- ◄ tự nhả khi giao dịch kết thúc
            @LockTimeout = 10000;    -- ◄ chờ tối đa 10 giây

        IF @LockResult < 0    -- ◄ số âm: hết giờ chờ, bị hủy hoặc deadlock
            THROW 51103, N'Không lấy được khóa cập nhật; thử lại có giới hạn.', 1;

		-- Lấy thời gian hiện tại
        DECLARE @Now DATETIME2(7) = SYSUTCDATETIME();    -- ◄ giờ UTC, dùng chung cho mọi cột thời gian
        SET @Provider = LOWER(LTRIM(RTRIM(@Provider)));    -- ◄ 'Google ' cũng được coi là 'google'
		-- Xác thực Provider chỉ cho phép là Google/Facebook
        -- ◄ Ba điều kiện từ chối: thiếu nhà cung cấp, nhà cung cấp lạ, mã người dùng rỗng.
        IF @Provider IS NULL
           OR @Provider NOT IN (N'google', N'facebook')
           OR NULLIF(LTRIM(RTRIM(@ProviderUserId)), N'') IS NULL
            THROW 51109, N'Provider/ProviderUserId không hợp lệ.', 1;

        -- Tìm kiếm trên DB xem có người dùng nào đã kết nối tới Provider và có ID không
        SELECT @Id = e.UserId    -- ◄ không có dòng khớp thì @Id vẫn là NULL
        FROM dbo.UserExternalLogin AS e
        WHERE e.Provider = @Provider
          -- ◄ BIN2 so theo mã nhị phân của ký tự: 'aBc' khác 'abc'. Cột này trong bảng cũng khai báo cùng collation.
          AND e.ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;
```

Cặp điều kiện ở dòng 121–122 trùng với khóa chính `PK_UserExternalLogin`, nên tìm rất nhanh và có tối đa một dòng khớp. `@ProviderUserId` chỉ được kiểm tra rỗng chứ không bị cắt khoảng trắng hay đổi chữ hoa, vì đây là mã của bên khác, phải giữ nguyên từng ký tự.

Khóa ở đây ngăn tình huống một người bấm đăng nhập hai lần liên tiếp và cả hai lần đều thấy "chưa có tài khoản" rồi cùng tạo.

### Dòng 124–159 — Nhánh đã liên kết: cho vào hay từ chối

```sql
		-- Nếu có UserId thỏa mãn thì tức là đã liên kết với Google/Facebook
        IF @Id IS NOT NULL    -- ◄ đã có liên kết từ trước
        BEGIN
            -- Kiểm tra xem người dùng có bị khóa hay không
            SELECT @IsActivate = u.IsActivate    -- ◄ đọc trạng thái kích hoạt
            FROM dbo.Users AS u
            WHERE u.UserId = @Id;

            -- Bình thường FK đã ngăn trường hợp này; nếu có thì là lỗi dữ liệu.
            -- ◄ Cột IsActivate không cho NULL, nên biến còn NULL nghĩa là không có dòng Users nào.
            IF @IsActivate IS NULL
                THROW 51100, N'Liên kết không có tài khoản Users hợp lệ.', 1;

			-- IsActivate = 0 nghĩa là đang bị khóa tài khoản, trả thông báo tới người dùng
			-- Không cập nhật LastLoginAt, không tự kích hoạt lại.
            IF @IsActivate = 0    -- ◄ chưa được duyệt hoặc đã bị vô hiệu hóa
            BEGIN
                SET @ResultCode = N'ACCOUNT_INACTIVE';    -- ◄ chỉ đặt kết quả, không ghi gì
            END
			-- Cón nếu không bị khóa thì cho phép đăng nhập
            ELSE
            BEGIN
                SET @ResultCode = N'LOGIN_ALLOWED';    -- ◄ được phép đăng nhập

				-- Cập nhật lại email của người dùng với email từ Provide
                -- ◄ Email bên Google/Facebook có thể đã đổi; lưu giá trị mới nhất. Không đụng tới email của tài khoản nội bộ.
                UPDATE dbo.UserExternalLogin
                SET ProviderEmail = @ProviderEmail,
                    UpdatedAt = @Now
                WHERE Provider = @Provider
                  -- ◄ đúng liên kết đang dùng, không phải mọi liên kết
                  AND ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2;

				-- Cập nhật thời gian login
                -- ◄ Chỉ ghi giờ đăng nhập; không tăng AuthVersion nên phiên ở máy khác vẫn sống.
                UPDATE dbo.Users
                SET LastLoginAt = @Now
                WHERE UserId = @Id;
            END;
        END
```

Lệnh `UPDATE` ghi `@ProviderEmail` đúng như nhận được. Nếu bên gọi bỏ qua tham số này thì email cũ bị ghi đè bằng `NULL`. Hiện `oauth_login()` luôn đòi có email trước khi gọi nên chưa xảy ra; khi gọi tay bằng SSMS thì nhớ truyền cả email.

### Dòng 160–185 — Nhánh chưa liên kết: kiểm tra email, phát hiện trùng

```sql
		-- Nếu không tìm thấy người dùng thì có nghĩa là người dùng chưa liên kết với Google/Facebook
        ELSE
        BEGIN
            -- Xác thực email trả về từ nhà cung cấp
            SET @Email = NULLIF(LOWER(LTRIM(RTRIM(@ProviderEmail))), N'');    -- ◄ email chuẩn hóa sẽ thành email tài khoản

            -- ◄ Mẫu LIKE: `%` là chuỗi bất kỳ, `_` là một ký tự; đòi có dạng chữ@chữ.chữ.
            IF @Email IS NULL OR @Email NOT LIKE N'%_@_%._%'
                BEGIN
					-- Tạo chuỗi thông báo lỗi chứa cả giá trị thực tế của @Email
					DECLARE @ErrorMessage NVARCHAR(2048);    -- ◄ đủ dài cho câu báo lỗi tối đa của THROW
					-- ◄ FORMATMESSAGE ghép giá trị vào chỗ %s; ISNULL thay NULL bằng chữ 'NULL' để câu vẫn đọc được.
					SET @ErrorMessage = FORMATMESSAGE(N'Email không hợp lệ. Giá trị nhận được: "%s"', ISNULL(@ProviderEmail, N'NULL'));
					-- Throw lỗi ra ngoài
					-- ◄ THROW không nhận biểu thức, chỉ nhận hằng hoặc biến, nên phải ghép câu vào biến trước.
					THROW 51105, @ErrorMessage, 1;
				END;

			-- Nếu tồn tại thông tin người dùng trong DB, có nghĩa là trước đây đã đăng nhập bằng tài khoản nội bộ, bây giừo sử dụng liên kết với Google/Facebook
            -- ◄ Đã có tài khoản nào mang email này chưa? So không phân biệt hoa/thường, có phân biệt dấu.
            IF EXISTS
            (
                SELECT 1 FROM dbo.Users
                WHERE LOWER(LTRIM(RTRIM(Email))) =
                      @Email COLLATE Latin1_General_100_CI_AS
            )
            BEGIN
                SET @ResultCode = N'LINK_REQUIRED';    -- ◄ yêu cầu người dùng tự liên kết
                -- Không tự liên kết, không trả hồ sơ của tài khoản trùng email.
            END
```

Câu báo lỗi ở dòng 170 chứa email thật. Người dùng không thấy câu này (Python thay bằng câu trong `ERRORS`), nhưng `_execute_query()` ghi nguyên văn lỗi vào nhật ký ở dòng 512 của `database_service.py`, nên email sẽ nằm trong tệp log.

### Dòng 186–220 — Người mới: chuẩn bị tên, sinh ID, ghi `Users`

```sql
			-- Nếu không tồn tại thông tin có nghĩa là tài khoản này mới tinh, thực hiện tạo hồ sơ ban đầu cho tài khoản này
            ELSE
            BEGIN
				-- Xác thực ngày sinh
                -- ◄ @DateOfBirth là NULL thì bỏ qua; hiện oauth_login() không truyền ngày sinh.
                IF @DateOfBirth > CONVERT(DATE, @Now)
                    THROW 51108, N'Ngày sinh không được ở tương lai.', 1;
				-- Validation họ tên người dùng
				-- ◄ COALESCE lấy giá trị khác NULL đầu tiên: tên hiển thị, rồi họ tên, cuối cùng là chữ mặc định.
				SET @UserName = COALESCE(
                    NULLIF(LTRIM(RTRIM(@UserName)), N''),
                    NULLIF(LTRIM(RTRIM(@FullName)), N''),
                    N'Người dùng'
                );
				-- Nếu không có tên thì lấy tên từ tài khoản google cung cấp
				-- ◄ Không có họ tên riêng thì dùng tên hiển thị làm họ tên trong hồ sơ.
				IF @FullName IS NULL
					SET @FullName = @UserName;

                -- Sinh ID ngẫu nhiên 16 ký tự; PK bảo vệ tính duy nhất.
                -- ◄ 8 byte ngẫu nhiên đổi thành 16 ký tự HEX (kiểu 2 = không có '0x').
                SET @Id = CONVERT(VARCHAR(16), CRYPT_GEN_RANDOM(8), 2);
				-- Kiểm tra lại lần nữa ID này đã tồn tại trong DB chưa, nếu đã có thì tiếp tục tạo mới ID cho đến khi không trùng
                WHILE EXISTS (SELECT 1 FROM dbo.Users WHERE UserId = @Id)    -- ◄ trùng thì sinh lại, thực tế rất hiếm
                    SET @Id = CONVERT(VARCHAR(16), CRYPT_GEN_RANDOM(8), 2);

                -- Tạo thông tin đăng nhập, với quyền mặc định 'User' và chưa kích hoạt
                INSERT dbo.Users    -- ◄ ghi tài khoản; phải trước hai bảng kia
                (
                    UserId, UserName, Email, PasswordHash, PasswordSalt,
                    IsActivate, ActivatedAt, Privilege, Status,
                    CreatedAt, UpdatedAt, LastLoginAt
                )
                VALUES
                (
                    -- ◄ Hash và salt NULL: tài khoản này chưa có mật khẩu nội bộ, chỉ vào được bằng Google/Facebook.
                    @Id, @UserName, @Email, NULL, NULL,
                    0, NULL, N'User', NULL,    -- ◄ chưa kích hoạt, quyền User, không có Status
                    @Now, @Now, NULL    -- ◄ LastLoginAt NULL vì chưa thật sự đăng nhập
                );
```

### Dòng 221–248 — Người mới: ghi hồ sơ và liên kết

```sql
				-- Tạo thông tin hồ sơ người dùng
                INSERT dbo.UserProfiles    -- ◄ dòng hồ sơ dùng cùng @Id
                (
                    UserId, FullName, PhoneNumber, DateOfBirth,
                    Address, AvatarUrl, CreatedAt, UpdatedAt
                )
                VALUES
                (
                    @Id, NULLIF(LTRIM(RTRIM(@FullName)), N''),    -- ◄ chuỗi rỗng thành NULL
                    NULLIF(LTRIM(RTRIM(@PhoneNumber)), N''), @DateOfBirth,
                    NULLIF(LTRIM(RTRIM(@Address)), N''),
                    NULLIF(LTRIM(RTRIM(@AvatarUrl)), N''), @Now, @Now
                );
				-- Tạo thông tin đăng nhập bằng Google/Facebook
                INSERT dbo.UserExternalLogin    -- ◄ dòng liên kết: lần sau tìm thấy ngay
                (
                    -- ◄ UserEmail là email nội bộ, ProviderEmail là email bên nhà cung cấp; lúc mới tạo hai giá trị là một địa chỉ.
                    UserId, UserEmail, Provider, ProviderUserId,
                    ProviderEmail, CreatedAt, UpdatedAt
                )
                VALUES
                (
                    @Id, @Email, @Provider, @ProviderUserId,
                    @ProviderEmail, @Now, @Now
                );

                SET @ResultCode = N'CREATED_PENDING';    -- ◄ đã tạo, chờ duyệt
            END;
        END;
```

Ba lệnh `INSERT` nằm trong cùng giao dịch. Lệnh thứ ba lỗi thì hai lệnh đầu cũng bị hủy, nên không có tài khoản "mồ côi" không mật khẩu mà cũng không có liên kết. Lần đăng nhập sau, người này đi vào nhánh "đã liên kết" và nhận `ACCOUNT_INACTIVE` cho tới khi được kích hoạt.

### Dòng 250–276 — Lấy hồ sơ, `COMMIT` và khối bắt lỗi

```sql
        -- Nếu cho phép đăng nhập hoặc vừa tạo tài khoản thì lấy thông tin ra trả về cho người dùng
        -- ◄ Hai trường hợp còn lại để @Result rỗng: không tiết lộ thông tin tài khoản cho người chưa được vào.
        IF @ResultCode IN (N'LOGIN_ALLOWED', N'CREATED_PENDING')
        BEGIN
            INSERT @Result    -- ◄ đổ vào @Result, khớp cột theo vị trí
            SELECT
                u.UserId, u.UserName, u.Email,
                p.FullName, u.Privilege, u.IsActivate,
				-- ◄ AuthVersion được Python dùng khi tạo phiên, để phát hiện thông tin xác thực vừa bị đổi.
				e.Provider, e.ProviderUserId, u.AuthVersion
            FROM dbo.Users AS u
            LEFT JOIN dbo.UserProfiles AS p ON p.UserId = u.UserId
            -- [Giải thích] Chỉ ghép ĐÚNG liên kết đang đăng nhập. Một tài khoản có thể liên kết cả Google lẫn
            -- Facebook; nếu ghép mọi liên kết theo UserId thì trả về nhiều dòng và phía Python (chỉ nhận
            -- đúng 1 dòng) sẽ từ chối, khiến tài khoản đó không đăng nhập được bằng cả hai nhà cung cấp.
            -- ◄ Điều kiện nằm trong ON để chỉ lấy đúng một liên kết; nhờ vậy kết quả luôn là một dòng.
            LEFT JOIN dbo.UserExternalLogin AS e
                   ON e.UserId = u.UserId
                  AND e.Provider = @Provider
                  AND e.ProviderUserId = @ProviderUserId COLLATE Latin1_General_100_BIN2
            WHERE u.UserId = @Id;
        END;

        COMMIT TRANSACTION;    -- ◄ ghi hẳn thay đổi và nhả khóa
    END TRY
    BEGIN CATCH
        -- ◄ XACT_STATE() khác 0: còn giao dịch mở, phải hủy trước khi báo lỗi.
        IF XACT_STATE() <> 0
            ROLLBACK TRANSACTION;
        THROW; -- Giữ lỗi dữ liệu đầu vào/lỗi SQL; không giả làm thành công.    -- ◄ phát lại nguyên lỗi gốc cho Python
    END CATCH;
```

### Dòng 278–286 — Trả đúng một dòng kết quả

```sql
    -- Trả về Result_code để biết kết quả
    -- Nếu @Result rỗng, các cột hồ sơ NULL nhưng result_code vẫn có giá trị.
    -- [Giải thích] VALUES luôn tạo đúng 1 dòng chứa result_code; LEFT JOIN ... ON 1 = 1 ghép thêm
    -- các cột của @Result (nếu rỗng thì các cột này NULL) -> Python luôn nhận ít nhất 1 dòng.
    -- ◄ `detail.*` là toàn bộ cột của @Result. Cộng result_code là 10 cột.
    SELECT code.result_code, detail.*
    -- ◄ Bảng tạo tại chỗ gồm một dòng, một cột tên result_code.
    FROM (VALUES (@ResultCode)) AS code(result_code)
    -- ◄ `ON 1 = 1` luôn đúng: ghép dòng đó với mọi dòng của @Result; LEFT JOIN giữ lại dù @Result rỗng.
    LEFT JOIN @Result AS detail ON 1 = 1;
END;
GO
```

`oauth_login()` tách 10 giá trị theo vị trí, đúng thứ tự: `result_code`, `UserId`, `UserName`, `Email`, `FullName`, `Privilege`, `IsActivate`, `Provider`, `ProviderUserId`, `AuthVersion`. Sau đó hàm còn so `Provider` và `ProviderUserId` trả về với giá trị đã gửi đi trước khi tạo phiên.

### Dòng 288–309 — Lệnh chạy thử và tắt chốt an toàn

```sql
/* ----------------------------------------------------------------------------
   CHẠY THỬ (nằm trong chú thích để chạy cả tệp không vô tình gọi procedure).
   Bôi đen từ dòng DECLARE tới hết rồi nhấn F5 (Execute Selection). Sửa giá trị mẫu trước.
   ----------------------------------------------------------------------------
DECLARE @MauProvider       NVARCHAR(50)  = N'google';                    -- 'google' hoặc 'facebook'
DECLARE @MauProviderUserId NVARCHAR(255) = N'<SUB_GOOGLE_DA_XAC_THUC>';   -- 'sub' trong token Google đã xác thực
DECLARE @MauEmail          NVARCHAR(320) = N'lan@example.com';

EXEC dbo.usp_User_LoginExternal
@Provider=@MauProvider,@ProviderUserId=@MauProviderUserId,
@ProviderEmail=@MauEmail,
@UserName=N'Lan',@FullName=N'Nguyễn Thị Lan';
-- Người dùng mới: result_code = CREATED_PENDING, IsActivate = 0 (chờ Admin kích hoạt).
-- Admin kích hoạt (usp_User_Activate) rồi gọi lại: result_code = LOGIN_ALLOWED, IsActivate = 1.
EXEC dbo.usp_User_LoginExternal
@Provider=@MauProvider,@ProviderUserId=@MauProviderUserId,
@ProviderEmail=@MauEmail;
*/

-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;    -- ◄ tắt chế độ "chỉ biên dịch"
GO
```

**Tóm tắt luồng chạy**
- Python xác thực token với Google/Facebook, rồi `oauth_login()` gọi `resolve_or_register_external_user()`.
- Thủ tục mở giao dịch, xin khóa `UserManagement.Write`, kiểm tra nhà cung cấp và mã người dùng.
- Tìm thấy liên kết: xem `IsActivate`, kết luận `LOGIN_ALLOWED` hoặc `ACCOUNT_INACTIVE`.
- Không thấy liên kết nhưng email đã có: `LINK_REQUIRED`, không ghi gì.
- Không thấy cả hai: ghi ba bảng, `CREATED_PENDING`.
- `COMMIT`, trả một dòng 10 cột; Python dựa vào `result_code` để đi tiếp.

**Lưu ý khi sửa tệp này**
- Không đổi thứ tự hay số cột của kết quả nếu chưa sửa `oauth_login()`: hàm đó đọc theo vị trí.
- Thêm nhà cung cấp mới phải sửa danh sách ở dòng 114, `_provider()` trong `database_service.py` (dòng 898) và phần xác thực token.
- Thêm `result_code` mới phải thêm nhánh trong `oauth_login()`; mã lạ bị coi là lỗi hệ thống.
- Đừng thay `LINK_REQUIRED` bằng việc tự liên kết: đó là lớp chống chiếm tài khoản.

---

## `docs/database/14_proc_user_update_profile.sql`

**Vai trò.** Tạo thủ tục `dbo.usp_User_UpdateProfile`, sửa tên hiển thị (bảng `Users`) và các trường hồ sơ (bảng `UserProfiles`). Phía Python gọi qua `update_user_profile()` (`src/services/database_service.py` dòng 722, khóa `'profile'`). Hiện chưa tìm thấy nơi nào khác trong `src/` gọi hàm này (tìm bằng Grep, không tính `src/services/email_service.py`), tức là phần nền đã sẵn cho một màn hình sửa hồ sơ sau này.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Khối chú thích đầu tệp | 1–22 | Mục đích, ý nghĩa cờ `@SetX`, mã lỗi |
| Mở đầu script | 23–46 | Xác định CSDL đích, chặn chạy nhầm CSDL |
| Tham số và thiết lập | 48–60 | Giá trị mới kèm cờ cho từng trường |
| `@Result`, giao dịch, khóa | 61–75 | Chuẩn bị trước khi ghi |
| Tìm tài khoản, kiểm tra | 76–100 | Ra `@Id`, kiểm tra tên và ngày sinh |
| Ghi dữ liệu | 101–110 | Tạo hồ sơ nếu thiếu, cập nhật hai bảng |
| Kết quả, kết thúc giao dịch | 111–128 | `COMMIT`, `CATCH`, trả một dòng |
| Chạy thử, tắt chốt | 130–147 | Lệnh mẫu và `SET NOEXEC OFF` |

**Tham số và kết quả**

| Loại | Tên | Ý nghĩa |
|---|---|---|
| Vào | `@UserId`, `@Email` | Chọn tài khoản; ID ưu tiên. `@Email` ở đây để tìm, không phải email mới |
| Vào | `@UserName` | `NULL` là giữ nguyên; tên hiển thị không xóa được |
| Vào | `@FullName`, `@PhoneNumber`, `@DateOfBirth`, `@Address`, `@AvatarUrl` | Giá trị mới, chỉ dùng khi cờ `@Set...` tương ứng bằng 1 |
| Ra | 19 cột, một dòng | Tài khoản sau khi sửa, cùng bộ cột với `usp_User_Get` |

| Mã | Khi nào phát ra | Câu Python hiển thị (`ERRORS`) |
|---|---|---|
| 51100 | Không tìm thấy tài khoản hoặc không truyền ID/email | "Không tìm thấy tài khoản." |
| 51102 | Bên gọi đang mở sẵn giao dịch | "Cấu hình transaction chưa phù hợp." |
| 51103 | Không lấy được khóa trong 10 giây | "Hệ thống đang bận; vui lòng thử lại." |
| 51108 | Ngày sinh mới sau ngày hiện tại theo UTC | "Ngày sinh không được ở tương lai." |
| 51110 | Có truyền tên hiển thị nhưng rỗng | "Tên hiển thị không được rỗng." |
| 51117 | Email khớp nhiều tài khoản | "Email khớp nhiều tài khoản; cần kiểm tra dữ liệu." |

### Dòng 1–22 — Khối chú thích giới thiệu tệp

```sql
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
```

Chạy sau khi có bảng 01 và 02; chạy lại an toàn, không sửa hồ sơ nào.

**Vì sao cần cờ `@SetX`?** Trong SQL, `NULL` vừa có thể hiểu là "không truyền" vừa là "xóa giá trị". Cờ tách hai ý đó ra. Phía Python giải quyết cùng vấn đề bằng giá trị đặc biệt `UNSET`:

| Gọi từ Python | Gửi cho SQL | Kết quả |
|---|---|---|
| không truyền `address` | `@Address=NULL, @SetAddress=0` | Giữ nguyên |
| `address=None` | `@Address=NULL, @SetAddress=1` | Xóa địa chỉ |
| `address="Hà Nội"` | `@Address=N'Hà Nội', @SetAddress=1` | Ghi giá trị mới |

### Dòng 23–46 — Mở đầu: tên CSDL đích và chốt an toàn

```sql
-- ◄ Phần mở đầu giống hệt tệp `10_proc_user_get.sql`; xem giải thích đầy đủ ở mục đó trong tài liệu này.
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL đích
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
-- ◄ Chạy qua 99_run_all.sql thì lấy tên CSDL từ SESSION_CONTEXT.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
-- ◄ Chốt an toàn: đang đứng sai CSDL thì báo lỗi và tắt thực thi phần còn lại.
IF DB_NAME() <> @DatabaseName
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;    -- ◄ các batch sau chỉ được biên dịch
END
GO
-- ◄ Hai thiết lập này được lưu kèm procedure lúc tạo.
SET ANSI_NULLS ON;
GO
SET QUOTED_IDENTIFIER ON;
GO
```

### Dòng 48–60 — Tham số và thiết lập

```sql
CREATE OR ALTER PROCEDURE dbo.usp_User_UpdateProfile
    @UserId VARCHAR(16)=NULL, @Email NVARCHAR(320)=NULL,    -- ◄ dùng để tìm tài khoản
    @UserName NVARCHAR(200)=NULL,    -- ◄ không có cờ: NULL nghĩa là giữ nguyên
    @FullName NVARCHAR(200)=NULL, @SetFullName BIT=0,    -- ◄ mỗi trường hồ sơ đi cùng một cờ BIT, mặc định 0
    @PhoneNumber NVARCHAR(30)=NULL, @SetPhoneNumber BIT=0,
    @DateOfBirth DATE=NULL, @SetDateOfBirth BIT=0,
    @Address NVARCHAR(500)=NULL, @SetAddress BIT=0,
    @AvatarUrl NVARCHAR(2048)=NULL, @SetAvatarUrl BIT=0
AS
BEGIN
    SET NOCOUNT ON;    -- ◄ không gửi thông báo số dòng bị ảnh hưởng
    SET XACT_ABORT ON;    -- ◄ lỗi khi chạy thì hủy cả giao dịch
    -- ◄ @@TRANCOUNT khác 0: bên gọi đã mở giao dịch. Thủ tục tự quản lý giao dịch nên từ chối.
    IF @@TRANCOUNT<>0 THROW 51102,N'Procedure cần kết nối không có transaction bao ngoài.',1;
```

### Dòng 61–75 — Bảng tạm, giao dịch và khóa

```sql
    DECLARE @Result TABLE (    -- ◄ biến bảng giữ kết quả tới sau COMMIT
        UserId VARCHAR(16),UserName NVARCHAR(200),Email NVARCHAR(320),
        FullName NVARCHAR(200),PhoneNumber NVARCHAR(30),DateOfBirth DATE,
        Address NVARCHAR(500),AvatarUrl NVARCHAR(2048),IsActivate BIT,
        ActivatedAt DATETIME2(7),Privilege NVARCHAR(50),Status NVARCHAR(50),
        CreatedAt DATETIME2(7),UpdatedAt DATETIME2(7),LastLoginAt DATETIME2(7),
        ProfileCreatedAt DATETIME2(7),ProfileUpdatedAt DATETIME2(7),
        AuthVersion INT,HasLocalPassword BIT);
    BEGIN TRY    -- ◄ lỗi từ đây nhảy xuống BEGIN CATCH
        BEGIN TRANSACTION;    -- ◄ bắt đầu giao dịch
        DECLARE @LockResult INT;    -- ◄ mã trả về của sp_getapplock
        -- ◄ Xin khóa theo tên, dùng chung với mọi thủ tục ghi tài khoản.
        EXEC @LockResult=sys.sp_getapplock @Resource=N'UserManagement.Write',
            -- ◄ Độc quyền, gắn với giao dịch (tự nhả khi kết thúc), chờ tối đa 10 giây.
            @LockMode=N'Exclusive',@LockOwner=N'Transaction',@LockTimeout=10000;
        -- ◄ Mã âm là không lấy được khóa; lỗi này đưa thẳng xuống CATCH.
        IF @LockResult<0 THROW 51103,N'Không lấy được khóa cập nhật; thử lại có giới hạn.',1;
        DECLARE @Now DATETIME2(7)=SYSUTCDATETIME();    -- ◄ giờ UTC, dùng cho cả hai bảng
```

Khóa được lấy trước khi tìm tài khoản. Nhờ vậy tài khoản không thể bị thủ tục khác xóa hoặc đổi email trong khoảng giữa lúc tìm thấy và lúc ghi.

### Dòng 76–100 — Tìm tài khoản và kiểm tra dữ liệu

```sql
        -- Xác định tài khoản ngay trong procedure, không gọi hàm phụ.
        -- Chuỗi rỗng coi là không truyền. Nếu có cả ID/email thì ID ưu tiên.
        SET @UserId=NULLIF(LTRIM(RTRIM(@UserId)),'');    -- ◄ cắt khoảng trắng; rỗng coi như không truyền
        SET @Email=NULLIF(LOWER(LTRIM(RTRIM(@Email))),N'');    -- ◄ email thêm bước đổi về chữ thường
        DECLARE @Id VARCHAR(16)=NULL;    -- ◄ UserId tìm được
    DECLARE @EmailMatches BIGINT=0;    -- ◄ số tài khoản khớp (dòng này chỉ thụt lề lệch)
        IF @UserId IS NOT NULL
        BEGIN
            SELECT @Id=u.UserId FROM dbo.Users AS u WHERE u.UserId=@UserId;    -- ◄ không thấy thì @Id vẫn là NULL
        END
        ELSE IF @Email IS NOT NULL    -- ◄ chỉ dùng email khi không có ID
        BEGIN
            -- Một lần SELECT lấy ID và số dòng khớp, không chọn bừa nếu email trùng.
            SELECT @Id=MIN(u.UserId),@EmailMatches=COUNT_BIG(*)    -- ◄ lấy ID và đếm số dòng khớp cùng lúc
            FROM dbo.Users AS u
            -- ◄ So sau khi chuẩn hóa hai vế; không phân biệt hoa/thường, có phân biệt dấu.
            WHERE LOWER(LTRIM(RTRIM(u.Email)))=@Email COLLATE Latin1_General_100_CI_AS;
            IF @EmailMatches>1    -- ◄ trùng thì dừng, không sửa nhầm người
                THROW 51117,N'Email khớp nhiều tài khoản; cần xử lý dữ liệu trùng hoặc dùng UserId.',1;
        END
        -- ID không tồn tại không được chuyển sang tìm một email khác.
        -- ◄ Không xác định được tài khoản nào để sửa.
        IF @Id IS NULL THROW 51100,N'Không tìm thấy tài khoản hoặc thiếu UserId/Email.',1;
        -- ◄ Có truyền tên (khác NULL) nhưng cắt khoảng trắng xong thì rỗng.
        IF @UserName IS NOT NULL AND NULLIF(LTRIM(RTRIM(@UserName)),N'') IS NULL
            THROW 51110,N'Tên hiển thị không được rỗng.',1;
        -- ◄ Chỉ kiểm tra ngày sinh khi thật sự định ghi nó.
        IF @SetDateOfBirth=1 AND @DateOfBirth>CONVERT(DATE,@Now)
            THROW 51108,N'Ngày sinh không được ở tương lai.',1;
```

### Dòng 101–110 — Ghi `Users` và `UserProfiles`

```sql
        -- ◄ Tài khoản chưa có hồ sơ (ví dụ được thêm bằng tay) thì tạo dòng trống trước.
        IF NOT EXISTS(SELECT 1 FROM dbo.UserProfiles WHERE UserId=@Id)
            INSERT dbo.UserProfiles(UserId) VALUES(@Id);    -- ◄ CreatedAt/UpdatedAt lấy mặc định của bảng
        -- ◄ COALESCE: @UserName là NULL thì ghi lại chính tên cũ. UpdatedAt luôn đổi, kể cả khi tên không đổi.
        UPDATE dbo.Users SET UserName=COALESCE(LTRIM(RTRIM(@UserName)),UserName),UpdatedAt=@Now WHERE UserId=@Id;
        UPDATE dbo.UserProfiles SET    -- ◄ một lệnh UPDATE cho cả năm trường
            -- ◄ Cờ bằng 1: ghi giá trị mới (rỗng thành NULL). Cờ bằng 0: gán lại giá trị đang có, tức là giữ nguyên.
            FullName=CASE WHEN @SetFullName=1 THEN NULLIF(LTRIM(RTRIM(@FullName)),N'') ELSE FullName END,
            PhoneNumber=CASE WHEN @SetPhoneNumber=1 THEN NULLIF(LTRIM(RTRIM(@PhoneNumber)),N'') ELSE PhoneNumber END,
            -- ◄ Ngày không có khoảng trắng để cắt nên ghi thẳng.
            DateOfBirth=CASE WHEN @SetDateOfBirth=1 THEN @DateOfBirth ELSE DateOfBirth END,
            Address=CASE WHEN @SetAddress=1 THEN NULLIF(LTRIM(RTRIM(@Address)),N'') ELSE Address END,
            AvatarUrl=CASE WHEN @SetAvatarUrl=1 THEN NULLIF(LTRIM(RTRIM(@AvatarUrl)),N'') ELSE AvatarUrl END,
            UpdatedAt=@Now WHERE UserId=@Id;    -- ◄ giới hạn đúng một hồ sơ
```

Nếu bỏ qua bước tạo dòng trống, lệnh `UPDATE` trên hồ sơ không tồn tại sẽ không sửa dòng nào và cũng không báo lỗi; người dùng tưởng đã lưu.

Hai người cùng sửa một hồ sơ thì chạy lần lượt nhờ khóa. Nếu cả hai cùng sửa một trường, giá trị của người sau thắng mà không có cảnh báo; các trường khác nhau thì không đè lên nhau vì cờ của chúng bằng 0.

### Dòng 111–128 — Chụp kết quả, `COMMIT` và khối bắt lỗi

```sql
        -- Chụp kết quả trước COMMIT để không trả AuthVersion của thay đổi khác.
        -- ◄ Đọc lại dữ liệu vừa ghi; khớp cột của @Result theo vị trí.
        INSERT @Result SELECT u.UserId,u.UserName,u.Email,p.FullName,p.PhoneNumber,p.DateOfBirth,
               p.Address,p.AvatarUrl,u.IsActivate,u.ActivatedAt,u.Privilege,u.Status,
               u.CreatedAt,u.UpdatedAt,u.LastLoginAt,p.CreatedAt AS ProfileCreatedAt,
               p.UpdatedAt AS ProfileUpdatedAt,u.AuthVersion,
               -- ◄ Cờ có mật khẩu nội bộ, không trả hash.
               CONVERT(BIT,CASE WHEN u.PasswordHash IS NULL THEN 0 ELSE 1 END) AS HasLocalPassword
        FROM dbo.Users AS u
        LEFT JOIN dbo.UserProfiles AS p ON p.UserId=u.UserId    -- ◄ tới đây chắc chắn đã có hồ sơ
        WHERE u.UserId=@Id;
        COMMIT;    -- ◄ ghi hẳn và nhả khóa ứng dụng
    END TRY
    BEGIN CATCH
        IF XACT_STATE()<>0 ROLLBACK;    -- ◄ còn giao dịch mở thì hủy hết thay đổi
        -- ◄ THROW trống phát lại lỗi gốc, giữ nguyên mã.
        THROW; -- Giữ mã lỗi gốc để backend xử lý đúng nguyên nhân.
    END CATCH;
    SELECT * FROM @Result;    -- ◄ chỉ tới đây khi đã COMMIT
END;
GO
```

### Dòng 130–147 — Lệnh chạy thử và tắt chốt an toàn

```sql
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
SET NOEXEC OFF;    -- ◄ tắt chế độ "chỉ biên dịch"
GO
```

Hai lệnh mẫu cho thấy cách dùng cờ: lệnh đầu sửa số điện thoại và địa chỉ; lệnh sau xóa ảnh bằng `@SetAvatarUrl=1` cùng `@AvatarUrl=NULL`. Nếu quên cờ, lệnh vẫn chạy thành công nhưng trường đó không đổi.

**Tóm tắt luồng chạy**
- `update_user_profile()` đổi mỗi trường thành cặp giá trị và cờ, rồi gọi `_call('profile', ...)`.
- Thủ tục mở giao dịch, xin khóa, tìm tài khoản theo ID hoặc email.
- Kiểm tra tên hiển thị và ngày sinh.
- Tạo hồ sơ trống nếu thiếu, cập nhật `Users` rồi `UserProfiles`.
- Chụp kết quả, `COMMIT`, trả một dòng 19 cột; có lỗi thì `ROLLBACK` và phát lại lỗi gốc.

**Lưu ý khi sửa tệp này**
- Thêm một trường hồ sơ phải sửa đủ: cột trong bảng, cặp tham số giá trị và cờ, dòng `CASE` trong `UPDATE`, `@Result` và câu `SELECT`, rồi khóa `'profile'` trong `PROCEDURES` và vòng lặp trong `update_user_profile()`.
- Đừng thêm việc đổi email hay mật khẩu vào đây: chúng có thủ tục riêng là `usp_User_ChangeEmail` và `usp_User_SetPassword`.
- Thủ tục không kiểm tra người gọi có quyền sửa hồ sơ đó hay không; phía Python phải tự kiểm tra.
