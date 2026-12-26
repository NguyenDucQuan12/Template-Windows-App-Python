# Script CSDL của phần mềm (SQL Server)

Thư mục này chứa **toàn bộ lệnh SQL** để dựng CSDL cho phần mềm (trước đây nằm rải rác trong mục
"2. Tạo CSDL" của [README gốc](../../README.md)). Mỗi tệp `.sql` mở và chạy trực tiếp được bằng
SQL Server Management Studio (SSMS), có khối chú thích tiếng Việt ở đầu (mục đích, khi nào chạy,
chạy lại được không, phụ thuộc tệp nào) và khối **THAM SỐ** (`DECLARE`) để sửa nhanh.

> Các tệp được lưu dạng UTF-8 có BOM để SSMS đọc đúng tiếng Việt. Khi sửa bằng trình soạn thảo
> khác, hãy giữ nguyên mã hóa này (nếu mất BOM, SSMS có thể hiểu sai dấu và các thông báo lỗi
> tiếng Việt trong procedure bị lỗi font).

## 1. Thứ tự chạy

| Thứ tự | Tệp | Nội dung | Chạy lại được? |
| --- | --- | --- | --- |
| 1 | [`00_create_database.sql`](00_create_database.sql) | Tạo CSDL `DucQuanApp` | Có (đã có thì bỏ qua) |
| 2 | [`01_table_users.sql`](01_table_users.sql) | Bảng `Users` + `UQ_Email` (dự phòng); xóa chỉ mục thừa `UX_Users_Email` nếu CSDL cũ còn | Có |
| 3 | [`02_table_user_profiles.sql`](02_table_user_profiles.sql) | Bảng `UserProfiles` (1-1 với `Users`) | Có |
| 4 | [`03_table_auth_sessions.sql`](03_table_auth_sessions.sql) | Bảng `AuthSessions` + 3 chỉ mục `IX_AuthSession_*` | Có |
| 5 | [`04_table_user_otp.sql`](04_table_user_otp.sql) | Bảng `UserOTP` | Có |
| 6 | [`05_table_user_external_login.sql`](05_table_user_external_login.sql) | Bảng `UserExternalLogin`; xóa chỉ mục thừa `UX_ExternalLogin_Provider_ProviderUserId` nếu CSDL cũ còn | Có |
| 7 | [`06_seed_admin_user.sql`](06_seed_admin_user.sql) | (Tùy chọn) tài khoản Admin đầu tiên | Có (đã có thì bỏ qua) |
| 8 | [`07_table_auth_session_activity.sql`](07_table_auth_session_activity.sql) | Bảng `AuthSessionActivity`: lần hoạt động gần nhất của từng phiên, để trang chủ biết phiên nào đang mở phần mềm. CSDL đang dùng chỉ cần chạy riêng tệp này | Có (đã có thì bỏ qua) |
| 9 | [`08_table_user_notifications.sql`](08_table_user_notifications.sql) | Bảng `UserNotifications`: thông báo của chuông (do phần mềm tạo và lấy từ Notification Server), giữ 30 ngày. CSDL đang dùng chỉ cần chạy riêng tệp này | Có (đã có thì bỏ qua) |
| 10 | [`10_proc_user_get.sql`](10_proc_user_get.sql) | `usp_User_Get` - chi tiết 1 người dùng (2 result set) | Có (`CREATE OR ALTER`) |
| 11 | [`11_proc_user_list.sql`](11_proc_user_list.sql) | `usp_User_List` - danh sách có phân trang | Có |
| 12 | [`12_proc_user_register_local.sql`](12_proc_user_register_local.sql) | `usp_User_RegisterLocal` - đăng ký tài khoản nội bộ | Có |
| 13 | [`13_proc_user_login_external.sql`](13_proc_user_login_external.sql) | `usp_User_LoginExternal` - đăng nhập Google/Facebook | Có |
| 14 | [`14_proc_user_update_profile.sql`](14_proc_user_update_profile.sql) | `usp_User_UpdateProfile` - cập nhật hồ sơ | Có |
| 15 | [`15_proc_user_delete.sql`](15_proc_user_delete.sql) | `usp_User_Delete` - xóa vĩnh viễn tài khoản | Có |
| 16 | [`16_proc_user_link_external.sql`](16_proc_user_link_external.sql) | `usp_User_LinkExternal` - liên kết Google/Facebook | Có |
| 17 | [`17_proc_user_unlink_external.sql`](17_proc_user_unlink_external.sql) | `usp_User_UnlinkExternal` - hủy liên kết | Có |
| 18 | [`18_proc_user_activate.sql`](18_proc_user_activate.sql) | `usp_User_Activate` - kích hoạt tài khoản | Có |
| 19 | [`19_proc_user_set_status.sql`](19_proc_user_set_status.sql) | `usp_User_SetStatus` - sửa thông tin phụ `Status` | Có |
| 20 | [`20_proc_user_change_email.sql`](20_proc_user_change_email.sql) | `usp_User_ChangeEmail` - đổi email chính | Có |
| 21 | [`21_proc_user_get_local_credentials.sql`](21_proc_user_get_local_credentials.sql) | `usp_User_GetLocalCredentials` - lấy hash/salt để xác thực | Có |
| 22 | [`22_proc_user_record_local_login.sql`](22_proc_user_record_local_login.sql) | `usp_User_RecordLocalLogin` - ghi nhận đăng nhập | Có |
| 23 | [`23_proc_user_set_password.sql`](23_proc_user_set_password.sql) | `usp_User_SetPassword` - đặt/đổi mật khẩu | Có |
| 24 | [`24_proc_user_deactivate.sql`](24_proc_user_deactivate.sql) | `usp_User_Deactivate` - vô hiệu hóa tài khoản | Có |
| 25 | [`25_proc_update_last_login_at.sql`](25_proc_update_last_login_at.sql) | `usp_UpdateLastLoginAt` - cập nhật thời gian đăng nhập | Có |
| 26 | [`30_create_login_and_user.sql`](30_create_login_and_user.sql) | LOGIN + USER cho phần mềm, thêm vai trò/quyền EXECUTE | Có (không đổi mật khẩu login cũ) |
| 27 | [`31_permissions_grant_deny_revoke.sql`](31_permissions_grant_deny_revoke.sql) | Công cụ GRANT / DENY / REVOKE / ALTER ROLE (mặc định chỉ in lệnh) | Có |
| 28 | [`32_query_permissions.sql`](32_query_permissions.sql) | Truy vấn xem vai trò/quyền đã cấp (chỉ đọc) | Có |
| 29 | [`40_table_app_schema_migrations.sql`](40_table_app_schema_migrations.sql) | (Tùy chọn - module Chatbot) bảng `AppSchemaMigrations` ghi nhận script bổ sung đã chạy | Có (đã có thì bỏ qua) |
| 30 | [`41_proc_chatbot_resolve_session.sql`](41_proc_chatbot_resolve_session.sql) | (Tùy chọn - module Chatbot) `usp_Chatbot_ResolveSession` + role `role_chatbot_auth` | Có |
| - | [`99_run_all.sql`](99_run_all.sql) | Chạy 00 → 25 một lần (SQLCMD Mode) | Có |

