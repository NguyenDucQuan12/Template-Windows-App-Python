# Script SQL (1): tạo CSDL, các bảng, tài khoản quản trị đầu tiên, chạy tất cả

Nhóm script này dựng phần "khung chứa dữ liệu" của phần mềm: tạo cơ sở dữ liệu (CSDL) rỗng, tạo sáu bảng về tài khoản và đăng nhập cùng một bảng lưu thông báo của chuông, thêm sẵn một tài khoản Admin, và tạo bảng ghi nhận script bổ sung cho module Chatbot. Tệp cuối `99_run_all.sql` gọi lần lượt các tệp 00 đến 25 để cài một máy chủ mới bằng một lần nhấn F5. Phần mềm Python không tự chạy các tệp này; người quản trị mở chúng bằng SSMS (SQL Server Management Studio) hoặc chạy bằng `sqlcmd`.

| Tệp | Số dòng | Vai trò |
|---|---|---|
| [`docs/database/00_create_database.sql`](../database/00_create_database.sql) | 45 | Tạo CSDL rỗng |
| [`docs/database/01_table_users.sql`](../database/01_table_users.sql) | 107 | Bảng `Users`: tài khoản, mật khẩu đã băm, quyền, phiên bản xác thực |
| [`docs/database/02_table_user_profiles.sql`](../database/02_table_user_profiles.sql) | 66 | Bảng `UserProfiles`: hồ sơ cá nhân, quan hệ 1–1 với `Users` |
| [`docs/database/03_table_auth_sessions.sql`](../database/03_table_auth_sessions.sql) | 99 | Bảng `AuthSessions`: phiên "ghi nhớ đăng nhập", cùng 3 chỉ mục |
| [`docs/database/04_table_user_otp.sql`](../database/04_table_user_otp.sql) | 68 | Bảng `UserOTP`: mã xác minh dùng một lần |
| [`docs/database/05_table_user_external_login.sql`](../database/05_table_user_external_login.sql) | 88 | Bảng `UserExternalLogin`: liên kết với Google/Facebook |
| [`docs/database/06_seed_admin_user.sql`](../database/06_seed_admin_user.sql) | 107 | Thêm tài khoản Admin đầu tiên (tùy chọn) |
| [`docs/database/07_table_auth_session_activity.sql`](../database/07_table_auth_session_activity.sql) | 64 | Bảng `AuthSessionActivity`: lần hoạt động gần nhất của từng phiên, để biết phiên nào đang mở phần mềm |
| [`docs/database/08_table_user_notifications.sql`](../database/08_table_user_notifications.sql) | 95 | Bảng `UserNotifications`: thông báo của chuông theo từng tài khoản, giữ tối đa 30 ngày |
| [`docs/database/40_table_app_schema_migrations.sql`](../database/40_table_app_schema_migrations.sql) | 49 | Bảng `AppSchemaMigrations`: script bổ sung nào đã chạy (module Chatbot) |
| [`docs/database/99_run_all.sql`](../database/99_run_all.sql) | 93 | Chạy 00 → 25 theo đúng thứ tự trong SQLCMD Mode |

> Số dòng trong tài liệu khớp với mã nguồn ngày 2026-12-26. Sau khi sửa mã, chạy
> `python docs/giai_thich_ma_nguon/kiem_tra_tai_lieu.py` để biết đoạn nào đã lệch.

Quy ước đọc: trong khối mã, phần sau dấu `-- ◄` là lời giải thích của tài liệu, không có trong tệp nguồn. Chú thích `--` thường là chú thích gốc của tác giả. Khi nhắc tới procedure, tài liệu dùng số đầu tên tệp cho gọn: "procedure 12" là procedure trong `12_proc_user_register_local.sql`.

**Quan hệ giữa các bảng**

| Bảng | Khóa chính | Trỏ tới `Users`? | Xóa tài khoản thì |
|---|---|---|---|
| `Users` | `UserId` | là bảng gốc | mất dòng tài khoản |
| `UserProfiles` | `UserId` | có, tối đa 1 hồ sơ mỗi tài khoản | hồ sơ tự xóa |
| `AuthSessions` | `SessionId` | có, nhiều phiên mỗi tài khoản | mọi phiên tự xóa |
| `AuthSessionActivity` | `SessionId` | không; trỏ tới `AuthSessions`, tối đa 1 dòng mỗi phiên | dòng nhịp tự xóa theo phiên |
| `UserOTP` | `UserId` + `Purpose` | có, một mã cho mỗi mục đích | mọi mã tự xóa |
| `UserExternalLogin` | `Provider` + `ProviderUserId` | có, có thể gồm cả Google lẫn Facebook | mọi liên kết tự xóa |
| `UserNotifications` | `NotificationId` | có, nhiều thông báo mỗi tài khoản | mọi thông báo tự xóa |
| `AppSchemaMigrations` | `MigrationId` | không | không ảnh hưởng |

Sơ đồ đầy đủ và các luồng đăng nhập nằm ở [`docs/HUONG_DAN_CO_SO_DU_LIEU.md`](../HUONG_DAN_CO_SO_DU_LIEU.md).

---

## `docs/database/00_create_database.sql`

**Vai trò.** Tạo CSDL rỗng, mặc định tên `DucQuanApp`. Người quản trị chạy tệp này đầu tiên, hoặc `99_run_all.sql` gọi nó ở dòng 46. Tệp không cần bảng nào có trước, chỉ cần tài khoản có quyền tạo CSDL (`sysadmin` hoặc `dbcreator`).

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–14 | Mục đích, cách chạy, điều kiện |
| Chuyển vào `master` | 15–17 | Đứng ở CSDL chắc chắn tồn tại |
| Tham số, `SESSION_CONTEXT` | 19–31 | Xác định tên CSDL cần tạo và chặn tên rỗng |
| Tạo CSDL | 33–41 | Chưa có thì tạo, có rồi thì bỏ qua |
| Nhắc bước tiếp theo | 43–45 | Chú thích hướng dẫn `USE` |

### Dòng 1–14 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 00_create_database.sql
   Mục đích   : Tạo CSDL rỗng cho phần mềm (mặc định tên DucQuanApp).
   Khi nào chạy: ĐẦU TIÊN, một lần khi cài máy chủ mới.
   Chạy lại được không: CÓ - nếu CSDL đã tồn tại thì chỉ in thông báo, không tạo lại,
                không xóa dữ liệu.
   Phụ thuộc  : không. Cần quyền CREATE DATABASE (vd: sysadmin / dbcreator).
   Cách chạy  : SSMS > New Query (đang ở bất kỳ CSDL nào) > sửa @DatabaseName > F5.
                Sau đó CHỌN CSDL vừa tạo ở ô "Available Databases" (hoặc chạy
                USE [DucQuanApp];) rồi mới chạy các tệp 01_..., 02_...
   Ghi chú    : CREATE DATABASE không nhận biến -> dùng SQL động với QUOTENAME()
                để tên CSDL được đặt trong [] an toàn.
                Tệp dữ liệu/log dùng thư mục mặc định của SQL Server.
   ============================================================================= */
```

Khối `/* ... */` là chú thích nhiều dòng, SQL Server bỏ qua. Ba điều cần nhớ:

- **Khi nào dùng**: một lần, lúc cài máy chủ mới. Chạy lại an toàn vì CSDL đã có thì tệp chỉ in thông báo.
- **Sau khi chạy**: cửa sổ truy vấn vẫn đang ở `master`. Phải chọn CSDL vừa tạo rồi mới chạy tệp 01.
- **Tên CSDL** phải trùng với tên trong cấu hình kết nối của phần mềm, nếu không phần mềm sẽ không tìm thấy dữ liệu.

### Dòng 15–17 — Đứng ở `master`, tắt thông báo đếm dòng

```sql
USE master;                                   -- ◄ chuyển sang CSDL hệ thống luôn có sẵn, vì CSDL đích có thể chưa tồn tại
GO                                            -- ◄ kết thúc batch thứ nhất
SET NOCOUNT ON;                               -- ◄ tắt dòng "(n rows affected)" để cửa sổ kết quả chỉ còn thông báo của script
```

**`GO` và batch.** `GO` không phải lệnh T-SQL. SSMS và `sqlcmd` dùng nó làm dấu cắt: phần nằm giữa hai `GO` là một *batch*, được gửi tới SQL Server và biên dịch riêng. Hai hệ quả sẽ gặp suốt tài liệu này:

- Biến khai báo bằng `DECLARE` chỉ sống trong một batch, qua `GO` là mất.
- Lỗi làm dừng một batch không ngăn SSMS gửi batch kế tiếp.

`SET NOCOUNT ON` là thiết lập của phiên kết nối, nên vẫn còn hiệu lực sau `GO`.

### Dòng 19–31 — Xác định tên CSDL cần tạo

```sql
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ giá trị mặc định khi chạy riêng tệp này
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL cần tạo (phải trùng cấu hình kết nối của phần mềm)
-- =====================================================================================

-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT).
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ khác NULL nghĩa là 99_run_all.sql đã ghi sẵn tên CSDL đích vào phiên này
    -- ◄ giá trị lấy ra có kiểu sql_variant nên phải đổi về sysname
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));

-- ◄ cắt khoảng trắng hai đầu; chuỗi rỗng được NULLIF đổi thành NULL, nên một phép thử bắt cả NULL lẫn rỗng
IF NULLIF(LTRIM(RTRIM(@DatabaseName)), N'') IS NULL
BEGIN
    RAISERROR(N'@DatabaseName không được rỗng.', 16, 1);  -- ◄ mức 16 = lỗi do người dùng sửa được; SSMS hiện chữ đỏ
    RETURN;                                   -- ◄ RAISERROR không tự dừng batch, nên phải RETURN để không chạy xuống phần tạo CSDL
END;
```

- **`sysname`** là kiểu có sẵn của SQL Server cho tên đối tượng, tương đương `nvarchar(128)` không nhận NULL. Dùng nó để biến chứa vừa mọi tên hợp lệ.
- **Tiền tố `N'...'`** đánh dấu chuỗi Unicode. Thiếu `N`, chữ tiếng Việt có dấu có thể biến thành dấu `?`.
- **`SESSION_CONTEXT`** là một "từ điển" gắn với phiên kết nối (có từ SQL Server 2016). Khác với biến, giá trị trong đó sống qua `GO`. Nhờ vậy `99_run_all.sql` ghi tên CSDL một lần (dòng 42 của tệp đó) và mọi tệp con đọc lại được.
- **`RAISERROR(thông báo, mức, trạng thái)`** phát lỗi. Số `1` cuối chỉ là mã trạng thái tự đặt, ở đây không mang nghĩa gì.

### Dòng 33–41 — Tạo CSDL nếu chưa có

```sql
IF DB_ID(@DatabaseName) IS NULL               -- ◄ DB_ID trả NULL khi không có CSDL nào mang tên này
BEGIN
    -- ◄ ghép câu lệnh thành chuỗi vì CREATE DATABASE không nhận biến làm tên
    DECLARE @Sql nvarchar(max) = N'CREATE DATABASE ' + QUOTENAME(@DatabaseName) + N';';
    EXEC sys.sp_executesql @Sql;              -- ◄ chạy chuỗi vừa ghép (SQL động)
    PRINT N'Đã tạo CSDL [' + @DatabaseName + N'].';  -- ◄ thông báo ở thẻ Messages
END
ELSE
    PRINT N'CSDL [' + @DatabaseName + N'] đã tồn tại - bỏ qua.';  -- ◄ đã có thì không đụng tới dữ liệu, nhờ vậy chạy lại an toàn
GO
```

**`QUOTENAME()`** bọc tên trong `[ ]` và nhân đôi dấu `]` nằm trong tên. Ví dụ `My App` thành `[My App]`. Không có nó, tên có dấu cách làm lệnh sai cú pháp, còn tên chứa mã độc có thể chèn thêm lệnh khác.

**`sys.sp_executesql`** là procedure hệ thống chạy một chuỗi Unicode như câu lệnh T-SQL. Lệnh `CREATE DATABASE` ở đây không nêu vị trí tệp, nên dữ liệu và nhật ký nằm trong thư mục mặc định của SQL Server.

### Dòng 43–45 — Nhắc bước tiếp theo

```sql
/* Bước tiếp theo: chuyển vào CSDL vừa tạo (USE không nhận biến, sửa tên nếu khác):
USE [DucQuanApp];
*/
```

Đây chỉ là chú thích, không chạy. Lệnh `USE` cũng không nhận biến nên tệp không thể tự chuyển vào CSDL có tên nằm trong `@DatabaseName`.

**Tóm tắt luồng chạy**
- Chuyển vào `master`.
- Lấy tên CSDL từ khối tham số, hoặc từ `SESSION_CONTEXT` khi chạy qua `99_run_all.sql`.
- Tên rỗng: báo lỗi và dừng.
- Chưa có CSDL: ghép và chạy `CREATE DATABASE`. Có rồi: chỉ in thông báo.

**Lưu ý khi sửa tệp này**
- Đổi tên CSDL thì đổi cả tham số `@DatabaseName` của các tệp khác, hoặc chạy qua `99_run_all.sql` để chỉ đổi một chỗ.
- Muốn chỉ định thư mục hay kích thước tệp dữ liệu thì thêm vào chuỗi `@Sql` ở dòng 35.

---

## `docs/database/01_table_users.sql`

**Vai trò.** Tạo bảng `dbo.Users`, bảng gốc của mọi thứ liên quan tới tài khoản. Tệp chạy ngay sau tệp 00 và trước các tệp 02–05, vì bốn bảng kia có khóa ngoại trỏ về đây. Hầu hết procedure 10–25 đọc hoặc ghi bảng này; `src/services/database_service.py` cũng truy vấn thẳng nó ở một số hàm về phiên và quyền.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–14 | Mục đích, điều kiện, cảnh báo đổi tên |
| Mở đầu chung | 15–38 | Tham số, chốt an toàn, thiết lập phiên |
| Bảng `dbo.Users` | 40–75 | 13 cột, khóa chính, ràng buộc email duy nhất |
| `UQ_Email` dự phòng | 77–89 | Bổ sung ràng buộc cho bảng của bản cũ |
| Xóa `UX_Users_Email` | 91–103 | Dọn chỉ mục thừa của bản cũ |
| Tắt chốt | 105–107 | Trả cửa sổ truy vấn về bình thường |

### Dòng 1–14 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 01_table_users.sql
   Đối tượng  : bảng dbo.Users + ràng buộc UQ_Email (dự phòng); xóa chỉ mục thừa UX_Users_Email (CSDL cũ)
   Mục đích   : Bảng thông tin đăng nhập: UserId (16 ký tự HEX), email, hash/salt mật khẩu,
                trạng thái kích hoạt, quyền (Privilege), AuthVersion (tăng mỗi khi thông tin
                xác thực thay đổi để vô hiệu hóa phiên cũ)...
   Khi nào chạy: sau 00_create_database.sql, trước mọi bảng khác (các bảng khác có FK tới Users).
   Chạy lại được không: CÓ - bảng/ràng buộc/chỉ mục đã có thì bỏ qua (KHÔNG sửa bảng cũ:
                nếu bảng cũ khác cấu trúc, tệp này không tự đổi).
   Phụ thuộc  : 00_create_database.sql.
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   LƯU Ý      : KHÔNG đổi tên bảng/cột/ràng buộc/chỉ mục - mã nguồn và check_sql_conflicts.py
                dựa vào các tên này.
   ============================================================================= */
```

Chạy lại tệp an toàn, nhưng "an toàn" ở đây nghĩa là **bỏ qua**, không phải **nâng cấp**. Nếu CSDL đã có bảng `Users` thiếu cột thì tệp vẫn chỉ in "đã tồn tại". Muốn thêm cột cho CSDL đang dùng, phải viết lệnh `ALTER TABLE` riêng.

Tên bảng, cột, ràng buộc không được đổi vì mã Python, các procedure và công cụ `check_sql_conflicts.py` (trong `.claude/skills/python-windows-app-template/scripts/`) dựa vào chúng.

<a id="mo-dau-chung"></a>

### Dòng 15–38 — Phần mở đầu chung: tham số, chốt an toàn, thiết lập phiên