Số thứ tự để trống (09, 26-29, 33-39, 42-98) là chỗ dành cho tệp bổ sung về sau.

## 2. Sơ đồ quan hệ bảng

Mọi bảng con đều có khóa ngoại `UserId` → `Users.UserId` với `ON DELETE CASCADE`: xóa một
tài khoản ở `Users` sẽ tự xóa hồ sơ, phiên đăng nhập, OTP, liên kết Google/Facebook và thông báo của tài khoản đó.
Riêng `AuthSessionActivity` nối với `AuthSessions` qua `SessionId` (cũng `ON DELETE CASCADE`): xóa một phiên
thì dòng ghi nhịp hoạt động của phiên đó tự xóa theo.

```mermaid
erDiagram
    Users ||--o| UserProfiles : "1 - 0..1 (CASCADE)"
    Users ||--o{ AuthSessions : "1 - n (CASCADE)"
    Users ||--o{ UserOTP : "1 - n, mỗi Purpose 1 dòng (CASCADE)"
    Users ||--o{ UserExternalLogin : "1 - n (CASCADE)"
    Users ||--o{ UserNotifications : "1 - n (CASCADE)"
    AuthSessions ||--o| AuthSessionActivity : "1 - 0..1 (CASCADE)"

    Users {
        VARCHAR16 UserId PK
        NVARCHAR320 Email UK
        NVARCHAR500 PasswordHash "NULL nếu chỉ dùng Google/Facebook"
        NVARCHAR500 PasswordSalt
        BIT IsActivate
        NVARCHAR50 Privilege "Admin | User"
        INT AuthVersion "tăng khi đổi thông tin xác thực"
    }
    UserProfiles {
        VARCHAR16 UserId PK, FK
        NVARCHAR200 FullName
        NVARCHAR30 PhoneNumber
        DATE DateOfBirth
    }
    AuthSessions {
        BIGINT SessionId PK
        VARCHAR16 UserId FK
        BINARY32 TokenHash UK
        DATETIME2 ExpiresAt
        DATETIME2 RevokedAt
    }
    AuthSessionActivity {
        BIGINT SessionId PK, FK
        DATETIME2 LastSeenAt "lần gần nhất phần mềm báo đang chạy"
    }
    UserNotifications {
        BIGINT NotificationId PK
        VARCHAR16 UserId FK "người nhận"
        NVARCHAR32 Source "local | server"
        NVARCHAR128 SourceId "mã chống trùng trong nguồn"
        NVARCHAR200 Title
        DATETIME2 CreatedAt "quá 30 ngày thì bị xóa"
        DATETIME2 ReadAt "NULL = chưa đọc"
    }
    UserOTP {
        VARCHAR16 UserId PK, FK
        NVARCHAR100 Purpose PK
        BINARY32 CodeHash
        INT Attempts "0..5"
    }
    UserExternalLogin {
        NVARCHAR50 Provider PK "google | facebook"
        NVARCHAR255 ProviderUserId PK "BIN2"
        VARCHAR16 UserId FK
        NVARCHAR320 ProviderEmail
    }
```

Dạng chữ (khi trình xem không hỗ trợ mermaid):

```text
                         +----------------------+
                         | Users                |
                         | PK UserId            |
                         | UQ Email             |
                         +----------+-----------+
          ON DELETE CASCADE         |  (UserId)
   +-------------+------------------+------------------+----------------------+
   |             |                                     |                      |
   v 1-0..1      v 1-n                                 v 1-n                  v 1-n
UserProfiles   AuthSessions                          UserOTP               UserExternalLogin
PK UserId      PK SessionId                          PK (UserId, Purpose)  PK (Provider, ProviderUserId)
               UQ TokenHash
                    |  (SessionId) ON DELETE CASCADE
                    v 1-0..1
               AuthSessionActivity
               PK SessionId

Users (UserId) --1-n, ON DELETE CASCADE--> UserNotifications
                                           PK NotificationId
                                           UQ (UserId, Source, SourceId)
```

## 3. Sửa tham số (khối DECLARE)

Mỗi tệp có khối ngay đầu:

```sql
-- ===== THAM SỐ (sửa ở đây) =====
DECLARE @DatabaseName sysname = N'DucQuanApp';   -- Tên CSDL đích
```

- **Tên CSDL**: mặc định `DucQuanApp`. Nếu CSDL của bạn tên khác, sửa
  `@DatabaseName` trong tệp đang chạy (hoặc chỉ sửa `DatabaseName` trong `99_run_all.sql` khi chạy cả bộ).