```sql
-- ◄ lệnh chuyển CSDL, để sẵn trong chú thích cho ai muốn dùng
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;                               -- ◄ tắt dòng "(n rows affected)"
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL mà tệp này được phép chạy vào
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ có giá trị khi tệp được gọi từ 99_run_all.sql
    -- ◄ ưu tiên tên do 99_run_all.sql truyền xuống, bỏ qua giá trị ở dòng 19
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                 -- ◄ DB_NAME() là CSDL đang chọn ở cửa sổ truy vấn; <> nghĩa là khác
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();   -- ◄ cất vào biến vì RAISERROR không nhận lời gọi hàm làm tham số
    -- ◄ hai %s lần lượt được thay bằng CSDL đang chọn và CSDL đích; WITH NOWAIT đẩy thông báo ra ngay
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                            -- ◄ khóa phần còn lại của tệp: SQL Server chỉ biên dịch, không thực thi
END
GO                                            -- ◄ hết batch: @DatabaseName mất, nhưng NOEXEC vẫn còn hiệu lực
SET ANSI_NULLS ON;                            -- ◄ so sánh với NULL theo chuẩn SQL: cột = NULL không bao giờ đúng, phải viết IS NULL
GO
SET QUOTED_IDENTIFIER ON;                     -- ◄ dấu " dùng để bao tên đối tượng, không phải bao chuỗi
GO
```

Đoạn này lặp lại gần như y hệt ở các tệp 02–05 và 40 (tệp 40 không có hai lệnh `SET` cuối). Nó giải quyết một lỗi hay gặp: mở SSMS, quên đổi ô "Available Databases" khỏi `master`, nhấn F5 và tạo nhầm bảng vào CSDL hệ thống.

**Vì sao dùng `SET NOEXEC ON` mà không dùng `RETURN`.** `RETURN` chỉ thoát batch hiện tại, còn các batch sau `GO` vẫn chạy. `SET NOEXEC ON` là thiết lập của phiên nên khóa được mọi batch phía sau. Riêng lệnh `SET NOEXEC OFF` vẫn được SQL Server chấp nhận, nên cuối tệp mở khóa được.

**`ANSI_NULLS` và `QUOTED_IDENTIFIER`** phải bật khi tạo hoặc ghi vào bảng có *chỉ mục có lọc* (bảng `AuthSessions` ở tệp 03 có hai cái). SSMS bật sẵn cả hai; `sqlcmd` mặc định tắt `QUOTED_IDENTIFIER`, nên tệp đặt rõ ràng để chạy bằng cách nào cũng như nhau.

### Dòng 40–75 — Tạo bảng `dbo.Users`

```sql
-- 1. Bảng Users
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL      -- ◄ OBJECT_ID(tên, 'U') trả NULL nếu chưa có bảng (U = user table) mang tên này
BEGIN
    CREATE TABLE dbo.Users
    (
        UserId VARCHAR(16) NOT NULL,          -- ◄ mã tài khoản 16 ký tự HEX; chỉ có 0-9, A-F nên VARCHAR (1 byte/ký tự) là đủ
        UserName NVARCHAR(200) NOT NULL,      -- ◄ tên hiển thị; NVARCHAR lưu được tiếng Việt có dấu
        Email NVARCHAR(320) NOT NULL,         -- ◄ email đăng nhập; 320 = 64 (tên) + 1 (@) + 255 (tên miền)
        -- OAuth chưa đặt mật khẩu nội bộ: cả hai cột có thể NULL.
        -- Hash tự chứa salt/tham số thì PasswordSalt có thể NULL.
        PasswordHash NVARCHAR(500) NULL,      -- ◄ mật khẩu đã băm scrypt dạng HEX; NULL = tài khoản chỉ đăng nhập bằng Google/Facebook
        PasswordSalt NVARCHAR(500) NULL,      -- ◄ chuỗi ngẫu nhiên trộn vào mật khẩu trước khi băm, mỗi tài khoản một chuỗi
        IsActivate BIT NOT NULL               -- ◄ 1 = được phép đăng nhập; 0 = chưa duyệt hoặc bị khóa
            CONSTRAINT DF_Users_IsActive DEFAULT (0),  -- ◄ mặc định 0: tài khoản mới phải được kích hoạt mới dùng được
        ActivatedAt DATETIME2(7) NULL,        -- ◄ lần kích hoạt đầu tiên; NULL = chưa từng kích hoạt
        Privilege NVARCHAR(50) NOT NULL       -- ◄ quyền: Admin / User / Guest
            CONSTRAINT DF_Users_Privilege DEFAULT (N'User'),  -- ◄ mặc định là quyền thường, không bao giờ mặc định Admin
        Status NVARCHAR(50) NULL,             -- ◄ ghi chú phụ, không dùng để quyết định cho đăng nhập hay không

        CreatedAt DATETIME2(7) NOT NULL
            CONSTRAINT DF_Users_CreatedAt DEFAULT SYSUTCDATETIME(),  -- ◄ giờ UTC của máy chủ SQL lúc thêm dòng
        UpdatedAt DATETIME2(7) NOT NULL
            -- ◄ DEFAULT chỉ áp dụng khi INSERT; lúc UPDATE thì procedure phải tự ghi cột này
            CONSTRAINT DF_Users_UpdatedAt DEFAULT SYSUTCDATETIME(),
        LastLoginAt DATETIME2(7) NULL,        -- ◄ NULL = chưa đăng nhập lần nào
        AuthVersion INT NOT NULL              -- ◄ số phiên bản của thông tin xác thực; tăng lên là mọi phiên cũ hết hiệu lực
            CONSTRAINT DF_Users_AuthVersion DEFAULT (1),  -- ◄ tài khoản mới bắt đầu từ 1

        -- Khóa chính
        CONSTRAINT PK_Users PRIMARY KEY (UserId),  -- ◄ mỗi UserId chỉ có một dòng; bảng được sắp vật lý theo cột này
        CONSTRAINT UQ_Users_Email UNIQUE (Email)  -- ◄ hai tài khoản không thể trùng email; đồng thời sinh chỉ mục trên Email
    );
    PRINT N'Đã tạo bảng dbo.Users.';
END
ELSE
    PRINT N'Bảng dbo.Users đã tồn tại - bỏ qua.';  -- ◄ có bảng rồi thì giữ nguyên, kể cả khi cấu trúc cũ khác
GO
```

**`CONSTRAINT tên ...`** đặt tên cho một ràng buộc. Nếu không đặt, SQL Server tự sinh tên ngẫu nhiên, khác nhau ở mỗi máy và khó xóa bằng script. Quy ước ở đây: `PK_` khóa chính, `UQ_` duy nhất, `DF_` giá trị mặc định, `FK_` khóa ngoại, `CK_` kiểm tra điều kiện.

**Vì sao chọn các kiểu này**

- `VARCHAR(16)` cho `UserId`: procedure 12 (dòng 121) và 13 (dòng 203) sinh 8 byte ngẫu nhiên rồi đổi thành 16 ký tự HEX. Mã ngẫu nhiên không lộ số lượng tài khoản như số tăng dần. Đổi lại, dòng mới chèn vào vị trí bất kỳ trong bảng thay vì cuối bảng; với vài nghìn tài khoản thì không đáng kể.
- `BIT` cho `IsActivate`: chỉ nhận 0, 1 (hoặc NULL, nhưng cột cấm NULL). Trong Python, pyodbc trả về `False`/`True`.
- `DATETIME2(7)`: thời gian chính xác tới 100 nano giây, tốn 8 byte. Kiểu này **không lưu múi giờ**, nên dự án quy ước mọi cột thời gian là UTC và luôn dùng `SYSUTCDATETIME()`. Phía Python phải gắn múi giờ UTC trước khi hiển thị.

**`AuthVersion` hoạt động thế nào.** Mỗi phiên trong `AuthSessions` chép lại `AuthVersion` lúc đăng nhập. Khi kiểm tra phiên, hàm `get_user_by_session` đòi hai số bằng nhau. Đổi mật khẩu làm số ở `Users` tăng từ 1 lên 2, vậy là mọi phiên mang số 1 bị từ chối ngay, không cần tìm và xóa từng phiên.

**Ràng buộc và chỉ mục**

| Tên | Chặn lỗi gì | Tăng tốc truy vấn nào |
|---|---|---|
| `PK_Users` | Trùng hoặc thiếu `UserId`. Là lớp chặn cuối nếu mã ngẫu nhiên trùng nhau | Tìm theo `UserId` (`WHERE u.UserId=@UserId`) và `JOIN` với các bảng con |
| `UQ_Users_Email` | Hai tài khoản cùng email, kể cả khi có nơi ghi thẳng vào bảng mà quên kiểm tra | Tìm khi so trực tiếp `Email = ...`, như dòng 61 của tệp 06 |
| `DF_Users_*` | Quên truyền giá trị cho cột bắt buộc | Không |

Các procedure tìm email bằng `LOWER(LTRIM(RTRIM(Email))) = ...`. Khi cột bị bọc trong hàm, SQL Server không nhảy thẳng tới dòng cần tìm được mà phải quét cả chỉ mục. Kết quả vẫn đúng, chỉ chậm dần khi bảng rất lớn.

Bảng không có ràng buộc `CHECK` cho `Privilege`. Việc chặn quyền gõ sai nằm ở Python: `change_role_user` chỉ nhận giá trị trong `LIST_PERMISSION` (`src/utils/constants.py` dòng 129).

**Cột nào do ai ghi**

| Cột | Nơi ghi | Nơi đọc chính |
|---|---|---|
| `UserId` | 06, 12, 13 (chỉ lúc tạo) | hầu hết procedure |
| `UserName` | 06, 12, 13, 14 | 10, 11 |
| `Email` | 06, 12, 13, 20 | 10, 11, 21 và mọi chỗ tìm theo email |
| `PasswordHash`, `PasswordSalt` | 06, 12, 23; procedure 13 ghi NULL | 21; các procedure khác chỉ trả cờ `HasLocalPassword` |
| `IsActivate` | 12, 13 ghi 0; 06, 18 ghi 1; 24 ghi 0 | 13, 16, 17, 20–25, 41 |
| `ActivatedAt` | 06, 18 (giữ lần đầu nhờ `COALESCE`) | 10, 11 |
| `Privilege` | 06, 12, 13; đổi quyền bằng hàm Python `change_role_user` | 10, 11, 13, 41 |
| `Status` | 06, 12, 13 (NULL), 19 | 10, 11 |
| `CreatedAt` | 12, 13 truyền giá trị; 06 dùng mặc định | 11 sắp xếp theo cột này |
| `UpdatedAt` | 12–14, 16–20, 23–25 | 10, 11 |
| `LastLoginAt` | 13, 22, 25 | 10, 11 |
| `AuthVersion` | tăng 1 ở 16, 17, 18, 20, 23, 24 và ở hàm `change_role_user`, `revoke_all_sessions_by_email` | 21, 22, 23, 41, `get_user_by_session`, `verify_and_consume_otp` |

Procedure 15 xóa cả dòng (dòng 104 của tệp đó).

### Dòng 77–89 — Bổ sung `UQ_Email` cho bảng của bản cũ

```sql
-- 2. (Dự phòng) Bảng Users tạo từ bản cũ mà QUÊN ràng buộc duy nhất cho Email:
--    chỉ thêm UQ_Email khi chưa có UQ_Users_Email lẫn UQ_Email. Bảng tạo ở bước 1 đã có
--    UQ_Users_Email nên bước này sẽ bỏ qua.
IF NOT EXISTS (SELECT 1 FROM sys.key_constraints  -- ◄ sys.key_constraints là bảng hệ thống liệt kê khóa chính và ràng buộc duy nhất
               WHERE parent_object_id = OBJECT_ID(N'dbo.Users')
                 -- ◄ UQ = ràng buộc duy nhất; tìm cả tên mới lẫn tên dự phòng
                 AND type = 'UQ' AND name IN (N'UQ_Users_Email', N'UQ_Email'))
BEGIN
    -- Thêm ràng buộc cho bảng nếu quên lúc tạo
    ALTER TABLE dbo.Users                     -- ◄ sửa bảng đang có, không đụng tới dữ liệu
    ADD CONSTRAINT UQ_Email UNIQUE (Email);   -- ◄ thêm quy tắc email không trùng, giống dòng 69
    PRINT N'Đã thêm ràng buộc UQ_Email.';
END
GO
```

`IF NOT EXISTS (SELECT 1 ...)` là cách hỏi "có dòng nào khớp không"; số `1` chỉ để giữ chỗ. CSDL tạo mới luôn bỏ qua bước này vì đã có `UQ_Users_Email`.

Nếu bảng cũ đang chứa hai dòng cùng email, lệnh `ALTER TABLE` sẽ báo lỗi và không thêm ràng buộc. Khi đó phải xử lý dòng trùng rồi chạy lại. Việc kiểm tra chỉ dựa vào **tên**: nếu bảng cũ có ràng buộc duy nhất trên `Email` nhưng mang tên khác, bước này sẽ thêm một ràng buộc thứ hai cùng tác dụng.

### Dòng 91–103 — Xóa chỉ mục thừa `UX_Users_Email`

```sql
-- 3. Ràng buộc UNIQUE ở trên đã tự tạo một chỉ mục duy nhất trên Email (dùng cho tìm kiếm theo
--    email). Bản cũ tạo thêm chỉ mục UX_Users_Email trên cùng cột -> trùng chức năng, tốn thêm dung
--    lượng và mỗi lần ghi. Xóa nó nếu CSDL cũ còn, CHỈ KHI đã có ràng buộc UNIQUE thay thế.
IF EXISTS (SELECT 1 FROM sys.indexes          -- ◄ sys.indexes liệt kê mọi chỉ mục; tìm đúng chỉ mục thừa của bản cũ
           WHERE object_id = OBJECT_ID(N'dbo.Users') AND name = N'UX_Users_Email')
   AND EXISTS (SELECT 1 FROM sys.key_constraints  -- ◄ và phải có sẵn ràng buộc thay thế thì mới được xóa
               WHERE parent_object_id = OBJECT_ID(N'dbo.Users')
                 AND type = 'UQ' AND name IN (N'UQ_Users_Email', N'UQ_Email'))
BEGIN
    DROP INDEX UX_Users_Email ON dbo.Users;   -- ◄ bỏ chỉ mục; dữ liệu trong bảng không đổi
    PRINT N'Đã xóa chỉ mục thừa UX_Users_Email (đã có ràng buộc UNIQUE trên Email).';
END
GO
```

*Chỉ mục* giống mục lục cuối sách: tìm nhanh hơn, nhưng mỗi lần thêm hoặc sửa dòng phải cập nhật cả mục lục. Hai mục lục giống nhau trên cùng cột chỉ tốn chỗ và làm chậm lúc ghi. Điều kiện thứ hai (dòng 96–98) đảm bảo không có lúc nào cột `Email` mất lớp chặn trùng.

### Dòng 105–107 — Tắt chốt an toàn

```sql
-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                               -- ◄ chạy bình thường trở lại; nếu chốt chưa từng bật thì lệnh này vô hại
GO
```

Thiếu dòng này, sau một lần chọn sai CSDL, mọi lệnh bạn gõ tiếp trong cùng cửa sổ sẽ báo hoàn thành mà thực ra không chạy.

**Tóm tắt luồng chạy**
- Xác định CSDL đích; đang ở sai CSDL thì báo lỗi và khóa phần còn lại.
- Chưa có bảng thì tạo với đủ ràng buộc.
- Bảng cũ thiếu ràng buộc duy nhất trên email thì bổ sung.
- Còn chỉ mục thừa của bản cũ thì xóa.
- Mở khóa cửa sổ truy vấn.

**Lưu ý khi sửa tệp này**
- Thêm cột vào `CREATE TABLE` chỉ có tác dụng với CSDL mới. CSDL đang chạy cần thêm một bước `ALTER TABLE ... ADD` có kiểm tra tồn tại, viết theo kiểu dòng 80–88.
- Cột mới có `NOT NULL` phải kèm `DEFAULT`, nếu không lệnh thêm cột sẽ lỗi khi bảng đã có dữ liệu.
- Đổi độ dài cột thì phải đổi cả kiểu tham số trong procedure và giới hạn kiểm tra ở `database_service.py`.