- **Vì sao không dùng `USE [@DatabaseName]`?** T-SQL không cho `USE` nhận biến. Vì vậy:
  - Tệp tạo bảng/procedure yêu cầu **chọn CSDL ở ô "Available Databases"** trên thanh công
    cụ SSMS (hoặc bỏ chú thích dòng `-- USE [DucQuanApp];` ở đầu tệp).
  - Batch đầu tiên của tệp là **chốt an toàn**: nếu `DB_NAME()` khác `@DatabaseName` thì báo lỗi
    `Đang ở CSDL [master], hãy chọn đúng CSDL [DucQuanApp] rồi chạy lại.` và bật `SET NOEXEC ON`.
    Vì `GO` xóa hết biến nhưng `NOEXEC` vẫn giữ hiệu lực qua các batch, toàn bộ phần sau chỉ được
    biên dịch, **không** chạy - tránh tạo nhầm bảng vào `master`. Cuối tệp luôn có `SET NOEXEC OFF;`.
  - `00_create_database.sql`, `30_...`, `31_...` dùng SQL động với `QUOTENAME(...)` (đặt tên trong `[]`)
    và `QUOTENAME(@Password, '''')` (đặt mật khẩu trong `'...'`, nhân đôi dấu `'`) nên không cần chọn
    CSDL; `30_`/`31_` chạy lệnh trong CSDL đích bằng `[<CSDL>].sys.sp_executesql`.
- **Tài khoản & mật khẩu** (`30_create_login_and_user.sql`): `@LoginName`, `@UserName`,
  `@Password` (giữ chỗ `DoiMatKhauNay!123` - tệp **từ chối chạy** nếu chưa đổi), các cờ
  `@AddDataReader`, `@AddDataWriter`, `@GrantExecute`, `@AddDbOwner`.
- **Phân quyền** (`31_...`): `@PrincipalName`, `@Action` (`GRANT`/`DENY`/`REVOKE`/`ADD_ROLE`/`DROP_ROLE`),
  `@Permissions`, `@ObjectName`, `@RoleName`, `@DryRun` (mặc định `1` = chỉ in lệnh).
- **Tài khoản Admin đầu tiên** (`06_seed_admin_user.sql`): `@Email`, `@PasswordHash`,
  `@PasswordSalt` (sinh bằng `src/services/hash.py`, lệnh có ghi trong tệp), `@Privilege`...
  Còn chuỗi giữ chỗ `<...>` thì tệp chỉ in cảnh báo và bỏ qua.
- **Ví dụ gọi thử procedure**: nằm ở cuối mỗi tệp `1x_/2x_proc_*.sql` trong khối `/* CHẠY THỬ ... */`
  (để chạy cả tệp bằng F5 không vô tình gọi procedure). Sửa giá trị mẫu `@Mau...`, bôi đen từ dòng
  `DECLARE` đến hết rồi F5 (Execute Selection).

## 4. Chạy từng tệp bằng SSMS

1. Mở SSMS, kết nối tới SQL Server bằng tài khoản quản trị (vd `sa` hoặc Windows admin).
2. `File > Open > File...` (Ctrl+O) chọn tệp `.sql` (hoặc kéo thả tệp vào SSMS).
3. Với tệp `01_` trở đi: chọn CSDL `DucQuanApp` ở ô **Available Databases** trên thanh công cụ
   (`00_` thì đứng ở đâu cũng được).
4. Sửa khối `THAM SỐ` nếu cần, nhấn **F5** (Execute).
5. Xem tab **Messages**: mỗi tệp in `Đã tạo ...` hoặc `... đã tồn tại - bỏ qua.`

![image](../../assets/github/images/open_new_query_ssms.png)

## 5. Chạy tất cả một lần (SQLCMD Mode)

1. Mở `99_run_all.sql` trong SSMS.
2. Bật **Query > SQLCMD Mode** (các dòng bắt đầu bằng `:` chuyển nền xám). Không bật thì SSMS báo
   lỗi cú pháp ở dòng `:setvar`.
3. Sửa `:setvar ScriptDir "..."` thành **đường dẫn tuyệt đối** tới thư mục chứa các tệp
   (vd `D:\Project\Window_App_Template\docs\database`). Lệnh `:r` tính đường dẫn tương đối theo thư
   mục làm việc của SSMS chứ không theo vị trí tệp, nên phải ghi đầy đủ.
4. Sửa `:setvar DatabaseName "DucQuanApp"` nếu cần - giá trị này được truyền vào mọi tệp con qua
   `SESSION_CONTEXT(N'TemplateApp.TargetDatabase')`, không phải sửa từng tệp.
5. F5. `:on error exit` dừng ở lỗi đầu tiên.

`99_run_all.sql` **không** gồm `30_`, `31_`, `32_` (tài khoản và quyền) - chạy tay sau khi đổi mật
khẩu - và `40_`, `41_` (module Chatbot, tùy chọn) - chạy tay hoặc bỏ dấu `--` ở cuối tệp. Nếu `99_run_all.sql` bị dừng giữa chừng, `SESSION_CONTEXT` vẫn còn trong cửa sổ truy vấn đó;
hãy mở cửa sổ mới (New Query) trước khi chạy riêng từng tệp với tên CSDL khác.

Chạy bằng dòng lệnh (không cần SSMS), sau khi đặt chú thích hai dòng `:setvar` trong tệp:

```bat
sqlcmd -S localhost -E -i "docs\database\99_run_all.sql" -v ScriptDir="%CD%\docs\database" DatabaseName="DucQuanApp"
```

## 6. Kiểm tra sau khi chạy

Chọn CSDL `DucQuanApp` rồi chạy:

```sql
-- Bảng, procedure, khóa, ràng buộc và chỉ mục của phần mềm
SELECT type_desc, name, create_date, modify_date
FROM sys.objects
WHERE is_ms_shipped = 0
  AND type IN ('U', 'P', 'PK', 'UQ', 'F', 'D', 'C')
ORDER BY type_desc, name;

SELECT OBJECT_NAME(object_id) AS TableName, name AS IndexName, type_desc, is_unique, has_filter
FROM sys.indexes
WHERE OBJECT_NAME(object_id) IN (N'Users', N'UserProfiles', N'AuthSessions', N'AuthSessionActivity', N'UserOTP',
                                 N'UserExternalLogin', N'UserNotifications')
  AND name IS NOT NULL
ORDER BY TableName, IndexName;
```

Kết quả mong đợi: 7 bảng (`USER_TABLE`) `Users`, `UserProfiles`, `AuthSessions`, `AuthSessionActivity`, `UserOTP`,
`UserExternalLogin`, `UserNotifications` và 16 procedure (`SQL_STORED_PROCEDURE`) `usp_User_*` + `usp_UpdateLastLoginAt`.
Nếu đã chạy `40_`, `41_` thì có thêm bảng `AppSchemaMigrations` và procedure `usp_Chatbot_ResolveSession`.
Kiểm tra quyền của tài khoản phần mềm: chạy `32_query_permissions.sql`.

## 7. Phân quyền: GRANT, DENY, REVOKE, ALTER ROLE

`GRANT`, `DENY`, `REVOKE` áp dụng cho một người dùng (USER) hoặc vai trò (ROLE) trên **một đối
tượng** trong CSDL (bảng, view, procedure, schema...). `ALTER ROLE` thêm/bớt người dùng khỏi một
vai trò (một nhóm quyền có sẵn). Dùng [`31_permissions_grant_deny_revoke.sql`](31_permissions_grant_deny_revoke.sql)
để chạy các lệnh này với tham số, và [`32_query_permissions.sql`](32_query_permissions.sql) để xem kết quả.