---

## `docs/database/02_table_user_profiles.sql`

**Vai trò.** Tạo bảng `dbo.UserProfiles` chứa thông tin cá nhân, tách khỏi thông tin đăng nhập ở `Users`. Chạy sau tệp 01. Procedure 12 và 13 tạo hồ sơ cùng lúc với tài khoản, procedure 14 cập nhật, còn các procedure trả thông tin tài khoản thì `LEFT JOIN` để lấy họ tên, số điện thoại.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–10 | Mục đích, điều kiện |
| Mở đầu chung | 11–34 | Tham số, chốt an toàn |
| Bảng `dbo.UserProfiles` | 36–62 | 8 cột, khóa chính, khóa ngoại |
| Tắt chốt | 64–66 | Mở khóa cửa sổ truy vấn |

### Dòng 1–10 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 02_table_user_profiles.sql   (README cũ mục 2.2)
   Đối tượng  : bảng dbo.UserProfiles
   Mục đích   : Hồ sơ cá nhân (họ tên, SĐT, ngày sinh, địa chỉ, ảnh đại diện), quan hệ 1-1 với
                Users. Xóa người dùng ở Users sẽ tự xóa hồ sơ (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql.
   Chạy lại được không: CÓ - bảng đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 01_table_users.sql (FK tới dbo.Users).
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
```

Quan hệ 1–1 nghĩa là mỗi tài khoản có nhiều nhất một hồ sơ. Tách hai bảng giúp truy vấn xác thực chỉ đụng tới `Users`, và dữ liệu cá nhân có thể được phân quyền riêng nếu cần. Chạy lại tệp an toàn: bảng đã có thì bỏ qua.

### Dòng 11–34 — Phần mở đầu chung

```sql
-- ◄ tùy chọn: bỏ dấu chú thích nếu muốn tệp tự chuyển vào CSDL
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;                               -- ◄ tắt thông báo "(n rows affected)"
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL mà tệp này được phép chạy vào; chạy riêng tệp thì sửa ở đây
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ đang chạy qua 99_run_all.sql: lấy tên CSDL do tệp đó truyền xuống
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                 -- ◄ chốt an toàn: CSDL đang chọn không phải CSDL đích
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();   -- ◄ RAISERROR chỉ nhận biến, không nhận lời gọi hàm, nên cất tên vào biến
    -- ◄ báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                            -- ◄ từ đây các lệnh chỉ được biên dịch, không chạy, kể cả sau GO
END
GO
SET ANSI_NULLS ON;                            -- ◄ so sánh với NULL theo chuẩn SQL
GO
SET QUOTED_IDENTIFIER ON;                     -- ◄ dấu " bao tên đối tượng; chỉ mục có lọc bắt buộc bật
GO
```

Giải thích đầy đủ từng lệnh ở [`01_table_users.sql`, dòng 15–38](#mo-dau-chung).

### Dòng 36–62 — Tạo bảng `dbo.UserProfiles`

```sql
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL      -- ◄ bảng cha chưa có thì khóa ngoại không tạo được
    -- ◄ báo lỗi dễ hiểu thay cho lỗi khó đọc của SQL Server; các nhánh ELSE phía dưới bị bỏ qua
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.UserProfiles', N'U') IS NULL  -- ◄ có bảng cha và chưa có bảng hồ sơ thì mới tạo
BEGIN
    CREATE TABLE dbo.UserProfiles
    (
        UserId VARCHAR(16) NOT NULL,          -- ◄ trùng kiểu với Users.UserId, bắt buộc để làm khóa ngoại
        FullName NVARCHAR(200) NULL,          -- ◄ họ tên thật, khác với UserName là tên hiển thị
        PhoneNumber NVARCHAR(30) NULL,        -- ◄ lưu dạng chữ để giữ số 0 đầu và dấu +; kiểu số sẽ làm mất chúng
        DateOfBirth DATE NULL,                -- ◄ chỉ có ngày, không kèm giờ nên không bị lệch ngày do múi giờ
        Address NVARCHAR(500) NULL,           -- ◄ địa chỉ, tối đa 500 ký tự
        AvatarUrl NVARCHAR(2048) NULL,        -- ◄ đường dẫn ảnh đại diện; chỉ lưu liên kết, không lưu ảnh
        CreatedAt DATETIME2(7) NOT NULL
            -- ◄ giờ UTC lúc tạo hồ sơ
            CONSTRAINT DF_UserProfiles_CreatedAt DEFAULT SYSUTCDATETIME(),
        UpdatedAt DATETIME2(7) NOT NULL
            -- ◄ giờ UTC; các lần sửa sau do procedure 14 ghi
            CONSTRAINT DF_UserProfiles_UpdatedAt DEFAULT SYSUTCDATETIME(),
        -- Khóa chính
        CONSTRAINT PK_UserProfiles PRIMARY KEY (UserId),  -- ◄ mỗi tài khoản tối đa một hồ sơ, đây là thứ tạo ra quan hệ 1–1
        -- Khóa ngoại và quy tắc xóa: Xóa người dùng ở Users sẽ tự động xóa hồ sơ tương ứng ở UserProfiles
        CONSTRAINT FK_UserProfiles_Users FOREIGN KEY (UserId)  -- ◄ khóa ngoại: UserId phải tồn tại trong Users
            REFERENCES dbo.Users (UserId) ON DELETE CASCADE  -- ◄ xóa tài khoản thì SQL Server tự xóa hồ sơ theo
    );
    PRINT N'Đã tạo bảng dbo.UserProfiles.';
END
ELSE
    PRINT N'Bảng dbo.UserProfiles đã tồn tại - bỏ qua.';  -- ◄ có rồi thì không thay đổi gì
GO
```

**`FOREIGN KEY` (khóa ngoại)** buộc giá trị ở bảng con phải có mặt ở bảng cha. Nó chặn hai lỗi: thêm hồ sơ cho tài khoản không tồn tại, và để lại hồ sơ "mồ côi" sau khi xóa tài khoản. `ON DELETE CASCADE` chọn cách xử lý lúc xóa: xóa luôn dòng con. Nhờ vậy procedure 15 chỉ cần một lệnh `DELETE dbo.Users`.

Các cột thông tin đều cho phép `NULL` vì người dùng có thể bổ sung sau. Bảng không chặn ngày sinh ở tương lai; việc đó do procedure 12, 13, 14 làm (lỗi 51108).

**Ràng buộc và chỉ mục.** `PK_UserProfiles` sinh chỉ mục trên `UserId`, phục vụ đúng phép ghép `p.UserId = u.UserId` mà các procedure dùng, nên bảng không cần thêm chỉ mục nào.

**Ai ghi, ai đọc**

| Procedure | Thao tác |
|---|---|
| 12 (dòng 134), 13 (dòng 222), script 06 (dòng 94) | Thêm hồ sơ cùng giao dịch với tài khoản |
| 14 (dòng 101–110) | Chưa có hồ sơ thì tạo dòng trống, rồi cập nhật các trường được yêu cầu |
| 15 | Xóa gián tiếp qua `ON DELETE CASCADE` |
| 10, 11, 12, 13, 14, 17–20, 22–24 | Đọc bằng `LEFT JOIN`: tài khoản chưa có hồ sơ vẫn hiện, các cột hồ sơ là NULL |

### Dòng 64–66 — Tắt chốt an toàn

```sql
-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                               -- ◄ mở khóa để cửa sổ truy vấn dùng tiếp bình thường
GO
```

**Tóm tắt luồng chạy**
- Kiểm tra đúng CSDL.
- Chưa có `Users`: báo lỗi, không tạo gì.
- Chưa có `UserProfiles`: tạo bảng. Có rồi: bỏ qua.

**Lưu ý khi sửa tệp này**
- Thêm trường hồ sơ mới thì phải sửa cả procedure 12, 13, 14 (tham số và lệnh ghi) và các procedure trả hồ sơ, vì chúng liệt kê từng cột.

---

## `docs/database/03_table_auth_sessions.sql`

**Vai trò.** Tạo bảng `dbo.AuthSessions` lưu các phiên "ghi nhớ đăng nhập", để lần mở phần mềm sau không phải nhập lại mật khẩu. Không có procedure nào trong nhóm 10–25 dùng bảng này: `src/services/database_service.py` truy vấn thẳng, và procedure 41 của module Chatbot đọc nó. Chạy sau tệp 01.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–13 | Mục đích, điều kiện, yêu cầu của chỉ mục có lọc |
| Mở đầu chung | 14–37 | Tham số, chốt an toàn |
| Bảng `dbo.AuthSessions` | 39–67 | 9 cột, 5 ràng buộc |
| `IX_AuthSession_UserActive` | 69–78 | Phiên còn hiệu lực theo email |
| `IX_AuthSession_Expiry` | 80–86 | Tìm phiên hết hạn để dọn |
| `IX_AuthSession_Revoked` | 88–95 | Tìm phiên đã thu hồi để dọn |
| Tắt chốt | 97–99 | Mở khóa cửa sổ truy vấn |

### Dòng 1–13 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 03_table_auth_sessions.sql   (README cũ mục 2.3)
   Đối tượng  : bảng dbo.AuthSessions + 3 chỉ mục IX_AuthSession_*
   Mục đích   : Lưu phiên đăng nhập ("ghi nhớ đăng nhập"): chỉ lưu SHA-256 của token
                (TokenHash, 32 byte), AuthVersion lúc tạo phiên, hạn dùng, thời điểm thu hồi.
                Xóa người dùng ở Users sẽ tự xóa các phiên (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql.
   Chạy lại được không: CÓ - bảng/chỉ mục đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 01_table_users.sql (FK tới dbo.Users).
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   Ghi chú    : chỉ mục có WHERE (filtered index) bắt buộc SET ANSI_NULLS ON và
                SET QUOTED_IDENTIFIER ON (đã đặt bên dưới).
   ============================================================================= */
```

**Vì sao chỉ lưu mã băm của token.** Token là chuỗi ngẫu nhiên mà máy người dùng giữ, có giá trị như mật khẩu tạm. Phần mềm băm token bằng SHA-256 rồi mới ghi vào CSDL (`_token_hash`, `database_service.py` dòng 204). Ai đọc trộm được bảng cũng không suy ngược ra token để đăng nhập. Chạy lại tệp an toàn: bảng và từng chỉ mục đều được kiểm tra trước khi tạo.

### Dòng 14–37 — Phần mở đầu chung

```sql
-- ◄ tùy chọn: bỏ dấu chú thích nếu muốn tệp tự chuyển vào CSDL
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;                               -- ◄ tắt thông báo "(n rows affected)"
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL mà tệp này được phép chạy vào; chạy riêng tệp thì sửa ở đây
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ đang chạy qua 99_run_all.sql: lấy tên CSDL do tệp đó truyền xuống
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                 -- ◄ chốt an toàn: CSDL đang chọn không phải CSDL đích
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();   -- ◄ RAISERROR chỉ nhận biến, không nhận lời gọi hàm, nên cất tên vào biến
    -- ◄ báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                            -- ◄ từ đây các lệnh chỉ được biên dịch, không chạy, kể cả sau GO
END
GO
SET ANSI_NULLS ON;                            -- ◄ so sánh với NULL theo chuẩn SQL
GO
SET QUOTED_IDENTIFIER ON;                     -- ◄ dấu " bao tên đối tượng; chỉ mục có lọc bắt buộc bật
GO
```

Giải thích đầy đủ từng lệnh ở [`01_table_users.sql`, dòng 15–38](#mo-dau-chung). Ở tệp này hai lệnh `SET` cuối là bắt buộc thật sự, vì bên dưới có hai chỉ mục có lọc.

### Dòng 39–67 — Tạo bảng `dbo.AuthSessions`

```sql
-- 1. Bảng AuthSessions
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL      -- ◄ chưa có bảng cha thì dừng với thông báo rõ ràng
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AuthSessions
    (
        -- ◄ số thứ tự phiên, SQL Server tự tăng từ 1; BIGINT để không lo hết số
        SessionId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AuthSessions PRIMARY KEY,
        UserId VARCHAR(16) NOT NULL,          -- ◄ phiên này của tài khoản nào
        UserEmail NVARCHAR(256) NOT NULL,     -- ◄ email lúc tạo phiên; ngắn hơn cột Users.Email (320)
        AuthVersion INT NOT NULL,             -- ◄ bản chép Users.AuthVersion lúc đăng nhập
        TokenHash BINARY(32) NOT NULL,        -- ◄ SHA-256 của token, luôn đúng 32 byte nên dùng BINARY độ dài cố định
        DeviceInfo NVARCHAR(256) NULL,        -- ◄ tên thiết bị để người dùng nhận ra phiên; có thể bỏ trống
        -- ◄ giờ UTC lúc tạo phiên
        CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_AuthSessions_CreatedAt DEFAULT SYSUTCDATETIME(),
        ExpiresAt DATETIME2(7) NOT NULL,      -- ◄ hạn dùng; bắt buộc có, không cho phép phiên vô hạn
        RevokedAt DATETIME2(7) NULL,          -- ◄ NULL = chưa thu hồi; có giá trị = đã đăng xuất hoặc bị thu hồi
        -- Định nghĩa các Ràng buộc (Constraints)
        CONSTRAINT UQ_AuthSessions_TokenHash UNIQUE(TokenHash),  -- ◄ một token chỉ ứng với một phiên
        -- Khi xóa tài khoản ở Users thì cũng xóa các dòng ở AuthSession
        CONSTRAINT FK_AuthSessions_Users FOREIGN KEY(UserId)  -- ◄ phiên phải thuộc về tài khoản có thật
            REFERENCES dbo.Users(UserId) ON DELETE CASCADE,  -- ◄ xóa tài khoản thì xóa luôn mọi phiên
        CONSTRAINT CK_AuthSessions_AuthVersion CHECK(AuthVersion>=1),  -- ◄ chặn số phiên bản vô nghĩa như 0 hoặc âm
        CONSTRAINT CK_AuthSessions_Expires CHECK(ExpiresAt>CreatedAt)  -- ◄ chặn phiên vừa tạo đã hết hạn, ví dụ do tính nhầm số ngày
    );
    PRINT N'Đã tạo bảng dbo.AuthSessions.';
END
ELSE
    PRINT N'Bảng dbo.AuthSessions đã tồn tại - bỏ qua.';
GO
```

- **`IDENTITY(1,1)`**: SQL Server tự cấp số, bắt đầu từ 1, mỗi dòng tăng 1. Lệnh `INSERT` không nêu cột này. Số có thể bị nhảy cóc khi giao dịch bị hủy, điều đó bình thường.
- **`CHECK`**: điều kiện mà mọi dòng phải thỏa; sai thì lệnh ghi bị từ chối.
- **`UNIQUE(TokenHash)`** vừa chặn trùng vừa sinh chỉ mục. Đây là chỉ mục quan trọng nhất của bảng: mỗi lần khôi phục đăng nhập, `get_user_by_session` tìm bằng `s.TokenHash=?` và tới thẳng đúng một dòng.

Hạn dùng do máy chủ SQL tính (`DATEADD(DAY, ?, SYSUTCDATETIME())` trong `create_session_by_email`), nên đồng hồ sai ở máy người dùng không làm sai hạn phiên.

**Ai ghi, ai đọc** (số dòng của `src/services/database_service.py`, trừ dòng cuối bảng)

| Nơi | Thao tác |
|---|---|
| `create_session_by_email` (1063) | Thêm phiên mới, hạn tối đa 30 ngày |
| `get_user_by_session` (1122) | Đọc: chưa thu hồi, chưa hết hạn, tài khoản đang kích hoạt, `AuthVersion` khớp |
| `revoke_session` (1164) | Ghi `RevokedAt` theo token, dùng khi đăng xuất |
| `revoke_all_sessions_by_email` (1174) | Tăng `AuthVersion` rồi ghi `RevokedAt` cho mọi phiên của tài khoản |
| `revoke_session_by_id` (1196) | Thu hồi một phiên theo `SessionId` và `UserId` |
| `list_sessions_by_email` (1223) | Liệt kê phiên còn hiệu lực, mới nhất trước |
| `cleanup_expired_sessions` (1253) | Xóa hẳn phiên hết hạn hoặc bị thu hồi quá 30 ngày, mỗi lần tối đa 1000 dòng |
| Procedure 41 (dòng 84, 94) | Đọc phiên cho Chatbot với cùng điều kiện như `get_user_by_session` |

### Dòng 69–78 — Chỉ mục phiên còn hiệu lực theo email

```sql
-- 2. Các chỉ mục (Indexes) tối ưu hiệu năng
-- Index tìm kiếm phiên hoạt động theo User và sắp xếp theo Session mới nhất
IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NOT NULL  -- ◄ bảng phải có thật (tránh lỗi dây chuyền nếu bước trên thất bại)
   AND NOT EXISTS (SELECT 1 FROM sys.indexes  -- ◄ và chỉ mục chưa có thì mới tạo, để chạy lại được
                   WHERE object_id = OBJECT_ID(N'dbo.AuthSessions') AND name = N'IX_AuthSession_UserActive')
    CREATE INDEX IX_AuthSession_UserActive    -- ◄ CREATE INDEX: tạo chỉ mục thường, cho phép giá trị trùng
        ON dbo.AuthSessions (UserEmail, SessionId DESC)  -- ◄ sắp theo email, trong mỗi email thì phiên mới nhất đứng trước
        INCLUDE (ExpiresAt, CreatedAt, DeviceInfo)  -- ◄ chép thêm các cột này vào chỉ mục để khỏi quay lại bảng đọc
        WHERE RevokedAt IS NULL;              -- ◄ chỉ mục có lọc: chỉ chứa phiên chưa thu hồi nên nhỏ hơn
GO
```

**Chỉ mục có lọc** (filtered index) là chỉ mục kèm `WHERE`, chỉ ghi những dòng thỏa điều kiện. Phiên kết nối nào ghi vào bảng này cũng phải bật `QUOTED_IDENTIFIER`; nếu không, SQL Server từ chối lệnh ghi. Khi sửa dữ liệu thủ công bằng `sqlcmd`, hãy thêm tham số `-I`.

Chỉ mục này dành cho truy vấn lọc theo `UserEmail`. Trong mã hiện tại không có truy vấn nào như vậy: `list_sessions_by_email` và `revoke_all_sessions_by_email` đổi email thành `UserId` trước rồi lọc theo `UserId`. Vì thế chỉ mục chưa giúp được hai hàm đó, và bảng chưa có chỉ mục nào bắt đầu bằng `UserId`.

### Dòng 80–86 — Chỉ mục theo hạn dùng

```sql
-- Index phục vụ cho việc dọn dẹp các token đã hết hạn (Cron job/Clean up)
IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM sys.indexes  -- ◄ chưa có chỉ mục thì mới tạo
                   WHERE object_id = OBJECT_ID(N'dbo.AuthSessions') AND name = N'IX_AuthSession_Expiry')
    CREATE INDEX IX_AuthSession_Expiry
        ON dbo.AuthSessions (ExpiresAt);      -- ◄ phiên hết hạn sớm nhất nằm đầu, dọn dẹp chỉ đọc đúng phần đó
GO
```

Phục vụ điều kiện `ExpiresAt < ...` của `cleanup_expired_sessions`. Hàm này chạy từ tác vụ dọn phiên ở trang "Lập lịch", mặc định **tắt** (`SESSION_CLEANUP_ENABLED` trong `src/utils/constants.py`). Chưa bật tác vụ thì bảng cứ lớn dần, dù phiên hết hạn vẫn bị từ chối đúng.

### Dòng 88–95 — Chỉ mục phiên đã thu hồi

```sql
-- Index phục vụ tìm kiếm các phiên đã bị hủy (Filtered Index)
IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM sys.indexes  -- ◄ chưa có chỉ mục thì mới tạo
                   WHERE object_id = OBJECT_ID(N'dbo.AuthSessions') AND name = N'IX_AuthSession_Revoked')
    CREATE INDEX IX_AuthSession_Revoked
        ON dbo.AuthSessions (RevokedAt)       -- ◄ sắp theo thời điểm thu hồi
        WHERE RevokedAt IS NOT NULL;          -- ◄ chỉ chứa phiên đã thu hồi, bỏ qua các phiên đang dùng
GO
```

Phục vụ vế còn lại của `cleanup_expired_sessions`: `RevokedAt < ...`. Hai vế nối nhau bằng `OR`, mỗi vế có một chỉ mục riêng để SQL Server có thể dùng.

### Dòng 97–99 — Tắt chốt an toàn

```sql
-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                               -- ◄ mở khóa để cửa sổ truy vấn dùng tiếp bình thường
GO
```

**Tóm tắt luồng chạy**
- Kiểm tra đúng CSDL và đã có `Users`.
- Tạo bảng nếu chưa có.
- Tạo từng chỉ mục nếu chưa có; mỗi chỉ mục nằm trong một batch riêng.
- Mở khóa cửa sổ truy vấn.

**Lưu ý khi sửa tệp này**
- Đổi điều kiện "phiên hợp lệ" thì phải đổi ở cả `get_user_by_session` và procedure 41, nếu không Chatbot và phần mềm sẽ hiểu khác nhau về cùng một phiên.
- Sửa định nghĩa chỉ mục trong tệp không tự cập nhật CSDL cũ, vì tệp chỉ kiểm tra theo tên. Phải `DROP INDEX` trước.

---

## `docs/database/04_table_user_otp.sql`

**Vai trò.** Tạo bảng `dbo.UserOTP` lưu mã xác minh dùng một lần (OTP), hiện dùng cho luồng quên mật khẩu ở `src/gui/login_gui.py` (dòng 996 và 1042). Không có procedure nào trong `docs/database` đụng tới bảng này; hai hàm `update_otp_and_time_expired` và `verify_and_consume_otp` của `database_service.py` ghi và đọc trực tiếp. Chạy sau tệp 01.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–12 | Mục đích, cách bảo vệ mã |
| Mở đầu chung | 13–36 | Tham số, chốt an toàn |
| Bảng `dbo.UserOTP` | 38–64 | 9 cột, 5 ràng buộc và 2 giá trị mặc định |
| Tắt chốt | 66–68 | Mở khóa cửa sổ truy vấn |

### Dòng 1–12 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 04_table_user_otp.sql   (README cũ mục 2.4)
   Đối tượng  : bảng dbo.UserOTP
   Mục đích   : Lưu mã OTP (quên mật khẩu, xác minh email...): mỗi (UserId, Purpose) chỉ có
                1 mã đang dùng; chỉ lưu HMAC-SHA256 của mã (CodeHash, 32 byte - khóa OTP_HMAC_KEY
                nằm ở phía phần mềm, không nằm trong CSDL), số lần nhập sai (0..5),
                hạn dùng, thời điểm đã dùng. Xóa người dùng sẽ tự xóa OTP (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql.
   Chạy lại được không: CÓ - bảng đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 01_table_users.sql (FK tới dbo.Users).
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
```

**Vì sao dùng HMAC chứ không băm thường.** Mã OTP ngắn, nếu chỉ băm SHA-256 thì kẻ đọc được bảng có thể thử hết mọi mã trong chốc lát. HMAC trộn thêm khóa bí mật `OTP_HMAC_KEY` nằm ngoài CSDL, nên có bảng mà không có khóa thì không thử được. Chạy lại tệp an toàn: bảng đã có thì bỏ qua.

### Dòng 13–36 — Phần mở đầu chung

```sql
-- ◄ tùy chọn: bỏ dấu chú thích nếu muốn tệp tự chuyển vào CSDL
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;                               -- ◄ tắt thông báo "(n rows affected)"
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL mà tệp này được phép chạy vào; chạy riêng tệp thì sửa ở đây
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ đang chạy qua 99_run_all.sql: lấy tên CSDL do tệp đó truyền xuống
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                 -- ◄ chốt an toàn: CSDL đang chọn không phải CSDL đích
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();   -- ◄ RAISERROR chỉ nhận biến, không nhận lời gọi hàm, nên cất tên vào biến
    -- ◄ báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                            -- ◄ từ đây các lệnh chỉ được biên dịch, không chạy, kể cả sau GO
END
GO
SET ANSI_NULLS ON;                            -- ◄ so sánh với NULL theo chuẩn SQL
GO
SET QUOTED_IDENTIFIER ON;                     -- ◄ dấu " bao tên đối tượng; chỉ mục có lọc bắt buộc bật
GO
```

Giải thích đầy đủ từng lệnh ở [`01_table_users.sql`, dòng 15–38](#mo-dau-chung).

### Dòng 38–64 — Tạo bảng `dbo.UserOTP`

```sql
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL      -- ◄ chưa có bảng cha thì dừng với thông báo rõ ràng
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.UserOTP', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserOTP
    (
        UserId VARCHAR(16) NOT NULL,          -- ◄ mã này cấp cho tài khoản nào
        Purpose NVARCHAR(100) NOT NULL,       -- ◄ mục đích, ví dụ reset_password; mã cấp cho việc này không dùng được cho việc khác
        ChallengeId VARCHAR(32) NOT NULL,     -- ◄ mã của lần phát hành: 32 ký tự HEX của một UUID ngẫu nhiên
        CodeHash BINARY(32) NOT NULL,         -- ◄ HMAC-SHA256 của mã, luôn đúng 32 byte; không lưu mã gốc
        AuthVersion INT NOT NULL,             -- ◄ Users.AuthVersion lúc cấp mã; tài khoản đổi mật khẩu thì mã cũ vô hiệu
        Attempts INT NOT NULL CONSTRAINT DF_UserOTP_Attempts DEFAULT(0),  -- ◄ số lần đã thử, bắt đầu từ 0
        -- ◄ giờ UTC lúc cấp mã
        CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_UserOTP_CreatedAt DEFAULT SYSUTCDATETIME(),
        ExpiresAt DATETIME2(7) NOT NULL,      -- ◄ hạn dùng, giờ UTC
        ConsumedAt DATETIME2(7) NULL,         -- ◄ NULL = chưa dùng; có giá trị = đã dùng, không dùng lại được
        CONSTRAINT PK_UserOTP PRIMARY KEY(UserId,Purpose),  -- ◄ mỗi tài khoản, mỗi mục đích chỉ có một mã
        CONSTRAINT FK_UserOTP_Users FOREIGN KEY(UserId)  -- ◄ mã phải thuộc về tài khoản có thật
            REFERENCES dbo.Users(UserId) ON DELETE CASCADE,  -- ◄ xóa tài khoản thì xóa luôn mã
        CONSTRAINT CK_UserOTP_Attempts CHECK(Attempts BETWEEN 0 AND 5),  -- ◄ chặn thử quá 5 lần ngay từ tầng dữ liệu
        CONSTRAINT CK_UserOTP_AuthVersion CHECK(AuthVersion>=1),  -- ◄ phiên bản xác thực hợp lệ luôn từ 1 trở lên
        CONSTRAINT CK_UserOTP_Expires CHECK(ExpiresAt>CreatedAt)  -- ◄ chặn mã vừa cấp đã hết hạn
    );
    PRINT N'Đã tạo bảng dbo.UserOTP.';
END
ELSE
    PRINT N'Bảng dbo.UserOTP đã tồn tại - bỏ qua.';
GO
```

**Khóa chính hai cột** `(UserId, Purpose)`: từng cột được phép trùng, nhưng cặp thì không. Muốn cấp mã mới phải xóa mã cũ trước, và `update_otp_and_time_expired` làm đúng như vậy trong một giao dịch. Nhờ đó yêu cầu mã lần hai làm mã lần một mất hiệu lực. Chỉ mục của khóa chính cũng là đường tìm duy nhất cần có, vì mọi truy vấn đều lọc theo `UserId` và `Purpose`.

**`BETWEEN 0 AND 5`** tính cả hai đầu. Python chỉ đọc mã khi `Attempts<5` rồi tăng lên 1, nên giá trị cao nhất là 5 và không bao giờ vi phạm ràng buộc.

**Vòng đời một dòng**

| Bước | Hàm Python | Thay đổi |
|---|---|---|
| Cấp mã | `update_otp_and_time_expired` (1285) | Xóa dòng cũ, thêm dòng mới. Hạn không quá 15 phút, sai thì phát lỗi 51300 |
| Nhập sai | `verify_and_consume_otp` (1343) | `Attempts` tăng 1 |
| Nhập đúng | `verify_and_consume_otp` (1343) | `Attempts` tăng 1, `ConsumedAt` nhận giờ hiện tại |
| Hết 5 lượt, hết hạn hoặc đã dùng | `verify_and_consume_otp` | Không tìm thấy dòng hợp lệ, trả `INVALID_OTP` |

### Dòng 66–68 — Tắt chốt an toàn

```sql
-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                               -- ◄ mở khóa để cửa sổ truy vấn dùng tiếp bình thường
GO
```

**Tóm tắt luồng chạy**
- Kiểm tra đúng CSDL và đã có `Users`.
- Chưa có bảng thì tạo, có rồi thì bỏ qua.

**Lưu ý khi sửa tệp này**
- Đổi số lần thử tối đa thì sửa cả `CK_UserOTP_Attempts` lẫn điều kiện `Attempts<5` trong `verify_and_consume_otp`. Chỉ nới phía Python thì lần thử thứ sáu sẽ bị CSDL từ chối.
- Thêm mục đích OTP mới không cần sửa bảng, chỉ cần truyền `purpose` khác.

---

## `docs/database/05_table_user_external_login.sql`

**Vai trò.** Tạo bảng `dbo.UserExternalLogin` ghi "tài khoản Google/Facebook này thuộc về tài khoản nội bộ nào". Chạy sau tệp 01. Procedure 13 đọc nó mỗi lần đăng nhập bằng Google/Facebook, procedure 16 và 17 thêm và gỡ liên kết.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–12 | Mục đích, ý nghĩa khóa chính |
| Mở đầu chung | 13–36 | Tham số, chốt an toàn |
| Bảng `dbo.UserExternalLogin` | 38–64 | 7 cột, khóa chính hai cột, khóa ngoại |
| Xóa chỉ mục thừa | 66–84 | Dọn chỉ mục trùng khóa chính của bản cũ |
| Tắt chốt | 86–88 | Mở khóa cửa sổ truy vấn |

### Dòng 1–12 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 05_table_user_external_login.sql   (README cũ mục 2.5)
   Đối tượng  : bảng dbo.UserExternalLogin; xóa chỉ mục thừa UX_ExternalLogin_Provider_ProviderUserId (CSDL cũ)
   Mục đích   : Liên kết tài khoản nội bộ với Google/Facebook. Khóa chính (Provider,
                ProviderUserId): một định danh bên ngoài chỉ thuộc một UserId.
                ProviderUserId dùng collation BIN2 (so khớp nhị phân, phân biệt hoa/thường).
                Xóa người dùng ở Users sẽ tự xóa liên kết (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql.
   Chạy lại được không: CÓ - bảng/chỉ mục đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 01_table_users.sql (FK tới dbo.Users).
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
```

**Provider** là nhà cung cấp (`google` hoặc `facebook`). **ProviderUserId** là mã người dùng do nhà cung cấp cấp, không đổi kể cả khi người đó đổi email. Vì vậy bảng nhận diện bằng mã này chứ không bằng email. Chạy lại tệp an toàn.

### Dòng 13–36 — Phần mở đầu chung

```sql
-- ◄ tùy chọn: bỏ dấu chú thích nếu muốn tệp tự chuyển vào CSDL
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;                               -- ◄ tắt thông báo "(n rows affected)"
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL mà tệp này được phép chạy vào; chạy riêng tệp thì sửa ở đây
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích (như README). Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ đang chạy qua 99_run_all.sql: lấy tên CSDL do tệp đó truyền xuống
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
-- (GO xóa biến nhưng NOEXEC vẫn giữ hiệu lực qua các batch - đó là lý do dùng nó.)
IF DB_NAME() <> @DatabaseName                 -- ◄ chốt an toàn: CSDL đang chọn không phải CSDL đích
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();   -- ◄ RAISERROR chỉ nhận biến, không nhận lời gọi hàm, nên cất tên vào biến
    -- ◄ báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                            -- ◄ từ đây các lệnh chỉ được biên dịch, không chạy, kể cả sau GO
END
GO
SET ANSI_NULLS ON;                            -- ◄ so sánh với NULL theo chuẩn SQL
GO
SET QUOTED_IDENTIFIER ON;                     -- ◄ dấu " bao tên đối tượng; chỉ mục có lọc bắt buộc bật
GO
```

Giải thích đầy đủ từng lệnh ở [`01_table_users.sql`, dòng 15–38](#mo-dau-chung).

### Dòng 38–64 — Tạo bảng `dbo.UserExternalLogin`

```sql
-- 1. Bảng UserExternalLogin
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL      -- ◄ chưa có bảng cha thì dừng với thông báo rõ ràng
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.UserExternalLogin', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserExternalLogin
    (
        UserId VARCHAR(16) NOT NULL,          -- ◄ tài khoản nội bộ sở hữu liên kết
        UserEmail NVARCHAR(320) NOT NULL,     -- ◄ bản chép Users.Email; procedure 20 cập nhật khi đổi email
        Provider NVARCHAR(50) NOT NULL,       -- ◄ google hoặc facebook, procedure luôn đổi về chữ thường
        -- BIN2 giúp so sánh định danh theo quy tắc nhị phân, phân biệt chữ hoa và chữ thường
        -- ◄ mã người dùng do Google/Facebook cấp, so từng ký tự chính xác
        ProviderUserId NVARCHAR(255) COLLATE Latin1_General_100_BIN2 NOT NULL,
        ProviderEmail NVARCHAR(320) NULL,     -- ◄ email bên Google/Facebook, có thể khác email nội bộ hoặc không có
        CreatedAt DATETIME2(7) NOT NULL,      -- ◄ không có DEFAULT: nơi ghi phải tự truyền giờ UTC
        UpdatedAt DATETIME2(7) NOT NULL,      -- ◄ tương tự, procedure truyền @Now

        -- Khóa chính
        -- ◄ một tài khoản Google/Facebook chỉ gắn với một tài khoản nội bộ
        CONSTRAINT PK_UserExternalLogin PRIMARY KEY (Provider, ProviderUserId),
        -- Khóa ngoại và quy tắc xóa: Xóa userId ở User sẽ xóa dòng tương ứng ở UserExternalLogin
        CONSTRAINT FK_UserExternalLogin_Users FOREIGN KEY (UserId)  -- ◄ liên kết phải trỏ tới tài khoản có thật
            REFERENCES dbo.Users (UserId) ON DELETE CASCADE  -- ◄ xóa tài khoản thì gỡ luôn mọi liên kết
    );
    PRINT N'Đã tạo bảng dbo.UserExternalLogin.';
END
ELSE
    PRINT N'Bảng dbo.UserExternalLogin đã tồn tại - bỏ qua.';
GO
```

**Collation** là bộ quy tắc so sánh và sắp xếp chuỗi. Đa số CSDL dùng collation không phân biệt hoa thường, nghĩa là `abc` bằng `ABC`. Với email thì tiện, với mã định danh thì nguy hiểm: hai người khác nhau có thể bị coi là một. `Latin1_General_100_BIN2` so theo giá trị nhị phân nên `abc` khác `ABC`. Các procedure cũng ghi `COLLATE Latin1_General_100_BIN2` khi so cột này.

**Ràng buộc và chỉ mục**

| Tên | Chặn lỗi gì | Tăng tốc truy vấn nào |
|---|---|---|
| `PK_UserExternalLogin` | Một định danh Google/Facebook gắn với hai tài khoản nội bộ | Tra cứu lúc đăng nhập: `Provider = ... AND ProviderUserId = ...` (procedure 13, dòng 119–122) |
| `FK_UserExternalLogin_Users` | Liên kết trỏ tới tài khoản không tồn tại | Không. SQL Server không tự tạo chỉ mục cho khóa ngoại |

Bảng không tự chặn một tài khoản liên kết với **hai** tài khoản Google. Quy tắc đó nằm ở procedure 16 (dòng 150–161, trả `PROVIDER_ALREADY_LINKED`), nên chèn dữ liệu bằng tay sẽ lọt qua.

**Ai ghi, ai đọc**

| Procedure | Thao tác |
|---|---|
| 13 | Tìm chủ của định danh; thêm dòng khi tạo tài khoản mới; cập nhật `ProviderEmail` khi đăng nhập được |
| 16 | Thêm liên kết, hoặc cập nhật `ProviderEmail` nếu đã liên kết |
| 17 | Xóa đúng một liên kết, từ chối nếu đó là cách đăng nhập cuối cùng |
| 20 | Cập nhật `UserEmail` khi tài khoản đổi email |
| 10 | Trả danh sách liên kết của tài khoản |
| 15 | Xóa gián tiếp qua `ON DELETE CASCADE` |

### Dòng 66–84 — Xóa chỉ mục trùng với khóa chính

```sql
-- 2. Khóa chính PK_UserExternalLogin (Provider, ProviderUserId) đã là chỉ mục duy nhất trên đúng
--    hai cột này. Bản cũ tạo thêm UX_ExternalLogin_Provider_ProviderUserId trên cùng cột -> thừa.
--    Xóa nó nếu CSDL cũ còn, CHỈ KHI khóa chính đúng cột (Provider, ProviderUserId) đang tồn tại.
IF EXISTS (SELECT 1 FROM sys.indexes          -- ◄ điều kiện 1: chỉ mục thừa của bản cũ còn tồn tại
           WHERE object_id = OBJECT_ID(N'dbo.UserExternalLogin')
             AND name = N'UX_ExternalLogin_Provider_ProviderUserId')
   AND EXISTS (SELECT 1 FROM sys.indexes AS i  -- ◄ điều kiện 2: bảng đang có khóa chính
               WHERE i.object_id = OBJECT_ID(N'dbo.UserExternalLogin') AND i.is_primary_key = 1
                 -- ◄ khóa chính đó có đúng 2 cột (key_ordinal > 0 = cột khóa, loại các cột INCLUDE)
                 AND (SELECT COUNT(*) FROM sys.index_columns AS ic
                      WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.key_ordinal > 0) = 2
                 AND (SELECT COUNT(*) FROM sys.index_columns AS ic  -- ◄ đếm lại, lần này chỉ đếm cột có tên nằm trong danh sách
                      -- ◄ nối với sys.columns để đổi số thứ tự cột thành tên cột
                      JOIN sys.columns AS c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
                      WHERE ic.object_id = i.object_id AND ic.index_id = i.index_id AND ic.key_ordinal > 0
                        -- ◄ cả 2 cột đều là Provider và ProviderUserId
                        AND c.name IN (N'Provider', N'ProviderUserId')) = 2)
BEGIN
    -- ◄ đủ điều kiện mới xóa
    DROP INDEX UX_ExternalLogin_Provider_ProviderUserId ON dbo.UserExternalLogin;
    PRINT N'Đã xóa chỉ mục thừa UX_ExternalLogin_Provider_ProviderUserId (trùng khóa chính).';
END
GO
```

Hai phép đếm bổ sung cho nhau. Phép thứ nhất loại khóa chính có thêm cột khác, phép thứ hai loại khóa chính có hai cột nhưng sai tên. Chỉ khi khóa chính bao đúng hai cột này thì chỉ mục cũ mới thật sự thừa; nếu không, xóa nó sẽ mất lớp chặn trùng.

### Dòng 86–88 — Tắt chốt an toàn

```sql
-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                               -- ◄ mở khóa để cửa sổ truy vấn dùng tiếp bình thường
GO
```

**Tóm tắt luồng chạy**
- Kiểm tra đúng CSDL và đã có `Users`.
- Chưa có bảng thì tạo.
- Còn chỉ mục thừa và khóa chính đúng cột thì xóa chỉ mục thừa.

**Lưu ý khi sửa tệp này**
- Thêm nhà cung cấp mới (ví dụ Microsoft) không cần sửa bảng, nhưng phải nới danh sách `google`, `facebook` trong các procedure nhận `@Provider`.
- Không bỏ `COLLATE ... BIN2` ở cột `ProviderUserId`.

---

## `docs/database/06_seed_admin_user.sql`

**Vai trò.** Thêm sẵn một tài khoản Admin đã kích hoạt. Cần nó vì tài khoản đăng ký qua phần mềm luôn ở trạng thái chưa kích hoạt với quyền `User`: CSDL mới sẽ không có ai đủ quyền để duyệt người đầu tiên. Người quản trị chạy một lần sau tệp 01 và 02, hoặc `99_run_all.sql` gọi ở dòng 60.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–20 | Cách sinh mã băm mật khẩu |
| Tham số | 21–34 | Thông tin tài khoản cần tạo |
| Các bước kiểm tra | 36–65 | Sai CSDL, thiếu bảng, chưa điền, đã tồn tại |
| Ghi dữ liệu | 67–107 | Thêm `Users` và `UserProfiles` trong một giao dịch |

### Dòng 1–20 — Chú thích đầu tệp và cách lấy mã băm

```sql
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
```

Hàm `Hash.scrypt` trong `src/services/hash.py` trả về cặp `(salt, hash)`, **salt đứng trước**. Dán ngược hai giá trị thì tệp vẫn chạy thành công, nhưng đăng nhập luôn báo sai mật khẩu.

Lệnh ở dòng 13 để mật khẩu lại trong lịch sử của cửa sổ dòng lệnh. Nên đổi mật khẩu trong phần mềm sau lần đăng nhập đầu tiên. Chạy lại tệp an toàn: tài khoản đã có thì không bị ghi đè.

### Dòng 21–34 — Thiết lập và tham số

```sql
SET NOCOUNT ON;                               -- ◄ tắt dòng "(n rows affected)"
SET XACT_ABORT ON;                            -- ◄ gặp lỗi khi chạy thì hủy cả giao dịch, không để ghi dở một nửa

-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ CSDL được phép ghi vào
DECLARE @DatabaseName sysname        = N'DucQuanApp';            -- Tên CSDL đích
-- ◄ mã cố định 16 ký tự HEX; VARCHAR nên không cần tiền tố N
DECLARE @UserId       VARCHAR(16)    = 'D1203F8451E2D547';       -- 16 ký tự HEX (giữ như README hoặc tự đặt)
-- ◄ tên hiển thị trên phần mềm
DECLARE @UserName     NVARCHAR(200)  = N'Quản trị viên';         -- Tên hiển thị
-- ◄ họ tên trong hồ sơ
DECLARE @FullName     NVARCHAR(200)  = N'Quản trị viên';         -- Họ tên trong UserProfiles
-- ◄ chuỗi giữ chỗ, phải thay bằng email thật
DECLARE @Email        NVARCHAR(320)  = N'<EMAIL_ADMIN>';         -- Email đăng nhập (viết thường), ĐỔI trước khi chạy
-- ◄ chuỗi giữ chỗ, phải thay bằng giá trị HASH
DECLARE @PasswordHash NVARCHAR(500)  = N'<HASH_TU_hash.py>';     -- HASH sinh bằng lệnh ở trên, ĐỔI trước khi chạy
-- ◄ chuỗi giữ chỗ, phải thay bằng giá trị SALT
DECLARE @PasswordSalt NVARCHAR(500)  = N'<SALT_TU_hash.py>';     -- SALT sinh bằng lệnh ở trên, ĐỔI trước khi chạy
-- ◄ phải viết đúng hoa thường như LIST_PERMISSION trong src/utils/constants.py
DECLARE @Privilege    NVARCHAR(50)   = N'Admin';                 -- Quyền: 'Admin' hoặc 'User'
-- ◄ ghi chú, không ảnh hưởng quyền đăng nhập
DECLARE @Status       NVARCHAR(50)   = N'new account';           -- Thông tin phụ (có thể NULL)
-- =====================================================================================
```

**`SET XACT_ABORT ON`**: khi một lệnh lỗi lúc chạy (ví dụ trùng khóa), SQL Server dừng batch và hủy toàn bộ giao dịch. Nếu để mặc định, nhiều lỗi chỉ hủy riêng lệnh đó còn các lệnh sau vẫn chạy, dẫn tới có tài khoản mà thiếu hồ sơ.

Độ dài các biến trùng với độ dài cột trong bảng. Khi gán chuỗi dài hơn vào biến, SQL Server cắt bớt mà không báo.

### Dòng 36–65 — Bốn bước kiểm tra trước khi ghi

```sql
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ đang chạy qua 99_run_all.sql thì dùng tên CSDL do tệp đó truyền
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));

-- Chốt an toàn: tệp này chỉ có 1 batch nên dùng RETURN để dừng khi chọn sai CSDL.
IF DB_NAME() <> @DatabaseName                 -- ◄ đang ở sai CSDL
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    RETURN;                                   -- ◄ tệp chỉ có một batch nên RETURN là đủ để dừng hết
END;

-- ◄ cần cả hai bảng vì sẽ ghi vào cả hai
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL OR OBJECT_ID(N'dbo.UserProfiles', N'U') IS NULL
BEGIN
    RAISERROR(N'Chưa có bảng dbo.Users/dbo.UserProfiles - hãy chạy 01 và 02 trước.', 16, 1);
    RETURN;
END;

-- ◄ giá trị nào còn bắt đầu bằng dấu < nghĩa là chưa điền
IF @Email LIKE N'<%' OR @PasswordHash LIKE N'<%' OR @PasswordSalt LIKE N'<%'
BEGIN
    -- ◄ dùng PRINT chứ không phát lỗi
    PRINT N'CẢNH BÁO: chưa thay chuỗi giữ chỗ (<EMAIL_ADMIN>/<HASH_...>/<SALT_...>) - BỎ QUA tạo tài khoản Admin.';
    RETURN;
END;

SET @Email = LOWER(LTRIM(RTRIM(@Email)));     -- ◄ bỏ khoảng trắng, đổi về chữ thường, giống cách các procedure chuẩn hóa

-- ◄ trùng mã HOẶC trùng email đều coi là đã có
IF EXISTS (SELECT 1 FROM dbo.Users WHERE UserId = @UserId OR Email = @Email)
BEGIN
    PRINT N'Tài khoản có UserId/Email này đã tồn tại - bỏ qua.';
    RETURN;                                   -- ◄ dừng, không ghi đè mật khẩu hay quyền của tài khoản đang dùng
END;
```

**Vì sao chỗ chưa điền lại dùng `PRINT`.** `99_run_all.sql` bật `:on error exit`, gặp lỗi là dừng. Bước tạo Admin là tùy chọn, nên chỉ in cảnh báo để các tệp 10–25 phía sau vẫn chạy.

**Cẩn thận với `@UserId` cố định.** Muốn tạo Admin thứ hai mà chỉ đổi email, tệp sẽ in "đã tồn tại" và không tạo gì, vì `UserId` vẫn trùng. Phải đổi cả `@UserId`.

### Dòng 67–107 — Ghi tài khoản và hồ sơ trong một giao dịch

```sql
BEGIN TRANSACTION;                            -- ◄ từ đây tới COMMIT: hoặc ghi được cả hai bảng, hoặc không ghi gì

-- Thêm dữ liệu mới vào bảng
INSERT INTO dbo.Users                         -- ◄ cột không nêu (CreatedAt, UpdatedAt, AuthVersion) nhận giá trị DEFAULT; LastLoginAt là NULL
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
VALUES (                                      -- ◄ thứ tự giá trị phải khớp thứ tự cột ở trên
    @UserId,
    @UserName,
    @Email,
    @PasswordHash,
    @PasswordSalt,
    1,                                        -- ◄ kích hoạt sẵn, khác với tài khoản tự đăng ký
    SYSUTCDATETIME(), -- Lấy thời gian hiện tại (UTC)  -- ◄ thời điểm kích hoạt, giờ UTC
    @Privilege,
    @Status
);

INSERT INTO dbo.UserProfiles                  -- ◄ hồ sơ kèm theo; phải thêm sau Users vì có khóa ngoại
(
    UserId,
    FullName
)
VALUES
(
    @UserId,                                  -- ◄ cùng UserId với dòng vừa thêm
    @FullName
);

COMMIT TRANSACTION;                           -- ◄ xác nhận: từ lúc này dữ liệu mới được lưu hẳn
PRINT N'Đã tạo tài khoản ' + @Privilege + N' cho ' + @Email + N'.';  -- ◄ báo kết quả, có in email ra thẻ Messages
GO
```

Tài khoản tạo xong có `AuthVersion = 1` từ giá trị mặc định của bảng. Bước đăng nhập đầu tiên đọc mã băm qua procedure 21 rồi ghi nhận qua procedure 22, y như tài khoản thường.

**Tóm tắt luồng chạy**
- Kiểm tra lần lượt: đúng CSDL, đủ bảng, đã điền thông tin, chưa tồn tại. Không đạt bước nào thì dừng ở đó.
- Mở giao dịch, thêm một dòng vào `Users` và một dòng vào `UserProfiles`, rồi xác nhận.

**Lưu ý khi sửa tệp này**
- Không commit tệp đã điền email và mã băm thật lên git.
- Không thêm `GO` vào giữa tệp: các biến sẽ mất và `RETURN` không còn chặn được phần sau.
- Thêm cột `NOT NULL` không có `DEFAULT` vào `Users` thì phải bổ sung cột đó vào lệnh `INSERT` ở đây.

---

## `docs/database/07_table_auth_session_activity.sql`

**Vai trò.** Tạo bảng `dbo.AuthSessionActivity`: mỗi phiên đăng nhập một dòng, ghi lần gần nhất phần mềm của phiên đó báo "tôi đang chạy". Chạy sau tệp 03. Phần mềm đang mở cập nhật bảng 30 giây một lần (`MyDatabase.touch_session()`); trang chủ đọc nó để phân biệt phiên **đang mở phần mềm** với phiên chỉ còn **ghi nhớ đăng nhập** (`MyDatabase.list_login_sessions()`). Xem [12a_database_service.md](12a_database_service.md).

Bảng này là tùy chọn. CSDL chưa có nó thì phần mềm vẫn đăng nhập, liệt kê phiên và đăng xuất từ xa bình thường; chỉ thiếu thông tin "đang mở phần mềm". CSDL đã cài từ trước chỉ cần chạy riêng tệp này một lần.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–20 | Mục đích, vì sao là bảng riêng, quyền cần có |
| Mở đầu chung | 21–39 | Tham số, chốt an toàn |
| Bảng `dbo.AuthSessionActivity` | 41–60 | 2 cột, khóa chính cũng là khóa ngoại |
| Tắt chốt | 62–64 | Mở khóa cửa sổ truy vấn |

### Dòng 1–20 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 07_table_auth_session_activity.sql
   Đối tượng  : bảng dbo.AuthSessionActivity
   Mục đích   : Ghi lần hoạt động gần nhất của từng phiên đăng nhập. Phần mềm đang mở cập nhật
                LastSeenAt định kỳ ("nhịp hoạt động"); nhờ đó trang chủ phân biệt được phiên
                ĐANG MỞ phần mềm với phiên chỉ còn giữ đăng nhập (đã tắt phần mềm nhưng có chọn
                "ghi nhớ đăng nhập").
                Bảng tách riêng để KHÔNG phải sửa bảng dbo.AuthSessions. Xóa một phiên ở
                AuthSessions (dọn phiên cũ, xóa tài khoản) thì dòng ở đây tự xóa theo
                (ON DELETE CASCADE).
   Khi nào chạy: sau 03_table_auth_sessions.sql. CSDL đang dùng: chạy riêng tệp này một lần.
   Chạy lại được không: CÓ - bảng đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 03_table_auth_sessions.sql (FK tới dbo.AuthSessions).
   Quyền      : cần CREATE TABLE (db_owner / DBA). Tài khoản của phần mềm cần SELECT, INSERT,
                UPDATE trên bảng này: có sẵn khi tài khoản thuộc db_datareader + db_datawriter
                (mặc định của 30_create_login_and_user.sql).
   Chưa chạy tệp này: phần mềm vẫn chạy bình thường, kể cả việc đăng xuất từ xa; bảng "Phiên
                đăng nhập" ở trang chủ chỉ không biết phiên nào đang mở phần mềm.
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
```

Dòng "Bảng tách riêng để KHÔNG phải sửa bảng dbo.AuthSessions" nêu lý do thiết kế: quy tắc của dự án là không `ALTER` bảng gốc, vì CSDL đang chạy ở nhiều nơi có thể đã bị sửa khác nhau. Thêm một bảng mới thì không đụng tới dữ liệu đang có.

### Dòng 21–39 — Phần mở đầu chung

```sql
-- ◄ tùy chọn: bỏ dấu chú thích nếu muốn tệp tự chuyển vào CSDL
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;                                 -- ◄ tắt thông báo "(n rows affected)"
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL mà tệp này được phép chạy vào; chạy riêng tệp thì sửa ở đây
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích. Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ đang chạy qua 99_run_all.sql: lấy tên CSDL do tệp đó truyền xuống
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
IF DB_NAME() <> @DatabaseName                   -- ◄ chốt an toàn: CSDL đang chọn không phải CSDL đích
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();     -- ◄ RAISERROR chỉ nhận biến, không nhận lời gọi hàm
    -- ◄ báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                              -- ◄ từ đây các lệnh chỉ được biên dịch, không chạy, kể cả sau GO
END
GO
```

Giải thích đầy đủ từng lệnh ở [`01_table_users.sql`, dòng 15–38](#mo-dau-chung). Tệp này không có hai lệnh `SET ANSI_NULLS ON` và `SET QUOTED_IDENTIFIER ON` như các tệp bảng khác: bảng không có chỉ mục có lọc hay cột tính toán, là những thứ bắt buộc hai thiết lập đó.

### Dòng 41–60 — Tạo bảng `dbo.AuthSessionActivity`

```sql
IF OBJECT_ID(N'dbo.AuthSessions', N'U') IS NULL  -- ◄ chưa có bảng cha thì dừng với thông báo rõ ràng
    RAISERROR(N'Chưa có bảng dbo.AuthSessions - hãy chạy 03_table_auth_sessions.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.AuthSessionActivity', N'U') IS NULL  -- ◄ đã có bảng thì nhảy xuống nhánh ELSE: không tạo lại, không sửa
BEGIN
    CREATE TABLE dbo.AuthSessionActivity
    (
        -- Mỗi phiên đăng nhập có nhiều nhất một dòng
        SessionId BIGINT NOT NULL,              -- ◄ cùng kiểu với AuthSessions.SessionId; KHÔNG tự tăng, giá trị lấy từ phiên
        -- Lần gần nhất phần mềm của phiên này báo "tôi đang chạy" (giờ UTC của máy chủ CSDL)
        -- ◄ mặc định là giờ UTC của máy chủ lúc thêm dòng, nên lệnh thêm chỉ cần truyền SessionId
        LastSeenAt DATETIME2(7) NOT NULL CONSTRAINT DF_AuthSessionActivity_LastSeenAt DEFAULT SYSUTCDATETIME(),
        CONSTRAINT PK_AuthSessionActivity PRIMARY KEY (SessionId),  -- ◄ khóa chính một cột: mỗi phiên tối đa một dòng
        -- Xóa phiên ở AuthSessions thì xóa luôn dòng hoạt động của phiên đó
        CONSTRAINT FK_AuthSessionActivity_AuthSessions FOREIGN KEY (SessionId)  -- ◄ khóa ngoại: chỉ ghi nhịp được cho phiên có thật
            REFERENCES dbo.AuthSessions(SessionId) ON DELETE CASCADE  -- ◄ xóa phiên (dọn phiên cũ, xóa tài khoản) thì dòng nhịp tự xóa theo
    );
    PRINT N'Đã tạo bảng dbo.AuthSessionActivity.';  -- ◄ chỉ in khi vừa tạo
END
ELSE
    PRINT N'Bảng dbo.AuthSessionActivity đã tồn tại - bỏ qua.';  -- ◄ chạy lại tệp: chỉ báo, không làm gì
GO
```

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| `SessionId` | `BIGINT NOT NULL` | Phiên được ghi nhịp. Vừa là khóa chính, vừa là khóa ngoại tới `AuthSessions(SessionId)` |
| `LastSeenAt` | `DATETIME2(7) NOT NULL` | Lần gần nhất phần mềm của phiên này báo đang chạy, giờ UTC của máy chủ |

**Khóa chính cũng là khóa ngoại.** Đây là cách biểu diễn quan hệ 1–0..1: một phiên có nhiều nhất một dòng nhịp, và không thể có dòng nhịp cho một phiên không tồn tại. Bảng `UserProfiles` dùng cùng cách với `Users`.

**Chuỗi xóa hai tầng.** Xóa một tài khoản ở `Users` làm mọi phiên của nó ở `AuthSessions` tự xóa (khóa ngoại của tệp 03), rồi mỗi phiên bị xóa lại kéo theo dòng nhịp của nó ở bảng này. Tài khoản SQL của phần mềm không cần quyền `DELETE` trên bảng này: thao tác xóa theo chuỗi do SQL Server tự làm.

Bảng không có chỉ mục phụ. Mọi truy vấn của phần mềm tìm theo `SessionId`, đã là khóa chính.

### Dòng 62–64 — Tắt chốt an toàn

```sql
-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                                 -- ◄ mở khóa để cửa sổ truy vấn dùng tiếp bình thường
GO
```

**Tóm tắt luồng chạy**
- Kiểm tra đúng CSDL và đã có `AuthSessions`.
- Chưa có bảng thì tạo; có rồi thì chỉ báo.

**Lưu ý khi sửa tệp này**
- Quyền của tài khoản phần mềm: `SELECT`, `INSERT`, `UPDATE` trên bảng này (có sẵn qua `db_datareader` + `db_datawriter`). Thiếu quyền thì phần mềm coi như chưa có bảng và ghi một dòng cảnh báo vào nhật ký.
- Không thêm cột `NOT NULL` không có `DEFAULT`: câu `MERGE` trong `touch_session()` chỉ truyền `SessionId`.
- Đổi tên bảng hay cột thì phải sửa `touch_session()` và `list_login_sessions()` trong `src/services/database_service.py`, và `BASELINE_TABLES` trong `check_sql_conflicts.py` của skill.

---

## `docs/database/08_table_user_notifications.sql`

**Vai trò.** Tạo bảng `dbo.UserNotifications`: nơi lưu thông báo hiện ở chuông của phần mềm, mỗi tài khoản một danh sách. Chạy sau tệp 01. Phần mềm ghi và đọc bảng này qua các hàm `save_notification()`, `list_notifications()`, `mark_notifications_read()`, `send_notification()`, `resolve_notifications()`, `purge_notifications()` của `MyDatabase` (xem [12a_database_service.md](12a_database_service.md)); luồng nền `NotificationStore` gọi chúng (xem [12f_luu_thong_bao.md](12f_luu_thong_bao.md)).

Bảng này là tùy chọn. CSDL chưa có nó thì chuông vẫn chạy với thông báo trong bộ nhớ: thoát phần mềm là mất, và không gửi được thông báo cho tài khoản khác. CSDL đã cài từ trước chỉ cần chạy riêng tệp này một lần; phần mềm đang mở tự nhận ra bảng sau tối đa 10 phút.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–23 | Mục đích, hạn giữ 30 ngày, quyền cần có, hậu quả khi chưa chạy |
| Mở đầu chung | 24–42 | Tham số, chốt an toàn |
| Bảng `dbo.UserNotifications` | 44–79 | 10 cột, khóa chống trùng, khóa ngoại tới `Users` |
| Chỉ mục `IX_UserNotifications_CreatedAt` | 81–91 | Phục vụ việc xóa thông báo quá hạn |
| Tắt chốt | 93–95 | Mở khóa cửa sổ truy vấn |

### Dòng 1–23 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 08_table_user_notifications.sql
   Đối tượng  : bảng dbo.UserNotifications, chỉ mục IX_UserNotifications_CreatedAt
   Mục đích   : Lưu thông báo hiện ở chuông của phần mềm, mỗi tài khoản một danh sách riêng:
                  - thông báo do chính phần mềm tạo (Source = 'local'): đã cập nhật phiên bản mới,
                    tài khoản mới chờ kích hoạt, đăng nhập trên thiết bị mới, tác vụ tự động lỗi...
                  - thông báo lấy từ Notification Server (Source = 'server').
                Nhờ bảng này thông báo không mất khi thoát phần mềm, trạng thái "đã đọc" đi theo
                tài khoản sang máy khác, và phần mềm ở máy này gửi được thông báo cho tài khoản
                đang dùng máy khác.
                Thông báo chỉ được giữ 30 ngày: phần mềm tự xóa dòng cũ hơn (hằng số
                NOTIFICATION_KEEP_DAYS trong src/utils/constants.py). Xóa tài khoản ở Users thì
                thông báo của tài khoản đó tự xóa theo (ON DELETE CASCADE).
   Khi nào chạy: sau 01_table_users.sql. CSDL đang dùng: chạy riêng tệp này một lần.
   Chạy lại được không: CÓ - bảng / chỉ mục đã có thì bỏ qua (không sửa bảng cũ).
   Phụ thuộc  : 00_create_database.sql, 01_table_users.sql (FK tới dbo.Users).
   Quyền      : cần CREATE TABLE (db_owner / DBA). Tài khoản của phần mềm cần SELECT, INSERT,
                UPDATE, DELETE trên bảng này: có sẵn khi tài khoản thuộc db_datareader +
                db_datawriter (mặc định của 30_create_login_and_user.sql).
   Chưa chạy tệp này: phần mềm vẫn chạy bình thường; thông báo chỉ nằm trong bộ nhớ (thoát phần
                mềm là mất) và không gửi được cho tài khoản khác.
   Cách chạy  : SSMS > chọn CSDL ở ô "Available Databases" > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
```

Chú thích nêu ba việc bảng này làm được mà kho trong bộ nhớ không làm được: thông báo còn đó sau khi thoát phần mềm, trạng thái "đã đọc" đi theo tài khoản sang máy khác, và máy này gửi được thông báo cho tài khoản đang dùng máy khác.

Việc xóa dòng quá 30 ngày do phần mềm làm (`purge_notifications()`), không phải do SQL Server. Tệp này không tạo job hay trigger nào, nên chạy được trên SQL Server Express (không có SQL Server Agent).

### Dòng 24–42 — Phần mở đầu chung

```sql
-- ◄ tùy chọn: bỏ dấu chú thích nếu muốn tệp tự chuyển vào CSDL
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;  -- ◄ tắt thông báo "(n rows affected)"
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL mà tệp này được phép chạy vào; chạy riêng tệp thì sửa ở đây
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích. Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ đang chạy qua 99_run_all.sql: lấy tên CSDL do tệp đó truyền xuống
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: USE không nhận biến, nên kiểm tra CSDL đang chọn. Sai CSDL -> báo lỗi và
-- SET NOEXEC ON: các batch phía sau (sau GO) chỉ được biên dịch, KHÔNG thực thi.
IF DB_NAME() <> @DatabaseName  -- ◄ chốt an toàn: CSDL đang chọn không phải CSDL đích
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();  -- ◄ RAISERROR chỉ nhận biến, không nhận lời gọi hàm
    -- ◄ báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;  -- ◄ từ đây các lệnh chỉ được biên dịch, không chạy, kể cả sau GO
END
GO
```

Giải thích đầy đủ từng lệnh ở [`01_table_users.sql`, dòng 15–38](#mo-dau-chung). Giống tệp 07, tệp này không có hai lệnh `SET ANSI_NULLS ON` và `SET QUOTED_IDENTIFIER ON`: bảng không có chỉ mục có lọc hay cột tính toán, là những thứ bắt buộc hai thiết lập đó.

### Dòng 44–79 — Tạo bảng `dbo.UserNotifications`

```sql
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL  -- ◄ chưa có bảng cha thì dừng với thông báo rõ ràng
    RAISERROR(N'Chưa có bảng dbo.Users - hãy chạy 01_table_users.sql trước.', 16, 1);
ELSE IF OBJECT_ID(N'dbo.UserNotifications', N'U') IS NULL  -- ◄ đã có bảng thì nhảy xuống nhánh ELSE: không tạo lại, không sửa
BEGIN
    CREATE TABLE dbo.UserNotifications
    (
        -- ◄ số tự tăng: phần mềm hỏi "có dòng nào mang mã lớn hơn mã đã thấy không" để biết thông báo mới
        NotificationId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_UserNotifications PRIMARY KEY,
        -- Người nhận: mỗi tài khoản có danh sách và trạng thái "đã đọc" riêng
        UserId VARCHAR(16) NOT NULL,  -- ◄ cùng kiểu với Users.UserId
        -- Nguồn: 'local' = phần mềm tạo, 'server' = Notification Server, hoặc tên nguồn tự viết
        Source NVARCHAR(32) NOT NULL,  -- ◄ tối đa 32 ký tự
        -- Mã của thông báo trong nguồn đó. Ghi lại cùng (UserId, Source, SourceId) là CẬP NHẬT dòng cũ
        SourceId NVARCHAR(128) NOT NULL,  -- ◄ tối đa 128 ký tự; phần mềm từ chối mã dài hơn chứ không cắt
        Title NVARCHAR(200) NOT NULL,  -- ◄ dài hơn 200 ký tự thì phần mềm cắt trước khi ghi
        Body NVARCHAR(2000) NOT NULL CONSTRAINT DF_UserNotifications_Body DEFAULT N'',  -- ◄ mặc định là chuỗi rỗng, không dùng NULL
        -- Mức độ (màu chấm tròn trên chuông)
        -- ◄ mặc định 'info'; giá trị hợp lệ do ràng buộc CHECK ở cuối bảng quy định
        Severity NVARCHAR(16) NOT NULL CONSTRAINT DF_UserNotifications_Severity DEFAULT N'info',
        -- Nhãn phân loại tự đặt: 'update', 'account', 'security', 'scheduler'...
        Kind NVARCHAR(64) NOT NULL CONSTRAINT DF_UserNotifications_Kind DEFAULT N'',  -- ◄ mặc định là chuỗi rỗng
        -- Giờ UTC. Thông báo của Notification Server giữ giờ tạo của máy chủ đó
        -- ◄ mặc định là giờ UTC của máy chủ lúc thêm dòng; send_notification() dựa vào mặc định này
        CreatedAt DATETIME2(7) NOT NULL CONSTRAINT DF_UserNotifications_CreatedAt DEFAULT SYSUTCDATETIME(),
        -- NULL = chưa đọc
        ReadAt DATETIME2(7) NULL,  -- ◄ cột duy nhất cho phép NULL
        -- Chống ghi trùng; chỉ mục của ràng buộc này cũng phục vụ việc đọc theo từng tài khoản
        CONSTRAINT UQ_UserNotifications_Source UNIQUE (UserId, Source, SourceId),  -- ◄ ba cột này là điều kiện ON của MERGE trong save_notification()
        -- Xóa tài khoản ở Users thì xóa luôn thông báo của tài khoản đó
        CONSTRAINT FK_UserNotifications_Users FOREIGN KEY (UserId)
            REFERENCES dbo.Users(UserId) ON DELETE CASCADE,  -- ◄ xóa tài khoản không bị chặn bởi thông báo còn lại
        CONSTRAINT CK_UserNotifications_Severity
            CHECK (Severity IN (N'info', N'success', N'warning', N'error', N'critical'))  -- ◄ cùng năm giá trị với SEVERITIES trong notification_service.py
    );
    PRINT N'Đã tạo bảng dbo.UserNotifications.';  -- ◄ chỉ in khi vừa tạo
END
ELSE
    PRINT N'Bảng dbo.UserNotifications đã tồn tại - bỏ qua.';  -- ◄ chạy lại tệp: chỉ báo, không làm gì
GO
```

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| `NotificationId` | `BIGINT IDENTITY` | Khóa chính, tự tăng |
| `UserId` | `VARCHAR(16) NOT NULL` | Người nhận. Khóa ngoại tới `Users(UserId)` |
| `Source` | `NVARCHAR(32) NOT NULL` | Nguồn: `local` (phần mềm tạo), `server` (Notification Server), hoặc tên nguồn tự viết |
| `SourceId` | `NVARCHAR(128) NOT NULL` | Mã của thông báo trong nguồn đó |
| `Title` | `NVARCHAR(200) NOT NULL` | Tiêu đề |
| `Body` | `NVARCHAR(2000) NOT NULL`, mặc định rỗng | Nội dung |
| `Severity` | `NVARCHAR(16) NOT NULL`, mặc định `info` | Mức độ: `info`, `success`, `warning`, `error`, `critical` |
| `Kind` | `NVARCHAR(64) NOT NULL`, mặc định rỗng | Nhãn phân loại: `update`, `account`, `security`, `scheduler`... |
| `CreatedAt` | `DATETIME2(7) NOT NULL`, mặc định giờ UTC hiện tại | Thời điểm tạo. Dòng cũ hơn 30 ngày bị phần mềm xóa |
| `ReadAt` | `DATETIME2(7) NULL` | Thời điểm đánh dấu đã đọc; `NULL` = chưa đọc |

**Mỗi người nhận một dòng.** Thông báo gửi cho 5 quản trị viên là 5 dòng, mỗi dòng có `ReadAt` riêng. Cách này tốn chỗ hơn so với "một bảng nội dung, một bảng người nhận", nhưng mọi câu lệnh chỉ đụng một bảng, và bảng tự nhỏ lại vì chỉ giữ 30 ngày. Ví dụ 50 tài khoản, mỗi tài khoản 20 thông báo một ngày: bảng ổn định quanh 30.000 dòng.

**Ràng buộc `UQ_UserNotifications_Source` làm hai việc.** Nó chặn hai dòng trùng `(UserId, Source, SourceId)`, kể cả khi hai máy ghi cùng lúc. Chỉ mục mà SQL Server tạo cho nó bắt đầu bằng `UserId`, nên câu "lấy thông báo của tài khoản này" tìm theo chỉ mục đó, không phải quét cả bảng. Bảng vì vậy không cần chỉ mục riêng theo `UserId`.

**`ReadAt` thay cho cột cờ `IsRead`.** Một cột vừa cho biết đã đọc hay chưa, vừa cho biết đọc lúc nào. Phần mềm cần thời điểm đó: lượt hỏi nhanh của `NotificationStore` lấy "các dòng được đọc từ lần hỏi trước" bằng điều kiện `ReadAt >= mốc`.

**`ON DELETE CASCADE`.** Xóa một tài khoản ở `Users` thì thông báo của tài khoản đó tự xóa. Không có ràng buộc này, lệnh xóa tài khoản sẽ bị từ chối chừng nào tài khoản còn thông báo.

### Dòng 81–91 — Chỉ mục theo thời điểm tạo

```sql
-- Chỉ mục phục vụ việc xóa thông báo quá hạn (DELETE ... WHERE CreatedAt < mốc)
IF OBJECT_ID(N'dbo.UserNotifications', N'U') IS NOT NULL  -- ◄ bảng không tạo được ở trên (thiếu Users) thì bỏ qua
   AND NOT EXISTS (SELECT 1 FROM sys.indexes  -- ◄ chưa có chỉ mục tên này
                   WHERE object_id = OBJECT_ID(N'dbo.UserNotifications')
                     AND name = N'IX_UserNotifications_CreatedAt')
BEGIN
    CREATE INDEX IX_UserNotifications_CreatedAt
        ON dbo.UserNotifications (CreatedAt);  -- ◄ một cột: purge_notifications() tìm dòng cũ theo CreatedAt
    PRINT N'Đã tạo chỉ mục IX_UserNotifications_CreatedAt.';  -- ◄ chỉ in khi vừa tạo
END
GO
```

Mỗi ngày phần mềm chạy `DELETE TOP (1000) ... WHERE CreatedAt < mốc`. Không có chỉ mục này, mỗi lô xóa phải quét cả bảng để tìm dòng cũ. Batch này tách khỏi batch tạo bảng để CSDL đã có bảng (do một bản script cũ hơn tạo) mà thiếu chỉ mục vẫn được bổ sung khi chạy lại tệp.

### Dòng 93–95 — Tắt chốt an toàn

```sql
-- Tắt chốt an toàn (nếu đã bật ở đầu tệp) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;  -- ◄ mở khóa để cửa sổ truy vấn dùng tiếp bình thường
GO
```

**Tóm tắt luồng chạy**
- Kiểm tra đúng CSDL và đã có `Users`.
- Chưa có bảng thì tạo; có rồi thì chỉ báo.
- Chưa có chỉ mục `IX_UserNotifications_CreatedAt` thì tạo.

**Lưu ý khi sửa tệp này**
- Quyền của tài khoản phần mềm: `SELECT`, `INSERT`, `UPDATE`, `DELETE` trên bảng này (có sẵn qua `db_datareader` + `db_datawriter`). Thiếu quyền thì phần mềm coi như chưa có bảng và ghi một dòng cảnh báo vào nhật ký.
- Không thêm cột `NOT NULL` không có `DEFAULT`: câu `INSERT` trong `send_notification()` và nhánh thêm của `MERGE` trong `save_notification()` chỉ ghi các cột hiện có.
- Đổi độ dài cột thì sửa theo ở `_notification_fields()` và `_NOTIFICATION_ROW` trong `src/services/database_service.py`, và `_MAX_ID` trong `src/services/app_notices.py`.
- Thêm một mức độ mới thì sửa cả ràng buộc `CK_UserNotifications_Severity`, `_NOTIFICATION_SEVERITIES` trong `database_service.py` và `SEVERITIES` trong `notification_service.py`. Bảng đã tạo không tự đổi theo tệp này: CSDL đang chạy cần một script bổ sung riêng.
- Đổi tên bảng, chỉ mục hay ràng buộc thì cập nhật `BASELINE` và `BASELINE_CONSTRAINTS` trong `check_sql_conflicts.py` của skill.

---

## `docs/database/40_table_app_schema_migrations.sql`

**Vai trò.** Tạo bảng `dbo.AppSchemaMigrations`, cuốn sổ ghi script bổ sung nào đã chạy trên CSDL này. Hiện chỉ `41_proc_chatbot_resolve_session.sql` (module Chatbot, tùy chọn) dùng nó; phần mềm Python không đọc. Phải chạy trước tệp 41.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–11 | Mục đích, quyền cần có |
| Mở đầu chung | 12–30 | Tham số, chốt an toàn |
| Bảng `dbo.AppSchemaMigrations` | 32–45 | 3 cột |
| Tắt chốt | 47–49 | Mở khóa cửa sổ truy vấn |

### Dòng 1–11 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 40_table_app_schema_migrations.sql   (module Chatbot - tùy chọn)
   Đối tượng  : bảng dbo.AppSchemaMigrations
   Mục đích   : Ghi nhận các script bổ sung (ngoài CSDL gốc 00 -> 25) đã chạy trên CSDL này.
   Khi nào chạy: một lần cho mỗi CSDL, trước 41_proc_chatbot_resolve_session.sql.
   Chạy lại được không: CÓ - bảng đã có thì bỏ qua, giữ nguyên dữ liệu.
   Phụ thuộc  : 00_create_database.sql.
   Quyền      : cần CREATE TABLE (db_owner / DBA). Tài khoản của phần mềm KHÔNG chạy được.
   Cách chạy  : SSMS > mở tệp > chọn CSDL ở ô "Available Databases" trên thanh công cụ
                (hoặc bỏ chú thích dòng USE bên dưới) > sửa @DatabaseName nếu cần > F5.
   ============================================================================= */
```

*Migration* là một lần thay đổi cấu trúc CSDL. Ghi lại từng lần giúp script biết đối tượng đang có là do mình tạo hay do ai khác. Chạy lại tệp an toàn, dữ liệu đã ghi được giữ nguyên. Cần quyền tạo bảng; tài khoản mà phần mềm dùng hằng ngày không nên có quyền này.

### Dòng 12–30 — Phần mở đầu chung

```sql
-- ◄ tùy chọn: bỏ dấu chú thích nếu muốn tệp tự chuyển vào CSDL
-- USE [DucQuanApp];   -- (tùy chọn) USE không nhận biến; bỏ chú thích và sửa tên nếu muốn.
-- GO
SET NOCOUNT ON;                               -- ◄ tắt thông báo "(n rows affected)"
-- ===== THAM SỐ (sửa ở đây) ===========================================================
-- ◄ tên CSDL mà tệp này được phép chạy vào; chạy riêng tệp thì sửa ở đây
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL của phần mềm. Đổi nếu CSDL của bạn tên khác.
-- =====================================================================================
-- Khi chạy qua 99_run_all.sql, tên CSDL lấy từ biến SQLCMD (lưu trong SESSION_CONTEXT)
-- nên không phải sửa từng tệp.
IF SESSION_CONTEXT(N'TemplateApp.TargetDatabase') IS NOT NULL  -- ◄ đang chạy qua 99_run_all.sql: lấy tên CSDL do tệp đó truyền xuống
    SET @DatabaseName = CONVERT(sysname, SESSION_CONTEXT(N'TemplateApp.TargetDatabase'));
-- Chốt an toàn: sai CSDL -> báo lỗi và SET NOEXEC ON: các batch phía sau (sau GO) chỉ được
-- biên dịch, KHÔNG thực thi.
IF DB_NAME() <> @DatabaseName                 -- ◄ chốt an toàn: CSDL đang chọn không phải CSDL đích
BEGIN
    DECLARE @CurrentDb sysname = DB_NAME();   -- ◄ RAISERROR chỉ nhận biến, không nhận lời gọi hàm, nên cất tên vào biến
    -- ◄ báo lỗi đỏ, nêu CSDL đang chọn và CSDL cần chọn
    RAISERROR(N'Đang ở CSDL [%s], hãy chọn đúng CSDL [%s] rồi chạy lại.', 16, 1, @CurrentDb, @DatabaseName) WITH NOWAIT;
    SET NOEXEC ON;                            -- ◄ từ đây các lệnh chỉ được biên dịch, không chạy, kể cả sau GO
END
GO
```

Giải thích đầy đủ từng lệnh ở [`01_table_users.sql`, dòng 15–38](#mo-dau-chung). Tệp này không có `SET ANSI_NULLS` và `SET QUOTED_IDENTIFIER` vì không tạo procedure hay chỉ mục có lọc.

### Dòng 32–45 — Tạo bảng `dbo.AppSchemaMigrations`

```sql
IF OBJECT_ID(N'dbo.AppSchemaMigrations', N'U') IS NULL  -- ◄ chưa có bảng thì mới tạo
BEGIN
    CREATE TABLE dbo.AppSchemaMigrations
    (
        MigrationId NVARCHAR(200) NOT NULL,   -- ◄ mã của script, ví dụ 010_chatbot_resolve_session
        -- ◄ giờ UTC lúc ghi nhận
        AppliedAt DATETIME2(7) NOT NULL CONSTRAINT DF_AppSchemaMigrations_AppliedAt DEFAULT SYSUTCDATETIME(),
        -- ◄ tên đăng nhập SQL Server của người chạy, tự điền
        AppliedBy NVARCHAR(128) NOT NULL CONSTRAINT DF_AppSchemaMigrations_AppliedBy DEFAULT SUSER_SNAME(),
        CONSTRAINT PK_AppSchemaMigrations PRIMARY KEY (MigrationId)  -- ◄ mỗi script chỉ được ghi nhận một lần
    );
    PRINT N'Đã tạo dbo.AppSchemaMigrations.';
END
ELSE
    PRINT N'dbo.AppSchemaMigrations đã tồn tại - bỏ qua.';  -- ◄ có rồi thì giữ nguyên dữ liệu
GO
```

`SUSER_SNAME()` trả tên đăng nhập của phiên hiện tại, ví dụ `MAYCHU\QuanTri` khi đăng nhập bằng Windows. Nhờ hai giá trị mặc định, nơi ghi chỉ cần truyền `MigrationId`.

**Ai ghi, ai đọc.** Chỉ có tệp 41:

- Dòng 49: chưa có bảng này thì báo lỗi và khóa phần còn lại.
- Dòng 60: chưa ghi mã `010_chatbot_resolve_session` mà procedure hoặc role của Chatbot đã tồn tại thì coi là xung đột tên và dừng.
- Dòng 109–110: sau khi tạo xong, ghi mã vào bảng nếu chưa có.

### Dòng 47–49 — Tắt chốt an toàn

```sql
-- Tắt chốt an toàn (nếu đã bật ở trên) để cửa sổ truy vấn dùng tiếp bình thường.
SET NOEXEC OFF;                               -- ◄ mở khóa để cửa sổ truy vấn dùng tiếp bình thường
GO
```

**Tóm tắt luồng chạy**
- Kiểm tra đúng CSDL, tạo bảng nếu chưa có, mở khóa cửa sổ truy vấn.

**Lưu ý khi sửa tệp này**
- Không xóa dòng trong bảng này. Mất mã `010_chatbot_resolve_session` thì lần sau chạy tệp 41 sẽ báo xung đột dù mọi thứ vẫn đúng.

---

## `docs/database/99_run_all.sql`

**Vai trò.** Gọi lần lượt các tệp 00 đến 25 để cài CSDL mới, hoặc cập nhật procedure trên CSDL đã có, bằng một lần chạy. Người quản trị mở nó trong SSMS với SQLCMD Mode, hoặc chạy bằng `sqlcmd`. Bản thân tệp hầu như không chứa SQL, chỉ có thứ tự gọi.

**Bản đồ tệp**

| Thành phần | Dòng | Nhiệm vụ |
|---|---|---|
| Chú thích đầu tệp | 1–32 | Cách bật SQLCMD Mode, cách dùng |
| Biến SQLCMD | 34–39 | Thư mục script, tên CSDL, dừng khi lỗi |
| Truyền tên CSDL | 41–43 | Ghi vào `SESSION_CONTEXT` |
| Tạo CSDL rồi chuyển vào | 45–50 | Tệp 00 và lệnh `USE` |
| Bảng và Admin | 52–62 | Tệp 01–07 |
| Procedure | 64–80 | Tệp 10–25 |
| Phần tùy chọn | 82–87 | Tệp 30, 40, 41 đang tắt |
| Dọn dẹp | 89–93 | Xóa `SESSION_CONTEXT`, báo hoàn tất |

### Dòng 1–32 — Chú thích đầu tệp

```sql
/* =============================================================================
   Tệp        : 99_run_all.sql
   Mục đích   : Chạy TOÀN BỘ các tệp 00 -> 25 theo đúng thứ tự trong một lần (cài CSDL mới
                hoặc cập nhật lại procedure trên CSDL đã có).
   Chạy lại được không: CÓ - mọi tệp được gọi đều chạy lại được (bảng có rồi thì bỏ qua,
                procedure dùng CREATE OR ALTER, tài khoản seed có rồi thì bỏ qua).

   BẮT BUỘC BẬT SQLCMD MODE (các dòng bắt đầu bằng ':' là lệnh SQLCMD, không phải T-SQL):
     SSMS > menu Query > SQLCMD Mode   (các dòng ':setvar', ':r' sẽ được tô nền xám).
     Không bật thì SSMS báo lỗi cú pháp ở dòng ':setvar'.

   CÁCH DÙNG:
     1. Sửa ScriptDir = ĐƯỜNG DẪN TUYỆT ĐỐI tới thư mục chứa các tệp .sql này
        (vd D:\Project\Window_App_Template\docs\database). ':r' không hiểu đường dẫn tương đối
        theo vị trí tệp - nó tính theo thư mục làm việc của SSMS, nên phải ghi đầy đủ.
        Đường dẫn có dấu cách vẫn dùng được vì ':r' bên dưới đặt trong dấu ngoặc kép.
     2. Sửa DatabaseName nếu khác DucQuanApp. Tên này được truyền cho mọi tệp con qua
        SESSION_CONTEXT, nên KHÔNG cần sửa @DatabaseName trong từng tệp.
     3. (Tùy chọn) Điền email/hash/salt trong 06_seed_admin_user.sql trước, nếu muốn tạo
        sẵn tài khoản Admin. Còn chuỗi giữ chỗ thì bước seed tự bỏ qua.
     4. F5. ':on error exit' dừng ngay ở lỗi đầu tiên (vd chọn sai CSDL, thiếu quyền).

   Dòng lệnh (không cần SSMS):
     sqlcmd -S <MAY_CHU> -E -i "99_run_all.sql" -v ScriptDir="D:\...\docs\database" DatabaseName="DucQuanApp"
     (-E = đăng nhập Windows; dùng -U <login> -P <mật khẩu> nếu là tài khoản SQL.
      Khi truyền -v thì xóa/đặt chú thích 2 dòng ':setvar' bên dưới, vì ':setvar' trong tệp
      sẽ ghi đè giá trị -v.)

   KHÔNG gồm 30_/31_/32_ (tài khoản đăng nhập và phân quyền): các tệp đó cần mật khẩu riêng
   nên chạy tay sau khi xem lại; và 40_/41_ (module Chatbot, tùy chọn).
   Bỏ dấu '--' ở cuối tệp nếu muốn gộp.
   ============================================================================= */
```

**SQLCMD Mode là gì.** `sqlcmd` là công cụ dòng lệnh của SQL Server, có vài lệnh riêng bắt đầu bằng dấu `:`. Các lệnh này do **công cụ** xử lý trước khi gửi, SQL Server không hề biết tới. SSMS hiểu được chúng khi bật menu Query > SQLCMD Mode. Không bật, SSMS gửi nguyên dòng `:setvar` cho máy chủ và nhận lỗi cú pháp.

| Lệnh | Công dụng |
|---|---|
| `:setvar Tên "giá trị"` | Đặt biến; chỗ nào viết `$(Tên)` sẽ được thay bằng giá trị |
| `:r "đường dẫn"` | Chèn nguyên nội dung một tệp vào đúng vị trí này |
| `:on error exit` | Gặp lỗi thì dừng, không chạy tiếp phần còn lại |

**Chạy bằng dòng lệnh** phải đặt chú thích hai dòng `:setvar` (35–36). Nếu quên, giá trị ghi trong tệp thắng giá trị truyền qua `-v`: bạn tưởng đang cài vào CSDL A nhưng script lại chạy vào `DucQuanApp`.

**Chạy lại** an toàn với cấu trúc: bảng có rồi thì bỏ qua. Procedure được thay bằng bản trong tệp, nên phần sửa tay trực tiếp trên máy chủ sẽ mất. `CREATE OR ALTER` nhắc ở dòng 6 là lệnh "chưa có thì tạo, có rồi thì thay" và cần SQL Server 2016 SP1 trở lên.

### Dòng 34–39 — Biến SQLCMD và cách xử lý lỗi

```sql
-- ===== THAM SỐ SQLCMD (sửa ở đây) ===================================================
-- ◄ thư mục chứa các tệp .sql, phải là đường dẫn tuyệt đối trên máy đang mở SSMS
:setvar ScriptDir "D:\Project\Window_App_Template\docs\database"
:setvar DatabaseName "DucQuanApp"             -- ◄ tên CSDL đích cho toàn bộ các tệp con
-- =====================================================================================

:on error exit                                -- ◄ dừng ở lỗi đầu tiên, để không tạo procedure khi bảng chưa có
```

Biến SQLCMD khác biến T-SQL (`@Ten`): nó là phép **thay chữ** trước khi gửi, nên sống qua `GO` và dùng được ở nơi T-SQL không nhận biến, như lệnh `USE` ở dòng 49. Đừng thêm chú thích sau dòng lệnh `:` trong tệp thật; phần `-- ◄` ở trên chỉ có trong tài liệu.

### Dòng 41–43 — Truyền tên CSDL cho các tệp con

```sql
-- Báo cho các tệp con biết CSDL đích (đọc lại bằng SESSION_CONTEXT trong chốt an toàn).
-- ◄ ghi cặp khóa/giá trị vào phiên kết nối; $(DatabaseName) được thay bằng DucQuanApp trước khi gửi
EXEC sys.sp_set_session_context @key = N'TemplateApp.TargetDatabase', @value = N'$(DatabaseName)';
GO                                            -- ◄ chạy ngay, để các batch sau đọc được
```

Các tệp con không đọc `$(DatabaseName)` trực tiếp, vì khi chạy riêng ngoài SQLCMD Mode biến đó không tồn tại. Chúng đọc `SESSION_CONTEXT`: có giá trị thì dùng, không có thì lấy `@DatabaseName` ghi trong tệp. Nhờ vậy mỗi tệp chạy được theo cả hai cách.

### Dòng 45–50 — Tạo CSDL rồi chuyển vào đó

```sql
PRINT N'===== 00 Tạo CSDL =====';             -- ◄ dòng tiến độ ở thẻ Messages
:r "$(ScriptDir)\00_create_database.sql"      -- ◄ chèn và chạy toàn bộ tệp 00

-- USE chấp nhận biến SQLCMD (thay thế văn bản trước khi gửi tới SQL Server).
USE [$(DatabaseName)];                        -- ◄ chuyển vào CSDL vừa tạo; các tệp sau đều chạy ở đây
GO                                            -- ◄ USE phải có hiệu lực trước khi batch của tệp 01 được gửi
```

Bước `USE` này bắt buộc: tệp 00 để phiên ở `master`, và mọi tệp từ 01 trở đi sẽ từ chối chạy nếu không ở đúng CSDL đích.

### Dòng 52–62 — Tạo bảng và tài khoản Admin

```sql
PRINT N'===== 01-05, 07-08 Tạo bảng =====';
:r "$(ScriptDir)\01_table_users.sql"          -- ◄ Users phải đứng đầu vì các bảng 02–05 có khóa ngoại trỏ tới nó
:r "$(ScriptDir)\02_table_user_profiles.sql"  -- ◄ hồ sơ cá nhân
:r "$(ScriptDir)\03_table_auth_sessions.sql"  -- ◄ phiên đăng nhập và 3 chỉ mục
:r "$(ScriptDir)\04_table_user_otp.sql"       -- ◄ mã OTP
:r "$(ScriptDir)\05_table_user_external_login.sql"  -- ◄ liên kết Google/Facebook
:r "$(ScriptDir)\07_table_auth_session_activity.sql"  -- ◄ nhịp hoạt động của phiên; cần bảng AuthSessions của tệp 03
:r "$(ScriptDir)\08_table_user_notifications.sql"  -- ◄ thông báo của chuông; cần bảng Users của tệp 01

PRINT N'===== 06 Tài khoản Admin ban đầu (tùy chọn) =====';
:r "$(ScriptDir)\06_seed_admin_user.sql"      -- ◄ còn chuỗi giữ chỗ thì chỉ in cảnh báo rồi đi tiếp
```

Các tệp 02–05 không phụ thuộc lẫn nhau, đổi chỗ cũng được. Tệp 07 cần 03 nên đứng sau; tệp 08 chỉ cần 01. Hai tệp này mang số 07, 08 nhưng được gọi trước 06 để mọi bảng nằm chung một nhóm. Tệp 06 cần 01 và 02. Lệnh `PRINT` đứng ngay trước `:r` không cần `GO`: nó nhập chung vào batch đầu tiên của tệp được chèn.

### Dòng 64–80 — Tạo các stored procedure

```sql
PRINT N'===== 10-25 Stored procedure =====';
:r "$(ScriptDir)\10_proc_user_get.sql"        -- ◄ đọc một tài khoản
:r "$(ScriptDir)\11_proc_user_list.sql"       -- ◄ danh sách có phân trang
:r "$(ScriptDir)\12_proc_user_register_local.sql"  -- ◄ đăng ký tài khoản nội bộ
:r "$(ScriptDir)\13_proc_user_login_external.sql"  -- ◄ đăng nhập bằng Google/Facebook
:r "$(ScriptDir)\14_proc_user_update_profile.sql"  -- ◄ cập nhật hồ sơ
:r "$(ScriptDir)\15_proc_user_delete.sql"     -- ◄ xóa tài khoản
:r "$(ScriptDir)\16_proc_user_link_external.sql"  -- ◄ thêm liên kết Google/Facebook
:r "$(ScriptDir)\17_proc_user_unlink_external.sql"  -- ◄ gỡ liên kết
:r "$(ScriptDir)\18_proc_user_activate.sql"   -- ◄ kích hoạt tài khoản
:r "$(ScriptDir)\19_proc_user_set_status.sql"  -- ◄ đổi ghi chú Status
:r "$(ScriptDir)\20_proc_user_change_email.sql"  -- ◄ đổi email
:r "$(ScriptDir)\21_proc_user_get_local_credentials.sql"  -- ◄ lấy mã băm để kiểm tra mật khẩu
:r "$(ScriptDir)\22_proc_user_record_local_login.sql"  -- ◄ ghi nhận đăng nhập bằng mật khẩu
:r "$(ScriptDir)\23_proc_user_set_password.sql"  -- ◄ đổi mật khẩu
:r "$(ScriptDir)\24_proc_user_deactivate.sql"  -- ◄ khóa tài khoản
:r "$(ScriptDir)\25_proc_update_last_login_at.sql"  -- ◄ cập nhật riêng LastLoginAt
```

*Stored procedure* là đoạn T-SQL đặt tên và lưu sẵn trong CSDL, phần mềm gọi bằng `EXEC`. Chúng chạy sau khi có bảng để SQL Server kiểm tra được tên cột ngay lúc tạo. Thứ tự giữa các tệp 10–25 không quan trọng, đánh số chỉ để dễ tìm.

### Dòng 82–87 — Phần tùy chọn đang tắt

```sql
-- (Tùy chọn) tài khoản đăng nhập cho phần mềm - nhớ đổi @Password trong tệp trước:
-- :r "$(ScriptDir)\30_create_login_and_user.sql"  -- ◄ tạo tài khoản kết nối cho phần mềm; phải đổi mật khẩu trong tệp 30 trước

-- (Tùy chọn) module Chatbot, khi Chatbot dùng APP_AUTH_METHOD=procedure:
-- :r "$(ScriptDir)\40_table_app_schema_migrations.sql"  -- ◄ bảng ghi nhận, phải đứng trước tệp 41
-- :r "$(ScriptDir)\41_proc_chatbot_resolve_session.sql"  -- ◄ procedure cho Chatbot
```

Dòng bắt đầu bằng `--` là chú thích nên `:r` không chạy. Muốn bật thì xóa `-- ` ở đầu dòng, để dấu `:` đứng đầu dòng.

### Dòng 89–93 — Dọn `SESSION_CONTEXT` và báo hoàn tất

```sql
-- Dọn SESSION_CONTEXT để các tệp chạy riêng sau đó trong cùng cửa sổ dùng lại @DatabaseName của chúng.
-- ◄ đặt lại NULL, tương đương xóa khóa
EXEC sys.sp_set_session_context @key = N'TemplateApp.TargetDatabase', @value = NULL;
GO
PRINT N'===== HOÀN TẤT =====';                -- ◄ thấy dòng này nghĩa là mọi tệp đã chạy hết, không bị dừng giữa chừng
GO
```

Nếu script dừng vì lỗi, dòng 89 không được chạy và tên CSDL cũ còn lại trong phiên. Sau đó chạy riêng một tệp trong cùng cửa sổ, tệp sẽ dùng tên cũ này thay cho `@DatabaseName` bạn vừa sửa. Cách tránh: mở cửa sổ truy vấn mới (New Query) sau mỗi lần `99_run_all.sql` bị dừng.

**Tóm tắt luồng chạy**
- Công cụ đọc `:setvar`, thay mọi `$(...)` và chèn nội dung các tệp `:r`.
- Ghi tên CSDL đích vào `SESSION_CONTEXT`.
- Tệp 00 tạo CSDL, sau đó `USE` chuyển vào CSDL đó.
- Tệp 01–05 tạo bảng, 06 tạo Admin nếu đã điền thông tin, 10–25 tạo hoặc thay procedure.
- Xóa `SESSION_CONTEXT`, in "HOÀN TẤT". Lỗi ở bất kỳ đâu thì dừng tại đó.

**Lưu ý khi sửa tệp này**
- Thêm tệp SQL mới thì thêm một dòng `:r` đúng thứ tự phụ thuộc: bảng cha, bảng con, rồi procedure.
- Tệp được chèn phải kết thúc bằng `GO` trên dòng riêng; nếu không, phần cuối của nó sẽ dính vào batch của tệp kế tiếp.
- Script dừng giữa chừng không tự hoàn tác các tệp đã chạy xong. Sửa lỗi rồi chạy lại từ đầu là được, vì tệp nào cũng chạy lại được.