| Lệnh | Mục đích | Cú pháp | Ví dụ |
| --- | --- | --- | --- |
| `GRANT` | Cấp quyền thực hiện một hành động (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `EXECUTE`...) trên đối tượng | `GRANT <quyền> ON <đối tượng> TO <người dùng>` | `GRANT SELECT, INSERT, UPDATE ON dbo.Users TO ducquanapp_login;` (không cấp `DELETE`) |
| `DENY` | Từ chối quyền, dù trước đó đã/chưa cấp | `DENY <quyền> ON <đối tượng> TO <người dùng>` | `DENY SELECT ON dbo.Users TO ducquanapp_login;` |
| `REVOKE` | Thu hồi `GRANT` hoặc `DENY` đã đặt trước đó | `REVOKE <quyền> ON <đối tượng> FROM <người dùng>` (`TO` cũng hợp lệ) | `REVOKE SELECT ON dbo.Users FROM ducquanapp_login;` |
| `ALTER ROLE` | Thêm/bớt người dùng khỏi vai trò **trong CSDL** (`db_datareader`, `db_datawriter`, `db_owner`...) | `ALTER ROLE <vai trò> ADD MEMBER <người dùng>;` / `... DROP MEMBER ...;` | `ALTER ROLE db_datareader ADD MEMBER ducquanapp_login;` |

Lưu ý quan trọng:

- **`DENY` ưu tiên cao hơn `GRANT`**: người dùng có `GRANT` (trực tiếp hoặc qua vai trò) nhưng bị
  `DENY` thì vẫn bị từ chối. Ngoại lệ: `sysadmin` và chủ sở hữu đối tượng/CSDL (`dbo`) bỏ qua
  kiểm tra quyền nên `DENY` không có tác dụng với họ.
- **`REVOKE` chỉ gỡ quyền đặt trực tiếp**: nếu người dùng còn quyền qua vai trò khác (vd
  `db_datareader`) thì sau `REVOKE SELECT` họ vẫn đọc được. Muốn chặn hẳn thì dùng `DENY` hoặc
  bỏ họ khỏi vai trò.
- Vai trò (`ALTER ROLE`) xem bằng `sys.database_role_members`; quyền (`GRANT`/`DENY`) xem bằng
  `sys.database_permissions` - cả hai có trong `32_query_permissions.sql`.

## 8. Lưu ý bảo mật

- **Không** đưa mật khẩu thật vào các tệp này hay lên git. `30_create_login_and_user.sql` dùng mật
  khẩu giữ chỗ và từ chối chạy nếu chưa đổi. README gốc trước đây dùng mật khẩu `123456789` cho
  login `ducquan_user` và cho tài khoản Admin mẫu - nếu máy chủ của bạn đã tạo theo README cũ,
  hãy đổi ngay: `ALTER LOGIN [ducquan_user] WITH PASSWORD = N'<mật khẩu mạnh>';` và đổi mật khẩu
  Admin trong phần mềm.
- **Quyền tối thiểu cho tài khoản ứng dụng**: lý tưởng là tài khoản phần mềm **chỉ cần `EXECUTE`**
  trên các procedure (`GRANT EXECUTE ON SCHEMA::dbo TO [ducquanapp_login];`), không đọc/ghi bảng trực
  tiếp - mọi nghiệp vụ đi qua procedure có kiểm tra. Hiện tại một số truy vấn trong
  `src/services/database_service.py` (phiên đăng nhập `AuthSessions` và `AuthSessionActivity`, OTP `UserOTP`, `AuthVersion`
  của `Users`, thông báo `UserNotifications`) vẫn đọc/ghi bảng trực tiếp, nên `30_` mặc định cấp thêm `db_datareader` +
  `db_datawriter`. Khi các truy vấn đó được chuyển thành procedure, hãy tắt hai vai trò này.
- **Không cấp `db_owner`** cho tài khoản ứng dụng (README cũ có cấp). `db_owner` cho phép xóa bảng,
  đổi quyền... Mặc định `@AddDbOwner = 0`.
- Các chức năng quản trị (sao lưu, SQL Agent job, giám sát máy chủ) cần quyền cấp máy chủ - dùng
  tài khoản quản trị riêng khi đăng nhập các trang đó, không cấp cho tài khoản ứng dụng.
- Hash mật khẩu luôn do backend tạo (`src/services/hash.py`, scrypt); SQL chỉ lưu và so sánh
  `AuthVersion`, không bao giờ nhận mật khẩu gốc.

## 9. Thay đổi so với SQL gốc (README cũ)

Tên bảng, cột, ràng buộc, procedure, tham số và mã lỗi `THROW` vẫn giữ như README cũ (mã nguồn
Python và `check_sql_conflicts.py` dựa vào chúng). Những điểm đã sửa:

- **Bỏ hai chỉ mục thừa.** `UX_Users_Email` trùng chức năng với ràng buộc `UQ_Users_Email` (ràng buộc
  UNIQUE đã tự có chỉ mục duy nhất); `UX_ExternalLogin_Provider_ProviderUserId` trùng cột với khóa chính
  `PK_UserExternalLogin`. CSDL mới không tạo chúng nữa; với CSDL cũ, chạy lại `01_table_users.sql` và
  `05_table_user_external_login.sql` sẽ xóa chúng (chỉ khi ràng buộc/khóa chính thay thế đang tồn tại).
  Hai tên này vẫn nằm trong danh sách đối tượng có sẵn của `check_sql_conflicts.py` (CSDL chưa chạy
  lại vẫn còn) - đừng dùng lại tên đó cho nghiệp vụ mới.
- **`usp_User_LoginExternal`: `@AccountEmail` ngừng dùng.** Procedure chưa bao giờ đọc tham số này
  (email tài khoản lấy từ `@ProviderEmail` đã xác thực). Mã Python không truyền nữa; tham số vẫn được
  khai báo (bị bỏ qua) để exe bản cũ - vẫn truyền `@AccountEmail=NULL` - không lỗi. Khi mọi máy đã lên
  bản mới có thể xóa dòng khai báo đó. Ví dụ cũ "`IsNewUser=1, IsActivate=1`" đã sửa: người dùng mới nhận
  `result_code = CREATED_PENDING`, `IsActivate = 0`.
- **`usp_UpdateLastLoginAt`** chuẩn hóa email (bỏ khoảng trắng, chữ thường; chuỗi rỗng → không làm gì)
  như các procedure `usp_User_*`, và chỉ cập nhật tài khoản đang hoạt động (`IsActivate = 1`).

Áp dụng cho CSDL đang chạy: chạy lại `01`, `05`, `13`, `25` (hoặc `99_run_all.sql`) - tất cả chạy lại
được, không đụng dữ liệu.

## 10. Liên quan

- **Module Chatbot (trang "Trò chuyện")**: `40_` và `41_`, chạy theo thứ tự rồi chạy tiếp
  `scripts\sql\03_app_auth_login.sql` của dự án `AI_chatbot` để tạo login cho Chatbot. Cần khi
  Chatbot dùng `APP_AUTH_METHOD=procedure` (mặc định). Xem [HUONG_DAN_CHATBOT.md](../HUONG_DAN_CHATBOT.md) mục 4.
- **Job sao lưu của SQL Server Agent**: không có script chạy tay. Tạo trong phần mềm ở trang
  `Cơ sở dữ liệu` > `Lịch Backup` > `SQL Server Agent` > `Tạo job SQL Agent`. Phần mềm tự tạo procedure
  `usp_BackupDatabase` (trong `master`) và 3 job; câu lệnh SQL nằm trong
  [`src/services/sql_agent_jobs.py`](../../src/services/sql_agent_jobs.py).
- **Nghiệp vụ mới của app tạo từ mẫu**: script bảng/procedure của từng module đặt trong
  `assets/sql/migrations/` (tạo thư mục nếu chưa có), tên `NNN_<module>_<mô tả>.sql`, ghi vào
  `dbo.AppSchemaMigrations`; mã lỗi từ `52100` (khối `52000`-`52099` đã dùng cho Chatbot).
  **Không sửa** 6 bảng có sẵn ở trên. Xem
  `.claude/skills/python-windows-app-template/references/database.md`, rồi kiểm tra xung đột tên:

  ```bat
  python .claude\skills\python-windows-app-template\scripts\check_sql_conflicts.py
  ```
